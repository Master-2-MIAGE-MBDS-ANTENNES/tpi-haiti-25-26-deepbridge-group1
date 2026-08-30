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
import pathlib
from collections.abc import Iterable

MARK_FILE = "crop.json"


def fingerprint(volume, spacing, z0: float) -> dict:
    """Ce qui identifie le recadrage sur lequel un masque a été calculé."""
    return {"shape": list(volume.shape), "z0": round(float(z0), 3),
            "spacing": [round(float(v), 4) for v in spacing]}


def purge(cache_dir: pathlib.Path, tasks: Iterable[str]) -> None:
    """Efface masques par côté, multi-label et volume source."""
    for task in tasks:
        for f in (cache_dir / task).glob("*.nii.gz"):
            f.unlink()
        for f in (cache_dir / f"{task}.nii.gz", cache_dir / "volume.nii.gz"):
            if f.exists():
                f.unlink()


def verify(cache_dir: pathlib.Path, expected: dict, tasks: Iterable[str],
             sides: Iterable[str]) -> list[str]:
    """Purge le cache s'il ne correspond pas à `expected`. Rend les avertissements émis."""
    tasks, sides = list(tasks), list(sides)
    has_masks = any((cache_dir / t / f"{c}.nii.gz").exists()
                            for t in tasks for c in sides)
    if not has_masks:
        return []
    mark_file = cache_dir / MARK_FILE
    if mark_file.exists() and json.loads(mark_file.read_text()) == expected:
        return []
    purge(cache_dir, tasks)
    return ["Cache ignoré : recadrage différent ou empreinte absente."]


def mark(cache_dir: pathlib.Path, expected: dict) -> None:
    """Inscrit l'empreinte à côté des masques qui viennent d'être écrits."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / MARK_FILE).write_text(json.dumps(expected))
