from opsdesk.knowledge import KnowledgeBase


def test_keyword_search_remains_available(tmp_path):
    (tmp_path / "refund_policy.txt").write_text(
        "Refunds are available within thirty days.", encoding="utf-8"
    )
    knowledge = KnowledgeBase(tmp_path)

    hits = knowledge.search("refunds")

    assert len(hits) == 1
    assert hits[0].source == "refund_policy.txt"


def test_policy_chunks_are_split_by_blank_lines(tmp_path):
    (tmp_path / "policy.txt").write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
    knowledge = KnowledgeBase(tmp_path)

    assert [hit.text for hit in knowledge.search("paragraph")] == [
        "First paragraph.",
        "Second paragraph.",
    ]
