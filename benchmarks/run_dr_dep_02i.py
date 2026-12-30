"""DR-DEP-02I: replay the six exposed AI panels. Never an authorization to ship."""

import json

from benchmarks import run_dr_dep_02c as c
from benchmarks import run_dr_dep_02d as d
from benchmarks import run_dr_dep_02e as e
from benchmarks import run_dr_dep_02f as f
from benchmarks import run_dr_dep_02g as g
from benchmarks import run_dr_dep_02h as h


def fraction(n, total):
    return f"{n}/{total}" if total else None


def deletion(rows):
    """Leave one source family out, without refitting. Null != a perfect score."""
    families = sorted({row["family"] for row in rows})
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("expected one non-empty panel, arm and scene with unique IDs")

    def score(group):
        pos = [r for r in group if r["truth"] == "Y"]
        neg = [r for r in group if r["truth"] == "N"]
        return {
            "exact": fraction(sum(r["exact_alert"] for r in pos), len(pos)),
            "fp": fraction(sum(r["alert"] for r in neg), len(neg)),
            "ungraded": len(group) - len(pos) - len(neg),
            "reviews": sum(r["review"] for r in group),
            "other_source": sum(r["other_alert"] for r in group),
        }

    return {
        "full": score(rows),
        "without": {
            family: score([r for r in rows if r["family"] != family]) for family in families
        },
    }


def report():
    baseline = c.report()["scores"]["I4"]["total"]
    challenge = d.report()["scores"]
    tri = e.report()["panels"]["02D"]["Tri"]["counts"]
    native = f.replay()["panels"]["paired"]["tracks"]["native"]["Tri"]
    transfer = g.study(*g.load())[0]["transfer"]["arms"]["Field"]
    latest, audit = h.study(*h.load())
    clock = latest["time_patterns"]["clock"]
    return {
        "evidence": "AI blind review / exposed development panels, not human holdout",
        "02C_I4": fraction(baseline["TP"], baseline["P"]),
        "02D": {arm: fraction(s["TP"], s["P"]) for arm, s in challenge.items()},
        "02E_replay_D": {
            "auto": fraction(tri["TP"], tri["changed"]),
            "review_only": fraction(tri["review_positive"], tri["changed"]),
        },
        "02F_paired_native_Tri": fraction(native["tp"], native["tp"] + native["fn"]),
        "02G_transfer_Field": fraction(transfer["exact_tp"], transfer["positive"]),
        "02H_direct_Scope": {
            panel: deletion(
                [
                    r
                    for r in audit
                    if r["panel"] == panel and r["arm"] == "Scope" and r["scene"] == "direct"
                ]
            )
            for panel in ("scope", "wide", "transfer")
        },
        "02H_scope_spans": latest["panels"]["scope"]["direct"]["Scope"]["clusters"],
        "02H_clock_complete_triples": {
            arm: fraction(clock["arms"][arm]["exact"], clock["complete"])
            for arm in ("Local", "Event")
        },
        # #73 requires a separate protocol and evidence; no production switch exists here.
        "decision": "HOLD",
        "not_established": [
            "independent family holdout and clustered power",
            "human double annotation and evidence agreement",
            "paired I2 / I3-D comparisons and measured review cost",
        ],
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
