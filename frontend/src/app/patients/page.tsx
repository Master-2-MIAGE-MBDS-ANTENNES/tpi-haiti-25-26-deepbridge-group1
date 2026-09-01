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

function initials(p: Patient) {
  return `${p.first_name[0] ?? ""}${p.last_name[0] ?? ""}`.toUpperCase();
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
    <div className="min-h-screen bg-slate-900">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">

        {/* En-tête */}
        <div className="flex items-center justify-between mb-8">
          <div>
            <p className="text-sky-400 text-xs font-mono uppercase tracking-widest mb-1">
              Corpus CHU Nice · {PAGE_SIZE} par page
            </p>
            <h1 className="text-2xl font-bold text-white">Patients</h1>
          </div>
          <Link
            href="/patients/new"
            className="bg-sky-600 text-white text-sm font-semibold px-4 py-2.5 rounded-lg hover:bg-sky-500 transition-all shadow-sm hover:shadow-md flex items-center gap-2"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
            </svg>
            Nouveau patient
          </Link>
        </div>

        {/* Recherche */}
        <form onSubmit={handleSearch} className="mb-6 flex gap-2">
          <div className="relative flex-1">
            <svg className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 15.803 7.5 7.5 0 0015.803 15.803z" />
            </svg>
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Rechercher par nom, prénom ou numéro de dossier…"
              className="w-full pl-10 pr-4 py-2.5 border border-slate-600 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-sky-500 focus:border-transparent bg-slate-800 text-slate-200 placeholder-slate-500"
            />
          </div>
          <button
            type="submit"
            className="px-5 py-2.5 bg-slate-700 border border-slate-600 text-slate-200 text-sm font-medium rounded-lg hover:bg-slate-600 transition-colors"
          >
            Rechercher
          </button>
          {search && (
            <button
              type="button"
              onClick={() => { setSearch(""); setPage(0); load(0, ""); }}
              className="px-4 py-2.5 text-sm text-slate-400 hover:text-slate-200 transition-colors"
            >
              ✕ Réinitialiser
            </button>
          )}
        </form>

        {/* Erreur */}
        {error && (
          <div className="mb-4 px-4 py-3 bg-red-500/10 border border-red-500/30 text-red-300 text-sm rounded-lg">
            {error}
          </div>
        )}

        {/* États chargement / vide */}
        {loading ? (
          <div className="flex items-center justify-center py-24 gap-3 text-slate-500 text-sm">
            <span className="w-5 h-5 border-2 border-sky-500 border-t-transparent rounded-full animate-spin" />
            Chargement…
          </div>
        ) : patients.length === 0 ? (
          <div className="text-center py-24">
            <div className="w-14 h-14 bg-slate-800 rounded-full flex items-center justify-center mx-auto mb-4 border border-slate-700">
              <svg className="w-7 h-7 text-slate-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 6a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0zM4.501 20.118a7.5 7.5 0 0114.998 0A17.933 17.933 0 0112 21.75c-2.676 0-5.216-.584-7.499-1.632z" />
              </svg>
            </div>
            <p className="font-medium text-slate-400">Aucun patient trouvé</p>
            {search && <p className="text-sm text-slate-600 mt-1">Essayez un autre terme de recherche</p>}
          </div>
        ) : (
          <div className="bg-slate-800 rounded-xl border border-slate-700 shadow-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="min-w-full">
                <thead>
                  <tr className="bg-slate-900/60 border-b border-slate-700">
                    {["Patient", "Naissance", "Sexe", "N° Dossier", "Statut", "Facteurs de risque", ""].map((h) => (
                      <th key={h} className="px-5 py-3.5 text-left text-xs font-semibold text-sky-400 uppercase tracking-wide">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-700/50">
                  {patients.map((p) => {
                    const age = calcAge(p.date_of_birth);
                    return (
                      <tr key={p.id} className="hover:bg-sky-600/5 transition-colors group">
                        {/* Patient */}
                        <td className="px-5 py-3.5">
                          <Link href={`/patients/${p.id}`} className="flex items-center gap-3">
                            <div className="w-8 h-8 rounded-full bg-sky-600/20 border border-sky-500/30 flex items-center justify-center text-xs font-bold text-sky-300 shrink-0 group-hover:bg-sky-600/30 transition-colors">
                              {initials(p)}
                            </div>
                            <span className="font-medium text-slate-200 group-hover:text-sky-300 transition-colors text-sm">
                              {p.first_name} {p.last_name}
                            </span>
                          </Link>
                        </td>
                        {/* Naissance */}
                        <td className="px-5 py-3.5 text-sm text-slate-400">
                          {formatDate(p.date_of_birth)}
                          {age !== null && <span className="ml-1.5 text-slate-600 text-xs">({age} ans)</span>}
                        </td>
                        {/* Sexe */}
                        <td className="px-5 py-3.5 text-sm text-slate-400">
                          {p.sex === "M" ? "H" : p.sex === "F" ? "F" : p.sex || "—"}
                        </td>
                        {/* N° dossier */}
                        <td className="px-5 py-3.5">
                          <span className="text-xs font-mono text-slate-500 bg-slate-700/60 px-2 py-1 rounded">
                            {p.medical_record_number}
                          </span>
                        </td>
                        {/* Symptomatique */}
                        <td className="px-5 py-3.5">
                          <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                            p.symptomatic
                              ? "bg-red-500/10 text-red-300 border-red-500/30"
                              : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                          }`}>
                            <span className={`w-1.5 h-1.5 rounded-full ${p.symptomatic ? "bg-red-400" : "bg-emerald-400"}`} />
                            {p.symptomatic ? "Symptomatique" : "Asymptomatique"}
                          </span>
                        </td>
                        {/* Facteurs de risque */}
                        <td className="px-5 py-3.5">
                          <div className="flex flex-wrap gap-1">
                            {p.risk_factors.length === 0
                              ? <span className="text-xs text-slate-600">—</span>
                              : p.risk_factors.map((rf: string) => (
                                <span key={rf} className="px-2 py-0.5 bg-sky-600/10 text-sky-300 text-xs rounded-full border border-sky-500/20">
                                  {rf}
                                </span>
                              ))
                            }
                          </div>
                        </td>
                        {/* Actions */}
                        <td className="px-5 py-3.5">
                          <div className="flex items-center gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                            <Link
                              href={`/patients/${p.id}`}
                              className="px-2.5 py-1 text-xs font-medium text-sky-300 border border-sky-500/30 rounded-md hover:bg-sky-600/20 transition-colors"
                            >
                              Voir
                            </Link>
                            <Link
                              href={`/analysis?patient=${p.id}`}
                              className="px-2.5 py-1 text-xs font-medium text-emerald-300 border border-emerald-500/30 rounded-md hover:bg-emerald-600/20 transition-colors"
                            >
                              Analyser
                            </Link>
                            <button
                              onClick={() => setDeleteId(p.id)}
                              className="px-2.5 py-1 text-xs font-medium text-red-400 border border-red-500/20 rounded-md hover:bg-red-500/10 transition-colors"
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
            <div className="flex items-center justify-between px-5 py-3.5 bg-slate-900/40 border-t border-slate-700">
              <span className="text-xs text-slate-500">
                Page {page + 1} · <span className="text-slate-400">{patients.length} résultat{patients.length > 1 ? "s" : ""}</span>
              </span>
              <div className="flex gap-2">
                <button
                  onClick={() => handlePageChange(page - 1)}
                  disabled={page === 0}
                  className="px-3 py-1.5 text-xs border border-slate-600 rounded-lg text-slate-300 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                >
                  ← Précédent
                </button>
                <button
                  onClick={() => handlePageChange(page + 1)}
                  disabled={!hasMore}
                  className="px-3 py-1.5 text-xs border border-slate-600 rounded-lg text-slate-300 hover:bg-slate-700 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
                >
                  Suivant →
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Modal suppression */}
        {deleteId && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
            <div className="bg-slate-800 border border-slate-700 rounded-xl shadow-2xl p-6 max-w-sm w-full mx-4">
              <div className="w-12 h-12 bg-red-500/10 border border-red-500/20 rounded-full flex items-center justify-center mx-auto mb-4">
                <svg className="w-6 h-6 text-red-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
                </svg>
              </div>
              <h2 className="text-base font-semibold text-white text-center mb-2">Supprimer ce patient ?</h2>
              <p className="text-sm text-slate-400 text-center mb-6">
                Cette action est irréversible. Toutes les analyses associées seront également supprimées.
              </p>
              <div className="flex gap-3">
                <button
                  onClick={() => setDeleteId(null)}
                  className="flex-1 px-4 py-2.5 border border-slate-600 rounded-lg text-sm font-medium text-slate-300 hover:bg-slate-700 transition-colors"
                >
                  Annuler
                </button>
                <button
                  onClick={() => confirmDelete(deleteId)}
                  className="flex-1 px-4 py-2.5 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-500 transition-colors"
                >
                  Supprimer
                </button>
              </div>
            </div>
          </div>
        )}

      </div>
    </div>
  );
}
