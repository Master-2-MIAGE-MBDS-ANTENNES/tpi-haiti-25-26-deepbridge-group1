"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  api,
  type DashboardSummary,
  type DashboardTrends,
  type DashboardTrendPoint,
  type DashboardStenosisDistribution,
  type DashboardQueue,
  type DashboardRecentAnalysis,
} from "@/services/api";
import { Card, Spinner } from "@/components/ui";

// ── Helpers ───────────────────────────────────────────────────────────────────

function fmtDate(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("fr-FR", {
    day: "2-digit", month: "short", year: "numeric",
  });
}

function fmtDateShort(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short" });
}

function fmtSeconds(s: number | null): string {
  if (s === null || s === undefined) return "—";
  if (s < 60) return `${Math.round(s)} s`;
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return `${m} min ${String(sec).padStart(2, "0")} s`;
}

const STATUS_LABEL: Record<string, string> = {
  pending:   "En attente",
  running:   "En cours",
  completed: "Terminée",
  failed:    "Échouée",
};

const STATUS_COLOR: Record<string, string> = {
  pending:   "text-amber-300",
  running:   "text-sky-300",
  completed: "text-emerald-300",
  failed:    "text-red-300",
};

const RECO_LABEL: Record<string, { label: string; color: string }> = {
  surgery:    { label: "Chirurgie",    color: "text-red-300"   },
  medical:    { label: "Médical",      color: "text-sky-300"   },
  monitoring: { label: "Surveillance", color: "text-slate-300" },
};

const PERIODS = [
  { value: "7d",  label: "7 j"    },
  { value: "30d", label: "30 j"   },
  { value: "90d", label: "3 mois" },
];

// ── KPI Card ──────────────────────────────────────────────────────────────────

function KpiCard({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: "default" | "ok" | "warn" | "danger";
}) {
  const colors: Record<string, string> = {
    default: "text-white",
    ok:      "text-emerald-300",
    warn:    "text-amber-300",
    danger:  "text-red-400",
  };
  return (
    <div className="bg-slate-800 rounded-xl border border-slate-700 p-5">
      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2">{label}</p>
      <p className={`text-3xl font-bold tabular-nums ${colors[tone]}`}>{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
}

// ── Health Dot ────────────────────────────────────────────────────────────────

function HealthDot({ status, label }: { status: string; label: string }) {
  const ok = status === "connected";
  return (
    <div className="flex items-center gap-2.5">
      <span className={`w-2 h-2 rounded-full shrink-0 ${ok ? "bg-emerald-400" : "bg-red-400"}`} />
      <span className="text-sm text-slate-400 flex-1">{label}</span>
      <span className={`text-xs font-medium ${ok ? "text-emerald-300" : "text-red-300"}`}>
        {ok ? "OK" : "Hors ligne"}
      </span>
    </div>
  );
}

// ── Trend Chart (SVG) ─────────────────────────────────────────────────────────

function TrendChart({ points }: { points: DashboardTrendPoint[] }) {
  if (points.length < 2) {
    return (
      <p className="text-xs text-slate-500 italic text-center py-10">
        Données insuffisantes pour tracer la courbe
      </p>
    );
  }

  const W = 600;
  const H = 160;
  const PAD = { top: 12, right: 12, bottom: 24, left: 32 };
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;

  const maxVal = Math.max(...points.map((p) => p.total), 1);

  function x(i: number) {
    return PAD.left + (i / (points.length - 1)) * innerW;
  }
  function y(v: number) {
    return PAD.top + innerH - (v / maxVal) * innerH;
  }

  function polyline(key: keyof DashboardTrendPoint) {
    return points.map((p, i) => `${x(i)},${y(p[key] as number)}`).join(" ");
  }

  // Label tous les n points
  const step = Math.ceil(points.length / 6);
  const labels = points.filter((_, i) => i % step === 0 || i === points.length - 1);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-40" aria-hidden>
      {/* Grille */}
      {[0, 0.25, 0.5, 0.75, 1].map((t) => {
        const yy = PAD.top + innerH * (1 - t);
        const val = Math.round(maxVal * t);
        return (
          <g key={t}>
            <line x1={PAD.left} x2={W - PAD.right} y1={yy} y2={yy}
                  stroke="#334155" strokeWidth="1" strokeDasharray="4 4" />
            <text x={PAD.left - 4} y={yy + 4} textAnchor="end"
                  fill="#64748b" fontSize="10">{val}</text>
          </g>
        );
      })}

      {/* Courbes */}
      <polyline points={polyline("total")}     fill="none" stroke="#38bdf8" strokeWidth="2" strokeLinejoin="round" />
      <polyline points={polyline("completed")} fill="none" stroke="#34d399" strokeWidth="2" strokeLinejoin="round" />
      <polyline points={polyline("failed")}    fill="none" stroke="#f87171" strokeWidth="1.5" strokeLinejoin="round" strokeDasharray="5 3" />

      {/* Labels axe X */}
      {labels.map((p, i) => {
        const idx = points.indexOf(p);
        return (
          <text key={i} x={x(idx)} y={H - 4} textAnchor="middle" fill="#64748b" fontSize="10">
            {fmtDateShort(p.date)}
          </text>
        );
      })}
    </svg>
  );
}

// ── Stenosis Bar ──────────────────────────────────────────────────────────────

function StenosisBar({
  label,
  mild,
  moderate,
  severe,
  avgNascet,
}: {
  label: string;
  mild: number;
  moderate: number;
  severe: number;
  avgNascet: number | null;
}) {
  const total = mild + moderate + severe;
  if (total === 0) {
    return (
      <div>
        <p className="text-xs font-medium text-slate-300 mb-1">{label}</p>
        <p className="text-xs text-slate-500 italic">Aucune mesure disponible</p>
      </div>
    );
  }

  const pMild = (mild / total) * 100;
  const pMod  = (moderate / total) * 100;
  const pSev  = (severe / total) * 100;

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs font-medium text-slate-300">{label}</p>
        {avgNascet !== null && (
          <p className="text-xs text-slate-500">
            Moy. NASCET{" "}
            <span className={`font-semibold ${avgNascet >= 70 ? "text-red-400" : "text-slate-300"}`}>
              {Math.round(avgNascet)} %
            </span>
          </p>
        )}
      </div>
      <div className="flex h-4 rounded-full overflow-hidden gap-px bg-slate-700">
        {mild > 0 && (
          <div className="bg-emerald-500/70 transition-all" style={{ width: `${pMild}%` }} title={`Légère : ${mild}`} />
        )}
        {moderate > 0 && (
          <div className="bg-amber-400/70 transition-all" style={{ width: `${pMod}%` }} title={`Modérée : ${moderate}`} />
        )}
        {severe > 0 && (
          <div className="bg-red-500/80 transition-all" style={{ width: `${pSev}%` }} title={`Sévère : ${severe}`} />
        )}
      </div>
      <div className="flex flex-wrap gap-3 mt-2">
        <span className="flex items-center gap-1 text-[11px] text-slate-400">
          <span className="w-2 h-2 rounded-sm bg-emerald-500/70 shrink-0" />Légère ({mild})
        </span>
        <span className="flex items-center gap-1 text-[11px] text-slate-400">
          <span className="w-2 h-2 rounded-sm bg-amber-400/70 shrink-0" />Modérée ({moderate})
        </span>
        <span className="flex items-center gap-1 text-[11px] text-slate-400">
          <span className="w-2 h-2 rounded-sm bg-red-500/80 shrink-0" />Sévère ({severe})
        </span>
      </div>
    </div>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function DashboardPage() {
  const [summary,  setSummary]  = useState<DashboardSummary | null>(null);
  const [trends,   setTrends]   = useState<DashboardTrends | null>(null);
  const [distrib,  setDistrib]  = useState<DashboardStenosisDistribution | null>(null);
  const [queue,    setQueue]    = useState<DashboardQueue | null>(null);
  const [recent,   setRecent]   = useState<DashboardRecentAnalysis[]>([]);
  const [health,   setHealth]   = useState<{ database: string; keycloak: string; ml_worker: string } | null>(null);
  const [period,   setPeriod]   = useState("30d");
  const [loading,  setLoading]  = useState(true);
  const [error,    setError]    = useState<string | null>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);

  const load = useCallback(async (p: string) => {
    setLoading(true);
    setError(null);
    try {
      const [s, t, d, q, r, h] = await Promise.allSettled([
        api.getDashboardSummary(),
        api.getDashboardTrends(p),
        api.getDashboardStenosisDistribution(),
        api.getDashboardQueue(),
        api.getDashboardRecent(10),
        api.healthFull(),
      ]);

      if (s.status === "fulfilled") setSummary(s.value);
      if (t.status === "fulfilled") setTrends(t.value);
      if (d.status === "fulfilled") setDistrib(d.value);
      if (q.status === "fulfilled") setQueue(q.value);
      if (r.status === "fulfilled") setRecent(r.value);
      if (h.status === "fulfilled") setHealth(h.value);

      const allFailed = [s, t, d, q, r].every((x) => x.status === "rejected");
      if (allFailed) {
        const first = [s, t, d, q, r].find((x) => x.status === "rejected") as PromiseRejectedResult;
        setError(first?.reason?.message ?? "Impossible de charger le dashboard.");
      }
      setLastRefresh(new Date());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur de chargement.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(period); }, [load, period]);

  // Actualisation automatique toutes les 30 secondes
  useEffect(() => {
    const interval = setInterval(() => load(period), 30_000);
    return () => clearInterval(interval);
  }, [load, period]);

  // Le backend renvoie success_rate en pourcentage (0-100), pas en ratio (0-1)
  const successTone = summary
    ? summary.success_rate >= 80 ? "ok"
    : summary.success_rate >= 50 ? "warn"
    : "danger"
    : "default";

  return (
    <div className="min-h-screen bg-slate-900">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">

        {/* En-tête */}
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div>
            <p className="text-sky-400 text-xs font-mono uppercase tracking-widest mb-1">Vue d&apos;ensemble</p>
            <h1 className="text-2xl font-bold text-white">Dashboard</h1>
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            {lastRefresh && (
              <p className="text-xs text-slate-500">
                Mis à jour {lastRefresh.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </p>
            )}
            <button
              onClick={() => load(period)}
              disabled={loading}
              className="inline-flex items-center gap-2 px-3 py-1.5 text-xs font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-700 transition-colors disabled:opacity-50"
            >
              {loading
                ? <Spinner className="w-3 h-3 border-sky-400" />
                : (
                  <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
                  </svg>
                )}
              Actualiser
            </button>
          </div>
        </div>

        {/* Erreur globale */}
        {error && (
          <div className="bg-red-500/8 border border-red-500/30 rounded-xl p-4 flex items-center gap-3">
            <svg className="w-4 h-4 text-red-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
            <p className="text-sm text-red-300">{error}</p>
          </div>
        )}

        {/* ── KPI Cards ── */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <KpiCard
            label="Patients"
            value={summary?.total_patients ?? (loading ? "…" : "—")}
            sub="enregistrés"
          />
          <KpiCard
            label="Analyses"
            value={summary?.total_analyses ?? (loading ? "…" : "—")}
            sub={summary ? `${summary.analyses_by_status.completed} terminées` : undefined}
          />
          <KpiCard
            label="Taux de succès"
            value={summary ? `${Math.round(summary.success_rate)} %` : (loading ? "…" : "—")}
            sub="terminées / total"
            tone={successTone}
          />
          <KpiCard
            label="Durée moyenne"
            value={summary ? fmtSeconds(summary.avg_completion_time_seconds) : (loading ? "…" : "—")}
            sub="par analyse"
          />
        </div>

        {/* ── Queue + Santé ── */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">

          <Card title="File d'analyse">
            {loading && !queue ? (
              <div className="flex justify-center py-6"><Spinner className="w-5 h-5 border-sky-400" /></div>
            ) : queue ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-400">En attente</span>
                  <span className={`text-2xl font-bold tabular-nums ${queue.pending > 0 ? "text-amber-300" : "text-slate-500"}`}>
                    {queue.pending}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-slate-400">En cours</span>
                  <span className={`text-2xl font-bold tabular-nums ${queue.running > 0 ? "text-sky-300" : "text-slate-500"}`}>
                    {queue.running}
                  </span>
                </div>
                <div className="pt-3 border-t border-slate-700 flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full shrink-0 ${queue.ml_worker_ready ? "bg-emerald-400 animate-pulse" : "bg-red-400"}`} />
                  <span className="text-sm text-slate-400 flex-1">ML Worker</span>
                  <span className={`text-xs font-medium ${queue.ml_worker_ready ? "text-emerald-300" : "text-red-300"}`}>
                    {queue.ml_worker_ready ? "Disponible" : "Indisponible"}
                  </span>
                </div>
              </div>
            ) : (
              <p className="text-xs text-slate-500 italic">Données indisponibles</p>
            )}
          </Card>

          <Card title="État des services">
            {loading && !health ? (
              <div className="flex justify-center py-6"><Spinner className="w-5 h-5 border-sky-400" /></div>
            ) : health ? (
              <div className="space-y-3">
                <HealthDot status={health.database}  label="Base de données" />
                <HealthDot status={health.keycloak}  label="Keycloak (auth)"  />
                <HealthDot status={health.ml_worker} label="Worker ML"        />
              </div>
            ) : (
              <p className="text-xs text-slate-500 italic">Données indisponibles</p>
            )}
          </Card>
        </div>

        {/* ── Statuts ── */}
        {summary && (
          <Card title="Répartition des statuts">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {(["pending", "running", "completed", "failed"] as const).map((s) => {
                const count = summary.analyses_by_status[s];
                const pct = summary.total_analyses > 0
                  ? Math.round((count / summary.total_analyses) * 100)
                  : 0;
                return (
                  <div key={s} className="bg-slate-700/30 rounded-lg p-3 border border-slate-700">
                    <p className="text-xs text-slate-500 mb-1">{STATUS_LABEL[s]}</p>
                    <p className={`text-2xl font-bold tabular-nums ${STATUS_COLOR[s]}`}>{count}</p>
                    <p className="text-xs text-slate-600 mt-1">{pct} %</p>
                  </div>
                );
              })}
            </div>
          </Card>
        )}

        {/* ── Tendances ── */}
        <Card
          title="Activité d'analyse"
          action={
            <div className="flex gap-1">
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setPeriod(p.value)}
                  className={`px-2.5 py-1 text-[11px] font-medium rounded-md transition-colors ${
                    period === p.value
                      ? "bg-sky-600 text-white"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-700"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          }
        >
          {/* Légende */}
          <div className="flex gap-4 mb-3">
            <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <span className="w-6 h-0.5 bg-sky-400 rounded inline-block" />Total
            </span>
            <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <span className="w-6 h-0.5 bg-emerald-400 rounded inline-block" />Terminées
            </span>
            <span className="flex items-center gap-1.5 text-[11px] text-slate-400">
              <span className="w-6 h-0.5 bg-red-400 rounded inline-block" style={{ borderTop: "1.5px dashed #f87171", height: 0 }} />Échouées
            </span>
          </div>
          {loading && !trends ? (
            <div className="flex justify-center py-10"><Spinner className="w-6 h-6 border-sky-400" /></div>
          ) : trends ? (
            <TrendChart points={trends.points} />
          ) : (
            <p className="text-xs text-slate-500 italic text-center py-8">Données indisponibles</p>
          )}
        </Card>

        {/* ── Distribution sténoses ── */}
        <Card title="Distribution des sténoses">
          {loading && !distrib ? (
            <div className="flex justify-center py-8"><Spinner className="w-6 h-6 border-sky-400" /></div>
          ) : distrib ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
              <StenosisBar
                label="Carotide droite"
                mild={distrib.right.mild}
                moderate={distrib.right.moderate}
                severe={distrib.right.severe}
                avgNascet={distrib.avg_nascet_right}
              />
              <StenosisBar
                label="Carotide gauche"
                mild={distrib.left.mild}
                moderate={distrib.left.moderate}
                severe={distrib.left.severe}
                avgNascet={distrib.avg_nascet_left}
              />
            </div>
          ) : (
            <p className="text-xs text-slate-500 italic text-center py-8">Données indisponibles</p>
          )}
        </Card>

        {/* ── Analyses récentes ── */}
        <Card title="Analyses récentes">
          {loading && recent.length === 0 ? (
            <div className="flex justify-center py-8"><Spinner className="w-6 h-6 border-sky-400" /></div>
          ) : recent.length === 0 ? (
            <p className="text-xs text-slate-500 italic text-center py-6">Aucune analyse enregistrée</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-700">
                    {["Patient", "Statut", "NASCET D", "NASCET G", "Recommandation", "Date"].map((h) => (
                      <th key={h} className="text-left py-2.5 pr-4 last:pr-0 text-xs font-semibold text-slate-500 uppercase tracking-wider whitespace-nowrap">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-700/50">
                  {recent.map((a) => {
                    const reco = a.recommendation
                      ? (RECO_LABEL[a.recommendation] ?? { label: a.recommendation, color: "text-slate-400" })
                      : null;
                    return (
                      <tr key={a.id} className="hover:bg-slate-700/20 transition-colors group">
                        <td className="py-3 pr-4">
                          <Link
                            href={`/analysis?patient=${a.id}`}
                            className="font-medium text-slate-200 group-hover:text-sky-300 transition-colors"
                          >
                            {a.patient_name}
                          </Link>
                        </td>
                        <td className="py-3 pr-4">
                          <span className={`text-xs font-medium ${STATUS_COLOR[a.status] ?? "text-slate-400"}`}>
                            {STATUS_LABEL[a.status] ?? a.status}
                          </span>
                        </td>
                        <td className="py-3 pr-4">
                          {a.nascet_right !== null ? (
                            <span className={`font-mono text-sm ${a.nascet_right >= 70 ? "text-red-400 font-semibold" : "text-slate-300"}`}>
                              {Math.round(a.nascet_right)} %
                            </span>
                          ) : <span className="text-slate-600">—</span>}
                        </td>
                        <td className="py-3 pr-4">
                          {a.nascet_left !== null ? (
                            <span className={`font-mono text-sm ${a.nascet_left >= 70 ? "text-red-400 font-semibold" : "text-slate-300"}`}>
                              {Math.round(a.nascet_left)} %
                            </span>
                          ) : <span className="text-slate-600">—</span>}
                        </td>
                        <td className="py-3 pr-4">
                          {reco
                            ? <span className={`text-xs font-medium ${reco.color}`}>{reco.label}</span>
                            : <span className="text-slate-600">—</span>}
                        </td>
                        <td className="py-3 text-xs text-slate-500 whitespace-nowrap">
                          {fmtDate(a.completed_at)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
          <div className="mt-4 pt-4 border-t border-slate-700">
            <Link href="/patients" className="text-xs text-sky-400 hover:text-sky-300 transition-colors">
              Voir tous les patients →
            </Link>
          </div>
        </Card>

      </div>
    </div>
  );
}
