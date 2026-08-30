"""Worker ML : contrat des modèles, disponibilité de MedSAM2, formules et seuils.

`carotid_measure` et `app.main` implémentaient CHACUN le NASCET et l'ECST ; les deux
confrontations qui suivaient sont devenues des identités depuis que les formules vivent
dans `ml/domain/`. Elles restent utiles comme garde-fou d'aliasing — si quelqu'un
réintroduit une copie locale, elles échouent — mais ce que ce fichier vérifie vraiment
désormais, ce sont les FRONTIÈRES des seuils, aux valeurs où la gradation bascule.
"""

import pytest

import main as worker
from domain import decision, stenosis
from imaging import carotid_measure as cm


class TestResolveModel:
    def test_base_model_warns_about_nothing(self):
        model, warnings_list = worker.resolve_model("base")
        assert model == "base"
        assert warnings_list == []

    def test_missing_finetune_falls_back_and_says_so(self):
        """Le repli silencieux afficherait deux colonnes identiques dans la vue comparée,
        sans que rien n'explique pourquoi. L'avertissement est la fonctionnalité."""
        model, warnings_list = worker.resolve_model("finetuned")
        assert model == "base"
        assert warnings_list, "repli silencieux : la comparaison deviendrait trompeuse"

    def test_unknown_variant_also_falls_back_and_says_so(self):
        """`AnalyzeRequest.model_variant` est un `Literal` : pydantic rejette déjà une
        variante inconnue à l'entrée de l'API. `resolve_model` est la seconde barrière,
        et elle applique la même règle que le reste du worker — replier, jamais en
        silence."""
        model, warnings_list = worker.resolve_model("inexistant")
        assert model == "base"
        assert any("inexistant" in a for a in warnings_list)


class TestMedSam2:
    def test_unavailable_without_weights_and_reason_names_them(self, monkeypatch):
        """« Indisponible » sans motif enverrait chercher. L'écran affiche cette phrase
        telle quelle, c'est elle qui doit désigner le fichier manquant."""
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", "/chemin/qui/nexiste/pas.pt")
        pret, reason = worker.medsam2_pret()
        assert not pret
        assert "/chemin/qui/nexiste/pas.pt" in reason


class TestFormules:
    def test_error_when_reference_is_zero(self):
        """Le worker refuse une division par zéro ; il ne rend pas un infini."""
        with pytest.raises(ValueError):
            worker.nascet_percent(2.0, 0.0)
        with pytest.raises(ValueError):
            worker.ecst_percent(2.0, 0.0)

    @pytest.mark.parametrize("d_stenosis,d_ref", [
        (2.0, 5.0), (0.6, 5.2), (3.9, 5.1), (4.9, 5.0),
    ])
    def test_worker_and_tools_compute_the_same(self, d_stenosis, d_ref):
        assert worker.nascet_percent(d_stenosis, d_ref) == pytest.approx(cm.nascet(d_stenosis, d_ref))
        assert worker.ecst_percent(d_stenosis, d_ref) == pytest.approx(cm.ecst(d_stenosis, d_ref))

    @pytest.mark.parametrize("pct", [0, 49.9, 50, 69.9, 70, 95])
    def test_both_gradings_agree(self, pct):
        """Garde-fou d'aliasing : une copie locale réintroduite ferait échouer ceci."""
        assert worker.severity_from_nascet(pct) == cm.severity(pct)

    @pytest.mark.parametrize("pct,expected", [
        (0, "mild"), (49.9, "mild"), (50, "moderate"),
        (69.9, "moderate"), (70, "severe"), (95, "severe"),
    ])
    def test_grading_boundaries(self, pct, expected):
        """Les seuils sont inclusifs vers le haut : 50 est déjà modéré, 70 déjà sévère.
        C'est ce que la gradation clinique décide, et personne ne le relit jamais."""
        assert stenosis.severity(pct) == expected

    def test_the_surgical_threshold_is_the_domain_one(self):
        """Le worker ne détient plus de seuil : il n'y en a qu'un, dans `domain`."""
        assert decision.surgery_indicated(decision.SURGERY_PERCENT)
        assert not decision.surgery_indicated(decision.SURGERY_PERCENT - 0.1)
