import type { Metadata } from "next";
import localFont from "next/font/local";
import Link from "next/link";
import { MSWProvider } from "./MSWProvider";
import "./globals.css";

const geistSans = localFont({
  src: "./fonts/GeistVF.woff",
  variable: "--font-geist-sans",
  weight: "100 900",
});
const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
  weight: "100 900",
});

export const metadata: Metadata = {
  title: "DeepBridge — Diagnostic des Sténoses Carotidiennes",
  description:
    "Plateforme d'aide au diagnostic prédictif des sténoses carotidiennes par deep learning",
};

const NAV_LINKS = [
  { href: "/",          label: "Accueil"      },
  { href: "/patients",  label: "Patients"     },
  { href: "/viewer",    label: "Viewer DICOM" },
  { href: "/analysis",  label: "Analyses"     },
  { href: "/reports",   label: "Rapports"     },
];

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr">
      <body className={`${geistSans.variable} ${geistMono.variable} antialiased min-h-screen flex flex-col`}>

        {/* ── Navigation ── */}
        <header className="bg-sky-600 shadow-md sticky top-0 z-50">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">

            {/* Logo */}
            <Link href="/" className="flex items-center gap-2.5">
              <svg width="32" height="32" viewBox="0 0 32 32" fill="none">
                <rect width="32" height="32" rx="8" fill="white" fillOpacity="0.2"/>
                <path
                  d="M4 16 L9 16 L11 10 L14 22 L17 12 L19 18 L22 16 L28 16"
                  stroke="white" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"
                  fill="none"
                />
              </svg>
              <span className="text-white font-bold text-lg tracking-tight">
                DeepBridge
                <span className="ml-1.5 text-sky-200 text-xs font-mono font-normal">25/26</span>
              </span>
            </Link>

            {/* Nav links */}
            <nav className="hidden sm:flex items-center">
              {NAV_LINKS.map((l) => (
                <Link
                  key={l.href}
                  href={l.href}
                  className="px-4 py-5 text-sm font-medium text-sky-100 hover:text-white hover:bg-sky-500 transition-colors"
                >
                  {l.label}
                </Link>
              ))}
            </nav>

            {/* Badge mock */}
            <span className="hidden sm:flex items-center gap-1.5 bg-sky-700 text-sky-200 text-xs font-mono px-3 py-1.5 rounded-full border border-sky-500">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
              mock mode
            </span>
          </div>
        </header>

        <MSWProvider>
          <main className="flex-1">
            {children}
          </main>
        </MSWProvider>

        <footer className="bg-sky-800 py-5 text-center text-xs text-sky-300 font-mono">
          DeepBridge 25/26 · Projet de sortie MBDS · Promotion 2025–2026
        </footer>

      </body>
    </html>
  );
}
