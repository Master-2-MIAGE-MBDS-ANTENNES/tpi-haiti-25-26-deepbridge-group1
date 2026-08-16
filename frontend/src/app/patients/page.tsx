"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { api, type Patient } from "@/services/api";

const PAGE_SIZE = 20;

function formatDate(iso: string | null) {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

function calcAge(dob: string | null) {
  if (!dob) return null;
  return Math.floor((Date.now() - new Date(dob).getTime()) / (1000 * 60 * 60 * 24 * 365.25));
}

export default function PatientsPage() {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [search, setSearch]     = useState("");
  const [loading, setLoading]   = useState(true);
  const [page, setPage]         = useState(0);
  const [hasMore, setHasMore]   = useState(true);
  const [deleteId, setDeleteId] = useState<string | null>(null);
  const [error, setError]       = useState<string | null>(null);

  const load = useCallback(async (p: number, q: string) => {
    try {
      setLoading(true);
      setError(null);
      const data = await api.getPatients(q || undefined, p * PAGE_SIZE, PAGE_SIZE);
      const sorted = [...data].sort((a, b) =>
        a.medical_record_number.localeCompare(b.medical_record_number, undefined, { numeric: true })
      );
      setPatients(sorted);
      setHasMore(data.length === PAGE_SIZE);
    } catch {
      setError("Impossible de charger les patients.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(0, ""); }, [load]);

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    setPage(0);
    load(0, search);
  }

  function handlePageChange(next: number) {
    setPage(next);
    load(next, search);
  }

  async function confirmDelete(id: string) {
    try {
      await api.deletePatient(id);
      setPatients((prev) => prev.filter((p) => p.id !== id));
    } catch {
      setError("Erreur lors de la suppression.");
    } finally {
      setDeleteId(null);
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">

      {/* En-tête */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Patients</h1>
          <p className="text-sm text-gray-500 mt-0.5">Gestion des dossiers patients</p>
        </div>
        <Link
          href="/patients/new"
          className="bg-sky-600 text-white text-sm font-medium px-4 py-2.5 rounded-lg hover:bg-sky-700 transition-colors flex items-center gap-2"
        >
          <span className="text-lg leading-none">+</span>
          Nouveau patient
        </Link>
      </div>

      {/* Recherche */}
      <form onSubmit={handleSearch} className="mb-6 flex gap-2">
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Rechercher par nom, prénom ou numéro de dossier…"
          className="flex-1 px-4 py-2.5 border border-gray-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent"
        />
        <button
          type="submit"
          className="px-5 py-2.5 bg-gray-100 border border-gray-300 text-sm font-medium rounded-lg hover:bg-gray-200 transition-colors"
        >
          Rechercher
        </button>
        {search && (
          <button
            type="button"
            onClick={() => { setSearch(""); setPage(0); load(0, ""); }}
            className="px-4 py-2.5 text-sm text-gray-500 hover:text-gray-700"
          >
            ✕ Réinitialiser
          </button>
        )}
      </form>

      {/* Erreur */}
      {error && (
        <div className="mb-4 px-4 py-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg">
          {error}
        </div>
      )}

      {/* Tableau */}
      {loading ? (
        <div className="text-center py-20 text-gray-400 text-sm">Chargement…</div>
      ) : patients.length === 0 ? (
        <div className="text-center py-20 text-gray-400">
          <div className="text-4xl mb-3">👤</div>
          <p className="font-medium text-gray-500">Aucun patient trouvé</p>
          {search && <p className="text-sm mt-1">Essayez un autre terme de recherche</p>}
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-100">
              <thead className="bg-gray-50">
                <tr>
                  {["Nom", "Date de naissance", "Sexe", "N° Dossier", "Symptomatique", "Facteurs de risque", "Actions"].map((h) => (
                    <th key={h} className="px-5 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {patients.map((p) => {
                  const age = calcAge(p.date_of_birth);
                  return (
                    <tr key={p.id} className="hover:bg-sky-50/40 transition-colors">
                      <td className="px-5 py-4">
                        <Link href={`/patients/${p.id}`} className="font-medium text-gray-900 hover:text-sky-600 transition-colors">
                          {p.first_name} {p.last_name}
                        </Link>
                      </td>
                      <td className="px-5 py-4 text-sm text-gray-600">
                        {formatDate(p.date_of_birth)}
                        {age !== null && <span className="ml-1.5 text-gray-400 text-xs">({age} ans)</span>}
                      </td>
                      <td className="px-5 py-4 text-sm text-gray-600">
                        {p.sex === "M" ? "Homme" : p.sex === "F" ? "Femme" : p.sex || "—"}
                      </td>
                      <td className="px-5 py-4 text-sm font-mono text-gray-500">
                        {p.medical_record_number}
                      </td>
                      <td className="px-5 py-4">
                        <span className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold ${
                          p.symptomatic
                            ? "bg-red-100 text-red-700"
                            : "bg-emerald-100 text-emerald-700"
                        }`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${p.symptomatic ? "bg-red-500" : "bg-emerald-500"}`} />
                          {p.symptomatic ? "Oui" : "Non"}
                        </span>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex flex-wrap gap-1">
                          {p.risk_factors.length === 0
                            ? <span className="text-xs text-gray-400">—</span>
                            : p.risk_factors.map((rf: string) => (
                              <span key={rf} className="px-2 py-0.5 bg-sky-50 text-sky-700 text-xs rounded-full border border-sky-200">
                                {rf}
                              </span>
                            ))
                          }
                        </div>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center gap-3 text-sm">
                          <Link href={`/patients/${p.id}`} className="text-sky-600 hover:text-sky-800 font-medium">
                            Voir
                          </Link>
                          <Link href={`/analysis?patient=${p.id}`} className="text-emerald-600 hover:text-emerald-800 font-medium">
                            Analyser
                          </Link>
                          <button
                            onClick={() => setDeleteId(p.id)}
                            className="text-red-400 hover:text-red-600 font-medium"
                          >
                            Supprimer
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between px-5 py-3 bg-gray-50 border-t border-gray-100">
            <span className="text-sm text-gray-500">
              Page {page + 1} · {patients.length} résultat{patients.length > 1 ? "s" : ""}
            </span>
            <div className="flex gap-2">
              <button
                onClick={() => handlePageChange(page - 1)}
                disabled={page === 0}
                className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg hover:bg-gray-100 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                ← Précédent
              </button>
              <button
                onClick={() => handlePageChange(page + 1)}
                disabled={!hasMore}
                className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg hover:bg-gray-100 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                Suivant →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal suppression */}
      {deleteId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm">
          <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
            <div className="text-2xl mb-3">🗑️</div>
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Supprimer ce patient ?</h2>
            <p className="text-sm text-gray-500 mb-6">
              Cette action est irréversible. Toutes les analyses associées seront également supprimées.
            </p>
            <div className="flex gap-3">
              <button
                onClick={() => setDeleteId(null)}
                className="flex-1 px-4 py-2.5 border border-gray-300 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 transition-colors"
              >
                Annuler
              </button>
              <button
                onClick={() => confirmDelete(deleteId)}
                className="flex-1 px-4 py-2.5 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700 transition-colors"
              >
                Supprimer
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}
