// dcmjs n'embarque pas de déclarations. On ne déclare que ce dont le viewer se sert :
// la lecture d'un fichier DICOM et sa naturalisation en objet JavaScript.
declare module "dcmjs" {
  export const data: {
    DicomMessage: {
      readFile(buffer: ArrayBuffer): { dict: Record<string, unknown> };
    };
    DicomMetaDictionary: {
      naturalizeDataset(dict: Record<string, unknown>): Record<string, unknown>;
    };
  };
}
