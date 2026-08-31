"""Une coupe, désignée par son SOPInstanceUID, préparée pour un modèle d'invite.

Trois choses, et rien d'autre : retrouver le fichier, le rendre en 8 bits comme l'écran le
montre, et encoder un masque booléen en RLE. La segmentation elle-même vit dans
`ml/models/medsam2.py` ; la couche HTTP dans `ml/app/main.py`.
"""

from __future__ import annotations

import pathlib

import numpy as np
import pydicom

from .dicom_volume import to_hu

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

    for f in sorted(directory.glob("*.dcm")):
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
