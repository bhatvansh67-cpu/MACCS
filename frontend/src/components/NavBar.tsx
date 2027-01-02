"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Repository, apiFetch } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Mission Control", match: (p: string) => p === "/" || p.startsWith("/repos/") },
  { href: "/settings", label: "Settings", match: (p: string) => p.startsWith("/settings") || p.startsWith("/audit") },
];

export default function NavBar() {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [repos, setRepos] = useState<Repository[]>([]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!open || repos.length > 0) return;
    apiFetch<{ items: Repository[] }>("/api/v1/repositories")
      .then((res) => setRepos(res.items))
      .catch(() => {});
  }, [open, repos.length]);

  const entries = useMemo(() => {
    const base = [
      { label: "Mission Control", hint: "/", href: "/" },
      { label: "Team & Settings", hint: "/settings", href: "/settings" },
      { label: "Audit Log", hint: "/audit", href: "/audit" },
      ...repos.map((r) => ({
        label: r.full_name,
        hint: `${r.default_branch} · ${r.index_status}`,
        href: `/repos/${r.id}`,
      })),
    ];
    const q = query.trim().toLowerCase();
    return q ? base.filter((b) => b.label.toLowerCase().includes(q) || b.hint.toLowerCase().includes(q)) : base;
  }, [repos, query]);

  return (
    <>
      <nav aria-label="Primary" className="flex items-center gap-1.5 text-sm">
        {NAV_ITEMS.map((item) => {
          const active = item.match(pathname);
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={`rounded-md px-3 py-1.5 transition-colors focus:outline-none focus:ring-2 focus:ring-sky-400 ${
                active
                  ? "bg-slate-800/90 font-medium text-white"
                  : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
              }`}
            >
              {item.label}
            </Link>
          );
        })}
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="ml-1 hidden items-center gap-1.5 rounded-md border border-slate-800 bg-[#0f1623] px-2.5 py-1 text-xs text-slate-400 hover:border-slate-700 hover:text-slate-200 sm:inline-flex"
        >
          <span>Jump</span>
          <kbd aria-hidden="true" className="rounded border border-slate-700 px-1 font-mono text-[10px] text-slate-300">
            Ctrl+K
          </kbd>
        </button>
      </nav>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-start justify-center bg-black/70 px-4 pt-24 backdrop-blur-xs"
          onClick={() => setOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Quick jump"
            className="w-full max-w-md overflow-hidden rounded-xl border border-slate-800 bg-[#0f1623] shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <input
              autoFocus
              aria-label="Search destinations and repositories"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Jump to repository or page..."
              className="w-full border-b border-slate-800 bg-transparent px-4 py-3 text-sm text-white placeholder:text-slate-400 focus:outline-none"
            />
            <ul className="max-h-72 divide-y divide-slate-800/60 overflow-auto py-1">
              {entries.length === 0 ? (
                <li className="px-4 py-6 text-center text-xs text-slate-400">No matches.</li>
              ) : (
                entries.map((entry) => (
                  <li key={entry.href}>
                    <button
                      type="button"
                      onClick={() => {
                        setOpen(false);
                        setQuery("");
                        router.push(entry.href);
                      }}
                      className="flex w-full items-center justify-between px-4 py-2.5 text-left text-sm text-slate-200 hover:bg-slate-800/70"
                    >
                      <span className="font-medium">{entry.label}</span>
                      <span className="font-mono text-xs text-slate-400">{entry.hint}</span>
                    </button>
                  </li>
                ))
              )}
            </ul>
          </div>
        </div>
      )}
    </>
  );
}
