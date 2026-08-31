"""Adaptateur MedSAM2 — pour l'instant, `Availability` seulement.

MedSAM2 segmente une coupe à la fois, guidé par des points : il ne tient donc pas
`Segmenter`, dont le contrat porte sur un volume (docs/annotation-3d.md). Ni `Trainer` :
on l'utilise tel quel, pour la correction humaine qui produira les étiquettes manquantes.

`available()` répond sur DEUX conditions, et pas seulement sur la présence des poids —
voir `predictor_ready` pour la raison.
"""

from __future__ import annotations

import os


class MedSAM2:
    """Disponibilité des poids ET du prédicteur. L'inférence reste à écrire."""

    name = "medsam2"

    def __init__(self, weights: str) -> None:
        self.weights = weights

    def predictor_ready(self) -> tuple[bool, str]:
        """L'inférence est-elle branchée ? Non, pour l'instant.

        Ce contrôle existe parce que la seule présence du fichier de poids ne rend rien
        utilisable. Sans lui, déposer `medsam2.pt` sous `/data/models` suffisait à faire
        passer l'étape 2 du viewer au vert, en annonçant « prêt », pendant que chaque clic
        du médecin retombait sur le 501 de `POST /segment/prompt`. Une capacité annoncée
        que le système n'a pas : c'est le défaut que ce projet corrige partout ailleurs.

        L'ordre des travaux ne suffisait pas à s'en prémunir — il repose sur une discipline
        humaine, et un dépôt de poids par mégarde ramenait le mensonge. Le contrôle, lui,
        tient tout seul.

        **Au moment de brancher l'inférence** (docs/medsam2-correction.md §5) : écrire la
        segmentation de coupe dans cette classe, puis rendre `(True, ...)` ici. C'est le
        seul endroit à modifier pour que l'interface dise de nouveau la vérité.
        """
        return False, (f"Poids présents ({self.weights}) mais prédicteur non branché : "
                       f"l'inférence reste à écrire dans ml/models/medsam2.py")

    def available(self) -> tuple[bool, str]:
        if not os.path.isfile(self.weights):
            return False, f"Poids absents : {self.weights}"
        pret, motif = self.predictor_ready()
        if not pret:
            return False, motif
        return True, f"MedSAM2 prêt ({self.weights})"
