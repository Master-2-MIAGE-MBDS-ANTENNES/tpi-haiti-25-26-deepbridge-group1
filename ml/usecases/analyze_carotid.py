"""Analyser les deux carotides d'une série et en tirer une conduite à tenir.

Les erreurs sont des exceptions métier, que l'adaptateur HTTP traduit en codes de statut.
Les trois dépendances sont injectées au constructeur, ce qui rend le cas d'usage
exerçable sans disque, sans réseau et sans modèle.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

from domain import decision, stenosis
from measurement.ports import DiameterMeasurer, Side

SIDES: tuple[Side, Side] = ("right", "left")


class SeriesUnavailable(Exception):
    """La série DICOM demandée n'est pas lisible là où le worker regarde."""


class MeasurementRefused(Exception):
    """La série est là, mais la mesure n'est pas recevable. Refuser plutôt qu'inventer."""


@dataclasses.dataclass(frozen=True)
class AnalysisCommand:
    analysis_id: str
    dicom_path: str
    model_variant: str = "base"


@dataclasses.dataclass(frozen=True)
class CarotidAnalysis:
    analysis_id: str
    model_requested: str
    model_used: str
    warnings: list[str]
    right: stenosis.StenosisAssessment
    left: stenosis.StenosisAssessment
    recommendation: decision.Recommendation


class AnalyzeCarotid:
    """Cas d'usage : mesurer, grader, recommander."""

    def __init__(
        self,
        measurer: DiameterMeasurer,
        resolve_model: Callable[[str], tuple[str, list[str]]],
        series_exists: Callable[[str], bool],
    ) -> None:
        self.measurer = measurer
        self.resolve_model = resolve_model
        self.series_exists = series_exists

    def __call__(self, command: AnalysisCommand) -> CarotidAnalysis:
        model_used, warnings = self.resolve_model(command.model_variant)

        if not self.series_exists(command.dicom_path):
            raise SeriesUnavailable(
                f"Série DICOM introuvable ou non lisible: {command.dicom_path}")

        graded: dict[Side, stenosis.StenosisAssessment] = {}
        try:
            # UN seul appel pour les deux côtés : mesurer côté par côté rechargeait la série
            # et refaisait le recadrage, ce qui doublait la trace mémoire — assez pour faire
            # tuer le worker sur une série du corpus.
            diameters = self.measurer.measure_sides(command.dicom_path, model_used)
            for side in SIDES:
                graded[side] = stenosis.assess(*diameters[side])
        except ValueError as exc:
            # Un diamètre de référence nul et un côté non mesurable lèvent tous deux
            # `ValueError`, l'un depuis le domaine, l'autre depuis l'adaptateur. On les
            # requalifie ici pour que l'appelant n'ait pas à distinguer les deux origines.
            raise MeasurementRefused(str(exc)) from exc

        return CarotidAnalysis(
            analysis_id=command.analysis_id,
            model_requested=command.model_variant,
            model_used=model_used,
            warnings=warnings,
            right=graded["right"],
            left=graded["left"],
            recommendation=decision.recommend(graded["right"].nascet_percent,
                                              graded["left"].nascet_percent),
        )
