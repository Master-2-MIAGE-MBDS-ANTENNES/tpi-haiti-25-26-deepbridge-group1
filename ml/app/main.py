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

import contextlib
import json
import logging
import os
import pathlib
import threading
from datetime import UTC, datetime
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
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
# Le commit épinglé dans ml/requirements.txt, et la variante qu'attend le checkpoint.
# Consigné dans la réponse : un masque corrigé doit pouvoir être rattaché au modèle qui
# l'a produit, des mois plus tard.
MEDSAM2_VERSION = "MedSAM2 @332f30d — SAM2.1 hiera_tiny 512"

# Un seul travail lourd à la fois dans CE worker, et il DIT lequel.
#
# L'arbitrage est décidé ici et pas dans l'API, parce que c'est ce processus qui détient
# la mémoire. L'API connaît l'état des analyses en base, mais entre sa vérification et
# l'appel, une analyse peut démarrer : seul le worker peut répondre sans course.
#
# Les mesures qui motivent ce garde-fou : une analyse complète a été relevée jusqu'à
# 7,65 Go, une propagation atteint 2,04 Go à son plafond, et le conteneur en a 8. La
# somme ne passe pas — et ce qui serait tué, c'est l'analyse, c'est-à-dire le
# livrable clinique, pour un geste de confort.
#
# Le nom du détenteur est porté avec le verrou parce que le refus l'affiche. Un message
# qui dirait toujours « une analyse est en cours » mentirait dès qu'une propagation tient
# la mémoire, et enverrait chercher la mauvaise cause.
_HEAVY_WORK = threading.Lock()
_HEAVY_WORK_HOLDER = "un travail"


@contextlib.contextmanager
def heavy_work(label: str, *, wait: bool):
    """Réserve la mémoire du worker pour `label`, ou dit qui la détient déjà.

    `wait=True` pour l'analyse : c'est le livrable clinique, elle patiente plutôt que
    d'échouer. `wait=False` pour les gestes de correction : le médecin préfère un refus
    immédiat et lisible à une requête qui pend sans rien dire.
    """
    global _HEAVY_WORK_HOLDER
    if not _HEAVY_WORK.acquire(blocking=wait):
        # 409 et non 503 : le service marche, c'est l'état du moment qui s'y oppose. Le
        # médecin peut réessayer dans un instant, et le message dit quoi attendre.
        raise HTTPException(
            status_code=409,
            detail=f"Le worker est occupé — {_HEAVY_WORK_HOLDER} détient sa mémoire. "
                   f"« {label} » partagerait cette mémoire et ferait tuer les deux. "
                   "Réessayer une fois le travail en cours terminé.")
    _HEAVY_WORK_HOLDER = label
    try:
        yield
    finally:
        _HEAVY_WORK_HOLDER = "un travail"
        _HEAVY_WORK.release()

_MEDSAM2: MedSAM2 | None = None


def medsam2() -> MedSAM2:
    """L'instance PARTAGÉE. Le prédicteur y reste résident d'une invite à l'autre.

    Reconstruite si le chemin des poids a changé : les tests remplacent `MEDSAM2_WEIGHTS`
    par monkeypatch, et une instance capturée au chargement leur rendrait l'ancien chemin.
    """
    global _MEDSAM2
    if _MEDSAM2 is None or _MEDSAM2.weights != MEDSAM2_WEIGHTS:
        _MEDSAM2 = MedSAM2(MEDSAM2_WEIGHTS)
    return _MEDSAM2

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
    right_carotid: StenosisResult | None
    left_carotid: StenosisResult | None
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


# Plafond de la propagation, en coupes après celle de l'invite.
#
# L'interruption la plus longue relevée sur le corpus fait 17 coupes ; le plafond doit
# donc la couvrir, sinon la fonction s'arrête au milieu du défaut qu'elle vise. 32 laisse
# de la marge sans ouvrir la porte à une propagation sur les 1 230 coupes de la série.
#
# MESURÉ à ce plafond, sur l'analyse 790b617c : 33 coupes en 28,7 s, pointe du conteneur
# à 2,04 Go contre 1,18 au repos. C'est le plafond qui borne cette pointe — sans lui,
# l'état d'inférence grandirait avec la fenêtre demandée.
MAX_PROPAGATION_SLICES = 32


class SegmentPropagateRequest(BaseModel):
    """Une invite sur UNE coupe, un masque sur toute une fenêtre de coupes.

    La direction est celle de l'index de série — l'ordre exact dans lequel le viewer fait
    défiler les coupes (`ManifestDatasetCatalog`, tri sur la position anatomique). Le
    médecin propage donc dans le sens où il fait défiler, et non dans un ordre de fichiers
    qu'il ne voit pas.
    """
    series_path: str = Field(..., description="Répertoire de série monté sous /data")
    sop_instance_uid: str = Field(..., description="Coupe de l'invite, par son SOPInstanceUID")
    segment_index: int = Field(1, ge=1, description="Segment à écrire dans le masque")
    points: list[PromptPoint] = Field(default_factory=list)
    box: list[int] | None = Field(
        None, description="[x0, y0, x1, y1] en pixels de la coupe, optionnel",
    )
    direction: Literal["forward", "backward"] = Field(
        "forward", description="Sens de propagation dans l'index de série")
    slice_count: int = Field(
        16, ge=1, le=MAX_PROPAGATION_SLICES,
        description="Nombre de coupes à propager APRÈS celle de l'invite")


class PropagatedSlice(BaseModel):
    """Le masque d'une coupe, DÉSIGNÉ PAR SON UID et non par un rang.

    Le rang obligerait le navigateur à refaire l'arithmétique de la fenêtre pour savoir
    quelle coupe recevoir quel masque ; une divergence d'un cran décalerait tous les
    masques sans lever d'erreur. L'UID ne se décale pas.
    """
    sop_instance_uid: str
    rows: int
    columns: int
    rle: list[int] = Field(..., description="Longueurs alternées, en commençant par 0")


class SegmentPropagateResponse(BaseModel):
    segment_index: int
    slices: list[PropagatedSlice]
    model: str
    model_version: str


def medsam2_pret() -> tuple[bool, str]:
    """Le modèle est-il utilisable ? Rend aussi la RAISON quand il ne l'est pas —
    c'est elle que le frontend affiche, plutôt qu'un « indisponible » opaque."""
    # MEDSAM2_WEIGHTS est lu ICI, à l'appel, et non capturé au chargement : les tests
    # le remplacent par monkeypatch sur ce module.
    pret, motif = medsam2().available()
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

    # Le verrou est PRIS, et pas seulement consulté : entre un test et l'inférence, une
    # analyse peut démarrer. Un clic coûte peu, mais le tenir protège aussi l'analyse qui
    # arriverait au milieu.
    with heavy_work("une invite MedSAM2", wait=False):
        return _segment_prompt(req)


def _segment_prompt(req: SegmentPromptRequest) -> SegmentPromptResponse:
    """Le corps de l'invite. Séparé pour que le verrou tienne sur tout, sans indenter."""
    from imaging import slice_prompt

    try:
        image = slice_prompt.load_slice_8bit(req.series_path, req.sop_instance_uid)
    except slice_prompt.SliceNotFound as exc:
        # 404 : la coupe demandée n'existe pas. Distinct d'une invite mal formée (422) et
        # d'un modèle absent (501) — trois causes, trois codes, sinon le frontend ne peut
        # pas dire au médecin laquelle le concerne.
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    # Le contrat parle de points POSITIFS ou négatifs ; SAM attend 1 ou 0. La
    # traduction se fait ici, à la frontière, et pas dans l'adaptateur.
    points = [(p.x, p.y, 1 if p.positive else 0) for p in req.points]
    try:
        masque = medsam2().segment_slice(image, points=points, box=req.box)
    except ValueError as exc:                    # invite vide
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:                     # noqa: BLE001
        logger.exception("MedSAM2 : inférence en échec sur %s", req.sop_instance_uid)
        raise HTTPException(
            status_code=500,
            detail=f"Inférence MedSAM2 en échec : {type(exc).__name__} — {exc}") from exc

    rows, columns = masque.shape
    return SegmentPromptResponse(
        sop_instance_uid=req.sop_instance_uid,
        rows=int(rows), columns=int(columns),
        segment_index=req.segment_index,
        rle=slice_prompt.encode_rle(masque),
        model="MedSAM2",
        model_version=MEDSAM2_VERSION,
    )


@app.post("/segment/propagate", response_model=SegmentPropagateResponse)
def segment_propagate(req: SegmentPropagateRequest) -> SegmentPropagateResponse:
    """Un clic, dix-sept coupes — le décrochage à la bifurcation en un geste.

    C'est le prédicteur VIDÉO qui travaille, pas une boucle sur `/segment/prompt` : il
    garde une mémoire d'une coupe à l'autre, et rend des contours plus réguliers que des
    invites indépendantes (docs/medsam2-suite.md §4).

    Le masque de la coupe d'invite est rendu lui aussi : c'est celui du clic, et le
    navigateur n'a pas à le demander deux fois.
    """
    pret, raison = medsam2_pret()
    if not pret:
        raise HTTPException(status_code=501, detail=f"MedSAM2 indisponible — {raison}")

    # Une propagation, c'est 2 Go et une demi-minute au plafond. Une analyse a été
    # mesurée à 7,65 Go dans un conteneur de 8 : l'addition ne passe pas.
    with heavy_work("une propagation MedSAM2", wait=False):
        return _segment_propagate(req)


def _segment_propagate(req: SegmentPropagateRequest) -> SegmentPropagateResponse:
    """Le corps de la propagation. Séparé pour que le verrou tienne sur tout."""
    from imaging import slice_prompt

    try:
        window, images, prompt_index = slice_prompt.load_slice_window(
            req.series_path, req.sop_instance_uid, req.slice_count,
            backward=req.direction == "backward")
    except slice_prompt.SliceNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    points = [(p.x, p.y, 1 if p.positive else 0) for p in req.points]
    try:
        masques = medsam2().propagate_slices(
            images, prompt_index, points=points, box=req.box,
            backward=req.direction == "backward")
    except ValueError as exc:                    # invite vide, coupe hors fenêtre
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:                     # noqa: BLE001
        logger.exception("MedSAM2 : propagation en échec depuis %s", req.sop_instance_uid)
        raise HTTPException(
            status_code=500,
            detail=f"Propagation MedSAM2 en échec : {type(exc).__name__} — {exc}") from exc

    # Les coupes que la propagation n'a pas atteintes sont OMISES, pas rendues vides. Un
    # masque vide effacerait ce que le médecin a déjà corrigé sur cette coupe.
    slices = [
        PropagatedSlice(
            sop_instance_uid=ref.sop_instance_uid,
            rows=int(masque.shape[0]), columns=int(masque.shape[1]),
            rle=slice_prompt.encode_rle(masque),
        )
        for ref, masque in zip(window, masques, strict=True) if masque is not None
    ]
    return SegmentPropagateResponse(
        segment_index=req.segment_index,
        slices=slices,
        model="MedSAM2",
        model_version=MEDSAM2_VERSION,
    )


def _rationale(result: CarotidAnalysis) -> str:
    """La phrase destinée au médecin. C'est de la présentation, donc c'est ici."""
    reco = result.recommendation
    graded = result.right if reco.side == "right" else result.left
    side_label = "droite" if reco.side == "right" else "gauche"
    advice = "chirurgie recommandée" if reco.action == "surgery" else "surveillance recommandée"
    if graded is None:
        return f"Carotide {side_label} non mesurable — {advice}."
    return (f"Sténose {stenosis.severity_label(graded.severity)} à {reco.nascet_percent}% (NASCET) "
            f"sur la carotide {side_label}, {advice}.")


def _side_report(a: stenosis.StenosisAssessment | None) -> str:
    if a is None:
        return "non mesurée"
    return f"{a.nascet_percent}% NASCET ({stenosis.severity_label(a.severity)})"


def _report(result: CarotidAnalysis, model_used: str) -> str:
    advice = "chirurgie" if result.recommendation.action == "surgery" else "surveillance"
    return (f"## Rapport d'analyse\n\n"
            f"- Carotide droite : {_side_report(result.right)}\n"
            f"- Carotide gauche : {_side_report(result.left)}\n\n"
            f"**Conduite proposée :** {advice}.\n\n"
            f"_Modèle : {MODELS[model_used]['label']} — mesure : {MEASURER.name}._")


@app.post("/analyze", response_model=AnalysisResult)
def analyze(req: AnalyzeRequest) -> AnalysisResult:
    """Adaptateur HTTP : traduire la requête, appeler le cas d'usage, traduire le résultat.

    Aucune règle clinique ici. Les seuils sont dans `domain/`, l'enchaînement dans
    `usecases/`, la façon de mesurer derrière un port. Cette fonction ne fait que parler
    HTTP — y compris pour les erreurs, qui arrivent en exceptions métier.

    Le verrou tenu pendant tout le corps fait refuser les gestes MedSAM2 : ils
    partageraient une mémoire qui manque déjà. Voir `heavy_work`. L'analyse ATTEND son
    tour plutôt que d'échouer — elle est le livrable clinique, une correction ne l'est
    pas.
    """
    with heavy_work("une analyse", wait=True):
        return _analyze(req)


def _analyze(req: AnalyzeRequest) -> AnalysisResult:
    """Le corps de l'analyse. Séparé pour que le verrou tienne sur tout, sans indenter."""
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
        right_carotid=to_dto(result.right) if result.right else None,
        left_carotid=to_dto(result.left) if result.left else None,
        # Placeholders : à remplacer par un vrai modèle de risque une fois disponible
        success_probability=0.84,
        complication_risk=0.05,
        recommendation=result.recommendation.action,
        recommendation_rationale=_rationale(result),
        llm_report=_report(result, result.model_used),
    )


# ── Révision d'un masque, corrigée au navigateur ─────────────────────────────

def revision_directory(patient_id: str, analysis_id: str) -> pathlib.Path:
    """`/data/outputs/{patient}/analyses/{analyse}` — la MÊME composition que
    `OutputRequest.destination` côté mesure et que `OutputDirectory` côté .NET."""
    return pathlib.Path(OUTPUT_ROOT) / patient_id / "analyses" / analysis_id


def next_revision(directory: pathlib.Path) -> int:
    """Numéro de la prochaine révision. Une révision s'AJOUTE, elle ne remplace pas.

    Écraser `carotid_seg.dcm` ferait disparaître la mesure machine, et avec elle la
    seule référence permettant de dire ce que la correction a changé. Sur des données
    de santé, l'historique des corrections fait partie du dossier.
    """
    existantes = [f.name for f in directory.glob("carotid_seg.rev*.dcm")]
    numeros = [int(n) for f in existantes
               if (n := f[len("carotid_seg.rev"):-len(".dcm")]).isdigit()]
    return max(numeros, default=0) + 1


@app.post("/segment/revision")
async def segment_revision(
    analysis_id: str = Form(...),
    patient_id: str = Form(...),
    dicom_path: str = Form(...),
    author: str = Form(""),
    seg: UploadFile = File(...),
) -> dict:
    """Dépose un masque corrigé et rend la mesure REFAITE dessus.

    C'est le worker qui écrit, et non l'API : `/data/outputs` lui est monté en écriture,
    à l'API en lecture seule, et une révision est un masque. Le worker possède aussi la
    chaîne de mesure — remesurer ici évite un aller-retour et garantit que les deux
    mesures partagent le même recadrage, donc qu'elles sont comparables.

    Aucune inférence : quelques secondes, pas quelques minutes.
    """
    if not os.path.isdir(dicom_path):
        raise HTTPException(status_code=422,
                            detail=f"Série DICOM introuvable ou non lisible: {dicom_path}")
    contenu = await seg.read()
    if not contenu:
        raise HTTPException(status_code=422, detail="Le fichier de révision est vide.")

    from imaging import seg_revision

    try:
        mesures = seg_revision.measure_revision(dicom_path, contenu)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Révision illisible pour %s", analysis_id)
        raise HTTPException(
            status_code=422,
            detail=f"Révision illisible : {type(exc).__name__} — {exc}") from exc

    directory = revision_directory(patient_id, analysis_id)
    directory.mkdir(parents=True, exist_ok=True)
    numero = next_revision(directory)
    fichier = directory / f"carotid_seg.rev{numero}.dcm"
    fichier.write_bytes(contenu)

    # Le fichier seul ne dit pas qui a corrigé ni quand. Sur des données de santé, une
    # correction sans auteur ni horodatage ne vaut pas grand-chose : la provenance vit
    # dans un JSON à côté, plutôt que dans une colonne qui demanderait une migration.
    provenance = {
        "revision": numero,
        "analysis_id": analysis_id,
        "patient_id": patient_id,
        "author": author or "inconnu",
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_seg": "carotid_seg.dcm",
        "measurements": mesures,
    }
    (directory / f"carotid_seg.rev{numero}.json").write_text(
        json.dumps(provenance, ensure_ascii=False, indent=1))

    logger.info("Révision %d écrite pour l'analyse %s par %s",
                numero, analysis_id, provenance["author"])
    return {"revision": numero, "file": fichier.name,
            "author": provenance["author"], "created_at": provenance["created_at"],
            "measurements": mesures}
