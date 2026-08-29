#!/usr/bin/env python3
"""Rétablir la continuité d'un masque carotidien, en s'appuyant sur l'image.

**Une carotide ne s'interrompt pas.** Un masque troué est donc faux — pas incertain, faux.
Mais la cause n'est pas dans l'image : mesuré sur le corpus, le HU au milieu d'un trou est
à ~458, le vaisseau est parfaitement opacifié. **C'est l'étiquette qui manque, pas le
signal** : les réseaux de segmentation optimisent un recouvrement de voxels, une métrique
où la connexité ne pèse rien.

Ce module comble les trous en **relisant l'image**, jamais en interpolant une forme :

1. pour chaque trou, on prend le barycentre du masque juste avant et juste après ;
2. on **refuse** si ces deux extrémités sont trop écartées latéralement — c'est la
   signature d'un changement de branche (interne / externe), et reboucher fabriquerait une
   artère qui n'existe pas ;
3. on **refuse** si le trou est plus long qu'un seuil : au-delà, plus rien ne garantit
   qu'il s'agisse du même vaisseau ;
4. sinon, coupe par coupe, on repart d'une amorce interpolée et on garde la **composante
   connexe de la plage HU de la lumière** qui la contient, avec un contrôle de section.

Tout est **tout-ou-rien par trou** : un trou dont une seule coupe échoue est laissé ouvert,
pour ne pas produire un vaisseau à moitié reconstitué.

Les coupes réparées sont **marquées**. Une mesure prise dessus doit le dire : remplacer un
refus honnête par un chiffre fabriqué serait pire que le trou.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from scipy import ndimage

LUMEN_HU = (150.0, 600.0)      # lumière artérielle opacifiée (cf. carotid_measure)
MAX_GAP_MM = 15.0             # au-delà, on ne prétend plus savoir
MAX_OFFSET_MM = 4.0             # au-delà, ce n'est plus la même branche
MAX_SECTION_MM2 = 150.0        # au-delà, ce n'est plus un vaisseau cervical


@dataclasses.dataclass
class Repair:
    mask: np.ndarray                 # masque avec les trous comblés (ceux qui l'ont été)
    repaired: np.ndarray             # booléen par coupe : cette coupe vient d'une réparation
    report: list[dict]              # une entrée par trou, avec la décision et son motif

    @property
    def n_repaired(self) -> int:
        return int(self.repaired.sum())

    @property
    def warnings(self) -> list[str]:
        out = []
        for t in self.report:
            if t["decision"] == "réparé":
                out.append(f"Trou de {t['longueur_mm']:.1f} mm comblé (coupes "
                           f"{t['debut']}–{t['fin']}) — masque RÉPARÉ, non segmenté.")
            else:
                out.append(f"Trou de {t['longueur_mm']:.1f} mm NON comblé (coupes "
                           f"{t['debut']}–{t['fin']}) : {t['motif']}.")
        return out


def gaps(mask: np.ndarray) -> list[tuple[int, int]]:
    """Coupes sans masque entre la première et la dernière qui en ont un."""
    presence = mask.any(axis=(1, 2))
    where_ = np.where(presence)[0]
    if len(where_) == 0:
        return []
    out, k = [], where_[0]
    while k <= where_[-1]:
        if not presence[k]:
            start = k
            while k <= where_[-1] and not presence[k]:
                k += 1
            out.append((start, k - 1))
        else:
            k += 1
    return out


def _centroid(mask_2d: np.ndarray) -> tuple[float, float]:
    ys, xs = np.where(mask_2d)
    return float(ys.mean()), float(xs.mean())


def _composante(hu_2d: np.ndarray, seed_point: tuple[float, float], spacing,
                hu: tuple[float, float], max_section_mm2: float,
                rayon_mm: float = 3.0) -> np.ndarray | None:
    """Composante connexe de la lumière contenant l'amorce, ou la plus proche."""
    dy, dx = spacing[1], spacing[2]
    binaire = (hu_2d >= hu[0]) & (hu_2d <= hu[1])
    binaire = ndimage.binary_opening(binaire, np.ones((3, 3)))
    etiquettes, n = ndimage.label(binaire)
    if n == 0:
        return None
    y0, x0 = seed_point
    lab = etiquettes[int(round(y0)), int(round(x0))]
    if lab == 0:
        # l'amorce interpolée peut tomber juste à côté : on cherche la composante la plus
        # proche, dans un rayon serré — au-delà, ce serait un vaisseau voisin
        centres = ndimage.center_of_mass(binaire, etiquettes, range(1, n + 1))
        dists = [np.hypot((cy - y0) * dy, (cx - x0) * dx) for cy, cx in centres]
        i = int(np.argmin(dists))
        if dists[i] > rayon_mm:
            return None
        lab = i + 1
    comp = etiquettes == lab
    if comp.sum() * dy * dx > max_section_mm2:
        return None                      # os, veine jugulaire opacifiée, muscle : pas ça
    return comp


def repair(mask: np.ndarray, volume: np.ndarray, spacing,
           max_gap_mm: float = MAX_GAP_MM, max_offset_mm: float = MAX_OFFSET_MM,
           hu: tuple[float, float] = LUMEN_HU,
           max_section_mm2: float = MAX_SECTION_MM2) -> Repair:
    """Comble les trous comblables. Ne modifie jamais les voxels déjà segmentés."""
    out = mask.copy()
    repaired = np.zeros(mask.shape[0], dtype=bool)
    report: list[dict] = []
    dz, dy, dx = spacing

    for start, end in gaps(mask):
        length = (end - start + 1) * dz
        y0, x0 = _centroid(mask[start - 1])
        y1, x1 = _centroid(mask[end + 1])
        offset = float(np.hypot((y1 - y0) * dy, (x1 - x0) * dx))
        input_ = {"debut": int(start), "fin": int(end), "longueur_mm": round(length, 1),
                  "ecart_lateral_mm": round(offset, 1)}

        if length > max_gap_mm:
            report.append({**input_, "decision": "refusé",
                            "motif": f"trou trop long (> {max_gap_mm:.0f} mm)"})
            continue
        if offset > max_offset_mm:
            report.append({**input_, "decision": "refusé",
                            "motif": f"extrémités écartées de {offset:.1f} mm — "
                                     f"probable changement de branche"})
            continue

        comblees, failure = {}, None
        for k in range(start, end + 1):
            t = (k - start + 1) / (end - start + 2)
            seed_point = (y0 + t * (y1 - y0), x0 + t * (x1 - x0))
            comp = _composante(volume[k], seed_point, spacing, hu, max_section_mm2)
            if comp is None:
                failure = k
                break
            comblees[k] = comp

        if failure is not None:
            report.append({**input_, "decision": "refusé",
                            "motif": f"aucune lumière trouvée à la coupe {failure}"})
            continue

        for k, comp in comblees.items():        # tout-ou-rien : on n'écrit qu'à la fin
            out[k] = comp
            repaired[k] = True
        report.append({**input_, "decision": "réparé", "motif": ""})

    return Repair(mask=out, repaired=repaired, report=report)
