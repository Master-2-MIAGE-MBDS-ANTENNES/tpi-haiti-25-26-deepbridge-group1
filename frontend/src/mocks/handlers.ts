import { http, HttpResponse, delay } from "msw";
import { MOCK_PATIENTS, MOCK_ANALYSES } from "./data";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const NET = () => delay(250);

export const handlers = [

  http.get(`${API}/health`, async () => {
    await NET();
    return HttpResponse.json({ status: "ok (mock)" });
  }),

  // ── Patients ──────────────────────────────────────────────

  http.get(`${API}/patients/`, async ({ request }) => {
    await NET();
    const url    = new URL(request.url);
    const search = url.searchParams.get("search")?.toLowerCase();
    const skip   = parseInt(url.searchParams.get("skip")  || "0");
    const limit  = parseInt(url.searchParams.get("limit") || "20");

    let results = [...MOCK_PATIENTS];
    if (search) {
      results = results.filter((p) =>
        p.last_name.toLowerCase().includes(search) ||
        p.first_name.toLowerCase().includes(search) ||
        p.medical_record_number.toLowerCase().includes(search)
      );
    }
    return HttpResponse.json(results.slice(skip, skip + limit));
  }),

  http.get(`${API}/patients/:id`, async ({ params }) => {
    await NET();
    const patient = MOCK_PATIENTS.find((p) => p.id === params.id);
    if (!patient) return HttpResponse.json({ detail: "Patient non trouvé" }, { status: 404 });
    return HttpResponse.json(patient);
  }),

  http.post(`${API}/patients/`, async ({ request }) => {
    await NET();
    const body = await request.json() as Record<string, unknown>;
    const newPatient = {
      id: "p-" + Date.now(),
      first_name: body.first_name as string,
      last_name:  body.last_name  as string,
      date_of_birth: (body.date_of_birth as string) ?? null,
      sex:  (body.sex  as string)  ?? "M",
      medical_record_number: body.medical_record_number as string,
      symptomatic:  (body.symptomatic  as boolean)  ?? false,
      risk_factors: (body.risk_factors as string[]) ?? [],
      notes: (body.notes as string) ?? "",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      // Extended display fields — populated after first analysis
      stenosis_percent: null,
      severity: null,
      suivi_status: "Surveillance" as const,
      doctor: null,
      last_exam_date: null,
    };
    MOCK_PATIENTS.unshift(newPatient);
    return HttpResponse.json(newPatient, { status: 201 });
  }),

  http.put(`${API}/patients/:id`, async ({ params, request }) => {
    await NET();
    const idx = MOCK_PATIENTS.findIndex((p) => p.id === params.id);
    if (idx === -1) return HttpResponse.json({ detail: "Patient non trouvé" }, { status: 404 });
    const body = await request.json() as Record<string, unknown>;
    MOCK_PATIENTS[idx] = { ...MOCK_PATIENTS[idx], ...body, updated_at: new Date().toISOString() };
    return HttpResponse.json(MOCK_PATIENTS[idx]);
  }),

  http.delete(`${API}/patients/:id`, async ({ params }) => {
    await NET();
    const idx = MOCK_PATIENTS.findIndex((p) => p.id === params.id);
    if (idx === -1) return HttpResponse.json({ detail: "Patient non trouvé" }, { status: 404 });
    MOCK_PATIENTS.splice(idx, 1);
    return new HttpResponse(null, { status: 204 });
  }),

  // ── DICOM Upload ──────────────────────────────────────────

  http.post(`${API}/patients/:id/dicom/upload`, async () => {
    await delay(2000);
    return HttpResponse.json({ success: true });
  }),

  // ── Analyses ──────────────────────────────────────────────

  http.get(`${API}/analysis/patient/:patientId`, async ({ params }) => {
    await NET();
    return HttpResponse.json(MOCK_ANALYSES.filter((a) => a.patient_id === params.patientId));
  }),

  http.post(`${API}/analysis/`, async ({ request }) => {
    await NET();
    const body = await request.json() as Record<string, unknown>;
    const newAnalysis = {
      id: "a-" + Date.now(),
      patient_id: body.patient_id as string,
      status: "pending",
      right_carotid: null, left_carotid: null,
      success_probability: null, complication_risk: null,
      recommendation: null, recommendation_rationale: "",
      llm_report: "", created_at: new Date().toISOString(), completed_at: null,
    };
    MOCK_ANALYSES.push(newAnalysis);
    setTimeout(() => { newAnalysis.status = "running"; }, 3000);
    setTimeout(() => {
      Object.assign(newAnalysis, {
        status: "completed",
        right_carotid: { d_stenosis: 2.1, d_distal: 5.2, d_bulb: 6.1, nascet_percent: 59, ecst_percent: 69, severity: "moderate" },
        left_carotid:  { d_stenosis: 3.9, d_distal: 5.1, d_bulb: 6.0, nascet_percent: 22, ecst_percent: 35, severity: "mild" },
        success_probability: 0.84, complication_risk: 0.05,
        recommendation: "surgery",
        recommendation_rationale: "Sténose modérée, chirurgie recommandée.",
        llm_report: "## Rapport\n\nSténose modérée détectée. Chirurgie recommandée.",
        completed_at: new Date().toISOString(),
      });
    }, 8000);
    return HttpResponse.json(newAnalysis, { status: 201 });
  }),

  http.get(`${API}/analysis/:id`, async ({ params }) => {
    await NET();
    const a = MOCK_ANALYSES.find((a) => a.id === params.id);
    if (!a) return HttpResponse.json({ detail: "Analyse non trouvée" }, { status: 404 });
    return HttpResponse.json(a);
  }),
];
