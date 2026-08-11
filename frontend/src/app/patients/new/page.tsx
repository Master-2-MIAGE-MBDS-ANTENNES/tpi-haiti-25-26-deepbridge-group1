"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "@/services/api";

const RISK_FACTOR_SUGGESTIONS = [
  "HTA", "Diabète", "Tabagisme", "Hypercholestérolémie",
  "FA", "Obésité", "AOMI", "Insuffisance rénale",
];

export default function NewPatientPage() {
  const router = useRouter();

  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    date_of_birth: "",
    sex: "M",
    medical_record_number: "",
    symptomatic: false,
    notes: "",
  });
  const [riskFactors, setRiskFactors] = useState<string[]>([]);
  const [rfInput, setRfInput] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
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
    if (val && !riskFactors.includes(val)) {
      setRiskFactors((prev) => [...prev, val]);
    }
    setRfInput("");
  }

  function removeRisk(rf: string) {
    setRiskFactors((prev) => prev.filter((r) => r !== rf));
  }

  function validate() {
    const e: Record<string, string> = {};
    if (!form.first_name.trim()) e.first_name = "Le prénom est requis.";
    if (!form.last_name.trim())  e.last_name  = "Le nom est requis.";
    if (!form.medical_record_number.trim()) e.medical_record_number = "Le numéro de dossier est requis.";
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
        first_name: form.first_name.trim(),
        last_name:  form.last_name.trim(),
        date_of_birth: form.date_of_birth || undefined,
        sex: form.sex,
        medical_record_number: form.medical_record_number.trim(),
        symptomatic: form.symptomatic,
        risk_factors: riskFactors,
        notes: form.notes.trim(),
      });
      router.push("/patients");
    } catch {
      setApiError("Erreur lors de la création du patient. Veuillez réessayer.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 lg:px-8 py-8">

      {/* En-tête */}
      <div className="mb-6">
        <Link
          href="/patients"
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-sky-600 transition-colors mb-4"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M15 19l-7-7 7-7" />
          </svg>
          Retour à la liste
        </Link>
        <h1 className="text-2xl font-bold text-gray-900">Nouveau patient</h1>
        <p className="text-sm text-gray-500 mt-0.5">Créer un nouveau dossier patient</p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-5">

        {/* Informations personnelles */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-4">
          <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
            Informations personnelles
          </h2>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Prénom <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                value={form.first_name}
                onChange={(e) => set("first_name", e.target.value)}
                placeholder="Jean"
                className={`w-full px-3 py-2.5 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent transition-colors ${
                  errors.first_name ? "border-red-400 bg-red-50" : "border-gray-300"
                }`}
              />
              {errors.first_name && (
                <p className="text-xs text-red-500 mt-1">{errors.first_name}</p>
              )}
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Nom <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                value={form.last_name}
                onChange={(e) => set("last_name", e.target.value)}
                placeholder="Dupont"
                className={`w-full px-3 py-2.5 text-sm border rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent transition-colors ${
                  errors.last_name ? "border-red-400 bg-red-50" : "border-gray-300"
                }`}
              />
              {errors.last_name && (
                <p className="text-xs text-red-500 mt-1">{errors.last_name}</p>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Date de naissance
              </label>
              <input
                type="date"
                value={form.date_of_birth}
                onChange={(e) => set("date_of_birth", e.target.value)}
                max={new Date().toISOString().split("T")[0]}
                className="w-full px-3 py-2.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1.5">
                Sexe
              </label>
              <div className="flex gap-3 mt-1">
                {[{ val: "M", label: "Homme" }, { val: "F", label: "Femme" }].map(({ val, label }) => (
                  <label key={val} className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="radio"
                      name="sex"
                      value={val}
                      checked={form.sex === val}
                      onChange={() => set("sex", val)}
                      className="w-4 h-4 text-sky-600 focus:ring-sky-500 border-gray-300"
                    />
                    <span className="text-sm text-gray-700">{label}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Informations médicales */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6 space-y-4">
          <h2 className="text-sm font-semibold text-gray-700 uppercase tracking-wide">
            Informations médicales
          </h2>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1.5">
              Numéro de dossier <span className="text-red-500">*</span>
            </label>
            <input
              type="text"
              value={form.medical_record_number}
              onChange={(e) => set("medical_record_number", e.target.value)}
              placeholder="PAT-2024-0001"
              className={`w-full px-3 py-2.5 text-sm font-mono border rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent transition-colors ${
                errors.medical_record_number ? "border-red-400 bg-red-50" : "border-gray-300"
              }`}
            />
            {errors.medical_record_number && (
              <p className="text-xs text-red-500 mt-1">{errors.medical_record_number}</p>
            )}
          </div>

          {/* Symptomatique */}
          <div className="flex items-center justify-between py-2.5 px-4 bg-gray-50 rounded-lg border border-gray-200">
            <div>
              <p className="text-sm font-medium text-gray-700">Symptomatique</p>
              <p className="text-xs text-gray-500 mt-0.5">Le patient présente des symptômes neurologiques</p>
            </div>
            <button
              type="button"
              onClick={() => set("symptomatic", !form.symptomatic)}
              className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-sky-500 focus:ring-offset-2 ${
                form.symptomatic ? "bg-sky-600" : "bg-gray-300"
              }`}
            >
              <span
                className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
                  form.symptomatic ? "translate-x-6" : "translate-x-1"
                }`}
              />
            </button>
          </div>

          {/* Facteurs de risque */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Facteurs de risque
            </label>

            {/* Suggestions */}
            <div className="flex flex-wrap gap-2 mb-3">
              {RISK_FACTOR_SUGGESTIONS.map((rf) => (
                <button
                  key={rf}
                  type="button"
                  onClick={() => toggleRisk(rf)}
                  className={`px-3 py-1 text-xs rounded-full border font-medium transition-colors ${
                    riskFactors.includes(rf)
                      ? "bg-sky-600 text-white border-sky-600"
                      : "bg-white text-gray-600 border-gray-300 hover:border-sky-400 hover:text-sky-600"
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
                  <span
                    key={rf}
                    className="inline-flex items-center gap-1 px-2.5 py-1 bg-sky-50 text-sky-700 text-xs rounded-full border border-sky-200"
                  >
                    {rf}
                    <button
                      type="button"
                      onClick={() => removeRisk(rf)}
                      className="hover:text-sky-900 ml-0.5"
                    >
                      ×
                    </button>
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
                className="flex-1 px-3 py-2 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent"
              />
              <button
                type="button"
                onClick={addCustomRisk}
                disabled={!rfInput.trim()}
                className="px-3 py-2 text-sm border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                + Ajouter
              </button>
            </div>
          </div>
        </div>

        {/* Notes */}
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
          <label className="block text-sm font-semibold text-gray-700 uppercase tracking-wide mb-3">
            Notes cliniques
          </label>
          <textarea
            value={form.notes}
            onChange={(e) => set("notes", e.target.value)}
            placeholder="Antécédents, observations cliniques, remarques…"
            rows={4}
            className="w-full px-3 py-2.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent resize-none"
          />
        </div>

        {/* Erreur API */}
        {apiError && (
          <div className="px-4 py-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">
            {apiError}
          </div>
        )}

        {/* Actions */}
        <div className="flex items-center justify-end gap-3 pt-1">
          <Link
            href="/patients"
            className="px-5 py-2.5 text-sm font-medium text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
          >
            Annuler
          </Link>
          <button
            type="submit"
            disabled={submitting}
            className="px-5 py-2.5 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-700 disabled:opacity-60 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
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
  );
}
