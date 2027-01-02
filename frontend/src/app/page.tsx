"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import StatusIcon from "@/components/StatusIcon";
import {
  API_URL,
  Actor,
  ApiError,
  Repository,
  apiFetch,
  formatRelativeTime,
  loadAgentsWithKeys,
} from "@/lib/api";

interface GitHubAppRepo {
  organization_id: string;
  provider_repo_id: string;
  owner: string;
  name: string;
  full_name: string;
  default_branch: string;
  visibility: string;
}

interface AuthProviders {
  github_oauth_enabled: boolean;
  dev_login_enabled: boolean;
}

function statusPillClass(status: string): string {
  if (status === "indexed") return "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  if (status === "failed") return "border-rose-500/30 bg-rose-500/10 text-rose-300";
  return "border-amber-500/30 bg-amber-500/10 text-amber-300";
}

export default function HomePage() {
  const [actor, setActor] = useState<Actor | null>(null);
  const [providers, setProviders] = useState<AuthProviders>({
    github_oauth_enabled: true,
    dev_login_enabled: false,
  });
  const [repos, setRepos] = useState<Repository[]>([]);
  const [githubRepos, setGithubRepos] = useState<GitHubAppRepo[]>([]);
  const [selectedGithubRepo, setSelectedGithubRepo] = useState("");
  const [latestPing, setLatestPing] = useState<string | null>(null);
  const [keysForbidden, setKeysForbidden] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showRepoForm, setShowRepoForm] = useState(false);
  const [repoOwner, setRepoOwner] = useState("");
  const [repoName, setRepoName] = useState("");
  const [repoBranch, setRepoBranch] = useState("main");
  const [localPath, setLocalPath] = useState("");
  const [submittingRepo, setSubmittingRepo] = useState(false);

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
    const [repoPage, agentResult, ghPage] = await Promise.allSettled([
      apiFetch<{ items: Repository[] }>("/api/v1/repositories"),
      loadAgentsWithKeys(),
      apiFetch<{ configured: boolean; repos: GitHubAppRepo[] }>("/api/v1/github/repos"),
    ]);

    if (repoPage.status === "fulfilled") setRepos(repoPage.value.items);
    if (ghPage.status === "fulfilled") setGithubRepos(ghPage.value.repos);
    if (agentResult.status === "fulfilled") {
      setLatestPing(agentResult.value.latestUsedAt);
      setKeysForbidden(agentResult.value.keysForbidden);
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

  async function handleConnectGithubPick() {
    const picked = githubRepos.find((r) => r.provider_repo_id === selectedGithubRepo);
    if (!picked) return;
    setSubmittingRepo(true);
    setError(null);
    setNotice(null);
    try {
      const created = await apiFetch<Repository>("/api/v1/repositories", {
        method: "POST",
        body: JSON.stringify({
          organization_id: picked.organization_id,
          provider_repo_id: picked.provider_repo_id,
          owner: picked.owner,
          name: picked.name,
          default_branch: picked.default_branch,
          visibility: picked.visibility,
        }),
      });
      await apiFetch(`/api/v1/repositories/${created.id}/index`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setSelectedGithubRepo("");
      setShowRepoForm(false);
      setNotice(`Connected ${picked.full_name} and triggered indexing.`);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect GitHub repository");
    } finally {
      setSubmittingRepo(false);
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

  if (loading) {
    return <p className="text-sm text-slate-400">Loading workspace...</p>;
  }

  if (!actor) {
    return (
      <section className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-[#0f1623] p-8 text-center">
        <h1 className="text-xl font-semibold text-white">Sign in to MACCS</h1>
        <p className="mt-2 text-sm text-slate-400">
          Shared team memory and dependency GPS for your AI editors.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          {providers.github_oauth_enabled && (
            <a
              href={`${API_URL}/api/v1/auth/github`}
              className="inline-block rounded-lg bg-sky-400 px-5 py-2.5 text-sm font-semibold text-[#090d14] hover:bg-sky-300 focus:outline-none focus:ring-2 focus:ring-sky-300"
            >
              Sign in with GitHub
            </a>
          )}
          {providers.dev_login_enabled && (
            <button
              type="button"
              onClick={handleDevLogin}
              className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-5 py-2.5 text-sm font-medium text-emerald-200 hover:bg-emerald-500/20 focus:outline-none focus:ring-2 focus:ring-emerald-400"
            >
              Dev Sign-in (Demo)
            </button>
          )}
        </div>
        {error && <p className="mt-4 text-xs text-rose-400">{error}</p>}
      </section>
    );
  }

  const attentionRepos = repos.filter((r) => r.index_status !== "indexed");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Mission Control</h1>
          <p className="text-sm text-slate-400">
            Signed in as <span className="text-slate-200">{actor.username ?? actor.kind}</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowRepoForm((v) => !v)}
            className="rounded-lg bg-sky-400 px-3.5 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300 focus:outline-none focus:ring-2 focus:ring-sky-300"
          >
            {showRepoForm ? "Close" : "+ Connect Repository"}
          </button>
          <button
            type="button"
            onClick={async () => {
              await apiFetch("/api/v1/auth/logout", { method: "POST" });
              setActor(null);
              setRepos([]);
            }}
            className="rounded-lg border border-slate-800 bg-[#0f1623] px-3 py-2 text-xs text-slate-300 hover:border-slate-600 hover:text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Sign out
          </button>
        </div>
      </div>

      {repos.length > 0 && (
        <div
          className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border px-4 py-3 text-sm ${
            attentionRepos.length === 0
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-amber-500/30 bg-amber-500/10 text-amber-200"
          }`}
        >
          {attentionRepos.length === 0 ? (
            <span className="inline-flex items-center gap-2">
              <StatusIcon kind="verified" />
              All {repos.length} repositories indexed — open any workspace to review conflicts or impact warnings.
            </span>
          ) : (
            <>
              <span>
                {attentionRepos.length} repositor{attentionRepos.length === 1 ? "y" : "ies"} pending or needing re-index.
              </span>
              <Link
                href={`/repos/${attentionRepos[0].id}`}
                className="text-xs font-semibold text-white underline-offset-2 hover:underline"
              >
                Inspect {attentionRepos[0].full_name} &rarr;
              </Link>
            </>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-[#0f1623] px-4 py-3 text-xs">
        <div className="flex items-center gap-2 text-slate-300">
          <StatusIcon
            kind="dot"
            className={latestPing ? "text-emerald-400" : keysForbidden ? "text-slate-400" : "text-amber-400"}
          />
          {latestPing ? (
            <span>
              AI editor connected — last MCP ping <span className="text-white">{formatRelativeTime(latestPing)}</span>
            </span>
          ) : keysForbidden ? (
            <span>Ask an org admin to check editor key status, or open Settings for rule templates.</span>
          ) : (
            <span>Connect your AI editor in ~30 seconds to enable silent sync and checkpoints.</span>
          )}
        </div>
        <Link
          href="/settings"
          className="font-medium text-sky-400 hover:text-sky-300 focus:outline-none focus:underline"
        >
          {latestPing ? "Manage editors" : "Connect editor →"}
        </Link>
      </div>

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {notice}
        </p>
      )}
      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {showRepoForm && (
        <div className="space-y-4 rounded-xl border border-slate-800 bg-[#0f1623] p-5">
          {githubRepos.length > 0 && (
            <div className="flex flex-wrap items-end gap-2 border-b border-slate-800 pb-4">
              <label className="flex-1 text-xs text-slate-300">
                Pick from GitHub App
                <select
                  value={selectedGithubRepo}
                  onChange={(e) => setSelectedGithubRepo(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                >
                  <option value="">Select a repository...</option>
                  {githubRepos.map((g) => (
                    <option key={g.provider_repo_id} value={g.provider_repo_id}>
                      {g.full_name} ({g.default_branch})
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                disabled={submittingRepo || !selectedGithubRepo}
                onClick={handleConnectGithubPick}
                className="rounded-md bg-emerald-400 px-4 py-2 text-xs font-semibold text-[#090d14] hover:bg-emerald-300 disabled:opacity-50"
              >
                Connect &amp; Index
              </button>
            </div>
          )}
          <form onSubmit={handleConnectRepo} className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs text-slate-300">
              Owner / Org
              <input
                required
                value={repoOwner}
                onChange={(e) => setRepoOwner(e.target.value)}
                placeholder="e.g. maccs-dev"
                className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
              />
            </label>
            <label className="text-xs text-slate-300">
              Repository Name
              <input
                required
                value={repoName}
                onChange={(e) => setRepoName(e.target.value)}
                placeholder="e.g. my-ts-app"
                className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
              />
            </label>
            <label className="text-xs text-slate-300">
              Default Branch
              <input
                value={repoBranch}
                onChange={(e) => setRepoBranch(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
              />
            </label>
            {providers.dev_login_enabled && (
              <label className="text-xs text-slate-300">
                Local folder path (dev only, optional)
                <input
                  value={localPath}
                  onChange={(e) => setLocalPath(e.target.value)}
                  placeholder="C:/path/to/ts-repo"
                  className="mt-1 w-full rounded-md border border-slate-700 bg-[#090d14] px-3 py-2 text-sm text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
                />
              </label>
            )}
            <div className="sm:col-span-2">
              <button
                type="submit"
                disabled={submittingRepo}
                className="rounded-md bg-sky-400 px-4 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300 disabled:opacity-50"
              >
                {submittingRepo ? "Registering..." : "Register Repository"}
              </button>
            </div>
          </form>
        </div>
      )}

      <section aria-labelledby="repos-heading" className="space-y-3">
        <h2 id="repos-heading" className="text-base font-semibold text-white">
          Repositories ({repos.length})
        </h2>
        {repos.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-[#0f1623]/40 p-10 text-center text-sm text-slate-400">
            <p>No repositories connected yet.</p>
            <button
              type="button"
              onClick={() => setShowRepoForm(true)}
              className="mt-4 rounded-lg bg-sky-400 px-4 py-2 text-xs font-semibold text-[#090d14] hover:bg-sky-300"
            >
              Connect Repository
            </button>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {repos.map((repo) => (
              <Link
                key={repo.id}
                href={`/repos/${repo.id}`}
                className="group flex flex-col justify-between gap-4 rounded-xl border border-slate-800 bg-[#0f1623] p-5 transition-colors hover:border-sky-500/50 focus:outline-none focus:ring-2 focus:ring-sky-400"
              >
                <div className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <span className="truncate font-semibold text-white group-hover:text-sky-300">
                      {repo.full_name}
                    </span>
                    <span
                      className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusPillClass(repo.index_status)}`}
                    >
                      {repo.index_status}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 font-mono text-xs text-slate-400">
                    <span className="rounded border border-slate-800 bg-[#090d14] px-2 py-0.5 text-slate-300">
                      {repo.default_branch}
                    </span>
                    <span>
                      {repo.last_indexed_commit ? repo.last_indexed_commit.slice(0, 8) : "unindexed"}
                    </span>
                  </div>
                </div>
                <div className="flex items-center justify-between border-t border-slate-800/80 pt-3 text-xs text-slate-400">
                  <span>{repo.visibility}</span>
                  <span className="text-sky-400 group-hover:text-sky-300">Open workspace &rarr;</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
