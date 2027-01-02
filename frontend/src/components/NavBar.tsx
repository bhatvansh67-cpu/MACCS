"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_ITEMS = [
  { href: "/", label: "Mission Control", match: (p: string) => p === "/" || p.startsWith("/repos/") },
  { href: "/settings", label: "Settings", match: (p: string) => p.startsWith("/settings") || p.startsWith("/audit") },
];

export default function NavBar() {
  const pathname = usePathname() || "/";
  return (
    <nav aria-label="Primary" className="flex items-center gap-1 text-sm">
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
    </nav>
  );
}
