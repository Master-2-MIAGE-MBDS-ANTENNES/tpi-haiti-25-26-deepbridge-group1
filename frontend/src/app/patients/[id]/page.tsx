"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, type Patient, type AnalysisResponse } from "@/services/api";
import { DicomUploadModal } from "@/components/DicomUploadModal";
import { severityLabel } from "@/lib/labels";

// ── Helpers ───────────────────────────────────────────────────────────────────

function initials(first: string, last: string) {
  return (first[0] ?? "").toUpperCase() + (last[0] ?? "").toUpperCase();
}
function formatDate(iso: string | null) {
  if (!iso) return "—";
  const parts = iso.split("-");
  if (parts.length === 3) return `${parts[2]}/${parts[1]}/${parts[0]}`;
  return iso;
}
function formatDateTime(iso: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("fr-FR", { day: "2-digit", month: "short", year: "numeric" })
    + " à " + d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}
function calcAge(dob: string | null) {
  if (!dob) return null;
  return Math.floor((Date.now() - new Date(dob).getTime()) / (365.25 * 24 * 3600 * 1000));
}
function hasSurgicalData(a: AnalysisResponse) {
  return a.intervention_date != null || a.surgical_technique != null || a.surgery_comments != null;
}

// ── Sub-components ────────────────────────────────────────────────────────────

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-[10px] font-bold text-sky-400 uppercase tracking-widest mb-3">{children}</p>
  );
}

function DataRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2.5">
      <span className="text-xs text-slate-500 shrink-0">{label}</span>
      <span className="text-xs text-slate-200 text-right">{value}</span>
    </div>
  );
}

// Rouge uniquement pour sténose critique (≥70%), neutre sinon
function stenosisColor(p: number) {
  if (p >= 70) return { text: "text-red-400", bar: "bg-red-500", border: "border-red-500/40" };
  return               { text: "text-white",   bar: "bg-sky-500", border: "border-slate-700" };
}

function AnalysisStatusBadge({ status }: { status: string }) {
  const cfg: Record<string, string> = {
    pending:   "text-slate-400 border-slate-600",
    running:   "text-sky-300 border-sky-500/40",
    completed: "text-slate-300 border-slate-600",
    failed:    "text-red-300 border-red-500/40",
  };
  const labels: Record<string, string> = {
    pending: "En attente", running: "En cours", completed: "Terminé", failed: "Erreur",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2 py-0.5 rounded border ${cfg[status] ?? "text-slate-400 border-slate-600"}`}>
      {status === "running" && <span className="w-1.5 h-1.5 bg-sky-400 rounded-full animate-pulse" />}
      {labels[status] ?? status}
    </span>
  );
}

// Neutre par défaut — rouge uniquement pour complications cliniquement actives
function BoolChip({ label, value, danger = false }: { label: string; value: boolean | null | undefined; danger?: boolean }) {
  if (value == null) return null;
  if (!value) return null; // n'afficher que ce qui est présent/positif
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs border ${
      danger ? "text-red-300 border-red-500/40 bg-red-500/5" : "text-slate-300 border-slate-600"
    }`}>
      {label}
    </span>
  );
}

function SurgicalBlock({ a }: { a: AnalysisResponse }) {
  if (!hasSurgicalData(a)) return null;
  const technique = a.surgical_technique === 1 ? "Patch" : a.surgical_technique === 2 ? "Éversion" : null;
  const anomalyNote = a.anomaly_note && a.anomaly_note !== "0" ? a.anomaly_note : null;
  const hasComplications = a.neurological_complication || a.ait_avc || a.cardiac_complication
    || a.complication_at30_days || a.anomaly || a.hematoma || a.re_intervention;
  return (
    <div className="mt-3 pt-3 border-t border-slate-700/40">
      <p className="text-[10px] font-bold text-sky-400/60 uppercase tracking-widest mb-2">Chirurgie</p>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs mb-2">
        {a.intervention_date && <span className="text-slate-500">Date : <span className="text-slate-300">{formatDate(a.intervention_date)}</span></span>}
        {technique && <span className="text-slate-500">Technique : <span className="text-slate-300">{technique}</span></span>}
        {a.clamping_duration_minutes != null && a.clamping_duration_minutes > 0 && (
          <span className="text-slate-500">Clampage : <span className="text-slate-300">{a.clamping_duration_minutes} min</span></span>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5 mb-2">
        <BoolChip label="Shunt" value={a.shunt_used} />
        <BoolChip label="Artériographie" value={a.arteriography} />
        <BoolChip label="Réintervention" value={a.re_intervention} danger />
        <BoolChip label="Hématome" value={a.hematoma} danger />
      </div>
      {hasComplications && (
        <div className="flex flex-wrap gap-1.5 mb-2">
          <BoolChip label="Complication neuro" value={a.neurological_complication} danger />
          <BoolChip label="AIT / AVC" value={a.ait_avc} danger />
          <BoolChip label="Complication cardiaque" value={a.cardiac_complication} danger />
          <BoolChip label="Complication J30" value={a.complication_at30_days} danger />
          {a.anomaly && (
            <span className="inline-flex items-center px-2 py-0.5 rounded text-xs text-red-300 border border-red-500/40 bg-red-500/5">
              Anomalie{anomalyNote ? ` : ${anomalyNote}` : ""}
            </span>
          )}
        </div>
      )}
      {a.surgery_comments && (
        <p className="text-xs text-slate-500 italic">{a.surgery_comments}</p>
      )}
    </div>
  );
}

const REC_LABELS: Record<string, string> = {
  surgery:    "Chirurgie recommandée",
  medical:    "Traitement médical",
  monitoring: "Surveillance",
};
function RecBadge({ rec }: { rec: string }) {
  const label = REC_LABELS[rec] ?? rec;
  // Rouge uniquement pour chirurgie (décision critique)
  const cls = rec === "surgery"
    ? "text-red-300 border-red-500/40"
    : "text-slate-400 border-slate-600";
  return (
    <span className={`text-xs px-2.5 py-0.5 rounded-full border ${cls}`}>{label}</span>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function PatientDetailPage({ params }: { params: { id: string } }) {
  const [patient,    setPatient]    = useState<Patient | null>(null);
  const [analyses,   setAnalyses]   = useState<AnalysisResponse[]>([]);
  const [loading,    setLoading]    = useState(true);
  const [error,      setError]      = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const load = useCallback(async () => {
    try {
      setLoading(true); setError(null);
      const [p, a] = await Promise.all([api.getPatient(params.id), api.getPatientAnalyses(params.id)]);
      setPatient(p);
      setAnalyses(a.sort((x, y) => new Date(y.created_at).getTime() - new Date(x.created_at).getTime()));
    } catch {
      setError("Patient introuvable ou erreur de chargement.");
    } finally { setLoading(false); }
  }, [params.id]);

  useEffect(() => { load(); }, [load]);

  if (loading) return (
    <div className="flex items-center justify-center min-h-screen bg-slate-900">
      <div className="flex flex-col items-center gap-3 text-slate-500">
        <span className="w-7 h-7 border-2 border-sky-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm">Chargement du dossier…</p>
      </div>
    </div>
  );

  if (error || !patient) return (
    <div className="min-h-screen bg-slate-900 flex items-center justify-center">
      <div className="text-center">
        <p className="text-slate-300 font-semibold mb-2">Patient introuvable</p>
        <p className="text-sm text-slate-500 mb-6">{error}</p>
        <Link href="/patients" className="text-sky-400 hover:text-sky-300 text-sm">← Retour à la liste</Link>
      </div>
    </div>
  );

  const age  = calcAge(patient.date_of_birth);
  const init = initials(patient.first_name, patient.last_name);
  const lastCompleted = analyses.find((a) => a.status === "completed");
  const maxStenosis = lastCompleted
    ? Math.max(lastCompleted.right_carotid?.nascet_percent ?? 0, lastCompleted.left_carotid?.nascet_percent ?? 0)
    : null;

  return (
    <>
    <div className="min-h-screen bg-slate-900">

      {/* ── Barre patient ── */}
      <div className="border-b border-slate-700/60 bg-slate-900/95 backdrop-blur sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center gap-4">
          <Link href="/patients" className="text-slate-500 hover:text-slate-300 transition-colors mr-1">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
          </Link>

          {/* Avatar */}
          <div className="w-9 h-9 rounded-full bg-sky-600/20 border border-sky-500/40 flex items-center justify-center text-sm font-bold text-sky-300 shrink-0">
            {init}
          </div>

          {/* Identité */}
          <div className="flex-1 min-w-0">
            <span className="font-semibold text-white text-base">{patient.first_name} {patient.last_name}</span>
            <span className="ml-3 text-xs font-mono text-slate-500">{patient.medical_record_number}</span>
            {age != null && <span className="ml-2 text-xs text-slate-500">{age} ans</span>}
          </div>

          {/* Statut */}
          <span className={`hidden sm:inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full border ${
            patient.symptomatic
              ? "bg-red-500/10 text-red-300 border-red-500/30"
              : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
          }`}>
            <span className={`w-1.5 h-1.5 rounded-full ${patient.symptomatic ? "bg-red-400" : "bg-emerald-400"}`} />
            {patient.symptomatic ? "Symptomatique" : "Asymptomatique"}
          </span>

          {/* Actions */}
          <button
            onClick={() => setShowUpload(true)}
            className="hidden sm:inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-300 bg-slate-800 border border-slate-700 rounded-lg hover:bg-slate-700 transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
            </svg>
            Import DICOM
          </button>
          <Link
            href={`/analysis?patient=${patient.id}`}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-sky-600 rounded-lg hover:bg-sky-500 transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.348a1.125 1.125 0 010 1.971l-11.54 6.347a1.125 1.125 0 01-1.667-.985V5.653z" />
            </svg>
            Analyser
          </Link>
        </div>
      </div>

      {/* ── Corps ── */}
      <div className="max-w-6xl mx-auto px-6 py-8 grid grid-cols-1 lg:grid-cols-3 gap-6">

        {/* ── Panneau gauche — dossier patient ── */}
        <div className="space-y-px sticky top-[65px] self-start">

          {/* Résultat NASCET si disponible */}
          {maxStenosis != null && (() => {
            const c = stenosisColor(maxStenosis);
            const sev = (lastCompleted?.right_carotid?.nascet_percent ?? 0) >= (lastCompleted?.left_carotid?.nascet_percent ?? 0)
              ? lastCompleted?.right_carotid?.severity
              : lastCompleted?.left_carotid?.severity;
            return (
              <div className={`rounded-t-xl bg-slate-800 border border-b-0 ${c.border} px-5 pt-5 pb-4`}>
                <SectionLabel>Dernier résultat NASCET</SectionLabel>
                <div className="flex items-end gap-3 mb-3">
                  <span className={`text-5xl font-black leading-none ${c.text}`}>{maxStenosis}%</span>
                  {sev && <span className={`text-sm font-medium ${c.text} opacity-60 mb-1`}>{severityLabel(sev)}</span>}
                </div>
                <div className="h-1.5 bg-slate-700 rounded-full overflow-hidden">
                  <div className={`h-full rounded-full ${c.bar}`} style={{ width: `${maxStenosis}%` }} />
                </div>
                <div className="flex justify-between text-[9px] text-slate-600 mt-1 mb-3">
                  <span>0%</span><span>50%</span><span>100%</span>
                </div>
                {lastCompleted?.recommendation && <RecBadge rec={lastCompleted.recommendation} />}
              </div>
            );
          })()}

          {/* Bloc unique dossier */}
          <div className={`bg-slate-800 border border-slate-700 px-5 py-5 ${maxStenosis != null ? "" : "rounded-t-xl"}`}>
            <SectionLabel>Identité</SectionLabel>
            <div className="divide-y divide-slate-700/40">
              <DataRow label="Né(e) le" value={
                <>{formatDate(patient.date_of_birth)}{age != null && <span className="text-slate-500 ml-1">({age} ans)</span>}</>
              } />
              <DataRow label="Sexe" value={patient.sex === "M" ? "Homme" : patient.sex === "F" ? "Femme" : patient.sex || "—"} />
              <DataRow label="N° Dossier" value={<span className="font-mono text-slate-400">{patient.medical_record_number}</span>} />
            </div>
          </div>

          {/* Facteurs de risque */}
          <div className="bg-slate-800 border border-t-0 border-slate-700 px-5 py-5">
            <SectionLabel>Facteurs de risque</SectionLabel>
            {patient.risk_factors.length === 0 ? (
              <p className="text-xs text-slate-600 italic">Aucun renseigné</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {patient.risk_factors.map((rf: string) => (
                  <span key={rf} className="px-2 py-0.5 text-xs text-sky-300 border border-sky-500/20 rounded-full bg-sky-500/5">
                    {rf}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* Notes cliniques */}
          {patient.notes && (
            <div className="bg-slate-800 border border-t-0 border-slate-700 rounded-b-xl px-5 py-5">
              <SectionLabel>Notes cliniques</SectionLabel>
              <p className="text-xs text-slate-400 leading-relaxed whitespace-pre-wrap">{patient.notes}</p>
            </div>
          )}
          {!patient.notes && (
            <div className="rounded-b-xl bg-slate-800 border border-t-0 border-slate-700 h-2" />
          )}
        </div>

        {/* ── Panneau droit — analyses ── */}
        <div className="lg:col-span-2 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="text-[10px] font-bold text-sky-400 uppercase tracking-widest">Historique</p>
              <h2 className="text-base font-semibold text-white">Analyses carotidiennes
                {analyses.length > 0 && <span className="ml-2 text-xs font-normal text-slate-500">({analyses.length})</span>}
              </h2>
            </div>
            <Link href={`/analysis?patient=${patient.id}`} className="text-xs text-sky-400 hover:text-sky-300 transition-colors">
              + Nouvelle
            </Link>
          </div>

          {analyses.length === 0 ? (
            <div className="flex-1 flex items-center justify-center bg-slate-800/60 border border-slate-700 rounded-xl py-20">
              <div className="text-center">
                <p className="text-sm text-slate-400 mb-1">Aucune analyse</p>
                <p className="text-xs text-slate-600">Lancez la première analyse pour ce patient</p>
              </div>
            </div>
          ) : (
            <div className="space-y-px">
              {analyses.map((a, i) => {
                const maxP = Math.max(a.right_carotid?.nascet_percent ?? 0, a.left_carotid?.nascet_percent ?? 0);
                const c = stenosisColor(maxP);
                const isFirst = i === 0;
                const isLast = i === analyses.length - 1;
                return (
                  <div
                    key={a.id}
                    className={`bg-slate-800 border border-slate-700 px-6 py-5 ${isFirst ? "rounded-t-xl" : ""} ${isLast ? "rounded-b-xl" : ""}`}
                  >
                    {/* En-tête */}
                    <div className="flex items-center justify-between gap-3 mb-1">
                      <div className="flex items-center gap-2.5">
                        <AnalysisStatusBadge status={a.status} />
                        {a.recommendation && <RecBadge rec={a.recommendation} />}
                      </div>
                      <span className="text-[10px] font-mono text-slate-600">{a.id.slice(0, 8)}</span>
                    </div>
                    <p className="text-[11px] text-slate-600 mb-4">
                      {formatDateTime(a.created_at)}
                      {a.completed_at && ` · Terminée ${formatDateTime(a.completed_at)}`}
                    </p>

                    {/* Résultats */}
                    {a.status === "completed" && (a.right_carotid || a.left_carotid) && (
                      <div className="grid grid-cols-2 gap-4 mb-3">
                        {[
                          { label: "Droite", data: a.right_carotid },
                          { label: "Gauche", data: a.left_carotid },
                        ].map(({ label, data }) => {
                          if (!data?.nascet_percent) return (
                            <div key={label} className="text-xs text-slate-600">{label} : —</div>
                          );
                          const cc = stenosisColor(data.nascet_percent);
                          return (
                            <div key={label}>
                              <div className="flex justify-between items-baseline mb-1">
                                <span className="text-[11px] text-slate-500">{label}</span>
                                <span className={`text-lg font-black ${cc.text}`}>{data.nascet_percent}<span className="text-sm font-medium ml-0.5">%</span></span>
                              </div>
                              <div className="h-1 bg-slate-700/80 rounded-full overflow-hidden">
                                <div className={`h-full rounded-full ${cc.bar}`} style={{ width: `${data.nascet_percent}%` }} />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {/* Probabilités */}
                    {a.status === "completed" && a.success_probability != null && (
                      <div className="flex gap-5 text-[11px] text-slate-500 mb-2">
                        <span>Succès opératoire <span className="font-semibold text-slate-300">{Math.round(a.success_probability * 100)}%</span></span>
                        <span>Risque <span className={`font-semibold ${(a.complication_risk ?? 0) >= 0.1 ? "text-red-400" : "text-slate-300"}`}>{Math.round((a.complication_risk ?? 0) * 100)}%</span></span>
                      </div>
                    )}

                    {a.status === "running" && (
                      <p className="text-[11px] text-sky-400 flex items-center gap-2">
                        <span className="w-3 h-3 border border-sky-400 border-t-transparent rounded-full animate-spin" />
                        Analyse en cours…
                      </p>
                    )}

                    <SurgicalBlock a={a} />
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>

    {showUpload && (
      <DicomUploadModal
        patientId={patient.id}
        patientName={`${patient.first_name} ${patient.last_name}`}
        onClose={() => setShowUpload(false)}
        onSuccess={() => { setShowUpload(false); load(); }}
      />
    )}
    </>
  );
}
