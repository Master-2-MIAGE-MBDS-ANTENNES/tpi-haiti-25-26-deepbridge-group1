"""Les ports d'un modèle : segmenter, détecter, entraîner, obtenir ses poids.

Quatre ports séparés plutôt qu'une interface unique, parce qu'aucun modèle du projet ne
sait tout faire : MedSAM2 ne s'entraîne pas ici, YOLO ne segmente pas de volume,
TotalSegmentator ne détecte pas d'instances. Une interface unique obligerait chacun à
déclarer des méthodes qu'il ne peut pas honorer.

Ce sont des `Protocol` : aucun adaptateur n'hérite, il suffit d'exposer les membres.
"""

from __future__ import annotations

import dataclasses
import pathlib
from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Availability(Protocol):
    """Le minimum commun : savoir dire si l'on est utilisable, et pourquoi pas."""

    name: str

    def available(self) -> tuple[bool, str]:
        """(utilisable, motif). Le motif nomme ce qui manque, il ne dit jamais juste non."""
        ...


@runtime_checkable
class Segmenter(Availability, Protocol):
    """Produit des masques à partir d'un volume. Ne mesure rien."""

    def segment(self, volume: Any, spacing: Any, z0: float,
                cache_dir: pathlib.Path, **options: Any) -> Any:
        """Rend un objet portant au moins `sides: dict[str, ndarray]` et `warnings`.

        `volume` est un tableau (z, y, x) ou un appelable sans argument qui le construit.
        La seconde forme laisse l'implémentation libérer le tableau quand elle n'en a plus
        besoin, ce qu'une référence tenue par l'appelant interdirait.
        """
        ...


@dataclasses.dataclass(frozen=True)
class Detection:
    """Une instance détectée sur une coupe, sans sa boîte.

    Ce qu'on demande ici à un détecteur, c'est de nommer — « laquelle de ces deux branches
    est l'interne ». Les coordonnées n'ont pas la résolution du millimètre et ne servent à
    aucune mesure ; les exposer inviterait à s'en servir.
    """

    label: str
    confidence: float


@dataclasses.dataclass(frozen=True)
class ValidationScores:
    """Scores d'un détecteur sur un jeu de validation.

    `per_class` vaut `None` pour une classe absente du jeu — ce n'est pas un zéro. Les
    classes `ECA_*` n'ont aucune boîte à valider (notebook 07), et un zéro laisserait
    croire à un échec du modèle.
    """

    map50: float
    map50_95: float
    per_class: dict[str, float | None]


@runtime_checkable
class Detector(Availability, Protocol):
    """Détecte et nomme des instances sur des coupes. Ne segmente pas, ne mesure pas."""

    def predict(self, images: Sequence[pathlib.Path | str],
                conf: float | None = None) -> list[list[Detection]]:
        """Une liste de détections PAR image, dans l'ordre des images reçues."""
        ...

    def validate(self, dataset: pathlib.Path, output: pathlib.Path,
                 run: str = "val", device: str = "cpu") -> ValidationScores:
        ...


@runtime_checkable
class Trainer(Availability, Protocol):
    """Entraîne ou affine un modèle et rend le chemin des poids produits."""

    def train(self, dataset: pathlib.Path, output: pathlib.Path,
              **options: Any) -> pathlib.Path:
        ...


@runtime_checkable
class WeightStore(Protocol):
    """Obtient et localise les poids. Ne sait rien de ce qu'ils contiennent."""

    def path_for(self, name: str) -> pathlib.Path: ...

    def present(self, name: str) -> bool: ...

    def fetch(self, name: str, force: bool = False) -> pathlib.Path: ...
