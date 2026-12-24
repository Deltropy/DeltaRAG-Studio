"""Post-hoc evidence checks for DR-DEP-02H, downstream of the frozen replay.

No new locations, labels, actions or ranking. Use typed replay rows, not truthy
strings from a TSV. A zero denominator remains a count of zero, not a rate.
"""

import argparse
import json
import runpy
from collections import defaultdict
from pathlib import Path


def complete(row):
    """Stricter than the primary endpoint for core changes with a binding lead."""
    guard = row["vote"][1]
    return row["exact_alert"] and (guard == "D" or (guard in "IV" and row["covered"]))


def negative_origin(row):
    """Partition notifications by closest match to the selected observation."""
    if row["truth"] != "N":
        raise ValueError("expected a negative")
    if not row["alert"]:
        if row["verified_hold"] or row["verified_quiet"]:
            return "verified_silent"
        return "unverified_silent"
    if row["exact_alert"]:
        return "exact_range"
    if row["state"] == "alert":
        return "same_source_not_exact"
    if not row["other_alert"]:
        raise ValueError("unattributed alert")
    return "other_source_only"


def split_negatives(rows):
    groups = {
        key: []
        for key in (
            "exact_range",
            "same_source_not_exact",
            "other_source_only",
            "verified_silent",
            "unverified_silent",
        )
    }
    for row in rows:
        if row["truth"] == "N":
            groups[negative_origin(row)].append(row["id"])
    return {k: sorted(v) for k, v in groups.items()}


def evidence(rows, fields):
    """Is a negative alert associated with an unmatched enclosing paragraph?"""
    positive = [r for r in rows if r["truth"] == "Y"]
    one_sided = []
    for row in rows:
        if row["truth"] != "N" or not row["exact_alert"]:
            continue
        hit = fields[row["key"]][row["doc"]]["refined"]
        if not hit["body"] and hit["lead_delta"] and hit["lead"].count(None) == 1:
            one_sided.append(row["id"])
    return {
        "positive": len(positive),
        "primary": sum(r["exact_alert"] for r in positive),
        "strict": sum(complete(r) for r in positive),
        "lost_under_strict": sorted(
            r["id"] for r in positive if r["exact_alert"] and not complete(r)
        ),
        "negative_partition": split_negatives(rows),
        "negative_lead_only_with_one_endpoint": sorted(one_sided),
    }


def paired_time(events, local):
    """Drop one selected source at a time; no re-planning on retained samples."""
    by_key = {r["key"]: r for r in local}
    keys = {r["key"] for r in events}
    if len(by_key) != len(local) or len(keys) != len(events) or set(by_key) != keys:
        raise ValueError("unpaired local and event observations")
    positive = [r for r in events if r["truth"] == "Y"]
    for row in events:
        other = by_key[row["key"]]
        if any(row[k] != other[k] for k in ("id", "vote", "truth", "doc", "scene", "panel")):
            raise ValueError("inconsistent paired observation")

    def retained(excluded):
        subset = [r for r in positive if r["doc"] != excluded]
        return {
            "positive": len(subset),
            "local_exact": sum(by_key[r["key"]]["exact_alert"] for r in subset),
            "event_exact": sum(r["exact_alert"] for r in subset),
        }

    sources = sorted({r["doc"] for r in positive})
    return {
        "full": retained(None),
        "drop_source": {doc: retained(doc) for doc in sources},
        "gained": sorted(
            r["id"] for r in positive if r["exact_alert"] and not by_key[r["key"]]["exact_alert"]
        ),
        "lost": sorted(
            r["id"] for r in positive if not r["exact_alert"] and by_key[r["key"]]["exact_alert"]
        ),
        "negative_partition": split_negatives(events),
    }


def audit(observations, rows):
    """Consume the original, adjudicated decisions. Keep the stress arm separate."""
    fields = {obs["key"]: obs["h"] for obs in observations}
    if len(fields) != len(observations):
        raise ValueError("duplicate observation")
    direct = defaultdict(list)
    times = defaultdict(lambda: {"Event": [], "Local": []})
    seen = set()
    for row in rows:
        if row["scene"] == "direct" and row["arm"] == "Scope":
            if row["key"] in seen:
                raise ValueError("duplicate Scope row")
            seen.add(row["key"])
            direct[row["panel"]].append(row)
        elif row["scene"] in {"existing", "pending", "new"} and row["arm"] in {"Local", "Event"}:
            times[(row["panel"], row["scene"])][row["arm"]].append(row)
    if seen != set(fields):
        raise ValueError("unpaired Scope and observation keys")
    out = {
        "direct": {panel: evidence(group, fields) for panel, group in direct.items()},
        "timing": {},
    }
    for (panel, scene), pair in times.items():
        out["timing"].setdefault(panel, {})[scene] = paired_time(pair["Event"], pair["Local"])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write diagnostic JSON instead of stdout")
    args = parser.parse_args()
    replay = runpy.run_path(str(Path(__file__).with_name("run_dr_dep_02h.py")))
    inputs = replay["load"]()
    _, rows = replay["study"](*inputs)
    result = json.dumps(audit(inputs[1], rows), indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf-8")
    else:
        print(result)


if __name__ == "__main__":
    main()
