"""Adaptateur MedSAM2 — pour l'instant, `Availability` seulement.

MedSAM2 segmente une coupe à la fois, guidé par des points : il ne tient donc pas
`Segmenter`, dont le contrat porte sur un volume (docs/annotation-3d.md). Ni `Trainer` :
on l'utilise tel quel, pour la correction humaine qui produira les étiquettes manquantes.
"""

from __future__ import annotations

import os


class MedSAM2:
    """Disponibilité des poids. L'inférence reste à écrire, côté `ml/app/main.py`."""

    name = "medsam2"

    def __init__(self, weights: str) -> None:
        self.weights = weights

    def available(self) -> tuple[bool, str]:
        if not os.path.isfile(self.weights):
            return False, f"Poids absents : {self.weights}"
        return True, f"MedSAM2 prêt ({self.weights})"
