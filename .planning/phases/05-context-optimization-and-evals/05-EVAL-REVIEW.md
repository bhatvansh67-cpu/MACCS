# Evaluation Coverage Audit — MACCS / SCI (`05-EVAL-REVIEW.md`)

**Date:** 2027-01-02
**Audited Scope:** Phase 5 (Context Optimization & Evals), plus connected AI/trust checks in Phases 4 & 7
**Source of Truth:** `Shared_Context_Intelligence_PRD.md` (§10–§11), `Shared_Context_Intelligence_TRD.md` (§8.7, §18.4), `backend/app/intelligence/embeddings.py`, and `backend/tests/`
**Note:** No `AI-SPEC.md` exists in the repo; audited against PRD §10–§11 and TRD §8.7 / §18.4 directly.

---

## Overall Verdict

**Score:** **52 / 100** (**PARTIAL — Deterministic invariants strong, real semantic & quality evals missing**)

Unit-level safety, deduplication, compression invariants, prompt-injection containment, staleness propagation, and latency pass cleanly. However, **PRD §10.3 ("token savings must not be evaluated alone") and TRD §18.4 (curated multi-case evaluation datasets)** are not yet met: there is no labelled retrieval benchmark, no real semantic embedding evaluation, no task-quality regression check, and no token-estimator calibration against a real tokenizer.

---

## Dimension Scorecard

| Dimension | Status | Evidence | Gap |
|---|---|---|---|
| **1. Prompt-Injection & Trust Boundaries (`NFR-006`)** | **COVERED** | `test_scip_and_security.py::test_prompt_injection_stays_data`; `test_mvp_gate_e2e.py` asserts `untrusted_data=True`, `trust_notice`, verbatim containment, zero promotion to warnings | Test only covers 2 literal attack strings; no indirect/markdown/unicode smuggling cases. |
| **2. Staleness, Freshness & Multi-Agent Propagation (`REQ-042`–`045`)** | **COVERED** | `test_mvp_gate_e2e.py` (`(3,3)` and `(4,5)` N×M matrix): signature change → `invalidated` (preserves `verification_status`), untouched → `current`, per-actor ack isolation | Synthetic 2-layer repo only; no barrel cycles, dynamic imports, or false-positive/negative precision-recall metric. |
| **3. State-Preserving Deduplication & Ranking** | **PARTIAL** | `test_hybrid_ranking_and_dedup.py` verifies `verified > conflicted` and preserves conflicted duplicates | Only 1 micro-fixture (3 records); no pairwise ranking eval across hard negatives or stale-but-semantically-close records. |
| **4. Compression Invariants & Token Budget Overflow** | **PARTIAL** | `test_retrieval_optimization_eval.py` checks signatures/paths/commits/blockers survive and overflow warns | No non-trivial multi-paragraph prose/code test or critical-context omission rate across a corpus. |
| **5. Token Reduction vs. Fair Baseline (`PRD §11`)** | **MISSING** | `test_eval_token_reduction_delta_cache_and_latency` checks `>=30%` reduction on **4 identical duplicate records** | Inflated/trivial baseline (dedup alone gives 75%); violates PRD §11 (*"Do not compare against an arbitrary inflated prompt"*). |
| **6. Retrieval Precision / Recall / MRR Dataset (`PRD §10.1`)** | **MISSING** | Only single-record retrieval in `test_embedding_persisted_and_hybrid_retrieval` | No labelled query-to-record golden set (relevant, irrelevant distractors, renamed/deleted, branch-divergent cases per TRD §18.4). |
| **7. Real Semantic Embeddings & `pgvector` Recall** | **MISSING** | `embeddings.py` uses deterministic `_local_hash_embed` (feature hashing); `test_local_hash_embeddings_and_cosine_similarity` checks lexical overlap only | Zero evaluation on a real semantic model (synonym/paraphrase queries), no `pgvector` index recall test on Postgres, **and silent fallback bug** at `embeddings.py:52` (missing API key silently stores hash vectors when `embedding_provider="openai_compat"`!). |
| **8. Task-Quality Guardrail Regression (`PRD §10.3`)** | **MISSING** | None | No automated check comparing task accuracy / test pass rate / critical-omission rate with optimization ON vs. OFF. |
| **9. Token Estimator Calibration** | **MISSING** | `token_estimator.py` uses `approx_chars_4` | Never validated against provider `actual_tokens` (code typically tokenizes at ~2.8–3.5 chars/token, so `chars/4` underestimates TS/JS code). |
| **10. Latency & Caching (`NFR-007`)** | **COVERED** | `test_eval_token_reduction_delta_cache_and_latency` + `scripts/load_test.py` (`07-LOAD.md`: 3,000 entities, `standard_p95_s=0.021`, `cached_p95_s=0.012`, `subgraph_max_s=0.154`) | Measured on local SQLite, not `postgres:17-alpine` + `pgvector` under concurrent load. |
| **11. Production Feedback / Online Monitoring (`PRD §11`)** | **MISSING** | `RetrievalEvent` logs `estimated_tokens`, `cache_hit`, `latency_ms` (`actual_tokens` always `None`) | No feedback endpoint/recording for developer corrections, actual provider tokens, or online drift alerts. |
| **12. Secret-Scanner Recall / False Positives (`NFR-002`)** | **PARTIAL** | `test_snapshot_and_secrets.py` checks `.env`, AWS/GitHub tokens, RSA headers | No false-positive test on normal TS/JS identifiers/hashes or split/multiline secret patterns. |

---

## Key Risks Uncovered

1. **Silent vector-space corruption (`backend/app/intelligence/embeddings.py:52`):** When `embedding_provider="openai_compat"` and `embedding_api_key` is blank, `embed_texts()` silently falls back to `_local_hash_embed()`. That mixes incompatible vector spaces in the same table without raising an error.
2. **Misleading token-savings benchmark (`test_retrieval_optimization_eval.py:67`):** Claiming `>=30%` reduction from 4 identical copies doesn't validate real compression efficiency or guard against dropping useful context.
3. **Zero synonym/paraphrase retrieval quality:** Local feature hashing fails on semantic queries (*"sign-in timeout"* vs. *"auth session expiration"*).

---

## Concise Remediation Plan (Prioritized)

1. **Fix silent fallback in `embeddings.py:52` (FIXED):** `embed_texts()` raises `ValueError` whenever `embedding_provider == "openai_compat"` and `embedding_api_key` is blank; `Settings` also refuses startup in `ENV=production` without the key, and `.env.example` now documents all `EMBEDDING_*` vars.
2. **Add a labelled golden retrieval dataset (FIXED):** Added `backend/tests/fixtures/eval_dataset.json` (18 records, 20 queries) + `backend/tests/test_golden_retrieval_eval.py` asserting `Recall@5 >= 0.85`, `MRR >= 0.75`, **0 cross-branch leaks**, and **0 missed invalidated/conflicted warnings** (which caught and fixed a real bug where `evaluate_context_freshness_batch` ignored `rec.invalidated_by_commit`).
3. **Replace the 4-duplicate token-savings test with a fair baseline (FIXED):** `test_eval_token_reduction_delta_cache_and_latency` now uses 3 distinct non-duplicate noisy records, asserts `>=15%` compression-only savings, and verifies 100% survival of critical signatures and commit SHAs.
4. **Calibrate `approx_chars_4` against a real tokenizer on TS/JS code** (or document the underestimation factor / switch to `tiktoken` when `openai_compat` is active).
5. **Run Postgres + `pgvector` benchmark in CI** once real embeddings are enabled, and add an optional `actual_tokens` + `quality_feedback` PATCH endpoint on `RetrievalEvent`.
6. **Expand `test_prompt_injection_stays_data` & `test_snapshot_and_secrets`** with 5–10 realistic edge cases (markdown-wrapped instructions, unicode homoglyphs, benign hash false-positive check).
