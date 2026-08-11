const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ── Types ──────────────────────────────────────────────────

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
  date_of_birth?: string;
  sex?: string;
  medical_record_number: string;
  symptomatic?: boolean;
  risk_factors?: string[];
  notes?: string;
}

export interface AnalysisResponse {
  id: string;
  patient_id: string;
  status: string;
  right_carotid: StenosisResult | null;
  left_carotid:  StenosisResult | null;
  success_probability: number | null;
  complication_risk:   number | null;
  recommendation: string | null;
  recommendation_rationale: string;
  llm_report: string;
  created_at: string;
  completed_at: string | null;
}

export interface StenosisResult {
  d_stenosis: number;
  d_distal:   number;
  d_bulb:     number;
  nascet_percent: number;
  ecst_percent:   number;
  severity: string;
}

// ── Fetch helper ───────────────────────────────────────────

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${endpoint}`, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const msg = await res.text();
    throw new Error(`API ${res.status}: ${msg}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

// ── API ────────────────────────────────────────────────────

export const api = {
  // Patients
  getPatients(search?: string, skip = 0, limit = 20): Promise<Patient[]> {
    const p = new URLSearchParams();
    if (search) p.set("search", search);
    if (skip > 0) p.set("skip", String(skip));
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

  // Analyses
  getPatientAnalyses(patientId: string): Promise<AnalysisResponse[]> {
    return fetchAPI<AnalysisResponse[]>(`/analysis/patient/${patientId}`);
  },

  requestAnalysis(patientId: string, dicomPath: string): Promise<AnalysisResponse> {
    return fetchAPI<AnalysisResponse>("/analysis/", {
      method: "POST",
      body: JSON.stringify({ patient_id: patientId, dicom_path: dicomPath }),
    });
  },

  getAnalysisStatus(id: string): Promise<AnalysisResponse> {
    return fetchAPI<AnalysisResponse>(`/analysis/${id}`);
  },

  // Health
  healthCheck(): Promise<{ status: string }> {
    return fetchAPI("/health");
  },
};
