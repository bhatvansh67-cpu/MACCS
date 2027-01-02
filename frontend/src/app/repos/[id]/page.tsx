"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import SubgraphExplorer from "@/components/SubgraphExplorer";
import {
  ActivityResponse,
  AnalyticsResponse,
  Branch,
  CheckpointHistoryItem,
  ConflictItem,
  ContextItem,
  ImpactListResponse,
  ImpactWarning,
  Repository,
  API_URL,
  apiFetch,
} from "@/lib/api";

function freshnessBadgeClass(freshness: string): string {
  switch (freshness) {
    case "invalidated":
      return "border-rose-700 text-rose-200";
    case "needs_revalidation":
      return "border-amber-700 text-amber-200";
    case "current":
      return "border-emerald-700 text-emerald-200";
    default:
      return "border-slate-700 text-slate-300";
  }
}

export default function RepoDetailPage() {
  const params = useParams<{ id: string }>();
  const repoId = params?.id;

  const [repo, setRepo] = useState<Repository | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [contexts, setContexts] = useState<ContextItem[]>([]);
  const [impacts, setImpacts] = useState<ImpactWarning[]>([]);
  const [activity, setActivity] = useState<ActivityResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [conflicts, setConflicts] = useState<ConflictItem[]>([]);
  const [history, setHistory] = useState<CheckpointHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<"connecting" | "live" | "offline">("connecting");

  const load = useCallback(async () => {
    if (!repoId) return;
    try {
      const r = await apiFetch<Repository>(`/api/v1/repositories/${repoId}`);
      setRepo(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository");
      setLoading(false);
      return;
    }

    const [b, c, imp, a, an, cf, hist] = await Promise.allSettled([
      apiFetch<Branch[]>(`/api/v1/repositories/${repoId}/branches`),
      apiFetch<{ items: ContextItem[] }>(`/api/v1/contexts?repository_id=${repoId}`),
      apiFetch<ImpactListResponse>(`/api/v1/impact/${repoId}?unacknowledged_only=true`),
      apiFetch<ActivityResponse>(`/api/v1/repositories/${repoId}/activity`),
      apiFetch<AnalyticsResponse>(`/api/v1/repositories/${repoId}/analytics`),
      apiFetch<ConflictItem[]>(`/api/v1/contexts/conflicts?repository_id=${repoId}&status=open`),
      apiFetch<CheckpointHistoryItem[]>(`/api/v1/checkpoints/history?repository_id=${repoId}`),
    ]);
    const warnings: string[] = [];
    if (b.status === "fulfilled") setBranches(b.value);
    else warnings.push("branches");
    if (c.status === "fulfilled") setContexts(c.value.items);
    else warnings.push("contexts");
    if (imp.status === "fulfilled") setImpacts(imp.value.items);
    else warnings.push("impact warnings");
    if (a.status === "fulfilled") setActivity(a.value);
    else warnings.push("activity");
    if (an.status === "fulfilled") setAnalytics(an.value);
    else warnings.push("analytics");
    if (cf.status === "fulfilled") setConflicts(cf.value);
    else warnings.push("conflicts");
    if (hist.status === "fulfilled") setHistory(hist.value);
    else warnings.push("checkpoint history");

    setError(warnings.length > 0 ? `Some sections failed to load: ${warnings.join(", ")}.` : null);
    setLoading(false);
  }, [repoId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!repoId || typeof EventSource === "undefined") {
      setLiveStatus("offline");
      return;
    }
    const es = new EventSource(
      `${API_URL}/api/v1/subscriptions/stream?repository_id=${repoId}`,
      { withCredentials: true }
    );
    const refresh = () => void load();
    es.onopen = () => setLiveStatus("live");
    ["repository.indexed", "impact.detected", "context.conflict_created", "context.conflict_resolved"].forEach(
      (t) => es.addEventListener(t, refresh)
    );
    es.onerror = () => {
      setLiveStatus("offline");
      es.close();
    };
    return () => es.close();
  }, [repoId, load]);

  async function resolveConflict(id: string, winner: string) {
    try {
      await apiFetch(`/api/v1/contexts/conflicts/${id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ winning_record_id: winner }),
      });
      setMessage("Conflict resolved.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve conflict");
    }
  }

  async function updateContextStatus(contextId: string, status: "verified" | "conflicted") {
    try {
      await apiFetch(`/api/v1/contexts/${contextId}/verify`, {
        method: "POST",
        body: JSON.stringify({ verification_status: status }),
      });
      setMessage(`Context marked ${status}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  }

  async function acknowledgeWarning(impactId: string) {
    try {
      await apiFetch(`/api/v1/impact/${impactId}/acknowledge`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMessage("Impact warning acknowledged.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge warning");
    }
  }

  async function triggerIndex() {
    if (!repoId) return;
    try {
      await apiFetch(`/api/v1/repositories/${repoId}/index`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMessage("Indexing job enqueued.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to trigger indexing");
    }
  }

  if (loading) return <p className="text-sm text-slate-400">Loading repository...</p>;
  if (error && !repo) {
    return (
      <div role="alert" className="rounded-lg border border-rose-800 bg-rose-950/40 p-4 text-sm text-rose-200">
        {error}
      </div>
    );
  }
  if (!repo) return null;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            href="/"
            className="mb-1 inline-block text-xs text-slate-400 hover:text-white focus:outline-none focus:underline"
          >
            &larr; Repositories
          </Link>
          <h1 className="text-2xl font-semibold text-white">{repo.full_name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-400">
            <span>
              Status: <span className="text-slate-200">{repo.index_status}</span>
            </span>
            <span>·</span>
            <span>
              Branch: <span className="font-mono text-slate-200">{repo.default_branch}</span>
            </span>
            <span
              className={`rounded border px-2 py-0.5 text-xs ${
                liveStatus === "live"
                  ? "border-emerald-700 text-emerald-300"
                  : "border-slate-700 text-slate-400"
              }`}
            >
              {liveStatus === "live" ? "Live updates" : "Offline"}
            </span>
          </p>
        </div>
        <button
          type="button"
          onClick={triggerIndex}
          className="rounded-lg bg-sky-500 px-4 py-2 text-xs font-medium text-slate-950 hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300"
        >
          Trigger Indexing
        </button>
      </div>

      {message && (
        <p role="status" className="rounded-lg border border-emerald-800 bg-emerald-950/40 p-3 text-xs text-emerald-200">
          {message}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg border border-rose-800 bg-rose-950/40 p-3 text-xs text-rose-200">
          {error}
        </p>
      )}

      {analytics && (
        <section aria-labelledby="analytics-heading" className="space-y-3">
          <h2 id="analytics-heading" className="text-lg font-medium text-white">
            Token &amp; Context Health
          </h2>
          <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">Retrievals</dt>
              <dd className="mt-1 text-lg font-semibold text-white">
                {analytics.retrieval_summary.total_requests}
              </dd>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">Cache hit rate</dt>
              <dd className="mt-1 text-lg font-semibold text-white">
                {Math.round(analytics.retrieval_summary.cache_hit_rate * 100)}%
              </dd>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">Est. tokens</dt>
              <dd className="mt-1 text-lg font-semibold text-white">
                {analytics.retrieval_summary.total_estimated_tokens}
              </dd>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">p95 latency</dt>
              <dd className="mt-1 text-lg font-semibold text-white">
                {analytics.retrieval_summary.p95_latency_ms} ms
              </dd>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">Open conflicts</dt>
              <dd className="mt-1 text-lg font-semibold text-white">
                {analytics.context_health.open_conflicts}
              </dd>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-900/50 p-3">
              <dt className="text-xs uppercase tracking-wide text-slate-400">Freshness</dt>
              <dd className="mt-1 text-sm font-medium text-slate-200">
                {Object.entries(analytics.context_health.by_freshness_status)
                  .filter(([, n]) => n > 0)
                  .map(([k, n]) => `${k}=${n}`)
                  .join(", ") || "—"}
              </dd>
            </div>
          </dl>
        </section>
      )}

      <SubgraphExplorer repoId={repo.id} />

      <section aria-labelledby="conflicts-heading" className="space-y-3">
        <h2 id="conflicts-heading" className="text-lg font-medium text-white">
          Open Conflicts ({conflicts.length})
        </h2>
        {conflicts.length === 0 ? (
          <p className="text-sm text-slate-400">No open conflicts.</p>
        ) : (
          <ul className="space-y-2">
            {conflicts.map((c) => (
              <li key={c.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-300">
                <p>{c.reason}</p>
                <div className="mt-2 flex gap-2">
                  {[c.record_a_id, c.record_b_id].map((rid) => (
                    <button
                      key={rid}
                      type="button"
                      onClick={() => resolveConflict(c.id, rid)}
                      className="rounded border border-emerald-700 px-2 py-1 text-emerald-300 hover:bg-emerald-950 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                    >
                      Resolve: keep {rid.slice(0, 8)}
                    </button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="branches-heading" className="space-y-3">
        <h2 id="branches-heading" className="text-lg font-medium text-white">
          Branches
        </h2>
        {branches.length === 0 ? (
          <p className="text-sm text-slate-400">No indexed branches yet.</p>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {branches.map((b) => (
              <div key={b.id} className="rounded-lg border border-slate-800 bg-slate-900/50 p-4">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-sm text-white">{b.name}</span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                    {b.sync_status}
                  </span>
                </div>
                <p className="mt-1 font-mono text-xs text-slate-400">
                  Watermark: {b.last_indexed_commit_sha?.slice(0, 10) ?? "—"}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="impact-heading" className="space-y-3">
        <h2 id="impact-heading" className="text-lg font-medium text-white">
          Impact Warnings ({impacts.length})
        </h2>
        {impacts.length === 0 ? (
          <p className="text-sm text-slate-400">No unacknowledged impact warnings.</p>
        ) : (
          <div className="space-y-3">
            {impacts.map((w) => (
              <div
                key={w.id}
                className="flex flex-wrap items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900/50 p-4"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-white">{w.symbol_name ?? w.file_path}</span>
                    <span className="font-mono text-xs text-slate-400">{w.file_path}</span>
                    <span
                      className={`rounded border px-2 py-0.5 text-xs ${
                        w.severity === "high"
                          ? "border-rose-700 text-rose-200"
                          : "border-amber-700 text-amber-200"
                      }`}
                    >
                      severity: {w.severity}
                    </span>
                  </div>
                  <p className="font-mono text-xs text-slate-400">
                    Evidence: {w.evidence_path.join(" -> ")}
                  </p>
                  {w.impacted_task_ids.length > 0 && (
                    <p className="text-xs text-slate-400">
                      Tasks: {w.impacted_task_ids.join(", ")}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => acknowledgeWarning(w.id)}
                  className="rounded border border-sky-700 px-3 py-1 text-xs text-sky-200 hover:bg-sky-950 focus:outline-none focus:ring-2 focus:ring-sky-300"
                >
                  Acknowledge
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="context-heading" className="space-y-3">
        <h2 id="context-heading" className="text-lg font-medium text-white">
          Shared Context ({contexts.length})
        </h2>
        {contexts.length === 0 ? (
          <p className="text-sm text-slate-400">No context records saved yet.</p>
        ) : (
          <div className="space-y-3">
            {contexts.map((ctx) => (
              <article
                key={ctx.id}
                className="rounded-lg border border-slate-800 bg-slate-900/50 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="font-medium text-white">{ctx.title}</h3>
                  <div className="flex items-center gap-2 text-xs">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                      {ctx.context_type}
                    </span>
                    <span className="rounded border border-slate-700 px-2 py-0.5 text-slate-200">
                      status: {ctx.verification_status}
                    </span>
                    <span
                      className={`rounded border px-2 py-0.5 ${freshnessBadgeClass(ctx.freshness_status || "unknown")}`}
                    >
                      freshness: {ctx.freshness_status || "unknown"}
                    </span>
                  </div>
                </div>
                <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{ctx.content}</p>
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                  <span>
                    Source: {ctx.source_type} ({ctx.source_reference})
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => updateContextStatus(ctx.id, "verified")}
                      className="rounded border border-emerald-700 px-2.5 py-1 text-emerald-300 hover:bg-emerald-950 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                    >
                      Verify
                    </button>
                    <button
                      type="button"
                      onClick={() => updateContextStatus(ctx.id, "conflicted")}
                      className="rounded border border-amber-700 px-2.5 py-1 text-amber-300 hover:bg-amber-950 focus:outline-none focus:ring-2 focus:ring-amber-400"
                    >
                      Dispute
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="checkpoints-heading" className="space-y-3">
        <h2 id="checkpoints-heading" className="text-lg font-medium text-white">
          Recent Checkpoints
        </h2>
        {!activity || activity.recent_checkpoints.length === 0 ? (
          <p className="text-sm text-slate-400">No checkpoints recorded yet.</p>
        ) : (
          <ul className="space-y-2">
            {activity.recent_checkpoints.map((cp) => (
              <li
                key={cp.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-900/50 px-4 py-3 text-sm"
              >
                <div>
                  <span className="font-medium text-white">{cp.task_title}</span>
                  <span className="ml-2 font-mono text-xs text-slate-400">({cp.task_id})</span>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  {cp.working_tree_dirty && (
                    <span className="rounded border border-amber-700 px-2 py-0.5 text-amber-300">
                      dirty working tree
                    </span>
                  )}
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                    {cp.checkpoint_status}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
        {history.length > 0 && (
          <details className="text-xs text-slate-300">
            <summary className="cursor-pointer">Checkpoint History ({history.length})</summary>
            <ul className="mt-2 space-y-1">
              {history.map((h) => (
                <li key={h.id}>
                  {h.task_id} · {h.checkpoint_status}
                  {h.supersedes_id ? ` · supersedes ${h.supersedes_id.slice(0, 8)}` : ""}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>
    </div>
  );
}
