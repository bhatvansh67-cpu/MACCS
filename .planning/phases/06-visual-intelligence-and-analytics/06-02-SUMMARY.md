# 06-02 Summary
GET /repositories/{id}/subgraph (bounded <=500, focus BFS, status_label + line_style) and /analytics; AgentSubscription + reversible 0004; in-process SSE hub (/subscriptions/stream) + HMAC X-MACCS-Signature-256 webhooks; events on index/impact/conflicts; OpenAPI regenerated. Tests: test_subgraph_analytics_and_events.py. Commit ff515a3.
