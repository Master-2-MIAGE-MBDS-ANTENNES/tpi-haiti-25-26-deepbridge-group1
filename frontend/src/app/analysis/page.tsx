"use client";

import { useEffect, useState, useCallback, useRef } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Suspense } from "react";
import {
  api, fetchArtifact,
  type Patient, type AnalysisResponse, type ModelVariant,
  type Artifact, type DatasetSeries,
} from "@/services/api";
import { Card, Badge, ErrorState } from "@/components/ui";
import { severityLabel } from "@/lib/labels";

// ── Avancement ────────────────────────────────────────────────────────────────
//
// L'API ne rend qu'un `status`. Elle ne dit PAS quelle étape du worker tourne.
// L'ancienne version simulait les cinq étapes sur des seuils en millisecondes
// (1200/4000/6000/7500) calibrés sur le moteur de démonstration, qui répond en
// 8 s : sur une vraie inférence, qui se compte en minutes, la barre affichait
// « Rapport LLM » pendant que la segmentation démarrait. On n'affiche donc que
// ce que le serveur rapporte réellement.

const PHASES = [
  { id: 1, label: "En file d'attente", desc: "Analyse enregistrée, worker non démarré" },
  { id: 2, label: "Traitement",        desc: "Le worker travaille — étape non détaillée par l'API" },
  { id: 3, label: "Terminée",          desc: "Résultats disponibles" },
];

/** Étapes réellement exécutées par le worker. Purement descriptif : aucune n'est
 *  observable individuellement depuis le frontend. */
const WORKER_STEPS = [
  "Repérage du cou et recadrage du volume",
  "Segmentation des carotides",
  "Mesure des diamètres, NASCET et ECST",
  "Contrôle de recevabilité de la mesure",
  "Rédaction du compte-rendu",
];

function phaseFromStatus(status: string | undefined): number {
  switch ((status ?? "").toLowerCase()) {
    case "completed": case "succeeded": case "done":     return 3;
    case "processing": case "running": case "in_progress": return 2;
    case "pending": case "queued": case "created":       return 1;
    default:                                              return 1;
  }
}

function formatElapsed(ms: number): string {
  const s = Math.floor(ms / 1000);
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

// ── Avertissements ────────────────────────────────────────────────────────────
//
// La chaîne de mesure émet des réserves du type « Côté left : masque INTERROMPU… ».
// Elles doivent apparaître AVEC le chiffre qu'elles invalident, pas dans un repli.

function warningsForSide(warnings: string[] | undefined, side: "right" | "left"): string[] {
  if (!warnings) return [];
  const mots = side === "right" ? ["right", "droit"] : ["left", "gauche"];
  return warnings.filter((w) => {
    const m = /c[oô]t[ée]\s+(\w+)/i.exec(w);
    return m ? mots.some((x) => m[1].toLowerCase().startsWith(x)) : false;
  });
}

/** Réserves qui ne visent aucun côté en particulier. */
function generalWarnings(warnings: string[] | undefined): string[] {
  if (!warnings) return [];
  return warnings.filter(
    (w) => warningsForSide([w], "right").length === 0 && warningsForSide([w], "left").length === 0,
  );
}

// ── Helpers ───────────────────────────────────────────────────────────────────

/** Le motif réel d'un échec, tel que l'API le renvoie, plutôt qu'un message générique.
 *
 *  « Analyse échouée, veuillez réessayer » était faux dans le cas le plus fréquent : un
 *  côté non mesurable ou un bornage cervical impossible redonnent le même résultat au
 *  deuxième essai. Le motif vient de `Fail(ex.Message)` côté .NET et traverse déjà tout
 *  le contrat ; il ne restait qu'à le lire. Le repli générique reste là pour le jour où
 *  une analyse échoue sans que personne n'ait écrit pourquoi. */
function failureMessage(failed: AnalysisResponse[]): string {
  const motifs = Array.from(
    new Set(failed.map((a) => a.error_message?.trim()).filter((m): m is string => !!m)),
  );
  if (motifs.length === 0) return "Analyse échouée, sans motif renvoyé par le serveur.";
  if (motifs.length === 1) return `Analyse échouée : ${motifs[0]}`;
  return `Analyses échouées :\n${motifs.map((m) => `\u2022 ${m}`).join("\n")}`;
}

function formatDate(iso: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("fr-FR", {
    day: "2-digit", month: "long", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

// ── Sub-components ────────────────────────────────────────────────────────────

function StenosisGauge({ label, percent, severity, reasons = [] }: {
  label: string;
  /** `null` = le côté n'a PAS été mesuré. On l'affiche, on ne le fait pas disparaître. */
  percent: number | null;
  severity: string;
  reasons?: string[];
}) {
  // Un côté non mesuré doit se voir. L'ancienne version le retirait du DOM, ce qui
  // le rendait indiscernable d'un côté sain — c'est l'erreur de lecture la plus
  // coûteuse que cet écran puisse provoquer.
  if (percent == null) {
    return (
      <div className="flex-1 bg-slate-700/30 rounded-xl p-4 border border-dashed border-slate-600">
        <p className="text-xs text-slate-500 mb-1">{label}</p>
        <div className="text-lg font-semibold text-slate-400 mb-1">Non mesurée</div>
        <p className="text-xs text-slate-500 leading-snug">
          {reasons.length > 0
            ? reasons.join(" ")
            : "La chaîne de mesure n'a pas produit de valeur pour ce côté. Ne pas interpréter comme une absence de sténose."}
        </p>
      </div>
    );
  }

  const isCritical = percent >= 70;
  const color = isCritical ? "text-red-400" : "text-white";
  const barColor = isCritical ? "bg-red-500" : "bg-sky-500";

  return (
    <div className="flex-1 bg-slate-700/30 rounded-xl p-4 border border-slate-600">
      <p className="text-xs text-slate-500 mb-1">{label}</p>
      <div className={`text-3xl font-bold mb-1 ${color}`}>{percent}<span className="text-lg">%</span></div>
      <p className="text-xs text-slate-400 mb-3">{severityLabel(severity)}</p>
      <div className="h-2 bg-slate-700 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-700 ${barColor}`}
          style={{ width: `${Math.min(percent, 100)}%` }}
        />
      </div>
      <div className="flex justify-between text-[10px] text-slate-600 mt-1">
        <span>0%</span><span>50%</span><span>100%</span>
      </div>
      {reasons.length > 0 && (
        <p className="mt-3 pt-3 border-t border-slate-600 text-xs text-slate-400 leading-snug">
          {reasons.join(" ")}
        </p>
      )}
    </div>
  );
}

// ── Réserves ──────────────────────────────────────────────────────────────────

function WarningsPanel({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null;
  return (
    <div className="bg-slate-700/30 border border-slate-600 rounded-xl p-5">
      <p className="text-sm font-semibold text-slate-300 mb-2">
        {warnings.length === 1
          ? "Réserve sur cette analyse"
          : `${warnings.length} réserves sur cette analyse`}
      </p>
      <ul className="space-y-1.5">
        {warnings.map((w, i) => (
          <li key={i} className="text-sm text-slate-400 leading-relaxed flex gap-2">
            <span aria-hidden className="shrink-0">•</span>
            <span>{w}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

// ── Sorties de l'analyse ──────────────────────────────────────────────────────

const KIND_LABEL: Record<string, string> = {
  preview: "Aperçu", dicom_seg: "Segmentation DICOM", mask: "Masque",
  profile: "Profil de diamètres", report: "Compte-rendu",
};

function humanBytes(n: number): string {
  return n < 1024 * 1024 ? `${Math.round(n / 1024)} Ko` : `${(n / 1048576).toFixed(1)} Mo`;
}

/** Les sorties d'une analyse, servies depuis des objets locaux et non depuis l'API.
 *
 *  Toutes ces routes sont authentifiées — le corpus n'est pas anonymisé — et le navigateur
 *  n'attache pas le jeton aux requêtes qu'il déclenche seul. Un `<img src>` pointant vers
 *  l'API recevait donc 401 et affichait une vignette cassée, sans rien dire de la cause ;
 *  les liens de téléchargement et le compte-rendu tombaient sur le même refus. Chaque
 *  artefact est téléchargé par `fetchArtifact`, qui porte le jeton, puis exposé par une URL
 *  d'objet. */
function ArtifactsPanel({ artifacts, analysisId }: { artifacts: Artifact[]; analysisId: string }) {
  const previews = artifacts.filter((a) => a.kind === "preview");
  const report   = artifacts.find((a) => a.name === "report.html");
  const autres   = artifacts.filter((a) => a.kind !== "preview" && a !== report);

  const [vignettes, setVignettes] = useState<Record<string, string>>({});
  const [echecs, setEchecs] = useState<Record<string, string>>({});
  const [enCours, setEnCours] = useState<string | null>(null);

  // Les URL d'objet sont RÉVOQUÉES au démontage : sans cela, chaque passage sur une analyse
  // laisserait quelques mégaoctets d'images retenus par l'onglet.
  useEffect(() => {
    let vivant = true;
    const creees: string[] = [];

    Promise.all(previews.map(async (a) => {
      try {
        const url = URL.createObjectURL(await fetchArtifact(a.url));
        creees.push(url);
        if (vivant) setVignettes((v) => ({ ...v, [a.name]: url }));
      } catch (e) {
        if (vivant) setEchecs((f) => ({ ...f, [a.name]: (e as Error).message }));
      }
    }));

    return () => {
      vivant = false;
      creees.forEach(URL.revokeObjectURL);
    };
    // Les aperçus changent quand l'analyse change ; leurs noms suffisent à le détecter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [previews.map((a) => a.url).join("|")]);

  /** Télécharge avec le jeton, puis remet le fichier au navigateur sous son vrai nom. */
  const telecharger = useCallback(async (a: Artifact) => {
    setEnCours(a.name);
    setEchecs((f) => ({ ...f, [a.name]: "" }));
    try {
      const url = URL.createObjectURL(await fetchArtifact(a.url));
      const lien = document.createElement("a");
      lien.href = url;
      lien.download = a.name;
      lien.click();
      // Révoquée après coup : révoquer tout de suite annulerait le téléchargement en cours.
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      setEchecs((f) => ({ ...f, [a.name]: (e as Error).message }));
    } finally {
      setEnCours(null);
    }
  }, []);

  const styleBouton = "px-3 py-1.5 text-xs border rounded-lg transition-colors disabled:opacity-50 disabled:cursor-wait";

  return (
    <Card title="Sorties de l'analyse">
      {previews.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4">
          {previews.map((a) => (
            <div key={a.name}
                 className="rounded-lg border border-slate-700 overflow-hidden">
              {vignettes[a.name] ? (
                <a href={vignettes[a.name]} target="_blank" rel="noreferrer"
                   className="block hover:opacity-90 transition-opacity">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={vignettes[a.name]} alt={a.name}
                       className="w-full h-36 object-cover bg-black" />
                </a>
              ) : (
                <div className="w-full h-36 bg-slate-900 flex items-center justify-center px-3">
                  {echecs[a.name] ? (
                    <p className="text-[11px] text-amber-400 text-center leading-snug">
                      {echecs[a.name]}
                    </p>
                  ) : (
                    <span className="w-5 h-5 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
                  )}
                </div>
              )}
              <p className="text-xs text-slate-500 px-2 py-1.5 truncate">{a.name}</p>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {report && (
          <button onClick={() => telecharger(report)} disabled={enCours === report.name}
                  className={`${styleBouton} font-medium text-sky-300 border-sky-500/40 hover:bg-sky-600/20`}>
            {enCours === report.name ? "Téléchargement…" : "Ouvrir le compte-rendu complet"}
          </button>
        )}
        <Link href={`/viewer?analysis=${encodeURIComponent(analysisId)}`}
              className="px-3 py-1.5 text-xs font-medium text-sky-300 border border-sky-500/40 rounded-lg hover:bg-sky-600/20 transition-colors">
          Ouvrir dans le viewer
        </Link>
        {autres.map((a) => (
          <button key={a.name} onClick={() => telecharger(a)} disabled={enCours === a.name}
                  className={`${styleBouton} text-slate-300 border-slate-600 hover:bg-slate-700`}>
            {KIND_LABEL[a.kind] ?? a.kind} · {a.name}{" "}
            <span className="text-slate-500">
              ({enCours === a.name ? "en cours…" : humanBytes(a.bytes)})
            </span>
          </button>
        ))}
      </div>

      {Object.entries(echecs).filter(([n, m]) => m && !previews.some((p) => p.name === n))
        .map(([n, m]) => (
          <p key={n} className="mt-2 text-xs text-amber-400">{n} : {m}</p>
        ))}
    </Card>
  );
}

function renderInline(text: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**"))
      return <strong key={i} className="text-white font-semibold">{part.slice(2, -2)}</strong>;
    if (part.startsWith("_") && part.endsWith("_"))
      return <em key={i} className="text-slate-400 not-italic">{part.slice(1, -1)}</em>;
    return part;
  });
}

function MarkdownReport({ text }: { text: string }) {
  const nodes: React.ReactNode[] = [];
  let listItems: string[] = [];
  let key = 0;

  const flushList = () => {
    if (listItems.length === 0) return;
    nodes.push(
      <ul key={key++} className="list-disc list-inside space-y-1 text-slate-300 text-sm">
        {listItems.map((item, i) => <li key={i}>{renderInline(item)}</li>)}
      </ul>,
    );
    listItems = [];
  };

  for (const line of text.split("\n")) {
    if (line.startsWith("## ")) {
      flushList();
      nodes.push(<h2 key={key++} className="text-base font-bold text-white mt-1">{line.slice(3)}</h2>);
    } else if (line.startsWith("### ")) {
      flushList();
      nodes.push(<h3 key={key++} className="text-sm font-semibold text-sky-300">{line.slice(4)}</h3>);
    } else if (line.startsWith("- ")) {
      listItems.push(line.slice(2));
    } else if (line.trim() === "") {
      flushList();
    } else {
      flushList();
      nodes.push(<p key={key++} className="text-sm text-slate-300 leading-relaxed">{renderInline(line)}</p>);
    }
  }
  flushList();

  return <div className="space-y-2">{nodes}</div>;
}

function RecommendationCard({ recommendation, rationale }: {
  recommendation: string;
  rationale: string;
}) {
  const cfg: Record<string, { border: string; text: string; label: string }> = {
    surgery:    { border: "border-red-500/40",     text: "text-red-300",    label: "Chirurgie recommandée" },
    medical:    { border: "border-sky-500/40",     text: "text-sky-300",    label: "Traitement médical" },
    monitoring: { border: "border-slate-600",      text: "text-slate-300",  label: "Surveillance" },
  };
  const c = cfg[recommendation] ?? cfg.monitoring;

  return (
    <div className={`rounded-xl p-5 border bg-slate-700/30 ${c.border}`}>
      <span className={`text-sm font-semibold ${c.text}`}>{c.label}</span>
      {rationale && <p className="text-sm text-slate-400 leading-relaxed mt-2">{rationale}</p>}
    </div>
  );
}

// ── Séries DICOM disponibles ──────────────────────────────────────────────────
// LISTE DE REPLI. Elle n'est utilisée que si `GET /dataset/series` ne répond pas —
// ce qui est le cas du backend .NET actuel. Les chemins sont ceux du corpus monté
// sous /data/dataset, identique dans le conteneur API et dans le worker ML, et
// doivent correspondre aux études réellement extraites (cf. data/README.md).

const DICOM_SERIES: DatasetSeries[] = [
  {
    id: "20121121_TSA",
    label: "CHU Nice — TSA, examen du 21/11/2012",
    path: "/data/dataset/scan/SF103E8_10.241.3.232_20210118173900817_CT/1.2.840.113619.2.55.3.2148147470.648.1353479279.648",
    desc: "1230 coupes · angioscanner des troncs supra-aortiques",
  },
  {
    id: "20120611_TSA",
    label: "CHU Nice — TSA, examen du 11/06/2012",
    path: "/data/dataset/scan/SF103E8_10.241.3.232_20210118174910223_CT/1.2.840.113619.2.55.3.2148147470.608.1339393128.209",
    desc: "1355 coupes · angioscanner des troncs supra-aortiques",
  },
  {
    id: "20140303_TSA",
    label: "CHU Nice — TSA, examen du 03/03/2014",
    path: "/data/dataset/scan/SF103E8_10.241.3.232_20210119102756152_CT/1.2.840.113619.2.55.3.2148147470.111.1393848216.861",
    desc: "1059 coupes · angioscanner des troncs supra-aortiques",
  },
  {
    id: "20170927_TSAO",
    label: "CHU Nice — TSAO, examen du 27/09/2017",
    path: "/data/dataset/scan/SF103E8_10.241.3.232_20210118173228207_CT_SR/1.2.840.113619.2.359.3.1695209168.411.1506489095.530",
    desc: "558 coupes · angioscanner des troncs supra-aortiques",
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
          className="w-full pl-9 pr-4 py-2.5 border border-slate-600 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent bg-slate-700 text-slate-200 placeholder-slate-500"
        />
        {loading && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
        )}
      </div>

      {open && results.length > 0 && (
        <div className="absolute z-20 mt-1 w-full bg-slate-800 border border-slate-600 rounded-lg shadow-2xl overflow-hidden max-h-64 overflow-y-auto">
          {results.map((p) => (
            <button
              key={p.id}
              onMouseDown={() => { onSelect(p); setQuery(""); setOpen(false); }}
              className="w-full flex items-center justify-between px-4 py-2.5 hover:bg-sky-600/20 text-left transition-colors border-b border-slate-700/50 last:border-0"
            >
              <div>
                <p className="text-sm font-medium text-slate-200">{p.first_name} {p.last_name}</p>
                <p className="text-xs font-mono text-slate-500">{p.medical_record_number}</p>
              </div>
              {p.symptomatic && (
                <span className="text-[10px] px-1.5 py-0.5 bg-red-500/20 text-red-300 border border-red-500/30 rounded font-medium">Symptomatique</span>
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
  const [series, setSeries] = useState<DatasetSeries[]>(DICOM_SERIES);
  const [seriesFromApi, setSeriesFromApi] = useState(false);
  const [seriesSearch, setSeriesSearch] = useState("");
  const [showOnlyTsa, setShowOnlyTsa] = useState(true);
  const [artifacts, setArtifacts] = useState<Record<string, Artifact[]>>({});
  // Identifiant d'analyse -> modèle demandé. Voir `variantDemandee`.
  const [demandes, setDemandes] = useState<Record<string, ModelVariant>>({});

  // Le catalogue de séries est SONDÉ : s'il n'existe pas, on garde la liste de repli
  // et l'écran se comporte exactement comme avant. Aucun message d'erreur — c'est
  // l'état normal du backend actuel, pas une panne.
  useEffect(() => {
    let vivant = true;
    api.getDatasetSeries()
      .then((liste) => {
        if (!vivant || liste.length === 0) return;
        setSeries(liste);
        setSeriesFromApi(true);
        setSelectedSerie((actuel) =>
          liste.some((s) => s.path === actuel) ? actuel : liste[0].path);
      })
      .catch(() => { /* route absente : la liste de repli reste en place */ });
    return () => { vivant = false; };
  }, []);

  // Vue simple = 1 analyse, vue comparée = 2. Chaque colonne est identifiée par le
  // modèle DEMANDÉ, retenu au lancement — et non par le `model_variant` que renvoie
  // le serveur. Un moteur qui n'a pas les poids finetunés répercute « base » pour les
  // deux analyses ; s'y fier ferait disparaître toute la comparaison sans un mot.
  const variantDemandee = useCallback(
    (a: AnalysisResponse): ModelVariant => demandes[a.id] ?? a.model_variant,
    [demandes],
  );
  const baseAnalysis = analyses.find((a) => variantDemandee(a) === "base") ?? null;
  const tunedAnalysis = analyses.find((a) => variantDemandee(a) === "finetuned") ?? null;
  const isComparison = analyses.length === 2;
  // Deux analyses lancées mais impossibles à attribuer à une colonne : on retombe sur
  // l'affichage simple, qui vaut mieux qu'un écran vide.
  const indiscernable =
    isComparison && !(baseAnalysis && tunedAnalysis) ? analyses[0] : null;
  // Vue simple : une seule analyse, ou deux qu'on ne peut pas départager.
  const analysis = (analyses.length === 1 ? analyses[0] : null) ?? indiscernable;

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

  // Les sorties (aperçus, masques, compte-rendu) ne sont pas dans la réponse
  // d'analyse : elles se demandent séparément, et la route peut ne pas exister.
  const loadArtifacts = useCallback(async (done: AnalysisResponse[]) => {
    const paires = await Promise.all(done.map(async (a) => {
      if (a.artifacts?.length) return [a.id, a.artifacts] as const;
      try { return [a.id, await api.getAnalysisArtifacts(a.id)] as const; }
      catch { return [a.id, [] as Artifact[]] as const; }
    }));
    setArtifacts(Object.fromEntries(paires.filter(([, v]) => v.length > 0)));
  }, []);

  const startPolling = useCallback((analysisIds: string[]) => {
    startedAt.current = Date.now();

    timerRef.current = setInterval(() => {
      setElapsed(Date.now() - startedAt.current);
    }, 200);

    let echecs = 0;

    pollRef.current = setInterval(async () => {
      try {
        // Un seul intervalle interroge toutes les analyses en cours ; on ne s'arrête
        // que lorsque TOUTES sont terminées.
        const results = await Promise.all(analysisIds.map((id) => api.getAnalysis(id)));
        echecs = 0;
        setAnalyses(results);

        const allSettled = results.every(
          (a) => a.status === "completed" || a.status === "failed",
        );
        if (allSettled) {
          stopAll();
          const failed = results.filter((a) => a.status === "failed");
          setPhase(failed.length > 0 ? "error" : "done");
          if (failed.length > 0) setError(failureMessage(failed));
          else void loadArtifacts(results);
        }
      } catch (e) {
        // Une interrogation qui échoue peut être un hoquet réseau ; trois d'affilée
        // sont une panne. L'ancienne version avalait tout et laissait l'écran tourner
        // indéfiniment sans rien dire.
        echecs += 1;
        if (echecs >= 3) {
          stopAll();
          setPhase("error");
          setError(
            e instanceof Error
              ? `Suivi de l'analyse interrompu : ${e.message}`
              : "Suivi de l'analyse interrompu — l'API ne répond plus.",
          );
        }
      }
    }, 2000);
  }, [stopAll, loadArtifacts]);

  const handleLaunch = useCallback(async () => {
    if (!patientId || !selectedSerie) return;
    try {
      setPhase("launching");
      setError(null);
      setElapsed(0);
      setArtifacts({});
      setDemandes({});

      // « Comparer » n'est pas une variante de modèle: c'est deux analyses sur la
      // même série, une par modèle.
      const variants: ModelVariant[] =
        selectedModel === "compare" ? ["base", "finetuned"] : [selectedModel];

      const launched = await Promise.all(
        variants.map((v) => api.requestAnalysis(patientId, selectedSerie, v)),
      );
      setDemandes(Object.fromEntries(launched.map((a, i) => [a.id, variants[i]])));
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

  const isTsaSeries = (s: DatasetSeries) => {
    const txt = ((s.desc ?? "") + " " + s.label).toUpperCase();
    return txt.includes("TSA") || txt.includes("TSAO");
  };
  const filteredSeries = series.filter((s) => {
    if (showOnlyTsa && !isTsaSeries(s)) return false;
    if (!seriesSearch) return true;
    const q = seriesSearch.toLowerCase();
    return s.label.toLowerCase().includes(q) || (s.desc ?? "").toLowerCase().includes(q);
  });

  const isRunning = phase === "launching" || phase === "polling";
  // Avancement lu sur le `status` de l'analyse la moins avancée — en mode comparé,
  // deux analyses tournent et l'écran doit refléter la plus lente.
  const activePhase =
    phase === "done" ? 3
    : phase === "launching" ? 1
    : analyses.length > 0 ? Math.min(...analyses.map((a) => phaseFromStatus(a.status)))
    : 1;

  return (
    <div className="min-h-screen bg-slate-900">
      <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">

        {/* Breadcrumb */}
        {patient ? (
          <Link href={`/patients/${patient.id}`} className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-sky-300 transition-colors">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
            {patient.first_name} {patient.last_name}
          </Link>
        ) : (
          <Link href="/patients" className="inline-flex items-center gap-1.5 text-sm text-slate-400 hover:text-sky-300 transition-colors">
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
            Liste des patients
          </Link>
        )}

        <div>
          <p className="text-sky-400 text-xs font-mono uppercase tracking-widest mb-1">Pipeline · NASCET / ECST</p>
          <h1 className="text-2xl font-bold text-white">Analyse carotidienne</h1>
        </div>

        {/* ── Carte patient + lancement ── */}
        <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6 space-y-5">
          {/* Sélection / Info patient */}
          <div>
            <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider mb-3">Patient</p>

            {/* Picker — visible seulement si pas encore de patient ET phase idle */}
            {!patient && phase === "idle" && (
              <PatientPicker onSelect={(p) => setPatient(p)} />
            )}

            {/* Patient chargé */}
            {patient && (
              <div className="flex items-center justify-between flex-wrap gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-full bg-sky-600 flex items-center justify-center text-sm font-bold text-white shrink-0">
                    {patient.first_name[0]}{patient.last_name[0]}
                  </div>
                  <div>
                    <p className="text-base font-bold text-white">{patient.first_name} {patient.last_name}</p>
                    <p className="text-xs font-mono text-slate-400">{patient.medical_record_number}</p>
                  </div>
                </div>
                {/* Changer de patient — seulement si idle */}
                {phase === "idle" && (
                  <button
                    onClick={() => setPatient(null)}
                    className="text-xs text-slate-400 hover:text-sky-300 transition-colors"
                  >
                    Changer
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Statut lancement */}
          {phase === "launching" && (
            <div className="flex items-center gap-2 text-sm text-sky-300">
              <span className="w-4 h-4 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
              Initialisation…
            </div>
          )}

          {phase === "done" && (
            <span className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg">
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
              </svg>
              Analyse terminée
            </span>
          )}

          {/* Sélecteur de série DICOM — visible seulement à l'état idle */}
          {phase === "idle" && (
            <div className="border-t border-slate-700 pt-5 space-y-6">

              {/* ── Série DICOM ── */}
              <div>
                <div className="flex items-center justify-between mb-3">
                  <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider flex items-center gap-2">
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h3.75M9 15h3.75M9 18h3.75m3 .75H18a2.25 2.25 0 002.25-2.25V6.108c0-1.135-.845-2.098-1.976-2.192a48.424 48.424 0 00-1.123-.08m-5.801 0c-.065.21-.1.433-.1.664 0 .414.336.75.75.75h4.5a.75.75 0 00.75-.75 2.25 2.25 0 00-.1-.664m-5.8 0A2.251 2.251 0 0113.5 2.25H15c1.012 0 1.867.668 2.15 1.586m-5.8 0c-.376.023-.75.05-1.124.08C9.095 4.01 8.25 4.973 8.25 6.108V8.25m0 0H4.875c-.621 0-1.125.504-1.125 1.125v11.25c0 .621.504 1.125 1.125 1.125h9.75c.621 0 1.125-.504 1.125-1.125V9.375c0-.621-.504-1.125-1.125-1.125H8.25z" />
                    </svg>
                    Série DICOM à analyser
                    {!seriesFromApi && <Badge tone="neutral">locale</Badge>}
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => { setShowOnlyTsa(!showOnlyTsa); }}
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                        showOnlyTsa
                          ? "bg-sky-600/20 border-sky-500/50 text-sky-300"
                          : "bg-slate-700 border-slate-600 text-slate-400 hover:border-slate-500"
                      }`}
                    >
                      <span className={`w-1.5 h-1.5 rounded-full ${showOnlyTsa ? "bg-sky-400" : "bg-slate-500"}`} />
                      TSA uniquement
                    </button>
                    <span className="text-[11px] text-slate-500 tabular-nums">
                      {filteredSeries.length}/{series.length}
                    </span>
                  </div>
                </div>

                {/* Barre de recherche */}
                <div className="relative mb-2">
                  <svg className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 15.803 7.5 7.5 0 0015.803 15.803z" />
                  </svg>
                  <input
                    type="text"
                    value={seriesSearch}
                    onChange={(e) => setSeriesSearch(e.target.value)}
                    placeholder="Filtrer par description…"
                    className="w-full pl-8 pr-3 py-1.5 text-xs border border-slate-600 rounded-md focus:outline-none focus:ring-1 focus:ring-sky-500 focus:border-sky-500 bg-slate-700 text-slate-200 placeholder-slate-500"
                  />
                  {seriesSearch && (
                    <button onClick={() => setSeriesSearch("")} className="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600">
                      <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    </button>
                  )}
                </div>

                {/* Liste compacte avec scroll */}
                <div className="border border-slate-600 rounded-lg overflow-hidden">
                  <div className="max-h-56 overflow-y-auto divide-y divide-slate-700/60 scrollbar-thin">
                    {filteredSeries.length === 0 ? (
                      <div className="py-8 text-center text-xs text-slate-500">
                        Aucune série ne correspond au filtre.
                      </div>
                    ) : filteredSeries.map((serie) => {
                      const isSelected = selectedSerie === serie.path;
                      const isTsa = isTsaSeries(serie);
                      return (
                        <button
                          key={serie.id}
                          onClick={() => setSelectedSerie(serie.path)}
                          className={`w-full flex items-center gap-3 px-3 py-2.5 text-left transition-colors ${
                            isSelected
                              ? "bg-sky-600/15 border-l-2 border-l-sky-400"
                              : "hover:bg-slate-700/60 border-l-2 border-l-transparent"
                          }`}
                        >
                          <div className={`w-7 h-7 rounded-md flex items-center justify-center shrink-0 ${
                            isSelected ? "bg-sky-600/30" : "bg-slate-700"
                          }`}>
                            <svg className={`w-3.5 h-3.5 ${isSelected ? "text-sky-300" : "text-slate-500"}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M2.25 15.75l5.159-5.159a2.25 2.25 0 013.182 0l5.159 5.159m-1.5-1.5l1.409-1.409a2.25 2.25 0 013.182 0l2.909 2.909m-18 3.75h16.5a1.5 1.5 0 001.5-1.5V6a1.5 1.5 0 00-1.5-1.5H3.75A1.5 1.5 0 002.25 6v12a1.5 1.5 0 001.5 1.5zm10.5-11.25h.008v.008h-.008V8.25zm.375 0a.375.375 0 11-.75 0 .375.375 0 01.75 0z" />
                            </svg>
                          </div>
                          <div className="flex-1 min-w-0">
                            <p className={`text-xs font-medium truncate ${isSelected ? "text-sky-200" : "text-slate-200"}`}>
                              {serie.desc ?? serie.label}
                            </p>
                            <p className="text-[11px] text-slate-500 truncate mt-0.5">{serie.label}</p>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {isTsa && (
                              <span className="text-[10px] px-1.5 py-0.5 bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 rounded font-medium">TSA</span>
                            )}
                            {serie.n_slices != null && (
                              <span className="text-[10px] px-1.5 py-0.5 bg-slate-700 text-slate-400 rounded font-mono">
                                {serie.n_slices} sl.
                              </span>
                            )}
                            {isSelected && (
                              <svg className="w-3.5 h-3.5 text-sky-400" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.857-9.809a.75.75 0 00-1.214-.882l-3.483 4.79-1.88-1.88a.75.75 0 10-1.06 1.061l2.5 2.5a.75.75 0 001.137-.089l4-5.5z" clipRule="evenodd" />
                              </svg>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* ── Modèle de segmentation ── */}
              <div>
                <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider mb-3 flex items-center gap-2">
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M8.25 3v1.5M4.5 8.25H3m18 0h-1.5M4.5 12H3m18 0h-1.5m-15 3.75H3m18 0h-1.5M8.25 19.5V21M12 3v1.5m0 15V21m3.75-18v1.5m0 15V21m-9-1.5h10.5a2.25 2.25 0 002.25-2.25V6.75a2.25 2.25 0 00-2.25-2.25H6.75A2.25 2.25 0 004.5 6.75v10.5a2.25 2.25 0 002.25 2.25zm.75-12h9v9h-9v-9z" />
                  </svg>
                  Modèle de segmentation
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  {MODEL_OPTIONS.map((m) => (
                    <button
                      key={m.id}
                      onClick={() => setSelectedModel(m.id)}
                      className={`flex flex-col items-start gap-1 p-3 rounded-lg border text-left transition-all ${
                        selectedModel === m.id
                          ? "border-sky-500 bg-sky-600/20 shadow-sm"
                          : "border-slate-600 hover:border-slate-500 hover:bg-slate-700/60"
                      }`}
                    >
                      <div className="flex items-center gap-2 w-full">
                        <div className={`w-4 h-4 rounded-full border-2 shrink-0 flex items-center justify-center ${
                          selectedModel === m.id ? "border-sky-400 bg-sky-500" : "border-slate-500"
                        }`}>
                          {selectedModel === m.id && <div className="w-1.5 h-1.5 bg-white rounded-full" />}
                        </div>
                        <span className={`text-xs font-semibold truncate ${selectedModel === m.id ? "text-sky-200" : "text-slate-300"}`}>
                          {m.label}
                        </span>
                        {!m.available && (
                          <span className="ml-auto text-[10px] px-1.5 py-0.5 bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded font-medium shrink-0">
                            à venir
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 leading-tight pl-6">{m.desc}</p>
                    </button>
                  ))}
                </div>
              </div>

              {/* ── Bouton lancement ── */}
              <div className="flex items-center gap-3 pt-1">
                <button
                  onClick={handleLaunch}
                  disabled={!patientId || filteredSeries.length === 0}
                  className="inline-flex items-center gap-2 px-6 py-2.5 text-sm font-semibold text-white bg-sky-600 rounded-lg hover:bg-sky-700 disabled:opacity-40 disabled:cursor-not-allowed transition-all shadow-sm hover:shadow-md"
                >
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M5.25 5.653c0-.856.917-1.398 1.667-.986l11.54 6.347a1.125 1.125 0 010 1.972l-11.54 6.347a1.125 1.125 0 01-1.667-.986V5.653z" />
                  </svg>
                  Lancer l&apos;analyse
                </button>
                {!patientId && (
                  <p className="text-xs text-slate-500">Sélectionnez un patient pour continuer</p>
                )}
              </div>
            </div>
          )}
        </div>

        {/* ── Avancement ── */}
        {(isRunning || phase === "done") && (
          <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6">
            <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider mb-6">
              Avancement
            </p>

            <div className="relative">
              <div className="absolute top-5 left-[16.66%] right-[16.66%] h-0.5 bg-slate-600 z-0" />
              <div
                className="absolute top-5 left-[16.66%] h-0.5 bg-sky-500 z-0 transition-all duration-500"
                style={{ width: `calc(${((activePhase - 1) / (PHASES.length - 1)) * 66.66}%)` }}
              />

              <div className="relative z-10 flex justify-between">
                {PHASES.map((p) => {
                  const isDone   = p.id < activePhase || phase === "done";
                  const isActive = p.id === activePhase && phase !== "done";

                  return (
                    <div key={p.id} className="flex flex-col items-center gap-2" style={{ width: "33%" }}>
                      <div className={`w-10 h-10 rounded-full flex items-center justify-center border-2 transition-all duration-300 ${
                        isDone
                          ? "bg-sky-500 border-sky-500 text-white"
                          : isActive
                          ? "bg-slate-800 border-sky-400 text-sky-400"
                          : "bg-slate-700 border-slate-600 text-slate-500"
                      }`}>
                        {isDone ? (
                          <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 12.75l6 6 9-13.5" />
                          </svg>
                        ) : isActive ? (
                          <span className="w-3 h-3 rounded-full bg-sky-500 animate-pulse" />
                        ) : (
                          <span className="text-xs font-bold">{p.id}</span>
                        )}
                      </div>
                      <p className={`text-xs font-medium text-center leading-tight ${
                        isDone ? "text-sky-600" : isActive ? "text-sky-500" : "text-gray-400"
                      }`}>
                        {p.label}
                      </p>
                      {isActive && (
                        <p className="text-[10px] text-slate-500 text-center leading-tight">{p.desc}</p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Barre indéterminée : la durée d'une inférence n'est pas connue à
                l'avance, une progression en pourcentage serait inventée. */}
            {isRunning && (
              <div className="mt-6 h-1 bg-slate-700 rounded-full overflow-hidden">
                <div className="h-full w-1/3 bg-sky-400 rounded-full animate-[pulse_1.5s_ease-in-out_infinite]" />
              </div>
            )}

            {isRunning && (
              <div className="mt-4 flex items-center justify-between text-xs text-gray-400">
                <span className="flex items-center gap-1.5 text-slate-400">
                  <span className="w-2 h-2 bg-sky-400 rounded-full animate-pulse" />
                  Analyse en cours — le serveur ne détaille pas l&apos;étape courante
                </span>
                <span className="font-mono text-slate-400">{formatElapsed(elapsed)}</span>
              </div>
            )}

            {phase === "done" && analysis?.completed_at && (
              <div className="mt-6 pt-4 border-t border-slate-700 text-xs text-slate-500">
                Terminée le {formatDate(analysis.completed_at)}
              </div>
            )}

            <details className="mt-4 pt-4 border-t border-slate-700">
              <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-300 transition-colors">
                Étapes exécutées par le worker
              </summary>
              <ol className="mt-2 space-y-1 text-xs text-slate-500 list-decimal list-inside">
                {WORKER_STEPS.map((e) => <li key={e}>{e}</li>)}
              </ol>
            </details>
          </div>
        )}

        {/* ── Erreur ── */}
        {phase === "error" && error && (
          <ErrorState
            message={error}
            onRetry={() => { setPhase("idle"); setError(null); setAnalyses([]); setArtifacts({}); setDemandes({}); }}
          />
        )}

        {/* Deux analyses lancées mais deux colonnes impossibles à distinguer : le dire,
            plutôt que de n'afficher aucun résultat. */}
        {phase === "done" && isComparison && !(baseAnalysis && tunedAnalysis) && (
          <Card title="Comparaison des modèles — NASCET">
            <p className="text-sm text-slate-300 leading-relaxed">
              Les deux analyses ont abouti, mais elles ne peuvent pas être attribuées à
              une colonne :{" "}
              {analyses[0]?.id === analyses[1]?.id
                ? <>le serveur leur a donné le <strong>même identifiant</strong>{" "}
                  (<span className="font-mono">{analyses[0]?.id}</span>) — c&apos;est le cas
                  du serveur de fixtures, qui ne possède qu&apos;un seul lot.</>
                : <>le serveur renvoie le même modèle pour les deux
                  (<span className="font-mono">{analyses.map((a) => a.model_variant).join(", ")}</span>).</>}
              {" "}Aucun écart n&apos;est calculable ; les mesures de l&apos;analyse restent
              affichées ci-dessous.
            </p>
          </Card>
        )}

        {/* ── Résultats comparés (base vs finetuné) ── */}
        {phase === "done" && isComparison && baseAnalysis && tunedAnalysis && (
          <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6 space-y-5">
            <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider">
              Comparaison des modèles — NASCET
            </p>

            <WarningsPanel
              warnings={[
                ...generalWarnings(baseAnalysis.warnings).map((w) => `Modèle de base — ${w}`),
                ...generalWarnings(tunedAnalysis.warnings).map((w) => `Modèle finetuné — ${w}`),
              ]}
            />

            {(["right", "left"] as const).map((side) => {
              const b = side === "right" ? baseAnalysis.right_carotid : baseAnalysis.left_carotid;
              const t = side === "right" ? tunedAnalysis.right_carotid : tunedAnalysis.left_carotid;
              // Un côté que l'un des deux modèles n'a pas mesuré est une information
              // sur le modèle : elle reste affichée, l'écart n'est simplement pas calculable.
              const delta = b && t ? t.nascet_percent - b.nascet_percent : null;

              return (
                <div key={side}>
                  <p className="text-sm font-medium text-slate-300 mb-2">
                    Carotide {side === "right" ? "droite" : "gauche"}
                  </p>
                  <div className="flex gap-4 items-start">
                    <StenosisGauge
                      label="Base"
                      percent={b?.nascet_percent ?? null}
                      severity={b?.severity ?? ""}
                      reasons={warningsForSide(baseAnalysis.warnings, side)}
                    />
                    <StenosisGauge
                      label="Finetuné"
                      percent={t?.nascet_percent ?? null}
                      severity={t?.severity ?? ""}
                      reasons={warningsForSide(tunedAnalysis.warnings, side)}
                    />
                  </div>
                  {delta == null ? (
                    <p className="text-xs text-amber-400 mt-2">
                      Écart non calculable : {b ? "le modèle finetuné" : "le modèle de base"} n&apos;a
                      pas mesuré ce côté.
                    </p>
                  ) : (
                    <p className="text-xs text-gray-500 mt-2">
                      Écart finetuné − base :{" "}
                      <span className={`font-mono font-semibold ${
                        delta > 0 ? "text-red-400" : delta < 0 ? "text-emerald-400" : "text-slate-500"
                      }`}>
                        {delta > 0 ? "+" : ""}{delta} pts
                      </span>
                      {b && t && b.severity !== t.severity && (
                        <span className="ml-2 text-amber-400">
                          · gradation différente ({b.severity} → {t.severity})
                        </span>
                      )}
                    </p>
                  )}
                </div>
              );
            })}

            {tunedAnalysis.model_variant !== "finetuned" && (
              <p className="text-xs text-slate-400 bg-slate-700/40 border border-slate-600 rounded-lg p-3">
                La colonne « Finetuné » a été servie par le modèle{" "}
                <span className="font-mono">{tunedAnalysis.model_variant}</span> : les poids
                finetunés n&apos;existent pas encore. L&apos;écart affiché ci-dessus est donc
                celui de deux exécutions du MÊME modèle, pas une comparaison.
              </p>
            )}

            <p className="text-xs text-slate-500 border-t border-slate-700 pt-4">
              Les deux analyses portent sur la même série DICOM. Résultats simulés tant que
              <span className="font-mono"> MockAnalysisEngine </span> est branché et que les
              poids finetunés ne sont pas produits.
            </p>

            <div className="flex gap-3">
              <button
                onClick={() => { setPhase("idle"); setAnalyses([]); setElapsed(0); setArtifacts({}); setDemandes({}); }}
                className="px-4 py-2 text-sm font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-700 transition-colors"
              >
                Nouvelle analyse
              </button>
              {patient && (
                <Link
                  href={`/patients/${patient.id}`}
                  className="px-4 py-2 text-sm font-medium text-sky-300 border border-sky-500/40 rounded-lg hover:bg-sky-600/20 transition-colors"
                >
                  Retour au dossier patient
                </Link>
              )}
            </div>
          </div>
        )}

        {/* ── Résultats (analyse simple, ou comparaison non départageable) ── */}
        {phase === "done" && analysis && (
          <div className="space-y-5">

            {/* Réserves — au-dessus des chiffres qu'elles invalident, jamais repliées */}
            <WarningsPanel warnings={generalWarnings(analysis.warnings)} />

            {/* Jauges de sténose — les DEUX côtés sont rendus, mesurés ou non */}
            <Card title="Mesures de sténose (NASCET)">
              <div className="flex flex-col sm:flex-row gap-4">
                <StenosisGauge
                  label="Carotide droite"
                  percent={analysis.right_carotid?.nascet_percent ?? null}
                  severity={analysis.right_carotid?.severity ?? ""}
                  reasons={warningsForSide(analysis.warnings, "right")}
                />
                <StenosisGauge
                  label="Carotide gauche"
                  percent={analysis.left_carotid?.nascet_percent ?? null}
                  severity={analysis.left_carotid?.severity ?? ""}
                  reasons={warningsForSide(analysis.warnings, "left")}
                />
              </div>
              {analysis.right_carotid && analysis.left_carotid && (
                <p className="text-xs text-slate-500 mt-4">
                  ECST : droite {analysis.right_carotid.ecst_percent} % · gauche{" "}
                  {analysis.left_carotid.ecst_percent} %
                </p>
              )}
            </Card>

            {/* Probabilités */}
            {analysis.success_probability != null && (
              <Card
                title="Indicateurs pronostiques"
                action={<Badge tone="warn">valeurs de démonstration</Badge>}
              >
                <div className="grid grid-cols-2 gap-4">
                  <div className="text-center p-4 bg-slate-700/40 rounded-lg border border-slate-600">
                    <p className="text-3xl font-bold text-white">
                      {Math.round(analysis.success_probability * 100)}%
                    </p>
                    <p className="text-xs text-slate-400 mt-1">Probabilité de succès opératoire</p>
                  </div>
                  <div className={`text-center p-4 rounded-lg border ${
                    (analysis.complication_risk ?? 0) >= 0.1
                      ? "bg-red-500/8 border-red-500/30"
                      : "bg-slate-700/40 border-slate-600"
                  }`}>
                    <p className={`text-3xl font-bold ${
                      (analysis.complication_risk ?? 0) >= 0.1 ? "text-red-400" : "text-white"
                    }`}>
                      {Math.round((analysis.complication_risk ?? 0) * 100)}%
                    </p>
                    <p className={`text-xs mt-1 ${
                      (analysis.complication_risk ?? 0) >= 0.1 ? "text-red-400/70" : "text-slate-400"
                    }`}>Risque de complication</p>
                  </div>
                </div>
                {/* Aucun modèle de risque n'est entraîné : ces deux nombres sont
                    produits en dur par le worker. Les afficher sans le dire
                    reviendrait à présenter un remplissage comme une prédiction. */}
                <p className="text-xs text-slate-500 mt-4 leading-relaxed">
                  Aucun modèle de risque clinique n&apos;est entraîné à ce stade. Ces deux
                  valeurs sont fixes et servent à valider la chaîne d&apos;affichage —
                  elles n&apos;ont aucune portée clinique et ne doivent pas être reportées
                  dans un dossier.
                </p>
              </Card>
            )}

            {/* Recommandation */}
            {analysis.recommendation && (
              <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6">
                <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider mb-4">
                  Recommandation clinique
                </p>
                <RecommendationCard
                  recommendation={analysis.recommendation}
                  rationale={analysis.recommendation_rationale}
                />
              </div>
            )}

            {/* Sorties produites par l'analyse */}
            {artifacts[analysis.id]?.length > 0 && (
              <ArtifactsPanel artifacts={artifacts[analysis.id]} analysisId={analysis.id} />
            )}

            {/* Rapport LLM */}
            {analysis.llm_report && (
              <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl p-6">
                <p className="text-xs font-semibold text-sky-400 uppercase tracking-wider mb-4">
                  Compte-rendu
                </p>
                <MarkdownReport text={analysis.llm_report} />
              </div>
            )}

            {/* Actions */}
            <div className="flex gap-3 pt-2">
              <button
                onClick={() => { setPhase("idle"); setAnalyses([]); setElapsed(0); setArtifacts({}); setDemandes({}); }}
                className="px-4 py-2 text-sm font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-700 transition-colors"
              >
                Nouvelle analyse
              </button>
              {patient && (
                <Link
                  href={`/patients/${patient.id}`}
                  className="px-4 py-2 text-sm font-medium text-sky-300 border border-sky-500/40 rounded-lg hover:bg-sky-600/20 transition-colors"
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
