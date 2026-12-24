"""DR-DEP-02H. Closed-registry, two-endpoint research locator, without IO.

Only the anchor section identity, its unchanged text and full candidate sections
are inputs. A span is a half-open range of XML P records (not a paragraph ID).
Every request is made against the old index and verified at both endpoints.
"""

import re
import unicodedata
from collections import defaultdict
from functools import lru_cache

CITE = re.compile(
    r"(?<![\w.])(?:(?P<title>\d{1,2}) CFR (?:§\s*)?|"
    r"(?P<far>Federal Acquisition Regulation(?: \(FAR\))?|FAR)\s+|(?P<local>§{1,2}\s*))?"
    r"(?P<part>part )?(?P<section>\d{1,4}(?:\.\d+[\w-]*)?)"
    r"(?P<path>(?:\([A-Za-z0-9]+\))*)(?!\w|\.\d)"
)
MARKER = re.compile(r"\(([a-z]+|[A-Z]|\d+)\)")
TERM = re.compile(
    r"([A-Z][a-zA-Z '\-/,()]{0,79}?)(?:\s+(?:generally )?"
    r"(?:means\b|has the meaning\b|includes\b)|[.:]\s+(?:[A-Z]|\())"
)
ROMAN = frozenset(
    {
        "i",
        "ii",
        "iii",
        "iv",
        "v",
        "vi",
        "vii",
        "viii",
        "ix",
        "x",
        "xi",
        "xii",
        "xiii",
        "xiv",
        "xv",
        "xvi",
        "xvii",
        "xviii",
        "xix",
        "xx",
    }
)
STOP = frozenset(
    {
        "this",
        "that",
        "such",
        "from",
        "shall",
        "with",
        "under",
        "into",
        "only",
        "must",
        "section",
        "paragraph",
        "part",
        "unless",
        "contract",
        "clause",
        "defined",
        "term",
        "subpart",
        "following",
        "provided",
    }
)


def clean(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def layout(text):
    # Only a separator before an enumerator, not a minus sign, range or amount.
    return re.sub(r"(?<=\w)\s*[—–-]\s*(?=\(\w+\)\s)", "—", clean(text))


def lexical(text):
    def stem(word):
        if word.endswith("ies") and len(word) > 4:
            return word[:-3] + "y"
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            return word[:-1]
        return word

    return " ".join(stem(w) for w in re.findall(r"[a-z0-9]+", text.casefold()))


def references(title, text):
    for m in CITE.finditer(text):
        sec = m["section"]
        if not (m["title"] or m["far"] or m["local"]) and (
            "." not in sec
            or not re.search(
                r"\b(in|at|see|under|of|with|by|and|or|to)\s*$", text[: m.start()], re.IGNORECASE
            )
        ):
            continue
        if "." not in sec and not m["part"]:
            continue
        if m["part"] and "." in sec:
            continue
        owner = m["title"] or ("48" if m["far"] else title)
        yield f"{owner} CFR {sec}", tuple(MARKER.findall(m["path"])), m.span(), bool(m["part"])


def depth(token, previous):
    if token.isdigit():
        if len(previous) >= 4 and previous[3].isupper():
            # After a block of uppercase labels, the enclosing counter can resume.
            if len(previous) == 4 and token != "1":
                return 1
            return 4
        return 1
    if token.isupper():
        return 3
    if token in ROMAN and len(previous) >= 2:
        if len(previous) >= 5 and previous[4].isdigit():
            return 5
        # (i) after a completed (h) can also be a top-level paragraph.
        if token == "i" and previous[0] == "h" and len(previous) > 2:
            return 0
        return 2
    return 0


def markers(line):
    """Read a run of markers, including a short run-in caption before a child."""
    found = []
    tail = line
    while len(found) < 6:
        m = MARKER.match(tail)
        if not m and found:
            m = re.match(r"[^()]{1,103}?[.—–-]\s*\(([a-z]+|[A-Z]|\d+)\)\s+", tail)
        if not m:
            break
        found.append(m[1])
        tail = tail[m.end() :].lstrip()
    return found


@lru_cache(maxsize=100)
def tree(rows):
    """Build exact addresses, ranges and nearest *strict* parent, never a sibling."""
    starts, terms, paths = [], defaultdict(list), defaultdict(list)
    stack = ()
    glossary = None
    for i, line in enumerate(rows):
        tokens = markers(line)
        if tokens:
            level = depth(tokens[0], stack)
            if level > len(stack):
                # No legal path to a missing parent.
                continue
            stack = stack[:level] + tuple(tokens)
            starts.append((i, stack))
            if re.search(r"\b(?:following terms|following definitions)\b", line, re.IGNORECASE):
                glossary = i
            elif len(stack) == 1:
                glossary = None
            continue
        stack = ()
        starts.append((i, ()))
        head = TERM.match(line)
        if head:
            name = re.sub(r" \([A-Z]{2,}\)$", "", head[1]).split(" or ")[0]
            end = i + 1
            while end < len(rows) and rows[end].startswith(("(", "Note ")):
                end += 1
            terms[lexical(name)].append((i, end, glossary))
    for n, (i, address) in enumerate(starts):
        if not address:
            continue
        parent = None
        for j in range(len(address) - 1, 0, -1):
            earlier = paths.get(address[:j], ())
            if earlier:
                parent = earlier[-1][0]
                break
        stop = len(rows)
        for k, other in starts[n + 1 :]:
            if len(other) <= len(address) or other[: len(address)] != address:
                stop = k
                break
        paths[address].append((i, stop, parent))
    return dict(paths), dict(terms)


def event(anchor, mentions):
    """Dated anchor is local to this source. Do not test for just 'contract'."""
    kinds = set()
    for _, (_, stop) in mentions:
        tail = anchor[stop : stop + 155]
        tail = re.split(r"[;.]\s|(?:\d+ CFR |FAR |§\s)", tail, maxsplit=1)[0]
        s = tail.lower().lstrip(" ,)")
        if re.match(r"(?:in effect on|as of) [a-z]+ \d{1,2}, \d{4}", s):
            kinds.add("F")
        elif re.search(r"\b(?:on|as of) the date of (?:the )?subcontract award\b", s):
            kinds.add("S")
        elif "date of execution of the modification" in s:
            kinds.add("M")
        elif "whichever is later" in s and "price" in s and "award" in s:
            kinds.add("L")
        elif re.search(
            r"\b(?:date of (?:award of )?(?:the |this )?contract|time the solicitation was issued)\b",
            s,
        ):
            kinds.add("P")
        elif re.search(r"\b(?:as of|in effect on|on the date)\b", s):
            kinds.add("?")
    if len(kinds) > 1:
        return "?"
    return next(iter(kinds), "O")


def term_request(names, anchor, places):
    """Use only words local to a citation. A definition cue beats a nearby noun."""
    scores = defaultdict(int)
    for _, (start, stop) in places:
        left = anchor[max(0, start - 205) : start]
        right = anchor[stop : stop + 90]
        for name in names:
            if not name or len(name) < 3:
                continue
            for side, reverse in [(left, False), (right, True)]:
                phrase = " " + lexical(side) + " "
                ix = phrase.find(" " + name + " ") if reverse else phrase.rfind(" " + name + " ")
                if ix < 0:
                    continue
                before = phrase[:ix]
                after = phrase[ix + len(name) + 1 :]
                if before.endswith(("definition of", "meaning of")):
                    weight = 4
                elif re.match(
                    r" (?:as defined|is defined|as described|see|"
                    r"has the same meaning|as that term|is the same|identified in|as specified)\b",
                    after,
                ):
                    weight = 3
                else:
                    weight = 1
                distance = len(before) if reverse else len(after)
                scores[name] = max(
                    scores[name], weight * 200 + 20 * len(name.split()) - min(distance, 180)
                )
    if not scores:
        return None
    best = [n for n, w in scores.items() if w == max(scores.values())]
    return best[0] if len(best) == 1 else None


def meaningful(text):
    return {t for t in lexical(text).split() if len(t) > 3 and t not in STOP}


def narrow(anchor, paths, rows, address):
    """Select an explicitly described child, not the child that happens to change."""
    terms = meaningful(anchor)
    candidates = {}
    for idx, hits in paths.items():
        if len(idx) <= len(address) or idx[: len(address)] != address or len(hits) != 1:
            continue
        i, _, _ = hits[0]
        overlap = terms & meaningful(rows[i][:420])
        words = sum(1 for word in overlap if len(word) >= 6)
        list_cue = bool(
            re.search(r"\b(?:list(?:ed)?|exempt\w*|exclud\w*)\b", anchor, re.IGNORECASE)
        )
        list_body = rows[i].count(";") >= 4 or rows[i].count(",") >= 10
        if list_cue and list_body and overlap:
            words += 3
        if "threshold" in terms and re.search(r"\$\d", rows[i]):
            words += 2
        if words >= 2:
            candidates[idx] = words
    if not candidates:
        return None
    best = [k for k, v in candidates.items() if v == max(candidates.values())]
    return best[0] if len(best) == 1 else None


def request(anchor, places, old, refine):
    paths, names = tree(old)
    addresses = {place[0] for place in places}
    # An explicit narrower address overrides its prefix, not an unrelated sibling.
    address = max(addresses, key=len)
    if any(address[: len(other)] != other for other in addresses):
        return None
    if not refine:
        return ("path", address) if address else None
    hits = paths.get(address, ())
    if len(hits) > 1:
        return None
    if len(address) <= 1:
        # Never let a nearby definition cross an explicit subsection boundary.
        name = term_request(names, anchor, places)
        if name is not None and (
            not address or (hits and all(t[2] == hits[0][0] for t in names[name]))
        ):
            return "term", name
    if not hits and address and re.search(r"\bthreshold\b", anchor, re.IGNORECASE):
        first = paths.get((*address, "1"), ())
        if len(first) == 1 and re.search(r"\$\d", old[first[0][0]]):
            return "head", address
    if len(hits) == 1:
        i, j, _ = hits[0]
        if re.search(r"\bin lieu of the threshold\b", anchor, re.IGNORECASE) and j > i + 1:
            return "descendants", address
        if re.search(r"\bthreshold\b", anchor, re.IGNORECASE) and re.search(r"\$\d", old[i]):
            return "head", address
        if j > i + 1 and re.search(r"\b(?:as prescribed|prescribed) in\b", anchor, re.IGNORECASE):
            return "path", address
        if j == i + 1:
            return "path", address
    elif address and not any(k[: len(address)] == address for k in paths):
        return None
    if not address and re.search(r"\bprocedures prescribed in\b", anchor, re.IGNORECASE):
        return "whole", ()
    if len(address) <= 2 and (child := narrow(anchor, paths, old, address)):
        return "child", child
    if len(hits) == 1:
        return "path", address
    return None


def resolve(req, data):
    kind, name = req
    paths, names = tree(data)
    if kind == "whole":
        return 0, len(data), None
    if kind == "term":
        hits = names.get(name, [])
    else:
        hits = paths.get(name, [])
        if not hits and kind == "head":
            hits = [
                value for k, vs in paths.items() if k[:-1] == name and k[-1] == "1" for value in vs
            ]
    if len(hits) != 1:
        return None
    i, j, parent = hits[0]
    if kind == "descendants":
        return (i + 1, j, i) if j > i + 1 else None
    return i, i + 1 if kind == "head" else j, parent


def align(req, sides, clock):
    if req is None:
        return None
    pair = [resolve(req, data) for data in sides]
    if not all(pair):
        return None
    heads, ranges, bodies = [], [], []
    for rows, (i, j, lead) in zip(sides, pair):
        ranges.append([i, j])
        bodies.append("\n".join(rows[i:j]))
        heads.append(rows[lead] if lead is not None else "")
    # Check the old binding, not a continuation clause newly introduced by the revision.
    rolls = re.search(r"throughout the remaining term of the contract", bodies[0], re.IGNORECASE)
    if rolls and clock != "F":
        clock = "R"
    return {
        "by": req[0],
        "at": ranges,
        "lead": [item[2] for item in pair],
        "clock": clock,
        "body": clean(bodies[0]) != clean(bodies[1]),
        "raw_lead": clean(heads[0]) != clean(heads[1]),
        "lead_delta": layout(heads[0]) != layout(heads[1]) and req[0] != "descendants",
    }


def locate(anchor_doc, text, registry):
    """No identifiers, item family, target descriptors, assigned labels or questions."""
    if not text.strip() or not registry:
        raise ValueError("missing input")
    anchor = clean(text)
    cited = defaultdict(list)
    for doc, addr, span, part in references(anchor_doc.split(" CFR ")[0], anchor):
        for k in sorted(registry):
            if not part and k == doc:
                cited[k].append((addr, span))
            elif part and k.startswith(doc + "."):
                cited[k].append((None, span))
    result = {}
    for doc, mentions in cited.items():
        sides = tuple(tuple(s) for s in registry[doc])
        if len(sides) != 2 or not all(x and all(row.strip() for row in x) for x in sides):
            raise ValueError("two complete sections required")
        clock = event(anchor, mentions)
        if len(cited) == 1 and "throughout the remaining term of the contract" in anchor.lower():
            clock = "R"
        full = [m for m in mentions if m[0] is not None]
        info = {
            "parent": clean("\n".join(sides[0])) != clean("\n".join(sides[1])),
            "clock": clock,
            "partial": not full,
        }
        for kind in ("literal", "refined"):
            req = request(anchor, full, sides[0], kind == "refined") if full else None
            info[kind] = align(req, sides, clock)
        result[doc] = info
    return result
