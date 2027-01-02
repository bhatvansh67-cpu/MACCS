# Plan 07-02 Summary — Optional SCIP Edges & Security Hardening

**Commit:** `fd84dbe`
**Status:** Complete

## Delivered
- Optional SCIP JSON ingestion (`backend/app/intelligence/scip.py`, `POST /api/v1/repositories/{id}/scip`): accepts `scip print --json` output (size-capped, no external `scip` binary executed), maps definitions/references to existing `CodeEntity` rows, and idempotently adds `DependencyEdge(edge_type="references", evidence_source="scip")`.
- Security middleware (`backend/app/core/security_headers.py`, wired in `backend/app/main.py`): security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, API CSP), JSON body-size cap, and configurable per-IP+actor write rate limiting (`429`).
- Prompt-injection regression tests confirming retrieved/checkpoint/MCP text carries `untrusted_data=true` + `trust_notice` and malicious strings stay inside data fields (`backend/tests/test_scip_and_security.py`).

## Verification
- `ruff check .`, `ruff format --check .`, `mypy app` (78 source files), and `pytest -q` (**46 passed**).
