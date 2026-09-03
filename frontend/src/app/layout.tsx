import type { Metadata } from "next";
import localFont from "next/font/local";
import Link from "next/link";
import { NavLinks } from "@/components/NavLinks";
import { KeycloakProvider } from "@/components/KeycloakProvider";
import { UserMenu } from "@/components/UserMenu";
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

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr">
      <body className={`${geistSans.variable} ${geistMono.variable} antialiased min-h-screen flex flex-col`}>

        <KeycloakProvider>
          {/* ── Navigation ── */}
          <header className="bg-sky-600 shadow-md sticky top-0 z-50">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 grid grid-cols-3 items-center">

              {/* Logo — colonne gauche */}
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

              {/* Nav links — colonne centrale */}
              <div className="flex justify-center">
                <NavLinks />
              </div>

              {/* User — colonne droite */}
              <div className="flex justify-end">
                <UserMenu />
              </div>
            </div>
          </header>

          <main className="flex-1">
            {children}
          </main>
        </KeycloakProvider>

        <footer className="bg-sky-800 py-5 text-center text-xs text-sky-300 font-mono">
          DeepBridge 25/26 · Projet de sortie MBDS · Promotion 2025–2026
        </footer>

      </body>
    </html>
  );
}
