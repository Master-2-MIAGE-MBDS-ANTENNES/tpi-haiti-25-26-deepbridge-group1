"""Ce qu'une remesure doit avouer sur le masque qu'on vient de corriger.

Deux défauts corrigés ensemble, parce que le second sans le premier laisse une asymétrie :

  - la remesure ne regardait PAS les trous. Après une propagation en z, le seul retour
    était un décompte — « écrit sur 17 coupes » — qui ne dit pas si le décrochage est
    refermé. Or refermer le trou est précisément le geste ;
  - la remesure était MOINS STRICTE que la mesure qu'elle corrige. `analysis_bundle`
    refuse un NASCET dont le diamètre de sténose touche le plancher de résolution ;
    `measure_masks` ne le faisait pas. Corriger un masque pouvait donc faire apparaître un
    chiffre là où la machine s'était tue, et le panneau du viewer affiche les deux côte à
    côte comme s'ils avaient passé les mêmes contrôles.
"""

import numpy as np
import pytest

from imaging.seg_revision import measure_masks

# dz = 1 mm, 0,5 mm dans le plan — donc plancher de résolution à 2 × 0,5 = 1,0 mm.
SPACING = (1.0, 0.5, 0.5)
N = 60
Z = np.arange(N) * 1.0
# Le recadrage commence à l'indice 255 de la série, comme sur le corpus : c'est ce qui
# permet de vérifier que les coupes citées sont celles du viewer.
KEPT = list(range(255, 255 + N))


def tube(rayons: list[float]) -> np.ndarray:
    """Un « vaisseau » cylindrique dont le rayon varie en z. Un rayon nul = coupe vide."""
    m = np.zeros((N, 40, 40), dtype=bool)
    yy, xx = np.mgrid[0:40, 0:40]
    for k, r in enumerate(rayons):
        if r > 0:
            m[k][(yy - 20) ** 2 + (xx - 20) ** 2 <= r * r] = True
    return m


#: Bulbe large en bas, rétrécissement au milieu, distal moyen en haut.
SAIN = [8.0] * 15 + [5.0] * 10 + [3.0] * 10 + [5.0] * 10 + [5.0] * 15


def mesure(mask, side="right"):
    return measure_masks({side: mask}, SPACING, Z, kept=KEPT)[side]


class TestRemainingGaps:
    def test_a_continuous_mask_raises_nothing(self):
        """Contrôle du sens : sans trou, pas de réserve. Une phrase vide vaudrait alarme."""
        r = mesure(tube(SAIN))
        assert r["measurable"] is True
        assert r["warnings"] == []

    def test_a_gap_is_reported_even_when_the_side_stays_measurable(self):
        """Le cas qui manquait vraiment.

        Le trou est ailleurs qu'au point de sténose : les trois diamètres sont inchangés,
        donc l'ancien code rendait exactement la même chose qu'un masque intact. Le
        médecin n'avait aucun moyen de voir qu'il restait un décrochage.
        """
        troue = tube(SAIN)
        troue[30:35] = False
        r = mesure(troue)
        assert r["measurable"] is True, "le trou n'est pas au point de sténose"
        assert len(r["warnings"]) == 1
        assert "INTERROMPU" in r["warnings"][0]

    def test_the_gap_is_named_in_viewer_slice_numbers(self):
        """255 + 30 + 1 = 286 : le numéro affiché par le viewer, pas l'indice du recadrage."""
        troue = tube(SAIN)
        troue[30:35] = False
        assert "coupes 286–290" in mesure(troue)["warnings"][0]

    def test_an_empty_side_has_no_gap_to_report(self):
        """Un côté vide n'a pas de trou : il n'a rien. Le motif suffit."""
        r = mesure(np.zeros((N, 40, 40), dtype=bool))
        assert r["measurable"] is False
        assert "aucun voxel dessiné" in r["reason"]
        assert r["warnings"] == []


class TestSameStrictnessAsTheAnalysis:
    """`analysis_bundle.measurement` refuse un NASCET au plancher ; la remesure aussi."""

    def test_a_stenosis_at_the_resolution_floor_is_refused(self):
        r = mesure(tube([8.0] * 15 + [5.0] * 10 + [0.5] * 10 + [5.0] * 10 + [5.0] * 15))
        assert r["measurable"] is False
        assert "PLANCHER" in r["reason"]

    def test_the_refused_side_publishes_no_figure(self):
        """Le chiffre est retenu, pas assorti d'une réserve : servir un NASCET tiré d'un
        trou serait pire qu'un champ vide — c'est la règle de la chaîne d'analyse."""
        r = mesure(tube([8.0] * 15 + [5.0] * 10 + [0.5] * 10 + [5.0] * 10 + [5.0] * 15))
        for champ in ("nascet_percent", "ecst_percent", "d_stenosis"):
            assert champ not in r

    def test_an_ordinary_stenosis_still_passes(self):
        """Le garde-fou ne doit pas avaler les mesures normales."""
        r = mesure(tube(SAIN))
        assert r["measurable"] is True
        assert r["nascet_percent"] == 38


class TestWithoutSeriesCoordinates:
    def test_gaps_say_they_are_internal_indices(self):
        """`kept` est facultatif : sans lui la phrase ne doit pas ressembler à une coupe."""
        troue = tube(SAIN)
        troue[30:35] = False
        (phrase,) = measure_masks({"right": troue}, SPACING, Z)["right"]["warnings"]
        assert "du volume recadré" in phrase


@pytest.mark.parametrize("side,attendu", [("right", "droit"), ("left", "gauche")])
def test_the_warning_names_the_side_in_french(side, attendu):
    """Le frontend range les réserves par côté sur le premier mot après « Côté »."""
    troue = tube(SAIN)
    troue[30:35] = False
    (phrase,) = measure_masks({side: troue}, SPACING, Z, kept=KEPT)[side]["warnings"]
    assert phrase.startswith(f"Côté {attendu}")
