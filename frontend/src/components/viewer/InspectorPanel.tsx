"use client";

// L'inspecteur de curseur d'ITK-SNAP : où l'on pointe, et ce qu'il y a sous le point.
//
// Sur un angioscanner, la valeur en unités Hounsfield est ce qui distingue une lumière
// opacifiée (~200-400 UH) d'une plaque calcifiée (> 600) ou d'un thrombus (~50). Un
// viewer qui affiche l'image sans jamais donner la valeur oblige à juger au gris perçu,
// lequel dépend du fenêtrage choisi.

export type Sonde = {
  /** Position dans le repère patient, en millimètres. */
  monde: [number, number, number];
  /** Indice de voxel dans le volume, si le viewport en expose un. */
  voxel: [number, number, number] | null;
  /** Valeur du voxel — unités Hounsfield pour un scanner. */
  valeur: number | null;
  /** Étiquette du segment sous le curseur, s'il y en a un. */
  segment: string | null;
};

export function InspectorPanel({ sonde }: { sonde: Sonde | null }) {
  return (
    <section className="p-4 border-b border-slate-800">
      <h2 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-3">
        Curseur
      </h2>

      {!sonde ? (
        <p className="text-xs text-slate-500 leading-relaxed">
          Passer la souris sur une vue pour lire la position et la densité du point.
        </p>
      ) : (
        // Même ordre qu'ITK-SNAP : d'abord où l'on est, puis ce qu'on y trouve.
        <dl className="space-y-1.5 text-xs font-mono">
          <Ligne terme="Position (x,y,z)">
            {sonde.voxel ? sonde.voxel.join("   ") : <span className="text-slate-600">hors volume</span>}
          </Ligne>
          <Ligne terme="Intensité">
            {sonde.valeur == null
              ? <span className="text-slate-600">—</span>
              : <>{Math.round(sonde.valeur)} <span className="text-slate-500">UH</span></>}
          </Ligne>
          <Ligne terme="Étiquette">
            {sonde.segment
              ? <span className="font-sans text-slate-200">{sonde.segment}</span>
              : <span className="text-slate-600">aucune</span>}
          </Ligne>
          <Ligne terme="Repère">
            {sonde.monde.map((v) => v.toFixed(1)).join("  ")} <span className="text-slate-500">mm</span>
          </Ligne>
        </dl>
      )}
    </section>
  );
}

function Ligne({ terme, children }: { terme: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline gap-3">
      <dt className="w-24 shrink-0 text-[11px] font-sans text-slate-500">{terme}</dt>
      <dd className="text-slate-300">{children}</dd>
    </div>
  );
}
