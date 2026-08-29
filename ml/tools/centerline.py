#!/usr/bin/env python3
"""Segmentation par ligne centrale — d'après Tang & van Walsum, *Med Phys* 40(5), 2013.

« Lumen segmentation and stenosis quantification of atherosclerotic carotid arteries in CTA
utilizing a centerline intensity prior » — PDF dans `docs/studies/`.

**Pourquoi cette méthode ici.** Elle répond aux cinq causes de l'échec à la bifurcation
(`docs/bifurcation.md`) : on **suit** un vaisseau au lieu de demander à un classifieur
lequel est l'interne ; un chemin est **continu par construction** ; un seul critère de
lumière s'applique sur toute la longueur ; et le bulbe n'est qu'un endroit le long du
chemin.

**Ce qui est repris du papier :**

| Élément | Éq. | Ici |
|---|---|---|
| coût = inverse du produit *medialness* × similarité d'intensité | §II.A | oui |
| **suppression des hyper-intensités** avant medialness — sinon le chemin est attiré par le calcium | (1) | oui |
| a priori d'intensité **local**, pris au point de ligne centrale le plus proche | (3)(4) | oui |
| **exclusion du calcium et de son voisinage** | (5)(6) | oui, en 3×3×3 |
| contour actif géodésique (level set à 5 termes) | (8)(9) | **non** — délimitation par composante connexe |
| suppression des branches latérales par enveloppe de sphères inscrites (VMTK) | §II.C | **non** |
| raffinement itératif du chemin en reformat curviligne | §II.A | **non** |

**Ce qui est ajouté :** les amorces ne sont pas saisies par un opérateur — le papier en
demande trois (primitive, interne, externe) — mais **déduites du masque TotalSegmentator**,
loin de la bifurcation où il est fiable. La branche externe, qu'aucun modèle ne nomme, est
détectée automatiquement au-dessus de la division.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from scipy import ndimage
from skimage.graph import route_through_array

LUMEN_HU = (150.0, 600.0)
MAX_SECTION_MM2 = 150.0
CALCIUM_THRESHOLD = 250.0        # T_c de l'éq. (5) : au-delà de I_m + T_c, c'est du calcium
SIGMA_HU = 120.0             # sigma de l'éq. (3)


@dataclasses.dataclass
class Branch:
    name: str
    path: np.ndarray                  # (n, 3) indices (z, y, x), du proximal au distal
    mask: np.ndarray
    warnings_list: list[str]

    @property
    def continu(self) -> bool:
        p = self.mask.any(axis=(1, 2))
        where_ = np.where(p)[0]
        return bool(len(where_)) and bool(p[where_.min():where_.max() + 1].all())


@dataclasses.dataclass
class Trace:
    branch_pair: list[Branch]
    hu_lumen: float
    z_bifurcation: int | None           # indice de coupe où les deux chemins divergent
    warnings_list: list[str]

    @property
    def mask(self) -> np.ndarray:
        return np.logical_or.reduce([b.mask for b in self.branch_pair])


def suppress_hyperintensities(volume: np.ndarray, i_c: float, sigma_c: float) -> np.ndarray:
    """Éq. (1) : replie vers le bas ce qui dépasse l'intensité de lumière.

    Sans cela, la *medialness* est maximale sur les calcifications, et le chemin s'y colle
    au lieu de suivre la lumière — c'est le défaut que le papier corrige explicitement.
    """
    threshold = i_c + sigma_c
    return np.where(volume < threshold, volume, i_c - (volume - i_c))


def cost_image(volume: np.ndarray, i_c: float, sigma_c: float, spacing,
         hu: tuple[float, float] = LUMEN_HU, corridor: np.ndarray | None = None,
         lambda_corridor: float = 1.0, d0_mm: float = 5.0) -> np.ndarray:
    """Coût faible au centre d'une lumière opacifiée. Inverse de medialness × similarité.

    **`corridor` n'est pas un raffinement, c'est une correction indispensable.** Sans lui,
    le chemin descend la **jugulaire** : elle est opacifiée elle aussi, et surtout plus
    large, donc sa medialness est plus forte que celle de l'artère — elle coûte moins cher.
    Mesuré sans corridor sur `…173900817_CT` : 47 % du chemin dans la jugulaire étiquetée
    par le modèle, 10,5 mm de distance médiane au masque carotidien.

    Le corridor est le masque carotidien du réseau : le coût croît avec la distance à ce
    masque. Le chemin reste donc dans l'artère là où le réseau la voit, et garde la liberté
    de traverser là où il ne la voit plus — ce qui est précisément le but.
    """
    suppressed = suppress_hyperintensities(volume, i_c, sigma_c)
    candidat = ndimage.binary_opening((suppressed >= hu[0]) & (suppressed <= hu[1]),
                                      np.ones((1, 3, 3)))
    medial = ndimage.distance_transform_edt(candidat, sampling=spacing)
    medial /= medial.max() + 1e-6
    similarite = np.exp(-((suppressed - i_c) ** 2) / (2 * SIGMA_HU ** 2))
    # Le fond reste franchissable, mais cher : un trou du seuil ne doit pas bloquer le
    # chemin, alors qu'une sortie de la lumière doit coûter.
    c = 1.0 / (medial * similarite + 1e-3)
    if corridor is not None and corridor.any():
        distance = ndimage.distance_transform_edt(~corridor, sampling=spacing)
        c = c * (1.0 + lambda_corridor * distance / d0_mm)
    return c


def _bbox(masks, forme, spacing, margin_mm: float = 18.0):
    """Boîte englobante des masques, élargie. On ne cherche pas le chemin dans tout le cou.

    Dijkstra sur le volume entier (163 millions de voxels) met plusieurs minutes. Le papier
    travaille d'ailleurs dans un reformat curviligne autour du vaisseau : borner la
    recherche n'est pas une approximation de confort, c'est la même idée.
    """
    union = np.logical_or.reduce(masks)
    where_ = np.where(union)
    margin = [int(round(margin_mm / spacing[i])) for i in range(3)]
    return tuple(slice(max(int(where_[a].min()) - margin[a], 0),
                       min(int(where_[a].max()) + margin[a] + 1, forme[a]))
                 for a in range(3))


def _seed(mask: np.ndarray, fraction: float) -> tuple[int, int, int] | None:
    presence = np.where(mask.any(axis=(1, 2)))[0]
    if not len(presence):
        return None
    k = int(presence[int(fraction * (len(presence) - 1))])
    ys, xs = np.where(mask[k])
    return k, int(round(ys.mean())), int(round(xs.mean()))


def _delimiter(volume: np.ndarray, path: np.ndarray, spacing,
               hu: tuple[float, float]) -> tuple[np.ndarray, list[str]]:
    """Délimite la lumière autour du chemin, avec a priori d'intensité LOCAL (éq. 3-4).

    L'intensité de référence n'est pas globale : elle est prise au point de ligne centrale
    le plus proche. C'est la nouveauté du papier, et elle compte — le produit de contraste
    n'est pas uniforme sur toute la hauteur du cou.
    """
    mask = np.zeros_like(volume, dtype=bool)
    aire_vox = spacing[1] * spacing[2]
    perdues = 0
    for k, y, x in path:
        i_m = float(volume[k, y, x])                    # I_m(x) local, éq. (4)
        binaire = (volume[k] >= max(hu[0], i_m - 3 * SIGMA_HU)) & (volume[k] <= hu[1])
        # Éq. (5)-(6) : le calcium et son voisinage immédiat sont retirés, sans quoi la
        # lumière déborde sur la plaque, qui lui est contiguë et plus dense.
        calcium = volume[k] > i_m + CALCIUM_THRESHOLD
        binaire &= ~ndimage.binary_dilation(calcium, np.ones((3, 3)))
        binaire = ndimage.binary_opening(binaire, np.ones((3, 3)))
        et, n = ndimage.label(binaire)
        lab = et[y, x]
        if lab == 0 or (et == lab).sum() * aire_vox > MAX_SECTION_MM2:
            perdues += 1
            continue
        mask[k] |= et == lab
    avert = ([f"{perdues} point(s) du chemin sans lumière exploitable."] if perdues else [])
    return mask, avert


def _external_seed(volume: np.ndarray, ica_path: np.ndarray, spacing,
                    hu: tuple[float, float], min_offset_mm: float = 3.0
                    ) -> tuple[int, int, int] | None:
    """Trouve la branche que personne ne nomme : la carotide externe.

    Au tiers supérieur du chemin de l'interne, on cherche sur la même coupe un second
    vaisseau opacifié de calibre plausible, assez loin pour ne pas être le même.
    """
    aire_vox = spacing[1] * spacing[2]
    for k, y, x in ica_path[len(ica_path) // 3: 2 * len(ica_path) // 3][::-1]:
        binaire = ndimage.binary_opening((volume[k] >= hu[0]) & (volume[k] <= hu[1]),
                                         np.ones((3, 3)))
        et, n = ndimage.label(binaire)
        soi = et[y, x]
        meilleurs = []
        for i in range(1, n + 1):
            if i == soi:
                continue
            comp = et == i
            aire = comp.sum() * aire_vox
            if not (5 < aire < MAX_SECTION_MM2):
                continue
            cy, cx = ndimage.center_of_mass(comp)
            d = np.hypot((cy - y) * spacing[1], (cx - x) * spacing[2])
            if min_offset_mm < d < 20.0:
                meilleurs.append((d, int(round(cy)), int(round(cx))))
        if meilleurs:
            _, cy, cx = min(meilleurs)
            return int(k), cy, cx
    return None


def trace_path(volume: np.ndarray, proximal_mask: np.ndarray, distal_mask: np.ndarray,
           spacing, hu: tuple[float, float] = LUMEN_HU,
           chercher_externe: bool = True) -> Trace:
    """Suit la primitive jusqu'à l'interne distale, puis la branche externe."""
    avert: list[str] = []
    depart, arrivee = _seed(proximal_mask, 0.15), _seed(distal_mask, 0.85)
    if depart is None or arrivee is None:
        return Trace([], float("nan"), None,
                     ["Amorce manquante : masque proximal ou distal vide."])

    dans = proximal_mask & (volume >= hu[0]) & (volume <= hu[1])
    if not dans.any():
        return Trace([], float("nan"), None,
                     ["Aucun voxel de lumière dans le masque proximal."])
    i_c, sigma_c = float(volume[dans].mean()), float(volume[dans].std())

    box = _bbox([proximal_mask, distal_mask], volume.shape, spacing)
    origine = np.array([t.start for t in box])
    corridor = (proximal_mask | distal_mask)[box]
    c = cost_image(volume[box], i_c, sigma_c, spacing, hu, corridor=corridor)

    def _local(point):
        return tuple(int(v) for v in (np.array(point) - origine))

    idx, _ = route_through_array(c, _local(depart), _local(arrivee),
                                 fully_connected=True, geometric=True)
    ica_path = np.array(idx, dtype=int) + origine
    mask_ica, a1 = _delimiter(volume, ica_path, spacing, hu)
    branch_pair = [Branch("interne", ica_path, mask_ica, a1)]

    z_bif = None
    if chercher_externe:
        eca_seed_point = _external_seed(volume, ica_path, spacing, hu)
        if eca_seed_point is None:
            avert.append("Branche externe non trouvée : la bifurcation n'est pas localisée.")
        else:
            idx2, _ = route_through_array(c, _local(depart), _local(eca_seed_point),
                                          fully_connected=True, geometric=True)
            eca_path = np.array(idx2, dtype=int) + origine
            mask_eca, a2 = _delimiter(volume, eca_path, spacing, hu)
            branch_pair.append(Branch("externe", eca_path, mask_eca, a2))
            # La bifurcation EST le point où les deux chemins cessent d'être confondus.
            commun = {tuple(p) for p in ica_path} & {tuple(p) for p in eca_path}
            if commun:
                z_bif = max(p[0] for p in commun)

    return Trace(branch_pair, i_c, z_bif, avert)


# ── Contour actif géodésique — éq. (8) et (9) du papier ──────────────────────

def local_intensity_map(volume: np.ndarray, path: np.ndarray,
                           spacing) -> np.ndarray:
    """`I_m(x)` de l'éq. (4) : l'intensité de lumière au point de ligne centrale LE PLUS PROCHE.

    C'est la nouveauté du papier, et elle n'est pas cosmétique : le produit de contraste
    n'est pas uniforme sur la hauteur du cou. Une intensité de référence globale conduit à
    sur-segmenter en bas et sous-segmenter en haut, ou l'inverse.
    """
    random_seed = np.ones(volume.shape, dtype=bool)
    random_seed[tuple(path.T)] = False
    _, indices = ndimage.distance_transform_edt(random_seed, sampling=spacing,
                                                return_indices=True)
    return volume[tuple(indices)]


def active_contour(volume: np.ndarray, path: np.ndarray, spacing,
                  iterations: int = 120, dt: float = 0.2,
                  gamma_c: float = 0.6, gamma_a: float = 0.8,
                  alpha: float = 1.0, beta: float = 1.0, delta: float = 2.0,
                  sigma_s: float = 90.0, sigma_g: float = 1.0,
                  rayon_initial_mm: float = 1.0,
                  margin_mm: float = 10.0) -> tuple[np.ndarray, list[str]]:
    """Délimite la lumière autour du chemin par level set, d'après les éq. (8)-(9).

    Cinq forces, dans l'ordre de l'éq. (9) :

    1. **courbure** — maintient la forme tubulaire ;
    2. **advection** vers la vallée du gradient — trouve le bord ;
    3. **terme régional avant-plan** — pousse le contour là où l'intensité ressemble à la
       lumière *locale* ;
    4. **terme régional arrière-plan** — le retient là où elle n'y ressemble pas ;
    5. **terme spatial** — repousse le voisinage du calcium.

    C'est le point 3 combiné au point 5 qui empêche la fuite vers la jugulaire, que la
    simple composante connexe ne sait pas éviter.

    **Les paramètres ne sont PAS optimisés.** Le papier optimise α, β, γ, δ et σ sur le jeu
    cls2009, qui fournit des segmentations de référence. Nous n'en avons aucune : les valeurs
    par défaut viennent d'un balayage où l'on a regardé la section médiane se rapprocher de
    celle de TotalSegmentator — ce qui est **circulaire**, puisqu'on a précisément établi que
    ce masque sous-segmente. Régler ces paramètres suppose une référence.

    | σ_s | α | section médiane | NASCET |
    |---|---|---|---|
    | **90** | **1,0** | **16,6 mm²** | **53 %** |
    | 50 | 1,0 | 12,5 mm² | 51 % |
    | 35 | 1,0 | 9,5 mm² | 42 % |

    (référence TotalSegmentator : 37,4 mm² ; toutes les configurations donnent un masque
    **continu**. Un balayage antérieur donnait des sections trois à six fois plus grandes :
    il portait sur un chemin qui descendait la jugulaire, avant l'ajout du corridor.)

    **Écart assumé avec le papier** : la courbure utilisée ici est la courbure moyenne
    (divergence du gradient normalisé) et non la courbure principale minimale. Cette
    dernière préserve mieux les structures tubulaires ; la remplacer est le premier
    raffinement à faire.
    """
    avert: list[str] = []
    # On travaille dans un tube autour du chemin : le level set n'a rien à faire ailleurs,
    # et cela borne à la fois le coût et la distance sur laquelle une fuite peut courir.
    box = _bbox([_tube(path, volume.shape)], volume.shape, spacing, margin_mm)
    origine = np.array([t.start for t in box])
    vol = volume[box].astype(np.float32)
    local_path = path - origine

    i_m = local_intensity_map(vol, local_path, spacing).astype(np.float32)
    s = np.exp(-((vol - i_m) ** 2) / (2 * sigma_s ** 2)).astype(np.float32)   # éq. (3)
    calcium = vol - i_m > CALCIUM_THRESHOLD                                        # éq. (5)
    cn = ndimage.binary_dilation(calcium, np.ones((5, 5, 5))).astype(np.float32)  # éq. (6)

    lisse = ndimage.gaussian_filter(vol, sigma_g)
    grad = np.gradient(lisse, *spacing)
    norme_grad = np.sqrt(sum(g ** 2 for g in grad))
    P = (1.0 / (norme_grad + 1.0)).astype(np.float32)          # indicateur de bord
    dP = np.gradient(P, *spacing)

    # φ initial : distance signée à un tube fin autour du chemin
    tube = np.zeros(vol.shape, dtype=bool)
    tube[tuple(local_path.T)] = True
    tube = ndimage.binary_dilation(
        tube, ndimage.generate_binary_structure(3, 1),
        iterations=max(int(round(rayon_initial_mm / min(spacing))), 1))
    phi = (ndimage.distance_transform_edt(~tube, sampling=spacing)
           - ndimage.distance_transform_edt(tube, sampling=spacing)).astype(np.float32)

    eps = float(np.mean(spacing)) * 1.5
    for it in range(iterations):
        g = np.gradient(phi, *spacing)
        norme = np.sqrt(sum(x ** 2 for x in g)) + 1e-6
        # courbure moyenne = div(∇φ/|∇φ|)
        courbure = sum(np.gradient(g[a] / norme, spacing[a], axis=a) for a in range(3))
        advection = sum(dP[a] * g[a] for a in range(3))
        dirac = (eps / np.pi) / (eps ** 2 + phi ** 2)

        # Signes déduits de l'énergie de l'éq. (2) : E = γ∮P|S'| + α∫_Ω1 (1-s) + β∫_Ω2 s,
        # avec φ < 0 à l'INTÉRIEUR. Minimiser E, c'est faire croître l'intérieur là où s est
        # grand (intensité de lumière) et le faire reculer là où s est petit — donc
        #   ∂φ ∝ +α(1-s)  (recule dans le fond)   et   ∂φ ∝ -βs  (avance dans la lumière).
        # Les prendre à l'envers fait déborder le contour dans tout ce qui est sombre :
        # mesuré, section médiane 204 mm² au lieu de 37.
        phi += dt * dirac * (gamma_c * courbure * P * norme
                             + gamma_a * advection
                             + alpha * (1.0 - s) * norme
                             - beta * s * norme
                             + delta * cn * norme)

        if (it + 1) % 25 == 0:                       # réinitialisation en distance signée
            interieur = phi < 0
            if not interieur.any() or interieur.all():
                avert.append(f"Level set dégénéré à l'itération {it + 1}.")
                break
            phi = (ndimage.distance_transform_edt(~interieur, sampling=spacing)
                   - ndimage.distance_transform_edt(interieur, sampling=spacing)
                   ).astype(np.float32)

    mask = np.zeros(volume.shape, dtype=bool)
    interieur = phi < 0
    # On ne garde que la composante qui contient le chemin : le level set peut avoir
    # essaimé ailleurs dans la boîte.
    et, n = ndimage.label(interieur)
    labels = {et[tuple(p)] for p in local_path if et[tuple(p)] > 0}
    if not labels:
        avert.append("Aucune composante du level set ne contient le chemin.")
    else:
        kept = np.isin(et, list(labels))
        mask[box] = kept
    return mask, avert


def _tube(path: np.ndarray, forme) -> np.ndarray:
    t = np.zeros(forme, dtype=bool)
    t[tuple(path.T)] = True
    return t
