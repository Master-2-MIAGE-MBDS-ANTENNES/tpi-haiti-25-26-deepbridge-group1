"""Couche domaine : les règles métier de DeepBridge, et rien d'autre.

Bibliothèque standard uniquement — ni FastAPI, ni numpy, ni disque, ni réseau. C'est ce
qui permet au worker `ml/app/` et à l'outillage `ml/tools/` d'en dépendre tous les deux
sans dépendre l'un de l'autre. Un seuil clinique qui change se change ici, une fois.
"""

from .decision import (
    SURGERY_PERCENT,
    Recommendation,
    recommend,
    surgery_indicated,
    worst_side,
)
from .stenosis import (
    MODERATE_PERCENT,
    SEVERE_PERCENT,
    StenosisAssessment,
    assess,
    ecst,
    nascet,
    severity,
)

__all__ = [
    "nascet", "ecst", "severity", "MODERATE_PERCENT", "SEVERE_PERCENT",
    "worst_side", "surgery_indicated", "SURGERY_PERCENT",
    "StenosisAssessment", "assess", "Recommendation", "recommend",
]
