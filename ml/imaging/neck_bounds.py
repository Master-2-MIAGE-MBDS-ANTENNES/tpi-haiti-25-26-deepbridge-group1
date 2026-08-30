"""Bornage de la région cervicale à partir du profil d'air intra-corporel.

Séparé de `dicom_volume.py`, qui ne fait plus que lire une série. Les deux
responsabilités étaient distinctes : lire un DICOM et décider où commence le cou.

Le critère est décrit au notebook 02 §2.2 : le cou est la première plage contiguë sous
`QUIET_MM2` au-dessus des poumons. Il refuse plutôt que de deviner (`valid=False`).
"""

from __future__ import annotations

import dataclasses
import typing

import numpy as np
from scipy import ndimage


class HUSlices(typing.Protocol):
    """Ce dont le bornage a besoin d'une série — et rien de plus.

    Déclaré en `Protocol` (typage structurel) plutôt qu'en import de `Series` : ce module
    dépend d'une capacité, pas d'une classe concrète. N'importe quel objet exposant ces
    quatre membres convient, y compris un volume de test en mémoire.
    """
    z: np.ndarray
    pixel_spacing: tuple[float, float]

    def __len__(self) -> int: ...
    def hu(self, i: int) -> np.ndarray: ...


# Seuils, en unités Hounsfield. Ce ne sont pas des réglages esthétiques :
AIR_HU = -500        # en dessous : air (poumons, trachée, sinus)
BODY_HU = -400       # au dessus : tissu (le patient, et la table d'examen)

# Aire d'air intra-corporel séparant les poumons du reste, en mm². Mesuré sur le corpus :
# poumons 9 000–17 000 mm², trachée cervicale 100–300 mm², sinus de la face 1 000–2 100 mm².
LUNG_MM2 = 5000.0    # au-dessus : on est dans le thorax
QUIET_MM2 = 800.0    # en dessous : ni poumon ni sinus — c'est le cou


def air_in_body_mm2(hu: np.ndarray, pixel_area_mm2: float) -> float:
    """Aire d'air *à l'intérieur* du corps, en mm² : poumons, trachée, sinus.

    L'air extérieur est exclu en ne gardant que ce qui tombe dans le corps rempli. Le corps
    est la plus grande composante connexe de `HU > BODY_HU`, ce qui écarte la table d'examen.
    """
    body = ndimage.binary_opening(hu > BODY_HU, np.ones((3, 3)))
    labels, n = ndimage.label(body)
    if n == 0:
        return 0.0
    sizes = ndimage.sum(body, labels, range(1, n + 1))
    filled = ndimage.binary_fill_holes(labels == 1 + int(np.argmax(sizes)))
    return float(((hu < AIR_HU) & filled).sum()) * pixel_area_mm2


# Le profil d'air est ÉCHANTILLONNÉ, pas lu coupe par coupe : environ 150 points suffisent
# à situer les poumons et les sinus, et le pas divise d'autant le coût de décodage DICOM.
#
# CE NOMBRE EST PORTÉ PAR LE CACHE DE MASQUES. `find_neck` lit ses bornes sur la grille
# échantillonnée, donc le pas quantifie le recadrage : le changer déplace les bornes, donc
# l'empreinte de `mask_cache`, donc invalide tous les masques déjà calculés.
NECK_PROFILE_SAMPLES = 150


def profile_step(series: HUSlices) -> int:
    """Pas d'échantillonnage du profil d'air, calculé à UN SEUL endroit.

    Deux appelants qui divergent ici produisent deux recadrages, donc deux empreintes,
    donc un cache purgé au lieu d'être relu. C'est arrivé : l'outillage échantillonnait à
    `len // 150` et le worker coupe par coupe — 617 coupes retenues contre 623.
    """
    return max(1, len(series) // NECK_PROFILE_SAMPLES)


def air_profile(series: HUSlices, step: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Profil axial de l'air intra-corporel. Retourne (z échantillonnés, mm²).

    `step=None` applique `profile_step`. Un pas explicite reste possible pour explorer —
    le notebook 02 compare plusieurs pas — mais tout ce qui alimente ou relit le cache
    doit garder le défaut, sous peine de recadrer autrement.
    """
    step = profile_step(series) if step is None else step
    px = series.pixel_spacing[0] * series.pixel_spacing[1]
    idx = range(0, len(series), step)
    return series.z[::step], np.array([air_in_body_mm2(series.hu(i), px) for i in idx])



@dataclasses.dataclass
class NeckBounds:
    z_min: float
    z_max: float
    valid: bool
    warnings: list[str]

    @property
    def height_mm(self) -> float:
        return self.z_max - self.z_min


def find_neck(z: np.ndarray, air_mm2: np.ndarray, margin_mm: float = 10.0,
              top_margin_mm: float = 40.0) -> NeckBounds:
    """Borne la région cervicale : la première plage sans air, au-dessus des poumons.

    Le cou est encadré en bas par les poumons (air massif) et en haut par les sinus de la
    face. Entre les deux, seule la trachée contient de l'air — quelques centaines de mm².

    **Refuse plutôt que de deviner.** Si aucun poumon n'est vu, l'examen ne descend pas
    jusqu'au thorax OU son champ de vue coupe la paroi thoracique : dans les deux cas la
    plage « calme » la plus longue est le cerveau, et découper dessus donnerait un volume
    sans carotides. `valid=False` signale ce cas, il n'est jamais silencieux.
    """
    warnings: list[str] = []
    if air_mm2.max() < LUNG_MM2:
        warnings.append(
            f"Aucun poumon détecté (air intra-corporel max {air_mm2.max():.0f} mm² < "
            f"{LUNG_MM2:.0f}). Le repérage automatique ne s'applique pas à cette série : "
            f"fournir des bornes manuelles."
        )
        return NeckBounds(float(z.min()), float(z.max()), valid=False, warnings=warnings)

    # La PREMIÈRE plage calme au-dessus des poumons, pas la plus longue.
    #
    # Mesuré sur le corpus : quand l'acquisition monte jusqu'au vertex, la plage calme du
    # CRÂNE (au-dessus des sinus) peut être plus longue que celle du cou — 48 échantillons
    # contre 44 sur l'étude ...161006228_CT. Prendre la plus longue recadrait alors sur le
    # cerveau, sans le moindre avertissement. Le cou, lui, commence juste au-dessus des
    # apex pulmonaires : c'est une contrainte anatomique, pas une heuristique de longueur.
    lung_top = int(np.where(air_mm2 >= LUNG_MM2)[0].max())
    quiet = air_mm2 < QUIET_MM2
    i0 = i1 = None
    k = lung_top + 1
    while k < len(quiet):
        if quiet[k]:
            i0 = k
            while k + 1 < len(quiet) and quiet[k + 1]:
                k += 1
            i1 = k
            break
        k += 1
    if i0 is None:
        warnings.append("Aucune plage calme au-dessus des poumons : série inattendue.")
        return NeckBounds(float(z.min()), float(z.max()), valid=False, warnings=warnings)

    # La borne HAUTE prend une marge bien plus large que la borne basse : la carotide
    # interne ne s'arrête pas là où commencent les sinus, elle monte vers la base du crâne.
    # Mesuré sur 54 côtés : dans 50 cas le masque ICA touchait la dernière coupe du volume,
    # donc l'artère était coupée par le recadrage — et `D_distal`, pris sur le quart
    # supérieur du profil, était mesuré sur ce vaisseau tronqué. Le NASCET s'en trouvait
    # biaisé sur TOUTES les séries.
    z_min = float(z[i0]) - margin_mm
    z_max = min(float(z[i1]) + top_margin_mm, float(z.max()))

    if z_max - z_min < 60.0:
        warnings.append(f"Plage cervicale suspecte ({z_max - z_min:.0f} mm < 60 mm).")
    return NeckBounds(z_min, z_max, valid=not warnings, warnings=warnings)


def crop_indices(series: HUSlices, bounds: NeckBounds) -> np.ndarray:
    """Indices des coupes comprises dans les bornes."""
    return np.where((series.z >= bounds.z_min) & (series.z <= bounds.z_max))[0]
