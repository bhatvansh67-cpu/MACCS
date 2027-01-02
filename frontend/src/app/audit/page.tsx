"use client";

import { useEffect, useState } from "react";
import { API_URL, Actor, ApiError, apiFetch } from "@/lib/api";

interface AuditRow {
  id: string;
  created_at: string;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString();
}

export default function AuditPage() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [unauthenticated, setUnauthenticated] = useState(false);
  const [devLoginEnabled, setDevLoginEnabled] = useState(false);
  const [action, setAction] = useState("");
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Actor>("/api/v1/auth/me")
      .then((a) => {
        const firstOrg = a.organizations[0]?.organization_id ?? null;
        setOrgId(firstOrg);
        if (!firstOrg) setLoading(false);
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          setUnauthenticated(true);
          apiFetch<{ dev_login_enabled: boolean }>("/api/v1/auth/providers")
            .then((p) => setDevLoginEnabled(p.dev_login_enabled))
            .catch(() => {});
        } else {
          setError(e instanceof Error ? e.message : "Failed to load account");
        }
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (!orgId) return;
    let active = true;
    setLoading(true);
    const q = new URLSearchParams({ organization_id: orgId });
    if (action.trim()) q.set("action", action.trim());
    apiFetch<AuditRow[]>(`/api/v1/audit?${q}`)
      .then((r) => {
        if (!active) return;
        setRows(r);
        setError(null);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Failed to load audit log");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [orgId, action]);

  const exportHref = orgId
    ? `${API_URL}/api/v1/audit/export?organization_id=${orgId}&fmt=csv`
    : undefined;

  if (unauthenticated) {
    return (
      <section className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center">
        <h1 className="text-xl font-semibold text-white">Sign in required</h1>
        <p className="mt-2 text-sm text-slate-400">
          Sign in with GitHub as an organization admin to view the audit log.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <a
            href={`${API_URL}/api/v1/auth/github`}
            className="inline-block rounded-lg bg-sky-500 px-5 py-2.5 text-sm font-medium text-slate-950 hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300"
          >
            Sign in with GitHub
          </a>
          {devLoginEnabled && (
            <button
              type="button"
              onClick={async () => {
                await apiFetch("/api/v1/auth/dev-login", { method: "POST" });
                window.location.reload();
              }}
              className="rounded-lg border border-emerald-700 bg-emerald-950/50 px-5 py-2.5 text-sm font-medium text-emerald-200 hover:bg-emerald-900/60 focus:outline-none focus:ring-2 focus:ring-emerald-400"
            >
              Dev Sign-in (Demo)
            </button>
          )}
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Audit Log</h1>
          <p className="text-sm text-slate-400">
            Append-only history of workspace, repository, context, and agent actions.
          </p>
        </div>
        {exportHref && (
          <a
            href={exportHref}
            className="rounded-md border border-sky-700 px-3 py-1.5 text-xs font-medium text-sky-200 hover:bg-sky-950 focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Export CSV
          </a>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
        <label className="flex items-center gap-2">
          <span>Action filter</span>
          <input
            type="text"
            value={action}
            onChange={(e) => setAction(e.target.value)}
            placeholder="e.g. context.created"
            className="rounded-md border border-slate-700 bg-slate-900 px-3 py-1.5 text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
          />
        </label>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-800 bg-rose-950/40 p-3 text-sm text-rose-200"
        >
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-400">Loading audit events...</p>
      ) : rows.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-400">
          No audit events match your filter.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Audit events</caption>
            <thead className="bg-slate-900 text-xs uppercase text-slate-400">
              <tr>
                <th scope="col" className="px-4 py-3">
                  Time
                </th>
                <th scope="col" className="px-4 py-3">
                  Actor
                </th>
                <th scope="col" className="px-4 py-3">
                  Action
                </th>
                <th scope="col" className="px-4 py-3">
                  Resource
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 bg-slate-950/40 text-slate-300">
              {rows.map((r) => (
                <tr key={r.id} className="hover:bg-slate-900/50">
                  <td className="whitespace-nowrap px-4 py-3 text-xs text-slate-400">
                    {formatTimestamp(r.created_at)}
                  </td>
                  <td className="px-4 py-3">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-200">
                      {r.actor_type}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-sky-300">{r.action}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-400">
                    {r.resource_type}
                    {r.resource_id ? ` · ${r.resource_id.slice(0, 12)}` : ""}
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
