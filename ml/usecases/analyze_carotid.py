"""Analyser les deux carotides d'une série et en tirer une conduite à tenir.

Les erreurs sont des exceptions métier, que l'adaptateur HTTP traduit en codes de statut.
Les trois dépendances sont injectées au constructeur, ce qui rend le cas d'usage
exerçable sans disque, sans réseau et sans modèle.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

from domain import decision, stenosis
from measurement.ports import DiameterMeasurer, OutputRequest, Side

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
    # Absent des sondes de contrôle, et c'est voulu : sans patient, il n'y a pas de
    # hiérarchie où déposer un lot, et une analyse d'essai n'a rien à laisser derrière
    # elle. La mesure, elle, se fait quand même.
    patient_id: str | None = None
    patient_display_name: str = ""


@dataclasses.dataclass(frozen=True)
class CarotidAnalysis:
    analysis_id: str
    model_requested: str
    model_used: str
    warnings: list[str]
    right: stenosis.StenosisAssessment | None
    left: stenosis.StenosisAssessment | None
    recommendation: decision.Recommendation


class AnalyzeCarotid:
    """Cas d'usage : mesurer, grader, recommander."""

    def __init__(
        self,
        measurer: DiameterMeasurer,
        resolve_model: Callable[[str], tuple[str, list[str]]],
        series_exists: Callable[[str], bool],
        outputs_root: str = "/data/outputs",
    ) -> None:
        self.measurer = measurer
        self.resolve_model = resolve_model
        self.series_exists = series_exists
        self.outputs_root = outputs_root

    def output_request(self, command: AnalysisCommand) -> OutputRequest | None:
        """Où déposer le lot, ou rien du tout si l'analyse n'a pas de patient."""
        if not command.patient_id:
            return None
        return OutputRequest(analysis_id=command.analysis_id,
                             patient_id=command.patient_id,
                             dest_root=self.outputs_root,
                             display_name=command.patient_display_name)

    def __call__(self, command: AnalysisCommand) -> CarotidAnalysis:
        model_used, warnings = self.resolve_model(command.model_variant)

        if not self.series_exists(command.dicom_path):
            raise SeriesUnavailable(
                f"Série DICOM introuvable ou non lisible: {command.dicom_path}")

        graded: dict[Side, stenosis.StenosisAssessment | None] = {}
        try:
            # UN seul appel pour les deux côtés : mesurer côté par côté rechargeait la série
            # et refaisait le recadrage, ce qui doublait la trace mémoire — assez pour faire
            # tuer le worker sur une série du corpus.
            measured = self.measurer.measure_sides(command.dicom_path, model_used,
                                                   self.output_request(command))
            warnings = warnings + measured.warnings
            for side in SIDES:
                if measured.sides[side] is None:
                    graded[side] = None
                else:
                    graded[side] = stenosis.assess(*measured.sides[side])
        except ValueError as exc:
            raise MeasurementRefused(str(exc)) from exc

        if graded.get("right") is None and graded.get("left") is None:
            raise MeasurementRefused("Les deux carotides sont non mesurables sur cette série.")

        # La recommandation se base sur le/les côté(s) mesurable(s).
        # Un côté None est remplacé par 0 % : il n'influe pas sur le pire côté détecté.
        r_pct = graded["right"].nascet_percent if graded.get("right") else 0.0
        l_pct = graded["left"].nascet_percent if graded.get("left") else 0.0

        return CarotidAnalysis(
            analysis_id=command.analysis_id,
            model_requested=command.model_variant,
            model_used=model_used,
            warnings=warnings,
            right=graded.get("right"),
            left=graded.get("left"),
            recommendation=decision.recommend(r_pct, l_pct),
        )
