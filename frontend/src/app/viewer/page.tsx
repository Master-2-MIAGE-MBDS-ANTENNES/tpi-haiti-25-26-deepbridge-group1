"use client";

// Le viewer touche à WebGL et à des Web Workers : rien ne doit être rendu côté serveur.
import dynamic from "next/dynamic";

const DicomViewer = dynamic(() => import("@/components/viewer/DicomViewer"), {
  ssr: false,
  loading: () => (
    <div className="flex items-center justify-center h-[calc(100vh-8.5rem)] bg-slate-950">
      <span className="w-6 h-6 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
    </div>
  ),
});

export default function ViewerPage() {
  return <DicomViewer />;
}
