"""Regression tests for the (change_fraction x layout_drift) cost-boundary benchmark."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCHMARKS = Path(__file__).resolve().parents[1] / "benchmarks"
if str(BENCHMARKS) not in sys.path:
    sys.path.insert(0, str(BENCHMARKS))

import run_cost_boundary


@pytest.mark.asyncio
async def test_cost_boundary_scan_shows_skip_on_local_edits_and_loss_on_full_reflow() -> None:
    result = await run_cost_boundary.scan_grid(
        num_pages=10,
        fractions=(0.10, 1.00),
        drifts=("none", "reflow"),
        repeats=1,
    )
    by_key = {(c["layout_drift"], c["change_fraction"]): c for c in result["cells"]}

    local_small = by_key[("none", 0.10)]
    assert local_small["pages_skipped_incremental"] >= 8
    assert local_small["incremental_embedded_items"] < local_small["rebuild_embedded_items"]

    full_reflow = by_key[("reflow", 1.00)]
    assert full_reflow["pages_skipped_incremental"] == 0
    assert full_reflow["pages_reparsed_incremental"] == 10
    assert full_reflow["embedding_cost_ratio"] >= 0.9
