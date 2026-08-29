"""La couche modèles : le registre tient ses promesses, les ports séparent bien.

Ces tests portent sur des **règles de conception**, pas sur des valeurs. Ils échouent si
quelqu'un ajoute un modèle sans le documenter, ou fait implémenter à un modèle un port
qu'il ne peut pas honorer.
"""

import dataclasses
import pathlib

import pytest

from models import MedSAM2, TotalSegmentatorSegmenter, YoloDetector, YoloTrainer
from models import registry as reg
from models.ports import Availability, Detector, Segmenter, Trainer, ValidationScores
from models.store import FileWeightStore, RepositoryPath


class TestRegistry:
    @pytest.mark.parametrize("name", sorted(reg.REGISTRY))
    def test_every_model_says_who_reads_it_and_what_it_cannot_do(self, name):
        """Sans « consommé par », on ne sait pas ce qu'on casse en retirant un modèle ;
        sans « note », on ne sait pas ce qu'il ne fait pas."""
        spec = reg.REGISTRY[name]
        assert spec.consumer.strip(), f"{name} : consommateur non renseigné"
        assert spec.note.strip(), f"{name} : note non renseignée"
        assert spec.role.strip(), f"{name} : rôle non renseigné"

    @pytest.mark.parametrize("name", sorted(reg.downloadable()))
    def test_a_downloadable_model_names_its_file_licence_and_size(self, name):
        spec = reg.REGISTRY[name]
        assert spec.filename, f"{name} : téléchargeable sans nom de fichier"
        assert spec.download.size > 0
        assert spec.download.license.strip()
        assert spec.download.url.startswith("https://")

    def test_variants_are_unique(self):
        """Deux modèles portant la même variante rendraient `resolve_variant` arbitraire."""
        variants = [s.variant for s in reg.REGISTRY.values() if s.variant]
        assert len(variants) == len(set(variants))

    def test_unknown_variant_falls_back_and_says_so(self):
        used, warnings = reg.resolve_variant("inexistant")
        assert used == "base"
        assert any("inexistant" in w for w in warnings)

    def test_missing_weights_fall_back_and_say_so(self):
        """`finetuned` n'existe pas sur disque : le repli doit être annoncé."""
        used, warnings = reg.resolve_variant("finetuned")
        assert used == "base"
        assert warnings, "repli silencieux : la comparaison deviendrait trompeuse"


class TestPortSeparation:
    """Un modèle implémente les ports qu'il tient, et pas les autres (ISP)."""

    def test_totalsegmentator_segments_but_does_not_train(self):
        model = TotalSegmentatorSegmenter()
        assert isinstance(model, Segmenter)
        assert not isinstance(model, Trainer)

    def test_yolo_trains_but_does_not_segment(self):
        """Une boîte englobante n'est pas un masque : YOLO individue, il ne segmente pas."""
        model = YoloTrainer(pathlib.Path("/inexistant/yolo11n.pt"))
        assert isinstance(model, Trainer)
        assert not isinstance(model, Segmenter)

    def test_yolo_detector_detects_but_neither_trains_nor_segments(self):
        model = YoloDetector(pathlib.Path("/inexistant/best.pt"))
        assert isinstance(model, Detector)
        assert not isinstance(model, Trainer)
        assert not isinstance(model, Segmenter)

    def test_medsam2_neither_segments_a_volume_nor_trains(self):
        """MedSAM2 travaille coupe par coupe : prétendre rendre un volume serait faux."""
        model = MedSAM2("/inexistant/medsam2.pt")
        assert isinstance(model, Availability)
        assert not isinstance(model, Segmenter)
        assert not isinstance(model, Trainer)

    @pytest.mark.parametrize("model", [
        TotalSegmentatorSegmenter(),
        MedSAM2("/inexistant/medsam2.pt"),
        YoloTrainer(pathlib.Path("/inexistant/yolo11n.pt")),
        YoloDetector(pathlib.Path("/inexistant/best.pt")),
    ], ids=lambda m: f"{type(m).__name__}")
    def test_unavailability_names_what_is_missing(self, model):
        """« Indisponible » sans motif envoie chercher. Le motif doit désigner la cause."""
        ready, reason = model.available()
        assert reason.strip(), f"{model.name} : motif vide"
        if not ready:
            assert len(reason) > 15, f"{model.name} : motif trop vague — « {reason} »"


class TestWeightStore:
    def test_refuses_a_destination_inside_the_repository(self, tmp_path):
        """156 Mo commités par mégarde ne se retirent pas d'un historique Git."""
        with pytest.raises(RepositoryPath):
            FileWeightStore(tmp_path / "data" / "models", repo=tmp_path)

    def test_accepts_a_destination_outside_the_repository(self, tmp_path):
        store = FileWeightStore(tmp_path / "ailleurs", repo=tmp_path / "depot")
        assert store.path_for("medsam2").name == "medsam2.pt"
        assert not store.present("medsam2")

    def test_refuses_to_fetch_a_model_that_is_not_downloadable(self, tmp_path):
        store = FileWeightStore(tmp_path / "ailleurs", repo=tmp_path / "depot")
        with pytest.raises(ValueError, match="pas téléchargeable"):
            store.fetch("totalseg-finetuned")


class TestValidationScores:
    """`None` signale une classe ABSENTE du jeu, et ce n'est pas un score de zéro.

    C'est le cas des deux classes `ECA_*` : elles n'ont aucune boîte à valider, parce que
    TotalSegmentator — dont le jeu est bootstrappé — n'a pas de classe carotide externe.
    Les afficher à 0,000 laisserait croire à un échec du modèle plutôt qu'à une absence
    d'étiquettes, et c'est tout le propos du notebook 07.
    """

    def test_absent_class_is_none_not_zero(self):
        scores = ValidationScores(map50=0.8, map50_95=0.4,
                                  per_class={"ICA_right": 0.74, "ECA_right": None})
        assert scores.per_class["ECA_right"] is None
        assert scores.per_class["ECA_right"] != 0.0

    def test_scores_are_immutable(self):
        """Un score se rapporte, il ne se retouche pas après coup."""
        scores = ValidationScores(map50=0.8, map50_95=0.4, per_class={})
        with pytest.raises(dataclasses.FrozenInstanceError):
            scores.map50 = 0.99
