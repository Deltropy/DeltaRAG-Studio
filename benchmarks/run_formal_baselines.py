"""Promote naive full rebuild and hash/CDC incremental pipelines to first-class baselines."""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from unittest.mock import patch

from stage0_checks import COLLECTION, FUTURE_START, VALID_START, signature, source_checks
from stage0_corpus import DOCUMENT, TITLE, controlled_revisions

from deltarag.config import DeltaRAGConfig
from deltarag.engine.service import DeltaRAGService
from deltarag.providers.base import ModalInput

BASELINES = (
    "naive_full_rebuild",
    "hash_fixed_window",
    "fastcdc_hash_only",
    "deltarag_incremental",
)


def _config(directory: Path, baseline: str) -> DeltaRAGConfig:
    directory.mkdir(parents=True, exist_ok=True)
    cfg = DeltaRAGConfig()
    cfg.lab.search_model_cache = False
    cfg.storage.backend = "sqlite"
    cfg.storage.sqlite_path = str(directory / "index.db")
    cfg.storage.cas_dir = str(directory / "blobs")
    cfg.models.embedding.provider = "mock"
    cfg.models.embedding.model = "formal-baseline-mock"
    cfg.models.reranker.provider = "none"
    cfg.parser.enable_page_skip = baseline == "deltarag_incremental"
    return cfg


async def _upsert_for_baseline(
    svc: DeltaRAGService,
    baseline: str,
    *,
    external_id: str,
    title: str,
    file_path: Path | None = None,
    text_content: str | None = None,
    valid_from=VALID_START,
):
    batches: list[list[ModalInput]] = []
    original_embed = svc.embedder.embed_items

    async def counted_embed(items: list[ModalInput]) -> list[list[float]]:
        batches.append(items)
        return await original_embed(items)

    collection = await svc.ensure_collection(COLLECTION)
    start = time.perf_counter()

    if baseline == "naive_full_rebuild":
        with (
            patch.object(svc.embedder, "embed_items", new=counted_embed),
            patch.object(svc.embedder, "model_name", "naive-rebuild-sentinel"),
            patch.object(svc.storage, "get_cached_embeddings", return_value={}),
            patch.object(svc.storage, "put_cached_embeddings", return_value=None),
            patch.object(svc.diff_engine, "_two_stage_evolution_align", return_value=({}, [])),
        ):
            receipt = await svc.diff_engine.upsert(
                collection=collection,
                external_id=external_id,
                title=title,
                file_path=file_path,
                text_content=text_content,
                valid_from=valid_from,
            )
    elif baseline == "hash_fixed_window":
        # Fixed sliding-window chunking + exact hash cache, no page skip and no evolution align.
        def _fixed_window_split(text: str, *, min_chars: int = 250, avg_chars: int = 780, max_chars: int = 1200) -> list[str]:
            step = max(avg_chars, 256)
            return [text[i : i + step].strip() for i in range(0, len(text), step) if text[i : i + step].strip()]

        with (
            patch.object(svc.embedder, "embed_items", new=counted_embed),
            patch("deltarag.parsers.docling_parser.fastcdc_split_cjk_safe", new=_fixed_window_split),
            patch.object(svc.diff_engine, "_two_stage_evolution_align", return_value=({}, [])),
        ):
            receipt = await svc.diff_engine.upsert(
                collection=collection,
                external_id=external_id,
                title=title,
                file_path=file_path,
                text_content=text_content,
                valid_from=valid_from,
            )
    elif baseline == "fastcdc_hash_only":
        # FastCDC chunking + exact hash cache, no page skip and no cross-version evolution align.
        with (
            patch.object(svc.embedder, "embed_items", new=counted_embed),
            patch.object(svc.diff_engine, "_two_stage_evolution_align", return_value=({}, [])),
        ):
            receipt = await svc.diff_engine.upsert(
                collection=collection,
                external_id=external_id,
                title=title,
                file_path=file_path,
                text_content=text_content,
                valid_from=valid_from,
            )
    elif baseline == "deltarag_incremental":
        with patch.object(svc.embedder, "embed_items", new=counted_embed):
            receipt = await svc.diff_engine.upsert(
                collection=collection,
                external_id=external_id,
                title=title,
                file_path=file_path,
                text_content=text_content,
                valid_from=valid_from,
            )
    else:
        raise ValueError(f"Unknown baseline: {baseline}")

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return receipt, round(elapsed_ms, 2), sum(len(batch) for batch in batches)


def _head_edit_corpus() -> tuple[str, str]:
    sentences = [
        f"Clause {idx:03d}: Standard operating procedure for service tier {idx % 7} "
        f"requires immutable audit logging, bounded retry backoff, and quarterly key rotation "
        f"under control identifier CTRL-{idx:04d}."
        for idx in range(1, 90)
    ]
    v1 = " ".join(sentences)
    v2 = "NOTICE: Effective immediately, review window updated for Q4 compliance. " + v1
    return v1, v2


async def run_baselines(*, repeats: int = 2) -> dict:
    pdf_summary: dict[str, dict] = {}
    head_edit_summary: dict[str, dict] = {}

    with TemporaryDirectory(prefix="deltarag-formal-baselines-") as tmp:
        root = Path(tmp)
        revisions = controlled_revisions(root / "pdf")
        v1_text, v2_text = _head_edit_corpus()

        for baseline in BASELINES:
            rev_elapsed: list[float] = []
            last_stats: dict = {}
            for rep in range(repeats):
                svc = DeltaRAGService(_config(root / f"pdf_{baseline}_{rep}", baseline))
                await svc.start()
                try:
                    total_update_ms = 0.0
                    total_reparsed = 0
                    total_skipped = 0
                    total_embedded = 0
                    all_checks_passed = True
                    history_preserved = True
                    first_receipt = None
                    first_chunks = None

                    for idx, rev in enumerate(revisions):
                        valid_from = FUTURE_START if rev.name == "scheduled" else VALID_START + timedelta(days=idx)
                        receipt, elapsed_ms, embedded = await _upsert_for_baseline(
                            svc,
                            baseline,
                            external_id=DOCUMENT,
                            title=TITLE,
                            file_path=rev.path,
                            valid_from=valid_from,
                        )
                        chunks = await svc.storage.get_chunks_for_version(receipt.lineage_id, receipt.version)
                        checks = source_checks(rev, chunks)
                        if not all(c["passed"] for c in checks):
                            all_checks_passed = False
                        if idx == 0:
                            first_receipt = receipt
                            first_chunks = chunks
                        else:
                            summary = receipt.summary
                            total_update_ms += elapsed_ms
                            total_reparsed += max(summary.pages_total - summary.pages_skipped, 0)
                            total_skipped += summary.pages_skipped
                            total_embedded += embedded

                    assert first_receipt is not None and first_chunks is not None
                    after_v1 = await svc.storage.get_chunks_for_version(
                        first_receipt.lineage_id, first_receipt.version
                    )
                    if Counter(map(signature, first_chunks)) != Counter(map(signature, after_v1)):
                        history_preserved = False

                    rev_elapsed.append(total_update_ms)
                    last_stats = {
                        "update_pages_reparsed": total_reparsed,
                        "update_pages_skipped": total_skipped,
                        "update_embedded_items": total_embedded,
                        "all_revision_checks_passed": all_checks_passed,
                        "v1_snapshot_preserved": history_preserved,
                    }
                finally:
                    await svc.stop()

            pdf_summary[baseline] = {
                "median_updates_ms": round(median(rev_elapsed), 2),
                **last_stats,
            }

            # Head-insertion boundary-cascade benchmark (measures FastCDC vs fixed window)
            head_ms_runs: list[float] = []
            head_stats: dict = {}
            for rep in range(repeats):
                svc = DeltaRAGService(_config(root / f"head_{baseline}_{rep}", baseline))
                await svc.start()
                try:
                    await _upsert_for_baseline(
                        svc,
                        baseline,
                        external_id="policy.md",
                        title="Policy",
                        text_content=v1_text,
                        valid_from=VALID_START,
                    )
                    receipt, elapsed_ms, embedded = await _upsert_for_baseline(
                        svc,
                        baseline,
                        external_id="policy.md",
                        title="Policy",
                        text_content=v2_text,
                        valid_from=VALID_START + timedelta(days=1),
                    )
                    summary = receipt.summary
                    head_ms_runs.append(elapsed_ms)
                    head_stats = {
                        "chunks_reused": summary.reused,
                        "chunks_shifted": summary.shifted,
                        "chunks_inserted": summary.inserted,
                        "chunks_expired": summary.expired,
                        "reuse_ratio": round(summary.reuse_ratio, 4),
                        "embedded_items": embedded,
                    }
                finally:
                    await svc.stop()

            head_edit_summary[baseline] = {
                "median_ms": round(median(head_ms_runs), 2),
                **head_stats,
            }

    return {
        "benchmark": "formal_incremental_baselines",
        "repeats": repeats,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "pdf_five_revisions": pdf_summary,
        "head_insertion_cascade": head_edit_summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    result = asyncio.run(run_baselines(repeats=args.repeats))
    payload = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
