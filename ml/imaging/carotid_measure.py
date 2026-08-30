"""Segmentation de secours et mesure des diamètres carotidiens.

Préfiguration de `ml/app/segmentation.py` (cf. docs/plan-implementation-segmentation.md
§5.3.2). Deux blocs :

  - `proxy_lumen_mask` : segmentation de SECOURS par seuillage HU. **Ce n'est pas la
    méthode retenue** — elle sert à exercer la chaîne de mesure quand TotalSegmentator
    n'est pas installé. Toute fonction qui l'appelle doit le signaler.
  - `diameter_profile` / `pick_diameters` : la mesure elle-même, indépendante de la façon
    dont le masque a été produit. C'est ce bloc qui survivra au branchement du vrai modèle.

Règle portée par ce module : **tout est en millimètres**. La transformée de distance reçoit
`sampling=` avec l'espacement réel, sinon les diamètres sortent en voxels — l'erreur exacte
reprochée aux promotions précédentes (docs/methode-segmentation.md §3.1).
"""

from __future__ import annotations

import dataclasses

import numpy as np
from scipy import ndimage

# Plage HU d'une lumière artérielle opacifiée. L'os cortical (> 600) est au-dessus,
# les tissus mous (< 100) en dessous. Le recouvrement avec l'os trabéculaire est réel :
# c'est la faiblesse principale de cette segmentation de secours.
LUMEN_HU = (150.0, 600.0)


def proxy_lumen_mask(volume, spacing, lumen_hu=LUMEN_HU, min_length_mm=40.0):
    """SEGMENTATION DE SECOURS — seuillage HU + filtrage morphologique.

    Retourne (masque booléen, avertissements). Garde les composantes connexes qui
    ressemblent à un vaisseau cervical : allongées en z, de section faible.

    **Ne remplace pas TotalSegmentator.** Ne distingue pas l'artère de la veine, ne nomme
    aucune structure, et confond une carotide avec une jugulaire opacifiée.
    """
    warnings = ["Masque produit par SEUILLAGE HU, pas par TotalSegmentator — "
                "illustratif, aucune valeur clinique."]
    dz, dy, dx = spacing
    lo, hi = lumen_hu
    candidate = (volume >= lo) & (volume <= hi)
    candidate = ndimage.binary_opening(candidate, np.ones((1, 3, 3)))

    labels, n = ndimage.label(candidate)
    if n == 0:
        warnings.append("Aucune composante candidate : seuils inadaptés à cette série.")
        return np.zeros_like(candidate), warnings

    voxel_mm2 = dy * dx
    keep = np.zeros(n + 1, dtype=bool)
    for lab, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None:
            continue
        length_mm = (sl[0].stop - sl[0].start) * dz
        if length_mm < min_length_mm:
            continue
        comp = labels[sl] == lab
        n_slices = int((comp.sum(axis=(1, 2)) > 0).sum())
        mean_area = comp.sum() * voxel_mm2 / max(n_slices, 1)
        if mean_area > 150.0:          # une vertèbre ou la mandibule, pas un vaisseau
            continue
        keep[lab] = True

    mask = keep[labels]
    if not mask.any():
        warnings.append("Aucune composante ne ressemble à un vaisseau cervical.")
    return mask, warnings


def split_sides(mask, patient_left_is_image_right: bool):
    """Sépare le masque en côté droit / gauche du PATIENT.

    Le partage se fait sur la ligne médiane du masque, puis l'étiquette anatomique vient de
    `ImageOrientationPatient` — jamais de la position à l'écran seule
    (docs/methode-segmentation.md §3.4).
    """
    xs = np.where(mask.any(axis=(0, 1)))[0]
    if len(xs) == 0:
        return {"right": np.zeros_like(mask), "left": np.zeros_like(mask)}
    midline = (xs.min() + xs.max()) / 2.0
    grid_x = np.arange(mask.shape[2])[None, None, :]
    low_x = mask & (grid_x < midline)      # petite abscisse = à GAUCHE de l'image
    high_x = mask & (grid_x >= midline)
    if patient_left_is_image_right:
        return {"right": low_x, "left": high_x}
    return {"right": high_x, "left": low_x}


def _z_edges(presence: np.ndarray) -> np.ndarray:
    """Coupes situées au bord d'une plage de masque : début, fin, et bords de trou."""
    edge = np.zeros(len(presence), dtype=bool)
    where_ = np.where(presence)[0]
    if not len(where_):
        return edge
    for k in where_:
        if k == 0 or not presence[k - 1] or k == len(presence) - 1 or not presence[k + 1]:
            edge[k] = True
    return edge


def diameter_profile(side_mask, spacing, edge_margin_mm: float = 3.0):
    """Diamètre de la sphère inscrite, coupe par coupe, en millimètres.

    La transformée de distance est calculée en 3D avec `sampling=spacing` : le rayon obtenu
    est une vraie distance physique, robuste à l'obliquité du vaisseau. Le diamètre d'une
    coupe est le double du rayon maximal qu'elle contient.
    """
    if not side_mask.any():
        return np.full(side_mask.shape[0], np.nan)
    out = np.full(side_mask.shape[0], np.nan)

    # La transformée rend un float64 de la TAILLE DU MASQUE : sur un volume cervical de
    # 617 coupes, 1,3 Go pour une carotide qui en occupe moins d'un centième — de quoi
    # faire tuer le conteneur. Elle est donc calculée sur la boîte englobante du masque,
    # bordée d'une couche de fond. Cette couche suffit à garantir un résultat IDENTIQUE :
    # le fond le plus proche d'un voxel du vaisseau est forcément atteint avant de sortir
    # de la boîte, puisqu'il faudrait traverser cette couche pour en sortir. Là où la
    # boîte touche le bord du volume, il n'y a pas de bordure à ajouter — le volume entier
    # se comportait déjà ainsi.
    box = tuple(slice(max(int(i[0]) - 1, 0), int(i[-1]) + 2)
                for i in (np.nonzero(side_mask.any(axis=(1, 2)))[0],
                          np.nonzero(side_mask.any(axis=(0, 2)))[0],
                          np.nonzero(side_mask.any(axis=(0, 1)))[0]))
    edt = ndimage.distance_transform_edt(side_mask[box], sampling=spacing)
    for k in range(edt.shape[0]):
        if edt[k].any():
            out[box[0].start + k] = 2.0 * float(edt[k].max())
    del edt

    # La sphère inscrite est calculée en 3D : près d'un bord du masque en z, son rayon est
    # limité par le BORD, pas par le vaisseau. C'est ce qui produisait un « diamètre » de
    # 0,60 mm sur une artère visiblement normale, juste au-dessus d'un trou de jonction —
    # et c'est aussi ce qui faussait `D_distal` au sommet du volume recadré. Ces coupes
    # sont donc déclarées non mesurables plutôt que corrigées.
    presence = side_mask.any(axis=(1, 2))
    edges = _z_edges(presence)
    rayon = max(int(round(edge_margin_mm / spacing[0])), 1)
    suspect = ndimage.binary_dilation(edges, np.ones(2 * rayon + 1, dtype=bool))
    out[suspect] = np.nan
    return out


@dataclasses.dataclass
class Diameters:
    d_stenosis: float | None
    d_distal: float | None
    d_bulb: float | None
    k_stenosis: int | None
    k_distal: int | None
    k_bulb: int | None
    warnings: list[str]


def pick_diameters(profile, z, distal_fraction=0.25, floor_mm=None) -> Diameters:
    """Choisit les trois diamètres de référence le long du profil.

    - `D_distal` : médiane sur le quart **supérieur** du segment — carotide interne distale.
    - `D_bulbe`  : maximum **sous** ce segment distal — le bulbe est le renflement.
    - `D_sténose`: minimum **entre** le bulbe et le segment distal.

    `floor_mm` (facultatif) est le diamètre en dessous duquel une mesure n'a plus de sens —
    deux voxels. Un minimum qui l'atteint est signalé comme artefact de masque.

    Ce sont des définitions cliniques traduites en règles géométriques ; elles doivent être
    **validées par le médecin en charge du projet**, au même titre que les seuils de
    gradation. Le profil complet est retourné pour que ce choix soit contestable, pas à
    croire sur parole.
    """
    warnings: list[str] = []
    valid = np.where(~np.isnan(profile))[0]
    if len(valid) < 10:
        return Diameters(None, None, None, None, None, None,
                         ["Profil trop court : moins de 10 coupes mesurables."])

    order = valid[np.argsort(z[valid])]          # du pied vers la tête
    n = len(order)
    distal = order[int(n * (1 - distal_fraction)):]
    d_distal = float(np.median(profile[distal]))
    k_distal = int(distal[len(distal) // 2])

    below = order[: int(n * (1 - distal_fraction))]
    if len(below) < 5:
        return Diameters(None, d_distal, None, None, k_distal, None,
                         warnings + ["Segment sous-distal trop court."])

    k_bulb = int(below[int(np.argmax(profile[below]))])
    d_bulb = float(profile[k_bulb])

    between = [k for k in order if z[k] > z[k_bulb] and k not in set(distal)]
    if not between:
        return Diameters(None, d_distal, d_bulb, None, k_distal, k_bulb,
                         warnings + ["Aucune coupe entre le bulbe et le segment distal."])

    k_sten = int(between[int(np.argmin(profile[between]))])
    d_sten = float(profile[k_sten])

    if d_sten >= d_distal:
        warnings.append("D_sténose ≥ D_distal : aucune sténose mesurable sur ce côté.")
    if floor_mm is not None and d_sten <= floor_mm:
        warnings.append(
            f"D_sténose ({d_sten:.2f} mm) au PLANCHER DE RÉSOLUTION (≤ {floor_mm:.2f} mm, "
            f"soit deux voxels) : c'est la signature d'un masque interrompu, pas d'une "
            f"sténose. Le NASCET calculé ici n'est pas recevable.")
    return Diameters(d_sten, d_distal, d_bulb, k_sten, k_distal, k_bulb, warnings)


# NASCET, ECST et la gradation vivent dans `ml/domain/` : ce module mesure des
# diamètres, il ne détient pas les règles cliniques. Ré-exportés ici pour que
# `cm.nascet(...)` continue de fonctionner dans les notebooks.
from domain.stenosis import ecst, nascet, severity  # noqa: E402,F401
