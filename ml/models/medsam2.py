"""Adaptateur MedSAM2 — segmentation interactive d'UNE coupe, guidée par des points.

MedSAM2 ne tient pas `Segmenter`, dont le contrat porte sur un volume
(docs/annotation-3d.md) : il travaille coupe par coupe. Ni `Trainer` : on l'utilise tel
quel, pour la correction humaine qui produira les étiquettes manquantes.

Il ne mesure aucun diamètre et ne remplace pas TotalSegmentator.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

import numpy as np

logger = logging.getLogger("deepbridge.ml")

# La configuration DOIT correspondre au checkpoint. Celui que `ml-weights` dépose est un
# state_dict SAM2 nu — 471 tenseurs, 38,96 M paramètres, `patch_embed` à 96 canaux,
# 12 blocs de tronc : SAM2.1 hiera_tiny, en résolution 512. Une autre configuration ne
# chargerait pas, ou pire, chargerait partiellement.
MODEL_CONFIG = "configs/sam2.1_hiera_t512.yaml"


class MedSAM2:
    """Disponibilité des poids ET du prédicteur, puis l'inférence de coupe."""

    name = "medsam2"

    def __init__(self, weights: str) -> None:
        self.weights = weights
        self._predictor: Any = None
        # Le chargement prend plusieurs secondes. Deux invites simultanées le
        # déclencheraient deux fois et doubleraient la pointe mémoire, dans un conteneur
        # qui bute déjà sur TotalSegmentator.
        self._lock = threading.Lock()

    # ── port Availability ──

    def predictor_ready(self) -> tuple[bool, str]:
        """Le code d'inférence est-il là ? Les poids seuls ne rendent rien utilisable.

        Ce contrôle existe parce que la seule présence du fichier de poids faisait passer
        l'étape 2 du viewer au vert pendant que chaque clic du médecin retombait sur un
        501 : une capacité annoncée que le système n'avait pas.
        """
        try:
            import sam2  # noqa: F401
        except ImportError:
            return False, ("Poids présents mais paquet `sam2` absent de l'environnement "
                           "du worker : voir MedSAM2 dans ml/requirements.txt")
        return True, "prédicteur branché"

    def available(self) -> tuple[bool, str]:
        if not os.path.isfile(self.weights):
            return False, f"Poids absents : {self.weights}"
        pret, motif = self.predictor_ready()
        if not pret:
            return False, motif
        return True, f"MedSAM2 prêt ({self.weights})"

    # ── inférence ──

    def _load(self) -> Any:
        """Construit le prédicteur, une seule fois, et le garde.

        RÉSIDENT plutôt que rechargé à chaque appel : hiera_tiny pèse 156 Mo, et le
        médecin clique plusieurs fois de suite sur la même coupe pour affiner. Recharger
        à chaque invite ajouterait plusieurs secondes à chaque clic pour économiser une
        mémoire qui reste modeste devant celle de TotalSegmentator.
        """
        if self._predictor is not None:
            return self._predictor
        with self._lock:
            if self._predictor is not None:                 # posé pendant l'attente
                return self._predictor
            from sam2.build_sam import build_sam2
            from sam2.sam2_image_predictor import SAM2ImagePredictor

            logger.info("MedSAM2 : chargement de %s (%s)", self.weights, MODEL_CONFIG)
            modele = build_sam2(MODEL_CONFIG, self.weights, device="cpu")
            self._predictor = SAM2ImagePredictor(modele)
            logger.info("MedSAM2 : prédicteur prêt")
        return self._predictor

    def segment_slice(self, image: np.ndarray,
                      points: list[tuple[int, int, int]] | None = None,
                      box: list[int] | None = None) -> np.ndarray:
        """Masque booléen d'UNE coupe, guidé par des points et/ou une boîte.

        `image` est en niveaux de gris 8 bits ; `points` vaut [(x, y, label), ...] avec
        label 1 pour « dedans » et 0 pour « dehors ». `box` vaut [x0, y0, x1, y1].

        Rend le masque au format de l'image d'entrée. `multimask_output=False` : le
        contrat ne porte qu'un masque, et laisser le modèle en proposer trois obligerait
        à choisir ici, sans le médecin.
        """
        if not points and box is None:
            raise ValueError("Invite vide : au moins un point ou une boîte est nécessaire")

        predictor = self._load()
        # SAM2 attend trois canaux : la coupe est en niveaux de gris, on la réplique.
        rgb = np.repeat(np.asarray(image, dtype=np.uint8)[:, :, None], 3, axis=2)
        predictor.set_image(rgb)

        coords = np.array([[p[0], p[1]] for p in points], dtype=np.float32) if points else None
        labels = np.array([p[2] for p in points], dtype=np.int32) if points else None

        masks, scores, _ = predictor.predict(
            point_coords=coords,
            point_labels=labels,
            box=np.array(box, dtype=np.float32) if box is not None else None,
            multimask_output=False,
        )
        logger.info("MedSAM2 : masque rendu, score %.3f", float(np.ravel(scores)[0]))
        return np.asarray(masks[0], dtype=bool)
