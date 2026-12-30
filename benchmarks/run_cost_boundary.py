"""Scan incremental-vs-rebuild cost ratio across (change_fraction x layout_drift)."""

from __future__ import annotations

import argparse
import asyncio
import json
import platform
import time
from datetime import timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pymupdf
from stage0_checks import COLLECTION, VALID_START

from deltarag.config import DeltaRAGConfig
from deltarag.engine.service import DeltaRAGService
from deltarag.models import DiffReceipt
from deltarag.providers.base import ModalInput

DEFAULT_FRACTIONS = (0.02, 0.10, 0.25, 0.50, 0.80, 1.00)
DRIFT_MODES = ("none", "shift", "reflow")
EMBED_COST_MS_PROFILES = (0.0, 1.0, 5.0)


def _render_pdf(
    path: Path,
    *,
    num_pages: int,
    changed_pages: set[int],
    drift: str,
    version: int,
) -> None:
    """Create a deterministic multi-page PDF with controlled edits and layout drift."""
    with pymupdf.open() as doc:
        if drift == "shift" and version > 1:
            cover = doc.new_page()
            cover.insert_text((50, 72), "0. Revision cover sheet", fontsize=20)
            cover.insert_text(
                (50, 115),
                "Inserted revision summary shifting all subsequent physical page numbers by one.",
            )
        for idx in range(1, num_pages + 1):
            page = doc.new_page()
            y_offset = 18 if (drift == "reflow" and version > 1) else 0
            page.insert_text((50, 72 + y_offset), f"{idx}. Policy section {idx}", fontsize=18)
            body = (
                f"Section {idx} baseline operating procedure and audit requirement."
                if idx not in changed_pages
                else f"Section {idx} REVISED v{version} threshold value {idx * 17 + version} days."
            )
            page.insert_text((50, 115 + y_offset), body)
            if drift == "reflow" and version > 1:
                # Reflowing pagination alters page footers / wrapping across every page,
                # invalidating page-level fingerprints while keeping untouched clauses identical.
                page.insert_text((50, 760), f"Reflowed layout page {idx} of {num_pages} (rev {version})")
        doc.save(path, no_new_id=True)


def _make_config(directory: Path, *, incremental: bool) -> DeltaRAGConfig:
    directory.mkdir(parents=True, exist_ok=True)
    cfg = DeltaRAGConfig()
    cfg.lab.search_model_cache = False
    cfg.storage.backend = "sqlite"
    cfg.storage.sqlite_path = str(directory / "index.db")
    cfg.storage.cas_dir = str(directory / "blobs")
    cfg.models.embedding.provider = "mock"
    cfg.models.embedding.model = "cost-boundary-mock"
    cfg.models.reranker.provider = "none"
    cfg.parser.enable_page_skip = incremental
    return cfg


async def _run_arm(
    directory: Path,
    v1_path: Path,
    v2_path: Path,
    *,
    incremental: bool,
) -> dict[str, float | int]:
    svc = DeltaRAGService(_make_config(directory, incremental=incremental))
    await svc.start()
    try:
        await svc.upsert_file(
            collection_name=COLLECTION,
            external_id="boundary.pdf",
            title="Boundary Manual",
            file_path=v1_path,
            valid_from=VALID_START,
        )
        batches: list[list[ModalInput]] = []
        original_embed = svc.embedder.embed_items

        async def counted_embed(items: list[ModalInput]) -> list[list[float]]:
            batches.append(items)
            return await original_embed(items)

        t2 = VALID_START + timedelta(days=1)
        if incremental:
            with patch.object(svc.embedder, "embed_items", new=counted_embed):
                start = time.perf_counter()
                receipt: DiffReceipt = await svc.upsert_file(
                    collection_name=COLLECTION,
                    external_id="boundary.pdf",
                    title="Boundary Manual",
                    file_path=v2_path,
                    valid_from=t2,
                )
                elapsed_ms = (time.perf_counter() - start) * 1000.0
        else:
            collection = await svc.ensure_collection(COLLECTION)
            with (
                patch.object(svc.embedder, "embed_items", new=counted_embed),
                patch.object(svc.embedder, "model_name", "rebuild-sentinel"),
                patch.object(svc.storage, "get_cached_embeddings", return_value={}),
                patch.object(svc.storage, "put_cached_embeddings", return_value=None),
                patch.object(svc.diff_engine, "_two_stage_evolution_align", return_value=({}, [])),
            ):
                start = time.perf_counter()
                receipt = await svc.diff_engine.upsert(
                    collection=collection,
                    external_id="boundary.pdf",
                    title="Boundary Manual",
                    file_path=v2_path,
                    valid_from=t2,
                )
                elapsed_ms = (time.perf_counter() - start) * 1000.0

        embedded_items = sum(len(batch) for batch in batches)
        summary = receipt.summary
        pages_reparsed = max(summary.pages_total - summary.pages_skipped, 0)
        return {
            "elapsed_ms": round(elapsed_ms, 2),
            "pages_reparsed": pages_reparsed,
            "pages_skipped": summary.pages_skipped,
            "embedded_items": embedded_items,
            "chunks_reused": summary.reused,
            "chunks_shifted": summary.shifted,
            "chunks_inserted": summary.inserted,
            "chunks_expired": summary.expired,
            "reuse_ratio": round(summary.reuse_ratio, 4),
        }
    finally:
        await svc.stop()


async def scan_grid(
    *,
    num_pages: int = 50,
    fractions: tuple[float, ...] = DEFAULT_FRACTIONS,
    drifts: tuple[str, ...] = DRIFT_MODES,
    repeats: int = 2,
) -> dict:
    cells: list[dict] = []
    with TemporaryDirectory(prefix="deltarag-cost-boundary-") as tmp:
        root = Path(tmp)
        v1 = root / "v1.pdf"
        _render_pdf(v1, num_pages=num_pages, changed_pages=set(), drift="none", version=1)

        for drift in drifts:
            for frac in fractions:
                changed_count = max(1, min(num_pages, round(num_pages * frac)))
                changed_pages = set(range(1, changed_count + 1))
                v2 = root / f"v2_{drift}_{changed_count}.pdf"
                _render_pdf(
                    v2,
                    num_pages=num_pages,
                    changed_pages=changed_pages,
                    drift=drift,
                    version=2,
                )
                rebuild_runs = []
                inc_runs = []
                for rep in range(repeats):
                    rebuild_runs.append(
                        await _run_arm(
                            root / f"rb_{drift}_{changed_count}_{rep}",
                            v1,
                            v2,
                            incremental=False,
                        )
                    )
                    inc_runs.append(
                        await _run_arm(
                            root / f"inc_{drift}_{changed_count}_{rep}",
                            v1,
                            v2,
                            incremental=True,
                        )
                    )

                rb_ms = round(median(r["elapsed_ms"] for r in rebuild_runs), 2)
                inc_ms = round(median(r["elapsed_ms"] for r in inc_runs), 2)
                rb_embed = int(rebuild_runs[0]["embedded_items"])
                inc_embed = int(inc_runs[0]["embedded_items"])
                wall_ratio = round(inc_ms / rb_ms, 3) if rb_ms > 0 else 0.0
                embed_ratio = round(inc_embed / rb_embed, 3) if rb_embed > 0 else 0.0

                projected_ratios = {}
                for c_embed in EMBED_COST_MS_PROFILES:
                    proj_rb = rb_ms + rb_embed * c_embed
                    proj_inc = inc_ms + inc_embed * c_embed
                    projected_ratios[f"embed_{c_embed:g}ms"] = (
                        round(proj_inc / proj_rb, 3) if proj_rb > 0 else 0.0
                    )

                cells.append(
                    {
                        "layout_drift": drift,
                        "change_fraction": frac,
                        "changed_pages": changed_count,
                        "num_pages": num_pages,
                        "rebuild_ms": rb_ms,
                        "incremental_ms": inc_ms,
                        "wall_cost_ratio": wall_ratio,
                        "incremental_loses_wall": wall_ratio >= 1.0,
                        "rebuild_embedded_items": rb_embed,
                        "incremental_embedded_items": inc_embed,
                        "embedding_cost_ratio": embed_ratio,
                        "pages_reparsed_incremental": int(inc_runs[0]["pages_reparsed"]),
                        "pages_skipped_incremental": int(inc_runs[0]["pages_skipped"]),
                        "reuse_ratio_incremental": float(inc_runs[0]["reuse_ratio"]),
                        "projected_total_cost_ratio": projected_ratios,
                    }
                )

    losing_regions: dict[str, list[float]] = {}
    for drift in drifts:
        losing_regions[drift] = [
            cell["change_fraction"]
            for cell in cells
            if cell["layout_drift"] == drift and cell["incremental_loses_wall"]
        ]

    return {
        "benchmark": "cost_boundary_scan",
        "num_pages": num_pages,
        "repeats": repeats,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "embedder": "mock (wall time excludes remote embedding latency; projected_total_cost_ratio models 0/1/5 ms per item)",
        "cells": cells,
        "wall_losing_change_fractions": losing_regions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=50)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    result = asyncio.run(scan_grid(num_pages=args.pages, repeats=args.repeats))
    payload = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload)


if __name__ == "__main__":
    main()
