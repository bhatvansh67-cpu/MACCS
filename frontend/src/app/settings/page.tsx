"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import AuditLogPanel from "@/components/AuditLogPanel";
import ConnectEditorCard from "@/components/ConnectEditorCard";
import StatusIcon from "@/components/StatusIcon";
import {
  API_URL,
  Actor,
  AgentItem,
  AgentKeyItem,
  ApiError,
  apiFetch,
  formatRelativeTime,
  loadAgentsWithKeys,
} from "@/lib/api";

type SettingsTab = "editors" | "audit";

export default function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("editors");
  const [actor, setActor] = useState<Actor | null>(null);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [keysByAgent, setKeysByAgent] = useState<Record<string, AgentKeyItem[]>>({});
  const [latestUsedAt, setLatestUsedAt] = useState<string | null>(null);
  const [keysForbidden, setKeysForbidden] = useState(false);
  const [agentName, setAgentName] = useState("");
  const [issuedKey, setIssuedKey] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [busyKeyId, setBusyKeyId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const me = await apiFetch<Actor>("/api/v1/auth/me");
      setActor(me);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setActor(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load settings");
      }
      setLoading(false);
      return;
    }

    try {
      const res = await loadAgentsWithKeys();
      setAgents(res.agents);
      setKeysByAgent(res.keysByAgent);
      setLatestUsedAt(res.latestUsedAt);
      setKeysForbidden(res.keysForbidden);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load connected editors");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleCreateAgentWithKey(e: FormEvent) {
    e.preventDefault();
    const orgId = actor?.organizations[0]?.organization_id;
    if (!orgId || !agentName.trim()) return;
    setSubmitting(true);
    setError(null);
    setIssuedKey(null);
    try {
      const ag = await apiFetch<AgentItem>("/api/v1/agents", {
        method: "POST",
        body: JSON.stringify({ organization_id: orgId, name: agentName.trim(), client_type: "mcp" }),
      });
      const key = await apiFetch<{ api_key: string }>(`/api/v1/agents/${ag.id}/keys`, {
        method: "POST",
        body: JSON.stringify({ name: "default", scopes: ["*"] }),
      });
      setIssuedKey(key.api_key);
      setAgentName("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create editor key");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRotateKey(agentId: string, keyId: string) {
    setBusyKeyId(keyId);
    setError(null);
    setIssuedKey(null);
    try {
      const rotated = await apiFetch<{ api_key: string }>(
        `/api/v1/agents/${agentId}/keys/${keyId}/rotate`,
        { method: "POST" }
      );
      setIssuedKey(rotated.api_key);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to rotate key");
    } finally {
      setBusyKeyId(null);
    }
  }

  async function handleRevokeKey(agentId: string, keyId: string) {
    setBusyKeyId(keyId);
    setError(null);
    try {
      await apiFetch<void>(`/api/v1/agents/${agentId}/keys/${keyId}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke key");
    } finally {
      setBusyKeyId(null);
    }
  }

  if (loading) return <p className="text-sm text-slate-400">Loading settings...</p>;

  if (!actor) {
    return (
      <section className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-[#0f1623] p-8 text-center">
        <h1 className="text-xl font-semibold text-white">Sign in required</h1>
        <p className="mt-2 text-sm text-slate-400">
          Sign in on Mission Control to manage connected editors and audit logs.
        </p>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-white">Team &amp; Settings</h1>
        <p className="text-sm text-slate-400">
          Manage your connected AI editors, MCP API keys, and workspace audit log.
        </p>
      </div>

      <div role="tablist" aria-label="Settings sections" className="flex gap-1 border-b border-slate-800 pb-px">
        {[
          { id: "editors" as SettingsTab, label: "Connected Editors" },
          { id: "audit" as SettingsTab, label: "Audit Log" },
        ].map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`border-b-2 px-3.5 py-2.5 text-sm transition-colors focus:outline-none focus:ring-2 focus:ring-sky-400 ${
              tab === t.id
                ? "border-sky-400 font-medium text-white"
                : "border-transparent text-slate-400 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "editors" && (
        <div role="tabpanel" aria-label="Connected Editors" className="space-y-6">
          {error && (
            <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          <form onSubmit={handleCreateAgentWithKey} className="flex flex-wrap items-center gap-2">
            <input
              aria-label="New editor name"
              value={agentName}
              onChange={(e) => setAgentName(e.target.value)}
              placeholder="Editor name (e.g. vansh-antigravity)"
              className="w-72 rounded-md border border-slate-700 bg-[#0f1623] px-3 py-2 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
            />
            <button
              type="submit"
              disabled={submitting || !agentName.trim()}
              className="rounded-md bg-sky-400 px-3.5 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300 disabled:opacity-50"
            >
              {submitting ? "Creating..." : "+ Create Editor & Key"}
            </button>
          </form>

          {issuedKey && (
            <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-4 text-xs text-emerald-200">
              <p className="font-semibold">Save this API key now (shown once):</p>
              <code className="mt-1.5 block break-all rounded border border-emerald-500/20 bg-[#090d14] p-2 font-mono text-white">
                {issuedKey}
              </code>
            </div>
          )}

          <ConnectEditorCard
            apiUrl={API_URL}
            issuedKey={issuedKey}
            lastUsedAt={latestUsedAt}
            keysForbidden={keysForbidden}
          />

          <section aria-labelledby="agents-list-heading" className="space-y-3">
            <h2 id="agents-list-heading" className="text-base font-semibold text-white">
              Registered Editors ({agents.length})
            </h2>
            {agents.length === 0 ? (
              <p className="text-xs text-slate-400">No MCP editors registered yet.</p>
            ) : (
              <ul className="space-y-3">
                {agents.map((ag) => {
                  const keys = keysByAgent[ag.id] ?? [];
                  return (
                    <li
                      key={ag.id}
                      className="rounded-xl border border-slate-800 bg-[#0f1623] p-4 text-xs text-slate-300"
                    >
                      <div className="font-medium text-white">
                        {ag.name} <span className="text-slate-400">({ag.client_type})</span>
                      </div>
                      <div className="mt-3 space-y-2">
                        {keysForbidden ? (
                          <p className="text-slate-400">Admin role required to inspect agent keys.</p>
                        ) : keys.length === 0 ? (
                          <p className="text-slate-400">No keys issued.</p>
                        ) : (
                          keys.map((k) => {
                            const active = !k.revoked_at;
                            const busy = busyKeyId === k.id;
                            return (
                              <div
                                key={k.id}
                                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#090d14] px-3 py-2"
                              >
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-mono text-slate-200">
                                    maccs_ak_{k.key_prefix}
                                  </span>
                                  <span className="rounded border border-slate-700 px-1.5 py-0.5 font-mono text-[11px] text-slate-400">
                                    {k.scopes.join(", ")}
                                  </span>
                                  {active ? (
                                    <span
                                      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] ${
                                        k.last_used_at
                                          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                                          : "border-amber-500/30 bg-amber-500/10 text-amber-300"
                                      }`}
                                    >
                                      <StatusIcon kind="dot" />
                                      {k.last_used_at
                                        ? `Connected — last seen ${formatRelativeTime(k.last_used_at)}`
                                        : "Waiting for first MCP ping…"}
                                    </span>
                                  ) : (
                                    <span className="text-slate-400">revoked</span>
                                  )}
                                </div>
                                {active && (
                                  <div className="flex items-center gap-2">
                                    <button
                                      type="button"
                                      disabled={busy}
                                      onClick={() => handleRotateKey(ag.id, k.id)}
                                      className="rounded border border-slate-700 px-2 py-1 text-slate-200 hover:border-slate-500 hover:text-white disabled:opacity-50"
                                    >
                                      {busy ? "..." : "Rotate"}
                                    </button>
                                    <button
                                      type="button"
                                      disabled={busy}
                                      onClick={() => handleRevokeKey(ag.id, k.id)}
                                      className="rounded border border-rose-500/40 px-2 py-1 text-rose-300 hover:bg-rose-500/10 disabled:opacity-50"
                                    >
                                      {busy ? "..." : "Revoke"}
                                    </button>
                                  </div>
                                )}
                              </div>
                            );
                          })
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </div>
      )}

      {tab === "audit" && (
        <div role="tabpanel" aria-label="Audit Log">
          <AuditLogPanel orgId={actor.organizations[0]?.organization_id ?? null} />
        </div>
      )}
    </div>
  );
}
