"""Worker ML : contrat des modèles, disponibilité de MedSAM2, formules et seuils.

`carotid_measure` et `app.main` implémentaient CHACUN le NASCET et l'ECST ; les deux
confrontations qui suivaient sont devenues des identités depuis que les formules vivent
dans `ml/domain/`. Elles restent utiles comme garde-fou d'aliasing — si quelqu'un
réintroduit une copie locale, elles échouent — mais ce que ce fichier vérifie vraiment
désormais, ce sont les FRONTIÈRES des seuils, aux valeurs où la gradation bascule.
"""

import numpy as np
import pydicom
import pytest
from fastapi.testclient import TestClient

import main as worker
from domain import decision, stenosis
from imaging import carotid_measure as cm
from imaging import slice_prompt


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


class TestTravailLourdConcurrent:
    """Un seul travail lourd à la fois, et le refus DIT lequel occupe la mémoire.

    Les mesures qui motivent ce garde-fou : analyse complète relevée jusqu'à 7,65 Go,
    propagation mesurée à 2,04 Go à son plafond, conteneur plafonné à 8. La somme ne
    passe pas,
    et ce qui serait tué, c'est l'analyse — le livrable clinique — pour un geste de
    confort.
    """

    @staticmethod
    def _medsam2_dispo(tmp_path, monkeypatch):
        """MedSAM2 annoncé prêt, sans poids réels : ces tests s'arrêtent avant l'inférence."""
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready", lambda: (True, "branché"))

    def test_prompt_refused_while_an_analysis_holds_the_memory(self, tmp_path, monkeypatch):
        self._medsam2_dispo(tmp_path, monkeypatch)

        client = TestClient(worker.app)
        with worker.heavy_work("une analyse", wait=True):
            reponse = client.post("/segment/prompt", json={
                "series_path": "/data/dataset/x",
                "sop_instance_uid": "1.2.3.4",
                "points": [{"x": 256, "y": 256, "positive": True}],
            })

        # 409 et non 503 : le service marche, c'est l'état du moment qui s'y oppose.
        assert reponse.status_code == 409
        assert "analyse" in reponse.json()["detail"].lower()

    def test_the_refusal_names_the_holder_and_not_always_an_analysis(
            self, tmp_path, monkeypatch):
        """Le motif doit suivre le détenteur réel.

        Un message figé sur « une analyse est en cours » mentirait dès qu'une propagation
        tient la mémoire, et enverrait chercher la mauvaise cause.
        """
        self._medsam2_dispo(tmp_path, monkeypatch)

        client = TestClient(worker.app)
        with worker.heavy_work("une propagation MedSAM2", wait=True):
            reponse = client.post("/segment/prompt", json={
                "series_path": "/data/dataset/x",
                "sop_instance_uid": "1.2.3.4",
                "points": [{"x": 256, "y": 256, "positive": True}],
            })

        assert reponse.status_code == 409
        assert "propagation" in reponse.json()["detail"].lower()

    def test_propagation_is_refused_too(self, tmp_path, monkeypatch):
        """La propagation est le plus gourmand des trois : elle passe par le même verrou."""
        self._medsam2_dispo(tmp_path, monkeypatch)

        client = TestClient(worker.app)
        with worker.heavy_work("une analyse", wait=True):
            reponse = client.post("/segment/propagate", json={
                "series_path": "/data/dataset/x",
                "sop_instance_uid": "1.2.3.4",
                "points": [{"x": 256, "y": 256, "positive": True}],
            })

        assert reponse.status_code == 409

    def test_the_memory_is_given_back_so_the_next_gesture_passes(self, tmp_path, monkeypatch):
        """Un verrou qui ne se rend pas condamnerait la correction pour la vie du worker."""
        self._medsam2_dispo(tmp_path, monkeypatch)

        with worker.heavy_work("une analyse", wait=True):
            pass
        assert not worker._HEAVY_WORK.locked()

        client = TestClient(worker.app)
        reponse = client.post("/segment/prompt", json={
            "series_path": str(tmp_path / "serie-absente"),
            "sop_instance_uid": "1.2.3.4",
            "points": [{"x": 256, "y": 256, "positive": True}],
        })
        # 404 : la série n'existe pas — mais on est ALLÉ jusque-là, donc plus de 409.
        assert reponse.status_code == 404

    def test_a_failed_gesture_still_gives_the_memory_back(self, tmp_path, monkeypatch):
        """Le chemin d'ERREUR est celui qui oublie de relâcher, et il est le plus fréquent."""
        self._medsam2_dispo(tmp_path, monkeypatch)

        client = TestClient(worker.app)
        assert client.post("/segment/propagate", json={
            "series_path": str(tmp_path / "serie-absente"),
            "sop_instance_uid": "1.2.3.4",
            "points": [{"x": 256, "y": 256, "positive": True}],
        }).status_code == 404
        assert not worker._HEAVY_WORK.locked()


class TestPropagationContrat:
    """Ce que la route promet au navigateur, indépendamment du modèle."""

    @staticmethod
    def _medsam2_dispo(tmp_path, monkeypatch):
        poids = tmp_path / "medsam2.pt"
        poids.write_bytes(b"ce ne sont pas de vrais poids")
        monkeypatch.setattr(worker, "MEDSAM2_WEIGHTS", str(poids))
        monkeypatch.setattr(worker.medsam2(), "predictor_ready", lambda: (True, "branché"))

    def test_a_window_larger_than_the_cap_is_refused(self, tmp_path, monkeypatch):
        """Sans plafond, une invite propagerait sur les 1 230 coupes de la série."""
        self._medsam2_dispo(tmp_path, monkeypatch)

        client = TestClient(worker.app)
        reponse = client.post("/segment/propagate", json={
            "series_path": "/data/dataset/x",
            "sop_instance_uid": "1.2.3.4",
            "points": [{"x": 256, "y": 256, "positive": True}],
            "slice_count": worker.MAX_PROPAGATION_SLICES + 1,
        })
        assert reponse.status_code == 422

    def test_the_cap_covers_the_longest_interruption_measured(self):
        """17 coupes à droite sur le corpus : un plafond en deçà s'arrêterait dans le trou."""
        assert worker.MAX_PROPAGATION_SLICES >= 17

    def test_masks_come_back_keyed_by_uid_and_untouched_slices_are_omitted(
            self, tmp_path, monkeypatch):
        """Chaque masque porte l'UID de SA coupe, et une coupe non atteinte est ABSENTE.

        Le rang obligerait le navigateur à refaire l'arithmétique de la fenêtre ; une
        divergence d'un cran décalerait tous les masques sans lever d'erreur. Et rendre
        une coupe non atteinte comme un masque vide effacerait ce que le médecin y a déjà
        corrigé.
        """
        self._medsam2_dispo(tmp_path, monkeypatch)

        fenetre = [
            slice_prompt.SliceRef(tmp_path / "a.dcm", "1.1", 0.0, 1),
            slice_prompt.SliceRef(tmp_path / "b.dcm", "1.2", 1.0, 2),
            slice_prompt.SliceRef(tmp_path / "c.dcm", "1.3", 2.0, 3),
        ]
        images = [np.zeros((4, 4), dtype=np.uint8) for _ in fenetre]
        monkeypatch.setattr(slice_prompt, "load_slice_window",
                            lambda *a, **k: (fenetre, images, 0))

        plein = np.zeros((4, 4), dtype=bool)
        plein[1, 1] = True
        # La troisième coupe n'est pas atteinte : le modèle rend None.
        monkeypatch.setattr(worker.medsam2(), "propagate_slices",
                            lambda *a, **k: [plein, plein, None])

        client = TestClient(worker.app)
        reponse = client.post("/segment/propagate", json={
            "series_path": "/data/dataset/x",
            "sop_instance_uid": "1.1",
            "segment_index": 2,
            "points": [{"x": 1, "y": 1, "positive": True}],
        })
        assert reponse.status_code == 200
        corps = reponse.json()
        assert corps["segment_index"] == 2
        assert [c["sop_instance_uid"] for c in corps["slices"]] == ["1.1", "1.2"]

        # Aller-retour complet : le RLE rendu redonne bien le masque de départ.
        premiere = corps["slices"][0]
        rendu = slice_prompt.decode_rle(
            premiere["rle"], premiere["rows"], premiere["columns"])
        assert np.array_equal(rendu, plein)

    def test_the_direction_travels_to_the_model(self, tmp_path, monkeypatch):
        """« backward » doit atteindre le modèle : sinon la propagation part du mauvais côté."""
        self._medsam2_dispo(tmp_path, monkeypatch)

        fenetre = [slice_prompt.SliceRef(tmp_path / "a.dcm", "1.1", 0.0, 1)]
        images = [np.zeros((4, 4), dtype=np.uint8)]
        vus: dict = {}

        def espion_fenetre(series_path, uid, slice_count, backward=False):
            vus["fenetre_arriere"] = backward
            return fenetre, images, 0

        monkeypatch.setattr(slice_prompt, "load_slice_window", espion_fenetre)

        def espion_modele(images, prompt_index, points=None, box=None, backward=False):
            vus["modele_arriere"] = backward
            return [np.zeros((4, 4), dtype=bool)]

        monkeypatch.setattr(worker.medsam2(), "propagate_slices", espion_modele)

        client = TestClient(worker.app)
        reponse = client.post("/segment/propagate", json={
            "series_path": "/data/dataset/x",
            "sop_instance_uid": "1.1",
            "points": [{"x": 1, "y": 1, "positive": True}],
            "direction": "backward",
        })
        assert reponse.status_code == 200
        assert vus == {"fenetre_arriere": True, "modele_arriere": True}


class TestOrdreDeLaSerie:
    """La propagation suit l'ordre du VIEWER, pas celui des noms de fichiers.

    C'est cet ordre qui définit « la coupe suivante ». S'il diverge de celui que le
    médecin fait défiler, la propagation part dans l'autre sens ou saute des coupes, et
    rien ne le signale : les masques arrivent, simplement sur les mauvaises coupes.
    """

    @staticmethod
    def _serie(directory, coupes):
        """Écrit des coupes minimales. `coupes` vaut [(nom, uid, z, instance), ...]."""
        for nom, uid, z, instance in coupes:
            ds = pydicom.Dataset()
            ds.SOPInstanceUID = uid
            ds.InstanceNumber = instance
            if z is not None:
                ds.ImagePositionPatient = [0.0, 0.0, z]
            # Des pixels, parce que la fenêtre les LIT : l'index se contente des
            # en-têtes, le chargement non.
            ds.Rows = ds.Columns = 4
            ds.BitsAllocated = ds.BitsStored = 16
            ds.HighBit = 15
            ds.PixelRepresentation = 0
            ds.SamplesPerPixel = 1
            ds.PhotometricInterpretation = "MONOCHROME2"
            ds.PixelData = np.full((4, 4), instance, dtype=np.uint16).tobytes()
            ds.file_meta = pydicom.dataset.FileMetaDataset()
            ds.file_meta.TransferSyntaxUID = pydicom.uid.ExplicitVRLittleEndian
            ds.file_meta.MediaStorageSOPClassUID = pydicom.uid.CTImageStorage
            ds.file_meta.MediaStorageSOPInstanceUID = uid
            ds.save_as(directory / nom, enforce_file_format=True)
        return directory

    def test_slices_are_ordered_by_anatomical_position(self, tmp_path):
        """`.1`, `.10`, `.100` se suivent lexicographiquement : le nom ne dit rien du z."""
        serie = self._serie(tmp_path, [
            ("s.1.dcm", "1.1", 30.0, 1),
            ("s.10.dcm", "1.10", 10.0, 10),
            ("s.100.dcm", "1.100", 20.0, 100),
        ])
        refs = slice_prompt.index_series(serie)
        assert [r.sop_instance_uid for r in refs] == ["1.10", "1.100", "1.1"]

    def test_instance_number_takes_over_when_a_position_is_missing(self, tmp_path):
        """Même repli que l'index .NET : un z partiel ne trie rien de fiable."""
        serie = self._serie(tmp_path, [
            ("a.dcm", "1.1", None, 3),
            ("b.dcm", "1.2", 5.0, 1),
            ("c.dcm", "1.3", 1.0, 2),
        ])
        refs = slice_prompt.index_series(serie)
        assert [r.sop_instance_uid for r in refs] == ["1.2", "1.3", "1.1"]

    def test_the_window_holds_the_prompt_slice_and_its_successors(self, tmp_path):
        serie = self._serie(tmp_path, [
            (f"s{i}.dcm", f"1.{i}", float(i), i) for i in range(6)
        ])
        fenetre, _images, invite = slice_prompt.load_slice_window(serie, "1.2", 2)
        assert [r.sop_instance_uid for r in fenetre] == ["1.2", "1.3", "1.4"]
        # La coupe d'invite EST dans la fenêtre : le modèle doit la voir, et le masque
        # qu'il y rend est celui du clic.
        assert invite == 0

    def test_backward_takes_the_slices_before_and_points_at_the_last(self, tmp_path):
        serie = self._serie(tmp_path, [
            (f"s{i}.dcm", f"1.{i}", float(i), i) for i in range(6)
        ])
        fenetre, _images, invite = slice_prompt.load_slice_window(
            serie, "1.3", 2, backward=True)
        assert [r.sop_instance_uid for r in fenetre] == ["1.1", "1.2", "1.3"]
        assert fenetre[invite].sop_instance_uid == "1.3"

    def test_the_window_stops_at_the_edge_of_the_series(self, tmp_path):
        """Propager depuis la première coupe ne doit pas déborder ni tourner court."""
        serie = self._serie(tmp_path, [
            (f"s{i}.dcm", f"1.{i}", float(i), i) for i in range(3)
        ])
        fenetre, _images, invite = slice_prompt.load_slice_window(
            serie, "1.0", 10, backward=True)
        assert [r.sop_instance_uid for r in fenetre] == ["1.0"]
        assert invite == 0

    def test_an_unknown_uid_is_a_lookup_error(self, tmp_path):
        serie = self._serie(tmp_path, [("a.dcm", "1.1", 0.0, 1)])
        with pytest.raises(slice_prompt.SliceNotFound):
            slice_prompt.load_slice_window(serie, "9.9", 4)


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
