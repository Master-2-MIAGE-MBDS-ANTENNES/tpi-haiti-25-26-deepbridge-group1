"""
Worker ML DeepBridge — segmentation carotidienne et mesure de sténose.

État actuel : squelette. Le calcul NASCET/ECST est réel et complet ; seule la MESURE des
diamètres est simulée (voir `measure_diameters`). L'équipe ML n'a qu'à remplacer cette
fonction par TotalSegmentator — le reste du contrat est déjà en place.

Contrat attendu par le backend .NET (voir DeepBridge.Application.Ports.IAnalysisEngine) :
    GET  /health          -> {"status": "ok"}
    POST /analyze         -> AnalysisResult (JSON snake_case)
    GET  /segment/status  -> disponibilité de la segmentation interactive
    POST /segment/prompt  -> masque 2D d'une coupe, guidé par des points ou une boîte
"""

import logging
import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from domain import stenosis
from measurement import resolve_measurer
from measurement.stub import StubMeasurer
from models import MedSAM2, registry
from usecases import (
    AnalysisCommand,
    AnalyzeCarotid,
    CarotidAnalysis,
    MeasurementRefused,
    SeriesUnavailable,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("deepbridge.ml")

app = FastAPI(title="DeepBridge ML Worker", version="0.2.0")

OUTPUT_ROOT = "/data/outputs"   # seul emplacement où le worker a le droit d'écrire

# Les modèles sont décrits UNE fois, dans `ml/models/registry.py` : ce qu'ils sont, où
# vivent leurs poids, ce qu'ils ne font pas. Le worker les consomme, il ne les décrit pas.
# `resolve_model` et `MODELS` restent exposés ici : c'est la surface que le contrat et les
# tests appellent.
MEDSAM2_WEIGHTS = os.environ.get("MEDSAM2_WEIGHTS", "/data/models/medsam2.pt")

MODELS = {v: {"weights": s.weights, "label": registry.label(v)}
          for v, s in registry.by_variant().items()}

resolve_model = registry.resolve_variant


# ── Contrat ──────────────────────────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    analysis_id: str
    dicom_path: str = Field(..., description="Référence de stockage fournie par l'API")
    model_variant: Literal["base", "finetuned"] = "base"
    # Optionnel À DESSEIN. Le lot de sorties se dépose sous
    # `/data/outputs/{patient_id}/analyses/{analysis_id}/`, hiérarchie que lit
    # `AnalysisOutputEndpoints` côté .NET : sans patient, il n'y a pas d'endroit où
    # écrire. Refuser la requête pour autant priverait d'une mesure les appels d'essai,
    # qui n'ont rien à déposer. On mesure, on ne dépose pas, et on le dit.
    patient_id: str | None = None
    patient_display_name: str = ""


class StenosisResult(BaseModel):
    """Correspond à DeepBridge.Domain.ValueObjects.StenosisResult."""
    d_stenosis: float = Field(..., description="Diamètre au point de sténose (mm)")
    d_distal: float = Field(..., description="Diamètre distal sain (mm) — référence NASCET")
    d_bulb: float = Field(..., description="Diamètre du bulbe (mm) — référence ECST")
    nascet_percent: int
    ecst_percent: int
    severity: Literal["mild", "moderate", "severe"]


class AnalysisResult(BaseModel):
    model_requested: str
    model_used: str
    warnings: list[str] = []
    right_carotid: StenosisResult
    left_carotid: StenosisResult
    success_probability: float
    complication_risk: float
    recommendation: str
    recommendation_rationale: str
    llm_report: str


# ── Calcul NASCET / ECST — implémentation réelle ─────────────────────────────

# Les formules et les seuils viennent de `ml/domain/` : le worker les consomme, il ne les
# détient pas. Les alias `*_percent` conservent les noms attendus par les tests et par
# tout appelant existant.
nascet_percent = stenosis.nascet
ecst_percent = stenosis.ecst
severity_from_nascet = stenosis.severity


def to_dto(a: stenosis.StenosisAssessment) -> StenosisResult:
    """Entité du domaine -> DTO pydantic. La conversion ne va que dans ce sens."""
    return StenosisResult(
        d_stenosis=a.d_stenosis,
        d_distal=a.d_distal,
        d_bulb=a.d_bulb,
        nascet_percent=a.nascet_percent,
        ecst_percent=a.ecst_percent,
        severity=a.severity,
    )


# ── Mesure des diamètres — LE POINT À REMPLACER ──────────────────────────────

# Le mesureur est choisi UNE FOIS au démarrage, derrière le port `DiameterMeasurer`
# (voir `ml/measurement/`). Le worker ne sait plus comment un diamètre est obtenu ; il
# sait seulement à qui le demander. Brancher TotalSegmentator est désormais l'ajout d'un
# adaptateur, plus la réécriture de cette fonction.
MEASURER, MEASURER_WARNINGS = resolve_measurer()

# Racine de composition. Le cas d'usage reçoit ses trois dépendances ; il ne les
# construit pas et n'en connaît que la forme. Remplacer l'une des trois dans un test ne
# demande aucun autre changement.
ANALYZE = AnalyzeCarotid(
    measurer=MEASURER,
    resolve_model=resolve_model,
    series_exists=os.path.isdir,
    outputs_root=OUTPUT_ROOT,
)


def measure_diameters(
    dicom_path: str,
    side: Literal["right", "left"],
    variant: str = "base",
) -> tuple[float, float, float]:
    """Trois diamètres en millimètres, délégués au mesureur retenu au démarrage.

    Conservée comme façade : les appelants et les tests continuent d'utiliser ce nom.
    Pour mesurer autrement dans un test, remplacer `MEASURER` par n'importe quel objet
    respectant `DiameterMeasurer` — aucun héritage requis.
    """
    return MEASURER.measure(dicom_path, side, variant)


# ── Segmentation interactive (MedSAM2) ───────────────────────────────────────
#
# Le contrat est écrit AVANT le modèle, pour trois raisons :
#
#   1. L'image passe **par référence**, jamais en pixels. Le worker monte déjà
#      /data/dataset : lui envoyer un chemin de série et un SOPInstanceUID coûte
#      quelques octets, là où une coupe 512x512 en pèse 500 000.
#   2. L'invite et le masque sont **en coordonnées de la coupe**, pas de l'écran :
#      le zoom du navigateur n'a pas à traverser le réseau.
#   3. Le masque rendu ne concerne **qu'une coupe**. SAM et ses dérivés médicaux
#      travaillent coupe par coupe ; prétendre rendre un volume cohérent serait
#      promettre ce que le modèle ne fait pas (cf. docs/annotation-3d.md).


class PromptPoint(BaseModel):
    x: int = Field(..., description="Colonne dans la coupe, en pixels")
    y: int = Field(..., description="Ligne dans la coupe, en pixels")
    positive: bool = Field(True, description="Faux = point d'exclusion")


class SegmentPromptRequest(BaseModel):
    series_path: str = Field(..., description="Répertoire de série monté sous /data")
    sop_instance_uid: str = Field(..., description="Coupe visée, par son SOPInstanceUID")
    segment_index: int = Field(1, ge=1, description="Segment à écrire dans le masque")
    points: list[PromptPoint] = Field(default_factory=list)
    box: list[int] | None = Field(
        None, description="[x0, y0, x1, y1] en pixels de la coupe, optionnel",
    )


class SegmentPromptResponse(BaseModel):
    """Masque d'UNE coupe, encodé en RLE pour éviter un JSON de 262 144 entiers."""
    sop_instance_uid: str
    rows: int
    columns: int
    segment_index: int
    rle: list[int] = Field(..., description="Longueurs alternées, en commençant par 0")
    model: str
    model_version: str


def medsam2_pret() -> tuple[bool, str]:
    """Le modèle est-il utilisable ? Rend aussi la RAISON quand il ne l'est pas —
    c'est elle que le frontend affiche, plutôt qu'un « indisponible » opaque."""
    # MEDSAM2_WEIGHTS est lu ICI, à l'appel, et non capturé au chargement : les tests
    # le remplacent par monkeypatch sur ce module.
    pret, motif = MedSAM2(MEDSAM2_WEIGHTS).available()
    if not pret:
        return False, motif
    try:
        import torch  # noqa: F401
    except ImportError:
        return False, "torch n'est pas installé dans l'environnement du worker"
    return True, "prêt"


# ── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict:
    """`stub` a longtemps été codé en dur à True, hérité du worker bouchon. Il annonçait
    des mesures simulées alors que TotalSegmentator répondait : exactement l'information
    dont on a besoin pour ne PAS croire un résultat, rendue fausse. Elle vient désormais
    du mesureur réellement retenu au démarrage."""
    return {"status": "ok", "stub": MEASURER.name == StubMeasurer.name,
            "measurer": MEASURER.name, "warnings": MEASURER_WARNINGS}


@app.get("/segment/status")
def segment_status() -> dict:
    """Disponibilité de la segmentation interactive. Le frontend l'interroge au
    chargement : un bouton qui échoue à tous les coups ne vaut pas mieux qu'aucun."""
    pret, raison = medsam2_pret()
    return {"available": pret, "reason": raison, "model": "MedSAM2",
            "weights_path": MEDSAM2_WEIGHTS}


@app.post("/segment/prompt", response_model=SegmentPromptResponse)
def segment_prompt(req: SegmentPromptRequest) -> SegmentPromptResponse:
    pret, raison = medsam2_pret()
    if not pret:
        # 501 et non 500 : ce n'est pas une panne, c'est une fonction non installée.
        raise HTTPException(status_code=501, detail=f"MedSAM2 indisponible — {raison}")

    # À implémenter quand les poids seront en place :
    #   1. lire la coupe désignée sous req.series_path (pydicom, stop_before_pixels=False)
    #   2. normaliser en 8 bits selon un fenêtrage vasculaire
    #   3. passer l'image et l'invite au prédicteur MedSAM2
    #   4. encoder le masque rendu en RLE et le renvoyer
    raise HTTPException(
        status_code=501,
        detail="MedSAM2 : poids présents mais prédicteur non branché (main.py, segment_prompt)",
    )


def _rationale(result: CarotidAnalysis) -> str:
    """La phrase destinée au médecin. C'est de la présentation, donc c'est ici."""
    reco = result.recommendation
    graded = result.right if reco.side == "right" else result.left
    side_label = "droite" if reco.side == "right" else "gauche"
    advice = "chirurgie recommandée" if reco.action == "surgery" else "surveillance recommandée"
    return (f"Sténose {graded.severity} à {reco.nascet_percent}% (NASCET) "
            f"sur la carotide {side_label}, {advice}.")


def _report(result: CarotidAnalysis, model_used: str) -> str:
    advice = "chirurgie" if result.recommendation.action == "surgery" else "surveillance"
    return (f"## Rapport d'analyse\n\n"
            f"- Carotide droite : {result.right.nascet_percent}% NASCET ({result.right.severity})\n"
            f"- Carotide gauche : {result.left.nascet_percent}% NASCET ({result.left.severity})\n\n"
            f"**Conduite proposée :** {advice}.\n\n"
            f"_Modèle : {MODELS[model_used]['label']} — mesure : {MEASURER.name}._")


@app.post("/analyze", response_model=AnalysisResult)
def analyze(req: AnalyzeRequest) -> AnalysisResult:
    """Adaptateur HTTP : traduire la requête, appeler le cas d'usage, traduire le résultat.

    Aucune règle clinique ici. Les seuils sont dans `domain/`, l'enchaînement dans
    `usecases/`, la façon de mesurer derrière un port. Cette fonction ne fait que parler
    HTTP — y compris pour les erreurs, qui arrivent en exceptions métier.
    """
    logger.info("Analyse %s — dicom_path=%s, modèle demandé=%s",
                req.analysis_id, req.dicom_path, req.model_variant)

    try:
        result = ANALYZE(AnalysisCommand(analysis_id=req.analysis_id,
                                         dicom_path=req.dicom_path,
                                         model_variant=req.model_variant,
                                         patient_id=req.patient_id,
                                         patient_display_name=req.patient_display_name))
    except SeriesUnavailable as exc:
        logger.error("%s", exc)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MeasurementRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    warnings = list(MEASURER_WARNINGS) + result.warnings
    for w in warnings:
        logger.warning("Analyse %s: %s", req.analysis_id, w)

    return AnalysisResult(
        model_requested=result.model_requested,
        model_used=result.model_used,
        warnings=warnings,
        right_carotid=to_dto(result.right),
        left_carotid=to_dto(result.left),
        # Placeholders : à remplacer par un vrai modèle de risque une fois disponible
        success_probability=0.84,
        complication_risk=0.05,
        recommendation=result.recommendation.action,
        recommendation_rationale=_rationale(result),
        llm_report=_report(result, result.model_used),
    )
