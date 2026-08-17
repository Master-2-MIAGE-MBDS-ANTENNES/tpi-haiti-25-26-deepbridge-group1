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

// ── Token (Keycloak JWT) ─────────────────────────────────────

let _token: string | null = null;
export function setToken(token: string | null) { _token = token; }
export function getToken() { return _token; }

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
    throw new Error(json.message || `Erreur API ${res.status}`);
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

  // DICOM upload — multipart
  uploadDicom(patientId: string, file: File): Promise<{ path: string }> {
    const form = new FormData();
    form.append("file", file);
    const token = getToken();
    return fetch(`${API_BASE}/images/upload/${patientId}`, {
      method: "POST",
      body: form,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }).then((r) => r.json());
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

  // Health
  healthCheck(): Promise<{ status: string }> {
    return fetchAPI<{ status: string }>("/health");
  },
};
