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

  const labelmap = state.representationData?.Labelmap as
    { imageIds?: string[]; volumeId?: string } | undefined;
  if (!labelmap) throw new Error("Le masque chargé n'est pas un labelmap — export impossible.");

  // `generateLabelMaps2DFrom3D` lit `scalarData` et `dimensions` : il attend un labelmap
  // de VOLUME. Celui du panneau est un labelmap de PILE, indexé par `imageIds` — lui
  // passer la pile telle quelle lisait `scalarData` à `undefined` et plantait au premier
  // clic. La conversion existe déjà dans Cornerstone, et le panneau s'en sert pour le MPR.
  if (!labelmap.volumeId) {
    await csSegmentation.helpers.convertStackToVolumeLabelmap({ segmentationId });
  }
  const volumeId = (csSegmentation.state.getSegmentation(segmentationId)
    ?.representationData?.Labelmap as { volumeId?: string } | undefined)?.volumeId;
  if (!volumeId) throw new Error("Conversion du masque en volume impossible — export interrompu.");

  const volume = cache.getVolume(volumeId);
  const scalarData = volume?.voxelManager?.getCompleteScalarDataArray?.();
  if (!volume || !scalarData)
    throw new Error("Les voxels du masque ne sont pas accessibles — export interrompu.");

  const labelmaps = SegAdapter.generateLabelMaps2DFrom3D({
    scalarData,
    dimensions: volume.dimensions,
  });


  // GARDE-FOU, et il refuse aujourd'hui sur les données réelles — c'est voulu.
  //
  // Mesuré au navigateur le 30 août : l'export ne rend qu'UN segment, étiqueté « Left
  // carotid artery », contenant les deux carotides fusionnées. Le worker a donc mesuré
  // deux fois le même masque et rendu des diamètres presque doublés (3,05 -> 5,90 mm)
  // sur les deux côtés. Un NASCET faux présenté comme une correction de médecin est la
  // pire défaillance possible de ce projet : mieux vaut un bouton qui refuse.
  //
  // Ce contrôle tombe tant que la cause n'est pas trouvée — probablement la conversion
  // pile -> volume, qui paraît aplatir les valeurs de segment. Il se lèvera de lui-même
  // quand l'export rendra bien deux segments distincts.
  const segments = (labelmaps.segmentsOnLabelmap ?? []).filter((index: number) => index > 0);
  if (segments.length === 0)
    throw new Error("Le masque est vide : il n'y a aucune correction à enregistrer.");
  if (segments.length !== SEGMENT_LABELS.length)
    throw new Error(
      `Export refusé : le masque exporté porte ${segments.length} segment(s) `
      + `au lieu de ${SEGMENT_LABELS.length}. Les deux carotides seraient confondues et `
      + `la mesure rendue serait fausse. Voir docs/todo-diagrammes-sequence.md, B2.`);

  // Les libellés voyagent AVEC le fichier : sans eux, un relecteur ne saurait pas quel
  // segment est quelle carotide, et le worker s'appuie sur cet ordre — 1 droite, 2 gauche.
  //
  // Les deux séquences codées sont EXIGÉES par dcmjs, qui refuse sinon d'écrire le fichier
  // (« Segment does not contain all the required fields »). Ce ne sont pas des cases à
  // cocher : ce sont les mêmes codes SNOMED que `analysis_bundle/masks.py` pose sur le
  // masque machine. Une révision décrite autrement que son original ne se comparerait plus.
  (labelmaps as { metadata?: unknown[] }).metadata = SEGMENT_LABELS.map((label, i) => ({
    SegmentNumber: i + 1,
    SegmentLabel: label,
    SegmentAlgorithmType: "MANUAL",
    SegmentedPropertyCategoryCodeSequence: {
      CodeValue: "91723000",
      CodingSchemeDesignator: "SCT",
      CodeMeaning: "Anatomical structure",
    },
    SegmentedPropertyTypeCodeSequence: {
      CodeValue: "69105007",
      CodingSchemeDesignator: "SCT",
      CodeMeaning: "Carotid artery structure",
    },
  }));

  const sourceImages = imageIds
    .map((id) => cache.getImage(id))
    .filter((image): image is NonNullable<typeof image> => !!image);
  if (sourceImages.length === 0)
    throw new Error("Les coupes source ne sont plus en cache. "
                    + "Recharger la série avant d'enregistrer la correction.");

  const generated = SegAdapter.generateSegmentation(sourceImages, labelmaps, metaData);
  const dataset = (generated as { dataset?: Record<string, unknown> }).dataset ?? generated;

  // `datasetToBuffer` prend le dataset NATURALISÉ : il lit `_meta.TransferSyntaxUID` et
  // dénaturalise lui-même. Le dénaturaliser avant supprimait `_meta`, et l'export mourait
  // sur « Cannot read properties of undefined (reading 'TransferSyntaxUID') ».
  const buffer = dcmData.datasetToBuffer(dataset as Record<string, unknown>);
  return new Blob([buffer], { type: "application/dicom" });
}
