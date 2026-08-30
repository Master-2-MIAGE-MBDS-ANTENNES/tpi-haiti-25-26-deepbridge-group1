"""Repérage du cou et détection des interruptions de masque.

Ces deux fonctions portent chacune la trace d'un défaut constaté sur le corpus. Les
tests ci-dessous le figent : ce sont eux qui empêcheront de « simplifier » le code en
réintroduisant l'erreur.
"""

import numpy as np
import pytest

import vessel_repair as vr
from imaging import dicom_volume as dv
from imaging import neck_bounds as nb


def _profil(z_pas=1.0, **runs):
    """Fabrique un profil d'air (z, air_mm2) à partir de plages nommées.

    `plages` associe un intervalle d'indices à une valeur d'air, par exemple
    `poumons=(0, 40, 8000)` pour 8000 mm² d'air des indices 0 à 40. Les valeurs sont
    choisies de part et d'autre des seuils du module : poumon à partir de 5000 mm²,
    « calme » en dessous de 800.
    """
    n = max(end for _, end, _ in runs.values()) + 1
    air = np.zeros(n)
    for start, end, value in runs.values():
        air[start:end + 1] = value
    return np.arange(n) * z_pas, air


class _FakeSeries:
    """Le minimum qu'`air_profile` demande : une longueur, des z, un espacement, des coupes.

    Elle retient les indices lus, ce qui est le seul moyen de vérifier qu'on échantillonne
    au lieu de tout décoder.
    """

    pixel_spacing = (0.5, 0.5)

    def __init__(self, n: int) -> None:
        self.z = np.arange(n, dtype=float)
        self._n = n
        self.read: list[int] = []

    def __len__(self) -> int:
        return self._n

    def hu(self, i: int) -> np.ndarray:
        self.read.append(i)
        return np.zeros((8, 8))


class TestProfileStep:
    """Le pas d'échantillonnage du profil d'air vit à UN endroit, et c'est vital.

    `find_neck` lit ses bornes sur la grille échantillonnée : le pas quantifie donc le
    recadrage, et le recadrage est ce que `mask_cache` prend en empreinte. Deux appelants
    qui échantillonnent différemment produisent deux empreintes, et `verify()` ne se
    contente pas d'avertir — il PURGE. Constaté sur le corpus avant correction : le worker
    retenait 623 coupes là où l'outillage en gardait 617, ce qui aurait effacé 3,3 Go de
    masques à la première analyse.
    """

    def test_default_samples_instead_of_reading_every_slice(self):
        """Le worker appelle `air_profile(series)` sans pas : c'est ce défaut qui compte."""
        series = _FakeSeries(600)
        z, air = dv.air_profile(series)

        assert len(z) == len(air) == len(series.read)
        assert len(z) == 150, "600 // 150 = 4, donc 150 points — pas 600"

    def test_explicit_step_still_available_for_exploration(self):
        """Le notebook 02 compare plusieurs pas ; le paramètre reste ouvert."""
        series = _FakeSeries(600)
        z, _ = dv.air_profile(series, step=1)
        assert len(z) == 600

    @pytest.mark.parametrize("n,expected", [(600, 4), (300, 2), (150, 1), (100, 1), (1, 1)])
    def test_step_never_reaches_zero(self, n, expected):
        """Une série plus courte que l'échantillonnage voulu se lit coupe par coupe.

        Sans le `max(1, …)`, `range(0, n, 0)` lèverait — sur les séries courtes du corpus.
        """
        assert nb.profile_step(_FakeSeries(n)) == expected


class TestFindNeck:
    def test_takes_first_quiet_run_not_longest(self):
        """Le défaut historique : le crâne offre une plage calme PLUS LONGUE que le cou.

        Mesuré sur l'étude ...161006228_CT — 48 échantillons contre 44. Choisir la plus
        longue recadrait sur le cerveau, sans avertissement, et le volume analysé ne
        contenait aucune carotide.
        """
        # poumons 0-40 | cou calme 41-84 (44) | sinus 85-100 | crâne calme 101-148 (48)
        z, air = _profil(
            poumons=(0, 40, 8000.0),
            sinus=(85, 100, 900.0),
        )
        bornes = dv.find_neck(z, air, margin_mm=0.0, top_margin_mm=0.0)
        assert bornes.z_min == pytest.approx(41.0), "recadré ailleurs qu'au-dessus des poumons"
        assert bornes.z_max == pytest.approx(84.0), "recadré sur le crâne, pas sur le cou"

    def test_refuses_when_no_lung(self):
        """Sans poumon vu, la contrainte anatomique disparaît : refuser, pas deviner."""
        z, air = _profil(tout=(0, 120, 10.0))
        bornes = dv.find_neck(z, air)
        assert not bornes.valid
        assert any("poumon" in a.lower() for a in bornes.warnings)

    def test_top_margin_wider_than_bottom(self):
        """La carotide interne monte vers la base du crâne : la borne haute doit la suivre.

        Sur 54 côtés, 50 avaient le masque ICA au contact de la dernière coupe — l'artère
        était coupée par le recadrage et `D_distal` mesuré sur un vaisseau tronqué.
        """
        z, air = _profil(poumons=(0, 40, 8000.0), sinus=(120, 200, 900.0))
        bornes = dv.find_neck(z, air, margin_mm=10.0, top_margin_mm=40.0)
        low_margin = 41.0 - bornes.z_min
        high_margin = bornes.z_max - 119.0
        assert high_margin > low_margin


class TestGaps:
    def test_no_gap_on_continuous_mask(self):
        mask = np.zeros((10, 4, 4), dtype=bool)
        mask[2:8, 1, 1] = True
        assert vr.gaps(mask) == []

    def test_repere_une_interruption_interne(self):
        """C'est exactement la panne décrite dans docs/continuite-masque.md : la classe
        ICA décroche à la bifurcation puis reprend quelques millimètres plus loin."""
        mask = np.zeros((12, 4, 4), dtype=bool)
        mask[2:5, 1, 1] = True
        mask[8:11, 1, 1] = True
        assert vr.gaps(mask) == [(5, 7)]

    def test_ignores_empty_before_and_after(self):
        """Un masque qui commence tard n'a pas de trou : il a des bornes."""
        mask = np.zeros((10, 4, 4), dtype=bool)
        mask[4:7, 2, 2] = True
        assert vr.gaps(mask) == []

    def test_empty_mask(self):
        assert vr.gaps(np.zeros((5, 3, 3), dtype=bool)) == []
