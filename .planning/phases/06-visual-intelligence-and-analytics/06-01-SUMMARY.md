# 06-01 Summary
Private/shared scopes (404 to other actors), decision_rationale/rejected_alternatives in structured_payload (preserved through compression), ContextConflict create/list/resolve (human-only, audited, tenant 404), GET /checkpoints/history, RetrievalCache.invalidate_repo on all writes. Tests: test_scopes_conflicts_and_history.py. Commit ff515a3.
