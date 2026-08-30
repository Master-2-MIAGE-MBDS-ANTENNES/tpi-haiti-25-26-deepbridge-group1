"""Mesure de sténose : les formules, et les seuils qui les gradent.

Ces fonctions sont courtes, mais ce sont elles qui produisent le chiffre qu'un médecin
lira. Une inversion de dénominateur entre NASCET et ECST ne se verrait pas à l'écran —
les deux rendent un pourcentage plausible.
"""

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
