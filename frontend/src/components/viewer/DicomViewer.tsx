"use client";

// Visionneuse DICOM — Cornerstone3D en pile (stack), pas en volume.
//
// Pourquoi une pile : une série de ce corpus fait 1355 coupes de 512×512 en int16,
// soit ~700 Mo une fois chargée en volume. Un viewport « stack » ne charge que la
// coupe affichée, et le modèle de labelmap de Cornerstone 5 accepte les masques
// indexés par `imageIds` (`LabelmapSegmentationDataStack`) : le volume n'apporterait
// rien ici et coûterait l'attente d'un chargement complet avant la première image.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  RenderingEngine, Enums, eventTarget, getEnabledElement, getEnabledElementByViewportId,
  cache, volumeLoader, setVolumesForViewports, utilities as csUtilities,
  metaData, imageLoader, type Types,
} from "@cornerstonejs/core";
import { ToolGroupManager, segmentation } from "@cornerstonejs/tools";
import {
  api, apiUrl,
  type DatasetSeries, type SeriesIndex, type AnalysisResponse,
} from "@/services/api";
import {
  ensureCornerstone, ensureToolGroup, ensureMprToolGroup, setPrimaryTool, setMprPrimaryTool,
  libererBoutonPrimaire,
  activerEchelle, TOOL_GROUP_ID, MPR_TOOL_GROUP_ID,
  type PrimaryTool, type OutilMpr,
} from "@/lib/cornerstone/init";
import { SegmentationPanel, SEGMENTATION_ID } from "./SegmentationPanel";
import { InspectorPanel, type Sonde } from "./InspectorPanel";
import { WorkflowPanel } from "./WorkflowPanel";
import { decodeRle, writeMaskToActiveSlice, writeMasksToSlices } from "@/lib/cornerstone/promptMask";

const RENDERING_ENGINE_ID = "deepbridge-engine";
const VIEWPORT_ID = "deepbridge-axial";
const VOLUME_ID = "cornerstoneStreamingImageVolume:deepbridge";

/** Les trois plans reconstruits, avec les lettres d'orientation que porte chaque bord
 *  — R/L pour droite et gauche du patient, A/P pour avant et arrière, S/I pour haut et
 *  bas. Elles découlent des orientations par défaut de cornerstone, qui suivent la même
 *  convention radiologique qu'ITK-SNAP : sur une coupe axiale, la droite du patient est
 *  à gauche de l'écran.
 *
 *  L'acquisition est axiale ; le sagittal et le coronal sont des reformations — de
 *  qualité ici, la série étant échantillonnée tous les 0,3 mm en z pour 0,551 mm dans
 *  le plan. */
const MPR_VUES = [
  { id: "deepbridge-mpr-axial",    orientation: Enums.OrientationAxis.AXIAL,
    label: "Axial",    reperes: { haut: "A", bas: "P", gauche: "R", droite: "L" } },
  { id: "deepbridge-mpr-sagittal", orientation: Enums.OrientationAxis.SAGITTAL,
    label: "Sagittal", reperes: { haut: "S", bas: "I", gauche: "A", droite: "P" } },
  { id: "deepbridge-mpr-coronal",  orientation: Enums.OrientationAxis.CORONAL,
    label: "Coronal",  reperes: { haut: "S", bas: "I", gauche: "R", droite: "L" } },
] as const;

/** Ordre des quadrants, celui d'ITK-SNAP : axial, sagittal, **3D**, coronal.
 *  `null` désigne le quadrant du rendu 3D. */
const QUADRANTS = [MPR_VUES[0], MPR_VUES[1], null, MPR_VUES[2]] as const;

/** Vignette de repérage d'un plan : un viewport miniature, non interactif, qui montre
 *  la coupe ENTIÈRE pendant que la vue principale est zoomée. Sans elle, un zoom serré
 *  sur une carotide fait perdre le contexte — on ne sait plus de quel côté du cou on
 *  regarde. Le rectangle superposé indique la portion visible dans la grande vue. */
const vignetteId = (idVue: string) => `${idVue}-vignette`;
const VIGNETTE_PX = 78;

/** Quatrième quadrant : le maillage de la segmentation. Comme dans ITK-SNAP, il reste
 *  vide tant qu'on n'a pas demandé la reconstruction — calculer une surface coûte, et
 *  l'imposer à l'ouverture du mode ferait attendre pour rien qui ne la regarde pas. */
const VIEWPORT_3D_ID = "deepbridge-mpr-3d";

/** Mêmes couleurs que le panneau de segmentation — voir SegmentationPanel. */
const COULEURS_SEGMENTS: [number, number, number, number][] = [
  [248, 113, 113, 255],   // carotide droite
  [96, 165, 250, 255],    // carotide gauche
];

/** Le volume pèse ~0,66 Gio, auquel s'ajoutent les coupes déjà en cache. Le plafond
 *  par défaut de cornerstone (1 Go) serait dépassé SANS erreur : le cache évincerait
 *  des images et le rendu serait partiel, ce qui est pire qu'un refus franc. */
const CACHE_MAX_OCTETS = 3 * 1024 * 1024 * 1024;

/** Fenêtrages usuels en imagerie cervicale. Le premier est celui d'un angioscanner
 *  des troncs supra-aortiques : sans lui, la lumière opacifiée est saturée. */
const PRESETS = [
  { id: "angio",  label: "Angio",        ww: 800,  wc: 300 },
  { id: "molles", label: "Parties molles", ww: 400,  wc: 40 },
  { id: "os",     label: "Os",           ww: 2000, wc: 400 },
] as const;

const TOOLS: { id: PrimaryTool; label: string; hint: string }[] = [
  { id: "wwwc",   label: "Fenêtrage", hint: "Glisser pour régler contraste et luminosité" },
  { id: "zoom",   label: "Zoom",      hint: "Glisser verticalement" },
  { id: "pan",    label: "Déplacer",  hint: "Glisser pour recadrer" },
  { id: "length", label: "Mesure",    hint: "Tracer un segment — distance en millimètres" },
];

/** Phases de l'invite MedSAM2 pendant lesquelles une requête est EN COURS.
 *
 *  Elles survivent à l'activation comme à l'extinction : le clic est déjà parti au
 *  worker, et se redéclarer « au repos » rouvrirait un second envoi qu'il refuse en 409.
 */
const requeteEnCours = (phase: "repos" | "envoi" | "propagation" | "erreur") =>
  phase === "envoi" || phase === "propagation";

type Chargement =
  | { etat: "attente" }
  | { etat: "init" }
  | { etat: "series" }
  | { etat: "coupes"; serie: string }
  | { etat: "pret" }
  | { etat: "erreur"; message: string; detail?: string };

export default function DicomViewer({ serieInitiale }: { serieInitiale?: string }) {
  const elementRef = useRef<HTMLDivElement>(null);
  const engineRef  = useRef<RenderingEngine | null>(null);

  const [chargement, setChargement] = useState<Chargement>({ etat: "attente" });
  const [series, setSeries]   = useState<DatasetSeries[]>([]);
  const [serieId, setSerieId] = useState<string | null>(null);
  const [index, setIndex]     = useState<SeriesIndex | null>(null);
  const [outil, setOutil]     = useState<PrimaryTool>("wwwc");
  const [coupe, setCoupe]     = useState({ n: 0, total: 0, z: null as number | null });
  const [voi, setVoi]         = useState({ ww: 0, wc: 0 });
  const [analyse, setAnalyse] = useState<AnalysisResponse | null>(null);
  const [segChargee, setSegChargee] = useState(false);
  // Le segment qui reçoit les écritures, remonté par le panneau Segmentations. Il sert à
  // le RAPPELER dans le panneau MedSAM2, où l'on propage sans le voir.
  const [segmentActif, setSegmentActif] =
    useState<{ index: number; label: string } | null>(null);
  const [mode, setMode] = useState<"axial" | "mpr">("axial");
  const [outilMpr, setOutilMpr] = useState<OutilMpr>("croix");
  /** L'invite MedSAM2 : active ou non, et ce que le dernier geste a donné.
   *  `annuler` défait la dernière écriture — un clic malheureux ne doit pas obliger à
   *  recharger la segmentation, ce qui perdrait les corrections déjà faites.
   *
   *  `clic` retient le dernier clic RÉUSSI. C'est lui que la propagation rejoue sur les
   *  coupes voisines : redemander au médecin de désigner la lumière une seconde fois
   *  pour le même vaisseau n'apporterait rien et ferait diverger les deux invites. */
  const [invite, setInvite] = useState<{
    actif: boolean;
    phase: "repos" | "envoi" | "propagation" | "erreur";
    message?: string;
    dernier?: { ecrits: number; coupes?: number; ignorees?: number;
               conflits?: number; autreSegment?: number; annuler: () => void };
    clic?: { sop_instance_uid: string; x: number; y: number };
  }>({ actif: false, phase: "repos" });
  const [mpr, setMpr] = useState<
    | { phase: "absent" }
    | { phase: "chargement"; faites: number; total: number }
    | { phase: "prete" }
    | { phase: "erreur"; message: string }
  >({ phase: "absent" });
  const mprRefs = useRef<(HTMLDivElement | null)[]>([null, null, null, null]);
  const vignetteRefs = useRef<(HTMLDivElement | null)[]>([null, null, null]);
  /** Échelle « vue entière » de chaque vignette, retenue à l'activation : on la
   *  restaure après chaque synchronisation, sinon la vignette suivrait le zoom de la
   *  vue principale et ne repérerait plus rien. */
  const vignetteEchelle = useRef<Record<string, number>>({});
  const [cadres, setCadres] = useState<Record<string, { l: number; t: number; w: number; h: number }>>({});
  const mprMonte = useRef(false);
  const [sonde, setSonde] = useState<Sonde | null>(null);
  const [lancement, setLancement] = useState<
    | { phase: "repos" }
    | { phase: "envoi" }
    | { phase: "suivi"; secondes: number }
    | { phase: "erreur"; message: string }
  >({ phase: "repos" });
  /** Passe à vrai quand une analyse lancée d'ici vient d'aboutir : le panneau de
   *  segmentation enchaîne alors le chargement du masque. Le clic sur « Analyser »
   *  vaut consentement à la lecture des coupes — ce qui n'est pas le cas à
   *  l'ouverture de la page, d'où le bouton explicite dans l'autre sens. */
  const [chargerSegAuto, setChargerSegAuto] = useState(false);
  const pollAnalyse = useRef<ReturnType<typeof setInterval> | null>(null);
  const [coupesMpr, setCoupesMpr] = useState<Record<string, { index: number; total: number }>>({});
  const [maillage, setMaillage] = useState<
    | { phase: "absent" }
    | { phase: "calcul" }
    | { phase: "fait" }
    | { phase: "erreur"; message: string }
  >({ phase: "absent" });

  // Identifiants d'image, dans l'ordre d'empilement donné par l'index.
  const imageIds = useMemo(() => {
    if (!index) return [];
    // `files_url` désigne un répertoire et ne porte pas de barre finale : la
    // concaténer directement collerait le nom de fichier au dernier segment.
    const base = index.files_url.replace(/\/$/, "");
    return index.slices.map((s) => `wadouri:${apiUrl(`${base}/${s.name}`)}`);
  }, [index]);

  // ── 1. Cornerstone + moteur de rendu ───────────────────────────────────────
  useEffect(() => {
    let vivant = true;
    const element = elementRef.current;
    if (!element) return;

    (async () => {
      try {
        setChargement({ etat: "init" });
        await ensureCornerstone();
        outils = await import("@cornerstonejs/tools");
        if (!vivant) return;

        const engine = new RenderingEngine(RENDERING_ENGINE_ID);
        engineRef.current = engine;
        engine.enableElement({
          viewportId: VIEWPORT_ID,
          type: Enums.ViewportType.STACK,
          element,
          defaultOptions: { background: [0, 0, 0] as Types.Point3 },
        });

        const groupe = ensureToolGroup();
        groupe.addViewport(VIEWPORT_ID, RENDERING_ENGINE_ID);
        setPrimaryTool("wwwc");

        setChargement({ etat: "series" });
        const liste = await api.getDatasetSeries();
        if (!vivant) return;
        if (liste.length === 0) throw new Error("Le catalogue de séries est vide.");
        setSeries(liste);
        setSerieId(
          (serieInitiale && liste.find((s) => s.id === serieInitiale || s.path === serieInitiale)?.id)
          ?? liste[0].id,
        );
      } catch (e) {
        if (!vivant) return;
        setChargement({
          etat: "erreur",
          message: "Aucune source d'images accessible.",
          detail: e instanceof Error ? e.message : String(e),
        });
      }
    })();

    return () => {
      vivant = false;
      try { ToolGroupManager.getToolGroup(TOOL_GROUP_ID)?.removeViewports(RENDERING_ENGINE_ID); } catch { /* déjà démonté */ }
      try { engineRef.current?.destroy(); } catch { /* déjà détruit */ }
      engineRef.current = null;
    };
    // Volontairement au montage seulement : `serieInitiale` ne sert qu'à choisir la
    // série de départ, un changement ultérieur passe par le sélecteur.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── 1.bis Analyse liée, passée par l'URL depuis l'écran de résultats ───────
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("analysis");
    if (!id) return;
    let vivant = true;
    api.getAnalysis(id)
      .then(async (a) => {
        if (!vivant) return;
        setAnalyse(a);
        // `GET /analysis/{id}` ne porte PAS les artefacts : les lister coûterait une
        // lecture de disque à chaque sondage, et le sondage tourne toutes les deux
        // secondes. On les demande donc ici, une fois, par la route prévue pour cela.
        //
        // Sans cet appel, `SegmentationPanel` ne trouvait aucun `dicom_seg` et le bouton
        // « Charger la segmentation » n'apparaissait jamais contre l'API .NET — tout le
        // parcours de correction était inatteignable. Le serveur de fixtures remplissant
        // ce champ, l'écart est resté invisible jusqu'ici.
        if (a.artifacts?.length) return;
        try {
          const artifacts = await api.getAnalysisArtifacts(id);
          if (vivant && artifacts.length > 0) setAnalyse({ ...a, artifacts });
        } catch { /* lot absent : le panneau dira qu'il n'y a pas de masque */ }
      })
      .catch(() => { /* analyse absente : le panneau le dira */ });
    return () => { vivant = false; };
  }, []);

  // Ouvrir sur la série que l'analyse a réellement traitée, et non sur la première
  // du catalogue : sans cela, la segmentation ne correspondrait à rien de ce qui
  // est affiché.
  useEffect(() => {
    if (!analyse || series.length === 0) return;
    // Deux façons de désigner la même série, et il en faut deux : le serveur de fixtures
    // rend le `SeriesInstanceUID`, l'API .NET le chemin. Aucun des deux ne rend l'autre.
    const cible =
      (analyse.source_series_uid
        && series.find((s) => s.series_instance_uid === analyse.source_series_uid))
      || (analyse.dicom_path
        && series.find((s) => s.path === analyse.dicom_path));
    if (cible) setSerieId(cible.id);
  }, [analyse, series]);

  // ── 2. Index des coupes de la série choisie ────────────────────────────────
  useEffect(() => {
    if (!serieId) return;
    let vivant = true;
    setChargement({ etat: "coupes", serie: serieId });
    setIndex(null);
    api.getSeriesIndex(serieId)
      .then((idx) => {
        if (!vivant) return;
        if (idx.slices.length === 0) throw new Error("Série sans coupe lisible.");
        setIndex(idx);
      })
      .catch((e) => {
        if (!vivant) return;
        setChargement({
          etat: "erreur",
          message: "Index des coupes indisponible.",
          detail: e instanceof Error ? e.message : String(e),
        });
      });
    return () => { vivant = false; };
  }, [serieId]);

  // ── 3. Empilement dans le viewport ─────────────────────────────────────────
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine || imageIds.length === 0) return;
    let vivant = true;

    (async () => {
      try {
        const vp = engine.getViewport(VIEWPORT_ID) as Types.IStackViewport;
        void vp;
        // On ouvre au milieu de la série : les extrémités d'un scanner cervical sont
        // au-dessus du crâne ou sous les clavicules, jamais sur les carotides.
        await vp.setStack(imageIds, Math.floor(imageIds.length / 2));
        if (!vivant) return;
        vp.setProperties({ voiRange: wwwcToRange(PRESETS[0].ww, PRESETS[0].wc) });
        vp.render();
        // STACK_NEW_IMAGE part pendant `setStack`, avant que l'écouteur du bandeau
        // soit posé : sans cette initialisation, l'affichage resterait « 0 / 0 ».
        const i = vp.getCurrentImageIdIndex?.() ?? 0;
        setCoupe({ n: i + 1, total: imageIds.length, z: null });
        setVoi({ ww: PRESETS[0].ww, wc: PRESETS[0].wc });
        setChargement({ etat: "pret" });
      } catch (e) {
        if (!vivant) return;
        setChargement({
          etat: "erreur",
          message: "Les coupes n'ont pas pu être affichées.",
          detail: e instanceof Error ? e.message : String(e),
        });
      }
    })();

    return () => { vivant = false; };
  }, [imageIds]);

  // ── 4. Bandeau d'information : coupe courante et fenêtrage ────────────────
  useEffect(() => {
    const element = elementRef.current;
    if (!element) return;

    const majCoupe = () => {
      const engine = engineRef.current;
      if (!engine || !index) return;
      const vp = engine.getViewport(VIEWPORT_ID) as Types.IStackViewport;
      const i = vp.getCurrentImageIdIndex?.() ?? 0;
      setCoupe({ n: i + 1, total: index.slices.length, z: index.slices[i]?.z ?? null });
    };
    const majVoi = () => {
      const engine = engineRef.current;
      if (!engine) return;
      const vp = engine.getViewport(VIEWPORT_ID) as Types.IStackViewport;
      const r = vp.getProperties?.().voiRange;
      if (r) setVoi(rangeToWwwc(r.lower, r.upper));
    };

    element.addEventListener(Enums.Events.STACK_NEW_IMAGE, majCoupe);
    element.addEventListener(Enums.Events.IMAGE_RENDERED, majVoi);
    eventTarget.addEventListener(Enums.Events.VOI_MODIFIED, majVoi);
    return () => {
      element.removeEventListener(Enums.Events.STACK_NEW_IMAGE, majCoupe);
      element.removeEventListener(Enums.Events.IMAGE_RENDERED, majVoi);
      eventTarget.removeEventListener(Enums.Events.VOI_MODIFIED, majVoi);
    };
  }, [index]);

  // ── 5. Vues reconstruites — montées à la demande, jamais à l'ouverture ─────
  //
  // Le volume ne peut pas être chargé d'office : 1355 coupes de 512x512 en int16,
  // soit ~0,66 Gio, et rien ne s'afficherait avant la fin. Le mode MPR est donc un
  // choix explicite. Les trois éléments ne sont activés qu'une fois la grille rendue
  // — un viewport activé sur un conteneur de taille nulle ne dessine rien.
  useEffect(() => {
    if (mode !== "mpr" || mprMonte.current) return;
    const engine = engineRef.current;
    const elements = mprRefs.current;
    if (!engine || imageIds.length === 0 || elements.some((e) => !e)) return;

    mprMonte.current = true;
    let vivant = true;

    (async () => {
      try {
        cache.setMaxCacheSize(CACHE_MAX_OCTETS);
        setMpr({ phase: "chargement", faites: 0, total: imageIds.length });

        const volume = await volumeLoader.createAndCacheVolume(VOLUME_ID, { imageIds });
        if (!vivant) return;

        // Un rendu par coupe chargée saturerait React : on n'en publie qu'un sur 25.
        let faites = 0;
        volume.load(() => {
          faites += 1;
          if (vivant && faites % 25 === 0) {
            setMpr({ phase: "chargement", faites, total: imageIds.length });
          }
        });

        MPR_VUES.forEach((vue, i) => {
          engine.enableElement({
            viewportId: vue.id,
            type: Enums.ViewportType.ORTHOGRAPHIC,
            element: elements[i] as HTMLDivElement,
            defaultOptions: {
              orientation: vue.orientation,
              background: [0, 0, 0] as Types.Point3,
            },
          });
        });

        // Le viewport 3D ne reçoit PAS le volume : il n'affichera que la surface de la
        // segmentation, une fois celle-ci demandée. Un rendu volumique du scanner
        // entier n'apporterait rien ici et coûterait cher.
        engine.enableElement({
          viewportId: VIEWPORT_3D_ID,
          type: Enums.ViewportType.VOLUME_3D,
          element: elements[3] as HTMLDivElement,
          defaultOptions: { background: [0, 0, 0] as Types.Point3 },
        });

        // Vignettes : mêmes orientations, même volume — aucun coût mémoire
        // supplémentaire, cornerstone partageant le volume entre viewports.
        MPR_VUES.forEach((vue, i) => {
          const el = vignetteRefs.current[i];
          if (!el) return;
          engine.enableElement({
            viewportId: vignetteId(vue.id),
            type: Enums.ViewportType.ORTHOGRAPHIC,
            element: el,
            defaultOptions: {
              orientation: vue.orientation,
              background: [0, 0, 0] as Types.Point3,
            },
          });
        });

        await setVolumesForViewports(
          engine,
          [{ volumeId: VOLUME_ID }],
          [...MPR_VUES.map((v) => v.id), ...MPR_VUES.map((v) => vignetteId(v.id))],
        );
        if (!vivant) return;

        for (const vue of MPR_VUES) {
          const vg = engine.getViewport(vignetteId(vue.id)) as Types.IVolumeViewport | undefined;
          if (!vg) continue;
          vg.resetCamera();
          vg.setProperties({ voiRange: wwwcToRange(PRESETS[0].ww, PRESETS[0].wc) });
          vignetteEchelle.current[vue.id] = vg.getCamera().parallelScale ?? 0;
        }

        const groupe = ensureMprToolGroup();
        for (const vue of MPR_VUES) groupe.addViewport(vue.id, RENDERING_ENGINE_ID);
        activerEchelle(MPR_TOOL_GROUP_ID);
        setMprPrimaryTool("croix");

        for (const vue of MPR_VUES) {
          const vp = engine.getViewport(vue.id) as Types.IVolumeViewport;
          vp.setProperties({ voiRange: wwwcToRange(PRESETS[0].ww, PRESETS[0].wc) });
        }
        engine.renderViewports(MPR_VUES.map((v) => v.id));
        setMpr({ phase: "prete" });
      } catch (e) {
        if (!vivant) return;
        mprMonte.current = false;
        setMpr({
          phase: "erreur",
          message: e instanceof Error ? e.message : String(e),
        });
      }
    })();

    return () => { vivant = false; };
  }, [mode, imageIds]);

  // Changer de série invalide le volume : on repart de la vue axiale.
  useEffect(() => {
    if (!mprMonte.current) return;
    try {
      ToolGroupManager.getToolGroup(MPR_TOOL_GROUP_ID)?.removeViewports(RENDERING_ENGINE_ID);
      for (const vue of MPR_VUES) {
        engineRef.current?.disableElement(vue.id);
        engineRef.current?.disableElement(vignetteId(vue.id));
      }
      engineRef.current?.disableElement(VIEWPORT_3D_ID);
      vignetteEchelle.current = {};
      cache.removeVolumeLoadObject(VOLUME_ID);
    } catch { /* rien à défaire */ }
    mprMonte.current = false;
    setMpr({ phase: "absent" });
    setMaillage({ phase: "absent" });
    setOutilMpr("croix");
    setMode("axial");
    // Volontairement sur `serieId` seul : c'est le changement de série qui invalide.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serieId]);

  // Remesurage du canevas, une fois que la disposition a fini de bouger.
  //
  // Deux choses la font bouger APRÈS l'activation des viewports : la bascule
  // axial/MPR, qui masque un conteneur et en montre un autre, et l'apparition de la
  // barre de navigation sous l'image, qui retire une quarantaine de pixels. Sans ce
  // remesurage différé, le canevas reste plus haut que sa boîte : l'image revient
  // déformée, et tout ce qui se place « en bas de l'image » — la règle graduée en
  // premier — tombe hors du cadre visible.
  //
  // La règle est allumée ici, et pas plus tôt : elle s'initialise en lisant les coins
  // de la vue, et une annotation sans points fait planter son rendu dans gl-matrix.
  useEffect(() => {
    const t = setTimeout(() => {
      try {
        engineRef.current?.resize(true, false);
        if (mode === "axial" && chargement.etat === "pret") activerEchelle(TOOL_GROUP_ID);
        if (mode === "mpr" && mpr.phase === "prete") activerEchelle(MPR_TOOL_GROUP_ID);
      } catch { /* démonté */ }
    }, 0);
    return () => clearTimeout(t);
  }, [mode, chargement.etat, mpr.phase]);

  // Le maillage 3D — l'équivalent du bouton « Update » d'ITK-SNAP.
  const reconstruireMaillage = useCallback(async () => {
    setMaillage({ phase: "calcul" });
    try {
      const { segmentation } = await import("@cornerstonejs/tools");
      await segmentation.addSurfaceRepresentationToViewport(VIEWPORT_3D_ID, [
        { segmentationId: SEGMENTATION_ID },
      ]);
      // `addSurfaceRepresentationToViewport` rend la main avant que l'acteur ne soit
      // dans la scène : la conversion masque -> surface se fait dans un worker. Un
      // recadrage immédiat viserait une scène encore vide, et le maillage — pourtant
      // calculé — resterait hors champ. On attend donc l'acteur.
      const vp3d = engineRef.current?.getViewport(VIEWPORT_3D_ID) as
        (Types.IViewport & { getActors?: () => unknown[] }) | undefined;
      if (!vp3d) throw new Error("Vue 3D absente.");

      // Une minute de budget : sur cette série la conversion prend une dizaine de
      // secondes, mais elle dépend du nombre de voxels marqués. Dix secondes, valeur
      // d'abord retenue, faisaient conclure à un échec alors que le maillage arrivait.
      const apparu = await attendre(() => (vp3d.getActors?.().length ?? 0) > 0, 120, 500);

      // Même précaution que pour les coupes : la représentation surfacique a sa propre
      // palette. Sans ce rappel, la carotide gauche sortirait verte alors que la
      // légende du panneau la donne en bleu.
      COULEURS_SEGMENTS.forEach((couleur, i) => {
        try { segmentation.config.color.setSegmentIndexColor(VIEWPORT_3D_ID, SEGMENTATION_ID, i + 1, couleur); }
        catch { /* segment absent */ }
      });
      // Un acteur surfacique prend sa couleur à la construction : la changer après coup
      // ne le repeint pas tant que la représentation n'est pas déclarée modifiée.
      try {
        segmentation.triggerSegmentationEvents.triggerSegmentationRepresentationModified(
          VIEWPORT_3D_ID, SEGMENTATION_ID,
        );
      } catch { /* rien à notifier */ }

      vp3d.resetCamera();
      vp3d.render();
      if (!apparu) {
        throw new Error(
          "La reconstruction dépasse une minute. Elle continue peut-être en arrière-plan : "
          + "relancer affichera le maillage s'il a fini.",
        );
      }
      setMaillage({ phase: "fait" });
    } catch (e) {
      setMaillage({
        phase: "erreur",
        message: e instanceof Error ? e.message : "Reconstruction impossible.",
      });
    }
  }, []);

  // Le canevas doit suivre la fenêtre : sans cela, un redimensionnement laisse
  // l'image et les surimpressions décalées l'une par rapport à l'autre.
  useEffect(() => {
    const surRedimensionnement = () => {
      try { engineRef.current?.resize(true, false); } catch { /* démonté */ }
    };
    window.addEventListener("resize", surRedimensionnement);
    return () => window.removeEventListener("resize", surRedimensionnement);
  }, []);

  // ── Sonde sous le curseur ──────────────────────────────────────────────────
  //
  // Un seul écouteur, posé sur le conteneur : il retrouve le viewport survolé par
  // l'élément sous le pointeur. Le calcul est différé à la frame suivante — un
  // mousemove peut arriver à chaque pixel parcouru.
  const sonder = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    // Cornerstone insère ses propres div et canvas dans l'élément qu'on lui a donné :
    // la cible de l'événement n'est jamais cet élément-là. On remonte les ancêtres
    // jusqu'à en trouver un que cornerstone reconnaisse.
    let enabled: ReturnType<typeof getEnabledElement> | undefined;
    for (let n: HTMLElement | null = e.target as HTMLElement; n && !enabled; n = n.parentElement) {
      try { enabled = getEnabledElement(n as HTMLDivElement); } catch { /* pas celui-ci */ }
    }
    const vp = enabled?.viewport as Types.IStackViewport | Types.IVolumeViewport | undefined;
    if (!vp?.canvasToWorld) return;

    const rect = (enabled!.viewport.element as HTMLElement).getBoundingClientRect();
    const monde = vp.canvasToWorld([e.clientX - rect.left, e.clientY - rect.top]);

    let voxel: [number, number, number] | null = null;
    let valeur: number | null = null;
    try {
      const donnees = vp.getImageData?.();
      if (donnees) {
        const ijk = csUtilities.transformWorldToIndex(donnees.imageData, monde);
        const [i, j, k] = ijk;
        const [dx, dy, dz] = donnees.dimensions;
        if (i >= 0 && j >= 0 && k >= 0 && i < dx && j < dy && k < dz) {
          voxel = [i, j, k];
          // `getAtIJK` rend aussi bien un scalaire qu'un triplet RVB : seul le
          // scalaire a un sens en unités Hounsfield.
          const brut = donnees.voxelManager?.getAtIJK(i, j, k);
          valeur = typeof brut === "number" ? brut : null;
        }
      }
    } catch { /* hors volume : position seule */ }

    setSonde({ monde: [monde[0], monde[1], monde[2]], voxel, valeur, segment: segmentSous(monde, vp) });
  }, []);

  /** Un clic pendant l'invite MedSAM2 : la coupe part au worker, le masque revient.
   *
   *  Le bouton gauche a été libéré de tout outil cornerstone (`libererBoutonPrimaire`),
   *  sinon ce clic déclencherait AUSSI l'outil actif.
   */
  const inviter = useCallback(async (e: React.MouseEvent<HTMLDivElement>) => {
    // Une propagation tient la mémoire du worker : le clic qui part pendant qu'elle
    // tourne revient en 409 et remplace son avancement par un message d'erreur.
    if (!invite.actif || invite.phase === "envoi" || invite.phase === "propagation") return;

    const analysisId = analyse?.id;
    if (!analysisId) {
      setInvite((v) => ({ ...v, phase: "erreur",
        message: "Aucune analyse ouverte : rien ne désigne la série à segmenter." }));
      return;
    }

    // Même remontée d'ancêtres que la sonde : cornerstone insère ses propres éléments,
    // la cible de l'événement n'est jamais celui qu'on lui a confié.
    let enabled: ReturnType<typeof getEnabledElement> | undefined;
    for (let n: HTMLElement | null = e.target as HTMLElement; n && !enabled; n = n.parentElement) {
      try { enabled = getEnabledElement(n as HTMLDivElement); } catch { /* pas celui-ci */ }
    }
    const vp = enabled?.viewport as Types.IStackViewport | undefined;
    if (!vp?.canvasToWorld) return;

    const rect = (enabled!.viewport.element as HTMLElement).getBoundingClientRect();
    const monde = vp.canvasToWorld([e.clientX - rect.left, e.clientY - rect.top]);
    const donnees = vp.getImageData?.();
    if (!donnees) return;
    const [i, j] = csUtilities.transformWorldToIndex(donnees.imageData, monde);
    const [dx, dy] = donnees.dimensions;
    if (i < 0 || j < 0 || i >= dx || j >= dy) return;      // clic hors image

    // Le SOPInstanceUID de la coupe AFFICHÉE : c'est lui qui désigne la coupe au worker.
    const rang = vp.getCurrentImageIdIndex?.() ?? 0;
    const uid = index?.slices?.[rang]?.sop_instance_uid;
    if (!uid) {
      setInvite((v) => ({ ...v, phase: "erreur",
        message: "Cette coupe n'a pas de SOPInstanceUID dans l'index de la série." }));
      return;
    }

    const segmentActif = segmentation.segmentIndex.getActiveSegmentIndex(SEGMENTATION_ID) ?? 1;
    setInvite((v) => ({ ...v, phase: "envoi", message: undefined }));
    try {
      const reponse = await api.segmentPrompt({
        // L'ANALYSE, pas le chemin : le serveur en déduit la série.
        analysis_id: analysisId,
        sop_instance_uid: uid,
        segment_index: segmentActif,
        // Un clic = un point POSITIF. Les points d'exclusion viendront avec le second
        // geste ; le contrat les porte déjà.
        points: [{ x: Math.round(i), y: Math.round(j), positive: true }],
      });
      const masque = decodeRle(reponse.rle, reponse.rows, reponse.columns);
      const ecriture = writeMaskToActiveSlice(VIEWPORT_ID, SEGMENTATION_ID, segmentActif, masque);
      setInvite((v) => ({
        ...v, phase: "repos",
        dernier: { ...ecriture, conflits: ecriture.conflits, autreSegment: ecriture.autreSegment },
        clic: { sop_instance_uid: uid, x: Math.round(i), y: Math.round(j) },
      }));
    } catch (err) {
      setInvite((v) => ({ ...v, phase: "erreur",
        message: err instanceof Error ? err.message : String(err) }));
    }
  }, [invite.actif, invite.phase, analyse?.id, index]);

  /** Le clic mémorisé appartient à UNE série. Changer d'analyse le rend caduc, et le
   *  garder ferait propager depuis une coupe qui n'existe plus — une 404 côté worker,
   *  après une minute d'attente. */
  useEffect(() => {
    setInvite((v) => (v.clic ? { ...v, clic: undefined, dernier: undefined } : v));
  }, [analyse?.id]);

  /** Rejoue le dernier clic sur les coupes voisines — la propagation en z.
   *
   *  Le décrochage du masque à la bifurcation fait dix-sept coupes : autant de clics
   *  sans cela. C'est le prédicteur vidéo de SAM2 qui travaille côté worker, et sa
   *  mémoire d'une coupe à l'autre rend des contours plus réguliers qu'une répétition
   *  d'invites indépendantes.
   *
   *  Les masques reviennent DÉSIGNÉS PAR UID : le rang obligerait à refaire ici
   *  l'arithmétique de la fenêtre du worker, et une divergence d'un cran les décalerait
   *  tous sans lever d'erreur.
   */
  const propager = useCallback(async (
    direction: "forward" | "backward", coupes: number,
  ) => {
    const analysisId = analyse?.id;
    const clic = invite.clic;
    if (!analysisId || !clic || invite.phase === "envoi" || invite.phase === "propagation") return;

    const segmentActif = segmentation.segmentIndex.getActiveSegmentIndex(SEGMENTATION_ID) ?? 1;
    setInvite((v) => ({ ...v, phase: "propagation", message: undefined }));
    try {
      const reponse = await api.segmentPropagate({
        analysis_id: analysisId,
        sop_instance_uid: clic.sop_instance_uid,
        segment_index: segmentActif,
        points: [{ x: clic.x, y: clic.y, positive: true }],
        direction,
        slice_count: coupes,
      });

      // UID -> imageId de la coupe SOURCE. `index.slices` et `imageIds` sont construits
      // dans le même ordre, celui de l'index de série ; c'est le seul endroit du
      // navigateur qui connaisse ce rattachement.
      const parUid = new Map(index?.slices?.map((s, i) => [s.sop_instance_uid, imageIds[i]]) ?? []);
      const aEcrire = reponse.slices.flatMap((c) => {
        const sourceImageId = parUid.get(c.sop_instance_uid);
        return sourceImageId
          ? [{ sourceImageId, masque: decodeRle(c.rle, c.rows, c.columns) }]
          : [];
      });

      const ecriture = writeMasksToSlices(SEGMENTATION_ID, segmentActif, aEcrire);

      setInvite((v) => ({
        ...v, phase: "repos",
        dernier: {
          ecrits: ecriture.ecrits,
          coupes: ecriture.coupesEcrites,
          // Les coupes hors du labelmap s'ajoutent à celles que cornerstone a refusées :
          // toutes deux sont des coupes rendues par le modèle et non écrites, et les
          // séparer à l'écran n'aiderait pas le médecin.
          ignorees: ecriture.coupesIgnorees + (reponse.slices.length - aEcrire.length),
          // Les voxels ÉCARTÉS parce qu'ils appartenaient à l'autre carotide. Quelques-uns
          // sont un débordement de frontière ; beaucoup disent que le segment actif n'est
          // pas celui qu'on corrige.
          conflits: ecriture.conflit?.voxels,
          autreSegment: ecriture.conflit?.autreSegment,
          annuler: ecriture.annuler,
        },
      }));
    } catch (err) {
      setInvite((v) => ({ ...v, phase: "erreur",
        message: err instanceof Error ? err.message : String(err) }));
    }
  }, [analyse?.id, invite.clic, invite.phase, index, imageIds]);

  /** Éteint l'invite. Le bouton gauche n'a qu'UN maître.
   *
   *  L'invite traite son clic elle-même, en dehors de cornerstone. Si elle restait active
   *  pendant qu'un outil tient le bouton gauche, un seul clic ferait DEUX gestes sur le
   *  même pixel : la retouche manuelle ET un envoi au worker. Tout ce qui réclame le
   *  bouton gauche passe donc par ici d'abord.
   *
   *  `restoreTool` dit si l'outil cornerstone de la pile doit reprendre le bouton : faux
   *  quand l'appelant vient justement d'en armer un autre — il le prend à la ligne
   *  suivante —, vrai quand il arme le bouton d'un AUTRE groupe d'outils et laisse donc
   *  celui de la pile libre.
   */
  const deactivatePrompt = useCallback((restoreTool: boolean) => {
    if (!invite.actif) return;
    if (restoreTool) setPrimaryTool(outil);
    setInvite((v) => ({ actif: false, phase: requeteEnCours(v.phase) ? v.phase : "repos" }));
  }, [invite.actif, outil]);

  /** Activer l'invite LIBÈRE le bouton gauche ; la quitter rend l'outil précédent. */
  const basculerInvite = useCallback((actif: boolean) => {
    if (!actif) { deactivatePrompt(true); return; }
    libererBoutonPrimaire();
    setInvite((v) => ({ actif: true, phase: requeteEnCours(v.phase) ? v.phase : "repos" }));
  }, [deactivatePrompt]);

  // Compteurs de coupe des vues reconstruites, rafraîchis quand une caméra bouge.
  useEffect(() => {
    if (mpr.phase !== "prete") return;
    const maj = () => {
      const engine = engineRef.current;
      if (!engine) return;
      const compteurs: Record<string, { index: number; total: number }> = {};
      for (const vue of MPR_VUES) {
        try {
          const vp = engine.getViewport(vue.id) as Types.IVolumeViewport;
          const { currentStepIndex, numScrollSteps } =
            csUtilities.getVolumeViewportScrollInfo(vp, VOLUME_ID);
          compteurs[vue.id] = { index: currentStepIndex, total: numScrollSteps };
        } catch { /* vue pas encore prête */ }
      }
      setCoupesMpr(compteurs);

      // Vignettes : même coupe que la vue principale, mais toujours à l'échelle
      // « vue entière ». Le rectangle marque ce que la grande vue montre.
      const rectangles: Record<string, { l: number; t: number; w: number; h: number }> = {};
      for (const vue of MPR_VUES) {
        try {
          const vp = engine.getViewport(vue.id) as Types.IVolumeViewport;
          const vg = engine.getViewport(vignetteId(vue.id)) as Types.IVolumeViewport;
          if (!vp || !vg) continue;

          const cam = vp.getCamera();
          vg.setCamera({ focalPoint: cam.focalPoint, position: cam.position });
          vg.setCamera({ parallelScale: vignetteEchelle.current[vue.id] });
          vg.render();

          // Coins de la vue principale, exprimés dans le repère patient puis reportés
          // sur la vignette.
          const { width, height } = vp.getCanvas();
          const hg = vg.worldToCanvas(vp.canvasToWorld([0, 0]));
          const bd = vg.worldToCanvas(vp.canvasToWorld([width, height]));
          rectangles[vue.id] = {
            l: Math.min(hg[0], bd[0]),
            t: Math.min(hg[1], bd[1]),
            w: Math.abs(bd[0] - hg[0]),
            h: Math.abs(bd[1] - hg[1]),
          };
        } catch { /* vue pas encore prête */ }
      }
      setCadres(rectangles);
    };
    maj();
    // CAMERA_MODIFIED est émis sur l'ÉLÉMENT du viewport, pas seulement sur la cible
    // globale : n'écouter que cette dernière laissait les compteurs figés pendant que
    // l'image défilait — une barre qui bouge au-dessus d'un chiffre qui ment.
    const elements = mprRefs.current.slice(0, MPR_VUES.length).filter(Boolean) as HTMLDivElement[];
    for (const el of elements) el.addEventListener(Enums.Events.CAMERA_MODIFIED, maj);
    eventTarget.addEventListener(Enums.Events.CAMERA_MODIFIED, maj);
    return () => {
      for (const el of elements) el.removeEventListener(Enums.Events.CAMERA_MODIFIED, maj);
      eventTarget.removeEventListener(Enums.Events.CAMERA_MODIFIED, maj);
    };
  }, [mpr.phase]);

  /** Va à une coupe donnée dans une vue reconstruite. */
  const allerACoupeMpr = useCallback((viewportId: string, index: number) => {
    const element = engineRef.current?.getViewport(viewportId)?.element as HTMLDivElement | undefined;
    if (!element) return;
    csUtilities.jumpToSlice(element, { imageIndex: index, volumeId: VOLUME_ID })
      .catch(() => { /* coupe hors volume */ });
  }, []);

  /** Recadre une vue sur son contenu — l'équivalent du « zoom to fit » d'ITK-SNAP. */
  const cadrer = useCallback((viewportId: string) => {
    const vp = engineRef.current?.getViewport(viewportId);
    vp?.resetCamera();
    vp?.render();
  }, []);

  // ── Lancer une analyse sur la série affichée ───────────────────────────────
  //
  // Le patient vient de l'analyse déjà ouverte, ou du paramètre `?patient=`. Sans
  // l'un des deux, on ne lance rien : une analyse sans dossier n'a nulle part où
  // s'attacher, et en inventer un serait pire que refuser.
  const patientId =
    analyse?.patient_id
    ?? (typeof window !== "undefined"
      ? new URLSearchParams(window.location.search).get("patient")
      : null);

  useEffect(() => () => {
    if (pollAnalyse.current) clearInterval(pollAnalyse.current);
  }, []);

  const lancerAnalyse = useCallback(async () => {
    const serie = series.find((s) => s.id === serieId);
    if (!patientId || !serie) return;

    setLancement({ phase: "envoi" });
    try {
      const creee = await api.requestAnalysis(patientId, serie.path, "base");
      const debut = Date.now();
      setLancement({ phase: "suivi", secondes: 0 });

      let echecs = 0;
      pollAnalyse.current = setInterval(async () => {
        try {
          const a = await api.getAnalysis(creee.id);
          echecs = 0;
          if (a.status === "completed") {
            if (pollAnalyse.current) clearInterval(pollAnalyse.current);
            setAnalyse(a);
            setChargerSegAuto(true);
            setLancement({ phase: "repos" });
          } else if (a.status === "failed") {
            if (pollAnalyse.current) clearInterval(pollAnalyse.current);
            setLancement({ phase: "erreur", message: "L'analyse a échoué." });
          } else {
            setLancement({ phase: "suivi", secondes: Math.round((Date.now() - debut) / 1000) });
          }
        } catch (e) {
          // Trois échecs d'affilée, pas un : un hoquet réseau ne doit pas tout arrêter.
          echecs += 1;
          if (echecs >= 3) {
            if (pollAnalyse.current) clearInterval(pollAnalyse.current);
            setLancement({
              phase: "erreur",
              message: e instanceof Error ? `Suivi interrompu : ${e.message}` : "Suivi interrompu.",
            });
          }
        }
      }, 2000);
    } catch (e) {
      setLancement({
        phase: "erreur",
        message: e instanceof Error ? e.message : "Lancement impossible.",
      });
    }
  }, [patientId, series, serieId]);

  // ── Actions ────────────────────────────────────────────────────────────────
  const choisirOutil = useCallback((o: PrimaryTool) => {
    deactivatePrompt(false);          // l'outil armé juste après prend le bouton gauche
    setPrimaryTool(o);
    setOutil(o);
  }, [deactivatePrompt]);

  const choisirOutilMpr = useCallback((o: OutilMpr) => {
    deactivatePrompt(true);           // autre groupe d'outils : la pile reprend le sien
    setMprPrimaryTool(o);
    setOutilMpr(o);
  }, [deactivatePrompt]);

  /** Les vues reconstruites donnent le bouton gauche au curseur en croix, et l'invite
   *  n'écrit que dans le masque de la pile : y passer l'éteint. */
  const selectMode = useCallback((m: "axial" | "mpr") => {
    if (m === "mpr") deactivatePrompt(true);
    setMode(m);
  }, [deactivatePrompt]);

  // Si le masque disparaît, l'outil de retouche ne doit pas rester armé.
  const majSegChargee = useCallback((charge: boolean) => {
    setSegChargee(charge);
    if (!charge) {
      setOutil((actuel) => {
        if (actuel !== "brush" && actuel !== "eraser") return actuel;
        setPrimaryTool("wwwc");
        return "wwwc";
      });
    }
  }, []);

  const appliquerPreset = useCallback((ww: number, wc: number) => {
    const vp = engineRef.current?.getViewport(VIEWPORT_ID) as Types.IStackViewport | undefined;
    if (!vp) return;
    vp.setProperties({ voiRange: wwwcToRange(ww, wc) });
    vp.render();
    setVoi({ ww, wc });
  }, []);

  const allerACoupe = useCallback(async (i: number) => {
    const vp = engineRef.current?.getViewport(VIEWPORT_ID) as Types.IStackViewport | undefined;
    if (!vp) return;

    // La coupe visée est CHARGÉE AVANT d'y aller, si ses métadonnées manquent encore.
    //
    // Ce n'est pas de la prudence : c'est la cause du défaut. Quand une segmentation est
    // affichée, chaque changement de coupe fait demander à cornerstone si le masque
    // s'applique à la nouvelle — `isReferenceViewable(..., { asOverlay: true })` appelle
    // `matchImagesForOverlay`, qui lit
    //
    //     metaData.get(IMAGE_PLANE, imageId).imageOrientationPatient
    //
    // SANS vérifier que `get` a rendu quelque chose (StackViewport.js:1213). Or les
    // métadonnées d'une coupe n'existent qu'une fois celle-ci lue : viser au curseur une
    // coupe jamais chargée la désigne avant que son en-tête ne soit connu, et le
    // déréférencement lève « Cannot read properties of undefined ».
    //
    // Le rejet part d'une chaîne interne à cornerstone, PAS de celle que rend
    // `setImageIdIndex` : ni `.catch()` ni `try` posés ici ne l'attrapent. La seule prise
    // que nous ayons est en amont — faire exister les métadonnées avant de bouger.
    const imageId = vp.getImageIds()?.[i];
    if (imageId && !metaData.get("imagePlaneModule", imageId)) {
      try {
        await imageLoader.loadAndCacheImage(imageId);
      } catch {
        return;                       // coupe illisible : on reste où on est
      }
    }

    try {
      await vp.setImageIdIndex(i);
    } catch { /* coupe non disponible : on reste où on est */ }
  }, []);

  const reinitialiser = useCallback(() => {
    const vp = engineRef.current?.getViewport(VIEWPORT_ID) as Types.IStackViewport | undefined;
    if (!vp) return;
    vp.resetCamera();
    vp.setProperties({ voiRange: wwwcToRange(PRESETS[0].ww, PRESETS[0].wc) });
    vp.render();
  }, []);

  const enChargement = ["init", "series", "coupes"].includes(chargement.etat);

  return (
    <div className="flex flex-col h-[calc(100vh-8.5rem)] bg-slate-950 text-slate-200">

      {/* ── Barre d'outils ── */}
      <div className="flex flex-wrap items-center gap-3 px-4 py-2.5 bg-slate-900 border-b border-slate-800">
        <select
          value={serieId ?? ""}
          onChange={(e) => setSerieId(e.target.value)}
          disabled={series.length === 0}
          className="bg-slate-800 border border-slate-700 rounded-md px-2.5 py-1.5 text-sm text-slate-200 focus:outline-none focus:ring-1 focus:ring-sky-500 disabled:opacity-40 max-w-xs"
        >
          {series.length === 0 && <option>Aucune série</option>}
          {series.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label}{s.n_slices ? ` — ${s.n_slices} coupes` : ""}
            </option>
          ))}
        </select>

        <div className="w-px h-6 bg-slate-700" />

        {/* Disposition. Le mode reconstruit charge le volume entier : il se demande,
            il ne s'impose pas. */}
        <div className="flex gap-1">
          {([
            { id: "axial", label: "Axial", hint: "La pile de coupes acquises — chargement immédiat" },
            { id: "mpr",   label: "MPR",   hint: "Axial, sagittal et coronal reliés — charge le volume entier" },
          ] as const).map((d) => (
            <button
              key={d.id}
              onClick={() => selectMode(d.id)}
              title={d.hint}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                mode === d.id ? "bg-slate-700 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {d.label}
            </button>
          ))}
        </div>

        <div className="w-px h-6 bg-slate-700" />

        <div className="flex gap-1">
          {TOOLS.map((t) => (
            <button
              key={t.id}
              onClick={() => choisirOutil(t.id)}
              disabled={mode === "mpr"}
              title={mode === "mpr"
                ? "En MPR, le bouton gauche déplace le curseur en croix"
                : t.hint}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
                outil === t.id && mode === "axial" && !invite.actif
                  ? "bg-sky-600 text-white"
                  : "bg-slate-800 text-slate-300 hover:enabled:bg-slate-700"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="w-px h-6 bg-slate-700" />

        <div className="flex gap-1">
          {PRESETS.map((p) => (
            <button
              key={p.id}
              onClick={() => appliquerPreset(p.ww, p.wc)}
              title={`Fenêtre ${p.ww} / niveau ${p.wc}`}
              className="px-3 py-1.5 text-xs rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors"
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="ml-auto flex gap-1">
          <button
            onClick={effacerMesures}
            className="px-3 py-1.5 text-xs rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors"
          >
            Effacer les mesures
          </button>
          <button
            onClick={reinitialiser}
            className="px-3 py-1.5 text-xs rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700 transition-colors"
          >
            Réinitialiser la vue
          </button>
        </div>
      </div>

      {/* ── Corps ── */}
      <div className="flex-1 flex min-h-0">

        {/* Viewport */}
        <div
          className="flex-1 relative min-w-0 flex flex-col"
          onMouseMove={sonder}
          onMouseLeave={() => setSonde(null)}
          onClick={inviter}
        >
          <div className={`flex-1 relative min-h-0 ${mode === "mpr" ? "hidden" : ""}`}>
            <div
              ref={elementRef}
              onContextMenu={(e) => e.preventDefault()}
              className="absolute inset-0 bg-black"
            />

            {/* Surimpression : jamais par-dessus le curseur, jamais interactive */}
            {chargement.etat === "pret" && (
              <>
                <div className="absolute top-3 left-3 text-[11px] font-mono text-slate-400 pointer-events-none leading-relaxed">
                  <div className="text-slate-300">
                    {series.find((s) => s.id === serieId)?.label ?? serieId}
                  </div>
                  <div>Coupe {coupe.n} / {coupe.total}</div>
                  {coupe.z != null && <div>z = {coupe.z.toFixed(2)} mm</div>}
                </div>
                <div className="absolute bottom-3 left-3 text-[11px] font-mono text-slate-400 pointer-events-none">
                  W {Math.round(voi.ww)}  L {Math.round(voi.wc)}
                </div>
                <div className="absolute bottom-3 right-3 text-[11px] text-slate-500 pointer-events-none text-right leading-relaxed">
                  <div>molette : coupes · milieu : déplacer · droit : zoom</div>
                  <div className="text-amber-500/80">Images patient — usage restreint</div>
                </div>
              </>
            )}

            {enChargement && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/70">
                <span className="w-6 h-6 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
                <p className="text-sm text-slate-300">
                  {chargement.etat === "init"   && "Initialisation du moteur de rendu…"}
                  {chargement.etat === "series" && "Lecture du catalogue de séries…"}
                  {chargement.etat === "coupes" && "Indexation des coupes…"}
                </p>
              </div>
            )}

            {chargement.etat === "erreur" && (
              <div className="absolute inset-0 flex items-center justify-center p-6">
                <div className="max-w-md text-center">
                  <p className="text-sm font-medium text-slate-200 mb-2">{chargement.message}</p>
                  {chargement.detail && (
                    <p className="text-xs font-mono text-red-400/80 mb-4 break-words">{chargement.detail}</p>
                  )}
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Le viewer lit les coupes sur <code className="text-slate-300">/dataset/series</code>,
                    servi en développement par <code className="text-slate-300">ml/tools/fixture_server.py</code>.
                    Le backend .NET n&apos;expose pas encore ces routes.
                  </p>
                  <p className="text-xs font-mono text-slate-500 mt-3 break-all">
                    API interrogée : {apiUrl("/dataset/series")}
                  </p>

                  {/* Dire QUOI FAIRE, et pas seulement ce qui manque : sans ces deux
                      commandes, le message laisse chercher. */}
                  <div className="mt-4 text-left bg-slate-900 border border-slate-700 rounded-lg p-3">
                    <p className="text-[11px] text-slate-400 mb-2">Pour servir les fixtures :</p>
                    <pre className="text-[11px] font-mono text-slate-300 whitespace-pre-wrap leading-relaxed">
{`ml/tools/.venv/bin/python ml/tools/fixture_server.py --port 8010

# puis, dans frontend/ :
echo NEXT_PUBLIC_API_URL=http://127.0.0.1:8010 > .env.local
npm run dev`}
                    </pre>
                    <p className="text-[11px] text-slate-500 mt-2 leading-relaxed">
                      Port 8010 parce que Docker occupe 8000, et <code>127.0.0.1</code> plutôt
                      que <code>localhost</code> : ce dernier se résout d&apos;abord en IPv6,
                      où Docker écoute.
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Vues reconstruites */}
          {mode === "mpr" && (
            <div className="flex-1 relative min-h-0 grid grid-cols-2 grid-rows-2 gap-px bg-slate-800">
              {QUADRANTS.map((vue) => {
                // Le quadrant sans plan est celui du rendu 3D.
                if (!vue) {
                  return (
                    <div key="3d" className="relative bg-black min-h-[8rem]">
                      <div
                        ref={(el) => { mprRefs.current[3] = el; }}
                        onContextMenu={(e) => e.preventDefault()}
                        className="absolute inset-0"
                      />
                      <span className="absolute top-2 left-2 text-[11px] font-mono text-slate-400 pointer-events-none">
                        3D
                      </span>
                      {/* Le quadrant 3D est le seul dont les coins restent libres : les
                          autres portent une vignette de repérage. */}
                      {mpr.phase === "prete" && (
                        <div className="absolute top-2 right-3 text-[11px] text-slate-500 pointer-events-none text-right leading-relaxed">
                          <div>clic gauche : curseur en croix · molette : coupes</div>
                          <div className="text-amber-500/80">Images patient — usage restreint</div>
                        </div>
                      )}
                      {mpr.phase === "prete" && maillage.phase !== "fait" && (
                        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 px-4 text-center pointer-events-none">
                          {maillage.phase === "calcul" ? (
                            <>
                              <span className="w-5 h-5 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
                              <p className="text-[11px] text-slate-400">Reconstruction du maillage…</p>
                            </>
                          ) : (
                            <p className="text-[11px] text-slate-500 max-w-[14rem] leading-snug">
                              {maillage.phase === "erreur"
                                ? maillage.message
                                : segChargee
                                  ? "Surface des carotides à partir du masque."
                                  : "Charger d'abord la segmentation."}
                            </p>
                          )}
                        </div>
                      )}
                      {/* Bouton en bas à gauche, là où ITK-SNAP place « update ». */}
                      {mpr.phase === "prete" && maillage.phase !== "calcul" && (
                        <button
                          onClick={reconstruireMaillage}
                          disabled={!segChargee}
                          className="absolute bottom-2 left-2 px-2.5 py-1 text-[11px] rounded bg-slate-800 text-slate-200 hover:enabled:bg-slate-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                        >
                          {maillage.phase === "fait" ? "Recalculer" : "Reconstruire"}
                        </button>
                      )}
                    </div>
                  );
                }

                const i = MPR_VUES.indexOf(vue);
                return (
                  <div key={vue.id} className="relative bg-black min-h-[8rem]">
                    <div
                      ref={(el) => { mprRefs.current[i] = el; }}
                      onContextMenu={(e) => e.preventDefault()}
                      className="absolute inset-0"
                    />
                    <span className="absolute top-2 left-2 text-[11px] font-mono text-slate-400 pointer-events-none">
                      {vue.label}
                    </span>

                    {/* Lettres d'orientation, comme sur une console de lecture. */}
                    {mpr.phase === "prete" && (
                      <>
                        <Repere pos="top-1 left-1/2 -translate-x-1/2">{vue.reperes.haut}</Repere>
                        <Repere pos="bottom-1 left-1/2 -translate-x-1/2">{vue.reperes.bas}</Repere>
                        <Repere pos="left-1 top-1/2 -translate-y-1/2">{vue.reperes.gauche}</Repere>
                        <Repere pos="right-1 top-1/2 -translate-y-1/2">{vue.reperes.droite}</Repere>
                      </>
                    )}

                    {/* Vignette de repérage, en haut à droite comme dans ITK-SNAP. */}
                    <div
                      className="absolute top-2 right-6 border border-slate-600 bg-black overflow-hidden"
                      style={{ width: VIGNETTE_PX, height: VIGNETTE_PX }}
                    >
                      <div
                        ref={(el) => { vignetteRefs.current[i] = el; }}
                        onContextMenu={(e) => e.preventDefault()}
                        className="absolute inset-0 pointer-events-none"
                      />
                      {cadres[vue.id] && (
                        <div
                          className="absolute border border-amber-400 pointer-events-none"
                          style={{
                            left: Math.max(0, cadres[vue.id].l),
                            top: Math.max(0, cadres[vue.id].t),
                            width: Math.min(VIGNETTE_PX, cadres[vue.id].w),
                            height: Math.min(VIGNETTE_PX, cadres[vue.id].h),
                          }}
                        />
                      )}
                    </div>

                    {/* Barre verticale de défilement, sur le bord droit comme dans
                        ITK-SNAP : elle situe la coupe dans la pile d'un coup d'œil,
                        ce qu'un compteur seul ne fait pas. */}
                    {mpr.phase === "prete" && coupesMpr[vue.id] && (
                      <BarreCoupes
                        index={coupesMpr[vue.id].index}
                        total={coupesMpr[vue.id].total}
                        onChange={(i) => allerACoupeMpr(vue.id, i)}
                      />
                    )}

                    {/* Compteur de coupe et recadrage, comme sous chaque vue d'ITK-SNAP.
                        À gauche : la règle graduée occupe le bas au centre. */}
                    {mpr.phase === "prete" && (
                      <div className="absolute bottom-1 left-2 flex items-center gap-2">
                        <button
                          onClick={() => cadrer(vue.id)}
                          className="px-2 py-0.5 text-[10px] rounded bg-slate-800/80 text-slate-300 hover:bg-slate-700"
                        >
                          Ajuster
                        </button>
                        <span className="text-[11px] font-mono text-slate-400">
                          {coupesMpr[vue.id]
                            ? `${coupesMpr[vue.id].index + 1} / ${coupesMpr[vue.id].total}`
                            : "—"}
                        </span>
                      </div>
                    )}
                  </div>
                );
              })}

              {mpr.phase !== "prete" && (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-black/80 px-6 text-center">
                  {mpr.phase === "erreur" ? (
                    <>
                      <p className="text-sm text-slate-200">
                        Le volume n&apos;a pas pu être reconstruit.
                      </p>
                      <p className="text-xs font-mono text-red-400/80 break-words max-w-md">{mpr.message}</p>
                      <button
                        onClick={() => setMode("axial")}
                        className="mt-2 px-3 py-1.5 text-xs rounded-md bg-slate-800 text-slate-300 hover:bg-slate-700"
                      >
                        Revenir à la vue axiale
                      </button>
                    </>
                  ) : (
                    <>
                      <span className="w-6 h-6 border-2 border-sky-400 border-t-transparent rounded-full animate-spin" />
                      <p className="text-sm text-slate-300">
                        Reconstruction du volume — {mpr.phase === "chargement" ? `${mpr.faites} / ${mpr.total} coupes` : "préparation…"}
                      </p>
                      <p className="text-xs text-slate-500 max-w-sm">
                        Les trois plans exigent la série entière en mémoire, soit environ
                        0,66 Gio. La vue axiale, elle, ne charge que la coupe affichée.
                      </p>
                    </>
                  )}
                </div>
              )}


            </div>
          )}

          {/* Navigation dans la pile */}
          {mode === "axial" && chargement.etat === "pret" && coupe.total > 1 && (
            <div className="flex items-center gap-3 px-4 py-2 bg-slate-900 border-t border-slate-800">
              <button onClick={() => allerACoupe(Math.max(0, coupe.n - 2))}
                      className="px-2 py-1 text-xs rounded bg-slate-800 hover:bg-slate-700">◀</button>
              <input
                type="range" min={0} max={coupe.total - 1} value={coupe.n - 1}
                onChange={(e) => allerACoupe(Number(e.target.value))}
                className="flex-1 accent-sky-500"
                aria-label="Coupe"
              />
              <button onClick={() => allerACoupe(Math.min(coupe.total - 1, coupe.n))}
                      className="px-2 py-1 text-xs rounded bg-slate-800 hover:bg-slate-700">▶</button>
              <span className="text-xs font-mono text-slate-400 w-24 text-right">
                {coupe.n} / {coupe.total}
              </span>
            </div>
          )}
        </div>

        {/* Panneau latéral */}
        <aside className="w-80 shrink-0 bg-slate-900 border-l border-slate-800 overflow-y-auto">
          <InspectorPanel sonde={sonde} />
          <SegmentationPanel
            viewportId={VIEWPORT_ID}
            index={index}
            imageIds={imageIds}
            analyse={analyse}
            pret={chargement.etat === "pret"}
            onCharge={majSegChargee}
            mprViewportIds={mpr.phase === "prete" ? MPR_VUES.map((v) => v.id) : null}
            autoCharger={chargerSegAuto}
            onAutoCharge={() => setChargerSegAuto(false)}
            onSegmentActif={setSegmentActif}
          />
          <WorkflowPanel
            analyse={analyse}
            outil={outil}
            onOutil={choisirOutil}
            segmentationChargee={segChargee}
            mpr={mode === "mpr"}
            outilMpr={outilMpr}
            onOutilMpr={choisirOutilMpr}
            patientId={patientId}
            serieAffichee={series.find((s) => s.id === serieId) ?? null}
            lancement={lancement}
            onLancer={lancerAnalyse}
            invite={invite}
            onInvite={basculerInvite}
            onPropager={propager}
            segmentActif={segmentActif}
          />
        </aside>
      </div>
    </div>
  );
}

/** Barre verticale de défilement des coupes, sur le bord droit d'une vue.
 *
 *  Un `input[type=range]` retourné plutôt qu'une barre dessinée à la main : on hérite
 *  du clavier, du glisser et du clic sur la piste sans les réécrire. `writing-mode`
 *  vertical est la manière normalisée de le faire ; `slider-vertical` reste là pour
 *  les moteurs qui ne l'ont pas encore. */
function BarreCoupes({ index, total, onChange }: {
  index: number;
  total: number;
  onChange: (i: number) => void;
}) {
  if (total <= 1) return null;
  return (
    <div className="absolute top-6 bottom-6 right-0.5 w-3 flex items-stretch justify-center
                    opacity-50 hover:opacity-100 transition-opacity pointer-events-auto">
      <input
        type="range"
        min={0}
        max={total - 1}
        value={index}
        onChange={(e) => onChange(Number(e.target.value))}
        aria-label={`Coupe ${index + 1} sur ${total}`}
        title={`Coupe ${index + 1} sur ${total}`}
        className="h-full accent-slate-400 cursor-ns-resize"
        style={{
          writingMode: "vertical-lr",
          direction: "rtl",
          WebkitAppearance: "slider-vertical",
          width: "0.75rem",
        } as React.CSSProperties}
      />
    </div>
  );
}

/** Lettre d'orientation sur un bord de vue. L'ambre est la couleur qu'emploient les
 *  consoles de lecture — et ITK-SNAP — pour ces repères. */
function Repere({ pos, children }: { pos: string; children: React.ReactNode }) {
  return (
    <span className={`absolute ${pos} text-[11px] font-mono text-amber-500/80 pointer-events-none select-none`}>
      {children}
    </span>
  );
}

// ── Utilitaires ───────────────────────────────────────────────────────────────

/** Cornerstone raisonne en bornes basse/haute ; les radiologues en largeur/niveau. */
function wwwcToRange(ww: number, wc: number) {
  return { lower: wc - ww / 2, upper: wc + ww / 2 };
}
function rangeToWwwc(lower: number, upper: number) {
  return { ww: upper - lower, wc: (upper + lower) / 2 };
}

/** Module d'outils, chargé une fois au montage. Le sondage est appelé à chaque
 *  mouvement de souris : il ne peut pas se permettre un `import()` par appel. */
let outils: typeof import("@cornerstonejs/tools") | null = null;

/** Étiquette du segment sous un point du monde, ou `null`. Le nom vient de la
 *  segmentation elle-même : c'est lui que le panneau annonce, pas un indice nu. */
function segmentSous(monde: Types.Point3, viewport: unknown): string | null {
  if (!outils) return null;
  try {
    const index = outils.utilities.segmentation.getSegmentIndexAtWorldPoint(
      SEGMENTATION_ID, monde, { viewport: viewport as Types.IViewport },
    );
    if (!index) return null;
    const seg = outils.segmentation.state.getSegmentation(SEGMENTATION_ID);
    return seg?.segments?.[index]?.label ?? `Segment ${index}`;
  } catch {
    return null;
  }
}

/** Attend qu'une condition devienne vraie, ou renonce. Rend `true` si elle l'est. */
async function attendre(condition: () => boolean, essais: number, msEntre: number) {
  for (let i = 0; i < essais; i += 1) {
    if (condition()) return true;
    await new Promise((r) => setTimeout(r, msEntre));
  }
  return condition();
}

function effacerMesures() {
  // Import dynamique : le module d'annotations n'est utile qu'ici. Le retrait ne
  // repeint pas de lui-même — sans ce rendu, la mesure resterait à l'écran.
  import("@cornerstonejs/tools").then(({ annotation }) => {
    annotation.state.removeAllAnnotations();
    getEnabledElementByViewportId(VIEWPORT_ID)?.viewport?.render();
  });
}
