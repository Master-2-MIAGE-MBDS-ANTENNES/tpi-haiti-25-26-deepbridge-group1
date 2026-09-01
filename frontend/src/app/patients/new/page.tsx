"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/services/api";

const RISK_FACTOR_SUGGESTIONS = [
  "HTA", "Diabète", "Tabagisme", "Hypercholestérolémie",
  "FA", "Obésité", "AOMI", "Insuffisance rénale",
];

const inputBase =
  "w-full px-3 py-2.5 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent transition-colors bg-slate-700 text-slate-200 placeholder-slate-500";

export default function NewPatientPage() {
  const router = useRouter();

  const [form, setForm] = useState({
    firstName: "",
    lastName: "",
    dateOfBirth: "",
    sex: "M",
    medicalRecordNumber: "",
    symptomatic: false,
    notes: "",
  });
  const [riskFactors, setRiskFactors] = useState<string[]>([]);
  const [rfInput, setRfInput]   = useState("");
  const [errors, setErrors]     = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  function set(field: string, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => ({ ...prev, [field]: "" }));
  }

  function toggleRisk(rf: string) {
    setRiskFactors((prev) =>
      prev.includes(rf) ? prev.filter((r) => r !== rf) : [...prev, rf]
    );
  }

  function addCustomRisk() {
    const val = rfInput.trim();
    if (val && !riskFactors.includes(val)) setRiskFactors((prev) => [...prev, val]);
    setRfInput("");
  }

  function removeRisk(rf: string) {
    setRiskFactors((prev) => prev.filter((r) => r !== rf));
  }

  function validate() {
    const e: Record<string, string> = {};
    if (!form.firstName.trim()) e.firstName = "Le prénom est requis.";
    if (!form.lastName.trim())  e.lastName  = "Le nom est requis.";
    if (!form.medicalRecordNumber.trim()) e.medicalRecordNumber = "Le numéro de dossier est requis.";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!validate()) return;
    try {
      setSubmitting(true);
      setApiError(null);
      await api.createPatient({
        first_name: form.firstName.trim(),
        last_name:  form.lastName.trim(),
        date_of_birth: form.dateOfBirth || null,
        sex: form.sex,
        medical_record_number: form.medicalRecordNumber.trim(),
        symptomatic: form.symptomatic,
        risk_factors: riskFactors,
        notes: form.notes.trim(),
      });
      router.push("/patients");
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status
        ?? ((err as { response?: { status?: number } })?.response?.status);
      if (status === 409) {
        setErrors((prev) => ({ ...prev, medicalRecordNumber: "Ce numéro de dossier est déjà utilisé." }));
      } else {
        setApiError("Erreur lors de la création du patient. Veuillez réessayer.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-900">
      <div className="max-w-2xl mx-auto px-4 sm:px-6 py-8">

        {/* En-tête */}
        <div className="mb-7">
          <Link
            href="/patients"
            className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-300 transition-colors mb-5"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
            </svg>
            Retour à la liste
          </Link>
          <p className="text-sky-400 text-xs font-mono uppercase tracking-widest mb-1">Nouveau dossier</p>
          <h1 className="text-2xl font-bold text-white">Créer un patient</h1>
        </div>

        <form onSubmit={handleSubmit} className="space-y-px">

          {/* ── Informations personnelles ── */}
          <div className="bg-slate-800 border border-slate-700 rounded-t-xl px-6 py-5 space-y-4">
            <p className="text-[10px] font-bold text-sky-400 uppercase tracking-widest">Informations personnelles</p>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1.5">
                  Prénom <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  value={form.firstName}
                  onChange={(e) => set("firstName", e.target.value)}
                  placeholder="Isma"
                  className={`${inputBase} ${errors.firstName ? "border-red-500/60" : "border-slate-600"}`}
                />
                {errors.firstName && <p className="text-xs text-red-400 mt-1">{errors.firstName}</p>}
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1.5">
                  Nom <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  value={form.lastName}
                  onChange={(e) => set("lastName", e.target.value)}
                  placeholder="May"
                  className={`${inputBase} ${errors.lastName ? "border-red-500/60" : "border-slate-600"}`}
                />
                {errors.lastName && <p className="text-xs text-red-400 mt-1">{errors.lastName}</p>}
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1.5">Date de naissance</label>
                <input
                  type="date"
                  value={form.dateOfBirth}
                  onChange={(e) => set("dateOfBirth", e.target.value)}
                  max={new Date().toISOString().split("T")[0]}
                  className={`${inputBase} border-slate-600 [color-scheme:dark]`}
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1.5">Sexe</label>
                <div className="flex gap-4 mt-2.5">
                  {[{ val: "M", label: "Homme" }, { val: "F", label: "Femme" }].map(({ val, label }) => (
                    <label key={val} className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="radio"
                        name="sex"
                        value={val}
                        checked={form.sex === val}
                        onChange={() => set("sex", val)}
                        className="w-4 h-4 accent-sky-500"
                      />
                      <span className="text-sm text-slate-300">{label}</span>
                    </label>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* ── Informations médicales ── */}
          <div className="bg-slate-800 border border-t-0 border-slate-700 px-6 py-5 space-y-4">
            <p className="text-[10px] font-bold text-sky-400 uppercase tracking-widest">Informations médicales</p>

            <div>
              <label className="block text-xs font-medium text-slate-400 mb-1.5">
                Numéro de dossier <span className="text-red-400">*</span>
              </label>
              <input
                type="text"
                value={form.medicalRecordNumber}
                onChange={(e) => set("medicalRecordNumber", e.target.value)}
                placeholder="CHU-0001"
                className={`${inputBase} font-mono ${errors.medicalRecordNumber ? "border-red-500/60" : "border-slate-600"}`}
              />
              {errors.medicalRecordNumber && (
                <p className="text-xs text-red-400 mt-1">{errors.medicalRecordNumber}</p>
              )}
            </div>

            {/* Toggle symptomatique */}
            <div className="flex items-center justify-between py-3 px-4 bg-slate-700/40 rounded-lg border border-slate-600/60">
              <div>
                <p className="text-sm font-medium text-slate-200">Symptomatique</p>
                <p className="text-xs text-slate-500 mt-0.5">Le patient présente des symptômes neurologiques</p>
              </div>
              <button
                type="button"
                onClick={() => set("symptomatic", !form.symptomatic)}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-sky-500 focus:ring-offset-2 focus:ring-offset-slate-800 ${
                  form.symptomatic ? "bg-sky-600" : "bg-slate-600"
                }`}
              >
                <span className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                  form.symptomatic ? "translate-x-6" : "translate-x-1"
                }`} />
              </button>
            </div>

            {/* Facteurs de risque */}
            <div>
              <label className="block text-xs font-medium text-slate-400 mb-2">Facteurs de risque</label>

              {/* Suggestions */}
              <div className="flex flex-wrap gap-2 mb-3">
                {RISK_FACTOR_SUGGESTIONS.map((rf) => (
                  <button
                    key={rf}
                    type="button"
                    onClick={() => toggleRisk(rf)}
                    className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                      riskFactors.includes(rf)
                        ? "bg-sky-600 text-white border-sky-600"
                        : "text-slate-400 border-slate-600 hover:border-sky-500/60 hover:text-sky-300"
                    }`}
                  >
                    {riskFactors.includes(rf) ? "✓ " : ""}{rf}
                  </button>
                ))}
              </div>

              {/* Tags sélectionnés */}
              {riskFactors.length > 0 && (
                <div className="flex flex-wrap gap-1.5 mb-3">
                  {riskFactors.map((rf) => (
                    <span key={rf} className="inline-flex items-center gap-1 px-2.5 py-1 bg-sky-600/10 text-sky-300 text-xs rounded-full border border-sky-500/20">
                      {rf}
                      <button type="button" onClick={() => removeRisk(rf)} className="hover:text-sky-100 ml-0.5">×</button>
                    </span>
                  ))}
                </div>
              )}

              {/* Saisie personnalisée */}
              <div className="flex gap-2">
                <input
                  type="text"
                  value={rfInput}
                  onChange={(e) => setRfInput(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addCustomRisk(); } }}
                  placeholder="Autre facteur… (Entrée pour ajouter)"
                  className={`${inputBase} flex-1 border-slate-600`}
                />
                <button
                  type="button"
                  onClick={addCustomRisk}
                  disabled={!rfInput.trim()}
                  className="px-3 py-2 text-sm border border-slate-600 rounded-lg text-slate-300 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                >
                  + Ajouter
                </button>
              </div>
            </div>
          </div>

          {/* ── Notes cliniques ── */}
          <div className="bg-slate-800 border border-t-0 border-slate-700 rounded-b-xl px-6 py-5">
            <label className="block text-[10px] font-bold text-sky-400 uppercase tracking-widest mb-3">
              Notes cliniques
            </label>
            <textarea
              value={form.notes}
              onChange={(e) => set("notes", e.target.value)}
              placeholder="Antécédents, observations cliniques, remarques…"
              rows={4}
              className={`${inputBase} border-slate-600 resize-none`}
            />
          </div>

          {/* Erreur API */}
          {apiError && (
            <div className="px-4 py-3 bg-red-500/8 border border-red-500/30 text-red-300 text-sm rounded-lg mt-2">
              {apiError}
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center justify-end gap-3 pt-4">
            <Link
              href="/patients"
              className="px-5 py-2.5 text-sm font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-800 transition-colors"
            >
              Annuler
            </Link>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2.5 text-sm font-semibold text-white bg-sky-600 rounded-lg hover:bg-sky-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {submitting ? (
                <>
                  <span className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Création…
                </>
              ) : (
                <>
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
                  </svg>
                  Créer le patient
                </>
              )}
            </button>
          </div>

        </form>
      </div>
    </div>
  );
}
