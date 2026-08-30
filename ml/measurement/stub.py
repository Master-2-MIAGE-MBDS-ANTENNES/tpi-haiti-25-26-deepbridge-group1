"""Mesureur de démonstration : trois diamètres fixes, le DICOM n'est pas lu.

Il reste utile après le branchement du vrai moteur — les tests et la démonstration
frontend n'ont pas à installer 1,7 Go de poids pour exercer le contrat.
"""

from __future__ import annotations

import logging

from .ports import OutputRequest, Side, SidesMeasurement

logger = logging.getLogger("deepbridge.ml")


class StubMeasurer:
    name = "stub"

    def available(self) -> tuple[bool, str]:
        return True, "bouchon : valeurs fixes, aucune lecture du DICOM"

    def measure_sides(self, dicom_path: str, variant: str = "base",
                      outputs: OutputRequest | None = None) -> SidesMeasurement:
        sides = {side: self.measure(dicom_path, side, variant) for side in ("right", "left")}
        warnings = []
        if outputs is not None:
            # Le bouchon ne segmente rien, donc il n'a rien à déposer. Le dire plutôt que
            # laisser un dossier vide : le médecin qui ouvre l'onglet des sorties doit
            # savoir pourquoi il est vide, sinon il conclut à une panne de l'interface.
            warnings.append("Aucun lot de sorties écrit : les diamètres viennent du "
                            "BOUCHON, il n'existe ni masque ni aperçu à déposer.")
        return SidesMeasurement(sides=sides, warnings=warnings)

    def measure(self, dicom_path: str, side: Side, variant: str = "base") -> tuple[float, float, float]:
        logger.warning("Mesure par BOUCHON : le DICOM %s n'est pas lu", dicom_path)
        if variant == "finetuned":
            # Décalées par rapport à `base` : sans écart, la vue comparée des deux
            # variantes afficherait deux colonnes identiques et serait invérifiable.
            return (1.6, 5.2, 6.1) if side == "right" else (3.6, 5.1, 6.0)
        return (2.1, 5.2, 6.1) if side == "right" else (3.9, 5.1, 6.0)
