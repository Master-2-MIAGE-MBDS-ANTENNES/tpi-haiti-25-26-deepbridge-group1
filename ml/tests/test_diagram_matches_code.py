"""Le diagramme de séquence du worker décrit-il encore le code ?

Un schéma périmé est pire qu'un schéma absent : on le croit. Celui-ci a déjà dérivé une
fois — il montrait l'adaptateur de mesure appelant `totalseg` en direct, alors que la
segmentation passe désormais par le port `Segmenter` de `ml/models/`.

Ce test ne vérifie pas la mise en page : il vérifie que **les symboles nommés dans les
flèches du diagramme existent encore dans le code**. C'est ce qu'un renommage casse.
"""

import pathlib
import re

import pytest

DIAGRAM = pathlib.Path(__file__).resolve().parents[2] / "docs" / "diagrammes" / "worker-serie-dicom.puml"
ML = pathlib.Path(__file__).resolve().parents[1]

# Symboles que le diagramme nomme dans ses flèches, et où ils doivent exister.
EXPECTED: dict[str, str] = {
    "AnalysisCommand": "usecases/analyze_carotid.py",
    "SeriesUnavailable": "usecases/analyze_carotid.py",
    "MeasurementRefused": "usecases/analyze_carotid.py",
    "CarotidAnalysis": "usecases/analyze_carotid.py",
    "load_series": "imaging/dicom_volume.py",
    "air_profile": "imaging/neck_bounds.py",
    "find_neck": "imaging/neck_bounds.py",
    "NeckBounds": "imaging/neck_bounds.py",
    "gap_warnings": "imaging/totalseg.py",
    "diameter_profile": "imaging/carotid_measure.py",
    "pick_diameters": "imaging/carotid_measure.py",
    "assess": "domain/stenosis.py",
    "StenosisAssessment": "domain/stenosis.py",
    "recommend": "domain/decision.py",
    "Recommendation": "domain/decision.py",
    "to_dto": "app/main.py",
}


@pytest.fixture(scope="module")
def diagram() -> str:
    if not DIAGRAM.exists():
        pytest.skip(f"diagramme absent : {DIAGRAM}")
    return DIAGRAM.read_text(encoding="utf-8")


@pytest.mark.parametrize("symbol,where", sorted(EXPECTED.items()))
def test_symbol_named_in_the_diagram_still_exists(diagram, symbol, where):
    """Chaque symbole du diagramme est bien défini là où le diagramme le situe."""
    assert symbol in diagram, f"{symbol} n'apparaît plus dans le diagramme"
    source = (ML / where).read_text(encoding="utf-8")
    assert re.search(rf"^(def|class) {re.escape(symbol)}\b", source, re.M), \
        f"{symbol} n'est plus défini dans ml/{where}"


def test_the_diagram_routes_segmentation_through_the_models_layer(diagram):
    """La dérive déjà constatée une fois : l'adaptateur appelant `totalseg` en direct."""
    assert "models" in diagram, "la couche `models` a disparu du diagramme"
    assert "Adapter -> Model" in diagram, \
        "le diagramme court-circuite `ml/models` : la segmentation passe par le port Segmenter"
    adapter = (ML / "measurement" / "totalseg_adapter.py").read_text(encoding="utf-8")
    assert "self.segmenter.segment(" in adapter, \
        "l'adaptateur n'utilise plus le port — le diagramme ne décrit plus le code"
