"use client";

import { useAuth } from "./KeycloakProvider";

export function UserMenu() {
  const { user, logout } = useAuth();

  if (!user) return null;

  const initials = (user.firstName[0] ?? "") + (user.lastName[0] ?? "");
  const isAdmin = user.roles.includes("Admin");

  return (
    <div className="flex items-center gap-3">
      <div className="flex items-center gap-2">
        <div className="w-7 h-7 rounded-full bg-sky-800 border border-sky-500 flex items-center justify-center text-xs font-bold text-white">
          {initials.toUpperCase()}
        </div>
        <div className="hidden sm:block leading-tight">
          <p className="text-white text-xs font-medium">{user.firstName} {user.lastName}</p>
          <p className="text-sky-300 text-[10px]">{isAdmin ? "Admin" : "Médecin"}</p>
        </div>
      </div>
      <button
        onClick={logout}
        title="Déconnexion"
        className="text-sky-300 hover:text-white transition-colors"
      >
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
        </svg>
      </button>
    </div>
  );
}
