"""Le cas d'usage `AnalyzeCarotid`, exercé sans disque, sans modèle et sans HTTP.

Ce fichier n'était pas écrivable avant l'extraction : la mesure était une fonction en dur
appelée depuis un gestionnaire de route, et vérifier l'enchaînement demandait un serveur,
une série DICOM et TotalSegmentator. Les trois dépendances étant désormais injectées,
elles se remplacent par quelques lignes — et aucune classe ci-dessous n'hérite de quoi que
ce soit : le `Protocol` suffit.
"""

import pytest

from domain import decision
from usecases import (
    AnalysisCommand,
    AnalyzeCarotid,
    MeasurementRefused,
    SeriesUnavailable,
)


class FixedMeasurer:
    """Mesureur de test : des diamètres choisis, pas de DICOM."""

    name = "test"

    def __init__(self, right, left):
        self.right, self.left = right, left

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        return self.right if side == "right" else self.left

    # Le cas d'usage n'appelle QUE cette méthode : mesurer les deux côtés en une passe
    # évite de recharger la série deux fois (7,65 Go contre 4,96 sur le corpus).
    def measure_sides(self, dicom_path, variant="base"):
        return {"right": self.right, "left": self.left}


class RefusingMeasurer:
    name = "test-refus"

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        raise ValueError("côté non mesurable : masque interrompu")

    def measure_sides(self, dicom_path, variant="base"):
        raise ValueError("côté non mesurable : masque interrompu")


def _use_case(measurer, series_exists=lambda p: True):
    return AnalyzeCarotid(measurer=measurer,
                          resolve_model=lambda v: ("base", []),
                          series_exists=series_exists)


COMMAND = AnalysisCommand(analysis_id="a-1", dicom_path="/data/dataset/x")


class TestAnalyzeCarotid:
    def test_grades_both_sides_and_recommends(self):
        # droite 1/5 -> NASCET 80 % (sévère) ; gauche 4.5/5 -> 10 % (léger)
        result = _use_case(FixedMeasurer((1.0, 5.0, 6.0), (4.5, 5.0, 6.0)))(COMMAND)
        assert result.right.nascet_percent == 80
        assert result.right.severity == "severe"
        assert result.left.severity == "mild"
        assert result.recommendation.action == "surgery"
        assert result.recommendation.side == "right"

    def test_monitoring_below_the_surgical_threshold(self):
        """Sous le seuil des deux côtés, pas d'indication chirurgicale."""
        result = _use_case(FixedMeasurer((4.5, 5.0, 6.0), (4.6, 5.0, 6.0)))(COMMAND)
        assert result.recommendation.nascet_percent < decision.SURGERY_PERCENT
        assert result.recommendation.action == "monitoring"

    def test_missing_series_is_refused_not_measured(self):
        """Le cas d'usage refuse avant de mesurer : pas de chiffre sur une série absente."""
        with pytest.raises(SeriesUnavailable) as exc:
            _use_case(FixedMeasurer((2.0, 5.0, 6.0), (2.0, 5.0, 6.0)),
                      series_exists=lambda p: False)(COMMAND)
        assert "/data/dataset/x" in str(exc.value)

    def test_unmeasurable_side_is_refused_with_its_reason(self):
        """Servir un NASCET issu d'un trou de masque serait pire qu'un refus."""
        with pytest.raises(MeasurementRefused) as exc:
            _use_case(RefusingMeasurer())(COMMAND)
        assert "masque interrompu" in str(exc.value)

    def test_knows_nothing_about_http_or_disk(self):
        """Aucune dépendance réelle n'a été touchée : ni fichier, ni réseau, ni modèle."""
        result = _use_case(FixedMeasurer((2.0, 5.0, 6.0), (2.0, 5.0, 6.0)))(COMMAND)
        assert result.analysis_id == "a-1"
        assert result.model_used == "base"
