from app.tools.search_tool import search


def test_search_finds_relevant_doc():
    result = search("what is the refund process")
    titles = [r["title"] for r in result["results"]]
    assert "Refund process" in titles


def test_search_ranks_more_relevant_doc_first():
    result = search("cancel my order shipping status")
    assert result["result_count"] > 0
    # Both cancellation and shipping docs should surface; cancellation
    # policy shares more terms with this query so should rank first.
    assert result["results"][0]["id"] == "kb-1"


def test_search_no_match_returns_empty():
    result = search("xyzzy unrelated gibberish query")
    assert result["result_count"] == 0
    assert result["results"] == []


def test_search_respects_top_k():
    result = search("order shipping refund account", top_k=2)
    assert len(result["results"]) <= 2
