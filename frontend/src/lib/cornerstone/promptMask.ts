/** Le masque rendu par MedSAM2, écrit dans le masque de travail de la coupe affichée.
 *
 *  Le point d'architecture qui rend cet outil petit : le masque s'écrit dans le MÊME
 *  labelmap que le pinceau. L'annulation, l'export en DICOM SEG, le dépôt de révision et
 *  la mesure refaite fonctionnent donc sans rien changer — c'est l'étape 3 du parcours,
 *  et elle ne bouge pas d'un octet.
 */

import { cache } from "@cornerstonejs/core";
import { segmentation } from "@cornerstonejs/tools";

/** Longueurs alternées commençant par le FOND -> masque booléen, en ordre C.
 *
 *  La convention vient du worker (`ml/imaging/slice_prompt.py`). Un décodeur qui
 *  supposerait l'inverse rendrait le masque en négatif : aucune erreur levée, et sur une
 *  carotide de 3 mm cela ne se voit presque pas. Les deux côtés sont testés.
 */
export function decodeRle(rle: number[], rows: number, columns: number): Uint8Array {
  const plat = new Uint8Array(rows * columns);
  let position = 0;
  let premierPlan = false;                 // la première longueur compte du FOND
  for (const longueur of rle) {
    if (premierPlan) plat.fill(1, position, position + longueur);
    position += longueur;
    premierPlan = !premierPlan;
  }
  return plat;
}

export class MaskWriteError extends Error {}

/* Les voxels qui appartiennent à l'AUTRE carotide ne sont jamais écrasés.
 *
 * Mesuré le 09/09/2026 sur l'analyse 49462be6 : une propagation MedSAM2 lancée sur la
 * carotide gauche alors que le segment actif était la droite a relabellisé 363 voxels sur
 * 22 coupes — 100 % de ce que la gauche a perdu, repris par la droite aux positions
 * identiques. Trou gauche passé de 4,2 à 10,8 mm, et NASCET droit de 45 % calculé en
 * partie sur la carotide gauche. Plausible, et faux.
 *
 * Ces voxels sont donc ÉCARTÉS, pas refusés : les deux carotides ne se recouvrent jamais,
 * si bien qu'un masque clippé à la frontière de l'autre reste anatomiquement juste. Une
 * correction gauche légitime passe donc entière, et seul un débordement est retenu. Le
 * compte remonte à l'écran : c'est lui qui trahit un segment actif erroné, où le masque
 * rendu tombe presque entièrement sur l'autre côté.
 */

/** Écrit le masque dans le segment actif, sur la coupe actuellement affichée.
 *
 *  Rend le nombre de pixels écrits, et l'état PRÉCÉDENT de ces mêmes pixels : c'est lui
 *  qui permet d'annuler. Sans annulation, un clic malheureux obligerait à recharger la
 *  segmentation et ferait perdre les corrections déjà faites.
 */
export function writeMaskToActiveSlice(
  viewportId: string,
  segmentationId: string,
  segmentIndex: number,
  masque: Uint8Array,
): { ecrits: number; conflits: number; autreSegment: number; annuler: () => void } {
  const labelmapImageId = segmentation.state.getCurrentLabelmapImageIdForViewport(
    viewportId, segmentationId,
  );
  if (!labelmapImageId) {
    throw new MaskWriteError(
      "Cette coupe n'a pas de masque de travail : la segmentation ne la référence pas.",
    );
  }
  const { ecrits, conflits, autreSegment, defaire } =
    ecrireDansLabelmap(labelmapImageId, segmentIndex, masque);
  segmentation.triggerSegmentationEvents.triggerSegmentationDataModified(segmentationId);
  return {
    ecrits,
    conflits,
    autreSegment,
    annuler: () => {
      defaire();
      segmentation.triggerSegmentationEvents.triggerSegmentationDataModified(segmentationId);
    },
  };
}

/** Une coupe de propagation : le masque, et la coupe SOURCE à laquelle il appartient.
 *
 *  `sourceImageId` est l'`imageId` de la coupe DICOM, pas celui du labelmap. C'est
 *  cornerstone qui fait la correspondance, et c'est important : le labelmap ne couvre
 *  que les coupes que la segmentation référence, si bien qu'un rang dans la série et un
 *  rang dans le labelmap ne coïncident pas.
 */
export type SliceMask = { sourceImageId: string; masque: Uint8Array };

/** Écrit les masques d'une propagation, sur plusieurs coupes, en un seul geste.
 *
 *  Les écritures sont groupées : un seul événement de rafraîchissement pour toute la
 *  propagation, et une seule annulation. Défaire dix-sept coupes en dix-sept fois
 *  obligerait le médecin à cliquer dix-sept fois pour revenir en arrière.
 *
 *  Les coupes que cornerstone ne sait pas rattacher au labelmap sont IGNORÉES et
 *  comptées : la propagation dépasse volontiers la plage couverte par la segmentation,
 *  et s'arrêter à la première serait pire que d'écrire les autres. Le compte est rendu
 *  pour que l'interface puisse le dire.
 */
export function writeMasksToSlices(
  segmentationId: string,
  segmentIndex: number,
  coupes: SliceMask[],
): {
  ecrits: number; coupesEcrites: number; coupesIgnorees: number;
  /** Non nul dès que des voxels ont été ÉCARTÉS parce qu'ils appartenaient à l'autre
   *  carotide. Compté À PART de `coupesIgnorees` : une coupe hors du labelmap est
   *  attendue, un recouvrement dit que le masque rendu tombe sur l'autre côté. Un
   *  débordement de frontière en produit quelques-uns ; un segment actif erroné en
   *  produit presque autant que le masque compte de voxels. */
  conflit: { coupes: number; voxels: number; autreSegment: number } | null;
  annuler: () => void;
} {
  const defaires: (() => void)[] = [];
  let ecrits = 0;
  let coupesEcrites = 0;
  let coupesIgnorees = 0;
  let coupesEnConflit = 0;
  let voxelsEnConflit = 0;
  let autreSegment = 0;

  for (const { sourceImageId, masque } of coupes) {
    const labelmapImageIds =
      segmentation.getLabelmapImageIdsForImageId(sourceImageId, segmentationId);
    const labelmapImageId = labelmapImageIds?.[0];
    if (!labelmapImageId) {
      coupesIgnorees += 1;
      continue;
    }
    try {
      const resultat = ecrireDansLabelmap(labelmapImageId, segmentIndex, masque);
      defaires.push(resultat.defaire);
      ecrits += resultat.ecrits;
      coupesEcrites += 1;
      if (resultat.conflits > 0) {
        coupesEnConflit += 1;
        voxelsEnConflit += resultat.conflits;
        autreSegment = resultat.autreSegment;
      }
    } catch (e) {
      if (!(e instanceof MaskWriteError)) throw e;
      coupesIgnorees += 1;
    }
  }

  segmentation.triggerSegmentationEvents.triggerSegmentationDataModified(segmentationId);

  return {
    ecrits,
    coupesEcrites,
    coupesIgnorees,
    conflit: coupesEnConflit > 0
      ? { coupes: coupesEnConflit, voxels: voxelsEnConflit, autreSegment }
      : null,
    annuler: () => {
      for (const defaire of defaires) defaire();
      segmentation.triggerSegmentationEvents.triggerSegmentationDataModified(segmentationId);
    },
  };
}

/** Le cœur de l'écriture : un labelmap, un masque, et de quoi revenir en arrière.
 *
 *  Ne déclenche AUCUN événement — c'est l'appelant qui décide quand rafraîchir : une
 *  fois pour un clic, une fois pour toute une propagation.
 */
function ecrireDansLabelmap(
  labelmapImageId: string,
  segmentIndex: number,
  masque: Uint8Array,
): { ecrits: number; conflits: number; autreSegment: number; defaire: () => void } {
  const image = cache.getImage(labelmapImageId);
  const voxels = image?.voxelManager;
  if (!voxels) {
    throw new MaskWriteError("Le masque de travail de cette coupe n'est pas en cache.");
  }

  if (masque.length !== image.rows * image.columns) {
    // Le worker rend le masque à la taille de la coupe DICOM. Une taille différente
    // signifierait que la coupe segmentée n'est pas celle affichée — écrire quand même
    // décalerait le masque sans que rien ne le signale.
    throw new MaskWriteError(
      `Masque de ${masque.length} pixels pour une coupe de ${image.rows * image.columns} : `
      + "la coupe segmentée n'est pas celle affichée.",
    );
  }

  const avant: [number, number][] = [];
  let ecrits = 0;
  let conflits = 0;
  let autreSegment = 0;
  for (let i = 0; i < masque.length; i++) {
    if (!masque[i]) continue;
    const precedent = voxels.getAtIndex(i) as number;
    if (precedent === segmentIndex) continue;      // déjà écrit : rien à défaire
    if (precedent !== 0) {                          // appartient à l'AUTRE carotide
      conflits += 1;
      autreSegment = precedent;
      continue;
    }
    avant.push([i, precedent]);
    voxels.setAtIndex(i, segmentIndex);
    ecrits += 1;
  }

  return {
    ecrits,
    conflits,
    autreSegment,
    defaire: () => {
      for (const [i, valeur] of avant) voxels.setAtIndex(i, valeur);
    },
  };
}
