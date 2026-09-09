// Initialisation de Cornerstone3D — une seule fois par onglet.
//
// Rien ici ne doit s'exécuter côté serveur : le décodeur DICOM ouvre des Web Workers
// et le rendu passe par WebGL. Le viewer est donc importé en `dynamic(..., {ssr:false})`
// et cette fonction n'est appelée que depuis un `useEffect`.

import { init as coreInit } from "@cornerstonejs/core";
import { init as dicomImageLoaderInit } from "@cornerstonejs/dicom-image-loader";
import { getToken } from "@/services/api";
import {
  init as toolsInit, addTool,
  PanTool, ZoomTool, WindowLevelTool, StackScrollTool, LengthTool,
  BrushTool, CrosshairsTool, ScaleOverlayTool, RegionSegmentPlusTool, ToolGroupManager,
  Enums as csToolsEnums, annotation as csAnnotation, utilities as csToolsUtilities,
} from "@cornerstonejs/tools";

const { MouseBindings } = csToolsEnums;

export const TOOL_GROUP_ID = "deepbridge-viewer";
/** Groupe distinct pour les trois vues MPR : le curseur en croix veut le bouton
 *  gauche, que le groupe de la pile réserve à l'outil choisi par l'utilisateur.
 *  Deux groupes évitent de reconfigurer toutes les liaisons à chaque bascule. */
export const MPR_TOOL_GROUP_ID = "deepbridge-mpr";

/** Outils dont le bouton gauche peut prendre le contrôle. Les autres boutons
 *  (milieu = déplacement, droit = zoom) et la molette restent fixes : un
 *  radiologue ne doit pas avoir à re-choisir son outil pour faire défiler. */
export type PrimaryTool = "wwwc" | "pan" | "zoom" | "length" | "brush" | "eraser";

export const PRIMARY_TOOL_NAME: Record<PrimaryTool, string> = {
  wwwc:   WindowLevelTool.toolName,
  pan:    PanTool.toolName,
  zoom:   ZoomTool.toolName,
  length: LengthTool.toolName,
  brush:  BrushTool.toolName,
  // MÊME outil que le pinceau, et ce n'est pas un raccourci.
  //
  // La classe exportée par Cornerstone sous le nom `EraserTool` est en réalité
  // `AnnotationEraserTool` (`@cornerstonejs/tools`, `tools/index.js`, ligne 67) : elle
  // efface des ANNOTATIONS — mesures de longueur, flèches, ROI — et ne touche jamais un
  // voxel de masque. La gomme paraissait donc sans effet : elle cherchait à supprimer
  // des annotations là où le médecin voulait retirer de la segmentation.
  //
  // Gommer dans un labelmap, c'est le pinceau avec une autre stratégie. D'où la même
  // valeur ici, et le choix de stratégie dans `setPrimaryTool`.
  eraser: BrushTool.toolName,
};

/** Ce que le bouton gauche ÉCRIT dans le masque, selon l'outil choisi. */
const BRUSH_STRATEGY: Record<"brush" | "eraser", string> = {
  brush:  "FILL_INSIDE_CIRCLE",
  eraser: "ERASE_INSIDE_CIRCLE",
};

let pret: Promise<void> | null = null;

/** Idempotente : les appels concurrents partagent la même promesse. */
export function ensureCornerstone(): Promise<void> {
  if (pret) return pret;
  pret = (async () => {
    coreInit();
    dicomImageLoaderInit({
      maxWebWorkers: Math.max(1, Math.min(4, (navigator.hardwareConcurrency ?? 4) - 1)),
      // Les coupes sont chargées par le loader XHR de cornerstone, PAS par `fetchAPI` :
      // sans ce crochet, elles partent sans jeton. Invisible tant que les images venaient
      // du serveur de fixtures, qui n'authentifie rien ; contre l'API .NET, ce sont mille
      // requêtes en 401 et un écran vide qui ressemble à une erreur CORS.
      //
      // Le corpus n'étant pas anonymisé, servir les coupes sans authentification n'était
      // pas une option : c'est le crochet qui s'adapte, pas la route qui s'ouvre.
      beforeSend: () => {
        const token = getToken();
        return token ? { Authorization: `Bearer ${token}` } : undefined;
      },
    });

    // Sans ce greffon, cornerstone refuse de convertir un masque en surface — donc
    // pas de maillage 3D. Il est chargé ici plutôt qu'importé en haut du module pour
    // que son poids ne pèse que sur les navigateurs qui ouvrent réellement le viewer.
    // Le cast est un contournement de typage entre paquets : `polymorphic-segmentation`
    // et `tools`, pourtant de la même version 5.8.2, déclarent chacun leur propre type
    // `Viewport` et TypeScript les juge incompatibles. Les implémentations, elles, le
    // sont — c'est le greffon officiel de cette version.
    const polySeg = await import("@cornerstonejs/polymorphic-segmentation");
    toolsInit({ addons: { polySeg: polySeg as unknown as Parameters<typeof toolsInit>[0] extends
      { addons: { polySeg: infer P } } ? P : never } });

    for (const t of [PanTool, ZoomTool, WindowLevelTool, StackScrollTool, LengthTool,
                     BrushTool, CrosshairsTool, ScaleOverlayTool,
                     RegionSegmentPlusTool]) {
      addTool(t);
    }

    // La règle graduée reprend le vert d'ITK-SNAP. Elle vaut mieux qu'un facteur de
    // zoom affiché : elle reste juste quelle que soit la taille de la fenêtre, et se
    // lit directement sur l'image — un radiologue estime une distance à l'œil avec.
    csAnnotation.config.style.setToolGroupToolStyles(TOOL_GROUP_ID, {
      [ScaleOverlayTool.toolName]: { color: "rgb(74, 222, 128)" },
    });
    csAnnotation.config.style.setToolGroupToolStyles(MPR_TOOL_GROUP_ID, {
      [ScaleOverlayTool.toolName]: { color: "rgb(74, 222, 128)" },
    });
  })();
  return pret;
}

/** Crée le groupe d'outils du viewer, ou le récupère s'il existe déjà. */
export function ensureToolGroup() {
  const existant = ToolGroupManager.getToolGroup(TOOL_GROUP_ID);
  if (existant) return existant;

  const groupe = ToolGroupManager.createToolGroup(TOOL_GROUP_ID);
  if (!groupe) throw new Error("Groupe d'outils non créé");

  for (const t of [WindowLevelTool, PanTool, ZoomTool, StackScrollTool, LengthTool, BrushTool]) {
    groupe.addTool(t.toolName);
  }
  groupe.addTool(ScaleOverlayTool.toolName, { scaleLocation: "bottom" });

  // Bindings fixes, conformes aux habitudes des consoles de lecture : la molette
  // fait défiler les coupes, le bouton du milieu déplace, le droit zoome. Seul le
  // bouton gauche change d'affectation selon l'outil choisi.
  groupe.setToolActive(PanTool.toolName,  { bindings: [{ mouseButton: MouseBindings.Auxiliary }] });
  groupe.setToolActive(ZoomTool.toolName, { bindings: [{ mouseButton: MouseBindings.Secondary }] });
  groupe.setToolActive(StackScrollTool.toolName, { bindings: [{ mouseButton: MouseBindings.Wheel }] });

  // Le pinceau part à 25 mm de rayon par défaut : sur une carotide de 5 mm, un seul
  // clic recouvrirait tout le cou. 2 mm laisse corriger voxel par voxel.
  csToolsUtilities.segmentation.setBrushSizeForToolGroup(TOOL_GROUP_ID, 2);

  return groupe;
}

/** Groupe d'outils des trois vues reconstruites. */
export function ensureMprToolGroup() {
  const existant = ToolGroupManager.getToolGroup(MPR_TOOL_GROUP_ID);
  if (existant) return existant;

  const groupe = ToolGroupManager.createToolGroup(MPR_TOOL_GROUP_ID);
  if (!groupe) throw new Error("Groupe d'outils MPR non créé");

  for (const t of [WindowLevelTool, PanTool, ZoomTool, StackScrollTool, LengthTool]) {
    groupe.addTool(t.toolName);
  }
  groupe.addTool(ScaleOverlayTool.toolName, { scaleLocation: "bottom" });
  // Croissance de région : un clic dans la lumière, l'algorithme suit le contraste.
  // Il travaille sur le VOLUME — d'où sa présence ici et pas dans le groupe de la pile.
  groupe.addTool(RegionSegmentPlusTool.toolName);
  // Bleu, comme le curseur d'ITK-SNAP — le vert par défaut de cornerstone se confond
  // avec les calcifications sur un angioscanner fenêtré en « os ».
  groupe.addTool(CrosshairsTool.toolName, { getReferenceLineColor: () => "rgb(96, 165, 250)" });

  // Le curseur en croix relie les trois plans : le déplacer dans l'axial fait suivre
  // le sagittal et le coronal. C'est l'outil qui donne son intérêt au mode MPR.
  groupe.setToolActive(CrosshairsTool.toolName, { bindings: [{ mouseButton: MouseBindings.Primary }] });
  groupe.setToolActive(PanTool.toolName,        { bindings: [{ mouseButton: MouseBindings.Auxiliary }] });
  groupe.setToolActive(ZoomTool.toolName,       { bindings: [{ mouseButton: MouseBindings.Secondary }] });
  groupe.setToolActive(StackScrollTool.toolName, { bindings: [{ mouseButton: MouseBindings.Wheel }] });

  return groupe;
}

/** Outil du bouton gauche dans les vues reconstruites : le curseur en croix, ou la
 *  croissance de région. Les deux réclament le bouton gauche, ils s'échangent. */
export type OutilMpr = "croix" | "region";

export function setMprPrimaryTool(outil: OutilMpr) {
  const groupe = ToolGroupManager.getToolGroup(MPR_TOOL_GROUP_ID);
  if (!groupe) return;
  const [actif, passif] = outil === "croix"
    ? [CrosshairsTool.toolName, RegionSegmentPlusTool.toolName]
    : [RegionSegmentPlusTool.toolName, CrosshairsTool.toolName];
  groupe.setToolPassive(passif);
  groupe.setToolActive(actif, { bindings: [{ mouseButton: MouseBindings.Primary }] });
}

/** Allume la règle graduée. À appeler APRÈS avoir ajouté les viewports au groupe :
 *  l'outil s'initialise en lisant le premier élément activé, et se plante sur un
 *  groupe encore vide (`Cannot destructure property 'viewport'`). */
export function activerEchelle(toolGroupId: string) {
  try { ToolGroupManager.getToolGroup(toolGroupId)?.setToolEnabled(ScaleOverlayTool.toolName); }
  catch { /* aucun viewport : la règle attendra */ }
}

/** Libère le bouton gauche : plus aucun outil cornerstone ne le prend.
 *
 *  Nécessaire pour l'invite MedSAM2, dont le clic est traité par le composant lui-même.
 *  Sans cela, le clic déclencherait AUSSI l'outil actif — le fenêtrage se dérèglerait au
 *  moindre glissement pendant que le médecin désigne la lumière du vaisseau. */
export function libererBoutonPrimaire() {
  const groupe = ToolGroupManager.getToolGroup(TOOL_GROUP_ID);
  if (!groupe) return;
  for (const nom of Object.values(PRIMARY_TOOL_NAME)) groupe.setToolPassive(nom);
}

/** Affecte le bouton gauche à un outil, en désactivant le précédent. */
export function setPrimaryTool(outil: PrimaryTool) {
  const groupe = ToolGroupManager.getToolGroup(TOOL_GROUP_ID);
  if (!groupe) return;
  const cible = PRIMARY_TOOL_NAME[outil];
  for (const nom of Object.values(PRIMARY_TOOL_NAME)) {
    if (nom !== cible) groupe.setToolPassive(nom);
  }
  // Pinceau et gomme sont le même outil : c'est la stratégie qui décide si le clic
  // remplit ou creuse. `overwrite` est laissé à sa valeur par défaut — la configuration
  // est FUSIONNÉE, donc le rayon de pinceau réglé plus haut survit au changement.
  if (outil === "brush" || outil === "eraser") {
    groupe.setToolConfiguration(BrushTool.toolName,
                                { activeStrategy: BRUSH_STRATEGY[outil] });
  }
  groupe.setToolActive(cible, { bindings: [{ mouseButton: MouseBindings.Primary }] });
}
