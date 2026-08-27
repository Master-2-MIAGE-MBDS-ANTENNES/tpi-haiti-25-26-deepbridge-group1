"""Lecture du corpus : reconnaître une série, nommer une étude, décider d'un tri.

Ces fonctions décident de ce qui entre dans l'analyse. `is_tsa` en particulier écarte
les topogrammes et les acquisitions crâniennes : trop laxiste, on mesure une sténose sur
un scanner du cerveau.
"""

import pytest

import common


class TestIsTsa:
    @pytest.mark.parametrize("description", [
        "TSA", "Angio TSA", "TSAO", "angio tsa 1mm", "TSA CD",
    ])
    def test_accepte_les_troncs_supra_aortiques(self, description):
        assert common.is_tsa(description)

    @pytest.mark.parametrize("description", [
        "Scout", "CERVEAU", "Thorax", "", None, "Topogramme",
    ])
    def test_ecarte_le_reste(self, description):
        assert not common.is_tsa(description)

    def test_insensible_a_la_casse(self):
        assert common.is_tsa("tsa") == common.is_tsa("TSA")


class TestSeriesOf:
    def test_avant_dernier_segment(self):
        """Dans un cab, le dossier de série précède le nom de fichier."""
        assert common.series_of(r"ETUDE\1.2.840.113619\coupe.dcm") == "1.2.840.113619"

    def test_separateurs_mixtes(self):
        """Les cab viennent de Windows ; les chemins mélangent les deux séparateurs."""
        assert common.series_of("ETUDE/1.2.840/coupe.dcm") == "1.2.840"

    def test_chemin_trop_court(self):
        assert common.series_of("coupe.dcm") == ""


class TestHuman:
    @pytest.mark.parametrize("octets,attendu", [
        (512, "512 o"), (2048, "2 Ko"), (5 * 1024**2, "5 Mo"), (3 * 1024**3, "3 Go"),
    ])
    def test_unites(self, octets, attendu):
        assert common.human(octets) == attendu
