"use client";

import { useEffect, useState } from "react";
import AuditLogPanel from "@/components/AuditLogPanel";
import { API_URL, Actor, ApiError, apiFetch } from "@/lib/api";

export default function AuditPage() {
  const [orgId, setOrgId] = useState<string | null>(null);
  const [unauthenticated, setUnauthenticated] = useState(false);
  const [devLoginEnabled, setDevLoginEnabled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Actor>("/api/v1/auth/me")
      .then((a) => setOrgId(a.organizations[0]?.organization_id ?? null))
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          setUnauthenticated(true);
          apiFetch<{ dev_login_enabled: boolean }>("/api/v1/auth/providers")
            .then((p) => setDevLoginEnabled(p.dev_login_enabled))
            .catch(() => {});
        } else {
          setError(e instanceof Error ? e.message : "Failed to load account");
        }
      })
      .finally(() => setLoading(false));
  }, []);

  if (unauthenticated) {
    return (
      <section className="mx-auto mt-16 max-w-md rounded-xl border border-slate-800 bg-[#0f1623] p-8 text-center">
        <h1 className="text-xl font-semibold text-white">Sign in required</h1>
        <p className="mt-2 text-sm text-slate-400">
          Sign in with GitHub as an organization admin to view the audit log.
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <a
            href={`${API_URL}/api/v1/auth/github`}
            className="inline-block rounded-lg bg-sky-400 px-5 py-2.5 text-sm font-semibold text-[#090d14] hover:bg-sky-300 focus:outline-none focus:ring-2 focus:ring-sky-300"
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
              className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-5 py-2.5 text-sm font-medium text-emerald-200 hover:bg-emerald-500/20 focus:outline-none focus:ring-2 focus:ring-emerald-400"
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
      <div>
        <h1 className="text-2xl font-semibold text-white">Audit Log</h1>
        <p className="text-sm text-slate-400">
          Append-only history of workspace, repository, context, and agent actions.
        </p>
      </div>
      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-200">
          {error}
        </div>
      )}
      {loading ? <p className="text-sm text-slate-400">Loading audit events...</p> : <AuditLogPanel orgId={orgId} />}
    </div>
  );
}
