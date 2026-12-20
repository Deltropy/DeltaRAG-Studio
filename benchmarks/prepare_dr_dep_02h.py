"""DR-DEP-02H: rebuild observations offline from pinned eCFR responses and #79.

This process must not need ballots to predict. Load reference intervals only after
both systems finish. On a normal run require byte-identical public observations.
"""

import argparse
import csv
import hashlib
import json
import re
import runpy
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence/dr-dep-02h"
PRIOR = {
    "dr_dep_02g_locator.py": "28e9a4427d43e646f2287f9b1cef0e30d20cc8ef3322526471f220ad10a638f4",
    "run_dr_dep_02g.py": "2851683742746324006862bdb583aeebd5defc482776401865917101b9e5a4d0",
}
API = "https://www.ecfr.gov/api/versioner/v1/full/"
FILE = re.compile(r"(part-|t)(\d+)-([\w.-]+)-(\d{4}-\d{2}-\d{2})\.xml")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(value, *, sort=False):
    return json.dumps(value, ensure_ascii=False, sort_keys=sort, separators=(",", ":")).encode()


def extract(raw):
    table = {}
    for section in ElementTree.fromstring(raw).iter("DIV8"):
        if section.get("TYPE") != "SECTION":
            continue
        key = section.attrib["N"]
        if key in table:
            raise ValueError("ambiguous section")
        table[key] = [" ".join("".join(node.itertext()).split()) for node in section.iter("P")]
    return table


def load_sources(folder, manifest):
    tables = {}
    for entry in manifest:
        name = entry["file"]
        m = FILE.fullmatch(name)
        if not m or name in tables:
            raise ValueError("invalid or duplicate filename")
        kind, title, label, day = m.groups()
        param = "section" if kind == "t" else "part"
        if entry["url"] != f"{API}{day}/title-{title}.xml?{param}={label}":
            raise ValueError(f"wrong archive URL: {name}")
        raw = (folder / name).read_bytes()
        if digest(raw) != entry["sha256"]:
            raise ValueError(f"archive byte drift: {name}")
        table = extract(raw)
        if digest(encode(table, sort=True)) != entry["text_sha256"]:
            raise ValueError(f"paragraph drift: {name}")
        tables[name] = table
    return tables


def pair(tables, doc, files, dates):
    title, section = doc.split(" CFR ")
    if (
        len(files) != 2
        or len(dates) != 2
        or date.fromisoformat(dates[0]) >= date.fromisoformat(dates[1])
    ):
        raise ValueError("expected two ordered snapshots")
    result = []
    for file, day in zip(files, dates):
        m = FILE.fullmatch(file)
        if not m or (m[2], m[4]) != (title, day):
            raise ValueError("title or date mismatch")
        if m[3] != (section if m[1] == "t" else section.split(".")[0]):
            raise ValueError("file does not cover section")
        seq = tables[file][section]
        if not seq or not all(seq):
            raise ValueError("incomplete paragraph sequence")
        result.append(seq)
    return tuple(result)


def slice_text(rows, bounds, lead=None):
    i, j = bounds
    if not 0 <= i < j <= len(rows) or (lead is not None and not 0 <= lead < i):
        raise ValueError("empty or invalid paragraph range")
    return (rows[lead] + "\n" if lead is not None else "") + "\n".join(rows[i:j])


def inputs(tables, catalog):
    registries = {}
    for day, window in catalog["windows"].items():
        if day != window["dates"][1] or not window["pool"]:
            raise ValueError("bad window")
        registries[day] = {
            doc: pair(tables, doc, files, window["dates"]) for doc, files in window["pool"].items()
        }
    seen = set()
    for task in catalog["tasks"]:
        doc, files, ranges = task["anchor"], task["files"], task["ranges"]
        window = task["window"]
        days = catalog["windows"][window]["dates"]
        excerpts = [
            slice_text(rows, span)
            for rows, span in zip(pair(tables, doc, files, days), ranges, strict=True)
        ]
        key = digest(encode([doc, files, ranges, days, excerpts[0]]))[:16]
        if key in seen or key != task["key"] or excerpts[0] != excerpts[1]:
            raise ValueError("changed, duplicated or misidentified anchor")
        seen.add(key)
        yield key, doc, excerpts[0], registries[window]


def convert(rows, offsets):
    """Translate exact #79 character spans to P boundaries, never round outwards."""
    if offsets is None:
        return None
    start, stop = offsets
    i = pos = 0
    for j, row in enumerate(rows):
        if pos == start:
            i = j
        elif pos < start < pos + len(row) + 1:
            break
        pos += len(row)
        if pos == stop and start < stop:
            return [i, j + 1]
        pos += 1
    raise ValueError("non-paragraph span")


def previous(text, registry, locate, act):
    g = locate(text, {d: tuple("\n".join(s) for s in p) for d, p in registry.items()})
    docs = {}
    for doc, signal in g["docs"].items():
        decision = act("Field+Time", signal, g["contract"])
        hits = []
        for n, hit in enumerate(signal["hits"]):
            at, lead = [], []
            for side, rows in enumerate(registry[doc]):
                at.append(convert(rows, hit["at"][side]))
                span = convert(rows, hit["lead"][side])
                if span is not None and span[1] != span[0] + 1:
                    raise ValueError("multi-paragraph lead")
                lead.append(None if span is None else span[0])
            hits.append({"at": at, "lead": lead, "flag": n in decision["flags"], "by": hit["by"]})
        docs[doc] = {"state": decision["state"], "rank": decision["rank"], "hits": hits}
    return docs


def pinned_scripts(folder):
    files = [folder / name for name in PRIOR]
    if any(digest(p.read_bytes()) != PRIOR[p.name] for p in files):
        raise ValueError("expected the two pinned #79 scripts")
    return runpy.run_path(str(files[0]))["locate"], runpy.run_path(str(files[1]))["act"]


def generate(records, locate, prior):
    obs = []
    for key, doc, text, registry in records:
        h = locate(doc, text, registry)
        g = previous(text, registry, *prior)
        reverse = dict(reversed(registry.items()))
        if locate(doc, text, reverse) != h or previous(text, reverse, *prior) != g:
            raise ValueError("registry order affects prediction")
        obs.append({"key": key, "h": h, "g": g})
    return b"".join(encode(row, sort=True) + b"\n" for row in obs)


def check_targets(tables, catalog, records, refs):
    counts = 0
    indexed = {k: m for k, _, _, m in records}
    if len(refs) != len(indexed) or set(indexed) != {r["key"] for r in refs}:
        raise ValueError("reference keys differ")
    for ref in refs:
        for target in ref["targets"]:
            pair_rows = indexed[ref["key"]][target["doc"]]
            for rows, span, lead, checksum in zip(
                pair_rows, target["body"], target["lead"], target["sha256"], strict=True
            ):
                if digest(slice_text(rows, span, lead).encode()) != checksum:
                    raise ValueError("reference drift")
                counts += 1
    aux = catalog["overlay"]
    if any(aux["doc"] in registry for registry in indexed.values()):
        raise ValueError("counterfactual leaked into registry")
    days = [FILE.fullmatch(name)[4] for name in aux["files"]]
    for rows in pair(tables, aux["doc"], aux["files"], days):
        if digest(rows[aux["index"]].encode()) != aux["hash"]:
            raise ValueError("changed overlay")
    return counts


def verify(folder, prior, *, evidence=EVIDENCE, write=False):
    with (evidence / "sources.tsv").open(encoding="utf-8", newline="") as fp:
        tables = load_sources(folder, csv.DictReader(fp, delimiter="\t"))
    catalog = json.loads((evidence / "catalog.json").read_bytes())
    records = list(inputs(tables, catalog))
    locate = runpy.run_path(str(ROOT / "dr_dep_02h_locator.py"))["locate"]
    data = generate(records, locate, pinned_scripts(prior))
    refs = [json.loads(row) for row in (evidence / "references.jsonl").read_bytes().splitlines()]
    count = check_targets(tables, catalog, records, refs)
    path = evidence / "observations.jsonl"
    if write:
        with path.open("xb") as fp:
            fp.write(data)
    if path.read_bytes() != data:
        raise ValueError("observation drift")
    return {
        "sources": len(tables),
        "tasks": len(records),
        "checked_endpoints": count,
        "sha256": digest(data),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml", type=Path)
    parser.add_argument("prior_benchmarks", type=Path)
    parser.add_argument("--write", action="store_true", help="one-time creation, never overwrite")
    args = parser.parse_args()
    print(json.dumps(verify(args.xml, args.prior_benchmarks, write=args.write)))
