"""Regression tests for the first-class naive rebuild and hash/CDC baseline suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parents[1] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

import run_formal_baselines


@pytest.mark.asyncio
async def test_formal_baselines_preserve_snapshots_and_separate_fastcdc_and_page_skip() -> None:
    result = await run_formal_baselines.run_baselines(repeats=1)
    pdf = result["pdf_five_revisions"]
    head = result["head_insertion_cascade"]

    for name in run_formal_baselines.BASELINES:
        assert pdf[name]["all_revision_checks_passed"] is True, name
        assert pdf[name]["v1_snapshot_preserved"] is True, name

    # Page skip sharply reduces reparsed pages relative to both naive rebuild and hash/CDC-only.
    assert pdf["deltarag_incremental"]["update_pages_skipped"] > 0
    assert pdf["deltarag_incremental"]["update_pages_reparsed"] < pdf["fastcdc_hash_only"]["update_pages_reparsed"]
    assert pdf["deltarag_incremental"]["update_embedded_items"] < pdf["naive_full_rebuild"]["update_embedded_items"]

    # On a head-insertion edit, FastCDC preserves far more chunks than a fixed sliding window.
    assert head["fastcdc_hash_only"]["reuse_ratio"] > head["hash_fixed_window"]["reuse_ratio"]
    assert head["deltarag_incremental"]["embedded_items"] < head["naive_full_rebuild"]["embedded_items"]
