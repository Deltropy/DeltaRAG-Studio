"""Replay equal-BM25 collisions in both input orders. Run with python -m benchmarks.phrase_ties."""

import json
from pathlib import Path

from deltarag.models import ChunkRecord
from deltarag.storage.sqlite import _bm25_score_rows

PAIRS = [
    ("权限管理", "管理权限"),
    ("上海银行", "银行上海"),
    ("数据安全", "安全数据"),
    ("合同期限", "期限合同"),
    ("版本历史", "历史版本"),
    ("模型部署", "部署模型"),
    ("access control", "control access"),
    ("order status", "status order"),
    ("data model", "model data"),
    ("policy update", "update policy"),
    ("IR-2026-04", "IR-04-2026"),
    ("AB-12", "AB/12"),
    ("v1.20", "v1-20"),
    ("ISO/IEC 27001", "ISO IEC 27001"),
    ("A+B 42", "A B 42"),
    ("RAG 检索", "检索 RAG"),
]


def replay():
    results = []
    for query, distractor in PAIRS:
        for first in (False, True):
            texts = [query, distractor] if first else [distractor, query]
            rows = [(ChunkRecord.model_construct(text_content=text), text) for text in texts]
            hits = _bm25_score_rows(query, rows)
            assert len(hits) == 2 and hits[0][1] == hits[1][1]
            rank = next(i for i, (hit, _) in enumerate(hits, 1) if hit.text_content == query)
            results.append({"query": query, "exact_first": first, "rank": rank, "score": hits[0][1]})
    return results


def snippet_control():
    """Rank the fixture excerpts, without PDFs, embeddings or a reranker."""
    fixture = Path(__file__).parent / "fixtures" / "qasper_weak_holdout.json"
    cases = json.loads(fixture.read_text())["cases"]
    rows = [(ChunkRecord.model_construct(chunk_id=str(i), text_content=case[4]), case[4])
            for i, case in enumerate(cases)]
    results = []
    for i, case in enumerate(cases):
        hits = _bm25_score_rows(case[3], rows)
        ranks = {hit.chunk_id: rank for rank, (hit, _) in enumerate(hits, 1)}
        results.append({"case": i, "rank": ranks.get(str(i)),
                        "hits": [(hit.chunk_id, score) for hit, score in hits]})
    return results


if __name__ == "__main__":
    print(json.dumps({"pairs": replay(), "control": snippet_control()}, ensure_ascii=False))
