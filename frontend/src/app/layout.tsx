import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "MACCS — Shared Context Intelligence",
  description: "Repository-centric shared context, checkpoints, and code intelligence.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <header className="border-b border-slate-800 bg-slate-950/80 px-6 py-3">
          <div className="mx-auto flex max-w-6xl items-center justify-between">
            <Link
              href="/"
              className="text-base font-semibold tracking-tight text-white focus:outline-none focus:ring-2 focus:ring-sky-500 rounded"
            >
              MACCS <span className="font-normal text-slate-400">/ SCI</span>
            </Link>
            <nav aria-label="Primary" className="flex items-center gap-4 text-sm text-slate-300">
              <Link href="/" className="hover:text-white focus:outline-none focus:underline">
                Repositories
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
