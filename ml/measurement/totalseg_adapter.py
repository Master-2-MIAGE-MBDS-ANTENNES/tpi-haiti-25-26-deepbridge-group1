"""Mesureur réel : TotalSegmentator, puis sphère inscrite sur le volume cervical.

Il ne réimplémente rien. La chaîne existe déjà et a été éprouvée dans les notebooks 02 et
04 ; cet adaptateur l'appelle dans l'ordre — lecture de la série, bornage du cou,
segmentation, profil de diamètre, choix des trois points.

Limite de packaging, à trancher : ces modules vivent dans `ml/tools/`, que le Dockerfile
ne copie pas dans l'image du worker. L'adaptateur importe donc tardivement et se déclare
indisponible en nommant ce qui manque, plutôt que de faire échouer le worker au démarrage.
Le rendre utilisable en conteneur demande de déplacer la chaîne dans un paquet copié par
l'image, ou de publier `tools` comme dépendance installable.
"""

from __future__ import annotations

import logging

from models import TotalSegmentatorSegmenter

from .ports import Side

logger = logging.getLogger("deepbridge.ml")


class TotalSegmentatorMeasurer:
    """Mesure réelle. Indisponible tant que la chaîne de `ml/tools/` n'est pas importable."""

    name = "totalsegmentator"

    def __init__(self, derived_root: str = "/data/derived",
                 segmenter: TotalSegmentatorSegmenter | None = None) -> None:
        self.derived_root = derived_root
        self.segmenter = segmenter or TotalSegmentatorSegmenter()

    def _chain(self):
        """Import tardif : l'absence des dépendances ne doit pas empêcher le worker de démarrer."""
        import carotid_measure
        import dicom_volume
        import neck_bounds
        return dicom_volume, neck_bounds, carotid_measure

    def available(self) -> tuple[bool, str]:
        try:
            self._chain()
        except ImportError as exc:
            return False, (f"chaîne de mesure non importable ({exc.name} absent) : "
                           f"`ml/tools/` n'est pas dans l'image du worker")
        ready, reason = self.segmenter.available()
        if not ready:
            return False, reason
        return True, f"{reason}, puis sphère inscrite sur le volume cervical"

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        import pathlib

        dicom_volume, neck_bounds, carotid_measure = self._chain()

        series = dicom_volume.load_series(dicom_path)
        z, air = neck_bounds.air_profile(series)
        bounds = neck_bounds.find_neck(z, air)
        if not bounds.valid:
            raise ValueError("Bornage cervical impossible : " + " | ".join(bounds.warnings))

        kept = neck_bounds.crop_indices(series, bounds)
        volume = series.volume(kept)
        spacing = (series.spacing_z, *series.pixel_spacing)
        # Même clé de cache que `ml/tools/feature_table.py` : le dossier d'ÉTUDE, pas l'UID
        # de série. Sinon une inférence lancée ici ne réutiliserait pas les masques déjà
        # calculés par l'outillage, et réciproquement.
        cache = pathlib.Path(self.derived_root) / pathlib.Path(dicom_path).parent.name
        seg = self.segmenter.segment(volume, spacing, float(series.z[kept[0]]), cache)
        if seg is None:
            raise ValueError("Segmentation indisponible : ni inférence ni cache exploitable")
        for w in seg.warnings:
            logger.warning("Mesure %s (%s) : %s", dicom_path, side, w)

        profile = carotid_measure.diameter_profile(seg.sides[side], spacing)
        d = carotid_measure.pick_diameters(profile, series.z[kept], floor_mm=2 * spacing[1])
        if not (d.d_stenosis and d.d_distal and d.d_bulb):
            raise ValueError(f"Côté {side} non mesurable : " + " | ".join(d.warnings))
        return float(d.d_stenosis), float(d.d_distal), float(d.d_bulb)
