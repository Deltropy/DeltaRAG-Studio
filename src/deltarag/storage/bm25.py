"""Shared lexical scoring for in-memory candidate sets."""

import math
import re
from collections import Counter

from deltarag.models import ChunkRecord
from deltarag.retrieval_budget import LEXICAL_TOKEN, check_query


def _prefer_literal_ties(scored: list[tuple[ChunkRecord, float]], phrase: str) -> None:
    """Stable partition within equal scores. Never join separate fields into a phrase."""
    word = r"[A-Za-z0-9_]"
    left = rf"(?<!{word})" if re.fullmatch(word, phrase[0]) else ""
    right = rf"(?!{word})" if re.fullmatch(word, phrase[-1]) else ""
    match = re.compile(left + re.escape(phrase) + right).search

    def missing(hit: tuple[ChunkRecord, float]) -> bool:
        chunk = hit[0]
        return not (match(chunk.section_path) or match(chunk.text_content))

    start = 0
    while start < len(scored):
        end = start + 1
        while end < len(scored) and scored[end][1] == scored[start][1]:
            end += 1
        if end - start > 1:
            scored[start:end] = sorted(scored[start:end], key=missing)
        start = end


def score_rows(
    query_text: str, rows: list[tuple[ChunkRecord, str]]
) -> list[tuple[ChunkRecord, float]]:
    """Lightweight CJK + English BM25 scorer over candidate texts."""
    check_query(query_text)
    term_order = {term: i for i, term in enumerate(dict.fromkeys(LEXICAL_TOKEN.findall(query_text.lower())))}
    if not term_order or not rows:
        return []

    matching: list[tuple[ChunkRecord, int, Counter[str]]] = []
    df: Counter[str] = Counter()
    total_len = 0
    for chunk, text in rows:
        tokens = LEXICAL_TOKEN.findall(text.lower())
        total_len += len(tokens)
        counts = Counter(term for term in tokens if term in term_order)
        if counts:
            df.update(counts.keys())
            matching.append((chunk, len(tokens), counts))

    n_docs = len(rows)
    avgdl = max(1.0, total_len / n_docs)
    k1 = 1.5
    b = 0.75

    idf = {
        term: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
        for term, freq in df.items()
    }
    scored: list[tuple[ChunkRecord, float]] = []
    for chunk, dl, counts in matching:
        score = 0.0
        # Preserve the original addition order and corpus-wide IDF.
        for term in sorted(counts, key=term_order.__getitem__):
            tf = counts[term]
            score += idf[term] * ((tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * dl / avgdl)))
        if score > 0.0:
            scored.append((chunk, round(score, 6)))

    scored.sort(key=lambda x: x[1], reverse=True)
    phrase = query_text.strip()
    if len(term_order) > 1 and len(phrase) <= 128 and len(scored) > 1:
        _prefer_literal_ties(scored, phrase)
    return scored
