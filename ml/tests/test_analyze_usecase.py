"""Le cas d'usage `AnalyzeCarotid`, exercé sans disque, sans modèle et sans HTTP.

Ce fichier n'était pas écrivable avant l'extraction : la mesure était une fonction en dur
appelée depuis un gestionnaire de route, et vérifier l'enchaînement demandait un serveur,
une série DICOM et TotalSegmentator. Les trois dépendances étant désormais injectées,
elles se remplacent par quelques lignes — et aucune classe ci-dessous n'hérite de quoi que
ce soit : le `Protocol` suffit.
"""

import pytest

from domain import decision
from measurement.ports import SidesMeasurement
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
        self.outputs = None

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        return self.right if side == "right" else self.left

    # Le cas d'usage n'appelle QUE cette méthode : mesurer les deux côtés en une passe
    # évite de recharger la série deux fois (7,65 Go contre 4,96 sur le corpus).
    def measure_sides(self, dicom_path, variant="base", outputs=None):
        self.outputs = outputs          # retenu pour vérifier ce que le cas d'usage demande
        return SidesMeasurement(sides={"right": self.right, "left": self.left},
                                warnings=["lot écrit"] if outputs else [])


class RefusingMeasurer:
    name = "test-refus"

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        raise ValueError("côté non mesurable : masque interrompu")

    def measure_sides(self, dicom_path, variant="base", outputs=None):
        raise ValueError("côté non mesurable : masque interrompu")


class OneSideNullMeasurer:
    """Simule l'adaptateur qui retourne None pour un côté (NASCET négatif intercepté)."""

    name = "test-un-cote"

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        return (2.0, 5.0, 6.0)

    def measure_sides(self, dicom_path, variant="base", outputs=None):
        return SidesMeasurement(
            sides={"right": None, "left": (4.5, 5.0, 6.0)},
            warnings=["Côté droit non mesurable : D_sténose ≥ D_distal"])


class BothSidesNullMeasurer:
    name = "test-rien"

    def available(self):
        return True, "test"

    def measure(self, dicom_path, side, variant="base"):
        return (2.0, 5.0, 6.0)

    def measure_sides(self, dicom_path, variant="base", outputs=None):
        return SidesMeasurement(sides={"right": None, "left": None},
                                warnings=["aucun côté mesurable"])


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


class TestOutputRequest:
    """Ce que le cas d'usage demande au mesureur d'écrire, et où.

    La hiérarchie `{racine}/{patient_id}/analyses/{analysis_id}` n'est pas décorative :
    c'est celle que lit `AnalysisOutputEndpoints.OutputDirectory` côté .NET. Si les deux
    côtés cessent de la composer pareil, l'API sert un dossier vide sans que rien
    n'échoue — d'où ce test plutôt qu'un commentaire.
    """

    def test_no_patient_means_no_bundle(self):
        """Les sondes du contrôle d'intégration n'ont pas de patient : elles mesurent
        sans rien déposer, au lieu d'être refusées ou de créer un dossier orphelin."""
        measurer = FixedMeasurer((2.0, 5.0, 6.0), (2.0, 5.0, 6.0))
        _use_case(measurer)(AnalysisCommand(analysis_id="sonde", dicom_path="/x"))
        assert measurer.outputs is None

    def test_destination_matches_the_dotnet_reader(self):
        measurer = FixedMeasurer((2.0, 5.0, 6.0), (2.0, 5.0, 6.0))
        use_case = AnalyzeCarotid(measurer=measurer,
                                  resolve_model=lambda v: ("base", []),
                                  series_exists=lambda p: True,
                                  outputs_root="/data/outputs")
        use_case(AnalysisCommand(analysis_id="a-9", dicom_path="/x",
                                 patient_id="p-3", patient_display_name="Patient 3"))
        assert measurer.outputs is not None
        assert measurer.outputs.destination == "/data/outputs/p-3/analyses"
        assert measurer.outputs.analysis_id == "a-9"
        assert measurer.outputs.display_name == "Patient 3"

    def test_bundle_warnings_reach_the_response(self):
        """Un lot non écrit doit se voir : sans cela, l'analyse a l'air réussie."""
        measurer = FixedMeasurer((2.0, 5.0, 6.0), (2.0, 5.0, 6.0))
        result = _use_case(measurer)(AnalysisCommand(
            analysis_id="a-1", dicom_path="/x", patient_id="p-1"))
        assert "lot écrit" in result.warnings


class TestOneSideNull:
    """Un côté non mesurable ne doit pas faire échouer toute l'analyse."""

    def test_partial_measurement_completes(self):
        result = _use_case(OneSideNullMeasurer())(COMMAND)
        assert result.right is None
        assert result.left is not None
        assert result.left.nascet_percent == 10
        assert result.recommendation.side == "left"

    def test_partial_warning_is_propagated(self):
        result = _use_case(OneSideNullMeasurer())(COMMAND)
        assert any("droit" in w for w in result.warnings)

    def test_both_null_raises_measurement_refused(self):
        with pytest.raises(MeasurementRefused):
            _use_case(BothSidesNullMeasurer())(COMMAND)


class TestSegmentationWarningsReachTheResponse:
    """Les réserves de la segmentation doivent arriver jusqu'au médecin.

    Elles mouraient dans le journal. Une tâche d'inférence tuée par manque de mémoire
    laissait les carotides INTERNES sans masque ; la chaîne émettait « le NASCET se mesure
    sur l'interne », et la réponse n'en portait aucune trace. Le chiffre arrivait donc
    comme une mesure ordinaire.
    """

    def test_warnings_are_not_swallowed(self):
        reserve = "Carotides INTERNES absentes : seule la primitive est segmentée."

        class MesureAvecReserve(FixedMeasurer):
            def measure_sides(self, dicom_path, variant="base", outputs=None):
                return SidesMeasurement(sides={"right": self.right, "left": self.left},
                                        warnings=[reserve])

        mesureur = MesureAvecReserve((2.0, 5.0, 6.0), (2.0, 5.0, 6.0))
        resultat = _use_case(mesureur)(COMMAND)
        assert reserve in resultat.warnings, "une réserve de segmentation a été avalée"
