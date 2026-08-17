"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Suspense } from "react";
import { api, type Patient, type AnalysisResponse, type ModelVariant } from "@/services/api";

// ── Pipeline stages ───────────────────────────────────────────────────────────

const STAGES = [
  { id: 1, label: "Initialisation",      desc: "Préparation du dossier patient" },
  { id: 2, label: "Segmentation",        desc: "Modèle nnU-Net en cours…" },
  { id: 3, label: "Mesure NASCET/ECST",  desc: "Calcul des diamètres carotidiens" },
  { id: 4, label: "Analyse prédictive",  desc: "Modèle de risque clinique" },
  { id: 5, label: "Rapport LLM",         desc: "Génération du compte-rendu" },
];

function getActiveStage(elapsedMs: number): number {
  if (elapsedMs < 1200) return 1;
  if (elapsedMs < 4000) return 2;
  if (elapsedMs < 6000) return 3;
  if (elapsedMs < 7500) return 4;
  return 5;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function formatDate(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("fr-FR", {
    day: "2-digit", month: "long", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

// ── Sub-components ────────────────────────────────────────────────────────────

function StenosisGauge({ label, percent, severity }: {
  label: string;
  percent: number;
  severity: string;
}) {
  const isCritical = percent >= 70;
  const isMild = percent < 50;
  const color = isCritical ? "text-red-600" : isMild ? "text-emerald-600" : "text-amber-600";
  const barColor = isCritical ? "bg-red-500" : isMild ? "bg-emerald-500" : "bg-amber-500";

  return (
    <div className="flex-1 bg-gray-50 rounded-xl p-4 border border-gray-200">
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <div className={`text-3xl font-bold mb-1 ${color}`}>{percent}<span className="text-lg">%</span></div>
      <p className="text-xs text-gray-500 mb-3 capitalize">{severity}</p>
      <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${barColor}`}
          style={{ width: `${Math.min(percent, 100)}%` }}
        />
      </div>
      <div className="flex justify-between text-[10px] text-gray-400 mt-1">
        <span>0%</span><span>50%</span><span>100%</span>
      </div>
    </div>
  );
}

function RecommendationCard({ recommendation, rationale }: {
  recommendation: string;
  rationale: string;
}) {
  const cfg: Record<string, { bg: string; border: string; text: string; icon: string; label: string }> = {
    surgery:    { bg: "bg-red-50",     border: "border-red-200",     text: "text-red-700",     icon: "🏥", label: "Chirurgie recommandée" },
    medical:    { bg: "bg-blue-50",    border: "border-blue-200",    text: "text-blue-700",    icon: "💊", label: "Traitement médical" },
    monitoring: { bg: "bg-emerald-50", border: "border-emerald-200", text: "text-emerald-700", icon: "👁", label: "Surveillance" },
  };
  const c = cfg[recommendation] ?? cfg.monitoring;

  return (
    <div className={`rounded-xl p-5 border ${c.bg} ${c.border}`}>
      <div className="flex items-center gap-3 mb-2">
        <span className="text-2xl">{c.icon}</span>
        <span className={`text-base font-semibold ${c.text}`}>{c.label}</span>
      </div>
      {rationale && <p className="text-sm text-gray-600 leading-relaxed">{rationale}</p>}
    </div>
  );
}

// ── Séries DICOM disponibles ──────────────────────────────────────────────────
// Les chemins sont ceux du corpus monté sous /data/dataset, identique dans le conteneur
// API et dans le worker ML. Cette liste doit correspondre aux études réellement
// extraites (cf. data/README.md) — à terme, un endpoint GET /dataset/series remplacera
// cette constante.

const DICOM_SERIES = [
  {
    id: "SF103E8_20210118",
    label: "CHU Nice — SF103E8 (2021-01-18)",
    path: "/data/dataset/scan/SF103E8_10.241.3.232_20210118173228207_CT_SR",
    desc: "CT angioscanner carotidien",
  },
];

// ── Modèles de segmentation ───────────────────────────────────────────────────

const MODEL_OPTIONS = [
  {
    id: "base" as const,
    label: "TotalSegmentator (base)",
    desc: "Modèle générique, non spécialisé sur les carotides",
    available: true,
  },
  {
    id: "finetuned" as const,
    label: "TotalSegmentator finetuné CHU Nice",
    desc: "Spécialisé sur le corpus du CHU — poids pas encore produits",
    available: false,
  },
  {
    id: "compare" as const,
    label: "Comparer les deux",
    desc: "Lance les deux modèles sur la même série et affiche l'écart NASCET",
    available: true,
  },
];

type ModelChoice = (typeof MODEL_OPTIONS)[number]["id"];

// ── Patient picker ────────────────────────────────────────────────────────────

function PatientPicker({ onSelect }: { onSelect: (p: Patient) => void }) {
  const [query, setQuery]       = useState("");
  const [results, setResults]   = useState<Patient[]>([]);
  const [loading, setLoading]   = useState(false);
  const [open, setOpen]         = useState(false);
  const debounceRef             = useRef<ReturnType<typeof setTimeout> | null>(null);

  function search(q: string) {
    setQuery(q);
    setOpen(true);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setLoading(true);
      try {
        const data = await api.getPatients(q || undefined, 0, 10);
        setResults(data);
      } catch { setResults([]); }
      finally { setLoading(false); }
    }, 300);
  }

  // Charger la liste initiale au montage
  useEffect(() => {
    api.getPatients(undefined, 0, 10).then(setResults).catch(() => {});
  }, []);

  return (
    <div className="relative">
      <div className="relative">
        <svg className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 15.803 7.5 7.5 0 0015.803 15.803z" />
        </svg>
        <input
          type="text"
          value={query}
          onChange={(e) => search(e.target.value)}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 150)}
          placeholder="Rechercher un patient par nom ou n° dossier…"
          className="w-full pl-9 pr-4 py-2.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent"
        />
        {loading && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
        )}
      </div>

      {open && results.length > 0 && (
        <div className="absolute z-20 mt-1 w-full bg-white border border-gray-200 rounded-lg shadow-lg overflow-hidden max-h-64 overflow-y-auto">
          {results.map((p) => (
            <button
              key={p.id}
              onMouseDown={() => { onSelect(p); setQuery(""); setOpen(false); }}
              className="w-full flex items-center justify-between px-4 py-2.5 hover:bg-sky-50 text-left transition-colors"
            >
              <div>
                <p className="text-sm font-medium text-gray-900">{p.first_name} {p.last_name}</p>
                <p className="text-xs font-mono text-gray-400">{p.medical_record_number}</p>
              </div>
              {p.symptomatic && (
                <span className="text-[10px] px-1.5 py-0.5 bg-red-100 text-red-600 rounded font-medium">Symptomatique</span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Main page ─────────────────────────────────────────────────────────────────

function AnalysisContent() {
  const searchParams = useSearchParams();
  const urlPatientId = searchParams.get("patient");

  const [patient,  setPatient]  = useState<Patient | null>(null);
  // Pluriel: le mode « comparer » lance DEUX analyses sur la même série.
  const [analyses, setAnalyses] = useState<AnalysisResponse[]>([]);
  const [phase, setPhase] = useState<"idle" | "launching" | "polling" | "done" | "error">("idle");
  const [error, setError] = useState<string | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [selectedSerie, setSelectedSerie] = useState(DICOM_SERIES[0].path);
  const [selectedModel, setSelectedModel] = useState<ModelChoice>("base");

  // Vue simple = 1 analyse, vue comparée = 2. On identifie chaque colonne par
  // model_variant, jamais par l'ordre du tableau: les deux POST partent presque
  // simultanément et le polling se fait ensuite par identifiant.
  const analysis = analyses.length === 1 ? analyses[0] : null;
  const baseAnalysis = analyses.find((a) => a.model_variant === "base") ?? null;
  const tunedAnalysis = analyses.find((a) => a.model_variant === "finetuned") ?? null;
  const isComparison = analyses.length === 2;

  const pollRef    = useRef<ReturnType<typeof setInterval> | null>(null);
  const timerRef   = useRef<ReturnType<typeof setInterval> | null>(null);
  const startedAt  = useRef<number>(0);

  // Charger le patient depuis l'URL si présent
  useEffect(() => {
    if (!urlPatientId) return;
    api.getPatient(urlPatientId).then(setPatient).catch(() => {});
  }, [urlPatientId]);

  const patientId = patient?.id ?? null;

  const stopAll = useCallback(() => {
    if (pollRef.current)  { clearInterval(pollRef.current);  pollRef.current  = null; }
    if (timerRef.current) { clearInterval(timerRef.current); timerRef.current = null; }
  }, []);

  useEffect(() => () => stopAll(), [stopAll]);

  const startPolling = useCallback((analysisIds: string[]) => {
    startedAt.current = Date.now();

    timerRef.current = setInterval(() => {
      setElapsed(Date.now() - startedAt.current);
    }, 200);

    pollRef.current = setInterval(async () => {
      try {
        // Un seul intervalle interroge toutes les analyses en cours ; on ne s'arrête
        // que lorsque TOUTES sont terminées.
        const results = await Promise.all(analysisIds.map((id) => api.getAnalysis(id)));
        setAnalyses(results);

        const allSettled = results.every(
          (a) => a.status === "completed" || a.status === "failed",
        );
        if (allSettled) {
          stopAll();
          const anyFailed = results.some((a) => a.status === "failed");
          setPhase(anyFailed ? "error" : "done");
          if (anyFailed) setError("Analyse échouée. Veuillez réessayer.");
        }
      } catch { /* garde silencieuse */ }
    }, 2000);
  }, [stopAll]);

  const handleLaunch = useCallback(async () => {
    if (!patientId || !selectedSerie) return;
    try {
      setPhase("launching");
      setError(null);
      setElapsed(0);

      // « Comparer » n'est pas une variante de modèle: c'est deux analyses sur la
      // même série, une par modèle.
      const variants: ModelVariant[] =
        selectedModel === "compare" ? ["base", "finetuned"] : [selectedModel];

      const launched = await Promise.all(
        variants.map((v) => api.requestAnalysis(patientId, selectedSerie, v)),
      );
      setAnalyses(launched);
      setPhase("polling");
      startPolling(launched.map((a) => a.id));
    } catch (e) {
      setPhase("error");
      setError(e instanceof Error ? e.message : "Erreur lors du lancement.");
    }
    // selectedSerie et selectedModel DOIVENT figurer ici: sans eux le callback capture
    // la valeur du rendu où patientId a changé pour la dernière fois, et un changement
    // de série ou de modèle après la sélection du patient serait ignoré.
  }, [patientId, selectedSerie, selectedModel, startPolling]);

  // ── Render ────────────────────────────────────────────────────────────────

  const isRunning = phase === "launching" || phase === "polling";
  const activeStage = phase === "polling" ? getActiveStage(elapsed) : phase === "done" ? 5 : 0;

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">

        {/* Breadcrumb */}
        {patient ? (
          <Link href={`/patients/${patient.id}`} className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
            {patient.first_name} {patient.last_name}
          </Link>
        ) : (
          <Link href="/patients" className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
            Liste des patients
          </Link>
        )}

        <h1 className="text-2xl font-bold text-gray-900">Analyse carotidienne</h1>

        {/* ── Carte patient + lancement ── */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-5">
          {/* Sélection / Info patient */}
          <div>
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Patient</p>

            {/* Picker — visible seulement si pas encore de patient ET phase idle */}
            {!patient && phase === "idle" && (
              <PatientPicker onSelect={(p) => setPatient(p)} />
            )}

            {/* Patient chargé */}
            {patient && (
              <div className="flex items-center justify-between flex-wrap gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-full bg-slate-700 flex items-center justify-center text-sm font-bold text-white shrink-0">
                    {patient.first_name[0]}{patient.last_name[0]}
                  </div>
                  <div>
                    <p className="text-base font-bold text-gray-900">{patient.first_name} {patient.last_name}</p>
                    <p className="text-xs font-mono text-gray-400">{patient.medical_record_number}</p>
                  </div>
                </div>
                {/* Changer de patient — seulement si idle */}
                {phase === "idle" && (
                  <button
                    onClick={() => setPatient(null)}
                    className="text-xs text-gray-400 hover:text-gray-600 underline"
                  >
                    Changer
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Statut lancement */}
          {phase === "launching" && (
            <div className="flex items-center gap-2 text-sm text-sky-600">
              <span className="w-4 h-4 border-2 border-sky-500 border-t-transparent rounded-full animate-spin" />
              Initialisation…
            </div>
          )}

          {phase === "done" && (
            <span className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
              </svg>
              Analyse terminée
            </span>
          )}

          {/* Sélecteur de série DICOM — visible seulement à l'état idle */}
          {phase === "idle" && (
            <div className="border-t border-gray-100 pt-5">
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">
                Série DICOM à analyser
              </p>
              <div className="space-y-2">
                {DICOM_SERIES.map((serie) => (
                  <label
                    key={serie.id}
                    className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                      selectedSerie === serie.path
                        ? "border-sky-400 bg-sky-50"
                        : "border-gray-200 hover:border-gray-300 hover:bg-gray-50"
                    }`}
                  >
                    <input
                      type="radio"
                      name="dicom_serie"
                      value={serie.path}
                      checked={selectedSerie === serie.path}
                      onChange={() => setSelectedSerie(serie.path)}
                      className="mt-0.5 accent-sky-600"
                    />
                    <div>
                      <p className={`text-sm font-medium ${selectedSerie === serie.path ? "text-sky-700" : "text-gray-800"}`}>
                        {serie.label}
                      </p>
                      <p className="text-xs text-gray-500 mt-0.5">{serie.desc}</p>
                      <p className="text-xs font-mono text-gray-400 mt-0.5">{serie.path}</p>
                    </div>
                  </label>
                ))}
              </div>

              {/* Sélecteur de modèle */}
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mt-6 mb-3">
                Modèle de segmentation
              </p>
              <div className="space-y-2">
                {MODEL_OPTIONS.map((m) => (
                  <label
                    key={m.id}
                    className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors ${
                      selectedModel === m.id
                        ? "border-sky-400 bg-sky-50"
                        : "border-gray-200 hover:border-gray-300 hover:bg-gray-50"
                    }`}
                  >
                    <input
                      type="radio"
                      name="ml_model"
                      value={m.id}
                      checked={selectedModel === m.id}
                      onChange={() => setSelectedModel(m.id)}
                      className="mt-0.5 accent-sky-600"
                    />
                    <div>
                      <p className={`text-sm font-medium flex items-center gap-2 ${selectedModel === m.id ? "text-sky-700" : "text-gray-800"}`}>
                        {m.label}
                        {!m.available && (
                          <span className="text-[10px] px-1.5 py-0.5 bg-amber-100 text-amber-700 rounded font-medium">
                            à venir
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-gray-500 mt-0.5">{m.desc}</p>
                    </div>
                  </label>
                ))}
              </div>

              <button
                onClick={handleLaunch}
                disabled={!patientId}
                className="mt-4 inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.347a1.125 1.125 0 010 1.972l-11.54 6.347a1.125 1.125 0 01-1.667-.986V5.653z" />
                </svg>
                Lancer l&apos;analyse
              </button>
            </div>
          )}
        </div>

        {/* ── Pipeline visuel ── */}
        {(isRunning || phase === "done") && (
          <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-6">
              Pipeline d&apos;analyse
            </p>

            {/* Étapes */}
            <div className="relative">
              {/* Ligne de connexion */}
              <div className="absolute top-5 left-5 right-5 h-0.5 bg-gray-200 z-0" />
              <div
                className="absolute top-5 left-5 h-0.5 bg-sky-500 z-0 transition-all duration-500"
                style={{ width: `calc(${Math.min((activeStage - 1) / (STAGES.length - 1), 1) * 100}% - 0px)` }}
              />

              <div className="relative z-10 flex justify-between">
                {STAGES.map((stage) => {
                  const isDone   = phase === "done" || stage.id < activeStage;
                  const isActive = stage.id === activeStage && phase === "polling";

                  return (
                    <div key={stage.id} className="flex flex-col items-center gap-2" style={{ width: "18%" }}>
                      <div className={`w-10 h-10 rounded-full flex items-center justify-center border-2 transition-all duration-300 ${
                        isDone
                          ? "bg-sky-500 border-sky-500 text-white"
                          : isActive
                          ? "bg-white border-sky-500 text-sky-500"
                          : "bg-white border-gray-300 text-gray-400"
                      }`}>
                        {isDone ? (
                          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                          </svg>
                        ) : isActive ? (
                          <span className="w-3 h-3 rounded-full bg-sky-500 animate-pulse" />
                        ) : (
                          <span className="text-xs font-bold">{stage.id}</span>
                        )}
                      </div>
                      <p className={`text-xs font-medium text-center leading-tight ${
                        isDone ? "text-sky-600" : isActive ? "text-sky-500" : "text-gray-400"
                      }`}>
                        {stage.label}
                      </p>
                      {isActive && (
                        <p className="text-[10px] text-gray-400 text-center leading-tight">{stage.desc}</p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Timer */}
            {phase === "polling" && (
              <div className="mt-6 pt-4 border-t border-gray-100 flex items-center justify-between text-xs text-gray-400">
                <span className="flex items-center gap-1.5">
                  <span className="w-2 h-2 bg-sky-400 rounded-full animate-pulse" />
                  Analyse en cours…
                </span>
                <span className="font-mono">{(elapsed / 1000).toFixed(1)}s</span>
              </div>
            )}

            {phase === "done" && analysis?.completed_at && (
              <div className="mt-6 pt-4 border-t border-gray-100 text-xs text-gray-400">
                Terminée le {formatDate(analysis.completed_at)}
              </div>
            )}
          </div>
        )}

        {/* ── Erreur ── */}
        {phase === "error" && error && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-5 flex items-start gap-3">
            <svg className="w-5 h-5 text-red-500 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
            </svg>
            <div>
              <p className="text-sm font-medium text-red-700">{error}</p>
              <button
                onClick={() => { setPhase("idle"); setError(null); setAnalyses([]); }}
                className="text-xs text-red-600 hover:text-red-800 underline mt-1"
              >
                Réessayer
              </button>
            </div>
          </div>
        )}

        {/* ── Résultats comparés (base vs finetuné) ── */}
        {phase === "done" && isComparison && baseAnalysis && tunedAnalysis && (
          <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-5">
            <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
              Comparaison des modèles — NASCET
            </p>

            {(["right", "left"] as const).map((side) => {
              const b = side === "right" ? baseAnalysis.right_carotid : baseAnalysis.left_carotid;
              const t = side === "right" ? tunedAnalysis.right_carotid : tunedAnalysis.left_carotid;
              if (!b || !t) return null;
              const delta = t.nascet_percent - b.nascet_percent;

              return (
                <div key={side}>
                  <p className="text-sm font-medium text-gray-700 mb-2">
                    Carotide {side === "right" ? "droite" : "gauche"}
                  </p>
                  <div className="flex gap-4 items-start">
                    <StenosisGauge label="Base" percent={b.nascet_percent} severity={b.severity} />
                    <StenosisGauge label="Finetuné" percent={t.nascet_percent} severity={t.severity} />
                  </div>
                  <p className="text-xs text-gray-500 mt-2">
                    Écart finetuné − base :{" "}
                    <span className={`font-mono font-semibold ${
                      delta > 0 ? "text-red-600" : delta < 0 ? "text-emerald-600" : "text-gray-500"
                    }`}>
                      {delta > 0 ? "+" : ""}{delta} pts
                    </span>
                    {b.severity !== t.severity && (
                      <span className="ml-2 text-amber-700">
                        · gradation différente ({b.severity} → {t.severity})
                      </span>
                    )}
                  </p>
                </div>
              );
            })}

            <p className="text-xs text-gray-400 border-t border-gray-100 pt-4">
              Les deux analyses portent sur la même série DICOM. Résultats simulés tant que
              <span className="font-mono"> MockAnalysisEngine </span> est branché et que les
              poids finetunés ne sont pas produits.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => { setPhase("idle"); setAnalyses([]); setElapsed(0); }}
                className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Nouvelle analyse
              </button>
              {patient && (
                <Link
                  href={`/patients/${patient.id}`}
                  className="px-4 py-2 text-sm font-medium text-sky-600 border border-sky-200 rounded-lg hover:bg-sky-50 transition-colors"
                >
                  Retour au dossier patient
                </Link>
              )}
            </div>
          </div>
        )}

        {/* ── Résultats (analyse simple) ── */}
        {phase === "done" && analysis && (
          <div className="space-y-5">

            {/* Jauges de sténose */}
            {(analysis.right_carotid || analysis.left_carotid) && (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-4">
                  Mesures de sténose (NASCET)
                </p>
                <div className="flex gap-4">
                  {analysis.right_carotid && (
                    <StenosisGauge
                      label="Carotide droite"
                      percent={analysis.right_carotid.nascet_percent}
                      severity={analysis.right_carotid.severity}
                    />
                  )}
                  {analysis.left_carotid && (
                    <StenosisGauge
                      label="Carotide gauche"
                      percent={analysis.left_carotid.nascet_percent}
                      severity={analysis.left_carotid.severity}
                    />
                  )}
                </div>
              </div>
            )}

            {/* Probabilités */}
            {analysis.success_probability != null && (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-4">
                  Indicateurs pronostiques
                </p>
                <div className="grid grid-cols-2 gap-4">
                  <div className="text-center p-4 bg-emerald-50 rounded-lg border border-emerald-200">
                    <p className="text-3xl font-bold text-emerald-700">
                      {Math.round(analysis.success_probability * 100)}%
                    </p>
                    <p className="text-xs text-emerald-600 mt-1">Probabilité de succès opératoire</p>
                  </div>
                  <div className={`text-center p-4 rounded-lg border ${
                    (analysis.complication_risk ?? 0) >= 0.1
                      ? "bg-red-50 border-red-200"
                      : "bg-gray-50 border-gray-200"
                  }`}>
                    <p className={`text-3xl font-bold ${
                      (analysis.complication_risk ?? 0) >= 0.1 ? "text-red-700" : "text-gray-700"
                    }`}>
                      {Math.round((analysis.complication_risk ?? 0) * 100)}%
                    </p>
                    <p className={`text-xs mt-1 ${
                      (analysis.complication_risk ?? 0) >= 0.1 ? "text-red-600" : "text-gray-500"
                    }`}>Risque de complication</p>
                  </div>
                </div>
              </div>
            )}

            {/* Recommandation */}
            {analysis.recommendation && (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-4">
                  Recommandation clinique
                </p>
                <RecommendationCard
                  recommendation={analysis.recommendation}
                  rationale={analysis.recommendation_rationale}
                />
              </div>
            )}

            {/* Rapport LLM */}
            {analysis.llm_report && (
              <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <p className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-4">
                  Compte-rendu
                </p>
                <div className="prose prose-sm max-w-none text-gray-700 whitespace-pre-wrap">
                  {analysis.llm_report}
                </div>
              </div>
            )}

            {/* Actions */}
            <div className="flex gap-3 pt-2">
              <button
                onClick={() => { setPhase("idle"); setAnalyses([]); setElapsed(0); }}
                className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Nouvelle analyse
              </button>
              {patient && (
                <Link
                  href={`/patients/${patient.id}`}
                  className="px-4 py-2 text-sm font-medium text-sky-600 border border-sky-200 rounded-lg hover:bg-sky-50 transition-colors"
                >
                  Retour au dossier patient
                </Link>
              )}
            </div>
          </div>
        )}

      </div>
    </div>
  );
}

export default function AnalysisPage() {
  return (
    <Suspense fallback={
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="w-6 h-6 border-2 border-sky-500 border-t-transparent rounded-full animate-spin" />
      </div>
    }>
      <AnalysisContent />
    </Suspense>
  );
}
