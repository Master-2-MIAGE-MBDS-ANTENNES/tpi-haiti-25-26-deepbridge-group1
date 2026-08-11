import Link from "next/link";
import HeroSlider from "@/components/HeroSlider";

const FEATURES = [
  {
    href: "/patients",
    icon: (
      <svg viewBox="0 0 40 40" fill="none" className="w-10 h-10">
        <circle cx="20" cy="13" r="7" stroke="white" strokeWidth="2.5"/>
        <path d="M6 36c0-7.732 6.268-14 14-14s14 6.268 14 14" stroke="white" strokeWidth="2.5" strokeLinecap="round"/>
      </svg>
    ),
    title: "Patients",
    description: "Gérer les dossiers patients, leur historique clinique et leurs facteurs de risque.",
  },
  {
    href: "/viewer",
    icon: (
      <svg viewBox="0 0 40 40" fill="none" className="w-10 h-10">
        <rect x="4" y="8" width="32" height="24" rx="3" stroke="white" strokeWidth="2.5"/>
        <circle cx="20" cy="20" r="6" stroke="white" strokeWidth="2.5"/>
        <circle cx="20" cy="20" r="2" fill="white"/>
        <path d="M20 8v4M20 28v4M4 20h4M32 20h4" stroke="white" strokeWidth="2" strokeLinecap="round"/>
      </svg>
    ),
    title: "Viewer DICOM",
    description: "Visualiser les images médicales avec segmentation carotidienne interactive.",
  },
  {
    href: "/analysis",
    icon: (
      <svg viewBox="0 0 40 40" fill="none" className="w-10 h-10">
        <path d="M4 20 L9 20 L11 12 L15 28 L18 16 L21 22 L24 20 L36 20" stroke="white" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
        <circle cx="32" cy="30" r="5" stroke="white" strokeWidth="2.5"/>
        <path d="M36 34 L39 37" stroke="white" strokeWidth="2.5" strokeLinecap="round"/>
      </svg>
    ),
    title: "Analyses",
    description: "Lancer le pipeline nnU-Net et mesurer automatiquement les sténoses (NASCET / ECST).",
  },
  {
    href: "/reports",
    icon: (
      <svg viewBox="0 0 40 40" fill="none" className="w-10 h-10">
        <rect x="8" y="4" width="24" height="32" rx="3" stroke="white" strokeWidth="2.5"/>
        <path d="M14 13h12M14 19h12M14 25h8" stroke="white" strokeWidth="2.5" strokeLinecap="round"/>
        <circle cx="30" cy="30" r="7" fill="white" fillOpacity="0.2" stroke="white" strokeWidth="2"/>
        <path d="M27 30l2 2 4-4" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
      </svg>
    ),
    title: "Rapports",
    description: "Consulter les rapports d'analyse générés par LLM et exporter en PDF.",
  },
];

const PIPELINE = [
  { step: 1, label: "Import DICOM"         },
  { step: 2, label: "Segmentation nnU-Net" },
  { step: 3, label: "Mesure NASCET/ECST"  },
  { step: 4, label: "Classification"       },
  { step: 5, label: "Rapport LLM"          },
];

export default function HomePage() {
  return (
    <>
      <HeroSlider />

      {/* ── Feature cards ── */}
      <section className="bg-sky-600">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-2 lg:grid-cols-4">
            {FEATURES.map((f, idx) => (
              <Link
                key={f.href}
                href={f.href}
                className={`group flex flex-col items-center text-center p-8 text-white transition-colors hover:bg-sky-500 ${
                  idx < FEATURES.length - 1 ? "border-r border-sky-500" : ""
                }`}
              >
                <div className="mb-4 opacity-90 group-hover:opacity-100 transition-opacity">
                  {f.icon}
                </div>
                <h3 className="font-bold text-base mb-2">{f.title}</h3>
                <p className="text-sky-200 text-xs leading-relaxed">{f.description}</p>
              </Link>
            ))}
          </div>
        </div>
      </section>

      {/* ── Pipeline ── */}
      <section className="bg-white py-16">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
          <h2 className="text-center text-xs font-mono text-gray-400 uppercase tracking-widest mb-10">
            Pipeline d&apos;analyse automatique
          </h2>
          <div className="flex flex-col md:flex-row items-center justify-between gap-6 md:gap-0">
            {PIPELINE.map((item, idx) => (
              <div key={item.step} className="flex md:flex-1 flex-col items-center relative">
                {/* connector line */}
                {idx < PIPELINE.length - 1 && (
                  <div className="hidden md:block absolute top-5 left-[calc(50%+20px)] right-0 h-0.5 bg-sky-200" />
                )}
                <div className="w-10 h-10 rounded-full bg-sky-600 text-white flex items-center justify-center text-sm font-bold mb-3 relative z-10 shadow-md">
                  {item.step}
                </div>
                <span className="text-sm font-medium text-gray-600 text-center max-w-[100px]">
                  {item.label}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
