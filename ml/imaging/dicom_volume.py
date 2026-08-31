"""Lecture d'une série DICOM : tri anatomique des coupes et conversion en Hounsfield.

Ces fonctions sont la préfiguration de `crop_neck` / `load_series` du worker ML
(cf. docs/plan-implementation-segmentation.md §5.3.2). Elles vivent ici plutôt que dans
`ml/app/` parce qu'elles tournent sur l'HÔTE, comme le reste de `ml/tools/`, et parce que
le notebook 02 doit pouvoir les appeler sans démarrer le conteneur.

Deux règles portées par ce module, chacune corrigeant un défaut relevé chez les promotions
précédentes (docs/methode-segmentation.md §3) :

  - les coupes sont triées sur `ImagePositionPatient`, JAMAIS sur le nom de fichier ;
  - les intensités sont converties en unités Hounsfield (`RescaleSlope`/`Intercept`),
    aucune normalisation par coupe.
"""

from __future__ import annotations

import dataclasses
import pathlib

import numpy as np
import pydicom


@dataclasses.dataclass
class Series:
    """Une série DICOM chargée, triée, en unités Hounsfield."""
    z: np.ndarray                  # position axiale de chaque coupe (mm)
    files: list[pathlib.Path]      # même ordre que z
    pixel_spacing: tuple[float, float]
    description: str
    patient_left_is_image_right: bool
    # Lu à la validation puis conservé : c'est l'identifiant STABLE de la série. Le nom du
    # répertoire en porte un autre, et un lot d'analyse qui ne le consigne pas ne peut plus
    # être rattaché à son DICOM une fois sorti de son contexte.
    series_uid: str = ""

    def __len__(self) -> int:
        return len(self.z)

    @property
    def spacing_z(self) -> float:
        return float(np.median(np.diff(self.z))) if len(self.z) > 1 else 1.0

    def hu(self, i: int) -> np.ndarray:
        """Coupe i en unités Hounsfield."""
        return to_hu(pydicom.dcmread(self.files[i]))

    def volume(self, indices=None) -> np.ndarray:
        """Empile les coupes demandées en un volume (z, y, x) d'unités Hounsfield."""
        idx = range(len(self)) if indices is None else indices
        return np.stack([self.hu(i) for i in idx])


def to_hu(ds: pydicom.Dataset) -> np.ndarray:
    """Applique RescaleSlope / RescaleIntercept. Sans ça, les valeurs ne sont pas des HU."""
    slope = float(getattr(ds, "RescaleSlope", 1.0))
    intercept = float(getattr(ds, "RescaleIntercept", 0.0))
    return ds.pixel_array.astype(np.float32) * slope + intercept


def load_series(directory: str | pathlib.Path) -> Series:
    """Charge les en-têtes d'une série et trie les coupes par position anatomique.

    Refuse un dossier contenant plusieurs `SeriesInstanceUID` : `dicom_path` doit désigner
    une série et une seule (cf. data/README.md).
    """
    directory = pathlib.Path(directory)
    entries, uids = [], set()
    for f in directory.rglob("*.dcm"):
        ds = pydicom.dcmread(f, stop_before_pixels=True)
        uids.add(str(ds.SeriesInstanceUID))
        entries.append((float(ds.ImagePositionPatient[2]), f, ds))

    if not entries:
        raise FileNotFoundError(f"Aucun fichier .dcm dans {directory}")
    if len(uids) > 1:
        raise ValueError(f"{len(uids)} séries dans {directory} — un dossier = une série")

    entries.sort(key=lambda e: e[0])          # <- position anatomique, pas nom de fichier
    head = entries[0][2]
    orient = [float(v) for v in getattr(head, "ImageOrientationPatient", [1, 0, 0, 0, 1, 0])]

    return Series(
        z=np.array([e[0] for e in entries]),
        files=[e[1] for e in entries],
        pixel_spacing=(float(head.PixelSpacing[0]), float(head.PixelSpacing[1])),
        description=str(getattr(head, "SeriesDescription", "")),
        # Convention radiologique : x du patient croît vers sa GAUCHE quand orient[0] < 0.
        # C'est ce qui fait que la gauche du patient apparaît à DROITE de l'image.
        patient_left_is_image_right=orient[0] > 0,
        series_uid=next(iter(uids)),
    )



# Ré-export : le bornage cervical vit désormais dans `neck_bounds.py` (une responsabilité
# par module). Ces noms restent accessibles via `dicom_volume` — les notebooks 01 à 07
# appellent `dv.find_neck`, `dv.air_profile`, `dv.crop_indices`, `dv.LUNG_MM2`.
from .neck_bounds import (  # noqa: E402,F401
    AIR_HU,
    BODY_HU,
    LUNG_MM2,
    NECK_PROFILE_SAMPLES,
    QUIET_MM2,
    NeckBounds,
    air_in_body_mm2,
    air_profile,
    crop_indices,
    find_neck,
)
