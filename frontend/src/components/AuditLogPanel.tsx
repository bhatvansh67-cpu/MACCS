"use client";

import { useEffect, useState } from "react";
import { API_URL, apiFetch } from "@/lib/api";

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

export default function AuditLogPanel({ orgId }: { orgId: string | null }) {
  const [action, setAction] = useState("");
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [loading, setLoading] = useState(Boolean(orgId));
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!orgId) {
      setLoading(false);
      return;
    }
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-300">
        <label className="flex items-center gap-2">
          <span>Action filter</span>
          <input
            type="text"
            value={action}
            onChange={(e) => setAction(e.target.value)}
            placeholder="e.g. context.created"
            className="rounded-md border border-slate-700 bg-[#0f1623] px-3 py-1.5 text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-400"
          />
        </label>
        {exportHref && (
          <a
            href={exportHref}
            className="rounded-md border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-300 hover:bg-sky-500/20 focus:outline-none focus:ring-2 focus:ring-sky-400"
          >
            Export CSV
          </a>
        )}
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200"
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
            <thead className="bg-[#0f1623] text-xs uppercase text-slate-400">
              <tr>
                <th scope="col" className="px-4 py-3">Time</th>
                <th scope="col" className="px-4 py-3">Actor</th>
                <th scope="col" className="px-4 py-3">Action</th>
                <th scope="col" className="px-4 py-3">Resource</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 bg-[#090d14] text-slate-300">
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
