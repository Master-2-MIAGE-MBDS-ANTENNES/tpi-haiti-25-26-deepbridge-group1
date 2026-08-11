"use client";

import { useEffect, useState } from "react";

// On stocke le flag sur window pour survivre au Hot Reload de Next.js.
// Le scope module se réinitialise à chaque HMR, window non.
function initMSW(): Promise<void> {
  if (typeof window === "undefined") return Promise.resolve();
  const w = window as Window & { __mswStarted?: boolean };
  if (w.__mswStarted) return Promise.resolve();
  w.__mswStarted = true;
  return import("../mocks/browser").then(({ worker }) =>
    worker.start({ onUnhandledRequest: "bypass" }).then(() => {})
  );
}

export function MSWProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(process.env.NODE_ENV !== "development");

  useEffect(() => {
    if (process.env.NODE_ENV !== "development") return;
    initMSW().then(() => setReady(true));
  }, []);

  if (!ready) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="flex items-center gap-3 text-gray-400 text-sm font-mono">
          <span className="w-4 h-4 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
          Initialisation…
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
