# Phase 4 Plan 02 Summary

- Added `Settings.impact_max_depth: int = 3` in `backend/app/core/config.py`.
- Created `backend/app/intelligence/impact.py` (`classify_entity_diffs`, `compute_downstream_impacts`) using `nx.DiGraph` + `nx.single_source_dijkstra` (`high`/depth 3 for `deleted`/`signature_changed`, `warning`/depth 1 for `body_changed`, 0-hop origin sibling isolation).
- Wired in-place `ImpactResult` upserts by `(change_set_id, affected_entity_id)` and branch-isolated `ContextRecord.invalidated_by_commit` updates (leaving `verification_status` untouched) into `backend/app/domain/indexing/service.py`.
- Created `backend/app/domain/impact/service.py` with 5-state `evaluate_context_freshness_batch`, `IS NULL`-safe per-actor/per-task `acknowledge_impact`, `list_impact_warnings`, and `UNTRUSTED_DATA_NOTICE`.
- Upgraded `context/service.py`, `checkpoints/service.py`, `schemas/context.py`, and `schemas/checkpoints.py` for cross-commit `stable_key` matching, `TaskEntityLink` replacement on checkpoint supersession, inline `impact_warnings`, and `untrusted_data: true` framing.
- Verified via `backend/tests/test_impact_and_freshness.py`.
