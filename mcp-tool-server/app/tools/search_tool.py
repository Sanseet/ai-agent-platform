"""Search Tool: keyword search over a small local knowledge base.

Deliberate scope decision: a real product would call an external search
API (Tavily, Bing, etc.), which needs a paid key and outbound internet
access from every environment that runs this project -- including
whoever is grading/demoing it. Swapping this out for a real API later is
a ~10 line change (replace `_search_corpus` with an HTTP call) because the
rest of the system only depends on the `search(query)` function
signature, not on how it's implemented.
"""
from __future__ import annotations

import re

_KNOWLEDGE_BASE = [
    {
        "id": "kb-1",
        "title": "Order cancellation policy",
        "text": (
            "Orders can be cancelled within 24 hours of purchase if the "
            "status is still 'pending'. Once an order is 'shipped', it "
            "cannot be cancelled and must be returned after delivery."
        ),
    },
    {
        "id": "kb-2",
        "title": "Shipping timelines",
        "text": (
            "Standard shipping takes 3-5 business days. Orders placed "
            "before 2 PM are processed the same day and move to "
            "'shipped' status within 24 hours."
        ),
    },
    {
        "id": "kb-3",
        "title": "Refund process",
        "text": (
            "Refunds for cancelled or returned orders are issued to the "
            "original payment method within 5-7 business days after the "
            "order status is updated to 'cancelled'."
        ),
    },
    {
        "id": "kb-4",
        "title": "Account and email changes",
        "text": (
            "Customers can update their registered email from the "
            "account settings page. Order history is tied to the "
            "customer id, not the email, so past orders remain visible "
            "after an email change."
        ),
    },
    {
        "id": "kb-5",
        "title": "System status and metrics",
        "text": (
            "Live CPU, memory, and disk usage for the host running the "
            "platform can be checked using the system metrics tool, "
            "useful for diagnosing slow responses."
        ),
    },
]


def _score(query_terms: set[str], doc_text: str) -> int:
    doc_terms = set(re.findall(r"[a-z0-9]+", doc_text.lower()))
    return len(query_terms & doc_terms)


def search(query: str, top_k: int = 3) -> dict:
    query_terms = set(re.findall(r"[a-z0-9]+", query.lower()))
    scored = [
        (_score(query_terms, doc["title"] + " " + doc["text"]), doc)
        for doc in _KNOWLEDGE_BASE
    ]
    scored = [item for item in scored if item[0] > 0]
    scored.sort(key=lambda item: item[0], reverse=True)

    results = [doc for _, doc in scored[:top_k]]
    return {"query": query, "results": results, "result_count": len(results)}
