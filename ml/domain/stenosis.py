"""Quantification d'une sténose carotidienne : NASCET, ECST, gradation.

NASCET et ECST mesurent la même sténose avec une référence différente, et ne sont donc
pas interchangeables : NASCET rapporte le diamètre au niveau de la sténose à celui de
l'artère distale saine, ECST au diamètre estimé du bulbe. Pour une même lésion, ECST rend
un pourcentage plus élevé.
"""

from __future__ import annotations

import dataclasses
from typing import Literal

# Gradation clinique usuelle, en pourcentage NASCET. À faire valider par le médecin en
# charge du projet : ces deux nombres décident de ce qui est présenté comme « sévère ».
MODERATE_PERCENT = 50.0
SEVERE_PERCENT = 70.0

Severity = Literal["mild", "moderate", "severe"]


def nascet(d_stenosis: float, d_distal: float) -> float:
    """NASCET = (1 − Dsténose / Ddistal) × 100. Référence : artère distale saine."""
    if d_distal <= 0:
        raise ValueError("d_distal doit être strictement positif")
    return (1 - d_stenosis / d_distal) * 100


def ecst(d_stenosis: float, d_bulb: float) -> float:
    """ECST = (1 − Dsténose / Dbulbe) × 100. Référence : diamètre estimé du bulbe."""
    if d_bulb <= 0:
        raise ValueError("d_bulb doit être strictement positif")
    return (1 - d_stenosis / d_bulb) * 100


# Les côtés portent des identifiants ANGLAIS — `right` / `left` — parce que ce sont des
# identifiants. Mais ils apparaissent aussi dans des phrases lues par un médecin, et
# « Côté left : masque INTERROMPU » s'affichait tel quel à l'écran. Les tables vivent ici,
# dans la couche la plus basse, pour qu'`imaging`, `measurement` et `analysis_bundle` les
# partagent au lieu d'en tenir chacun une copie.
#
# DEUX tables, et non une, parce que le français accorde : « la carotide droite » mais
# « le côté droit ». Une seule table donnait « Côté droite », qui se remarque.
SIDE_LABELS: dict[str, str] = {"right": "droite", "left": "gauche"}      # carotide ...
SIDE_ADJECTIVES: dict[str, str] = {"right": "droit", "left": "gauche"}   # côté ...


def side_label(side: str) -> str:
    """« droite » / « gauche » — s'accorde avec *carotide*, féminin.

    Rend l'identifiant tel quel s'il est inconnu, plutôt que de lever : un avertissement
    mal traduit vaut mieux qu'un avertissement perdu.
    """
    return SIDE_LABELS.get(side, side)


def side_adjective(side: str) -> str:
    """« droit » / « gauche » — s'accorde avec *côté*, masculin.

    Le frontend rattache un avertissement à son segment en cherchant « Côté <mot> »
    (`SegmentationPanel.reserveDuCote`) : garder ce mot-là n'est pas cosmétique.
    """
    return SIDE_ADJECTIVES.get(side, side)


def severity(pct: float) -> Severity:
    """Gradation à partir d'un pourcentage NASCET."""
    if pct < MODERATE_PERCENT:
        return "mild"
    if pct < SEVERE_PERCENT:
        return "moderate"
    return "severe"


@dataclasses.dataclass(frozen=True)
class StenosisAssessment:
    """Une carotide mesurée et graduée. Le worker la convertit en DTO à sa frontière HTTP."""

    d_stenosis: float
    d_distal: float
    d_bulb: float
    nascet_percent: float
    ecst_percent: float
    severity: Severity


def assess(d_stenosis: float, d_distal: float, d_bulb: float) -> StenosisAssessment:
    """Grade une carotide à partir de ses trois diamètres, en millimètres."""
    n = nascet(d_stenosis, d_distal)
    return StenosisAssessment(
        d_stenosis=d_stenosis,
        d_distal=d_distal,
        d_bulb=d_bulb,
        nascet_percent=round(n),
        ecst_percent=round(ecst(d_stenosis, d_bulb)),
        severity=severity(n),
    )
