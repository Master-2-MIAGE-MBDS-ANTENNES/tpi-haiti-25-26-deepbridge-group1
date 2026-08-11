import type { Patient, AnalysisResponse } from "@/services/api";

// Champs étendus pour l'affichage (en attendant que le backend les fournisse)
export type PatientDisplay = Patient & {
  stenosis_percent: number | null;
  severity: "Légère" | "Modérée" | "Sévère" | "Critique" | null;
  suivi_status: "Stable" | "Suivi" | "Surveillance" | "Intervention recommandée" | null;
  doctor: string | null;
  last_exam_date: string | null;
};

export const MOCK_PATIENTS: PatientDisplay[] = [
  {
    id: "p-001", first_name: "Jean", last_name: "Dupont",
    date_of_birth: "1956-03-12", sex: "M",
    medical_record_number: "PAT-2024-0001", symptomatic: true,
    risk_factors: ["HTA", "Diabète"], notes: "AIT en janvier 2024.",
    created_at: "2024-01-15T08:30:00Z", updated_at: "2024-05-15T10:00:00Z",
    stenosis_percent: 75, severity: "Sévère", suivi_status: "Suivi",
    doctor: "Dr. Martin Dupont", last_exam_date: "2024-05-15",
  },
  {
    id: "p-002", first_name: "Marie", last_name: "Lefèvre",
    date_of_birth: "1951-07-25", sex: "F",
    medical_record_number: "PAT-2024-0002", symptomatic: false,
    risk_factors: ["HTA", "Hypercholestérolémie"], notes: "",
    created_at: "2024-02-03T09:00:00Z", updated_at: "2024-05-12T09:00:00Z",
    stenosis_percent: 50, severity: "Modérée", suivi_status: "Surveillance",
    doctor: "Dr. Sophie Bernard", last_exam_date: "2024-05-12",
  },
  {
    id: "p-003", first_name: "Pierre", last_name: "Garnier",
    date_of_birth: "1964-11-03", sex: "M",
    medical_record_number: "PAT-2024-0003", symptomatic: false,
    risk_factors: ["Tabagisme"], notes: "",
    created_at: "2024-02-20T11:15:00Z", updated_at: "2024-05-10T11:15:00Z",
    stenosis_percent: 30, severity: "Légère", suivi_status: "Stable",
    doctor: "Dr. Martin Dupont", last_exam_date: "2024-05-10",
  },
  {
    id: "p-004", first_name: "Anne", last_name: "Bernard",
    date_of_birth: "1959-02-18", sex: "F",
    medical_record_number: "PAT-2024-0004", symptomatic: true,
    risk_factors: ["HTA", "FA", "Diabète"], notes: "AVC ischémique 2023.",
    created_at: "2024-03-05T14:00:00Z", updated_at: "2024-05-08T14:00:00Z",
    stenosis_percent: 90, severity: "Critique", suivi_status: "Intervention recommandée",
    doctor: "Dr. Sophie Bernard", last_exam_date: "2024-05-08",
  },
  {
    id: "p-005", first_name: "Luc", last_name: "Charpentier",
    date_of_birth: "1949-09-30", sex: "M",
    medical_record_number: "PAT-2024-0005", symptomatic: true,
    risk_factors: ["HTA", "Tabagisme", "AOMI"], notes: "Sténose connue.",
    created_at: "2024-03-18T08:45:00Z", updated_at: "2024-05-05T08:45:00Z",
    stenosis_percent: 70, severity: "Sévère", suivi_status: "Suivi",
    doctor: "Dr. Martin Dupont", last_exam_date: "2024-05-05",
  },
  {
    id: "p-006", first_name: "Sophie", last_name: "Dubois",
    date_of_birth: "1963-01-22", sex: "F",
    medical_record_number: "PAT-2024-0006", symptomatic: false,
    risk_factors: ["Obésité", "Hypercholestérolémie"], notes: "",
    created_at: "2024-04-01T10:00:00Z", updated_at: "2024-05-02T10:00:00Z",
    stenosis_percent: 40, severity: "Modérée", suivi_status: "Surveillance",
    doctor: "Dr. Sophie Bernard", last_exam_date: "2024-05-02",
  },
  {
    id: "p-007", first_name: "François", last_name: "Thomas",
    date_of_birth: "1957-06-14", sex: "M",
    medical_record_number: "PAT-2024-0007", symptomatic: false,
    risk_factors: ["HTA"], notes: "",
    created_at: "2024-04-10T09:00:00Z", updated_at: "2024-04-28T09:00:00Z",
    stenosis_percent: 20, severity: "Légère", suivi_status: "Stable",
    doctor: "Dr. Martin Dupont", last_exam_date: "2024-04-28",
  },
  {
    id: "p-008", first_name: "Nathalie", last_name: "Moreau",
    date_of_birth: "1954-12-07", sex: "F",
    medical_record_number: "PAT-2024-0008", symptomatic: false,
    risk_factors: ["Diabète", "HTA"], notes: "",
    created_at: "2024-04-20T14:00:00Z", updated_at: "2024-04-25T14:00:00Z",
    stenosis_percent: 60, severity: "Modérée", suivi_status: "Surveillance",
    doctor: "Dr. Sophie Bernard", last_exam_date: "2024-04-25",
  },
];

export const MOCK_ANALYSES: AnalysisResponse[] = [
  {
    id: "a-001", patient_id: "p-001", status: "completed",
    right_carotid: { d_stenosis: 1.3, d_distal: 5.2, d_bulb: 6.1, nascet_percent: 75, ecst_percent: 82, severity: "severe" },
    left_carotid:  { d_stenosis: 3.8, d_distal: 5.0, d_bulb: 6.0, nascet_percent: 24, ecst_percent: 37, severity: "mild" },
    success_probability: 0.87, complication_risk: 0.04,
    recommendation: "surgery",
    recommendation_rationale: "Sténose sévère à droite chez un patient symptomatique.",
    llm_report: "## Rapport — Jean Dupont\n\nSténose **sévère (75% NASCET)** à droite. Chirurgie recommandée.",
    created_at: "2024-05-15T10:00:00Z", completed_at: "2024-05-15T10:08:00Z",
  },
  {
    id: "a-002", patient_id: "p-004", status: "completed",
    right_carotid: { d_stenosis: 0.5, d_distal: 5.0, d_bulb: 5.8, nascet_percent: 90, ecst_percent: 95, severity: "critical" },
    left_carotid:  { d_stenosis: 2.5, d_distal: 5.0, d_bulb: 5.8, nascet_percent: 50, ecst_percent: 60, severity: "moderate" },
    success_probability: 0.75, complication_risk: 0.10,
    recommendation: "surgery",
    recommendation_rationale: "Sténose critique à droite. Intervention urgente.",
    llm_report: "## Rapport — Anne Bernard\n\nSténose **critique (90% NASCET)** à droite. Intervention urgente recommandée.",
    created_at: "2024-05-08T08:30:00Z", completed_at: "2024-05-08T08:42:00Z",
  },
  {
    id: "a-003", patient_id: "p-005", status: "running",
    right_carotid: null, left_carotid: null,
    success_probability: null, complication_risk: null,
    recommendation: null, recommendation_rationale: "",
    llm_report: "", created_at: "2024-05-05T16:30:00Z", completed_at: null,
  },
];
