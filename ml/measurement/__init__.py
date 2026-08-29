"""Choix du mesureur de diamètres, au démarrage du worker.

Le repli sur le bouchon est annoncé dans `warnings`, jamais silencieux : un worker qui
sert des valeurs fixes en les présentant comme une mesure serait pire qu'un worker qui
refuse.
"""

from __future__ import annotations

import logging
import os

from .ports import DiameterMeasurer, Side
from .stub import StubMeasurer
from .totalseg_adapter import TotalSegmentatorMeasurer

logger = logging.getLogger("deepbridge.ml")

__all__ = ["DiameterMeasurer", "Side", "StubMeasurer", "TotalSegmentatorMeasurer",
           "resolve_measurer"]


#   DEEPBRIDGE_MEASURER=stub             force le bouchon (démonstration, tests, CI)
#   DEEPBRIDGE_MEASURER=totalsegmentator exige le vrai moteur, et lève s'il manque
#   non renseignée                       le vrai moteur s'il est là, sinon le bouchon
MEASURER_ENV = "DEEPBRIDGE_MEASURER"


def resolve_measurer(prefer_real: bool | None = None) -> tuple[DiameterMeasurer, list[str]]:
    """(mesureur retenu, avertissements). Le vrai moteur d'abord, le bouchon en dernier."""
    warnings: list[str] = []
    choix = os.environ.get(MEASURER_ENV, "").strip().lower()
    if prefer_real is None:
        prefer_real = choix != "stub"
    if choix == "stub":
        logger.info("Mesure : bouchon imposé par %s", MEASURER_ENV)
    if prefer_real:
        real = TotalSegmentatorMeasurer()
        ok, reason = real.available()
        if ok:
            logger.info("Mesure : %s — %s", real.name, reason)
            return real, warnings
        if choix == "totalsegmentator":
            raise RuntimeError(f"{MEASURER_ENV}=totalsegmentator mais la mesure réelle est "
                               f"indisponible : {reason}")
        warnings.append(f"Mesure réelle indisponible ({reason}). Repli sur le BOUCHON : "
                        f"les diamètres servis ne proviennent pas du DICOM.")
    stub = StubMeasurer()
    for w in warnings:
        logger.warning(w)
    return stub, warnings
