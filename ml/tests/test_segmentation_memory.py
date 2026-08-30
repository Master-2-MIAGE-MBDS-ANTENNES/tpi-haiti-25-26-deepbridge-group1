"""La segmentation doit lâcher le volume AVANT d'appeler nnU-Net.

Une série cervicale de 617 coupes pèse environ 0,7 Go en float32. Tant qu'un cadre d'appel
la nomme, elle reste vivante pendant toute l'inférence, c'est-à-dire au moment précis où
la mémoire culmine. C'est pour cette raison — et pour aucune autre — que `segment` accepte
un APPELABLE : construit à l'intérieur, le tableau n'a qu'une seule référence et peut donc
être libéré. Une garantie de ce genre se perd à la première refactorisation si rien ne la
vérifie, d'où ce fichier.
"""

import gc
import weakref

import numpy as np

from imaging import totalseg


def fake_volume(z: int = 6, n: int = 8) -> np.ndarray:
    """Un volume minuscule : ce qui est mesuré ici est une référence, pas un pic."""
    return np.zeros((z, n, n), dtype=np.float32)


class TestVolumeRelease:
    def test_volume_is_released_before_inference(self, tmp_path):
        watch: list[weakref.ref] = []

        def build_volume():
            volume = fake_volume()
            watch.append(weakref.ref(volume))
            return volume

        alive_during_inference: list[bool] = []

        def runner(nii, out_file, task, device="cpu"):
            # Appelé à la place de la CLI TotalSegmentator, au moment exact où nnU-Net
            # réclamerait son maximum. Le volume ne doit plus exister.
            gc.collect()
            alive_during_inference.append(watch[0]() is not None)
            raise FileNotFoundError("inférence court-circuitée : seule la mémoire compte ici")

        totalseg.segment(build_volume, (1.0, 0.5, 0.5), 0.0, tmp_path,
                         device="cpu", runner=runner)

        assert alive_during_inference, "le runner n'a pas été appelé — test sans objet"
        assert not any(alive_during_inference), (
            "le volume était encore vivant pendant l'inférence : un cadre d'appel le "
            "retient, et le pic mémoire repart à la hausse")

    def test_a_plain_array_is_still_accepted(self, tmp_path):
        """Les notebooks et les outils hôtes passent un tableau ; ils doivent continuer."""
        calls: list[str] = []

        def runner(nii, out_file, task, device="cpu"):
            calls.append(task)
            raise FileNotFoundError("inférence court-circuitée")

        totalseg.segment(fake_volume(), (1.0, 0.5, 0.5), 0.0, tmp_path,
                         device="cpu", runner=runner)
        assert calls, "un tableau nu n'est plus accepté"
