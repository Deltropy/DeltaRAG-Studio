import pytest

from deltarag.models import ChunkRecord
from deltarag.storage.bm25 import score_rows


def ranked(query: str, *texts: str):
    rows = [(ChunkRecord.model_construct(text_content=text), text) for text in texts]
    return [(chunk.text_content, score) for chunk, score in score_rows(query, rows)]


@pytest.mark.parametrize(("literal", "other"), [
    ("知识库管理", "管理知识库"),
    ("billing address", "address billing"),
    ("AB-42", "AB/42"),
    ("A+B 42", "A B 42"),
    ("v1.2", "v1-2"),
])
def test_literal_wins_only_a_tie(literal, other):
    for texts in ((other, literal), (literal, other)):
        first, second = ranked(literal, *texts)
        assert first[0] == literal
        assert first[1] == second[1]


def test_bm25_precedence_and_stable_order():
    phrase = "order status"
    stronger = "status order status order"
    weaker = "order status and a long list of extra filler words"
    assert ranked(phrase, weaker, stronger)[0][0] == stronger
    texts = ["status a order", "status b order", "order status c", "order status d"]
    assert [t for t, _ in ranked(phrase, *texts)] == texts[2:] + texts[:2]


def test_ascii_token_boundaries_and_case():
    texts = ["AB 42 filler", "XAB-42 AB", "AB-420 42", "ab-42 filler", "AB-42 filler"]
    assert [t for t, _ in ranked("AB-42", *texts)] == texts[-1:] + texts[:-1]


def test_no_cross_field_or_title_promotion():
    chunks = [ChunkRecord.model_construct(section_path=section, text_content=body, doc_title="a b")
              for section, body in [("", "b a"), ("a", "b"), ("a b", "")]]
    rows = [(c, f"{c.section_path} {c.text_content}") for c in chunks]
    assert [c for c, _ in score_rows("a b", rows)] == [chunks[2], *chunks[:2]]


def test_long_queries_empty_and_unmatched():
    phrase = "a " * 70 + "b"
    other = "b " + "a " * 70
    assert ranked(phrase, other, phrase)[0][0] == other
    assert ranked("?", "abc") == ranked("absent", "abc") == []
