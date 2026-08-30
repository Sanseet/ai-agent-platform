from app.intent_router import route


def test_routes_order_id_to_order_status():
    routed = route("What's the status of order #42?")
    assert routed.tool_name == "db_get_order_status"
    assert routed.arguments == {"order_id": 42}


def test_routes_order_id_without_hash():
    routed = route("check order 7 please")
    assert routed.tool_name == "db_get_order_status"
    assert routed.arguments == {"order_id": 7}


def test_routes_system_metrics_keywords():
    for query in ["how's the CPU doing", "check server memory usage", "what's the disk usage"]:
        routed = route(query)
        assert routed.tool_name == "system_metrics"


def test_routes_sales_summary_keywords():
    routed = route("give me a sales summary")
    assert routed.tool_name == "db_get_sales_summary"


def test_routes_customer_name_to_customer_orders():
    routed = route("show me orders for Asha Rao")
    assert routed.tool_name == "db_get_customer_orders"
    assert routed.arguments["customer_name"] == "Asha Rao"


def test_routes_policy_question_to_search():
    routed = route("what is your refund policy?")
    assert routed.tool_name == "search_knowledge_base"
    assert routed.arguments["query"] == "what is your refund policy?"


def test_unmatched_query_falls_back_to_search():
    routed = route("tell me something interesting")
    assert routed.tool_name == "search_knowledge_base"


def test_order_id_takes_priority_over_other_keywords():
    # "order" + a number should win even if other keywords are present.
    routed = route("order 5 sales status please")
    assert routed.tool_name == "db_get_order_status"
    assert routed.arguments == {"order_id": 5}


# --- eligibility-chain detection (used by agent.py to decide whether to
# run the two-step chain instead of a single route() call) ---

from app.intent_router import extract_order_id, is_eligibility_question


def test_extract_order_id_present():
    assert extract_order_id("is order 4 eligible for a refund?") == 4


def test_extract_order_id_absent():
    assert extract_order_id("what is your refund policy?") is None


def test_is_eligibility_question_true_for_refund_cancel_keywords():
    assert is_eligibility_question("can I get a refund on order 4?") is True
    assert is_eligibility_question("can I cancel order 4?") is True
    assert is_eligibility_question("is order 4 eligible for return?") is True


def test_is_eligibility_question_false_for_plain_status_query():
    assert is_eligibility_question("what is the status of order 4?") is False
