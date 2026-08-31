"""Worker ML : contrat des modèles, disponibilité de MedSAM2, formules et seuils.

`carotid_measure` et `app.main` implémentaient CHACUN le NASCET et l'ECST ; les deux
confrontations qui suivaient sont devenues des identités depuis que les formules vivent
dans `ml/domain/`. Elles restent utiles comme garde-fou d'aliasing — si quelqu'un
réintroduit une copie locale, elles échouent — mais ce que ce fichier vérifie vraiment
désormais, ce sont les FRONTIÈRES des seuils, aux valeurs où la gradation bascule.
"""

import numpy as np
import pytest
from fastapi.testclient import TestClient

import main as worker
from domain import decision, stenosis
from imaging import carotid_measure as cm, slice_prompt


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
    """Disponibilité et invite.

    Ces tests ne dépendent PAS de la présence réelle du paquet `sam2` : ils forcent la
    réponse de `predictor_ready`. Sans cela ils diraient une chose sur le poste de
    développement et une autre dans le conteneur, ce qui est la définition d'un test
    inutile.
    """

    def test_unavailable_without_weights_and_reason_names_them(self, monkeypatch):
        """« Indisponible » sans motif enverrait chercher. L'écran affiche cette phrase
        telle quelle, c'est elle qui doit désigner le fichier manquant."""
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", "/chemin/qui/nexiste/pas.pt")
        pret, reason = worker.medsam2_pret()
        assert not pret
        assert "/chemin/qui/nexiste/pas.pt" in reason

    def test_weights_alone_do_not_make_it_available(self, tmp_path, monkeypatch):
        """Les poids seuls ne suffisent PAS : il faut aussi le code d'inférence.

        Sans ce second contrôle, un fichier posé sous /data/models faisait passer l'étape 2
        du viewer au vert pendant que chaque clic retombait sur un 501. Le motif doit
        nommer ce qui manque VRAIMENT — le paquet — sans quoi on part chercher du côté des
        poids, qui eux sont bien là.
        """
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready",
                            lambda: (False, "paquet `sam2` absent de l'environnement"))

        pret, reason = worker.medsam2_pret()

        assert not pret
        assert "sam2" in reason

    def test_available_when_weights_and_predictor_are_both_there(self, tmp_path, monkeypatch):
        """Les deux réunis : disponible. C'est le seul cas où l'étape 2 passe au vert."""
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready", lambda: (True, "branché"))

        pret, _ = worker.medsam2_pret()

        assert pret

    def test_prompt_route_refuses_with_the_same_reason(self, tmp_path, monkeypatch):
        """La route dit la MÊME chose que l'état affiché — 501, et le motif du contrôle.

        Deux messages divergents enverraient le médecin chercher deux causes pour un
        seul défaut. 501 et non 500 : ce n'est pas une panne, c'est une fonction non
        installée.
        """
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready",
                            lambda: (False, "paquet `sam2` absent de l'environnement"))

        client = TestClient(worker.app)
        reponse = client.post("/segment/prompt", json={
            "series_path": "/data/dataset/peu-importe",
            "sop_instance_uid": "1.2.3.4",
            "points": [{"x": 256, "y": 256, "positive": True}],
        })

        assert reponse.status_code == 501
        assert "sam2" in reponse.json()["detail"]

    def test_missing_slice_is_404_not_500(self, tmp_path, monkeypatch):
        """Coupe introuvable, modèle absent, invite vide : trois causes, trois codes.

        Les confondre empêcherait le frontend de dire au médecin laquelle le concerne.
        """
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready", lambda: (True, "branché"))

        client = TestClient(worker.app)
        reponse = client.post("/segment/prompt", json={
            "series_path": str(tmp_path / "serie-qui-nexiste-pas"),
            "sop_instance_uid": "1.2.3.4",
            "points": [{"x": 256, "y": 256, "positive": True}],
        })

        assert reponse.status_code == 404


class TestEncodageRLE:
    """Le contrat : longueurs alternées, EN COMMENÇANT PAR LE FOND.

    Un décodeur qui suppose l'inverse rend le masque en négatif — sans lever d'erreur, et
    de façon à peine visible sur une structure de 3 mm. L'aller-retour se teste donc ici,
    et le décodeur du navigateur suit la même convention.
    """

    @pytest.mark.parametrize("masque", [
        np.zeros((4, 4), bool),
        np.ones((4, 4), bool),
        np.array([[1, 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], bool),
        np.array([[0, 1, 1, 0], [0, 0, 1, 0], [0, 0, 0, 0], [0, 0, 0, 0]], bool),
        np.random.default_rng(0).random((32, 32)) > 0.7,
    ], ids=["vide", "plein", "commence-plein", "commence-vide", "aléatoire"])
    def test_round_trip(self, masque):
        rle = slice_prompt.encode_rle(masque)
        assert sum(rle) == masque.size, "les longueurs doivent couvrir toute l'image"
        assert np.array_equal(slice_prompt.decode_rle(rle, *masque.shape), masque)

    def test_starts_with_background_even_when_mask_starts_full(self):
        """Masque plein dès le premier pixel : la première longueur vaut 0, pas 16."""
        rle = slice_prompt.encode_rle(np.ones((4, 4), bool))
        assert rle[0] == 0

    def test_window_matches_the_viewer_preset(self):
        """Le fenêtrage du worker est celui de l'écran — ww 800, wc 300.

        Un fenêtrage différent ferait segmenter une AUTRE image que celle sur laquelle le
        médecin a cliqué.
        """
        assert (slice_prompt.WINDOW_WIDTH, slice_prompt.WINDOW_CENTER) == (800.0, 300.0)
        hu = np.array([[-1000.0, 300.0, 700.0]], dtype=np.float32)
        assert slice_prompt.to_8bit(hu).tolist() == [[0, 127, 255]]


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
