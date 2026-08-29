"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import type KeycloakType from "keycloak-js";
import { setToken } from "@/services/api";

// ── Types ────────────────────────────────────────────────────

export interface AuthUser {
  username: string;
  email: string;
  firstName: string;
  lastName: string;
  roles: string[];
}

interface AuthContextValue {
  user: AuthUser | null;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue>({ user: null, logout: () => {} });
export function useAuth() { return useContext(AuthContext); }

// ── Provider ─────────────────────────────────────────────────

export function KeycloakProvider({ children }: { children: React.ReactNode }) {
  const kcRef = useRef<KeycloakType | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const w = window as Window & { __kcInit?: boolean; __kc?: KeycloakType };

    // Survivre au Hot Reload
    if (w.__kcInit) {
      if (w.__kc?.token) setToken(w.__kc.token);
      kcRef.current = w.__kc ?? null;
      setReady(true);
      return;
    }
    w.__kcInit = true;

    import("keycloak-js").then(({ default: Keycloak }) => {
      const kc = new Keycloak({
        url: process.env.NEXT_PUBLIC_KEYCLOAK_URL ?? "http://localhost:9090",
        realm: process.env.NEXT_PUBLIC_KEYCLOAK_REALM ?? "deepbridge",
        clientId: process.env.NEXT_PUBLIC_KEYCLOAK_CLIENT_ID ?? "deepbridge-frontend",
      });
      w.__kc = kc;
      kcRef.current = kc;

      kc.init({ onLoad: "login-required", pkceMethod: "S256" }).then((authenticated) => {
        if (authenticated) {
          setToken(kc.token ?? null);
          const p = kc.tokenParsed as Record<string, unknown> | undefined;
          setUser({
            username:  String(p?.preferred_username ?? ""),
            email:     String(p?.email ?? ""),
            firstName: String(p?.given_name ?? ""),
            lastName:  String(p?.family_name ?? ""),
            roles: ((p?.realm_access as { roles?: string[] })?.roles ?? []),
          });
        }
        setReady(true);
      }).catch(() => {
        console.error("Keycloak init failed");
        setReady(true);
      });
    });
  }, []);

  // Refresh proactif du token toutes les 60s
  useEffect(() => {
    const iv = setInterval(() => {
      const kc = kcRef.current;
      // Sans session authentifiée, `updateToken` échoue systématiquement et
      // l'ancien code déclenchait alors `logout()`, qui redirige. Contre un Keycloak
      // injoignable — le mode de développement décrit dans docs/comptes-de-test.md —
      // l'application se déconnectait donc toute seule toutes les 60 secondes.
      if (!kc?.authenticated) return;
      kc.updateToken(60)
        .then((refreshed) => { if (refreshed) setToken(kc.token ?? null); })
        .catch(() => kc.logout());
    }, 60_000);
    return () => clearInterval(iv);
  }, []);

  const logout = () => kcRef.current?.logout();

  if (!ready) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="flex flex-col items-center gap-3 text-gray-400 text-sm font-mono">
          <span className="w-5 h-5 border-2 border-sky-500 border-t-transparent rounded-full animate-spin" />
          Authentification…
        </div>
      </div>
    );
  }

  return (
    <AuthContext.Provider value={{ user, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
