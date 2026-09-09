"""L'avertissement de trou doit désigner une coupe que le médecin peut atteindre.

Le défaut corrigé ici : `gaps()` rend des indices du volume RECADRÉ, et la phrase les
publiait tels quels. Le viewer, lui, numérote les coupes de la série ENTIÈRE. Mesuré le
09/09/2026 sur la série TSA de 1230 coupes, le recadrage occupe les indices 255 à 877 :
« coupes 293–309 » envoyait donc chercher 8 cm sous le décrochage, dans une zone où le
masque est continu. L'avertissement était juste et inutilisable.

Ce que ces tests protègent n'est pas la mise en forme : c'est le fait que la phrase ne
peut plus citer un indice interne en le faisant passer pour un numéro de coupe.
"""

import dataclasses

import numpy as np
import pytest

from imaging.totalseg import Segmentation, gap_warnings

# Le cas réel, celui de l'analyse 0c43cc8e : trou droit aux indices 293–309 du volume
# recadré, recadrage démarrant à l'indice 255 de la série, pas de 0,3 mm.
KEPT = list(range(255, 878))
Z = [-155.25 + 0.3 * i for i in range(623)]


class TestSliceNumbering:
    def test_cites_the_slice_number_the_viewer_shows(self):
        """255 + 293 + 1 = 549 : le nombre lu à l'écran, relevé dans le navigateur."""
        (phrase,) = gap_warnings({"right": [(293, 309)]}, 0.3, z=Z, kept=KEPT)
        assert "coupes 549–565" in phrase
        assert "293" not in phrase, "l'indice interne ne doit plus être publié"

    def test_carries_the_z_alongside(self):
        """Le z est le repère commun : le viewer l'affiche sous le compteur de coupe.

        Il reste juste même si la numérotation diverge — deux coupes de même cote se
        départagent par le nom de fichier côté worker, par l'ordre d'arrivée des threads
        côté API.
        """
        (phrase,) = gap_warnings({"right": [(293, 309)]}, 0.3, z=Z, kept=KEPT)
        assert "z -67.4 à -62.5 mm" in phrase

    def test_z_is_read_not_recomputed(self):
        """Un pas irrégulier doit se voir, pas être lissé par `z0 + i * dz`."""
        z = list(Z)
        z[309] = 12.0                       # coupe déplacée : le tableau fait foi
        (phrase,) = gap_warnings({"right": [(293, 309)]}, 0.3, z=z, kept=KEPT)
        assert "à +12.0 mm" in phrase


class TestWithoutSeriesCoordinates:
    """Sans `kept` ni `z`, la phrase doit dire de quoi elle parle."""

    def test_says_the_indices_are_those_of_the_crop(self):
        (phrase,) = gap_warnings({"left": [(313, 326)]}, 0.3)
        assert "coupes 313–326 du volume recadré" in phrase

    def test_never_looks_like_a_viewer_slice_number(self):
        (phrase,) = gap_warnings({"left": [(313, 326)]}, 0.3)
        assert "coupes 313–326)" not in phrase, \
            "sans repère de série, la phrase doit se dénoncer comme interne"

    def test_coordinates_are_keyword_only(self):
        """Un appel positionnel resté d'avant doit échouer, pas passer silencieusement."""
        with pytest.raises(TypeError):
            gap_warnings({"left": [(313, 326)]}, 0.3, Z, KEPT)


class TestMillimetres:
    def test_length_counts_both_ends(self):
        """17 coupes de 0,3 mm — la valeur publiée par l'analyse du 09/09."""
        (phrase,) = gap_warnings({"right": [(293, 309)]}, 0.3, z=Z, kept=KEPT)
        assert "sur 5.1 mm" in phrase


class TestSegmentationCarriesGaps:
    """Le champ est REQUIS : un défaut ferait perdre l'avertissement sans rien casser."""

    def test_gaps_has_no_default(self):
        with pytest.raises(TypeError):
            Segmentation(sides={}, by_task={}, source="cache", tasks=[],
                         seconds=0.0, warnings=[])

    def test_a_segmentation_without_gaps_produces_no_warning(self):
        """Contrôle du sens : pas de trou, pas de phrase — jamais de phrase vide."""
        seg = Segmentation(sides={"right": np.zeros((3, 2, 2), dtype=bool)}, by_task={},
                           source="cache", tasks=[], seconds=0.0, warnings=[],
                           gaps={"right": []})
        assert gap_warnings(seg.gaps, 0.3, z=Z, kept=KEPT) == []

    def test_replace_keeps_the_gaps(self):
        """`assembly.build()` enrichit `warnings` par `dataclasses.replace` : les trous
        doivent survivre à la copie, sinon le rapport perd la phrase qu'on vient d'y
        mettre."""
        seg = Segmentation(sides={}, by_task={}, source="cache", tasks=[], seconds=0.0,
                           warnings=["réserve"], gaps={"right": [(293, 309)]})
        enrichi = dataclasses.replace(
            seg, warnings=[*seg.warnings, *gap_warnings(seg.gaps, 0.3, z=Z, kept=KEPT)])
        assert enrichi.gaps == {"right": [(293, 309)]}
        assert len(enrichi.warnings) == 2
        assert "coupes 549–565" in enrichi.warnings[1]
