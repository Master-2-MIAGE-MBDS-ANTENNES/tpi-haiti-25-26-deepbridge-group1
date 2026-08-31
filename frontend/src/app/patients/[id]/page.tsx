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

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between py-3 border-b border-gray-100 last:border-0 gap-4">
      <span className="text-sm text-gray-500 shrink-0">{label}</span>
      <span className="text-sm text-gray-900 text-right">{value}</span>
    </div>
  );
}

function stenosisColor(p: number) {
  if (p >= 70) return { text: "text-red-600",    bar: "bg-red-500",    bg: "bg-red-50",    border: "border-red-100" };
  if (p >= 50) return { text: "text-amber-600",  bar: "bg-amber-500",  bg: "bg-amber-50",  border: "border-amber-100" };
  return               { text: "text-emerald-600", bar: "bg-emerald-500", bg: "bg-emerald-50", border: "border-emerald-100" };
}

function StenosisBar({ label, percent }: { label: string; percent: number | null | undefined }) {
  if (percent == null) return null;
  const c = stenosisColor(percent);
  return (
    <div className="flex-1">
      <div className="flex justify-between items-baseline mb-1.5">
        <span className="text-xs text-gray-500">{label}</span>
        <span className={`text-sm font-bold ${c.text}`}>{percent}%</span>
      </div>
      <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${c.bar}`}
          style={{ width: `${Math.min(percent, 100)}%` }}
        />
      </div>
    </div>
  );
}

function AnalysisStatusBadge({ status }: { status: string }) {
  const cfg: Record<string, string> = {
    pending:   "bg-amber-50 text-amber-700 border-amber-200",
    running:   "bg-blue-50 text-blue-700 border-blue-200",
    completed: "bg-emerald-50 text-emerald-700 border-emerald-200",
    failed:    "bg-red-50 text-red-600 border-red-200",
  };
  const labels: Record<string, string> = {
    pending:   "En attente",
    running:   "En cours",
    completed: "Terminé",
    failed:    "Erreur",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-md border ${cfg[status] ?? "bg-gray-100 text-gray-600 border-gray-200"}`}>
      {status === "running" && <span className="w-1.5 h-1.5 bg-blue-500 rounded-full animate-pulse" />}
      {labels[status] ?? status}
    </span>
  );
}

function BoolChip({ label, value }: { label: string; value: boolean | null | undefined }) {
  if (value == null) return null;
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${
      value ? "bg-red-50 text-red-700 border border-red-200" : "bg-gray-100 text-gray-500 border border-gray-200"
    }`}>
      <span className={`w-1.5 h-1.5 rounded-full ${value ? "bg-red-500" : "bg-gray-400"}`} />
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
    <div className="mt-4 pt-4 border-t border-gray-100">
      <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-3">
        Dossier chirurgical
      </p>

      {/* Informations principales */}
      <div className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs mb-3">
        {a.intervention_date && (
          <div className="flex gap-1.5">
            <span className="text-gray-400 shrink-0">Date :</span>
            <span className="font-medium text-gray-700">{formatDate(a.intervention_date)}</span>
          </div>
        )}
        {technique && (
          <div className="flex gap-1.5">
            <span className="text-gray-400 shrink-0">Technique :</span>
            <span className="font-medium text-gray-700">{technique}</span>
          </div>
        )}
        {a.surgery_start_time && a.surgery_end_time && (
          <div className="flex gap-1.5">
            <span className="text-gray-400 shrink-0">Horaires :</span>
            <span className="font-medium text-gray-700">{a.surgery_start_time} → {a.surgery_end_time}</span>
          </div>
        )}
        {a.clamping_duration_minutes != null && a.clamping_duration_minutes > 0 && (
          <div className="flex gap-1.5">
            <span className="text-gray-400 shrink-0">Clampage :</span>
            <span className="font-medium text-gray-700">{a.clamping_duration_minutes} min</span>
          </div>
        )}
      </div>

      {/* Actes associés */}
      <div className="flex flex-wrap gap-1.5 mb-3">
        <BoolChip label="Shunt" value={a.shunt_used} />
        <BoolChip label="Artériographie" value={a.arteriography} />
        <BoolChip label="Réintervention" value={a.re_intervention} />
        <BoolChip label="Hématome" value={a.hematoma} />
      </div>

      {/* Complications */}
      {hasComplications && (
        <div className="mb-3">
          <p className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider mb-1.5">Complications</p>
          <div className="flex flex-wrap gap-1.5">
            <BoolChip label="Complication neurologique" value={a.neurological_complication} />
            <BoolChip label="AIT / AVC" value={a.ait_avc} />
            <BoolChip label="Complication cardiaque" value={a.cardiac_complication} />
            <BoolChip label="Complication J30" value={a.complication_at30_days} />
            {a.anomaly && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium bg-orange-50 text-orange-700 border border-orange-200">
                <span className="w-1.5 h-1.5 rounded-full bg-orange-500" />
                Anomalie{anomalyNote ? ` : ${anomalyNote}` : ""}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Commentaires */}
      {a.surgery_comments && (
        <p className="text-xs text-gray-600 italic bg-gray-50 rounded px-3 py-2">
          {a.surgery_comments}
        </p>
      )}
    </div>
  );
}

const REC_CFG: Record<string, { label: string; icon: string; cls: string }> = {
  surgery:    { label: "Chirurgie recommandée", icon: "🏥", cls: "bg-red-50 text-red-700 border-red-200" },
  medical:    { label: "Traitement médical",    icon: "💊", cls: "bg-blue-50 text-blue-700 border-blue-200" },
  monitoring: { label: "Surveillance",          icon: "👁",  cls: "bg-gray-100 text-gray-600 border-gray-200" },
};

function RecBadge({ rec }: { rec: string }) {
  const c = REC_CFG[rec] ?? { label: rec, icon: "•", cls: "bg-gray-100 text-gray-600 border-gray-200" };
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full border ${c.cls}`}>
      <span>{c.icon}</span>
      {c.label}
    </span>
  );
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function PatientDetailPage({ params }: { params: { id: string } }) {
  const [patient,  setPatient]  = useState<Patient | null>(null);
  const [analyses, setAnalyses] = useState<AnalysisResponse[]>([]);
  const [loading,  setLoading]  = useState(true);
  const [error,    setError]    = useState<string | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const load = useCallback(async () => {
    try {
      setLoading(true); setError(null);
      const [p, a] = await Promise.all([
        api.getPatient(params.id),
        api.getPatientAnalyses(params.id),
      ]);
      setPatient(p);
      setAnalyses(a.sort((x, y) => new Date(y.created_at).getTime() - new Date(x.created_at).getTime()));
    } catch {
      setError("Patient introuvable ou erreur de chargement.");
    } finally {
      setLoading(false);
    }
  }, [params.id]);

  useEffect(() => { load(); }, [load]);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="flex flex-col items-center gap-3 text-gray-400">
          <div className="w-7 h-7 border-2 border-gray-400 border-t-transparent rounded-full animate-spin" />
          <p className="text-sm">Chargement du dossier…</p>
        </div>
      </div>
    );
  }

  if (error || !patient) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center">
        <p className="text-lg font-semibold text-gray-700 mb-2">Patient introuvable</p>
        <p className="text-sm text-gray-500 mb-6">{error}</p>
        <Link href="/patients" className="text-sky-600 hover:underline text-sm">← Retour à la liste</Link>
      </div>
    );
  }

  const age  = calcAge(patient.date_of_birth);
  const init = initials(patient.first_name, patient.last_name);

  const lastCompleted = analyses.find((a) => a.status === "completed");
  const maxStenosis = lastCompleted
    ? Math.max(
        lastCompleted.right_carotid?.nascet_percent ?? 0,
        lastCompleted.left_carotid?.nascet_percent ?? 0,
      )
    : null;

  return (
    <>
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-5">

        {/* Breadcrumb */}
        <Link href="/patients" className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors">
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
          </svg>
          Liste des patients
        </Link>

        {/* ── Hero ── */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
          <div className="flex items-center gap-5 flex-wrap">
            <div className="w-14 h-14 rounded-full bg-slate-700 flex items-center justify-center text-lg font-bold text-white flex-shrink-0">
              {init}
            </div>
            <div className="flex-1 min-w-0">
              <h1 className="text-xl font-bold text-gray-900">
                {patient.first_name} {patient.last_name}
              </h1>
              <div className="flex items-center gap-3 mt-1.5 flex-wrap">
                <span className="text-sm font-mono text-gray-500">{patient.medical_record_number}</span>
                {patient.symptomatic && (
                  <span className="text-xs px-2 py-0.5 rounded border border-red-200 text-red-600 bg-red-50">
                    Symptomatique
                  </span>
                )}
              </div>
            </div>
            <button
              onClick={() => setShowUpload(true)}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
              </svg>
              Importer DICOM
            </button>
            <Link
              href={`/analysis?patient=${patient.id}`}
              className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-700 transition-colors"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M9 3H5a2 2 0 00-2 2v4m6-6h10a2 2 0 012 2v4M9 3v18m0 0h10a2 2 0 002-2V9M9 21H5a2 2 0 01-2-2V9m0 0h18" />
              </svg>
              Lancer une analyse
            </Link>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">

          {/* ── Colonne gauche ── */}
          <div className="space-y-5">

            {/* Infos personnelles */}
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
              <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-1">
                Informations personnelles
              </p>
              <InfoRow label="Date de naissance" value={
                <>{formatDate(patient.date_of_birth)}{age != null && <span className="text-gray-400 ml-1.5">({age} ans)</span>}</>
              } />
              <InfoRow label="Sexe" value={
                patient.sex === "M" ? "Homme" : patient.sex === "F" ? "Femme" : patient.sex || "—"
              } />
              <InfoRow label="N° Dossier" value={
                <span className="font-mono">{patient.medical_record_number}</span>
              } />
            </div>

            {/* Dernier résultat sténose */}
            {maxStenosis != null && (() => {
              const c = stenosisColor(maxStenosis);
              const severity = lastCompleted?.right_carotid?.nascet_percent ?? 0 >= (lastCompleted?.left_carotid?.nascet_percent ?? 0)
                ? lastCompleted?.right_carotid?.severity
                : lastCompleted?.left_carotid?.severity;
              return (
                <div className={`rounded-xl border shadow-sm p-5 ${c.bg} ${c.border}`}>
                  <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-3">
                    Dernier résultat NASCET
                  </p>
                  <div className="flex items-baseline gap-3 mb-3">
                    <span className={`text-4xl font-black ${c.text}`}>{maxStenosis}%</span>
                    {severity && (
                      <span className={`text-sm font-medium ${c.text} opacity-75`}>{severityLabel(severity)}</span>
                    )}
                  </div>
                  <div className="h-2.5 bg-white/60 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full ${c.bar}`}
                      style={{ width: `${maxStenosis}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[10px] text-gray-400 mt-1">
                    <span>0%</span><span>50%</span><span>100%</span>
                  </div>
                  {lastCompleted?.recommendation && (
                    <div className="mt-3">
                      <RecBadge rec={lastCompleted.recommendation} />
                    </div>
                  )}
                </div>
              );
            })()}

            {/* Facteurs de risque */}
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
              <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-3">
                Facteurs de risque
              </p>
              {patient.risk_factors.length === 0 ? (
                <p className="text-sm text-gray-400 italic">Aucun renseigné</p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {patient.risk_factors.map((rf: string) => (
                    <span key={rf} className="px-2.5 py-1 bg-gray-100 text-gray-600 text-xs rounded border border-gray-200">
                      {rf}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Notes */}
            {patient.notes && (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5">
                <p className="text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-2">
                  Notes cliniques
                </p>
                <p className="text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">
                  {patient.notes}
                </p>
              </div>
            )}
          </div>

          {/* ── Colonne droite : analyses ── */}
          <div className="lg:col-span-2">
            <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-gray-700">
                  Historique des analyses
                  {analyses.length > 0 && (
                    <span className="ml-2 text-xs font-normal text-gray-400">({analyses.length})</span>
                  )}
                </h2>
                <Link href={`/analysis?patient=${patient.id}`} className="text-xs text-sky-600 hover:text-sky-700 font-medium">
                  + Nouvelle analyse
                </Link>
              </div>

              {analyses.length === 0 ? (
                <div className="py-16 text-center">
                  <p className="text-sm font-medium text-gray-500">Aucune analyse disponible</p>
                  <p className="text-xs text-gray-400 mt-1">Lancez une première analyse pour voir les résultats ici</p>
                </div>
              ) : (
                <div className="divide-y divide-gray-100">
                  {analyses.map((a) => (
                    <div key={a.id} className="p-5">
                      {/* En-tête analyse */}
                      <div className="flex items-start justify-between gap-4 mb-2">
                        <div className="flex items-center gap-2.5 flex-wrap">
                          <AnalysisStatusBadge status={a.status} />
                          <span className="text-xs text-gray-400 font-mono">{a.id.slice(0, 8)}…</span>
                        </div>
                        {a.recommendation && <RecBadge rec={a.recommendation} />}
                      </div>

                      <p className="text-xs text-gray-400 mb-3">
                        Créée le {formatDateTime(a.created_at)}
                        {a.completed_at && ` · Terminée le ${formatDateTime(a.completed_at)}`}
                      </p>

                      {/* Résultats sténose */}
                      {a.status === "completed" && (a.right_carotid || a.left_carotid) && (() => {
                        const maxP = Math.max(a.right_carotid?.nascet_percent ?? 0, a.left_carotid?.nascet_percent ?? 0);
                        const c = stenosisColor(maxP);
                        return (
                          <div className={`flex gap-6 p-3 rounded-lg mb-3 border ${c.bg} ${c.border}`}>
                            <StenosisBar label="Carotide droite (NASCET)" percent={a.right_carotid?.nascet_percent} />
                            <StenosisBar label="Carotide gauche (NASCET)" percent={a.left_carotid?.nascet_percent} />
                          </div>
                        );
                      })()}

                      {/* Probabilités */}
                      {a.status === "completed" && a.success_probability != null && (
                        <div className="flex gap-5 text-xs text-gray-500 mb-3">
                          <span>Succès opératoire : <span className="font-semibold text-gray-700">{Math.round(a.success_probability * 100)}%</span></span>
                          <span>Risque complication : <span className={`font-semibold ${(a.complication_risk ?? 0) >= 0.1 ? "text-red-600" : "text-gray-700"}`}>{Math.round((a.complication_risk ?? 0) * 100)}%</span></span>
                        </div>
                      )}

                      {/* En cours */}
                      {a.status === "running" && (
                        <p className="text-xs text-blue-500 flex items-center gap-2 mb-3">
                          <span className="w-3 h-3 border border-blue-400 border-t-transparent rounded-full animate-spin" />
                          Analyse en cours…
                        </p>
                      )}

                      {/* Dossier chirurgical */}
                      <SurgicalBlock a={a} />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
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
