"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const NAV_LINKS = [
  { href: "/",         label: "Accueil"      },
  { href: "/patients", label: "Patients"     },
  { href: "/viewer",   label: "Viewer DICOM" },
  { href: "/analysis", label: "Analyses"     },
  { href: "/reports",  label: "Rapports"     },
];

export function NavLinks() {
  const pathname = usePathname();

  function isActive(href: string) {
    if (href === "/") return pathname === "/";
    return pathname.startsWith(href);
  }

  return (
    <nav className="hidden sm:flex items-center">
      {NAV_LINKS.map((l) => (
        <Link
          key={l.href}
          href={l.href}
          className={`px-4 py-5 text-sm font-medium transition-colors relative ${
            isActive(l.href)
              ? "text-white after:absolute after:bottom-0 after:left-4 after:right-4 after:h-0.5 after:bg-white after:rounded-full"
              : "text-sky-100 hover:text-white hover:bg-sky-500"
          }`}
        >
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
