"""Couche modèles : ce que le projet sait des modèles, et comment on s'en sert.

  `registry`  ce qu'est chaque modèle — un `ModelSpec` par modèle, un seul endroit
  `store`     comment obtenir et localiser ses poids (port `WeightStore`)
  adaptateurs comment s'en servir, derrière les ports de `ports.py`

Ajouter un modèle : une entrée dans `registry.REGISTRY`, un adaptateur à côté qui
implémente les ports qu'il sait tenir. Rien d'autre à modifier — voir `README.md`.
"""

from . import registry
from .medsam2 import MedSAM2
from .ports import (
    Availability,
    Detection,
    Detector,
    Segmenter,
    Trainer,
    ValidationScores,
    WeightStore,
)
from .registry import REGISTRY, UNAVAILABLE, ModelSpec, resolve_variant
from .store import FileWeightStore, RepositoryPath
from .totalsegmentator import TotalSegmentatorSegmenter
from .yolo import YoloDetector, YoloTrainer

__all__ = [
    "registry", "REGISTRY", "ModelSpec", "UNAVAILABLE", "resolve_variant",
    "Availability", "Segmenter", "Detector", "Trainer", "WeightStore",
    "Detection", "ValidationScores",
    "FileWeightStore", "RepositoryPath",
    "TotalSegmentatorSegmenter", "MedSAM2", "YoloTrainer", "YoloDetector",
]
