"use client";

import { useState, useEffect, useCallback } from "react";
import Image from "next/image";
import Link from "next/link";

const SLIDES = [
  { src: "/deepbridge_accueil.png", alt: "Diagnostic carotidien" },
  { src: "/accueil_2.png",          alt: "Imagerie médicale"     },
  { src: "/accueil_3.png",          alt: "Analyse IA"            },
  { src: "/accueil_4.png",          alt: "Rapport clinique"      },
];

const INTERVAL = 5000; // 5 secondes par slide

export default function HeroSlider() {
  const [current, setCurrent] = useState(0);
  const [paused, setPaused] = useState(false);

  const next = useCallback(() => {
    setCurrent((c) => (c + 1) % SLIDES.length);
  }, []);

  const prev = useCallback(() => {
    setCurrent((c) => (c - 1 + SLIDES.length) % SLIDES.length);
  }, []);

  useEffect(() => {
    if (paused) return;
    const timer = setInterval(next, INTERVAL);
    return () => clearInterval(timer);
  }, [paused, next]);

  return (
    <section
      className="relative overflow-hidden min-h-[520px] md:min-h-[600px]"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
    >
      {/* ── Slides ── */}
      {SLIDES.map((slide, idx) => (
        <div
          key={slide.src}
          className={`absolute inset-0 transition-opacity duration-1000 ${
            idx === current ? "opacity-100 z-10" : "opacity-0 z-0"
          }`}
        >
          <Image
            src={slide.src}
            alt={slide.alt}
            fill
            priority={idx === 0}
            className="object-cover object-center"
          />
          {/* Overlay */}
          <div className="absolute inset-0 bg-gradient-to-r from-sky-950/80 via-sky-900/40 to-transparent" />
        </div>
      ))}

      {/* ── Contenu texte (par-dessus les slides) ── */}
      <div className="relative z-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-24 md:py-32">
        <div className="max-w-xl">
          <p className="text-sky-200 text-xs font-mono uppercase tracking-widest mb-4">
            Deep Learning · Imagerie médicale · MBDS 2025–2026
          </p>
          <h1 className="text-white text-4xl md:text-5xl font-bold leading-tight mb-6">
            Diagnostic<br />
            <span className="text-cyan-300">Intelligent</span><br />
            des Carotides
          </h1>
          <p className="text-sky-100 text-base md:text-lg leading-relaxed mb-10 max-w-md">
            Plateforme d&apos;aide au diagnostic des sténoses carotidiennes par
            segmentation automatique, mesure NASCET / ECST et rapport clinique généré par IA.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link
              href="/patients"
              className="bg-white text-sky-700 font-semibold px-6 py-3 rounded-lg hover:bg-sky-50 transition-colors shadow-md"
            >
              Accéder aux patients
            </Link>
            <Link
              href="/analysis"
              className="border border-white/40 text-white font-medium px-6 py-3 rounded-lg hover:bg-white/10 transition-colors"
            >
              Lancer une analyse
            </Link>
          </div>
        </div>
      </div>

      {/* ── Flèches de navigation ── */}
      <button
        onClick={prev}
        aria-label="Slide précédent"
        className="absolute left-4 top-1/2 -translate-y-1/2 z-20 bg-black/30 hover:bg-black/50 text-white rounded-full w-10 h-10 flex items-center justify-center transition-colors"
      >
        ‹
      </button>
      <button
        onClick={next}
        aria-label="Slide suivant"
        className="absolute right-4 top-1/2 -translate-y-1/2 z-20 bg-black/30 hover:bg-black/50 text-white rounded-full w-10 h-10 flex items-center justify-center transition-colors"
      >
        ›
      </button>

      {/* ── Indicateurs (dots) ── */}
      <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-20 flex gap-2">
        {SLIDES.map((_, idx) => (
          <button
            key={idx}
            onClick={() => setCurrent(idx)}
            aria-label={`Aller au slide ${idx + 1}`}
            className={`transition-all duration-300 rounded-full ${
              idx === current
                ? "bg-white w-6 h-2"
                : "bg-white/40 hover:bg-white/70 w-2 h-2"
            }`}
          />
        ))}
      </div>
    </section>
  );
}
