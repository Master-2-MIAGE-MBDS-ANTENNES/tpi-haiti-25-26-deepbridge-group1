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

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { imageLoader, metaData, getEnabledElementByViewportId } from "@cornerstonejs/core";
import { segmentation, Enums as csToolsEnums } from "@cornerstonejs/tools";
import { api, fetchArtifact, type SeriesIndex, type AnalysisResponse,
         type MaskRevision, type MaskRevisionSide, type StenosisResult } from "@/services/api";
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
  autoCharger, onAutoCharge, onSegmentActif,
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
  /** Quel segment reçoit les écritures. Le parent en a besoin pour le RAPPELER là où
   *  l'on écrit : le panneau MedSAM2 propage dans le segment actif, et celui-ci vaut la
   *  carotide droite par défaut. Corriger la gauche sans y penser relabellise le masque
   *  d'un côté à l'autre. */
  onSegmentActif?: (segment: { index: number; label: string } | null) => void;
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
      let echecs = 0;
      const file = [...referencedImageIds];
      await Promise.all(Array.from({ length: 6 }, async () => {
        for (let id = file.pop(); id; id = file.pop()) {
          try { await imageLoader.loadAndCacheImage(id); } catch { echecs += 1; }
          faites += 1;
          if (faites % 10 === 0) setEtat({ phase: "lecture", faites, total: referencedImageIds.length });
        }
      }));

      // On s'arrête ICI si des coupes manquent, plutôt que de laisser l'adaptateur mourir
      // dessus. Une coupe absente du cache n'a pas de métadonnée, et
      // `createFromDICOMSegBuffer` déréférence celle de la PREMIÈRE coupe référencée :
      // le médecin lisait « Cannot read properties of undefined (reading 'rows') », qui
      // ne nomme ni la coupe, ni le nombre, ni la cause.
      //
      // La cause mesurée était le plafond de requêtes de l'API : 623 coupes demandées,
      // 100 autorisées par minute, le reste en 429 — et l'échec avalé coupe par coupe.
      // Le plafond a sa propre politique depuis (`dicom-slices`), mais l'avertissement
      // reste : c'est lui qui rendra lisible la prochaine cause, quelle qu'elle soit.
      if (echecs > 0)
        throw new Error(
          `${echecs} coupe(s) sur ${referencedImageIds.length} n'ont pas pu être lues — `
          + "le masque ne peut pas être assemblé sans elles. Vérifier que l'API répond, "
          + "puis réessayer.",
        );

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

  // Le parent doit savoir dans QUEL segment on écrit : le panneau MedSAM2 propage
  // là-dedans, et le défaut posé au chargement est la carotide droite. Sans ce rappel à
  // l'endroit où l'on propage, corriger la gauche relabellise un côté en l'autre.
  useEffect(() => {
    if (!onSegmentActif) return;
    const label = etat.phase === "charge"
      ? etat.segments.find((s) => s.index === actif)?.label ?? ""
      : "";
    onSegmentActif(actif == null ? null : { index: actif, label });
  }, [actif, etat, onSegmentActif]);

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
          {/* Deux commandes par ligne, et elles ne font pas la même chose. Sans cette
              légende, la case à cocher — qui ne règle que l'AFFICHAGE — se lit comme le
              choix du segment, et le nom à côté passe pour une simple étiquette. Le
              médecin cherche alors où sélectionner le côté à corriger, et ne trouve
              pas. */}
          <p className="text-[11px] text-slate-500 leading-snug">
            La case affiche ou masque le segment. Le bouton rond choisit celui
            <strong className="text-slate-400"> où écrivent MedSAM2, le pinceau et la
            gomme</strong>.
          </p>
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
                  {/* Un VRAI bouton radio, et non un nom cliquable : c'est un choix
                      exclusif entre deux segments, et rien dans un texte au fond
                      légèrement plus clair ne disait qu'il se cliquait. */}
                  <label
                    className={`flex-1 flex items-center gap-2 text-xs rounded px-1.5 py-1
                                cursor-pointer transition-colors ${
                      actif === s.index
                        ? "text-white bg-slate-700"
                        : "text-slate-300 hover:bg-slate-800"
                    }`}
                    title="Segment où écrivent MedSAM2, le pinceau et la gomme"
                  >
                    <input
                      type="radio"
                      name="segment-actif"
                      checked={actif === s.index}
                      onChange={() => choisirActif(s.index)}
                      className="accent-sky-500"
                    />
                    <span className="flex-1">{s.label}</span>
                    {actif === s.index && (
                      <span className="text-[10px] uppercase tracking-wider text-sky-300">
                        actif
                      </span>
                    )}
                  </label>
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
                  {(["right", "left"] as const).map((cote) => (
                    <RevisionCote
                      key={cote}
                      nom={cote === "right" ? "Droite" : "Gauche"}
                      apres={revision.resultat.measurements[cote]}
                      avant={cote === "right" ? analyse.right_carotid : analyse.left_carotid}
                    />
                  ))}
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

/** Ce qu'une correction a changé, pour un côté.
 *
 *  Les six grandeurs sont refaites par le worker sur le masque corrigé — même recadrage,
 *  même sphère inscrite — et arrivaient déjà ici : `MaskRevisionSide` les porte depuis le
 *  début. Seul le NASCET était affiché, si bien qu'une correction qui déplaçait le
 *  diamètre distal sans bouger le rapport des deux passait pour sans effet.
 *
 *  La colonne « machine » est la mesure d'origine, jamais remplacée : une révision
 *  s'ajoute. C'est elle qui donne son sens à l'écart, et c'est pourquoi un côté que le
 *  médecin a laissé vide est déclaré non mesurable au lieu d'être recopié. */
function RevisionCote({ nom, apres, avant }: {
  nom: string;
  apres: MaskRevisionSide | undefined;
  avant: StenosisResult | null;
}) {
  // Les réserves valent pour les deux cas : un côté mesurable peut garder un trou
  // ailleurs qu'au point de sténose, et c'est justement ce qu'on veut savoir après une
  // propagation en z — « écrit sur 17 coupes » ne dit pas si le décrochage est refermé.
  const reserves = (
    <>
      {(apres?.warnings ?? []).map((w, i) => (
        <p key={i} className="text-amber-500/90 leading-snug font-sans">{w}</p>
      ))}
    </>
  );

  if (!apres?.measurable) {
    return (
      <div className="space-y-0.5">
        <p className="text-amber-500 leading-snug">
          {nom} : non mesurable — {apres?.reason ?? "motif non renvoyé"}
        </p>
        {reserves}
      </div>
    );
  }

  // `unite` porte le suffixe ET le nombre de décimales : un diamètre au centième, un
  // pourcentage entier. Les afficher au même format ferait lire « 43.00 % ».
  const lignes: { label: string; apres?: number; avant?: number; unite: "%" | "mm" }[] = [
    { label: "NASCET", apres: apres.nascet_percent, avant: avant?.nascet_percent, unite: "%" },
    { label: "ECST", apres: apres.ecst_percent, avant: avant?.ecst_percent, unite: "%" },
    { label: "Ø sténose", apres: apres.d_stenosis, avant: avant?.d_stenosis, unite: "mm" },
    { label: "Ø distal", apres: apres.d_distal, avant: avant?.d_distal, unite: "mm" },
    { label: "Ø bulbe", apres: apres.d_bulb, avant: avant?.d_bulb, unite: "mm" },
  ];

  return (
    <div className="space-y-0.5">
      <p className="text-slate-200">{nom}</p>
      <div className="grid grid-cols-[auto_1fr_1fr_1fr] gap-x-2 text-[10px] font-mono
                      text-slate-300 tabular-nums">
        <span />
        <span className="text-right text-slate-500">révision</span>
        <span className="text-right text-slate-500">machine</span>
        <span className="text-right text-slate-500">écart</span>
        {lignes.map((l) => (
          <Fragment key={l.label}>
            <span className="font-sans text-slate-400">{l.label}</span>
            <span className="text-right">{format(l.apres, l.unite)}</span>
            <span className="text-right text-slate-500">{format(l.avant, l.unite)}</span>
            <span className="text-right">{ecart(l.apres, l.avant, l.unite)}</span>
          </Fragment>
        ))}
      </div>
      {reserves}
    </div>
  );
}

function format(valeur: number | undefined, unite: "%" | "mm"): string {
  if (valeur == null) return "—";
  return unite === "%" ? `${Math.round(valeur)} %` : valeur.toFixed(2);
}

/** L'écart n'existe que si les deux mesures existent : un côté que la machine n'a pas su
 *  mesurer n'a pas de référence, et « +61 pt » y ferait croire à une aggravation. */
function ecart(apres: number | undefined, avant: number | undefined,
               unite: "%" | "mm"): string {
  if (apres == null || avant == null) return "—";
  const d = unite === "%" ? Math.round(apres) - Math.round(avant) : apres - avant;
  const signe = d > 0 ? "+" : "";
  return unite === "%" ? `${signe}${d} pt` : `${signe}${d.toFixed(2)}`;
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
