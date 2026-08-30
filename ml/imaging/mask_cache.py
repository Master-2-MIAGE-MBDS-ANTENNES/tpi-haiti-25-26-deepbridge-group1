"""Validité du cache de masques : empreinte du recadrage, purge, marquage.

Séparé de `totalseg.py`, qui décide *comment segmenter* ; ce module décide *quand un
masque déjà calculé est encore valable*. Deux raisons de changer distinctes.

Le cache est indexé par dossier, pas par recadrage. Si les bornes du cou changent
(correction du critère, autre série), les masques d'hier ne décrivent plus ce volume :
sans empreinte on relirait un masque juste pour un volume qui n'existe plus.

Un cache SANS empreinte est un cache d'avant ce garde-fou : on ne sait pas sur quel
recadrage il a été calculé, donc on ne peut pas le croire. Absence = invalide, jamais
« valide par défaut » — c'est la différence entre un doute signalé et un masque faux relu
sans bruit.
"""

from __future__ import annotations

import json
import logging
import pathlib
from collections.abc import Iterable

logger = logging.getLogger("deepbridge.ml")

MARK_FILE = "crop.json"


def fingerprint(volume, spacing, z0: float) -> dict:
    """Ce qui identifie le recadrage sur lequel un masque a été calculé."""
    return {"shape": list(volume.shape), "z0": round(float(z0), 3),
            "spacing": [round(float(v), 4) for v in spacing]}


def purge(cache_dir: pathlib.Path, tasks: Iterable[str]) -> bool:
    """Efface masques par côté, multi-label et volume source. Rend l'issue.

    `False` signifie « je n'ai pas pu effacer » — typiquement un montage en lecture seule.
    L'appelant DOIT alors traiter le cache comme absent : des masques périmés qu'on n'a pas
    pu retirer restent sur le disque, et les relire donnerait des mesures fausses en
    silence. C'est le seul cas où l'échec d'une suppression change une décision.
    """
    try:
        for task in tasks:
            for f in (cache_dir / task).glob("*.nii.gz"):
                f.unlink()
            for f in (cache_dir / f"{task}.nii.gz", cache_dir / "volume.nii.gz"):
                if f.exists():
                    f.unlink()
    except OSError:
        return False
    return True


def verify(cache_dir: pathlib.Path, expected: dict, tasks: Iterable[str],
             sides: Iterable[str]) -> tuple[bool, list[str]]:
    """Le cache est-il utilisable ? Le purge s'il ne correspond pas à `expected`.

    Rend `(utilisable, avertissements)`. Le booléen n'est pas décoratif : quand la purge
    échoue — montage en lecture seule — les masques périmés restent SUR LE DISQUE. Les
    relire donnerait des mesures fausses en silence, ce qui est le pire mode de panne
    possible ici. L'appelant doit alors traiter le cache comme absent.
    """
    tasks, sides = list(tasks), list(sides)
    has_masks = any((cache_dir / t / f"{c}.nii.gz").exists()
                            for t in tasks for c in sides)
    if not has_masks:
        return True, []
    mark_file = cache_dir / MARK_FILE
    if mark_file.exists() and json.loads(mark_file.read_text()) == expected:
        return True, []
    if purge(cache_dir, tasks):
        return True, ["Cache ignoré : recadrage différent ou empreinte absente."]
    return False, ["Cache périmé et NON purgeable (montage en lecture seule) : les masques "
                   "présents ne correspondent pas à ce recadrage et ne seront pas relus."]


def mark(cache_dir: pathlib.Path, expected: dict) -> None:
    """Inscrit l'empreinte à côté des masques qui viennent d'être écrits.

    Ne réécrit rien si elle est déjà la bonne : c'est le cas nominal d'une RELECTURE de
    cache, et le worker monte `/data/derived` en lecture seule. Sans cette sortie anticipée,
    toute analyse servie par le cache échouerait sur un « Read-only file system » — alors
    qu'elle n'avait rien à écrire.

    Un échec d'écriture n'est pas une erreur d'analyse : les masques relus ont déjà été
    validés par `verify`, et ne pas pouvoir réinscrire une empreinte identique ne change
    rien à leur validité.
    """
    marque = cache_dir / MARK_FILE
    try:
        if marque.exists() and json.loads(marque.read_text()) == expected:
            return
        cache_dir.mkdir(parents=True, exist_ok=True)
        marque.write_text(json.dumps(expected))
    except OSError:
        logger.warning("Empreinte non inscrite dans %s : emplacement en lecture seule. "
                       "Les masques relus restent valides.", cache_dir)
