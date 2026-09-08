"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_LINKS = [
  { href: "/",          label: "Accueil"      },
  { href: "/dashboard", label: "Dashboard"    },
  { href: "/patients",  label: "Patients"     },
  { href: "/viewer",    label: "Viewer DICOM" },
  { href: "/analysis",  label: "Analyses"     },
  // `/reports` n'est pas listé : la page existe mais n'affiche que « à construire ».
  // Une entrée de menu qui ne mène nulle part fait douter de celles qui fonctionnent.
  // La route reste accessible par URL directe, pour qui la construit.
];

export function NavLinks() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  // Ferme le menu à chaque changement de page
  useEffect(() => { setOpen(false); }, [pathname]);

  function isActive(href: string) {
    if (href === "/") return pathname === "/";
    return pathname.startsWith(href);
  }

  return (
    <>
      {/* ── Desktop ── */}
      <nav className="hidden sm:flex items-center">
        {NAV_LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className={`px-4 py-5 text-sm font-medium transition-colors relative whitespace-nowrap ${
              isActive(l.href)
                ? "text-white after:absolute after:bottom-0 after:left-4 after:right-4 after:h-0.5 after:bg-white after:rounded-full"
                : "text-sky-100 hover:text-white hover:bg-sky-500"
            }`}
          >
            {l.label}
          </Link>
        ))}
      </nav>

      {/* ── Bouton hamburger (mobile) ── */}
      <button
        onClick={() => setOpen((v) => !v)}
        className="sm:hidden p-2 rounded-lg text-sky-100 hover:text-white hover:bg-sky-500 transition-colors"
        aria-label="Menu"
      >
        {open ? (
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        ) : (
          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        )}
      </button>

      {/* ── Menu mobile déroulant ── */}
      {open && (
        <div className="sm:hidden absolute top-16 left-0 right-0 bg-sky-700 border-t border-sky-600 shadow-lg z-40">
          {NAV_LINKS.map((l) => (
            <Link
              key={l.href}
              href={l.href}
              className={`flex items-center px-5 py-3.5 text-sm font-medium border-b border-sky-600 last:border-0 transition-colors ${
                isActive(l.href)
                  ? "text-white bg-sky-600"
                  : "text-sky-100 hover:text-white hover:bg-sky-600"
              }`}
            >
              {isActive(l.href) && (
                <span className="w-1 h-4 bg-white rounded-full mr-3 shrink-0" />
              )}
              {l.label}
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
