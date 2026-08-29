"""Le registre des modèles : une entrée par modèle, un seul endroit.

Le même modèle était auparavant décrit à trois endroits — les variantes servies au
backend, la table de téléchargement, la liste des tâches — et un oubli ne se voyait qu'à
l'exécution. Ajouter un modèle, désormais : un `ModelSpec` ici, un adaptateur à côté.

Bibliothèque standard uniquement : ce module décrit, il n'exécute pas.
"""

from __future__ import annotations

import dataclasses
import os
import pathlib

MODELS_DIR = "/data/models"       # tel que monté dans le worker (lecture seule)


@dataclasses.dataclass(frozen=True)
class Download:
    """Comment obtenir des poids. `None` dans un `ModelSpec` = non téléchargeable."""

    url: str
    size: int                      # octets annoncés par la source ; un écart interrompt
    license: str
    source: str


@dataclasses.dataclass(frozen=True)
class ModelSpec:
    """Tout ce que le projet sait d'un modèle, en un seul objet."""

    name: str                      # clé unique du registre
    family: str                    # totalsegmentator | medsam2 | yolo
    role: str                      # ce qu'il fait, en une ligne
    weights: str | None            # chemin attendu ; None = poids embarqués ou téléchargés par la lib
    filename: str | None           # nom du fichier sous models/ ; None si pas de fichier propre
    download: Download | None      # None = rien à télécharger
    consumer: str                  # qui le lit — pour savoir ce qu'on casse en le retirant
    note: str
    variant: str | None = None     # nom exposé au backend via `model_variant`, si applicable

    @property
    def downloadable(self) -> bool:
        return self.download is not None


REGISTRY: dict[str, ModelSpec] = {
    "totalseg-base": ModelSpec(
        name="totalseg-base",
        family="totalsegmentator",
        role="segmentation 3D des carotides primitives et internes, deux tâches",
        weights=None,
        filename=None,
        download=None,
        consumer="ml/measurement/, ml/tools/totalseg.py, notebooks 02 à 07",
        note="Les poids sont téléchargés par TotalSegmentator lui-même à la première "
             "inférence. Aucune classe pour la carotide EXTERNE : c'est la cause du trou "
             "à la bifurcation.",
        variant="base",
    ),
    "totalseg-finetuned": ModelSpec(
        name="totalseg-finetuned",
        family="totalsegmentator",
        role="idem, affiné sur le corpus CHU Nice",
        weights=f"{MODELS_DIR}/totalseg_chu_nice.pt",
        filename="totalseg_chu_nice.pt",
        download=None,
        consumer="ml/app/main.py, variante `finetuned`",
        note="N'EXISTE PAS ENCORE : il faudrait d'abord des masques corrigés à la main. "
             "Tant que le fichier est absent, le worker replie sur `base` en le disant.",
        variant="finetuned",
    ),
    "medsam2": ModelSpec(
        name="medsam2",
        family="medsam2",
        role="segmentation interactive 2D, guidée par points, UNE coupe à la fois",
        weights=f"{MODELS_DIR}/medsam2.pt",
        filename="medsam2.pt",
        download=Download(
            url="https://huggingface.co/wanglab/MedSAM2/resolve/main/MedSAM2_latest.pt",
            size=156040129,
            license="CC-BY-SA-4.0",
            source="wanglab/MedSAM2 (Hugging Face) — arXiv:2504.03600",
        ),
        consumer="ml/app/main.py, POST /segment/prompt",
        note="Ne mesure aucun diamètre et ne remplace pas TotalSegmentator. Sert la "
             "correction humaine, qui prépare les étiquettes manquantes.",
    ),
    "medsam2-ct-lesion": ModelSpec(
        name="medsam2-ct-lesion",
        family="medsam2",
        role="variante MedSAM2 affinée sur des lésions CT",
        weights=f"{MODELS_DIR}/medsam2_ct_lesion.pt",
        filename="medsam2_ct_lesion.pt",
        download=Download(
            url="https://huggingface.co/wanglab/MedSAM2/resolve/main/MedSAM2_CTLesion.pt",
            size=156041079,
            license="CC-BY-SA-4.0",
            source="wanglab/MedSAM2 (Hugging Face)",
        ),
        consumer="aucun pour l'instant",
        note="Affinée sur des lésions, pas sur des vaisseaux. À évaluer avant usage.",
    ),
    "yolo11n": ModelSpec(
        name="yolo11n",
        family="yolo",
        role="détection 2D par coupe : sépare et NOMME deux vaisseaux voisins",
        weights=None,
        filename="yolo11n.pt",
        download=None,
        consumer="ml/tools/yolo_dataset.py, notebook 07",
        note="Poids COCO téléchargés par ultralytics, puis affinés sur le corpus. Une "
             "boîte ne donne pas un diamètre : YOLO individue, il ne mesure pas. "
             "ultralytics est sous AGPL-3.0, à trancher avant intégration au worker.",
    ),
}

# Ce que le projet ne peut PAS fournir, et pourquoi — à relire avant de le chercher.
UNAVAILABLE = """\
MFSD-UNet (Xie et al., Quant Imaging Med Surg 2025, PMC11994491)
  Segmente SIX classes carotidiennes, dont RECA et LECA — la carotide EXTERNE, que
  TotalSegmentator n'a pas et dont l'absence cause le trou à la bifurcation.
  Ni code, ni poids, ni données : entraîné sur 214 CTA privées de deux hôpitaux de
  Nantong, sans section de disponibilité. Rien à télécharger.

Aucun modèle public ne fournit à ce jour la classe carotide externe sur CTA. Peupler
ECA_* passe donc par l'annotation manuelle (ml/tools/annotation_kit.py), 20 à 30 cas,
cf. docs/reperage-yolo.md §6."""


def by_variant() -> dict[str, ModelSpec]:
    """Les modèles exposés au backend par leur `model_variant`."""
    return {s.variant: s for s in REGISTRY.values() if s.variant}


def downloadable() -> dict[str, ModelSpec]:
    return {n: s for n, s in REGISTRY.items() if s.downloadable}


def resolve_variant(variant: str) -> tuple[str, list[str]]:
    """Rend (variante réellement utilisable, avertissements).

    Replier n'est pas le problème, replier en silence l'est : une comparaison base /
    finetuné afficherait deux colonnes identiques sans que rien ne l'explique.
    """
    warnings: list[str] = []
    variants = by_variant()
    spec = variants.get(variant)
    if spec is None:
        warnings.append(f"Modèle inconnu '{variant}', repli sur 'base'.")
        return "base", warnings
    if spec.weights is not None and not os.path.exists(spec.weights):
        warnings.append(
            f"Poids '{spec.weights}' introuvables pour la variante '{variant}' : "
            f"repli sur le modèle de base. Les résultats ne reflètent PAS le finetuning."
        )
        return "base", warnings
    return variant, warnings


def label(variant: str) -> str:
    """Libellé lisible d'une variante, pour le rapport médecin."""
    spec = by_variant().get(variant)
    if spec is None:
        return variant
    suffix = " (finetuné CHU Nice)" if spec.variant == "finetuned" else " (base)"
    return f"TotalSegmentator{suffix}"


def local_path(name: str, root: pathlib.Path | None = None) -> pathlib.Path:
    """Où le fichier de poids est attendu. `root` remplace `/data/models` sur l'hôte."""
    spec = REGISTRY[name]
    if spec.filename is None:
        raise ValueError(f"{name} n'a pas de fichier de poids propre")
    return (root / spec.filename) if root else pathlib.Path(spec.weights or
                                                            f"{MODELS_DIR}/{spec.filename}")
