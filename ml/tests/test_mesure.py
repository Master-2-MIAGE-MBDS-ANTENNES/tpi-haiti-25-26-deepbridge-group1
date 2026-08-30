"""Mesure de sténose : les formules, et les seuils qui les gradent.

Ces fonctions sont courtes, mais ce sont elles qui produisent le chiffre qu'un médecin
lira. Une inversion de dénominateur entre NASCET et ECST ne se verrait pas à l'écran —
les deux rendent un pourcentage plausible.
"""

import numpy as np
import pytest

from imaging import carotid_measure as cm


class TestNascet:
    def test_formule(self):
        # Sténose 2 mm sur une distale saine de 5 mm : (1 - 2/5) x 100
        assert cm.nascet(2.0, 5.0) == pytest.approx(60.0)

    def test_artere_libre(self):
        assert cm.nascet(5.0, 5.0) == pytest.approx(0.0)

    def test_occlusion(self):
        assert cm.nascet(0.0, 5.0) == pytest.approx(100.0)

    def test_reference_distale_et_non_bulbe(self):
        """NASCET et ECST diffèrent PAR LEUR DÉNOMINATEUR, et par rien d'autre.

        Le bulbe est plus large que la distale saine ; à sténose égale, ECST rend donc
        un pourcentage PLUS ÉLEVÉ que NASCET. Confondre les deux surestime la sténose
        et pousse à opérer.
        """
        d_stenosis, d_distal, d_bulbe = 2.0, 5.0, 8.0
        assert cm.ecst(d_stenosis, d_bulbe) > cm.nascet(d_stenosis, d_distal)


class TestGradation:
    @pytest.mark.parametrize("pct,attendu", [
        (0, "mild"), (49.9, "mild"),
        (50, "moderate"), (69.9, "moderate"),
        (70, "severe"), (99, "severe"),
    ])
    def test_thresholds(self, pct, attendu):
        """50 et 70 sont des seuils cliniques : ils appartiennent à la classe du haut."""
        assert cm.severity(pct) == attendu


class TestDiameterProfile:
    """Le profil est calculé sur la boîte englobante du masque, pas sur le volume entier.

    C'est une optimisation de mémoire — 1,3 Go de float64 évités sur une série cervicale —
    et une optimisation de mémoire n'a le droit d'exister que si elle ne change RIEN au
    résultat. D'où une comparaison au calcul naïf sur le volume complet.
    """

    @staticmethod
    def _full_volume(mask, spacing):
        from scipy import ndimage
        edt = ndimage.distance_transform_edt(mask, sampling=spacing)
        out = np.full(mask.shape[0], np.nan)
        for k in range(mask.shape[0]):
            if mask[k].any():
                out[k] = 2.0 * float(edt[k].max())
        return out

    @pytest.mark.parametrize("offset", [(20, 30, 40), (0, 0, 0)])
    def test_matches_full_volume(self, offset):
        """Un vaisseau perdu dans un grand volume, et le cas limite collé au bord."""
        spacing = (1.0, 0.5, 0.5)
        mask = np.zeros((40, 64, 64), dtype=bool)
        dz, dy, dx = offset
        mask[dz:dz + 12, dy:dy + 6, dx:dx + 5] = True

        measured = cm.diameter_profile(mask, spacing)
        expected = self._full_volume(mask, spacing)
        # `obtenu` porte EN PLUS les NaN de la règle des bords en z, qui est une décision
        # clinique sans rapport avec le recadrage. La comparaison porte donc sur les
        # coupes que la règle laisse mesurables — là, le recadrage doit être invisible.
        usable = ~np.isnan(measured)
        assert usable.any(), "le cas de test ne mesure plus rien"
        assert np.allclose(measured[usable], expected[usable])

    def test_empty_mask(self):
        empty = np.zeros((10, 8, 8), dtype=bool)
        assert np.isnan(cm.diameter_profile(empty, (1.0, 1.0, 1.0))).all()
