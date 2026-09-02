// Primitives partagées par l'écran d'analyse et le viewer.
//
// Elles ne font qu'extraire des motifs déjà présents dans l'application
// (cartes blanches arrondies de `analysis/page.tsx`, bandeau d'erreur et état
// vide de `patients/page.tsx`) : aucune charte nouvelle n'est introduite.

import type { ReactNode } from "react";

/** Carte de section. `title` est rendu dans le libellé de section déjà utilisé partout. */
export function Card({
  title,
  action,
  children,
  className = "",
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={`bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6 ${className}`}>
      {(title || action) && (
        <div className="flex items-start justify-between gap-4 mb-4">
          {title && (
            <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider">{title}</p>
          )}
          {action}
        </div>
      )}
      {children}
    </div>
  );
}

const TONES = {
  neutral: "bg-slate-700 text-slate-300",
  info:    "bg-sky-500/20 text-sky-300 border border-sky-500/30",
  warn:    "bg-amber-500/20 text-amber-300 border border-amber-500/30",
  danger:  "bg-red-500/20 text-red-300 border border-red-500/30",
  ok:      "bg-emerald-500/20 text-emerald-300 border border-emerald-500/30",
} as const;

export type Tone = keyof typeof TONES;

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`text-[10px] px-1.5 py-0.5 rounded font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function Spinner({ className = "w-4 h-4 border-sky-500" }: { className?: string }) {
  return <span className={`inline-block border-2 border-t-transparent rounded-full animate-spin ${className}`} />;
}

/** Absence de données — dit ce qui manque et, si possible, comment l'obtenir. */
export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="text-center py-10 px-4">
      <p className="font-medium text-slate-400">{title}</p>
      {hint && <p className="text-sm text-slate-500 mt-1.5 max-w-md mx-auto">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

/** Erreur récupérable : le message, et le moyen de réessayer. */
export function ErrorState({
  message,
  onRetry,
  retryLabel = "Réessayer",
}: {
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
}) {
  return (
    <div className="bg-red-500/8 border border-red-500/30 rounded-xl p-5 flex items-start gap-3">
      <svg className="w-5 h-5 text-red-400 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
      </svg>
      <div>
        <p className="text-sm text-red-300 leading-relaxed">{message}</p>
        {onRetry && (
          <button onClick={onRetry} className="text-xs text-red-400 hover:text-red-300 underline mt-2">
            {retryLabel}
          </button>
        )}
      </div>
    </div>
  );
}
