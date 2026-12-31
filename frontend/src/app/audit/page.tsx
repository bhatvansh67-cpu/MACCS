"use client";

import { useEffect, useState } from "react";
import { API_URL, Actor, apiFetch } from "@/lib/api";

interface AuditRow {
  id: string;
  created_at: string;
  actor_type: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
}

export default function AuditPage() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [action, setAction] = useState("");
  const [rows, setRows] = useState<AuditRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Actor>("/api/v1/auth/me")
      .then((a) => setOrgId(a.organizations[0]?.organization_id ?? null))
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  useEffect(() => {
    if (!orgId) return;
    const q = new URLSearchParams({ organization_id: orgId });
    if (action) q.set("action", action);
    apiFetch<AuditRow[]>(`/api/v1/audit?${q}`)
      .then((r) => {
        setRows(r);
        setError(null);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load audit log"));
  }, [orgId, action]);

  const exportHref = orgId ? `${API_URL}/api/v1/audit/export?organization_id=${orgId}&fmt=csv` : "#";

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-white">Audit Log</h1>
      <div className="flex items-center gap-3 text-xs text-slate-300">
        <label>
          Action filter{" "}
          <input
            value={action}
            onChange={(e) => setAction(e.target.value)}
            className="rounded border border-slate-700 bg-slate-900 px-2 py-1"
          />
        </label>
        <a href={exportHref} className="rounded border border-sky-700 px-2 py-1 text-sky-200 underline">
          Export CSV
        </a>
      </div>
      {error && (
        <p role="alert" className="text-xs text-rose-300">
          {error}
        </p>
      )}
      <table className="w-full text-left text-xs text-slate-300">
        <caption className="sr-only">Audit events</caption>
        <thead>
          <tr>
            <th scope="col">Time</th>
            <th scope="col">Actor</th>
            <th scope="col">Action</th>
            <th scope="col">Resource</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.created_at}</td>
              <td>{r.actor_type}</td>
              <td>{r.action}</td>
              <td>
                {r.resource_type} {r.resource_id ?? ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
