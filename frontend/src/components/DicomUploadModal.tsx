"use client";

import { useState, useRef, useCallback } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/services/api";

interface Props {
  patientId: string;
  patientName: string;
  onClose: () => void;
  onSuccess: () => void;
}

const MAX_FILES = 20;

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function isDicom(file: File) {
  return file.name.toLowerCase().endsWith(".dcm") || file.type === "application/dicom";
}

export function DicomUploadModal({ patientId, patientName, onClose, onSuccess }: Props) {
  const router = useRouter();
  const [files, setFiles]         = useState<File[]>([]);
  const [dragging, setDragging]   = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress]   = useState(0);
  const [done, setDone]           = useState(false);
  const [error, setError]         = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const addFiles = useCallback((list: FileList | null) => {
    if (!list) return;
    const valid = Array.from(list).filter(isDicom);
    const invalid = Array.from(list).length - valid.length;
    if (invalid > 0) setError(`${invalid} fichier(s) ignoré(s) — seuls les fichiers .dcm sont acceptés.`);
    else setError(null);
    setFiles((prev) => {
      const merged = [...prev, ...valid];
      return merged.slice(0, MAX_FILES);
    });
  }, []);

  function removeFile(i: number) {
    setFiles((prev) => prev.filter((_, idx) => idx !== i));
  }

  function onDragOver(e: React.DragEvent) { e.preventDefault(); setDragging(true); }
  function onDragLeave() { setDragging(false); }
  function onDrop(e: React.DragEvent) {
    e.preventDefault(); setDragging(false);
    addFiles(e.dataTransfer.files);
  }

  async function handleUpload() {
    if (files.length === 0) return;
    setUploading(true); setError(null); setProgress(0);

    try {
      // Les lots retombent dans le MÊME dossier : le premier ouvre la série, les suivants
      // la complètent en renvoyant la référence rendue. Une analyse porte sur un
      // répertoire — un dépôt éclaté en dossiers séparés ne serait pas analysable.
      let seriesRef: string | null = null;

      for (let i = 0; i < files.length; i += MAX_FILES) {
        const batch = files.slice(i, i + MAX_FILES);
        const form = new FormData();
        batch.forEach((f) => form.append("files", f));
        if (seriesRef) form.append("seriesRef", seriesRef);

        const res = await api.uploadDicomBatch(patientId, form);
        seriesRef = res.series_ref;

        // Progression RÉELLE : coupes envoyées sur coupes à envoyer. L'ancienne version
        // avançait au hasard toutes les 180 ms — un chiffre inventé sur un écran médical
        // se lit comme une information.
        setProgress(Math.round(((i + batch.length) / files.length) * 100));
      }
      setDone(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Erreur lors de l'upload.");
      setUploading(false);
    }
  }

  const totalSize = files.reduce((s, f) => s + f.size, 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg">

        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <div>
            <h2 className="text-base font-semibold text-gray-900">Importer des fichiers DICOM</h2>
            <p className="text-xs text-gray-500 mt-0.5">{patientName}</p>
          </div>
          {!uploading && (
            <button onClick={onClose} className="text-gray-400 hover:text-gray-600 transition-colors">
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          )}
        </div>

        <div className="px-6 py-5 space-y-4">

          {/* Drop zone */}
          {!done && (
            <div
              onDragOver={onDragOver}
              onDragLeave={onDragLeave}
              onDrop={onDrop}
              onClick={() => inputRef.current?.click()}
              className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors ${
                dragging
                  ? "border-sky-400 bg-sky-50"
                  : "border-gray-300 hover:border-gray-400 bg-gray-50 hover:bg-gray-100"
              }`}
            >
              <input
                ref={inputRef}
                type="file"
                multiple
                accept=".dcm,application/dicom"
                className="hidden"
                onChange={(e) => addFiles(e.target.files)}
              />
              <svg className="w-8 h-8 text-gray-400 mx-auto mb-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
              </svg>
              <p className="text-sm font-medium text-gray-700">
                {dragging ? "Relâchez pour ajouter" : "Glissez-déposez vos fichiers ici"}
              </p>
              <p className="text-xs text-gray-400 mt-1">ou cliquez pour parcourir</p>
              <p className="text-xs text-gray-400 mt-2">Fichiers .dcm uniquement · max {MAX_FILES} fichiers par envoi</p>
            </div>
          )}

          {/* File list */}
          {files.length > 0 && !done && (
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-medium text-gray-600">
                  {files.length} fichier{files.length > 1 ? "s" : ""} sélectionné{files.length > 1 ? "s" : ""}
                  <span className="text-gray-400 ml-1">· {formatSize(totalSize)}</span>
                </span>
                {files.length >= MAX_FILES && (
                  <span className="text-xs text-amber-600">Maximum atteint</span>
                )}
              </div>
              <div className="max-h-44 overflow-y-auto divide-y divide-gray-100 border border-gray-200 rounded-lg">
                {files.map((f, i) => (
                  <div key={i} className="flex items-center justify-between px-3 py-2 hover:bg-gray-50">
                    <div className="flex items-center gap-2 min-w-0">
                      <svg className="w-4 h-4 text-gray-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                      <span className="text-xs text-gray-700 truncate">{f.name}</span>
                    </div>
                    <div className="flex items-center gap-3 shrink-0 ml-2">
                      <span className="text-xs text-gray-400">{formatSize(f.size)}</span>
                      {!uploading && (
                        <button onClick={() => removeFile(i)} className="text-gray-300 hover:text-gray-500 transition-colors">
                          <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                          </svg>
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Progress bar */}
          {uploading && (
            <div>
              <div className="flex justify-between text-xs text-gray-500 mb-1.5">
                <span>{done ? "Upload terminé" : "Upload en cours…"}</span>
                <span>{Math.round(progress)}%</span>
              </div>
              <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-sky-600 rounded-full transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {/* Success */}
          {done && (
            <div className="flex flex-col items-center py-6 gap-3 text-center">
              <div className="w-12 h-12 rounded-full bg-gray-100 flex items-center justify-center">
                <svg className="w-6 h-6 text-gray-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <div>
                <p className="text-sm font-semibold text-gray-800">
                  {files.length} fichier{files.length > 1 ? "s" : ""} importé{files.length > 1 ? "s" : ""} avec succès
                </p>
                <p className="text-xs text-gray-500 mt-1">
                  Les fichiers sont prêts. Voulez-vous lancer une analyse maintenant ?
                </p>
              </div>
              <div className="flex gap-3 mt-2">
                <button
                  onClick={() => { onSuccess(); onClose(); }}
                  className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
                >
                  Fermer
                </button>
                <button
                  onClick={() => router.push(`/analysis?patient=${patientId}`)}
                  className="px-4 py-2 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-700 transition-colors flex items-center gap-2"
                >
                  Lancer une analyse
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13 7l5 5m0 0l-5 5m5-5H6" />
                  </svg>
                </button>
              </div>
            </div>
          )}

          {/* Error */}
          {error && (
            <p className="text-xs text-red-600 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
              {error}
            </p>
          )}
        </div>

        {/* Footer */}
        {!done && (
          <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-gray-100">
            <button
              onClick={onClose}
              disabled={uploading}
              className="px-4 py-2 text-sm font-medium text-gray-700 border border-gray-300 rounded-lg hover:bg-gray-50 disabled:opacity-40 transition-colors"
            >
              Annuler
            </button>
            <button
              onClick={handleUpload}
              disabled={files.length === 0 || uploading}
              className="px-4 py-2 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {uploading ? (
                <>
                  <span className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Import en cours…
                </>
              ) : (
                <>
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
                  </svg>
                  Importer {files.length > 0 ? `(${files.length})` : ""}
                </>
              )}
            </button>
          </div>
        )}

      </div>
    </div>
  );
}
