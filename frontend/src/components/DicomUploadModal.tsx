"use client";

import { useState, useRef, useCallback, useEffect } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/services/api";

interface Props {
  patientId: string;
  patientName: string;
  onClose: () => void;
  onSuccess: () => void;
}

const BATCH_SIZE = 20;

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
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
  const inputRef   = useRef<HTMLInputElement>(null);
  const folderRef  = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (folderRef.current) {
      folderRef.current.setAttribute("webkitdirectory", "");
      folderRef.current.setAttribute("multiple", "");
    }
  }, []);

  const addFiles = useCallback((list: FileList | null) => {
    if (!list) return;
    const valid = Array.from(list).filter(isDicom);
    const invalid = Array.from(list).length - valid.length;
    if (invalid > 0) setError(`${invalid} fichier(s) ignoré(s) — seuls les fichiers .dcm sont acceptés.`);
    else setError(null);
    setFiles((prev) => [...prev, ...valid]);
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
      let seriesRef: string | null = null;
      for (let i = 0; i < files.length; i += BATCH_SIZE) {
        const batch = files.slice(i, i + BATCH_SIZE);
        const form = new FormData();
        batch.forEach((f) => form.append("files", f));
        if (seriesRef) form.append("seriesRef", seriesRef);
        const res = await api.uploadDicomBatch(patientId, form);
        seriesRef = res.series_ref;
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
      <div className="bg-slate-800 border border-slate-700 rounded-xl shadow-2xl w-full max-w-lg">

        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-700">
          <div>
            <p className="text-[10px] font-bold text-sky-400 uppercase tracking-widest mb-0.5">Import DICOM</p>
            <h2 className="text-sm font-semibold text-white">Importer des fichiers</h2>
            <p className="text-xs text-slate-500 mt-0.5">{patientName}</p>
          </div>
          {!uploading && (
            <button onClick={onClose} className="text-slate-500 hover:text-slate-300 transition-colors">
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
              className={`border-2 border-dashed rounded-lg p-6 text-center transition-colors ${
                dragging
                  ? "border-sky-500 bg-sky-500/5"
                  : "border-slate-600 bg-slate-700/30"
              }`}
            >
              {/* inputs cachés */}
              <input
                ref={inputRef}
                type="file"
                multiple
                accept=".dcm,application/dicom"
                className="hidden"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
              />
              <input
                ref={folderRef}
                type="file"
                className="hidden"
                onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
              />

              <svg className={`w-8 h-8 mx-auto mb-3 ${dragging ? "text-sky-400" : "text-slate-500"}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
              </svg>
              <p className={`text-sm font-medium mb-3 ${dragging ? "text-sky-300" : "text-slate-300"}`}>
                {dragging ? "Relâchez pour ajouter" : "Glissez-déposez des fichiers ou un dossier"}
              </p>

              <div className="flex justify-center gap-2">
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="px-3 py-1.5 text-xs font-medium text-slate-300 border border-slate-600 rounded-md hover:bg-slate-700 transition-colors flex items-center gap-1.5"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                  Fichiers .dcm
                </button>
                <button
                  type="button"
                  onClick={() => folderRef.current?.click()}
                  className="px-3 py-1.5 text-xs font-medium text-sky-300 border border-sky-500/40 rounded-md hover:bg-sky-500/10 transition-colors flex items-center gap-1.5"
                >
                  <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V7z" />
                  </svg>
                  Sélectionner un dossier
                </button>
              </div>
              <p className="text-xs text-slate-600 mt-3">Fichiers .dcm — envoi par lots de {BATCH_SIZE}</p>
            </div>
          )}

          {/* File list */}
          {files.length > 0 && !done && (
            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs text-slate-400">
                  {files.length} fichier{files.length > 1 ? "s" : ""}
                  <span className="text-slate-600 ml-1">· {formatSize(totalSize)}</span>
                  {files.length > BATCH_SIZE && (
                    <span className="text-slate-500 ml-1">· {Math.ceil(files.length / BATCH_SIZE)} lots</span>
                  )}
                </span>
                {!uploading && (
                  <button
                    onClick={() => setFiles([])}
                    className="text-xs text-slate-500 hover:text-slate-300 transition-colors"
                  >
                    Tout effacer
                  </button>
                )}
              </div>
              {/* Au-delà de 50 fichiers : résumé uniquement, pas de liste individuelle */}
              {files.length <= 50 ? (
                <div className="max-h-44 overflow-y-auto divide-y divide-slate-700/60 border border-slate-700 rounded-lg">
                  {files.map((f, i) => (
                    <div key={i} className="flex items-center justify-between px-3 py-2 hover:bg-slate-700/40 transition-colors">
                      <div className="flex items-center gap-2 min-w-0">
                        <svg className="w-4 h-4 text-slate-500 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                        </svg>
                        <span className="text-xs text-slate-300 truncate">{f.name}</span>
                      </div>
                      <div className="flex items-center gap-3 shrink-0 ml-2">
                        <span className="text-xs text-slate-600">{formatSize(f.size)}</span>
                        {!uploading && (
                          <button onClick={() => removeFile(i)} className="text-slate-600 hover:text-slate-400 transition-colors">
                            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                            </svg>
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="border border-slate-700 rounded-lg px-4 py-3 bg-slate-700/20 flex items-center gap-3">
                  <svg className="w-8 h-8 text-sky-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V7z" />
                  </svg>
                  <div>
                    <p className="text-sm font-medium text-slate-200">{files.length} coupes prêtes</p>
                    <p className="text-xs text-slate-500">
                      {formatSize(totalSize)} · envoi en {Math.ceil(files.length / BATCH_SIZE)} lots de {BATCH_SIZE}
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Progress bar */}
          {uploading && (
            <div>
              <div className="flex justify-between text-xs text-slate-500 mb-1.5">
                <span>
                  Upload en cours…
                  {files.length > BATCH_SIZE && (
                    <span className="ml-1 text-slate-600">
                      lot {Math.ceil((progress / 100) * Math.ceil(files.length / BATCH_SIZE))} / {Math.ceil(files.length / BATCH_SIZE)}
                    </span>
                  )}
                </span>
                <span className="text-slate-300">{Math.round(progress)}%</span>
              </div>
              <div className="h-1.5 bg-slate-700 rounded-full overflow-hidden">
                <div
                  className="h-full bg-sky-500 rounded-full transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {/* Success */}
          {done && (
            <div className="flex flex-col items-center py-6 gap-3 text-center">
              <div className="w-12 h-12 rounded-full bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center">
                <svg className="w-6 h-6 text-emerald-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                </svg>
              </div>
              <div>
                <p className="text-sm font-semibold text-white">
                  {files.length} fichier{files.length > 1 ? "s" : ""} importé{files.length > 1 ? "s" : ""} avec succès
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Les fichiers sont prêts. Voulez-vous lancer une analyse maintenant ?
                </p>
              </div>
              <div className="flex gap-3 mt-2">
                <button
                  onClick={() => { onSuccess(); onClose(); }}
                  className="px-4 py-2 text-sm font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-700 transition-colors"
                >
                  Fermer
                </button>
                <button
                  onClick={() => router.push(`/analysis?patient=${patientId}`)}
                  className="px-4 py-2 text-sm font-medium text-white bg-sky-600 rounded-lg hover:bg-sky-500 transition-colors flex items-center gap-2"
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
            <p className="text-xs text-red-300 bg-red-500/8 border border-red-500/30 rounded-lg px-3 py-2">
              {error}
            </p>
          )}
        </div>

        {/* Footer */}
        {!done && (
          <div className="flex items-center justify-end gap-3 px-6 py-4 border-t border-slate-700">
            <button
              onClick={onClose}
              disabled={uploading}
              className="px-4 py-2 text-sm font-medium text-slate-300 border border-slate-600 rounded-lg hover:bg-slate-700 disabled:opacity-40 transition-colors"
            >
              Annuler
            </button>
            <button
              onClick={handleUpload}
              disabled={files.length === 0 || uploading}
              className="px-4 py-2 text-sm font-semibold text-white bg-sky-600 rounded-lg hover:bg-sky-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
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
