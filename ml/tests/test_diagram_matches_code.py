"""Les diagrammes de séquence décrivent-ils encore le code ?

Un schéma périmé est pire qu'un schéma absent : on le croit. Celui du worker a déjà dérivé
une fois — il montrait l'adaptateur de mesure appelant `totalseg` en direct, alors que la
segmentation passe désormais par le port `Segmenter` de `ml/models/`. Celui de la révision
a dérivé dans l'autre sens : il annonçait en rouge un défaut que le code avait corrigé.

Ce test ne vérifie pas la mise en page : il vérifie que **les symboles nommés dans les
flèches des diagrammes existent encore dans le code**. C'est ce qu'un renommage casse.
Il ne rejoue pas le scénario pas à pas ; l'audit manuel vit dans
`docs/todo-diagrammes-sequence.md`.
"""

import pathlib
import re

import pytest

DIAGRAMMES = pathlib.Path(__file__).resolve().parents[2] / "docs" / "diagrammes"
ML = pathlib.Path(__file__).resolve().parents[1]

WORKER = "worker-serie-dicom.puml"
REVISION = "revision-masque-navigateur.puml"

# Symboles que chaque diagramme nomme dans ses flèches, et où ils doivent exister sous ml/.
EXPECTED: dict[str, dict[str, str]] = {
    WORKER: {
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
    },
    REVISION: {
        "load_series": "imaging/dicom_volume.py",
        "find_neck": "imaging/neck_bounds.py",
        "crop_indices": "imaging/neck_bounds.py",
        "masks_from_seg": "imaging/seg_revision.py",
        "diameter_profile": "imaging/carotid_measure.py",
        "pick_diameters": "imaging/carotid_measure.py",
        "assess": "domain/stenosis.py",
    },
}

# Les symboles nommés dans une note, non dans une flèche, sont cherchés dans tout le texte.
CAS = sorted(
    (diagramme, symbole, ou)
    for diagramme, attendus in EXPECTED.items()
    for symbole, ou in attendus.items()
)


def lire(nom: str) -> str:
    chemin = DIAGRAMMES / nom
    if not chemin.exists():
        pytest.skip(f"diagramme absent : {chemin}")
    return chemin.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def diagram() -> str:
    """Le diagramme du worker, pour les vérifications qui ne valent que pour lui."""
    return lire(WORKER)


@pytest.mark.parametrize("diagram_name,symbol,where", CAS)
def test_symbol_named_in_the_diagram_still_exists(diagram_name, symbol, where):
    """Chaque symbole d'un diagramme est bien défini là où le diagramme le situe."""
    texte = lire(diagram_name)
    assert symbol in texte, f"{symbol} n'apparaît plus dans {diagram_name}"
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
