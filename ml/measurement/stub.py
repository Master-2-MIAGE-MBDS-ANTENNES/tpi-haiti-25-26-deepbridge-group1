"""Mesureur de démonstration : trois diamètres fixes, le DICOM n'est pas lu.

Il reste utile après le branchement du vrai moteur — les tests et la démonstration
frontend n'ont pas à installer 1,7 Go de poids pour exercer le contrat.
"""

from __future__ import annotations

import logging

from .ports import Side

logger = logging.getLogger("deepbridge.ml")


class StubMeasurer:
    name = "stub"

    def available(self) -> tuple[bool, str]:
        return True, "bouchon : valeurs fixes, aucune lecture du DICOM"

    def measure_sides(self, dicom_path: str,
                      variant: str = "base") -> dict[Side, tuple[float, float, float]]:
        return {side: self.measure(dicom_path, side, variant) for side in ("right", "left")}

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        logger.warning("Mesure par BOUCHON : le DICOM %s n'est pas lu", dicom_path)
        if variant == "finetuned":
            # Décalées par rapport à `base` : sans écart, la vue comparée des deux
            # variantes afficherait deux colonnes identiques et serait invérifiable.
            return (1.6, 5.2, 6.1) if side == "right" else (3.6, 5.1, 6.0)
        return (2.1, 5.2, 6.1) if side == "right" else (3.9, 5.1, 6.0)
