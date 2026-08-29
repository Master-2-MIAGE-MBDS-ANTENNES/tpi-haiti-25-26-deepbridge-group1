"""Conduite à tenir à partir des pourcentages NASCET des deux carotides.

Prend deux pourcentages, rend une décision. Le seuil chirurgical était auparavant écrit
en clair dans le gestionnaire de route `/analyze`, où personne ne va le chercher.
"""

from __future__ import annotations

import dataclasses
from typing import Literal

Side = Literal["right", "left"]

# Seuil d'indication chirurgicale, en pourcentage NASCET. Il coïncide aujourd'hui avec
# `MODERATE_PERCENT`, mais ce sont deux notions distinctes : l'une gradue une sténose,
# l'autre décide d'opérer. Les garder séparés permet d'en réviser une sans l'autre.
SURGERY_PERCENT = 50.0


def worst_side(right_percent: float, left_percent: float) -> tuple[Side, float]:
    """Le côté le plus serré et son pourcentage. À égalité : la droite.

    La convention d'égalité vient du worker et est conservée telle quelle ; elle est
    arbitraire et devrait être confirmée par le médecin en charge du projet.
    """
    if right_percent >= left_percent:
        return "right", right_percent
    return "left", left_percent


def surgery_indicated(nascet_percent: float) -> bool:
    """Indication chirurgicale au seuil NASCET retenu."""
    return nascet_percent >= SURGERY_PERCENT


@dataclasses.dataclass(frozen=True)
class Recommendation:
    """Ce qui est recommandé, et sur quel côté. La phrase destinée au médecin se
    fabrique dans l'adaptateur : le domaine décide, il ne rédige pas."""

    action: Literal["surgery", "monitoring"]
    side: Side
    nascet_percent: float


def recommend(right_percent: float, left_percent: float) -> Recommendation:
    """Conduite à tenir à partir des deux pourcentages NASCET."""
    side, worst = worst_side(right_percent, left_percent)
    return Recommendation(
        action="surgery" if surgery_indicated(worst) else "monitoring",
        side=side,
        nascet_percent=worst,
    )
