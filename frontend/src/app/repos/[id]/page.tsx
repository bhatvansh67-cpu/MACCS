"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ActivityResponse,
  Branch,
  ContextItem,
  ImpactListResponse,
  ImpactWarning,
  Repository,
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!repoId) return;
    try {
      const [r, b, c, imp, a] = await Promise.all([
        apiFetch<Repository>(`/api/v1/repositories/${repoId}`),
        apiFetch<Branch[]>(`/api/v1/repositories/${repoId}/branches`),
        apiFetch<{ items: ContextItem[] }>(`/api/v1/contexts?repository_id=${repoId}`),
        apiFetch<ImpactListResponse>(`/api/v1/impact/${repoId}?unacknowledged_only=true`),
        apiFetch<ActivityResponse>(`/api/v1/repositories/${repoId}/activity`),
      ]);
      setRepo(r);
      setBranches(b);
      setContexts(c.items);
      setImpacts(imp.items);
      setActivity(a);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load repository");
    } finally {
      setLoading(false);
    }
  }, [repoId]);

  useEffect(() => {
    void load();
  }, [load]);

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
          <h1 className="text-2xl font-semibold text-white">{repo.full_name}</h1>
          <p className="text-sm text-slate-400">
            Status: <span className="text-slate-200">{repo.index_status}</span> · Branch:{" "}
            <span className="text-slate-200">{repo.default_branch}</span>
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
                      className="rounded border border-emerald-700 px-2.5 py-1 text-emerald-300 hover:bg-emerald-950"
                    >
                      Verify
                    </button>
                    <button
                      type="button"
                      onClick={() => updateContextStatus(ctx.id, "conflicted")}
                      className="rounded border border-amber-700 px-2.5 py-1 text-amber-300 hover:bg-amber-950"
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
      </section>
    </div>
  );
}
