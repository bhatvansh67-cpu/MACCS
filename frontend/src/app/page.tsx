"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL, Actor, ApiError, Repository, apiFetch } from "@/lib/api";

export default function HomePage() {
  const [actor, setActor] = useState<Actor | null>(null);
  const [repos, setRepos] = useState<Repository[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const me = await apiFetch<Actor>("/api/v1/auth/me");
        const page = await apiFetch<{ items: Repository[] }>("/api/v1/repositories");
        if (!active) return;
        setActor(me);
        setRepos(page.items);
      } catch (err) {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          setActor(null);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load workspace");
        }
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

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
        <a
          href={`${API_URL}/api/v1/auth/github`}
          className="mt-6 inline-block rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-medium text-slate-950 hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300"
        >
          Sign in with GitHub
        </a>
        {error && <p className="mt-4 text-xs text-rose-400">{error}</p>}
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Repositories</h1>
          <p className="text-sm text-slate-400">
            Signed in as <span className="text-slate-200">{actor.username ?? actor.kind}</span>
          </p>
        </div>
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

      {error && (
        <div role="alert" className="rounded-lg border border-rose-800 bg-rose-950/40 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {repos.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          No repositories connected yet. Register a repository via the API or GitHub App.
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
    </div>
  );
}
