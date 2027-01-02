"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { API_URL, Actor, ApiError, Repository, apiFetch } from "@/lib/api";

interface AuthProviders {
  github_oauth_enabled: boolean;
  dev_login_enabled: boolean;
}

interface AgentItem {
  id: string;
  organization_id: string;
  name: string;
  client_type: string;
  is_active: boolean;
}

interface AgentKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  revoked_at: string | null;
}

export default function HomePage() {
  const [actor, setActor] = useState<Actor | null>(null);
  const [providers, setProviders] = useState<AuthProviders>({
    github_oauth_enabled: true,
    dev_login_enabled: false,
  });
  const [repos, setRepos] = useState<Repository[]>([]);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [keysByAgent, setKeysByAgent] = useState<Record<string, AgentKeyItem[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Connect Repository form state
  const [showRepoForm, setShowRepoForm] = useState(false);
  const [repoOwner, setRepoOwner] = useState("");
  const [repoName, setRepoName] = useState("");
  const [repoBranch, setRepoBranch] = useState("main");
  const [localPath, setLocalPath] = useState("");
  const [submittingRepo, setSubmittingRepo] = useState(false);

  // Agent Key form state
  const [agentName, setAgentName] = useState("");
  const [issuedKey, setIssuedKey] = useState<string | null>(null);
  const [submittingAgent, setSubmittingAgent] = useState(false);

  const loadWorkspace = useCallback(async () => {
    const [provRes, meRes] = await Promise.allSettled([
      apiFetch<AuthProviders>("/api/v1/auth/providers"),
      apiFetch<Actor>("/api/v1/auth/me"),
    ]);
    if (provRes.status === "fulfilled") setProviders(provRes.value);
    if (meRes.status === "rejected") {
      if (meRes.reason instanceof ApiError && meRes.reason.status === 401) {
        setActor(null);
      } else {
        setError(meRes.reason instanceof Error ? meRes.reason.message : "Failed to load workspace");
      }
      return;
    }
    setActor(meRes.value);
    const [repoPage, agentPage] = await Promise.allSettled([
      apiFetch<{ items: Repository[] }>("/api/v1/repositories"),
      apiFetch<{ items: AgentItem[] }>("/api/v1/agents"),
    ]);
    if (repoPage.status === "fulfilled") setRepos(repoPage.value.items);
    if (agentPage.status === "fulfilled") {
      setAgents(agentPage.value.items);
      const entries = await Promise.all(
        agentPage.value.items.map(async (ag) => {
          try {
            const ks = await apiFetch<AgentKeyItem[]>(`/api/v1/agents/${ag.id}/keys`);
            return [ag.id, ks] as const;
          } catch {
            return [ag.id, [] as AgentKeyItem[]] as const;
          }
        })
      );
      setKeysByAgent(Object.fromEntries(entries));
    }
  }, []);

  useEffect(() => {
    void loadWorkspace().finally(() => setLoading(false));
  }, [loadWorkspace]);

  async function handleDevLogin() {
    setError(null);
    try {
      await apiFetch<Actor>("/api/v1/auth/dev-login", { method: "POST" });
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dev sign-in failed");
    }
  }

  async function handleConnectRepo(e: FormEvent) {
    e.preventDefault();
    const orgId = actor?.organizations[0]?.organization_id;
    if (!orgId) {
      setError("No organization found for your account.");
      return;
    }
    setSubmittingRepo(true);
    setError(null);
    setNotice(null);
    try {
      const cleanPath = localPath.trim();
      const cloneUrl = cleanPath
        ? cleanPath.startsWith("local://")
          ? cleanPath
          : `local://${cleanPath}`
        : null;
      await apiFetch<Repository>("/api/v1/repositories", {
        method: "POST",
        body: JSON.stringify({
          organization_id: orgId,
          provider_repo_id: `manual-${Date.now()}`,
          owner: repoOwner.trim(),
          name: repoName.trim(),
          default_branch: repoBranch.trim() || "main",
          visibility: "private",
          clone_url: cloneUrl,
        }),
      });
      setRepoOwner("");
      setRepoName("");
      setLocalPath("");
      setShowRepoForm(false);
      setNotice("Repository registered.");
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to register repository");
    } finally {
      setSubmittingRepo(false);
    }
  }

  async function handleCreateAgentWithKey(e: FormEvent) {
    e.preventDefault();
    const orgId = actor?.organizations[0]?.organization_id;
    if (!orgId || !agentName.trim()) return;
    setSubmittingAgent(true);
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
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create agent key");
    } finally {
      setSubmittingAgent(false);
    }
  }

  async function handleRevokeKey(agentId: string, keyId: string) {
    try {
      await fetch(`${API_URL}/api/v1/agents/${agentId}/keys/${keyId}`, {
        method: "DELETE",
        credentials: "include",
      });
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke key");
    }
  }

  if (loading) {
    return <p className="text-sm text-slate-400">Loading workspace...</p>;
  }

  if (!actor) {
    return (
      <section className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center">
        <h1 className="text-xl font-semibold text-white">Sign in to MACCS</h1>
        <p className="mt-2 text-sm text-slate-400">
          Connect with GitHub to inspect repositories, shared context, and agent checkpoints.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          {providers.github_oauth_enabled && (
            <a
              href={`${API_URL}/api/v1/auth/github`}
              className="inline-block rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-medium text-slate-950 hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300"
            >
              Sign in with GitHub
            </a>
          )}
          {providers.dev_login_enabled && (
            <button
              type="button"
              onClick={handleDevLogin}
              className="rounded-lg border border-emerald-700 bg-emerald-950/50 px-5 py-2.5 text-sm font-medium text-emerald-200 hover:bg-emerald-900/60 focus:outline-none focus:ring-2 focus:ring-emerald-400"
            >
              Dev Sign-in (Demo)
            </button>
          )}
        </div>
        {error && <p className="mt-4 text-xs text-rose-400">{error}</p>}
      </section>
    );
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Repositories</h1>
          <p className="text-sm text-slate-400">
            Signed in as <span className="text-slate-200">{actor.username ?? actor.kind}</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowRepoForm((v) => !v)}
            className="rounded-md bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300"
          >
            {showRepoForm ? "Close" : "Connect Repository"}
          </button>
          <button
            type="button"
            onClick={async () => {
              await apiFetch("/api/v1/auth/logout", { method: "POST" });
              setActor(null);
              setRepos([]);
            }}
            className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-slate-500 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Sign out
          </button>
        </div>
      </div>

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-800 bg-emerald-950/40 p-3 text-xs text-emerald-200">
          {notice}
        </p>
      )}
      {error && (
        <div role="alert" className="rounded-lg border border-rose-800 bg-rose-950/40 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {showRepoForm && (
        <form
          onSubmit={handleConnectRepo}
          className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 sm:grid-cols-2"
        >
          <label className="text-xs text-slate-300">
            Owner / Org
            <input
              required
              value={repoOwner}
              onChange={(e) => setRepoOwner(e.target.value)}
              placeholder="e.g. maccs-dev"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
            />
          </label>
          <label className="text-xs text-slate-300">
            Repository Name
            <input
              required
              value={repoName}
              onChange={(e) => setRepoName(e.target.value)}
              placeholder="e.g. my-ts-app"
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
            />
          </label>
          <label className="text-xs text-slate-300">
            Default Branch
            <input
              value={repoBranch}
              onChange={(e) => setRepoBranch(e.target.value)}
              className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
            />
          </label>
          {providers.dev_login_enabled && (
            <label className="text-xs text-slate-300">
              Local folder path (dev only, optional)
              <input
                value={localPath}
                onChange={(e) => setLocalPath(e.target.value)}
                placeholder="C:/path/to/ts-repo"
                className="mt-1 w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
              />
            </label>
          )}
          <div className="sm:col-span-2">
            <button
              type="submit"
              disabled={submittingRepo}
              className="rounded-md bg-sky-500 px-4 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-sky-300"
            >
              {submittingRepo ? "Registering..." : "Register Repository"}
            </button>
          </div>
        </form>
      )}

      {repos.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          No repositories connected yet. Click <span className="text-slate-200">Connect Repository</span> above to add one.
        </div>
      ) : (
        <div className="overflow-hidden rounded-xl border border-slate-800">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-900 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Repository</th>
                <th className="px-4 py-3">Default Branch</th>
                <th className="px-4 py-3">Index Status</th>
                <th className="px-4 py-3">Last Indexed Commit</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 bg-slate-950/40">
              {repos.map((repo) => (
                <tr key={repo.id} className="hover:bg-slate-900/50">
                  <td className="px-4 py-3 font-medium">
                    <Link
                      href={`/repos/${repo.id}`}
                      className="text-sky-400 hover:text-sky-300 focus:outline-none focus:underline"
                    >
                      {repo.full_name}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{repo.default_branch}</td>
                  <td className="px-4 py-3">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-200">
                      {repo.index_status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">
                    {repo.last_indexed_commit ? repo.last_indexed_commit.slice(0, 10) : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <section aria-labelledby="agents-heading" className="space-y-3">
        <h2 id="agents-heading" className="text-lg font-medium text-white">
          Agent API Keys
        </h2>
        <form onSubmit={handleCreateAgentWithKey} className="flex flex-wrap items-center gap-2">
          <input
            aria-label="New agent name"
            value={agentName}
            onChange={(e) => setAgentName(e.target.value)}
            placeholder="Agent name (e.g. cursor-dev)"
            className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
          />
          <button
            type="submit"
            disabled={submittingAgent || !agentName.trim()}
            className="rounded-md border border-sky-700 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-sky-950 disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            {submittingAgent ? "Creating..." : "Create Agent & Key"}
          </button>
        </form>

        {issuedKey && (
          <div className="rounded-lg border border-emerald-700 bg-emerald-950/40 p-3 text-xs text-emerald-200">
            <p className="font-medium">Save this API key now (shown once):</p>
            <code className="mt-1 block break-all font-mono text-white">{issuedKey}</code>
          </div>
        )}

        {agents.length === 0 ? (
          <p className="text-xs text-slate-400">No MCP agents registered yet.</p>
        ) : (
          <ul className="space-y-2">
            {agents.map((ag) => (
              <li
                key={ag.id}
                className="rounded-lg border border-slate-800 bg-slate-900/50 p-3 text-xs text-slate-300"
              >
                <div className="font-medium text-white">
                  {ag.name} <span className="text-slate-400">({ag.client_type})</span>
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  {(keysByAgent[ag.id] ?? []).map((k) => (
                    <span
                      key={k.id}
                      className="inline-flex items-center gap-2 rounded border border-slate-700 bg-slate-950 px-2 py-1 font-mono"
                    >
                      <span>maccs_ak_{k.key_prefix}</span>
                      {k.revoked_at ? (
                        <span className="text-slate-500">revoked</span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleRevokeKey(ag.id, k.id)}
                          className="text-rose-300 hover:text-rose-200 focus:outline-none focus:underline"
                        >
                          Revoke
                        </button>
                      )}
                    </span>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
