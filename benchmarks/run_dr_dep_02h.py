"""DR-DEP-02H: offline exact-evidence and queue replay, not a production engine."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from itertools import groupby
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parent / "evidence/dr-dep-02h"
ARMS = ("G", "Section", "Path", "Body", "AllLead", "Scope", "Lock", "Local", "Event")
TIMES = ("existing", "pending", "new")
SCENES = ("direct", *TIMES, "override")
LIMITS = (0, 5, 10, 20)
ROLES = frozenset("PSMLRFO?")


def disposition(arm, scene, role):
    """No date inference from a generic reference to a contract."""
    if scene == "direct" or arm not in {"Event", "Local", "Lock"}:
        return "open"
    if role == "?":
        return "review"
    if role == "F":
        return "hold"
    if arm == "Lock":
        return "open" if role == "O" else "hold"
    if scene == "override":
        # Conditional stress only: the governing adjustment is assumed applicable.
        if arm == "Event":
            return "open"
        scene = "existing"
    if role == "P" and scene != "new":
        return "hold"
    if role in {"S", "M", "L"} and scene == "existing":
        return "hold"
    return "open"


def act(signal, arm, scene):
    """One document decision; no panel, focus, provenance, ranges or labels as input."""
    if arm == "Section":
        changed = signal["parent"]
        return {"state": "alert" if changed else "quiet", "rank": 3 if changed else 0, "hits": []}
    field = signal["literal" if arm == "Path" else "refined"]
    role = signal["clock"] if arm == "Local" or not field else field["clock"]
    mode = disposition(arm, scene, role)
    if not field:
        # Neither a calendar nor a part match can certify an unlocated field.
        return {"state": "review", "rank": 1, "hits": [], "role": role}
    delta = field["body"]
    if arm == "AllLead":
        delta |= field["raw_lead"]
    elif arm not in {"Body", "Path"}:
        delta |= field["lead_delta"]
    state = mode if mode != "open" else "alert" if delta else "quiet"
    rank = 2 if state == "review" else 0
    if state == "alert":
        rank = 4 if field["by"] in {"path", "head", "term"} else 3
    hit = {
        "at": field["at"],
        "lead": field["lead"],
        "flag": state == "alert",
        "by": field["by"],
    }
    return {"state": state, "rank": rank, "hits": [hit], "role": role}


def plan(observations, arm, scene):
    """Order once per unchanged A and window, before any join with the ballots."""
    if arm not in ARMS or scene not in SCENES:
        raise ValueError("unknown arm or scene")
    jobs = {}
    for row in observations:
        key = row["key"]
        if key in jobs:
            raise ValueError("duplicate observation")
        docs = (
            row["g"]
            if arm == "G"
            else {d: act(signal, arm, scene) for d, signal in row["h"].items()}
        )
        rank = max((d["rank"] for d in docs.values()), default=0)
        jobs[key] = {"docs": docs, "rank": rank}
    queue = sorted((k for k, j in jobs.items() if j["rank"]), key=lambda k: (-jobs[k]["rank"], k))
    return jobs, queue


TIMED = {"clock", "return_time", "matched"}
VIEWS = ("56", "61", "62", "decision")
NAMES = ("old", "both")


def timed(task):
    return task["panel"] in TIMED


def stress(task):
    """Filter only for reporting, never for locating, acting or prioritizing."""
    return (
        timed(task)
        and task["window"] == "2025-10-01"
        and task["family"]
        in {
            "report",
            "workforce",
            "integrity",
            "debar",
            "accounting",
            "bonds",
            "supplies",
            "pricing",
            "purchase",
            "limits",
        }
    )


def ballot(row, phase, view="decision"):
    if view not in VIEWS or phase not in NAMES:
        raise ValueError("bad view")
    if view != "decision":
        return row[f"{phase}_{view}"]
    x, y, verdict = (row[f"{phase}_{k}"] for k in ("56", "61", "judge"))
    if bool(verdict) != (x != y):
        raise ValueError("judge must resolve disagreements only")
    return verdict or x


def target(ref, code):
    return ref["targets"][int(code[0]) - 1] if code[0] in "12" else None


def check_label(task, ref, code, both):
    if len(code) != (8 if both else 4):
        raise ValueError("wrong label length")
    s, g, role, roll = code[:4]
    time = timed(task)
    if s == "X":
        return code[1:] == "-" * (len(code) - 1)
    if s == "U":
        expected = "U???" if time else "U?--"
        return code == expected + (("????" if time else "?---") if both else "")
    if s not in "12" or int(s) > len(ref["targets"]) or g not in "IVD?":
        return False
    has_lead = all(v is not None for v in target(ref, code)["lead"])
    if not has_lead and g in "IV":
        return False
    if time:
        if role not in ROLES - {"R"} or roll not in "YN?":
            return False
    elif role + roll != "--":
        return False
    if not both:
        return True
    effect, outcomes = code[4], code[5:]
    if effect not in "CGBE?" or (not has_lead and effect in "GB"):
        return False
    if time:
        return set(outcomes) <= set("YN?") and (effect != "E" or outcomes == "NNN")
    return outcomes == "---"


def index(rows, field):
    items = {r[field]: r for r in rows}
    if not items or len(items) != len(rows):
        raise ValueError(f"empty or duplicate {field}")
    return items


def join(tasks, observations, refs, votes):
    by_key = index(tasks, "key")
    by_id = index(votes, "id")
    if set(by_key) != set(index(observations, "key")) or set(by_key) != set(index(refs, "key")):
        raise ValueError("task/observation/reference mismatch")
    if set(by_id) != set(index(refs, "id")):
        raise ValueError("vote/reference mismatch")
    samples = []
    for ref in refs:
        task, row = by_key[ref["key"]], by_id[ref["id"]]
        targets = ref["targets"]
        if len(targets) not in (1, 2) or len(index(targets, "doc")) != len(targets):
            raise ValueError("ambiguous reference list")
        for phase in NAMES:
            for view in VIEWS:
                if not check_label(task, ref, ballot(row, phase, view), phase == "both"):
                    raise ValueError(f"invalid {phase}/{view} vote for {row['id']}")
        samples.append((task, ref, row))
    return samples


def agreement(pairs):
    n = len(pairs)
    if not n:
        return {"n": 0, "equal": 0, "kappa": None}
    left, right = (Counter(col) for col in zip(*pairs))
    equal = sum(a == b for a, b in pairs)
    chance = sum(v * right[k] for k, v in left.items())
    return {
        "n": n,
        "equal": equal,
        "kappa": round((n * equal - chance) / (n * n - chance), 4) if n * n > chance else None,
    }


def panel_votes(samples):
    def pairs(phase, which, *, only_time=False, selected=False):
        values = []
        for task, _, row in samples:
            x, y = (ballot(row, phase, view) for view in ("56", "61"))
            if only_time and not timed(task):
                continue
            if selected and not (x[0] == y[0] and x[0] in "12"):
                continue
            values.append((which(x), which(y)))
        return agreement(values)

    rows = [r for _, _, r in samples]
    disputes = {p: {r["id"] for r in rows if r[f"{p}_judge"]} for p in NAMES}
    return {
        "old_source": pairs("old", lambda c: c[0]),
        "old_guard_same_source": pairs("old", lambda c: c[1], selected=True),
        "old_event_same_source": pairs("old", lambda c: c[2], only_time=True, selected=True),
        "old_full": pairs("old", str),
        "both_full": pairs("both", str),
        "both_source_effect": pairs("both", lambda c: c[0] + c[4]),
        "both_schedule": pairs("both", lambda c: c[5:], only_time=True),
        "disputes": {k: len(v) for k, v in disputes.items()},
        "either": len(disputes["old"] | disputes["both"]),
        "judge_vs_independent_62": {
            phase: sum(
                r[f"{phase}_judge"] != r[f"{phase}_62"] for r in rows if r["id"] in disputes[phase]
            )
            for phase in NAMES
        },
        "old_vs_both": {
            view: sum(ballot(r, "old", view) != ballot(r, "both", view)[:4] for r in rows)
            for view in VIEWS
        },
    }


def truth(code, scene):
    if code[0] in "XU":
        return code[0]
    if scene in {"direct", "override"}:
        return {"E": "N", "?": "?"}.get(code[4], "Y")
    return code[5 + TIMES.index(scene)]


def budget_points(jobs, queue, relevant, limits=LIMITS):
    """Support and expectation under uniform ties, not confidence intervals."""
    blocks = [list(items) for _, items in groupby(queue, key=lambda k: jobs[k]["rank"])]
    out = {}
    for label, limit in [(str(k), k) for k in limits] + [("all", len(queue))]:
        used = low = high = 0
        mean = 0.0
        for group in blocks:
            n = len(group)
            taken = min(n, limit - used)
            hits = sum(k in relevant for k in group)
            low += max(0, taken - n + hits)
            high += min(taken, hits)
            mean += taken * hits / n
            used += taken
        out[label] = {
            "used": used,
            "hits": sum(k in relevant for k in queue[:limit]),
            "min": low,
            "mean": round(mean, 4),
            "max": high,
        }
    return out


def audit_row(sample, job, arm, scene, view="decision"):
    """No partial-credit field matches. A caught sibling is not a caught target."""
    task, ref, votes = sample
    code = ballot(votes, "both", view)
    sel = target(ref, code)
    doc = sel["doc"] if sel else None
    docs = job["docs"]
    action = docs.get(doc, {})
    state = action.get("state", "missing" if doc else "-")
    truth_value = truth(code, scene)
    hits = [h for h in action.get("hits", []) if h["at"] == sel["body"]] if sel else []
    found = len(hits) == 1
    covered = found and all(
        lead is None or hits[0]["lead"][i] == lead for i, lead in enumerate(sel["lead"])
    )
    proof = covered if code[4] in "GB" else found
    exact_alert = state == "alert" and proof and hits[0]["flag"]
    alerts = {d for d, a in docs.items() if a["state"] == "alert"}
    resolved = found and (code[1] == "D" or (code[1] in "IV" and covered))
    return {
        "id": ref["id"],
        "key": task["key"],
        "panel": task["panel"],
        "family": task["family"],
        "window": task["window"],
        "arm": arm,
        "scene": scene,
        "vote": code,
        "truth": truth_value,
        "doc": doc or "-",
        "state": state,
        "strategy": hits[0]["by"] if found else "-",
        "role": action.get("role", "-"),
        "rank": job["rank"],
        "recognized": bool(action),
        "core": found,
        "covered": covered,
        "alert": bool(alerts),
        "exact_alert": exact_alert,
        "review": any(a["state"] == "review" for a in docs.values()),
        "other_alert": bool(doc and alerts - {doc}),
        "verified_quiet": resolved and state == "quiet" and job["rank"] == 0,
        "verified_hold": resolved and state == "hold" and job["rank"] == 0,
    }


def counts(rows):
    yes = [r for r in rows if r["truth"] == "Y"]
    no = [r for r in rows if r["truth"] == "N"]
    chosen = [r for r in rows if r["doc"] != "-"]
    lead = [r for r in chosen if r["vote"][1] in "IV"]
    return {
        "n": len(rows),
        "positive": len(yes),
        "negative": len(no),
        "unknown": sum(r["truth"] in "U?" for r in rows),
        "unrelated": sum(r["truth"] == "X" for r in rows),
        "ungraded_alert": sum(r["truth"] in "U?X" and r["alert"] for r in rows),
        "chosen": len(chosen),
        "missing_source": sum(not r["recognized"] for r in chosen),
        "core": sum(r["core"] for r in chosen),
        "requires_lead": len(lead),
        "lead_covered": sum(r["covered"] for r in lead),
        "other_source_alert": sum(r["other_alert"] for r in chosen),
        "source_tp": sum(r["state"] == "alert" for r in yes),
        "exact_tp": sum(r["exact_alert"] for r in yes),
        "fp": sum(r["alert"] for r in no),
        "verified_negative_quiet": sum(r["verified_quiet"] for r in no),
        "verified_negative_hold": sum(r["verified_hold"] for r in no),
        "positive_held": sum(r["state"] == "hold" for r in yes),
        "positive_review": sum(r["state"] == "review" for r in yes),
        "positive_quiet": sum(r["state"] == "quiet" for r in yes),
        "positive_missing": sum(r["state"] == "missing" for r in yes),
        "jobs": sum(r["rank"] > 0 for r in rows),
        "alerts": sum(r["alert"] for r in rows),
        "reviews": sum(r["review"] for r in rows),
    }


def clusters(rows, refs):
    """Collapse positives by the originating document, window and affected span."""
    groups = {}
    for r in rows:
        if r["truth"] != "Y":
            continue
        sel = target(refs[r["key"]], r["vote"])
        cause = r["vote"][4]
        affected = sel["lead"] if cause == "G" else sel["body"]
        key = (sel["doc"], r["window"], "parent" if cause == "G" else "body", str(affected))
        groups.setdefault(key, []).append(r["exact_alert"])
    return {
        "positive_spans": len(groups),
        "all_exact": sum(all(v) for v in groups.values()),
        "any_exact": sum(any(v) for v in groups.values()),
        "largest": max(map(len, groups.values()), default=0),
    }


def summary(rows, jobs, queue, refs):
    keys = {r["key"] for r in rows}
    subset = [k for k in queue if k in keys]
    source = {r["key"] for r in rows if r["truth"] == "Y" and r["state"] in {"alert", "review"}}
    exact = {r["key"] for r in rows if r["truth"] == "Y" and r["exact_alert"]}
    return {
        **counts(rows),
        "clusters": clusters(rows, refs),
        "source_budget": budget_points(jobs, subset, source),
        "exact_budget": budget_points(jobs, subset, exact),
    }


def scenarios(task):
    yield "direct"
    if timed(task):
        yield from TIMES
    if stress(task):
        yield "override"


def event_diagnostics(samples, observations):
    """Assess event and continuing-term language separately, against OLD judgements."""
    obs = index(observations, "key")
    tags = Counter()
    rolls = Counter()
    for task, ref, row in samples:
        if not timed(task):
            continue
        old = ballot(row, "old")
        sel = target(ref, old)
        if not sel:
            continue
        signal = obs[ref["key"]]["h"].get(sel["doc"])
        event = signal["clock"] if signal else "-"
        field = signal.get("refined") if signal else None
        continuing = "-" if not field else "Y" if field["clock"] == "R" else "N"
        tags[f"{old[2]}:{event}"] += 1
        rolls[f"{old[3]}:{continuing}"] += 1
    return {"role_gold_pred": dict(tags), "roll_gold_pred": dict(rolls)}


def time_patterns(samples, audit):
    """Score a triple jointly. No missing document gets credit for three quiet slots."""
    out = {}
    for task, ref, row in samples:
        if not timed(task):
            continue
        code = ballot(row, "both")
        schedule = code[5:]
        group = task["panel"]
        if group == "return_time":
            group = task["family"]
        item = out.setdefault(group, {"schedules": Counter(), "complete": 0, "arms": {}})
        item["schedules"][schedule] += 1
        if not set(schedule) <= {"Y", "N"}:
            continue
        item["complete"] += 1
        for arm in ARMS:
            series = [audit[(ref["key"], arm, sc)] for sc in TIMES]
            predicted = "".join(
                "Y"
                if r["exact_alert"]
                else "N"
                if r["verified_quiet"] or r["verified_hold"]
                else "?"
                for r in series
            )
            arm_info = item["arms"].setdefault(arm, {"exact": 0, "transitions": Counter()})
            arm_info["exact"] += int(predicted == schedule)
            arm_info["transitions"][f"{schedule}:{predicted}"] += 1
    return out


def paired(samples, audit):
    """Cross-window test: identical A coordinates; check text identity in raw rebuild."""
    pairs = {}
    for task, ref, _ in samples:
        key = task["anchor"], str(task["ranges"])
        pairs.setdefault(key, []).append((task["window"], ref["key"], task["family"]))
    out = {}
    for pair in pairs.values():
        if len(pair) < 2:
            continue
        (earlier, before, family), (later, after, family2) = sorted(pair)
        if family2 != family or earlier == later:
            raise ValueError("window pairing mismatch")
        result = out.setdefault(family, {"n": 0, "truth": Counter(), "arms": {}})
        result["n"] += 1
        answer = "".join(audit[(k, "Scope", "direct")]["truth"] for k in (before, after))
        result["truth"][answer] += 1
        for arm in ARMS:
            items = [audit[(k, arm, "direct")] for k in (before, after)]
            predicted = "".join(
                "Y" if r["exact_alert"] else "N" if r["verified_quiet"] else "?" for r in items
            )
            res = result["arms"].setdefault(arm, {"both_exact": 0, "pairs": Counter()})
            res["pairs"][f"{answer}:{predicted}"] += 1
            res["both_exact"] += int(set(answer) <= {"Y", "N"} and predicted == answer)
    return out


def study(tasks, observations, refs, votes):
    # All queues are fixed even if the caller substitutes different labels.
    plans = {(arm, sc): plan(observations, arm, sc) for arm in ARMS for sc in SCENES}
    samples = join(tasks, observations, refs, votes)
    indexed = index(refs, "key")
    report = {"ai": panel_votes(samples), "events": event_diagnostics(samples, observations)}
    audit = {}
    panels = {}
    sensitivity = {}
    for name in sorted({task["panel"] for task in tasks}):
        group = [s for s in samples if s[0]["panel"] == name]
        results = panels[name] = {}
        for sc in SCENES:
            eligible = [s for s in group if sc in scenarios(s[0])]
            if not eligible:
                continue
            arms = results[sc] = {}
            for arm in ARMS:
                jobs, queue = plans[(arm, sc)]
                rows = [audit_row(s, jobs[s[0]["key"]], arm, sc) for s in eligible]
                for r in rows:
                    audit[(r["key"], arm, sc)] = r
                arms[arm] = summary(rows, jobs, queue, indexed)
                if arm in {"G", "Scope", "Event"}:
                    sens = sensitivity.setdefault(name, {}).setdefault(sc, {}).setdefault(arm, {})
                    for view in VIEWS:
                        alt = [audit_row(s, jobs[s[0]["key"]], arm, sc, view) for s in eligible]
                        nums = counts(alt)
                        sens[view] = {
                            k: nums[k]
                            for k in (
                                "positive",
                                "exact_tp",
                                "negative",
                                "fp",
                                "positive_held",
                                "core",
                                "chosen",
                            )
                        }
    report.update(
        panels=panels,
        sensitivity=sensitivity,
        time_patterns=time_patterns(samples, audit),
        paired=paired(samples, audit),
    )
    return report, sorted(audit.values(), key=lambda r: (r["id"], r["scene"], r["arm"]))


# Exact offline replay depends on these public files, not on private review packets.
PINNED = {
    "catalog.json": "00b5eab9aa2b7977e55f002c7c3c1a6780347eb9a36fa7c26ad33c0b27156775",
    "references.jsonl": "404b2d9552a10b7e45fe908cc4f692d5d0d49d1db7ca2510d36620e0f8336475",
    "sources.tsv": "3f98b890321595fcac8de6d3a3c4432653397f86f1406c5d101ff9ecf34c1815",
    "protocol.md": "6bb5dbde8bb4aea4b1a76b8139168cc4b2adf6577e48516b59dc37249c71725c",
    "observations.jsonl": "06d1c3fa0cf0e7714a2936da1df4bc2030d48b3ed7d7c27c6c2b94027b6cc41a",
    "votes.tsv": "612c67b4730fcfc288520bb99869b6d76adf3d2cce9ff90035ff270bb627258d",
}


def load(evidence=EVIDENCE):
    blobs = {}
    for name, checksum in PINNED.items():
        data = (evidence / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(f"evidence drift: {name}")
        blobs[name] = data

    def lines(name):
        return [json.loads(line) for line in blobs[name].splitlines()]

    tasks = json.loads(blobs["catalog.json"])["tasks"]
    votes = list(csv.DictReader(blobs["votes.tsv"].decode().splitlines(), delimiter="\t"))
    return tasks, lines("observations.jsonl"), lines("references.jsonl"), votes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write metrics JSON")
    parser.add_argument("--audit", type=Path, help="write one row per eligible task/arm/scene")
    args = parser.parse_args()
    report, audit = study(*load())
    if args.output:
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    if args.audit:
        with args.audit.open("w", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, list(audit[0]), delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(audit)
    print("DR-DEP-02H AI ballots:", json.dumps(report["ai"], sort_keys=True))
    for name, scenes in report["panels"].items():
        for scene, arms in scenes.items():
            for arm in (
                ("G", "Path", "Body", "AllLead", "Scope")
                if scene == "direct"
                else ("Lock", "Local", "Event")
            ):
                m = arms[arm]
                print(
                    f"{name}/{scene}/{arm} n={m['n']} core={m['core']}/{m['chosen']} "
                    f"exact={m['exact_tp']}/{m['positive']} FP={m['fp']}/{m['negative']} "
                    f"held+={m['positive_held']} jobs={m['jobs']} exact@10={m['exact_budget']['10']['hits']}"
                )


if __name__ == "__main__":
    main()
