const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ── Types ───────────────────────────────────────────────────

export interface Patient {
  id: string;
  first_name: string;
  last_name: string;
  date_of_birth: string | null;
  sex: string;
  medical_record_number: string;
  symptomatic: boolean;
  risk_factors: string[];
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface PatientCreate {
  first_name: string;
  last_name: string;
  medical_record_number: string;
  date_of_birth?: string | null;
  sex?: string;
  symptomatic?: boolean;
  risk_factors?: string[];
  notes?: string;
}

export interface StenosisResult {
  d_stenosis: number;
  d_distal: number;
  d_bulb: number;
  nascet_percent: number;
  ecst_percent: number;
  severity: string;
}

export type ModelVariant = "base" | "finetuned";

/** Fichier produit par une analyse (masque, aperçu, rapport…).
 *  `url` est relative à l'API : la passer par `apiUrl()` avant de la donner
 *  à un `<img>` ou à cornerstone. */
export interface Artifact {
  name: string;
  kind: "dicom_seg" | "mask" | "preview" | "profile" | "report" | string;
  bytes: number;
  url: string;
}

/** Une coupe d'une série, telle que l'index la décrit. */
export interface SliceEntry {
  name: string;
  sop_instance_uid: string | null;
  instance_number: number;
  /** ImagePositionPatient[2] — la position réelle, seule base de tri fiable. */
  z: number | null;
}

/** Masque d'UNE coupe, encodé en RLE.
 *
 *  `rle` porte des longueurs ALTERNÉES en commençant par le FOND — la première compte
 *  donc des pixels à 0, quitte à valoir 0 elle-même. Le worker encode selon la même
 *  convention ; un décodeur qui suppose l'inverse rendrait le masque en négatif, sans
 *  lever d'erreur et de façon à peine visible sur une structure de 3 mm. */
export interface SegmentPromptResult {
  sop_instance_uid: string;
  rows: number;
  columns: number;
  segment_index: number;
  rle: number[];
  model: string;
  model_version: string;
}

/** Les masques rendus par une propagation en z.
 *
 *  Chaque coupe est désignée par son UID, jamais par un rang : le rang obligerait le
 *  navigateur à refaire l'arithmétique de la fenêtre côté worker, et une divergence d'un
 *  cran décalerait tous les masques sans lever d'erreur.
 *
 *  Les coupes que le modèle n'a pas atteintes sont ABSENTES de la liste, et non rendues
 *  vides : un masque vide effacerait ce que le médecin a déjà corrigé. */
export interface SegmentPropagateResult {
  segment_index: number;
  slices: { sop_instance_uid: string; rows: number; columns: number; rle: number[] }[];
  model: string;
  model_version: string;
}

/** Index des coupes d'une série.
 *
 *  Le navigateur ne peut déduire NI l'ordre d'empilement (les fichiers sont nommés
 *  `<préfixe>.<n>.dcm`, dont le tri lexicographique donne `.1, .10, .100`) NI le
 *  SeriesInstanceUID (le nom du répertoire n'est pas le UID). D'où cet index. */
export interface SeriesIndex {
  series_instance_uid: string | null;
  files_url: string;
  sorted_by: "z" | "instance_number";
  slices: SliceEntry[];
}

/** Série DICOM proposée à l'analyse. Renvoyée par `GET /dataset/series`
 *  quand la route existe ; sinon le frontend retombe sur sa liste locale. */
export interface DatasetSeries {
  id: string;
  label: string;
  /** SeriesInstanceUID réel — le nom du répertoire de série en porte un autre. */
  series_instance_uid?: string | null;
  /** Chemin monté côté worker ML — c'est lui qu'attend `requestAnalysis`. */
  path: string;
  /** Préfixe d'URL des coupes, quand la source sait les servir. */
  files_url?: string;
  n_slices?: number;
  desc?: string;
}

/** Mesure refaite sur un masque corrigé au navigateur. Un côté que le médecin a laissé
 *  vide est rendu NON mesurable avec son motif, et non recopié depuis la mesure machine :
 *  recopier ferait passer une correction pour une confirmation. */
export interface MaskRevisionSide {
  measurable: boolean;
  reason?: string;
  /** Trous subsistants du masque corrigé, et diamètre au plancher de résolution. */
  warnings?: string[];
  d_stenosis?: number;
  d_distal?: number;
  d_bulb?: number;
  nascet_percent?: number;
  ecst_percent?: number;
  severity?: string;
}

export interface MaskRevision {
  revision: number;
  file: string;
  author: string;
  created_at: string;
  measurements: Record<"right" | "left", MaskRevisionSide>;
}

export interface AnalysisResponse {
  id: string;
  patient_id: string;
  status: string;
  model_variant: ModelVariant;
  right_carotid: StenosisResult | null;
  left_carotid: StenosisResult | null;
  success_probability: number | null;
  complication_risk: number | null;
  recommendation: string | null;
  recommendation_rationale: string;
  llm_report: string;
  created_at: string;
  completed_at: string | null;
  // Motif d'un échec, écrit par `AnalysisProcessorService` via `Fail(ex.Message)`.
  // Il remontait jusqu'ici sans être jamais lu : l'écran affichait « Analyse échouée,
  // veuillez réessayer » — un conseil faux quand la cause est un côté non mesurable,
  // qui redonnera le même résultat au deuxième essai.
  error_message?: string | null;
  // Série sur laquelle l'analyse a porté, par son SeriesInstanceUID. OPTIONNEL : seul le
  // serveur de fixtures le renvoie. Le backend .NET rend `dicom_path`, ci-dessous, qui
  // désigne la même série par son chemin.
  source_series_uid?: string | null;
  /** Chemin de la série analysée, tel que le worker le voit. C'est par lui que la
   *  visionneuse retrouve la série à ouvrir quand `source_series_uid` manque — sans quoi
   *  elle afficherait la première du catalogue, et le masque ne correspondrait à rien. */
  dicom_path?: string | null;
  // Réserves émises par la chaîne de mesure. OPTIONNEL: le backend .NET actuel
  // ne les renvoie pas encore, le worker ML et le serveur de fixtures oui.
  warnings?: string[];
  // Fichiers produits par l'analyse. Même réserve d'optionalité.
  artifacts?: Artifact[];
  // Dossier chirurgical (données CHU Nice)
  intervention_date: string | null;
  surgical_technique: number | null;
  shunt_used: boolean | null;
  arteriography: boolean | null;
  re_intervention: boolean | null;
  anomaly: boolean | null;
  anomaly_note: string | null;
  neurological_complication: boolean | null;
  ait_avc: boolean | null;
  cardiac_complication: boolean | null;
  complication_at30_days: boolean | null;
  surgery_start_time: string | null;
  surgery_end_time: string | null;
  clamping_duration_minutes: number | null;
  hematoma: boolean | null;
  procedure_codes: string | null;
  surgery_comments: string | null;
}

// ── Dashboard types ──────────────────────────────────────────

export interface DashboardStatusCounts {
  pending: number;
  running: number;
  completed: number;
  failed: number;
}

export interface DashboardSummary {
  total_patients: number;
  total_analyses: number;
  analyses_by_status: DashboardStatusCounts;
  success_rate: number;
  avg_completion_time_seconds: number | null;
}

export interface DashboardTrendPoint {
  date: string;
  total: number;
  completed: number;
  failed: number;
}

export interface DashboardTrends {
  period: string;
  points: DashboardTrendPoint[];
}

export interface DashboardStenosisSide {
  mild: number;
  moderate: number;
  severe: number;
}

export interface DashboardStenosisDistribution {
  right: DashboardStenosisSide;
  left: DashboardStenosisSide;
  avg_nascet_right: number | null;
  avg_nascet_left: number | null;
}

export interface DashboardQueue {
  pending: number;
  running: number;
  ml_worker_ready: boolean;
}

export interface DashboardRecentAnalysis {
  id: string;
  patient_name: string;
  status: string;
  nascet_right: number | null;
  nascet_left: number | null;
  recommendation: string | null;
  completed_at: string | null;
}

/** Rend absolue une URL relative renvoyée par l'API (`artifact.url`, `files_url`). */
export function apiUrl(path: string): string {
  return path.startsWith("http") ? path : `${API_BASE}${path}`;
}

// ── Token (Keycloak JWT) ─────────────────────────────────────

let _token: string | null = null;
export function setToken(token: string | null) { _token = token; }
export function getToken() { return _token; }

/** Télécharge un artefact (image, masque, SEG, rapport) AVEC le jeton.
 *
 *  Les routes `/analysis/{id}/outputs/...` sont authentifiées, et doivent le rester : le
 *  corpus n'est pas anonymisé. Or le navigateur n'attache aucun en-tête aux requêtes qu'il
 *  déclenche lui-même — celles d'un `<img src>`, d'un `<a href>` ou d'un onglet ouvert. Ces
 *  accès reçoivent donc 401, et l'échec ne ressemble pas à un refus d'authentification : une
 *  vignette cassée, ou dcmjs qui annonce « Invalid DICOM file » en recevant l'enveloppe JSON
 *  d'erreur. Il faut passer par `fetch`, puis servir le résultat depuis un objet local.
 *
 *  Cette fonction est le seul endroit qui le sache. Le viewer portait déjà le correctif et
 *  la page d'analyse ne l'avait pas ; la mettre en commun évite une troisième copie. */
export async function fetchArtifact(url: string): Promise<Blob> {
  const token = getToken();
  const res = await fetch(apiUrl(url),
    token ? { headers: { Authorization: `Bearer ${token}` } } : undefined);
  if (!res.ok) {
    throw new Error(res.status === 401 || res.status === 403
      ? "Session expirée : se reconnecter pour consulter les sorties."
      : `Téléchargement impossible (HTTP ${res.status}).`);
  }
  return res.blob();
}

// ── Fetch helper ────────────────────────────────────────────

interface ApiResponse<T> {
  success: boolean;
  status: number;
  message: string;
  data: T | null;
  errors?: { field: string; message: string }[];
  meta?: { total: number; skip: number; limit: number };
}

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${endpoint}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options?.headers,
    },
    ...options,
  });

  if (res.status === 204) return undefined as T;

  const json: ApiResponse<T> = await res.json();

  if (!res.ok || !json.success) {
    // `Results.Problem` rend un ProblemDetails — le motif y est sous `detail`, pas
    // `message`. Sans ce second champ, le refus du worker (« une analyse est en cours »,
    // « poids absents ») serait remplacé par un « Erreur API 409 » qui n'apprend rien.
    const problem = (json as unknown as { detail?: string }).detail;
    throw new Error(json.message || problem || `Erreur API ${res.status}`);
  }

  return json.data as T;
}

// ── API ─────────────────────────────────────────────────────

export const api = {
  // Patients
  getPatients(search?: string, skip = 0, limit = 20): Promise<Patient[]> {
    const p = new URLSearchParams();
    if (search) p.set("search", search);
    p.set("skip", String(skip));
    p.set("limit", String(limit));
    return fetchAPI<Patient[]>(`/patients/?${p.toString()}`);
  },

  getPatient(id: string): Promise<Patient> {
    return fetchAPI<Patient>(`/patients/${id}`);
  },

  createPatient(data: PatientCreate): Promise<Patient> {
    return fetchAPI<Patient>("/patients/", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updatePatient(id: string, data: Partial<PatientCreate>): Promise<Patient> {
    return fetchAPI<Patient>(`/patients/${id}`, {
      method: "PUT",
      body: JSON.stringify(data),
    });
  },

  deletePatient(id: string): Promise<void> {
    return fetchAPI(`/patients/${id}`, { method: "DELETE" });
  },

  // DICOM upload — multipart. La route est celle qu'expose réellement le backend
  // (`POST /patients/{id}/dicom/upload`) ; l'ancienne, `/images/upload/{id}`, n'a
  // jamais existé côté serveur. DicomUploadModal appelle déjà la bonne.
  /** Dépose un lot de coupes. `form` porte les fichiers sous le champ `files`, et
   *  éventuellement `seriesRef` pour compléter une série déjà ouverte.
   *
   *  Un dépôt rend le chemin d'un RÉPERTOIRE — c'est ce qu'attend `POST /analysis`, qui
   *  refuse un fichier. `series_ref` se renvoie au lot suivant pour rester dans le même
   *  dossier. */
  async uploadDicomBatch(
    patientId: string,
    form: FormData,
  ): Promise<{ dicom_path: string; series_ref: string; file_count: number; size_bytes: number }> {
    const token = getToken();
    const res = await fetch(`${API_BASE}/patients/${patientId}/dicom/upload`, {
      method: "POST",
      body: form,
      // Pas de Content-Type : le navigateur pose lui-même la frontière multipart.
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const json = await res.json().catch(() => null);
    if (!res.ok || !json?.success) {
      throw new Error(json?.message ?? `Erreur API ${res.status}`);
    }
    return json.data;
  },

  // Analyses
  getPatientAnalyses(patientId: string): Promise<AnalysisResponse[]> {
    return fetchAPI<AnalysisResponse[]>(`/analysis/patient/${patientId}`);
  },

  requestAnalysis(
    patientId: string,
    dicomPath: string,
    modelVariant: ModelVariant = "base",
  ): Promise<AnalysisResponse> {
    return fetchAPI<AnalysisResponse>("/analysis/", {
      method: "POST",
      body: JSON.stringify({
        patient_id: patientId,
        dicom_path: dicomPath,
        model_variant: modelVariant,
      }),
    });
  },

  getAnalysis(id: string): Promise<AnalysisResponse> {
    return fetchAPI<AnalysisResponse>(`/analysis/${id}`);
  },

  // Corpus et sorties d'analyse
  //
  // Ces deux routes n'existent pas encore sur le backend .NET : elles sont servies
  // par `ml/tools/fixture_server.py` et décrites dans docs/flux-analyse.md. Les
  // appelants doivent traiter le rejet comme « indisponible », jamais comme une
  // erreur bloquante — c'est ce qui permet à l'application de tourner à l'identique
  // contre le backend actuel.
  getDatasetSeries(): Promise<DatasetSeries[]> {
    return fetchAPI<DatasetSeries[]>("/dataset/series");
  },

  /** Coupes d'une série, dans l'ordre d'empilement. */
  getSeriesIndex(seriesId: string): Promise<SeriesIndex> {
    return fetchAPI<SeriesIndex>(`/dataset/series/${encodeURIComponent(seriesId)}/files`);
  },

  /** Disponibilité de la segmentation interactive (MedSAM2), relayée depuis le
   *  worker ML. `reason` porte le motif exact quand elle ne l'est pas — c'est lui
   *  que l'écran affiche, plutôt qu'un « indisponible » sans explication. */
  getSegmentStatus(): Promise<{ available: boolean; reason: string; model?: string }> {
    return fetchAPI<{ available: boolean; reason: string; model?: string }>("/segment/status");
  },

  /** Dépose un masque corrigé par le médecin et rend la mesure REFAITE dessus.
   *
   *  La révision s'ajoute, elle ne remplace pas : le fichier machine reste, et c'est lui
   *  qui sert de référence pour dire ce que la correction a changé. Le serveur numérote,
   *  pas le client — deux onglets ouverts sur la même analyse ne doivent pas se donner le
   *  même numéro. */
  async postMaskRevision(analysisId: string, seg: Blob): Promise<MaskRevision> {
    const token = getToken();
    const form = new FormData();
    form.append("seg", seg, "carotid_seg.revision.dcm");
    const res = await fetch(`${API_BASE}/analysis/${analysisId}/outputs/revision`, {
      method: "POST",
      body: form,
      // Pas de Content-Type : le navigateur pose lui-même la frontière multipart.
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      throw new Error(body?.message ?? `Révision refusée (HTTP ${res.status}).`);
    }
    return body.data as MaskRevision;
  },

  /** Segmente UNE coupe à partir de points tracés dessus (MedSAM2).
   *
   *  Passe par le relais .NET, jamais par le worker : celui-ci écoute sur 127.0.0.1:8001
   *  et n'authentifie rien, alors que le corpus n'est pas anonymisé.
   *
   *  Le worker répond 501 tant que le modèle n'est pas installé, et l'API relaie en 503 ;
   *  le motif vient du worker et se lit tel quel — c'est lui qui nomme ce qui manque. */
  segmentPrompt(req: {
    /** L'ANALYSE, pas le chemin : le serveur en déduit la série. Le navigateur n'a pas à
     *  désigner un répertoire sous /data, et ne le peut plus. */
    analysis_id: string;
    sop_instance_uid: string;
    segment_index: number;
    points: { x: number; y: number; positive: boolean }[];
  }): Promise<SegmentPromptResult> {
    return fetchAPI<SegmentPromptResult>("/segment/prompt", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  /** Étend une invite MedSAM2 aux coupes voisines — la propagation en z.
   *
   *  Le décrochage du masque à la bifurcation fait dix-sept coupes : autant de clics
   *  sans cet appel. Le worker s'appuie sur le prédicteur VIDÉO de SAM2, qui garde une
   *  mémoire d'une coupe à l'autre — c'est ce qui rend les contours plus réguliers
   *  qu'une répétition d'invites indépendantes.
   *
   *  Compter en dizaines de secondes : ~1 s par coupe machine au repos, jusqu'à 4 sous
   *  charge. Une 409 signifie que la mémoire du worker est prise par une analyse — ce
   *  n'est pas une panne, et le message dit quoi attendre. */
  segmentPropagate(req: {
    analysis_id: string;
    /** La coupe du clic. Elle reçoit un masque, elle aussi. */
    sop_instance_uid: string;
    segment_index: number;
    points: { x: number; y: number; positive: boolean }[];
    /** Dans l'ordre des coupes du viewer : `forward` vers la fin de la série. */
    direction: "forward" | "backward";
    /** Coupes APRÈS celle du clic. Le worker plafonne à 32. */
    slice_count: number;
  }): Promise<SegmentPropagateResult> {
    return fetchAPI<SegmentPropagateResult>("/segment/propagate", {
      method: "POST",
      body: JSON.stringify(req),
    });
  },

  getAnalysisArtifacts(analysisId: string): Promise<Artifact[]> {
    return fetchAPI<Artifact[]>(`/analysis/${analysisId}/outputs`);
  },

  // Health
  healthCheck(): Promise<{ status: string }> {
    return fetchAPI<{ status: string }>("/health");
  },

  healthFull(): Promise<{ database: string; keycloak: string; ml_worker: string }> {
    return fetchAPI<{ database: string; keycloak: string; ml_worker: string }>("/health");
  },

  // Dashboard
  getDashboardSummary(): Promise<DashboardSummary> {
    return fetchAPI<DashboardSummary>("/dashboard/summary");
  },

  getDashboardTrends(period = "30d"): Promise<DashboardTrends> {
    return fetchAPI<DashboardTrends>(`/dashboard/trends?period=${period}`);
  },

  getDashboardStenosisDistribution(): Promise<DashboardStenosisDistribution> {
    return fetchAPI<DashboardStenosisDistribution>("/dashboard/stenosis-distribution");
  },

  getDashboardQueue(): Promise<DashboardQueue> {
    return fetchAPI<DashboardQueue>("/dashboard/queue");
  },

  getDashboardRecent(limit = 10): Promise<DashboardRecentAnalysis[]> {
    return fetchAPI<DashboardRecentAnalysis[]>(`/dashboard/recent?limit=${limit}`);
  },
};
