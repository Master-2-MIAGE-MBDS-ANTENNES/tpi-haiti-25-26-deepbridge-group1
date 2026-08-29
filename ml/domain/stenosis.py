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
