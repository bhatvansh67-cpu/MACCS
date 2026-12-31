# Security & Prompt-Injection Review (Phase 7)

| Control | Requirement | Evidence |
|---|---|---|
| Tenant & repo isolation (404 across orgs) | NFR-001 | `test_tenant_isolation_and_keys.py`, `test_audit_and_retention.py`, `test_subgraph_analytics_and_events.py`, `test_scopes_conflicts_and_history.py` |
| Secret scanning on writes | NFR-002 | `assert_no_secrets` in context/checkpoint/conflict writes; `test_context_*` rejection tests |
| Webhook HMAC + replay protection | NFR-004 | `test_webhooks*.py`; delivery id uniqueness |
| Prompt-injection: all returned project data marked untrusted | NFR-006 | `test_scip_and_security.py::test_prompt_injection_stays_data` |
| Security headers, body cap, rate limit | hardening | `test_scip_and_security.py::test_scip_ingest_headers_and_rate_limit` |
| Private scope enforcement | REQ-025 | `test_scopes_conflicts_and_history.py` |
| Outbound webhook signing | REQ-085 | `X-MACCS-Signature-256` test |
| Audit append-only, admin-only | REQ-006 | no mutation endpoints; `test_audit_and_retention.py` |

## Residual risks
- In-process rate limiter/SSE hub (single node).
- SCIP ingestion trusts the uploaded JSON structure but only maps onto existing entities; unmapped occurrences are counted, never stored.
- Encryption at rest/TLS are deployment concerns (NFR-003).
