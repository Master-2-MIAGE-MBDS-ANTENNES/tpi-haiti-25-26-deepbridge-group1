"use client";

// Chargement et réglage de la segmentation produite par l'analyse.
//
// Le DICOM SEG est le SEUL artefact utilisable ici : les masques NIfTI du lot sont
// exprimés sur le volume cervical recadré et ne s'alignent pas sur la série complète,
// tandis que le SEG référence ses coupes source par SOPInstanceUID.
//
// Le chargement est explicite, jamais automatique : pour construire le labelmap,
// Cornerstone doit avoir en cache CHAQUE coupe référencée par le SEG — ici 517 sur
// 1355, soit environ 270 Mo. Le déclencher tout seul à l'ouverture du viewer serait
// une surprise coûteuse.

import { useCallback, useEffect, useRef, useState } from "react";
import { imageLoader, metaData, getEnabledElementByViewportId } from "@cornerstonejs/core";
import { segmentation, Enums as csToolsEnums } from "@cornerstonejs/tools";
import { api, fetchArtifact, type SeriesIndex, type AnalysisResponse,
         type MaskRevision } from "@/services/api";
import { exportLabelmapAsSeg } from "@/lib/cornerstone/segRevision";

export const SEGMENTATION_ID = "deepbridge-carotides";

/** Couleurs des deux segments. Elles sont IMPOSÉES au rendu, et non seulement
 *  affichées dans la légende : la palette par défaut de Cornerstone ne correspond
 *  à rien et une légende qui ment sur la couleur d'un masque est pire qu'aucune. */
const COULEURS: { hex: string; rgba: [number, number, number, number] }[] = [
  { hex: "#f87171", rgba: [248, 113, 113, 255] },   // carotide droite
  { hex: "#60a5fa", rgba: [96, 165, 250, 255] },    // carotide gauche
];

type Etat =
  | { phase: "absent" }
  | { phase: "pret" }
  | { phase: "lecture"; faites: number; total: number }
  | { phase: "assemblage" }
  | { phase: "charge"; segments: { index: number; label: string }[] }
  | { phase: "erreur"; message: string };

export function SegmentationPanel({
  viewportId, index, imageIds, analyse, pret, onCharge, mprViewportIds,
  autoCharger, onAutoCharge,
}: {
  viewportId: string;
  index: SeriesIndex | null;
  imageIds: string[];
  analyse: AnalysisResponse | null;
  pret: boolean;
  /** Vues reconstruites prêtes à recevoir le masque, ou `null` hors mode MPR. */
  mprViewportIds: string[] | null;
  /** Vrai quand une analyse lancée depuis le viewer vient d'aboutir : on enchaîne
   *  alors le chargement du masque, le clic sur « Analyser » valant consentement. */
  autoCharger: boolean;
  onAutoCharge: () => void;
  /** Prévient le parent qu'un masque existe — sans lui, le pinceau créerait une
   *  segmentation à partir de rien, ce qui n'a aucun sens cliniquement. */
  onCharge: (charge: boolean) => void;
}) {
  const [etat, setEtat] = useState<Etat>({ phase: "absent" });
  // L'enregistrement d'une correction est une action à part : elle peut échouer sans que
  // le masque affiché soit en cause, et son résultat — la mesure refaite — doit rester
  // lisible à côté du masque qu'elle décrit.
  const [revision, setRevision] = useState<
    { phase: "repos" } | { phase: "envoi" }
    | { phase: "faite"; resultat: MaskRevision } | { phase: "erreur"; message: string }
  >({ phase: "repos" });
  const [visibles, setVisibles] = useState<Record<number, boolean>>({});
  const [opacite, setOpacite] = useState(50);
  // Segment que le pinceau et la gomme modifient. Sans segment actif, le pinceau
  // n'écrit nulle part et la retouche semble simplement ne pas fonctionner.
  const [actif, setActif] = useState<number | null>(null);

  const seg = analyse?.artifacts?.find((a) => a.kind === "dicom_seg");

  // Dépendre de l'URL et non de l'objet : une nouvelle référence pour le même
  // artefact remettrait l'état à zéro et effacerait une segmentation déjà chargée.
  useEffect(() => {
    setEtat(seg?.url ? { phase: "pret" } : { phase: "absent" });
    onCharge(false);
  }, [seg?.url, onCharge]);

  const charger = useCallback(async () => {
    if (!seg || !index) return;
    try {
      // 1. Le SEG lui-même : ~34 Mo bruts, ~0,1 Mo une fois gzippé par le serveur.
      //
      // `fetchArtifact` porte le JETON. La route est authentifiée — le corpus n'est pas
      // anonymisé — et sans en-tête l'API rend 401 : dcmjs reçoit alors l'enveloppe JSON
      // d'erreur et annonce « Invalid DICOM file, expected header is missing », ce qui ne
      // désigne pas la cause. Invisible tant que les artefacts venaient du serveur de
      // fixtures, qui n'authentifie rien.
      const buffer = await (await fetchArtifact(seg.url)).arrayBuffer();

      // 2. Quelles coupes référence-t-il ? Le SEG le dit par SOPInstanceUID ; c'est
      //    l'index de la série qui traduit ces UID en fichiers, faute de quoi rien
      //    dans le nom du répertoire ne permettrait de les retrouver.
      const { data: dcmData } = await import("dcmjs");
      const message = dcmData.DicomMessage.readFile(buffer.slice(0));
      const dataset = dcmData.DicomMetaDictionary.naturalizeDataset(message.dict) as unknown as {
        ReferencedSeriesSequence?: { ReferencedInstanceSequence?: { ReferencedSOPInstanceUID: string }[] }[];
      };
      const refs = dataset.ReferencedSeriesSequence?.[0]?.ReferencedInstanceSequence ?? [];
      const uids = new Set(refs.map((r) => r.ReferencedSOPInstanceUID));

      const parUid = new Map(index.slices.map((s, i) => [s.sop_instance_uid, imageIds[i]]));
      const referencedImageIds = uids.size > 0
        ? index.slices.map((s, i) => (uids.has(s.sop_instance_uid ?? "") ? imageIds[i] : null))
                      .filter((x): x is string => x != null)
        : imageIds;

      if (referencedImageIds.length === 0) {
        throw new Error(
          "Aucune coupe de cette série ne correspond aux coupes référencées par la "
          + "segmentation — le SEG appartient à une autre série.",
        );
      }
      void parUid;

      // 3. Cornerstone dérive le labelmap de la géométrie des coupes source : elles
      //    doivent être en cache. Six chargements en parallèle, pour ne pas saturer.
      setEtat({ phase: "lecture", faites: 0, total: referencedImageIds.length });
      let faites = 0;
      const file = [...referencedImageIds];
      await Promise.all(Array.from({ length: 6 }, async () => {
        for (let id = file.pop(); id; id = file.pop()) {
          try { await imageLoader.loadAndCacheImage(id); } catch { /* coupe illisible */ }
          faites += 1;
          if (faites % 10 === 0) setEtat({ phase: "lecture", faites, total: referencedImageIds.length });
        }
      }));

      // 4. Conversion du SEG en labelmap.
      setEtat({ phase: "assemblage" });
      const { adaptersSEG } = await import("@cornerstonejs/adapters");
      const resultat = await adaptersSEG.Cornerstone3D.Segmentation.createFromDICOMSegBuffer(
        referencedImageIds, buffer, { metadataProvider: metaData },
      );

      const brut = resultat.labelMapImages as unknown;
      const images = (Array.isArray(brut) && Array.isArray(brut[0]) ? brut[0] : brut) as { imageId: string }[];
      if (!images?.length) throw new Error("Le SEG n'a produit aucun labelmap.");

      const segments: { index: number; label: string }[] =
        ((resultat.segMetadata?.data ?? []) as unknown[])
          .map((d, i) => ({ index: i, label: (d as { SegmentLabel?: string })?.SegmentLabel ?? "" }))
          .filter((s) => s.index > 0 && s.label !== "");

      // Un rechargement ne doit pas empiler deux segmentations sous le même
      // identifiant : on retire d'abord la précédente s'il y en a une.
      try { segmentation.removeSegmentation(SEGMENTATION_ID); } catch { /* aucune */ }

      // Les segments DOIVENT être déclarés ici : `setSegmentIndexVisibility` ne fait
      // rien pour un index absent de `representation.segments`, et la case à cocher
      // se décocherait sans que le masque disparaisse.
      segmentation.addSegmentations([{
        segmentationId: SEGMENTATION_ID,
        representation: {
          type: csToolsEnums.SegmentationRepresentations.Labelmap,
          // `referencedImageIds` n'est PAS décoratif : c'est lui qui dit à cornerstone
          // quelle coupe source correspond à quelle image de labelmap. Sans ce champ,
          // `getReferencedImageIdForImageIndex` retombe sur `layer.referencedImageIds ??
          // imageIds` et clé sa table par les imageIds DU LABELMAP. Toute recherche
          // partant d'une coupe source rendait alors `undefined`.
          //
          // Le clic simple y échappait — il passe par le viewport — mais la propagation
          // en z n'a que cette table : elle rendait « 17 coupes segmentées mais non
          // écrites », mesuré au navigateur le 1er septembre. Le worker travaillait, le
          // navigateur jetait tout.
          //
          // L'ordre est celui de `referencedImageIds` : l'adaptateur construit
          // `labelMapImages[i]` depuis `referencedImageIds[i]`, dans la même boucle.
          data: { imageIds: images.map((i) => i.imageId), referencedImageIds },
        },
        config: {
          label: "Carotides",
          segments: Object.fromEntries(segments.map((s) => [
            s.index,
            { segmentIndex: s.index, label: s.label, locked: false, active: false, cachedStats: {} },
          ])),
        },
      }]);
      segmentation.addLabelmapRepresentationToViewport(viewportId, [
        { segmentationId: SEGMENTATION_ID },
      ]);

      for (const s of segments) {
        segmentation.config.color.setSegmentIndexColor(
          viewportId, SEGMENTATION_ID, s.index,
          COULEURS[(s.index - 1) % COULEURS.length].rgba,
        );
      }

      setVisibles(Object.fromEntries(segments.map((s) => [s.index, true])));
      if (segments.length > 0) choisirActif(segments[0].index);
      setEtat({ phase: "charge", segments });
      appliquerOpacite(viewportId, opacite);
      onCharge(true);
    } catch (e) {
      setEtat({ phase: "erreur", message: e instanceof Error ? e.message : String(e) });
    }
  }, [seg, index, imageIds, viewportId, opacite, onCharge]);

  // Le masque chargé est un labelmap de PILE, indexé par `imageIds`. Les vues
  // reconstruites travaillent sur un volume : il faut le convertir, une fois, puis
  // ajouter la représentation aux trois viewports. Sans cela le mode MPR afficherait
  // l'anatomie sans la segmentation — un silence de plus.
  const porteEnMpr = useRef(false);
  useEffect(() => {
    if (!mprViewportIds || etat.phase !== "charge" || porteEnMpr.current) return;
    const segments = etat.segments;
    porteEnMpr.current = true;
    let vivant = true;
    (async () => {
      try {
        await segmentation.helpers.convertStackToVolumeLabelmap({ segmentationId: SEGMENTATION_ID });
        if (!vivant) return;
        for (const id of mprViewportIds) {
          segmentation.addLabelmapRepresentationToViewport(id, [{ segmentationId: SEGMENTATION_ID }]);
          // Les couleurs sont attachées au viewport, pas à la segmentation : sans ce
          // rappel, les vues reconstruites reprendraient la palette par défaut et la
          // légende du panneau désignerait des couleurs absentes de l'écran.
          for (const seg of segments) {
            segmentation.config.color.setSegmentIndexColor(
              id, SEGMENTATION_ID, seg.index,
              COULEURS[(seg.index - 1) % COULEURS.length].rgba,
            );
          }
          appliquerOpacite(id, opacite);
        }
      } catch {
        porteEnMpr.current = false;   // réessayable au prochain passage en MPR
      }
    })();
    return () => { vivant = false; };
    // `etat` en entier plutôt que `etat.phase` : les segments sont lus dans l'effet.
    // Le garde-fou `porteEnMpr` empêche les rejeux inutiles.
  }, [mprViewportIds, etat, opacite]);

  // Analyse lancée depuis le viewer : on enchaîne sur le masque sans redemander.
  //
  // Mais pas avant que la série affichée soit celle de l'analyse : lancer sur une série
  // et recevoir un lot qui en concerne une autre déclenche une bascule de série, et
  // charger le masque pendant cette bascule le confronte aux coupes de l'ancienne — il
  // échouait alors en annonçant, à tort, que le SEG appartient à une autre série.
  const serieAccordee =
    !analyse?.source_series_uid
    || !index?.series_instance_uid
    || analyse.source_series_uid === index.series_instance_uid;

  useEffect(() => {
    if (!autoCharger || etat.phase !== "pret" || !pret || !serieAccordee) return;
    onAutoCharge();
    void charger();
  }, [autoCharger, etat.phase, pret, serieAccordee, onAutoCharge, charger]);

  function choisirActif(i: number) {
    segmentation.segmentIndex.setActiveSegmentIndex(SEGMENTATION_ID, i);
    setActif(i);
  }

  function basculer(i: number) {
    const v = !(visibles[i] ?? true);
    setVisibles((p) => ({ ...p, [i]: v }));
    appliquerVisibilite(viewportId, i, v, opacite);
  }

  function changerOpacite(valeur: number) {
    setOpacite(valeur);
    appliquerOpacite(viewportId, valeur);
    // L'opacité globale ne doit pas ressusciter un segment masqué.
    for (const [i, v] of Object.entries(visibles)) {
      if (!v) appliquerVisibilite(viewportId, Number(i), false, valeur);
    }
  }

  async function enregistrerCorrection() {
    if (!analyse) return;
    setRevision({ phase: "envoi" });
    try {
      const seg = await exportLabelmapAsSeg(SEGMENTATION_ID);
      setRevision({ phase: "faite", resultat: await api.postMaskRevision(analyse.id, seg) });
    } catch (e) {
      // Le motif vient du worker quand il vient de lui : « aucun voxel dessiné de ce côté »
      // se corrige en dessinant, pas en réessayant.
      setRevision({ phase: "erreur",
                    message: e instanceof Error ? e.message : "Enregistrement impossible." });
    }
  }

  return (
    <section className="p-4 border-b border-slate-800">
      <h2 className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-3">
        Segmentations
      </h2>

      {etat.phase === "absent" && (
        <p className="text-xs text-slate-500 leading-relaxed">
          Aucune analyse liée à cette vue. Ouvrez le viewer depuis un résultat
          d&apos;analyse pour afficher sa segmentation.
        </p>
      )}

      {etat.phase === "pret" && (
        <>
          <p className="text-xs text-slate-400 leading-relaxed mb-3">
            Une segmentation DICOM SEG est disponible pour cette analyse. La charger
            impose de lire les coupes qu&apos;elle référence — comptez quelques
            dizaines de secondes.
          </p>
          <button
            onClick={charger}
            disabled={!pret}
            className="w-full px-3 py-2 text-xs font-medium rounded-md bg-sky-600 text-white hover:bg-sky-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            Charger la segmentation
          </button>
        </>
      )}

      {etat.phase === "lecture" && (
        <div className="space-y-2">
          <p className="text-xs text-slate-400">
            Lecture des coupes référencées — {etat.faites} / {etat.total}
          </p>
          <div className="h-1 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-sky-500 transition-all"
                 style={{ width: `${(etat.faites / etat.total) * 100}%` }} />
          </div>
        </div>
      )}

      {etat.phase === "assemblage" && (
        <p className="text-xs text-slate-400 flex items-center gap-2">
          <span className="w-3 h-3 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
          Conversion du SEG en masque…
        </p>
      )}

      {etat.phase === "erreur" && (
        <div>
          <p className="text-xs text-red-400 leading-relaxed break-words">{etat.message}</p>
          <button onClick={charger} className="text-xs text-slate-400 underline mt-2 hover:text-slate-200">
            Réessayer
          </button>
        </div>
      )}

      {etat.phase === "charge" && (
        <div className="space-y-3">
          {etat.segments.map((s) => {
            const alerte = reserveDuCote(analyse, s.label);
            return (
              <div key={s.index} className="space-y-1">
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={visibles[s.index] ?? true}
                    onChange={() => basculer(s.index)}
                    aria-label={`Afficher ${s.label}`}
                    className="accent-sky-500"
                  />
                  <span
                    aria-hidden
                    className="w-3 h-3 rounded-sm shrink-0"
                    style={{ backgroundColor: COULEURS[(s.index - 1) % COULEURS.length].hex }}
                  />
                  <button
                    onClick={() => choisirActif(s.index)}
                    className={`text-xs text-left flex-1 rounded px-1 py-0.5 transition-colors ${
                      actif === s.index
                        ? "text-white bg-slate-700"
                        : "text-slate-300 hover:bg-slate-800"
                    }`}
                    title="Segment que le pinceau et la gomme modifient"
                  >
                    {s.label}
                  </button>
                </div>
                {alerte && (
                  <p className="text-[11px] text-amber-500 leading-snug pl-7">{alerte}</p>
                )}
              </div>
            );
          })}

          {analyse && (
            <div className="pt-2 border-t border-slate-800 space-y-2">
              <button
                onClick={enregistrerCorrection}
                disabled={revision.phase === "envoi"}
                className="w-full text-xs rounded px-2 py-1.5 bg-sky-600 hover:bg-sky-500
                           disabled:bg-slate-700 disabled:text-slate-400 text-white transition-colors"
              >
                {revision.phase === "envoi"
                  ? "Mesure de la correction…"
                  : "Enregistrer la correction et remesurer"}
              </button>
              <p className="text-[11px] text-slate-500 leading-snug">
                La correction s&apos;ajoute — le masque machine est conservé, et sert de
                référence pour l&apos;écart.
              </p>

              {revision.phase === "erreur" && (
                <p className="text-[11px] text-rose-400 leading-snug">{revision.message}</p>
              )}

              {revision.phase === "faite" && (
                <div className="text-[11px] space-y-1">
                  <p className="text-emerald-400">
                    Révision {revision.resultat.revision} enregistrée
                    {revision.resultat.author !== "inconnu" && ` par ${revision.resultat.author}`}.
                  </p>
                  {(["right", "left"] as const).map((cote) => {
                    const apres = revision.resultat.measurements[cote];
                    const avant = cote === "right"
                      ? analyse.right_carotid?.nascet_percent
                      : analyse.left_carotid?.nascet_percent;
                    const nom = cote === "right" ? "Droite" : "Gauche";
                    if (!apres?.measurable) {
                      return (
                        <p key={cote} className="text-amber-500 leading-snug">
                          {nom} : non mesurable — {apres?.reason ?? "motif non renvoyé"}
                        </p>
                      );
                    }
                    const ecart = avant != null && apres.nascet_percent != null
                      ? apres.nascet_percent - avant : null;
                    return (
                      <p key={cote} className="text-slate-300 font-mono">
                        {nom} : NASCET {apres.nascet_percent} %
                        {avant != null && ` (machine ${avant} %`}
                        {ecart != null && `, écart ${ecart > 0 ? "+" : ""}${ecart} pt`}
                        {avant != null && ")"}
                      </p>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          <div className="pt-2">
            <label className="flex items-center justify-between text-[11px] text-slate-400 mb-1">
              <span>Opacité</span>
              <span className="font-mono">{opacite} %</span>
            </label>
            <input
              type="range" min={0} max={100} value={opacite}
              onChange={(e) => changerOpacite(Number(e.target.value))}
              className="w-full accent-sky-500"
            />
          </div>
        </div>
      )}
    </section>
  );
}

/** Masquer un segment.
 *
 *  `setSegmentIndexVisibility` seul ne suffit pas : il ne fait rien tant que le
 *  segment n'existe pas dans la représentation, et le résultat serait une case
 *  décochée devant un masque toujours visible. On force donc aussi le style du
 *  segment, qui, lui, s'applique dans tous les cas. */
function appliquerVisibilite(viewportId: string, index: number, visible: boolean, opacite: number) {
  segmentation.config.visibility.setSegmentIndexVisibility(
    viewportId,
    { segmentationId: SEGMENTATION_ID, type: csToolsEnums.SegmentationRepresentations.Labelmap },
    index, visible,
  );
  const a = visible ? opacite / 100 : 0;
  segmentation.segmentationStyle.setStyle(
    { type: csToolsEnums.SegmentationRepresentations.Labelmap, viewportId,
      segmentationId: SEGMENTATION_ID, segmentIndex: index },
    { renderFill: visible, fillAlpha: a, fillAlphaInactive: a,
      renderOutline: visible, outlineOpacity: visible ? Math.min(1, a + 0.3) : 0 },
    true,
  );
  redessiner(viewportId);
}

function appliquerOpacite(viewportId: string, pourcent: number) {
  segmentation.segmentationStyle.setStyle(
    { type: csToolsEnums.SegmentationRepresentations.Labelmap, viewportId,
      segmentationId: SEGMENTATION_ID },
    { fillAlpha: pourcent / 100, fillAlphaInactive: pourcent / 100,
      renderOutline: true, outlineOpacity: Math.min(1, pourcent / 100 + 0.3) },
    true,
  );
  redessiner(viewportId);
}

/** Les changements de style et de visibilité ne repeignent pas toujours d'eux-mêmes :
 *  sans ce rendu explicite, décocher un segment laisse le masque à l'écran alors que
 *  la case est vide — le pire des deux mondes. */
function redessiner(viewportId: string) {
  getEnabledElementByViewportId(viewportId)?.viewport?.render();
}

/** Réserve émise par la chaîne de mesure pour le côté que porte ce segment. */
function reserveDuCote(analyse: AnalysisResponse | null, label: string): string | null {
  const cote = /right|droit/i.test(label) ? ["right", "droit"]
             : /left|gauche/i.test(label) ? ["left", "gauche"]
             : null;
  if (!cote || !analyse?.warnings) return null;
  const w = analyse.warnings.find((x) => {
    const m = /c[oô]t[ée]\s+(\w+)/i.exec(x);
    return m ? cote.some((c) => m[1].toLowerCase().startsWith(c)) : false;
  });
  return w ?? null;
}
