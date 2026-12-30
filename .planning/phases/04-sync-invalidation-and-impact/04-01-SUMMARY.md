# Phase 4 Plan 01 Summary

- Pinned `networkx>=3.4,<4.0` (`3.7` locked in `backend/uv.lock`) with `"networkx.*"` mypy override.
- Added `ImpactAcknowledgement` ORM model in `backend/app/models/graph.py` (exported in `app/models/__init__.py`) and reversible Alembic migration `backend/migrations/versions/0002_impact_acknowledgements.py`.
- Upgraded `backend/app/intelligence/parsers/ts_js.py` with `_sha256_bytes`, `_collapse_ws`, `_declaration_signature`, and reusable `parse_ts_js_file` storing normalized `content_sha256` and `raw_imports`.
- Upgraded `backend/app/domain/indexing/service.py` with baseline SHA resolution, parent AST reuse on unchanged TS/JS files, in-place `ChangeSet` upsert, and default-branch watermark isolation.
- Added same-repo `pull_request` handling (`opened`, `synchronize`, `reopened`), `ignored_fork_pr` guard, and `before_sha`/`base_sha` hints across `webhooks.py` and `workers/main.py`.
- Verified via `backend/tests/test_incremental_sync_and_pr.py`.
