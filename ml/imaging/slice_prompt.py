"""Une coupe, désignée par son SOPInstanceUID, préparée pour un modèle d'invite.

Trois choses, et rien d'autre : retrouver le fichier, le rendre en 8 bits comme l'écran le
montre, et encoder un masque booléen en RLE. La segmentation elle-même vit dans
`ml/models/medsam2.py` ; la couche HTTP dans `ml/app/main.py`.
"""

from __future__ import annotations

import dataclasses
import logging
import pathlib

import numpy as np
import pydicom

from .dicom_volume import to_hu

logger = logging.getLogger("deepbridge.ml")

# Fenêtrage vasculaire — les MÊMES valeurs que le préréglage « Angio » du viewer
# (frontend/src/components/viewer/DicomViewer.tsx : ww 800, wc 300).
#
# Ce choix n'est pas cosmétique : il décide de ce que le modèle voit. Le médecin clique sur
# une image fenêtrée à 800/300, et le modèle doit segmenter CETTE image. Un fenêtrage
# différent ici ferait travailler l'un et l'autre sur deux images distinctes, et le masque
# rendu ne correspondrait pas à ce qui a été désigné.
WINDOW_WIDTH = 800.0
WINDOW_CENTER = 300.0


class SliceNotFound(LookupError):
    """Aucune coupe de cette série ne porte ce SOPInstanceUID."""


def find_slice(series_path: str | pathlib.Path, sop_instance_uid: str) -> pathlib.Path:
    """Le fichier de la coupe visée.

    Les en-têtes sont lus sans les pixels et la recherche s'arrête au premier candidat :
    une série cervicale compte plus de mille coupes, et l'invite doit répondre au clic.
    """
    directory = pathlib.Path(series_path)
    if not directory.is_dir():
        raise SliceNotFound(f"Série introuvable : {directory}")

    for f in sorted(directory.rglob("*.dcm")):
        ds = pydicom.dcmread(f, stop_before_pixels=True)
        if str(getattr(ds, "SOPInstanceUID", "")) == sop_instance_uid:
            return f

    raise SliceNotFound(
        f"Aucune coupe de {directory.name} ne porte le SOPInstanceUID {sop_instance_uid}")


def to_8bit(hu: np.ndarray, width: float = WINDOW_WIDTH,
            center: float = WINDOW_CENTER) -> np.ndarray:
    """Unités Hounsfield -> niveaux de gris 8 bits, par le fenêtrage vasculaire."""
    low = center - width / 2.0
    clipped = np.clip((hu - low) / width, 0.0, 1.0)
    return (clipped * 255.0).astype(np.uint8)


def load_slice_8bit(series_path: str | pathlib.Path, sop_instance_uid: str) -> np.ndarray:
    """La coupe visée, en 8 bits, prête pour le modèle."""
    ds = pydicom.dcmread(find_slice(series_path, sop_instance_uid))
    return to_8bit(to_hu(ds))


def encode_rle(mask: np.ndarray) -> list[int]:
    """Masque booléen -> longueurs alternées, EN COMMENÇANT PAR LE FOND.

    La première longueur compte donc des pixels à 0, quitte à valoir 0 elle-même quand le
    masque commence plein. Cette convention est celle du contrat `SegmentPromptResponse`,
    et le décodeur du navigateur la suit : un décodeur qui suppose l'inverse rend le masque
    en NÉGATIF, ce qui ne lève aucune erreur et se voit à peine sur une petite structure.

    Parcours en ordre C, ligne par ligne. Sans cet encodage, un masque 512×512 ferait
    262 144 entiers dans un JSON, à chaque clic.
    """
    flat = np.asarray(mask, dtype=bool).ravel(order="C")
    if flat.size == 0:
        return []

    # Indices où la valeur change, bornes comprises : les différences successives sont les
    # longueurs des plages.
    changes = np.flatnonzero(np.diff(flat))
    bornes = np.concatenate(([-1], changes, [flat.size - 1]))
    longueurs = np.diff(bornes).tolist()

    # `longueurs` commence par la plage de flat[0]. Si celle-ci est du PREMIER PLAN, on
    # préfixe un 0 : le contrat impose de commencer par le fond.
    return ([0] + longueurs) if flat[0] else longueurs


def decode_rle(rle: list[int], rows: int, columns: int) -> np.ndarray:
    """Réciproque d'`encode_rle`. Sert les tests d'aller-retour, et la relecture."""
    flat = np.zeros(rows * columns, dtype=bool)
    position, valeur = 0, False
    for longueur in rle:
        if valeur:
            flat[position:position + longueur] = True
        position += longueur
        valeur = not valeur
    return flat.reshape(rows, columns)


# ── Propagation en z : la série, dans l'ordre où le viewer la montre ─────────


@dataclasses.dataclass(frozen=True)
class SliceRef:
    """Une coupe repérée par ses en-têtes, sans ses pixels."""
    path: pathlib.Path
    sop_instance_uid: str
    z: float | None
    instance_number: int


def index_series(series_path: str | pathlib.Path) -> list[SliceRef]:
    """Les coupes de la série, DANS L'ORDRE OÙ LE VIEWER LES MONTRE.

    Cet ordre n'est pas un détail : c'est lui qui définit « la coupe suivante » pour la
    propagation. Il reproduit exactement celui de `ManifestDatasetCatalog.GetSeriesIndex`
    côté .NET — tri sur la position anatomique quand TOUTES les coupes en portent une,
    sinon sur `InstanceNumber`. Trier autrement ici ferait propager le modèle dans une
    direction différente de celle que le médecin voit défiler, sans qu'aucune erreur ne
    le dise.

    Jamais sur le nom de fichier : `<préfixe>.1.dcm`, `.10`, `.100` se suivent
    lexicographiquement, et les coupes seraient mélangées.

    Recherche récursive, comme côté .NET : le corpus CHU Nice est extrait avec des
    sous-dossiers intermédiaires que le manifeste n'expose pas.

    Coût mesuré : 0,77 s pour les 1 230 coupes d'une série cervicale — les pixels ne sont
    pas lus, et seuls trois tags le sont. C'est négligeable devant les ~3 s par coupe de
    la propagation, donc l'index se refait à chaque appel plutôt que de se mettre en
    cache et de devoir s'invalider.
    """
    directory = pathlib.Path(series_path)
    if not directory.is_dir():
        raise SliceNotFound(f"Série introuvable : {directory}")

    refs: list[SliceRef] = []
    for f in directory.rglob("*.dcm"):
        try:
            ds = pydicom.dcmread(
                f, stop_before_pixels=True,
                specific_tags=["SOPInstanceUID", "InstanceNumber", "ImagePositionPatient"])
        except Exception:                              # noqa: BLE001
            # Le répertoire contient aussi des `.tmp` et des fichiers illisibles. Une
            # coupe qu'on ne sait pas lire est écartée, pas fatale — même posture que
            # l'index .NET.
            logger.debug("Coupe ignorée à l'indexation : %s", f)
            continue
        uid = str(getattr(ds, "SOPInstanceUID", ""))
        if not uid:
            continue
        position = getattr(ds, "ImagePositionPatient", None)
        refs.append(SliceRef(
            path=f,
            sop_instance_uid=uid,
            z=float(position[2]) if position is not None and len(position) >= 3 else None,
            instance_number=int(getattr(ds, "InstanceNumber", 0) or 0),
        ))

    if refs and all(r.z is not None for r in refs):
        refs.sort(key=lambda r: r.z)                   # type: ignore[arg-type,return-value]
    else:
        refs.sort(key=lambda r: r.instance_number)
    return refs


def load_slice_window(
    series_path: str | pathlib.Path,
    sop_instance_uid: str,
    slice_count: int,
    backward: bool = False,
) -> tuple[list[SliceRef], list[np.ndarray], int]:
    """La coupe d'invite et ses `slice_count` voisines, en 8 bits, prêtes pour le modèle.

    Rend la fenêtre de coupes, leurs images, et l'INDICE de la coupe d'invite dans cette
    fenêtre. Seule la fenêtre est lue : une série cervicale compte plus de mille coupes,
    et charger le volume entier pour en propager dix-sept ferait payer la mémoire de
    l'analyse complète pour un geste de correction.

    La coupe d'invite est comprise dans la fenêtre — le modèle a besoin de la voir, et le
    masque qu'il y rend est celui du clic.
    """
    refs = index_series(series_path)
    position = next(
        (i for i, r in enumerate(refs) if r.sop_instance_uid == sop_instance_uid), None)
    if position is None:
        raise SliceNotFound(
            f"Aucune coupe de {pathlib.Path(series_path).name} ne porte le "
            f"SOPInstanceUID {sop_instance_uid}")

    if backward:
        window = refs[max(0, position - slice_count):position + 1]
        prompt_index = len(window) - 1
    else:
        window = refs[position:position + slice_count + 1]
        prompt_index = 0

    images = [to_8bit(to_hu(pydicom.dcmread(r.path))) for r in window]
    return window, images, prompt_index
