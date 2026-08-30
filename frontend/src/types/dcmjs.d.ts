// dcmjs n'embarque pas de déclarations. On ne déclare que ce dont le viewer se sert :
// la lecture d'un fichier DICOM, sa naturalisation en objet JavaScript, et le chemin
// inverse — dénaturaliser puis sérialiser — pour renvoyer un masque corrigé.
declare module "dcmjs" {
  export const data: {
    DicomMessage: {
      readFile(buffer: ArrayBuffer): { dict: Record<string, unknown> };
      /** Sérialise un dataset dénaturalisé en fichier DICOM (Part 10). */
      write?(dict: Record<string, unknown>): ArrayBuffer;
    };
    DicomMetaDictionary: {
      naturalizeDataset(dict: Record<string, unknown>): Record<string, unknown>;
      denaturalizeDataset(dataset: Record<string, unknown>): Record<string, unknown>;
    };
    datasetToBuffer(dataset: Record<string, unknown>): ArrayBuffer;
  };
}
