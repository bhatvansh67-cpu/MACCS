"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import StatusIcon from "@/components/StatusIcon";
import SubgraphExplorer from "@/components/SubgraphExplorer";
import {
  API_URL,
  ActivityResponse,
  AnalyticsResponse,
  Branch,
  CheckpointHistoryItem,
  ConflictItem,
  ContextItem,
  ImpactListResponse,
  ImpactWarning,
  Repository,
  apiFetch,
} from "@/lib/api";

type RepoTab = "activity" | "map" | "memory" | "health";
type MemoryFilter = "all" | "verified" | "unverified" | "stale" | "conflicted" | "historical" | "private";

const CONTEXT_TYPES = [
  "architecture_decision",
  "implementation_fact",
  "interface",
  "discovery",
  "issue",
  "task_state",
] as const;

function freshnessBadgeClass(freshness: string): string {
  switch (freshness) {
    case "invalidated":
      return "border-rose-500/30 bg-rose-500/10 text-rose-300";
    case "needs_revalidation":
      return "border-amber-500/30 bg-amber-500/10 text-amber-300";
    case "current":
      return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
    default:
      return "border-slate-700 bg-slate-800/60 text-slate-300";
  }
}

function verificationBadgeClass(status: string): string {
  switch (status) {
    case "verified":
      return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
    case "conflicted":
      return "border-rose-500/30 bg-rose-500/10 text-rose-300";
    case "historical":
      return "border-slate-700 bg-slate-800/60 text-slate-400";
    default:
      return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  }
}

function verificationLabel(status: string): string {
  if (status === "verified") return "Verified";
  if (status === "unverified") return "AI-unverified";
  if (status === "proposed") return "Proposed";
  if (status === "conflicted") return "Conflicted";
  return status;
}

function verificationIconKind(status: string): "verified" | "warning" | "conflict" {
  if (status === "verified") return "verified";
  if (status === "conflicted") return "conflict";
  return "warning";
}

export default function RepoDetailPage() {
  const params = useParams<{ id: string }>();
  const repoId = params?.id;

  const [tab, setTab] = useState<RepoTab>("activity");
  const [repo, setRepo] = useState<Repository | null>(null);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [contexts, setContexts] = useState<ContextItem[]>([]);
  const [contextsTotal, setContextsTotal] = useState(0);
  const [impacts, setImpacts] = useState<ImpactWarning[]>([]);
  const [activity, setActivity] = useState<ActivityResponse | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [conflicts, setConflicts] = useState<ConflictItem[]>([]);
  const [history, setHistory] = useState<CheckpointHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<"connecting" | "live" | "offline">("connecting");

  // Memory filters & + New Decision drawer
  const [memoryQuery, setMemoryQuery] = useState("");
  const [memoryFilter, setMemoryFilter] = useState<MemoryFilter>("all");
  const [showNewDecision, setShowNewDecision] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newType, setNewType] = useState<(typeof CONTEXT_TYPES)[number]>("architecture_decision");
  const [newScope, setNewScope] = useState<"shared" | "private">("shared");
  const [newSourceRef, setNewSourceRef] = useState("");
  const [newContent, setNewContent] = useState("");
  const [newRationale, setNewRationale] = useState("");
  const [savingDecision, setSavingDecision] = useState(false);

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
      apiFetch<{ items: ContextItem[]; total: number }>(
        `/api/v1/contexts?repository_id=${repoId}&limit=200`
      ),
      apiFetch<ImpactListResponse>(`/api/v1/impact/${repoId}?unacknowledged_only=true`),
      apiFetch<ActivityResponse>(`/api/v1/repositories/${repoId}/activity`),
      apiFetch<AnalyticsResponse>(`/api/v1/repositories/${repoId}/analytics`),
      apiFetch<ConflictItem[]>(`/api/v1/contexts/conflicts?repository_id=${repoId}&status=open`),
      apiFetch<CheckpointHistoryItem[]>(`/api/v1/checkpoints/history?repository_id=${repoId}`),
    ]);
    const warnings: string[] = [];
    if (b.status === "fulfilled") setBranches(b.value);
    else warnings.push("branches");
    if (c.status === "fulfilled") {
      setContexts(c.value.items);
      setContextsTotal(c.value.total ?? c.value.items.length);
    } else warnings.push("contexts");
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

  const unverifiedContexts = useMemo(
    () => contexts.filter((c) => c.verification_status === "unverified"),
    [contexts]
  );

  const attentionCount = conflicts.length + impacts.length + unverifiedContexts.length;

  const filteredContexts = useMemo(() => {
    const q = memoryQuery.trim().toLowerCase();
    return contexts.filter((c) => {
      if (memoryFilter === "verified" && c.verification_status !== "verified") return false;
      if (
        memoryFilter === "unverified" &&
        c.verification_status !== "unverified" &&
        c.verification_status !== "proposed"
      )
        return false;
      if (
        memoryFilter === "stale" &&
        c.freshness_status !== "invalidated" &&
        c.freshness_status !== "needs_revalidation"
      )
        return false;
      if (memoryFilter === "conflicted" && c.verification_status !== "conflicted") return false;
      if (memoryFilter === "historical" && c.verification_status !== "historical") return false;
      if (memoryFilter === "private" && c.scope !== "private") return false;
      if (!q) return true;
      return (
        c.title.toLowerCase().includes(q) ||
        c.content.toLowerCase().includes(q) ||
        c.source_reference.toLowerCase().includes(q)
      );
    });
  }, [contexts, memoryFilter, memoryQuery]);

  async function resolveConflict(id: string, winner: string) {
    setBusyAction(`conflict:${id}`);
    try {
      await apiFetch(`/api/v1/contexts/conflicts/${id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ winning_record_id: winner }),
      });
      setMessage("Conflict resolved.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resolve conflict");
    } finally {
      setBusyAction(null);
    }
  }

  async function updateContextStatus(contextId: string, status: "verified" | "conflicted") {
    setBusyAction(`verify:${contextId}`);
    try {
      await apiFetch(`/api/v1/contexts/${contextId}/verify`, {
        method: "POST",
        body: JSON.stringify({ verification_status: status }),
      });
      setMessage(`Context marked ${status}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    } finally {
      setBusyAction(null);
    }
  }

  async function acknowledgeWarning(impactId: string) {
    setBusyAction(`impact:${impactId}`);
    try {
      await apiFetch(`/api/v1/impact/${impactId}/acknowledge`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMessage("Impact warning acknowledged.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to acknowledge warning");
    } finally {
      setBusyAction(null);
    }
  }

  async function triggerIndex() {
    if (!repoId) return;
    setBusyAction("index");
    try {
      await apiFetch(`/api/v1/repositories/${repoId}/index`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setMessage("Indexing job enqueued.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to trigger indexing");
    } finally {
      setBusyAction(null);
    }
  }

  async function loadMoreContexts() {
    if (!repoId || loadingMore) return;
    setLoadingMore(true);
    try {
      const next = await apiFetch<{ items: ContextItem[]; total: number }>(
        `/api/v1/contexts?repository_id=${repoId}&limit=200&offset=${contexts.length}`
      );
      setContexts((prev) => [...prev, ...next.items]);
      setContextsTotal(next.total ?? contexts.length + next.items.length);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load more contexts");
    } finally {
      setLoadingMore(false);
    }
  }

  async function handleCreateDecision(e: FormEvent) {
    e.preventDefault();
    if (!repoId || !repo) return;
    setSavingDecision(true);
    setError(null);
    setMessage(null);
    try {
      await apiFetch<ContextItem>("/api/v1/contexts", {
        method: "POST",
        body: JSON.stringify({
          repository_id: repoId,
          branch: repo.default_branch,
          context_type: newType,
          title: newTitle.trim(),
          content: newContent.trim(),
          source_type: "developer",
          source_reference: newSourceRef.trim() || "manual-decision",
          verification_status: "verified",
          scope: newScope,
          decision_rationale: newRationale.trim() || null,
        }),
      });
      setNewTitle("");
      setNewSourceRef("");
      setNewContent("");
      setNewRationale("");
      setShowNewDecision(false);
      setMessage("Decision saved.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save decision");
    } finally {
      setSavingDecision(false);
    }
  }

  if (loading) return <p className="text-sm text-slate-400">Loading repository...</p>;
  if (error && !repo) {
    return (
      <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200">
        {error}
      </div>
    );
  }
  if (!repo) return null;

  const tabs: { id: RepoTab; label: string; count?: number }[] = [
    { id: "activity", label: "Activity & Review", count: attentionCount },
    { id: "map", label: "Code Map" },
    { id: "memory", label: "Memory & Decisions", count: contexts.length },
    { id: "health", label: "Efficiency & Health" },
  ];

  const contextById = new Map(contexts.map((c) => [c.id, c]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            href="/"
            className="mb-1 inline-block text-xs text-slate-400 hover:text-white focus:outline-none focus:underline"
          >
            &larr; Mission Control
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight text-white">{repo.full_name}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <span className="rounded-full border border-slate-700 bg-[#0f1623] px-2.5 py-0.5 text-slate-200">
              {repo.index_status}
            </span>
            <span className="rounded-full border border-slate-700 bg-[#0f1623] px-2.5 py-0.5 font-mono text-slate-200">
              {repo.default_branch}
            </span>
            <span
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 ${
                liveStatus === "live"
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-slate-700 bg-[#0f1623] text-slate-400"
              }`}
            >
              <StatusIcon kind="dot" />
              {liveStatus === "live" ? "Live" : "Offline"}
            </span>
          </p>
        </div>
        <button
          type="button"
          disabled={busyAction === "index"}
          onClick={triggerIndex}
          className="rounded-lg bg-sky-400 px-4 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-sky-300"
        >
          {busyAction === "index" ? "Indexing..." : "Trigger Indexing"}
        </button>
      </div>

      <div
        role="tablist"
        aria-label="Repository workspace sections"
        className="flex flex-wrap gap-1 border-b border-slate-800 pb-px"
      >
        {tabs.map((t) => {
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              role="tab"
              type="button"
              aria-selected={active}
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 border-b-2 px-3.5 py-2.5 text-sm transition-colors focus:outline-none focus:ring-2 focus:ring-sky-400 ${
                active
                  ? "border-sky-400 font-medium text-white"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <span>{t.label}</span>
              {typeof t.count === "number" && t.count > 0 && (
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[11px] font-medium tabular-nums ${
                    t.id === "activity"
                      ? "bg-amber-500/15 text-amber-300"
                      : "bg-slate-800 text-slate-300"
                  }`}
                >
                  {t.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {message && (
        <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {message}
        </p>
      )}
      {error && (
        <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </p>
      )}

      {tab === "activity" && (
        <div role="tabpanel" aria-label="Activity & Review" className="space-y-6">
          <div
            className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border px-4 py-3 text-sm ${
              attentionCount === 0
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
                : "border-amber-500/30 bg-amber-500/10 text-amber-200"
            }`}
          >
            {attentionCount === 0 ? (
              <span className="inline-flex items-center gap-2">
                <StatusIcon kind="verified" />
                All synced — 0 conflicts, 0 impact warnings, 0 unverified notes.
              </span>
            ) : (
              <span>
                {attentionCount} item{attentionCount === 1 ? "" : "s"} need review ·{" "}
                {conflicts.length} open conflict{conflicts.length === 1 ? "" : "s"} ·{" "}
                {impacts.length} impact warning{impacts.length === 1 ? "" : "s"} ·{" "}
                {unverifiedContexts.length} unverified AI note{unverifiedContexts.length === 1 ? "" : "s"}
              </span>
            )}
          </div>

          <section aria-labelledby="conflicts-heading" className="space-y-3">
            <h2 id="conflicts-heading" className="text-base font-semibold text-white">
              Open Conflicts ({conflicts.length})
            </h2>
            {conflicts.length === 0 ? (
              <p className="text-sm text-slate-400">No open conflicts.</p>
            ) : (
              <ul className="space-y-3">
                {conflicts.map((c) => {
                  const recA = contextById.get(c.record_a_id);
                  const recB = contextById.get(c.record_b_id);
                  return (
                    <li
                      key={c.id}
                      className="space-y-3 rounded-xl border border-rose-500/30 bg-[#0f1623] p-4 text-xs text-slate-300"
                    >
                      <p className="text-sm font-medium text-white">{c.reason}</p>
                      <div className="grid gap-3 md:grid-cols-2">
                        {[
                          { id: c.record_a_id, rec: recA, label: "Record A" },
                          { id: c.record_b_id, rec: recB, label: "Record B" },
                        ].map(({ id, rec, label }) => (
                          <div
                            key={id}
                            className="flex flex-col justify-between gap-3 rounded-lg border border-slate-800 bg-[#090d14] p-3"
                          >
                            <div className="space-y-1">
                              <p className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                                {label} · <span className="font-mono">{id.slice(0, 8)}</span>
                              </p>
                              <p className="font-medium text-slate-100">{rec?.title ?? "Context record"}</p>
                              {rec && (
                                <p className="line-clamp-3 text-slate-400">{rec.content}</p>
                              )}
                            </div>
                            <button
                              type="button"
                              disabled={busyAction === `conflict:${c.id}`}
                              onClick={() => resolveConflict(c.id, id)}
                              className="self-start rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-emerald-400"
                            >
                              Resolve: keep {id.slice(0, 8)}
                            </button>
                          </div>
                        ))}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section aria-labelledby="impact-heading" className="space-y-3">
            <h2 id="impact-heading" className="text-base font-semibold text-white">
              Impact Warnings ({impacts.length})
            </h2>
            {impacts.length === 0 ? (
              <p className="text-sm text-slate-400">No unacknowledged impact warnings.</p>
            ) : (
              <div className="space-y-3">
                {impacts.map((w) => (
                  <div
                    key={w.id}
                    className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-slate-800 bg-[#0f1623] p-4"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-white">{w.symbol_name ?? w.file_path}</span>
                        <span className="font-mono text-xs text-slate-400">{w.file_path}</span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-xs ${
                            w.severity === "high"
                              ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
                              : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                          }`}
                        >
                          severity: {w.severity}
                        </span>
                      </div>
                      <p className="font-mono text-xs text-slate-400">
                        Path: {w.evidence_path.join(" → ")}
                      </p>
                      {w.impacted_task_ids.length > 0 && (
                        <p className="text-xs text-slate-400">
                          Tasks: {w.impacted_task_ids.join(", ")}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      disabled={busyAction === `impact:${w.id}`}
                      onClick={() => acknowledgeWarning(w.id)}
                      className="rounded-md border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-sky-300"
                    >
                      Acknowledge
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>

          {unverifiedContexts.length > 0 && (
            <section aria-labelledby="unverified-heading" className="space-y-3">
              <h2 id="unverified-heading" className="text-base font-semibold text-white">
                Unverified AI Notes ({unverifiedContexts.length})
              </h2>
              <div className="space-y-3">
                {unverifiedContexts.map((ctx) => (
                  <article
                    key={ctx.id}
                    className="rounded-xl border border-amber-500/30 bg-[#0f1623] p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="font-medium text-white">{ctx.title}</h3>
                      <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${verificationBadgeClass(ctx.verification_status)}`}>
                        <StatusIcon kind={verificationIconKind(ctx.verification_status)} />
                        {verificationLabel(ctx.verification_status)}
                      </span>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{ctx.content}</p>
                    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
                      <span className="font-mono">
                        {ctx.source_type}: {ctx.source_reference}
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={busyAction === `verify:${ctx.id}`}
                          onClick={() => updateContextStatus(ctx.id, "verified")}
                          className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
                        >
                          Verify
                        </button>
                        <button
                          type="button"
                          disabled={busyAction === `verify:${ctx.id}`}
                          onClick={() => updateContextStatus(ctx.id, "conflicted")}
                          className="rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
                        >
                          Dispute
                        </button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <section aria-labelledby="branches-heading" className="space-y-3">
              <h2 id="branches-heading" className="text-base font-semibold text-white">
                Branches
              </h2>
              {branches.length === 0 ? (
                <p className="text-sm text-slate-400">No indexed branches yet.</p>
              ) : (
                <div className="space-y-2">
                  {branches.map((b) => (
                    <div key={b.id} className="rounded-xl border border-slate-800 bg-[#0f1623] p-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-sm text-white">{b.name}</span>
                        <span className="rounded-full border border-slate-700 bg-[#090d14] px-2 py-0.5 text-xs text-slate-300">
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

            <section aria-labelledby="checkpoints-heading" className="space-y-3">
              <h2 id="checkpoints-heading" className="text-base font-semibold text-white">
                Recent Checkpoints
              </h2>
              {!activity || activity.recent_checkpoints.length === 0 ? (
                <p className="text-sm text-slate-400">No checkpoints recorded yet.</p>
              ) : (
                <ul className="space-y-2">
                  {activity.recent_checkpoints.map((cp) => (
                    <li
                      key={cp.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-[#0f1623] px-4 py-3 text-sm"
                    >
                      <div className="min-w-0">
                        <span className="font-medium text-white">{cp.task_title}</span>
                        <span className="ml-2 font-mono text-xs text-slate-400">({cp.task_id})</span>
                      </div>
                      <div className="flex items-center gap-2 text-xs">
                        {cp.working_tree_dirty && (
                          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-amber-300">
                            dirty tree
                          </span>
                        )}
                        <span className="rounded-full border border-slate-700 bg-[#090d14] px-2 py-0.5 text-slate-300">
                          {cp.checkpoint_status}
                        </span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              {history.length > 0 && (
                <details className="rounded-xl border border-slate-800 bg-[#0f1623] p-3 text-xs text-slate-300">
                  <summary className="cursor-pointer font-medium">
                    Checkpoint History ({history.length})
                  </summary>
                  <ul className="mt-2 space-y-1 font-mono text-slate-400">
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
        </div>
      )}

      {tab === "map" && (
        <div role="tabpanel" aria-label="Code Map">
          <SubgraphExplorer
            repoId={repo.id}
            onOpenContext={(query) => {
              setMemoryQuery(query);
              setMemoryFilter("all");
              setTab("memory");
            }}
          />
        </div>
      )}

      {tab === "memory" && (
        <div role="tabpanel" aria-label="Memory & Decisions" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <input
                aria-label="Search context records"
                type="search"
                value={memoryQuery}
                onChange={(e) => setMemoryQuery(e.target.value)}
                placeholder="Search decisions, files, symbols..."
                className="w-64 rounded-md border border-slate-800 bg-[#0f1623] px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
              />
              <div className="flex flex-wrap gap-1">
                {(["all", "verified", "unverified", "stale", "conflicted", "historical", "private"] as MemoryFilter[]).map(
                  (f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setMemoryFilter(f)}
                      className={`rounded-full px-2.5 py-1 text-xs capitalize transition-colors ${
                        memoryFilter === f
                          ? "bg-sky-400 font-semibold text-[#090d14]"
                          : "border border-slate-800 bg-[#0f1623] text-slate-300 hover:border-slate-600"
                      }`}
                    >
                      {f}
                    </button>
                  )
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowNewDecision((v) => !v)}
              className="rounded-lg bg-sky-400 px-3.5 py-1.5 text-xs font-semibold text-[#090d14] hover:bg-sky-300 focus:outline-none focus:ring-2 focus:ring-sky-300"
            >
              {showNewDecision ? "Cancel" : "+ New Decision"}
            </button>
          </div>

          {showNewDecision && (
            <form
              onSubmit={handleCreateDecision}
              className="space-y-3 rounded-xl border border-sky-500/30 bg-[#0f1623] p-5"
            >
              <h2 className="text-sm font-semibold text-white">New Decision / Context Record</h2>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="text-xs text-slate-300 sm:col-span-2">
                  Title
                  <input
                    required
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="e.g. Use exponential backoff on Stripe webhook retries"
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </label>
                <label className="text-xs text-slate-300">
                  Type
                  <select
                    value={newType}
                    onChange={(e) => setNewType(e.target.value as (typeof CONTEXT_TYPES)[number])}
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  >
                    {CONTEXT_TYPES.map((ct) => (
                      <option key={ct} value={ct}>
                        {ct}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="text-xs text-slate-300">
                  Visibility
                  <select
                    value={newScope}
                    onChange={(e) => setNewScope(e.target.value as "shared" | "private")}
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  >
                    <option value="shared">Shared (team + agents)</option>
                    <option value="private">Private (only you)</option>
                  </select>
                </label>
                <label className="text-xs text-slate-300 sm:col-span-2">
                  Source file / reference
                  <input
                    required
                    value={newSourceRef}
                    onChange={(e) => setNewSourceRef(e.target.value)}
                    placeholder="e.g. src/billing/retry.ts"
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 font-mono text-xs text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </label>
                <label className="text-xs text-slate-300 sm:col-span-2">
                  Content
                  <textarea
                    required
                    rows={3}
                    value={newContent}
                    onChange={(e) => setNewContent(e.target.value)}
                    placeholder="Describe the decision, invariant, or fact agents must respect."
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </label>
                <label className="text-xs text-slate-300 sm:col-span-2">
                  Rationale (optional)
                  <input
                    value={newRationale}
                    onChange={(e) => setNewRationale(e.target.value)}
                    placeholder="Why this approach won over alternatives"
                    className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                  />
                </label>
              </div>
              <div className="flex items-center justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setShowNewDecision(false)}
                  className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingDecision || !newTitle.trim() || !newContent.trim() || !newSourceRef.trim()}
                  className="rounded-md bg-sky-400 px-4 py-1.5 text-xs font-semibold text-[#090d14] hover:bg-sky-300 disabled:opacity-50"
                >
                  {savingDecision ? "Saving..." : "Save Decision"}
                </button>
              </div>
            </form>
          )}

          {filteredContexts.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-[#0f1623]/40 p-10 text-center text-sm text-slate-400">
              <p>No context records match your filters.</p>
              <button
                type="button"
                onClick={() => {
                  setMemoryFilter("all");
                  setMemoryQuery("");
                  setShowNewDecision(true);
                }}
                className="mt-4 rounded-lg bg-sky-400 px-4 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300"
              >
                Add Decision
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredContexts.map((ctx) => (
                <article
                  key={ctx.id}
                  className="rounded-xl border border-slate-800 bg-[#0f1623] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="font-medium text-white">{ctx.title}</h3>
                    <div className="flex flex-wrap items-center gap-1.5 text-xs">
                      <span className="rounded-full border border-slate-700 bg-[#090d14] px-2 py-0.5 font-mono text-slate-300">
                        {ctx.context_type}
                      </span>
                      <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 ${verificationBadgeClass(ctx.verification_status)}`}>
                        <StatusIcon kind={verificationIconKind(ctx.verification_status)} />
                        {verificationLabel(ctx.verification_status)}
                      </span>
                      <span className={`rounded-full border px-2 py-0.5 ${freshnessBadgeClass(ctx.freshness_status || "unknown")}`}>
                        {ctx.freshness_status || "unknown"}
                      </span>
                      {ctx.scope === "private" && (
                        <span className="rounded-full border border-slate-600 px-2 py-0.5 text-slate-300">
                          private
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{ctx.content}</p>
                  {ctx.decision_rationale && (
                    <p className="mt-2 text-xs text-slate-400">
                      Rationale: {ctx.decision_rationale}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800/70 pt-2.5 text-xs text-slate-400">
                    <span className="font-mono">
                      Source: {ctx.source_type} ({ctx.source_reference})
                      {ctx.supersedes_id ? ` · supersedes ${ctx.supersedes_id.slice(0, 8)}` : ""}
                    </span>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busyAction === `verify:${ctx.id}`}
                        onClick={() => updateContextStatus(ctx.id, "verified")}
                        className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 font-medium text-emerald-300 hover:bg-emerald-500/20 disabled:opacity-50"
                      >
                        Verify
                      </button>
                      <button
                        type="button"
                        disabled={busyAction === `verify:${ctx.id}`}
                        onClick={() => updateContextStatus(ctx.id, "conflicted")}
                        className="rounded-md border border-amber-500/40 bg-amber-500/10 px-2.5 py-1 font-medium text-amber-300 hover:bg-amber-500/20 disabled:opacity-50"
                      >
                        Dispute
                      </button>
                    </div>
                  </div>
                </article>
              ))}
              {contextsTotal > contexts.length && (
                <div className="flex justify-center pt-2">
                  <button
                    type="button"
                    disabled={loadingMore}
                    onClick={loadMoreContexts}
                    className="rounded-lg border border-slate-700 bg-[#0f1623] px-4 py-2 text-xs font-medium text-slate-200 hover:border-slate-500 hover:text-white disabled:opacity-50"
                  >
                    {loadingMore
                      ? "Loading..."
                      : `Load more contexts (${contexts.length} of ${contextsTotal})`}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {tab === "health" && (
        <div role="tabpanel" aria-label="Efficiency & Health" className="space-y-6">
          {analytics ? (
            <section aria-labelledby="analytics-heading" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 id="analytics-heading" className="text-base font-semibold text-white">
                  Token &amp; Context Health
                </h2>
                <span className="text-xs text-slate-400">
                  Tokens are estimated from retrieved payload size
                </span>
              </div>
              <dl className="grid gap-3 tabular-nums sm:grid-cols-2 lg:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Retrievals</dt>
                  <dd className="mt-1 text-2xl font-semibold text-white">
                    {analytics.retrieval_summary.total_requests}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Cache hit rate</dt>
                  <dd className="mt-1 text-2xl font-semibold text-emerald-300">
                    {Math.round(analytics.retrieval_summary.cache_hit_rate * 100)}%
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Est. tokens</dt>
                  <dd className="mt-1 text-2xl font-semibold text-white">
                    {analytics.retrieval_summary.total_estimated_tokens}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">p95 latency</dt>
                  <dd className="mt-1 text-2xl font-semibold text-white">
                    {analytics.retrieval_summary.p95_latency_ms} ms
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Open conflicts</dt>
                  <dd className="mt-1 text-2xl font-semibold text-white">
                    {analytics.context_health.open_conflicts}
                  </dd>
                </div>
                <div className="rounded-xl border border-slate-800 bg-[#0f1623] p-4">
                  <dt className="text-xs uppercase tracking-wide text-slate-400">Freshness</dt>
                  <dd className="mt-1 font-mono text-xs text-slate-200">
                    {Object.entries(analytics.context_health.by_freshness_status)
                      .filter(([, n]) => n > 0)
                      .map(([k, n]) => `${k}=${n}`)
                      .join(" · ") || "—"}
                  </dd>
                </div>
              </dl>
            </section>
          ) : (
            <p className="text-sm text-slate-400">No analytics data recorded yet.</p>
          )}
        </div>
      )}
    </div>
  );
}
