import type { Metadata } from "next";
import { IBM_Plex_Sans, JetBrains_Mono } from "next/font/google";
import Link from "next/link";
import NavBar from "@/components/NavBar";
import "./globals.css";

const ibmPlex = IBM_Plex_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-ibm-plex",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MACCS — Shared Context Intelligence",
  description: "Repository-centric shared context, checkpoints, and code intelligence.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${ibmPlex.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen antialiased">
        <header className="sticky top-0 z-20 border-b border-slate-800/90 bg-[#090d14]/90 px-6 py-3 backdrop-blur">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
            <Link
              href="/"
              className="flex items-center gap-2 rounded text-base font-semibold tracking-tight text-white focus:outline-none focus:ring-2 focus:ring-sky-400"
            >
              <span className="inline-block h-2 w-2 rounded-full bg-sky-400" aria-hidden="true" />
              MACCS <span className="font-normal text-slate-400">/ SCI</span>
            </Link>
            <NavBar />
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
      </body>
    </html>
  );
}
