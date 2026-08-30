/**
 * Export du masque retouché en DICOM SEG — le symétrique de `createFromDICOMSegBuffer`.
 *
 * Le worker relit ce fichier par `SOPInstanceUID`, jamais par indice de trame : le
 * médecin ne corrige presque jamais toutes les coupes, et un SEG de quarante trames pour
 * une série qui en compte six cents est le cas normal. C'est `generateSegmentation` qui
 * pose les références ; ce module ne fait que l'alimenter correctement.
 *
 * Rien ici ne remplace le masque machine : la révision part comme un fichier de PLUS, et
 * c'est le worker qui la numérote.
 */

import { segmentation as csSegmentation } from "@cornerstonejs/tools";
import { cache, metaData } from "@cornerstonejs/core";

/** Les deux segments écrits par le worker, dans le même ordre — 1 droite, 2 gauche. */
export const SEGMENT_LABELS = ["Right carotid artery", "Left carotid artery"];

export interface RevisionResult {
  revision: number;
  file: string;
  author: string;
  created_at: string;
  measurements: Record<string, {
    measurable: boolean;
    reason?: string;
    d_stenosis?: number;
    d_distal?: number;
    d_bulb?: number;
    nascet_percent?: number;
    ecst_percent?: number;
    severity?: string;
  }>;
}

/**
 * Rend le masque courant sous forme de fichier DICOM SEG.
 *
 * Lève plutôt que de rendre un fichier douteux : un SEG mal formé serait relu par le
 * worker, mesuré, et rendrait un NASCET plausible — donc invérifiable à l'œil. Mieux vaut
 * un message d'erreur qu'un chiffre faux.
 */
export async function exportLabelmapAsSeg(
  segmentationId: string,
  imageIds: string[],
): Promise<Blob> {
  const { adaptersSEG } = await import("@cornerstonejs/adapters");
  const { data: dcmData } = await import("dcmjs");
  const { Segmentation: SegAdapter } = adaptersSEG.Cornerstone3D;

  const state = csSegmentation.state.getSegmentation(segmentationId);
  if (!state) throw new Error("Aucun masque chargé : rien à enregistrer.");

  // Le labelmap de pile est indexé par `imageIds` : ce sont ces images-là que
  // `generateSegmentation` référencera, et donc celles que le worker retrouvera.
  const labelmapImageIds =
    (state.representationData?.Labelmap as { imageIds?: string[] } | undefined)?.imageIds;
  if (!labelmapImageIds?.length)
    throw new Error("Le masque chargé n'est pas un labelmap de pile — export impossible.");

  const labelmapImages = labelmapImageIds
    .map((id) => cache.getImage(id))
    .filter((image): image is NonNullable<typeof image> => !!image);
  if (labelmapImages.length !== labelmapImageIds.length)
    throw new Error("Certaines coupes du masque ne sont plus en cache. "
                    + "Recharger le masque avant d'enregistrer la correction.");

  const sourceImages = imageIds
    .map((id) => cache.getImage(id))
    .filter((image): image is NonNullable<typeof image> => !!image);
  if (sourceImages.length === 0)
    throw new Error("Les coupes source ne sont pas en cache — export impossible.");

  const labelmaps = SegAdapter.generateLabelMaps2DFrom3D({
    imageIds: labelmapImageIds,
    images: labelmapImages,
  });

  // Les libellés voyagent AVEC le fichier : sans eux, un relecteur ne saurait pas quel
  // segment est quelle carotide, et le worker s'appuie sur cet ordre.
  (labelmaps as { metadata?: unknown[] }).metadata = SEGMENT_LABELS.map((label, i) => ({
    SegmentNumber: i + 1,
    SegmentLabel: label,
    SegmentAlgorithmType: "MANUAL",
    SegmentAlgorithmName: "DeepBridge — correction manuelle",
  }));

  const generated = SegAdapter.generateSegmentation(sourceImages, labelmaps, metaData);
  const dataset = (generated as { dataset?: Record<string, unknown> }).dataset ?? generated;
  const buffer = dcmData.datasetToBuffer(
    dcmData.DicomMetaDictionary.denaturalizeDataset(dataset as Record<string, unknown>),
  );
  return new Blob([buffer], { type: "application/dicom" });
}
