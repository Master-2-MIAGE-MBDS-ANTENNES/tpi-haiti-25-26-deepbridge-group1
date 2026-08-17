"""
Worker ML DeepBridge — segmentation carotidienne et mesure de sténose.

État actuel : squelette. Le calcul NASCET/ECST est réel et complet ; seule la MESURE des
diamètres est simulée (voir `measure_diameters`). L'équipe ML n'a qu'à remplacer cette
fonction par TotalSegmentator — le reste du contrat est déjà en place.

Contrat attendu par le backend .NET (voir DeepBridge.Application.Ports.IAnalysisEngine) :
    GET  /health   -> {"status": "ok"}
    POST /analyze  -> AnalysisResult (JSON snake_case)
"""

import logging
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("deepbridge.ml")

app = FastAPI(title="DeepBridge ML Worker", version="0.1.0")


# ── Contrat ──────────────────────────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    analysis_id: str
    dicom_path: str = Field(..., description="Référence de stockage fournie par l'API")


class StenosisResult(BaseModel):
    """Correspond à DeepBridge.Domain.ValueObjects.StenosisResult."""
    d_stenosis: float = Field(..., description="Diamètre au point de sténose (mm)")
    d_distal: float = Field(..., description="Diamètre distal sain (mm) — référence NASCET")
    d_bulb: float = Field(..., description="Diamètre du bulbe (mm) — référence ECST")
    nascet_percent: int
    ecst_percent: int
    severity: Literal["mild", "moderate", "severe"]


class AnalysisResult(BaseModel):
    right_carotid: StenosisResult
    left_carotid: StenosisResult
    success_probability: float
    complication_risk: float
    recommendation: str
    recommendation_rationale: str
    llm_report: str


# ── Calcul NASCET / ECST — implémentation réelle ─────────────────────────────

def nascet_percent(d_stenosis: float, d_distal: float) -> float:
    """NASCET = (1 − Dsténose / Ddistal) × 100, référence = artère distale saine."""
    if d_distal <= 0:
        raise ValueError("d_distal doit être strictement positif")
    return (1 - d_stenosis / d_distal) * 100


def ecst_percent(d_stenosis: float, d_bulb: float) -> float:
    """ECST = (1 − Dsténose / Dbulbe) × 100, référence = diamètre estimé du bulbe."""
    if d_bulb <= 0:
        raise ValueError("d_bulb doit être strictement positif")
    return (1 - d_stenosis / d_bulb) * 100


def severity_from_nascet(pct: float) -> Literal["mild", "moderate", "severe"]:
    """Gradation clinique usuelle. À faire valider par l'encadrant médical."""
    if pct < 50:
        return "mild"
    if pct < 70:
        return "moderate"
    return "severe"


def build_stenosis_result(d_stenosis: float, d_distal: float, d_bulb: float) -> StenosisResult:
    n = nascet_percent(d_stenosis, d_distal)
    return StenosisResult(
        d_stenosis=d_stenosis,
        d_distal=d_distal,
        d_bulb=d_bulb,
        nascet_percent=round(n),
        ecst_percent=round(ecst_percent(d_stenosis, d_bulb)),
        severity=severity_from_nascet(n),
    )


# ── Mesure des diamètres — LE POINT À REMPLACER ──────────────────────────────

def measure_diameters(dicom_path: str, side: Literal["right", "left"]) -> tuple[float, float, float]:
    """
    Renvoie (d_stenosis, d_distal, d_bulb) en millimètres pour la carotide demandée.

    STUB — valeurs fixes, le DICOM n'est pas lu.

    À implémenter par l'équipe ML :
      1. charger la série DICOM depuis `dicom_path` (volume partagé, /app/uploads/…)
      2. segmenter les carotides avec TotalSegmentator
      3. extraire la ligne centrale, mesurer les diamètres au point de sténose,
         en distal sain et au bulbe
      4. renvoyer les trois diamètres — le reste du fichier n'a pas à changer
    """
    logger.warning("measure_diameters: STUB actif, le DICOM %s n'est pas lu", dicom_path)
    return (2.1, 5.2, 6.1) if side == "right" else (3.9, 5.1, 6.0)


# ── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "stub": True}


@app.post("/analyze", response_model=AnalysisResult)
def analyze(req: AnalyzeRequest) -> AnalysisResult:
    logger.info("Analyse %s — dicom_path=%s", req.analysis_id, req.dicom_path)

    # Le worker partage le volume dicom_uploads avec l'API. Une fois le stub remplacé,
    # cette vérification doit devenir bloquante.
    if not os.path.exists(req.dicom_path):
        logger.warning("Chemin introuvable: %s (toléré tant que le stub est actif)", req.dicom_path)

    try:
        right = build_stenosis_result(*measure_diameters(req.dicom_path, "right"))
        left = build_stenosis_result(*measure_diameters(req.dicom_path, "left"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    worst = max(right.nascet_percent, left.nascet_percent)
    surgery = worst >= 50
    side_label = "droite" if right.nascet_percent >= left.nascet_percent else "gauche"

    return AnalysisResult(
        right_carotid=right,
        left_carotid=left,
        # Placeholders : à remplacer par un vrai modèle de risque une fois disponible
        success_probability=0.84,
        complication_risk=0.05,
        recommendation="surgery" if surgery else "monitoring",
        recommendation_rationale=(
            f"Sténose {right.severity if side_label == 'droite' else left.severity} "
            f"à {worst}% (NASCET) sur la carotide {side_label}, "
            f"{'chirurgie recommandée' if surgery else 'surveillance recommandée'}."
        ),
        llm_report=(
            f"## Rapport d'analyse\n\n"
            f"- Carotide droite : {right.nascet_percent}% NASCET ({right.severity})\n"
            f"- Carotide gauche : {left.nascet_percent}% NASCET ({left.severity})\n\n"
            f"**Conduite proposée :** {'chirurgie' if surgery else 'surveillance'}.\n\n"
            f"_Généré par le worker ML en mode stub — mesures non issues du DICOM._"
        ),
    )
