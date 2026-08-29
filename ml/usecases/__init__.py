"""Couche cas d'usage : ce que l'application fait, indépendamment de qui le demande.

Un cas d'usage ignore HTTP, FastAPI, pydantic et le système de fichiers. Il reçoit une
commande, appelle le domaine et les ports, et rend une entité ou lève une erreur métier.

Dépendances autorisées : `domain` et les ports de `measurement`. Jamais `app`.
"""

from .analyze_carotid import (
    AnalysisCommand,
    AnalyzeCarotid,
    CarotidAnalysis,
    MeasurementRefused,
    SeriesUnavailable,
)

__all__ = ["AnalyzeCarotid", "AnalysisCommand", "CarotidAnalysis",
           "SeriesUnavailable", "MeasurementRefused"]
