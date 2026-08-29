"""Adaptateur TotalSegmentator — implémente le port `Segmenter`.

Il ne réimplémente rien : la chaîne existe et a été éprouvée dans les notebooks 02 et 04.
Cet adaptateur l'expose derrière le port.

Import tardif, pour la même raison que dans `ml/measurement/totalseg_adapter.py` : la
chaîne vit dans `ml/tools/`, absent de l'image du worker. L'adaptateur se déclare
indisponible en nommant ce qui manque, plutôt que d'empêcher le worker de démarrer.
"""

from __future__ import annotations

import pathlib
from typing import Any


class TotalSegmentatorSegmenter:
    """Deux tâches nnU-Net, fusionnées par côté. Aucune classe pour la carotide externe."""

    name = "totalsegmentator"

    def _chain(self):
        import totalseg
        return totalseg

    def available(self) -> tuple[bool, str]:
        try:
            totalseg = self._chain()
        except ImportError as exc:
            return False, (f"chaîne non importable ({exc.name} absent) : `ml/tools/` "
                           f"n'est pas dans l'image du worker")
        if not totalseg.available():
            return False, "TotalSegmentator n'est pas installé dans cet environnement"
        return True, "TotalSegmentator, deux tâches (CCA puis ICA)"

    def segment(self, volume: Any, spacing: Any, z0: float,
                cache_dir: pathlib.Path, **options: Any) -> Any:
        totalseg = self._chain()
        return totalseg.segment(volume, spacing, z0, cache_dir, **options)
