"""La chaîne d'imagerie : d'une série DICOM aux trois diamètres.

Ces modules vivaient dans `ml/tools/`, que le Dockerfile ne copie pas — l'adaptateur de
mesure se déclarait donc indisponible en conteneur et le worker repliait toujours sur le
bouchon. Ils forment en réalité le cœur du service, pas de l'outillage d'atelier : leur
place est à côté de `domain/`, `models/` et `measurement/`, dans l'image.

  `dicom_volume`     lire une série, trier sur z, convertir en unités Hounsfield
  `neck_bounds`      borner la portion cervicale, ou refuser
  `totalseg`         segmenter — deux tâches TotalSegmentator
  `mask_cache`       empreinte du recadrage, pour ne pas resegmenter pour rien
  `carotid_measure`  profil de diamètre par sphère inscrite, choix des trois points

`ml/tools/` garde ce qui prépare le corpus et ne tourne que sur l'hôte : inventaire,
extraction, jointure clinique, jeux d'entraînement.
"""

from . import carotid_measure, dicom_volume, mask_cache, neck_bounds, totalseg

__all__ = ["dicom_volume", "neck_bounds", "totalseg", "mask_cache", "carotid_measure"]
