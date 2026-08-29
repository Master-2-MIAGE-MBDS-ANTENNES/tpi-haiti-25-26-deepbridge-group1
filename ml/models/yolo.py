"""Adaptateur YOLO11 — implémente les ports `Trainer` et `Detector`.

YOLO ne tient pas `Segmenter` : une boîte n'est pas un masque, n'a pas la résolution du
millimètre et ne mesure aucun diamètre. Ce qu'il apporte est l'individuation — séparer et
nommer deux vaisseaux voisins, ce qu'une segmentation sémantique ne sait pas faire, et
c'est exactement le problème au-dessus de la bifurcation.

`ultralytics` est sous AGPL-3.0, là où TotalSegmentator est en Apache-2.0. Tant que YOLO
reste dans l'outillage et les notebooks la question ne se pose pas ; elle se posera à son
intégration au worker, qui est un service exposé.
"""

from __future__ import annotations

import pathlib
from collections.abc import Sequence
from typing import Any

from .ports import Detection, ValidationScores

# Réglages relevés dans le notebook 07 §4, qui a produit les poids `base40`. Les changer
# invalide les poids existants : ils ne décriraient plus le même entraînement.
#
# Les quatre augmentations mises à zéro ne sont pas un réglage de confort :
#   fliplr  échangerait la carotide DROITE et la GAUCHE du patient sans changer
#           l'étiquette — le côté est ANATOMIQUE, l'erreur serait invisible et grave ;
#   flipud  retourne haut/bas, ce qui n'existe pas dans une acquisition axiale ;
#   mosaic  colle quatre coupes en une image et détruit le contexte anatomique, or la
#           position d'un vaisseau dans le cou est une information ;
#   erasing efface des régions au hasard, et un vaisseau fait quelques dizaines de pixels.
TRAINING_DEFAULTS: dict[str, Any] = {
    "epochs": 40,
    "imgsz": 512,
    "batch": 16,
    "seed": 0,
    "fliplr": 0.0,
    "flipud": 0.0,
    "mosaic": 0.0,
    "erasing": 0.0,
    "verbose": False,
    "plots": False,
    "exist_ok": True,
}


class YoloTrainer:
    """Affinage de YOLO11 sur le jeu bootstrappé depuis le cache de masques."""

    name = "yolo11n"

    def __init__(self, base_weights: pathlib.Path) -> None:
        self.base_weights = pathlib.Path(base_weights)

    def available(self) -> tuple[bool, str]:
        try:
            import ultralytics  # noqa: F401
        except ImportError:
            return False, ("ultralytics absent : `pip install ultralytics`. Non inclus "
                           "dans requirements.txt — il tire torch et des poids")
        if not self.base_weights.exists():
            return False, f"poids de départ absents : {self.base_weights}"
        return True, f"YOLO11 prêt ({self.base_weights})"

    def weights_of(self, output: pathlib.Path, run: str = "base40") -> pathlib.Path:
        """Où se trouvent les poids d'un entraînement, sans le relancer."""
        return pathlib.Path(output) / run / "weights" / "best.pt"

    def train(self, dataset: pathlib.Path, output: pathlib.Path,
              run: str = "base40", device: str = "cpu", **options: Any) -> pathlib.Path:
        """Affine et rend le chemin des meilleurs poids.

        `dataset` est le `data.yaml` du jeu ; `output` DOIT être hors du dépôt — le jeu et
        les visualisations produites sont faits de coupes patient. Sans `project=`,
        ultralytics écrit ses `runs/` dans le répertoire courant, c'est-à-dire dans le
        dépôt lorsqu'on l'appelle depuis un notebook.
        """
        from ultralytics import YOLO

        settings = {**TRAINING_DEFAULTS, **options}
        model = YOLO(str(self.base_weights))
        model.train(data=str(dataset), project=str(output), name=run,
                    device=device, **settings)
        return self.weights_of(output, run)


class YoloDetector:
    """Détection et validation, traduites en `Detection` et `ValidationScores`.

    Sans cet adaptateur, l'appelant manipule `r.boxes.cls`, `v.box.ap50` et
    `v.ap_class_index` — de la structure interne d'ultralytics au milieu du propos.
    """

    name = "yolo11n"

    def __init__(self, weights: pathlib.Path) -> None:
        self.weights = pathlib.Path(weights)

    def available(self) -> tuple[bool, str]:
        try:
            import ultralytics  # noqa: F401
        except ImportError:
            return False, ("ultralytics absent : `pip install ultralytics`. Non inclus "
                           "dans requirements.txt — il tire torch et des poids")
        if not self.weights.exists():
            return False, f"poids absents : {self.weights}"
        return True, f"YOLO11 prêt ({self.weights})"

    def _model(self):
        from ultralytics import YOLO
        return YOLO(str(self.weights))

    def predict(self, images: Sequence[pathlib.Path | str],
                conf: float | None = None) -> list[list[Detection]]:
        """Une liste de détections PAR image, dans l'ordre reçu."""
        options: dict[str, Any] = {"verbose": False}
        if conf is not None:
            options["conf"] = conf
        results = self._model().predict([str(i) for i in images], **options)
        return [[Detection(label=r.names[int(c)], confidence=float(s))
                 for c, s in zip(r.boxes.cls, r.boxes.conf, strict=True)]
                for r in results]

    def validate(self, dataset: pathlib.Path, output: pathlib.Path,
                 run: str = "val", device: str = "cpu") -> ValidationScores:
        """Scores globaux et par classe. `None` = classe ABSENTE du jeu, pas un zéro."""
        v = self._model().val(data=str(dataset), device=device, verbose=False,
                              project=str(output), name=run, exist_ok=True, plots=False)
        seen = list(v.ap_class_index)
        per_class: dict[str, float | None] = {
            name: (float(v.box.ap50[seen.index(i)]) if i in seen else None)
            for i, name in v.names.items()
        }
        return ValidationScores(map50=float(v.box.map50),
                                map50_95=float(v.box.map),
                                per_class=per_class)
