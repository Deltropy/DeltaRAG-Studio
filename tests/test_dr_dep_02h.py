"""Synthetic boundary tests; none are AI labels or part of the research corpus."""

from copy import deepcopy

import pytest

from benchmarks import audit_dr_dep_02h as post
from benchmarks import dr_dep_02h_locator as loc
from benchmarks import prepare_dr_dep_02h as prep
from benchmarks import run_dr_dep_02h as bench

DOC = "9 CFR 88.12"
A = "9 CFR 22.1"
OLD = ["(a) Except red crates—", "(1) Pack fruit.", "(2) Check tags.", "(b) Record weight."]
CITE = "See § 88.12(a)(1)"


def hit(new, old=OLD, text=CITE):
    return loc.locate(A, text, {DOC: (old, new)})[DOC]


def test_parent_can_change_while_child_does_not():
    new = ["(a) Except blue crates—", *OLD[1:]]
    signal = hit(new)
    field = signal["refined"]
    assert field["at"] == [[1, 2], [1, 2]] and field["lead"] == [0, 0]
    assert field["lead_delta"] and not field["body"]
    assert bench.act(signal, "Body", "direct")["state"] == "quiet"
    assert bench.act(signal, "Scope", "direct")["state"] == "alert"


def test_parent_is_strict_not_a_sibling_or_its_cousin():
    signal = hit([*OLD[:2], "(2) Change all labels.", "(b) Record color."])
    assert bench.act(signal, "Scope", "direct")["state"] == "quiet"
    assert bench.act(signal, "Section", "direct")["state"] == "alert"
    assert not hit(["(a) Same", "(1) Same", "(b) Other"], text="See § 88.12(a)(2)")["refined"]


def test_title_locality_and_unsupported_links():
    pool = {"10 CFR 88.12": (OLD, OLD), DOC: (OLD, OLD)}
    for text in (CITE, "See 9 CFR 88.12(a)(1)", "See 88.12(a)(1)"):
        assert list(loc.locate(A, text, pool)) == [DOC]
        assert loc.locate(A, text, pool) == loc.locate(A, text, dict(reversed(pool.items())))
    assert not loc.locate(A, "See 7 CFR 88.12(a).", pool)
    assert not loc.locate(A, "Price is $88.12.", pool)
    signal = loc.locate(A, "See 9 CFR part 88.", pool)[DOC]
    assert signal["partial"] and not signal["literal"] and not signal["refined"]
    assert bench.act(signal, "Event", "existing")["state"] == "review"


def test_scoped_replacement_not_wholesale_inheritance():
    old, new = ["(a) For $3 or more:", *OLD[1:]], ["(a) For $8 or more:", *OLD[1:]]
    s = hit(new, old, "In lieu of the threshold at § 88.12(a), follow § 88.12(a).")
    assert s["refined"]["at"] == [[1, 3], [1, 3]]
    assert bench.act(s, "Scope", "direct")["state"] == "quiet"
    assert bench.act(s, "AllLead", "direct")["state"] == "alert"
    new[1] = "(1) Check each fruit."
    s = hit(new, old, "In lieu of the threshold at § 88.12(a), follow § 88.12(a).")
    assert bench.act(s, "Scope", "direct")["state"] == "alert"


def test_inline_parent_formatting_not_amount():
    old = ["(b) Estimate - (1) Amount $10:", "(i) Red berries.", "(ii) Blue berries."]
    new = ["(b) Estimate—(1) Amount $10:", *old[1:]]
    s = hit(new, old, "See § 88.12(b)(1)(i)")["refined"]
    assert s["raw_lead"] and not s["lead_delta"] and s["lead"] == [0, 0]
    assert loc.layout("net -1") != loc.layout("net 1")
    new[0] = "(b) Estimate—(1) Amount $20:"
    assert hit(new, old, "See § 88.12(b)(1)(i)")["refined"]["lead_delta"]


def test_glossary_binding_is_old_side_only_with_dual_evidence():
    old = ["(a) The following terms:", "Blue boxes. Square cases.", "(1) Small.", "Bag. Paper."]
    new = [old[0], "Boxes. All cases.", *old[1:3], "Bag. Cloth."]
    query = "Blue boxes. See 9 CFR 88.12(a)."
    field = hit(new, old, query)["refined"]
    assert field["at"] == [[1, 3], [2, 4]] and field["lead"] == [0, 0] and not field["body"]
    assert not hit(new + [old[1]], old, query)["refined"]
    assert not hit(new, old, "Blue boxes. See § 88.12(b).")["refined"]
    only_bag = [old[0], old[-1]]
    assert not hit(new, only_bag, "Blue boxes. See § 88.12.")["refined"]


def test_broad_selection_is_invariant_to_which_child_changes():
    text = "The required exclusion list for berries in § 88.12(a)."
    old = ["(a) Fruit.", "(1) Exclusion list: berries; pear; nut; apple; fig.", "(2) Other."]
    for i in [0, 1, 2]:
        new = old.copy()
        new[i] += " Apples."
        field = hit(new, old, text)["refined"]
        assert field["by"] == "child" and field["at"] == [[1, 2], [1, 2]]
        assert field["body"] == (i == 1)


@pytest.mark.parametrize(
    ("phrase", "role", "expected"),
    [
        ("on the date of award of this contract", "P", "HHA"),
        ("on the date of subcontract award", "S", "HAA"),
        ("on the date of execution of the modification", "M", "HAA"),
        ("on the date of agreement on price or the date of award, whichever is later", "L", "HAA"),
        ("as of March 1, 2022", "F", "HHH"),
        ("for contracts of this type", "O", "AAA"),
        ("as of the applicable event", "?", "RRR"),
    ],
)
def test_time_is_not_a_synonym_for_contract(phrase, role, expected):
    signal = hit([OLD[0], "(1) Wash fruit.", *OLD[2:]], text=f"{CITE} {phrase}.")
    assert signal["clock"] == role
    actions = [bench.act(signal, "Event", t)["state"] for t in bench.TIMES]
    assert "".join(x[0].upper() for x in actions) == expected


def test_rollover_does_not_leak_backwards_or_cross_a_source():
    old = [OLD[0], "(1) Applies throughout the remaining term of the contract.", *OLD[2:]]
    text = f"{CITE} on the date of subcontract award."
    signal = hit(OLD, old, text)
    assert bench.act(signal, "Local", "existing")["state"] == "hold"
    assert bench.act(signal, "Event", "existing")["state"] == "alert"
    reverse = hit(old, OLD, text)
    assert bench.act(reverse, "Event", "existing")["state"] == "hold"
    assert bench.act(reverse, "Event", "override")["state"] == "alert"
    assert (
        bench.act(hit(old, OLD, f"{CITE} as of May 1, 2020."), "Event", "override")["state"]
        == "hold"
    )
    other = "9 CFR 88.14"
    signals = loc.locate(
        A, f"{CITE}, see § 88.14(a) as of May 1, 2020.", {DOC: (OLD, old), other: (OLD, old)}
    )
    assert signals[other]["clock"] == "F" and signals[DOC]["clock"] == "O"


def test_missing_and_conflicting_paths_do_not_certify_a_negative():
    for text in ["See § 88.12(z)", f"{CITE} and § 88.12(a)(2)"]:
        s = hit(OLD, text=text)
        assert bench.act(s, "Scope", "direct")["state"] == "review"
    with pytest.raises(ValueError, match="complete sections"):
        hit([])
    with pytest.raises(ValueError, match="input"):
        loc.locate(A, " ", {})


def test_prior_conversion_and_malformed_spans():
    assert prep.convert(OLD, [0, len("\n".join(OLD[:2]))]) == [0, 2]
    offset = len(OLD[0]) + 1
    assert prep.convert(OLD, [offset, offset + len(OLD[1])]) == [1, 2]
    with pytest.raises(ValueError, match="non-paragraph"):
        prep.convert(OLD, [1, len(OLD[0])])
    for bad in [[-1, 1], [1, 1], [0, len(OLD) + 1]]:
        with pytest.raises(ValueError):
            prep.slice_text(OLD, bad)
    with pytest.raises(ValueError):
        prep.slice_text(OLD, [1, 2], lead=1)


def test_one_job_per_anchor_and_no_labels_in_planning():
    signals = {DOC: hit(["(a) New conditions", *OLD[1:]]), "9 CFR 88.13": hit(OLD)}
    rows = [{"key": k, "h": signals, "g": {}} for k in ("b", "a")]
    jobs, queue = bench.plan(rows, "Scope", "direct")
    assert queue == ["a", "b"] and len(jobs["a"]["docs"]) == 2
    shuffled = deepcopy(rows[::-1])
    shuffled[0]["target"] = "fabricated"
    assert (jobs, queue) == bench.plan(shuffled, "Scope", "direct")
    with pytest.raises(ValueError, match="duplicate"):
        bench.plan(rows + rows, "Scope", "direct")


def scenario(dual="1ISNGNYY"):
    task = {
        "key": "abc",
        "panel": "clock",
        "family": "report",
        "window": "2025-10-01",
        "anchor": A,
        "ranges": [[0, 1], [0, 1]],
    }
    target = {"doc": DOC, "body": [[1, 2], [1, 2]], "lead": [0, 0]}
    ref = {"id": "z", "key": "abc", "targets": [target]}
    votes = {"id": "z", "old_judge": "", "both_judge": ""}
    for view in ("56", "61", "62"):
        votes[f"old_{view}"] = dual[:4]
        votes[f"both_{view}"] = dual
    record = hit(
        ["(a) Except blue crates—", *OLD[1:]], text=f"{CITE} on the date of subcontract award"
    )
    return [task], [{"key": "abc", "h": {DOC: record}, "g": {}}], [ref], [votes]


def test_agreement_not_majority_and_no_retroactive_source_change():
    tasks, signals, refs, votes = scenario()
    vote = votes[0]
    vote["both_61"] = "X-------"
    with pytest.raises(ValueError, match="disagreement"):
        bench.study(tasks, signals, refs, votes)
    vote["both_judge"] = "U???????"
    result, rows = bench.study(tasks, signals, refs, votes)
    assert result["ai"]["disputes"] == {"old": 0, "both": 1}
    assert result["ai"]["judge_vs_independent_62"]["both"] == 1
    assert all(r["truth"] == "U" for r in rows)
    assert bench.ballot(vote, "old") == "1ISN"
    vote["old_judge"] = "X---"
    with pytest.raises(ValueError, match="disagreement"):
        bench.study(tasks, signals, refs, votes)


@pytest.mark.parametrize("bad", ["", "2ISNGNYY", "1I--GNYY", "1ISNEYYY", "XISN----", "1ISCNNNN"])
def test_invalid_votes_fail_loudly(bad):
    tasks, signals, refs, votes = scenario()
    votes[0]["both_62"] = bad
    with pytest.raises(ValueError):
        bench.study(tasks, signals, refs, votes)


def test_local_event_and_level_of_evidence():
    result, audit = bench.study(*scenario())
    out = result["panels"]["clock"]
    assert out["direct"]["Section"]["source_tp"] == 1
    assert out["direct"]["Section"]["exact_tp"] == 0
    assert out["direct"]["Body"]["positive_quiet"] == 1
    assert out["existing"]["Event"]["verified_negative_hold"] == 1
    assert out["existing"]["Scope"]["fp"] == 1
    assert out["pending"]["Event"]["exact_tp"] == 1
    assert out["pending"]["Lock"]["positive_held"] == 1
    assert out["override"]["Event"]["exact_tp"] == 1
    assert result["time_patterns"]["clock"]["arms"]["Event"]["exact"] == 1
    assert len(audit) == len(bench.ARMS) * len(bench.SCENES)


@pytest.mark.parametrize("kind", ["offset", "lead", "sibling", "wrong_source"])
def test_no_credit_for_imprecise_alarm(kind):
    tasks, signals, refs, votes = scenario()
    jobs, _ = bench.plan(signals, "Scope", "direct")
    doc = jobs["abc"]["docs"][DOC]
    h = doc["hits"][0]
    if kind == "offset":
        h["at"][1][1] += 1
    if kind == "lead":
        h["lead"][0] = None
    if kind == "sibling":
        h["flag"] = False
        doc["hits"].append(dict(h, flag=True, at=[[2, 3], [2, 3]]))
    if kind == "wrong_source":
        jobs["abc"]["docs"] = {"1 CFR 88.12": doc}
    row = bench.audit_row((tasks[0], refs[0], votes[0]), jobs["abc"], "Scope", "direct")
    assert row["alert"] and not row["exact_alert"]
    assert row["other_alert"] == (kind == "wrong_source")


def test_unresolved_is_not_evidence_of_equivalence_or_a_true_negative():
    tasks, signals, refs, votes = scenario("1ISNENNN")
    signals[0]["h"][DOC]["refined"] = None
    report, _ = bench.study(tasks, signals, refs, votes)
    m = report["panels"]["clock"]["new"]["Event"]
    assert m["negative"] == m["jobs"] == m["reviews"] == 1
    assert m["fp"] == m["verified_negative_quiet"] == m["verified_negative_hold"] == 0
    assert m["source_budget"]["all"]["hits"] == 0
    assert report["time_patterns"]["clock"]["arms"]["Event"]["exact"] == 0


def test_tie_support_and_replay_invariants():
    queue = list("abcdef")
    jobs = {k: {"rank": 2 if k < "c" else 1} for k in queue}
    out = bench.budget_points(jobs, queue, set("ace"), (0, 1, 3, 8))
    assert out["0"]["used"] == out["0"]["hits"] == out["0"]["mean"] == 0
    assert out["1"] == {"used": 1, "hits": 1, "min": 0, "max": 1, "mean": 0.5}
    assert out["3"] == {"used": 3, "hits": 2, "min": 1, "max": 2, "mean": 1.5}
    assert out["8"] == out["all"] and out["all"]["hits"] == 3
    assert bench.agreement([("a", "a")])["kappa"] is None
    assert bench.agreement([("x", "y"), ("y", "x")])["kappa"] == -1


def test_archive_tampering_and_namespaces(tmp_path):
    title = "9"
    name = "t9-88.12-2024-05-01.xml"
    raw = b'<DIV8 TYPE="SECTION" N="88.12"><P> a <I>red</I> crate </P></DIV8>'
    entry = {
        "file": name,
        "url": f"{prep.API}2024-05-01/title-{title}.xml?section=88.12",
        "sha256": prep.digest(raw),
        "text_sha256": prep.digest(prep.encode({"88.12": ["a red crate"]})),
    }
    (tmp_path / name).write_bytes(raw)
    tables = prep.load_sources(tmp_path, [entry])
    assert tables[name]["88.12"] == ["a red crate"]
    with pytest.raises(ValueError, match="date mismatch"):
        prep.pair(tables, "8 CFR 88.12", [name, name], ["2024-05-01", "2024-05-02"])
    with pytest.raises(ValueError, match="URL"):
        prep.load_sources(tmp_path, [dict(entry, url="https://example.invalid")])
    with pytest.raises(ValueError, match="paragraph drift"):
        prep.load_sources(tmp_path, [dict(entry, text_sha256="0" * 64)])
    (tmp_path / name).write_bytes(raw + b" ")
    with pytest.raises(ValueError, match="byte drift"):
        prep.load_sources(tmp_path, [entry])


def test_missing_g_baseline_is_not_silently_replaced(tmp_path):
    for filename in prep.PRIOR:
        (tmp_path / filename).write_text("raise AssertionError()")
    with pytest.raises(ValueError, match="pinned"):
        prep.pinned_scripts(tmp_path)


def test_factorial_scope_by_event_not_mixed_into_ai_counts():
    """4 contrasts x 3 clocks x 3 scenarios; test known effects, not power."""
    before = ["(b) Threshold - (1) For $5 or more:", "(i) File a form.", "(ii) Store a copy."]
    clocks = {
        "on the date of award of this contract": (False, False, True),
        "on the date of subcontract award": (False, True, True),
        "as of May 1, 2020": (False, False, False),
    }
    for phrase, enabled in clocks.items():
        for line, replacement, changes in (
            (0, "(b) Threshold—(1) For $5 or more:", False),
            (0, "(b) Threshold—(1) For $8 or more:", True),
            (1, "(i) File two forms.", True),
            (2, "(ii) Store three copies.", False),
        ):
            after = before.copy()
            after[line] = replacement
            signal = hit(after, before, f"See § 88.12(b)(1)(i) {phrase}.")
            assert signal["refined"]["at"] == [[1, 2], [1, 2]]
            for scene, relevant in zip(bench.TIMES, enabled, strict=True):
                job = bench.act(signal, "Event", scene)
                assert (job["state"] == "alert") == (changes and relevant)
                assert (job["state"] == "hold") == (not relevant)


def test_grandparent_is_a_known_limit_not_a_recursive_claim():
    original = ["(a) For red boxes only:", "(1) For fragile goods:", "(i) File a form."]
    changed = ["(a) For blue boxes only:", *original[1:]]
    signal = hit(changed, original, "See § 88.12(a)(1)(i).")
    assert signal["parent"] and signal["refined"]["lead"] == [1, 1]
    assert bench.act(signal, "Scope", "direct")["state"] == "quiet"
    assert bench.act(signal, "Section", "direct")["state"] == "alert"


def test_two_sides_need_unique_anchors_and_real_chronology():
    files = ["t9-22.1-2022-01-01.xml", "t9-22.1-2022-01-02.xml"]
    dates = ["2022-01-01", "2022-01-02"]
    bounds = [[0, 1], [0, 1]]
    tables = {f: {"22.1": [CITE]} for f in files}
    key = prep.digest(prep.encode([A, files, bounds, dates, CITE]))[:16]
    task = {"anchor": A, "files": files, "ranges": bounds, "key": key, "window": dates[1]}
    windows = {dates[1]: {"dates": dates, "pool": {A: files}}}
    catalog = {"tasks": [task], "windows": windows}
    assert next(prep.inputs(tables, catalog))[:3] == (key, A, CITE)
    with pytest.raises(ValueError, match="ordered"):
        prep.pair(tables, A, files, dates[::-1])
    with pytest.raises(ValueError, match="duplicated"):
        list(prep.inputs(tables, dict(catalog, tasks=[task, task])))
    tables[files[1]]["22.1"] = ["A different anchor"]
    with pytest.raises(ValueError, match="changed"):
        list(prep.inputs(tables, catalog))


def test_cross_window_and_cluster_denominators():
    tasks, obs, refs, votes = scenario()
    for i in (1, 2):
        key = f"k{i}"
        task = dict(tasks[0], key=key)
        if i == 1:
            task["window"] = "2024-01-02"
        else:
            task["anchor"] = "10 CFR 22.1"
        tasks.append(task)
        obs.append(dict(obs[0], key=key))
        refs.append(dict(refs[0], id=key, key=key))
        votes.append(dict(votes[0], id=key))
    result, _ = bench.study(tasks, obs, refs, votes)
    assert result["paired"]["report"]["n"] == 1
    assert result["paired"]["report"]["arms"]["Scope"]["both_exact"] == 1
    assert result["panels"]["clock"]["direct"]["Scope"]["clusters"] == {
        "positive_spans": 2,
        "all_exact": 2,
        "any_exact": 2,
        "largest": 2,
    }


def released():
    base = bench.EVIDENCE
    if not base.is_dir() and not (base.parents[2] / ".git").exists():
        pytest.skip("benchmark evidence excluded from published source distribution")
    return bench.load()


def test_released_panel_shape_and_separation():
    tasks, signals, refs, votes = released()
    assert len(tasks) == len(signals) == len(refs) == len(votes) == 138
    assert len({task["window"] for task in tasks}) == 12
    assert sum(bench.timed(task) for task in tasks) == 53
    assert sum(bench.stress(task) for task in tasks) == 39
    assert sum(bool(ref["prior"]) for ref in refs) == 40
    assert sum(len(ref["targets"]) for ref in refs) * 2 == 356
    assert all(set(row) == {"key", "h", "g"} for row in signals)
    assert all("id" not in task and "targets" not in task for task in tasks)
    assert all("48 CFR 1.109" not in obs["h"] for obs in signals)
    assert len(bench.join(tasks, signals, refs, votes)) == 138
    for arm in bench.ARMS:
        for scene in bench.SCENES:
            assert bench.plan(signals, arm, scene) == bench.plan(signals[::-1], arm, scene)


def test_replay_fail_closed_on_evidence_drift(tmp_path):
    (tmp_path / "catalog.json").write_text("{}")
    with pytest.raises(ValueError, match="evidence drift: catalog"):
        bench.load(tmp_path)


@pytest.fixture(scope="module")
def replay():
    return bench.study(*released())


def test_frozen_dual_endpoint_replay_keeps_misses(replay):
    result, rows = replay
    assert result["ai"]["disputes"] == {"old": 8, "both": 20}
    assert result["ai"]["either"] == 26
    assert len(rows) == 3024
    scopes = result["panels"]["scope"]["direct"]
    assert [(scopes[a]["exact_tp"], scopes[a]["fp"]) for a in ("Body", "AllLead", "Scope")] == [
        (2, 0),
        (8, 10),
        (8, 0),
    ]
    assert scopes["Scope"]["source_budget"]["all"]["hits"] == 9
    assert scopes["Scope"]["exact_budget"]["all"]["hits"] == 8
    wide = result["panels"]["wide"]["direct"]
    assert wide["Body"]["core"] == wide["Scope"]["core"] == 9
    assert wide["Body"]["fp"] == 0 and wide["Scope"]["fp"] == 3
    transfer = result["panels"]["transfer"]["direct"]["Scope"]
    assert (transfer["positive"], transfer["negative"], transfer["unknown"]) == (6, 12, 2)
    assert transfer["exact_tp"] == 5 and transfer["ungraded_alert"] == 2


def test_time_triplets_and_other_source_alert_are_not_silently_credited(replay):
    result, rows = replay
    clock = result["panels"]["clock"]
    assert [clock[sc]["Event"]["exact_tp"] for sc in bench.TIMES] == [8, 17, 21]
    assert clock["existing"]["Event"]["clusters"]["positive_spans"] == 1
    patterns = result["time_patterns"]
    assert patterns["clock"]["arms"]["Event"]["exact"] == 23
    assert patterns["purchase"]["arms"]["Event"]["exact"] == 7
    assert patterns["purchase"]["arms"]["Local"]["exact"] == 8
    assert result["paired"]["limits"]["arms"]["Scope"]["both_exact"] == 8
    assert result["paired"]["air"]["arms"]["Scope"]["both_exact"] == 4
    (other,) = [
        r for r in rows if r["id"] == "h065" and r["scene"] == "existing" and r["arm"] == "Event"
    ]
    assert other["state"] == "hold" and other["other_alert"]
    assert not other["verified_hold"] and not other["exact_alert"]


def test_released_tie_envelopes_and_workload(replay):
    result, _ = replay
    for panel in result["panels"].values():
        for group in panel.values():
            for item in group.values():
                assert (
                    item["positive"] + item["negative"] + item["unknown"] + item["unrelated"]
                    == item["n"]
                )
                assert item["exact_tp"] <= item["source_tp"] <= item["positive"]
                assert item["fp"] <= item["negative"]
                assert item["exact_budget"]["all"]["hits"] == item["exact_tp"]
                for limit, point in item["source_budget"].items():
                    precise = item["exact_budget"][limit]
                    assert precise["used"] == point["used"] <= item["jobs"]
                    assert precise["hits"] <= point["hits"]
                    for block in (point, precise):
                        assert block["min"] <= block["hits"] <= block["max"]
                        assert block["min"] <= block["mean"] <= block["max"]


def test_post_hoc_coverage_never_promotes_an_unresolved_or_missed_alert():
    for guard in ("I", "V", "D", "?"):
        for found in (False, True):
            for fired in (False, True):
                row = {"vote": "1" + guard + "ONC---", "exact_alert": fired, "covered": found}
                expected = fired and (guard == "D" or (guard in ("I", "V") and found))
                assert post.complete(row) == expected


def test_post_hoc_negative_priority_counts_each_notification_once():
    row = {"truth": "N", "alert": True, "state": "alert", "exact_alert": True, "other_alert": True}
    assert post.negative_origin(row) == "exact_range"
    assert post.negative_origin(dict(row, exact_alert=False)) == "same_source_not_exact"
    other = dict(row, state="hold", exact_alert=False)
    assert post.negative_origin(other) == "other_source_only"
    with pytest.raises(ValueError, match="unattributed"):
        post.negative_origin(dict(other, other_alert=False))
    with pytest.raises(ValueError, match="negative"):
        post.negative_origin(dict(row, truth="?"))


def test_post_hoc_pairing_rejects_missing_duplicate_or_regraded_inputs():
    row = {
        "id": "t",
        "key": "k",
        "scene": "existing",
        "panel": "clock",
        "vote": "1DONCYYY",
        "doc": A,
        "truth": "Y",
        "exact_alert": True,
        "arm": "Event",
    }
    other = dict(row, arm="Local", exact_alert=False)
    for unmatched in (row, other):
        with pytest.raises(ValueError, match="unpaired"):
            post.audit([], [unmatched])
    with pytest.raises(ValueError, match="unpaired"):
        post.paired_time([row, row], [other])
    with pytest.raises(ValueError, match="inconsistent"):
        post.paired_time([row], [dict(other, truth="N")])
    scope = dict(row, scene="direct", arm="Scope")
    with pytest.raises(ValueError, match="duplicate"):
        post.audit([{"key": "k", "h": {}}], [scope, scope])
    with pytest.raises(ValueError, match="unpaired"):
        post.audit([], [scope])


def test_post_hoc_diagnostics_keep_votes_ranks_and_denominators(replay):
    primary, rows = replay
    _, obs, _, _ = released()
    before = deepcopy(rows)
    result = post.audit(obs, rows)
    assert result == post.audit(obs[::-1], rows[::-1])
    assert before == rows
    for panel, sections in primary["panels"].items():
        for scene, arms in sections.items():
            if scene == "direct":
                arm = arms["Scope"]
                block = result["direct"][panel]
                assert arm["positive"] == block["positive"]
                assert arm["exact_tp"] == block["primary"]
                assert block["primary"] - block["strict"] == len(block["lost_under_strict"])
            elif scene in bench.TIMES:
                arm = arms["Event"]
                block = result["timing"][panel][scene]
                assert block["full"] == {
                    "positive": arm["positive"],
                    "event_exact": arm["exact_tp"],
                    "local_exact": arms["Local"]["exact_tp"],
                }
                delta = arm["exact_tp"] - arms["Local"]["exact_tp"]
                assert delta == len(block["gained"]) - len(block["lost"])
            else:
                assert scene not in result["timing"].get(panel, {})
                continue
            partition = block["negative_partition"]
            ids = [i for group in partition.values() for i in group]
            assert len(ids) == len(set(ids)) == arm["negative"]
            assert (
                sum(len(v) for k, v in partition.items() if not k.endswith("silent")) == arm["fp"]
            )
            assert len(partition["verified_silent"]) == (
                arm["verified_negative_quiet"] + arm["verified_negative_hold"]
            )


def test_post_hoc_single_source_and_incomplete_evidence(replay):
    _, rows = replay
    _, obs, _, _ = released()
    result = post.audit(obs, rows)
    panels = result["direct"]
    moved = panels["transfer"]
    assert (moved["primary"], moved["strict"], moved["positive"]) == (5, 2, 6)
    assert moved["lost_under_strict"] == ["h124", "h126", "h127"]
    assert panels["wide"]["negative_lead_only_with_one_endpoint"] == ["h054", "h055", "h059"]
    broad = panels["return_wide"]["negative_partition"]
    assert broad["same_source_not_exact"] == ["h085", "h087"]
    assert broad["exact_range"] == ["h088"]
    old = result["timing"]["return_time"]["existing"]["negative_partition"]
    assert old["other_source_only"] == ["h065"]
    clock = result["timing"]["clock"]["existing"]
    assert clock["gained"] == ["h045", "h046", "h047", "h048", "h049", "h050", "h052"]
    assert clock["drop_source"] == {
        "48 CFR 15.403-4": {"positive": 0, "local_exact": 0, "event_exact": 0}
    }
