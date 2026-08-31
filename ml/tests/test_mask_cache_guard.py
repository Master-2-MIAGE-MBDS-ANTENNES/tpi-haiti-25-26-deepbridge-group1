"""La purge automatique du cache de masques a une limite, et elle refuse au-delà.

`verify` efface les masques dont l'empreinte de recadrage ne correspond plus — c'est
juste, relire un masque calculé sur un autre volume donnerait une mesure fausse en
silence. Mais le corpus complet représente 3,3 Go que le conteneur ne sait pas recalculer :
il n'a ni les poids en écriture, ni les heures d'inférence. Une empreinte qui diverge par
accident effacerait donc en quelques secondes une douzaine d'heures de calcul.

Ce fichier fixe l'arbitrage : réinférer coûte des minutes, effacer à tort coûte des
heures. Il tombera le jour où quelqu'un relèvera le seuil sans y penser.
"""

import json

import numpy as np
import pytest

from imaging import mask_cache

TASKS = {"total": {"right": "x", "left": "y"}}
SIDES = ("right", "left")
EMPREINTE = {"shape": [10, 20, 20], "z0": 0.0, "spacing": [1.0, 0.5, 0.5]}


def _cache(tmp_path, mo: float, empreinte=None):
    """Un cache d'étude pesant environ `mo` mégaoctets."""
    dossier = tmp_path / "etude"
    (dossier / "total").mkdir(parents=True)
    charge = b"0" * int(mo * 1e6 / 2)
    for side in SIDES:
        (dossier / "total" / f"{side}.nii.gz").write_bytes(charge)
    if empreinte is not None:
        (dossier / mask_cache.MARK_FILE).write_text(json.dumps(empreinte))
    return dossier


class TestPurgeLimit:
    def test_a_small_stale_cache_is_purged(self, tmp_path):
        """Le cas nominal reste inchangé : un cache d'étude périmé s'efface."""
        dossier = _cache(tmp_path, mo=1, empreinte={"shape": [1, 1, 1]})
        utilisable, avertissements = mask_cache.verify(dossier, EMPREINTE, TASKS, SIDES)
        assert utilisable is True
        assert not (dossier / "total" / "right.nii.gz").exists()
        assert "ignoré" in avertissements[0]

    def test_a_large_stale_cache_is_kept_and_announced(self, tmp_path):
        """Au-delà du seuil : rien n'est effacé, rien n'est relu, et le motif est dit."""
        dossier = _cache(tmp_path, mo=mask_cache.PURGE_LIMIT_MB + 20,
                         empreinte={"shape": [1, 1, 1]})
        utilisable, avertissements = mask_cache.verify(dossier, EMPREINTE, TASKS, SIDES)

        assert utilisable is False, "un cache non purgé ne doit JAMAIS être relu"
        assert (dossier / "total" / "right.nii.gz").exists(), "les masques ont été effacés"
        motif = avertissements[0]
        assert "NON purgé" in motif
        assert str(mask_cache.PURGE_LIMIT_MB) in motif, "le seuil doit être nommé"
        assert str(dossier) in motif, "le chemin doit être donné pour l'effacement manuel"

    def test_a_matching_cache_is_never_weighed(self, tmp_path):
        """Une empreinte qui correspond passe sans que la taille entre en jeu."""
        dossier = _cache(tmp_path, mo=mask_cache.PURGE_LIMIT_MB + 20, empreinte=EMPREINTE)
        assert mask_cache.verify(dossier, EMPREINTE, TASKS, SIDES) == (True, [])

    @pytest.mark.parametrize("mo", [0.5, 4])
    def test_size_counts_only_what_purge_would_delete(self, tmp_path, mo):
        dossier = _cache(tmp_path, mo=mo)
        (dossier / "rapport.html").write_bytes(b"0" * 5_000_000)   # hors périmètre
        assert mask_cache.size_mb(dossier, TASKS) == pytest.approx(mo, rel=0.05)


class TestStaleCacheIsNeverReused:
    """Un cache périmé qu'on a refusé d'effacer ne doit servir à RIEN.

    C'est la moitié qui manquait au garde-fou de purge. Refuser d'effacer laisse les
    fichiers en place — `volume.nii.gz` et le multi-label de chaque tâche compris. Or la
    boucle d'inférence ne les régénère que s'ils sont ABSENTS : elle aurait donc réextrait
    les masques d'un multi-label calculé sur un AUTRE recadrage.

    Tant que `/data/derived` était monté en lecture seule, l'écriture échouait et
    l'analyse s'arrêtait. En écriture, elle aurait réussi — et rendu une mesure fausse
    sans un mot. Le pire mode de panne de ce projet.
    """

    def test_no_inference_runs_on_a_cache_we_refused_to_purge(self, tmp_path):
        from imaging import totalseg

        dossier = _cache(tmp_path, mo=mask_cache.PURGE_LIMIT_MB + 20, empreinte={"shape": [1, 1, 1]})
        # Les intermédiaires périmés, ceux que la boucle aurait repris tels quels.
        (dossier / "volume.nii.gz").write_bytes(b"perime")
        (dossier / "total.nii.gz").write_bytes(b"perime")

        appels = []

        def runner(*a, **k):
            appels.append(a)

        seg = totalseg.segment(np.zeros((4, 8, 8), dtype=np.float32), (1.0, 0.5, 0.5), 0.0,
                               dossier, tasks=["total"], device="cpu", runner=runner)

        assert appels == [], "une inférence a tourné sur un cache périmé conservé"
        assert seg is None, "un cache périmé conservé ne doit produire AUCUNE segmentation"
        assert (dossier / "total.nii.gz").read_bytes() == b"perime", \
            "le multi-label périmé a été écrasé — c'est la purge qu'on venait de refuser"

