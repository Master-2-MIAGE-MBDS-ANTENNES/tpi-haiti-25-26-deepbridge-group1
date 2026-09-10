"""Figures du document `docs/mesure-diametres.md`.

    ml/tools/.venv/bin/python3 docs/figures/diameter_measurement.py

**Les figures sont calculées, pas dessinées.** Le vaisseau est synthétique — aucune image
de patient n'entre ici — mais les courbes, les transformées de distance et les trois points
de référence sortent des fonctions du dépôt, `imaging.carotid_measure`. Une figure qui
illustrerait l'algorithme par un dessin à la main pourrait le décrire faux sans que personne
ne le voie ; celle-ci se trompe en même temps que le code, ou pas du tout.

Fond blanc et non transparent, contrairement aux figures de soutenance : ces images sont lues
dans un document, sur GitHub comme en PDF, où un fond sombre rendrait les annotations
illisibles.

`set_aspect("equal")` sur les vues anatomiques : sans lui, matplotlib étire les abscisses
pour remplir la figure et une artère de 2 mm de large devient une dalle.
"""

from __future__ import annotations

import pathlib
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Circle, Ellipse, Rectangle
from matplotlib.ticker import FuncFormatter
from scipy import ndimage

RACINE = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "ml"))

from imaging import carotid_measure as cm          # noqa: E402

IMAGES = RACINE / "docs" / "images"

# Palette du support de soutenance, pour que les deux se ressemblent. AMBER s'y ajoute :
# les trois fenêtres de `pick_diameters` demandent trois teintes distinguables.
NAVY = "#0F2233"
RED = "#B5392F"
STEEL = "#5B7B8C"
LIGHT = "#BFCCD6"
AMBER = "#B8821F"
PALE = "#EDF1F4"

SPACING = (0.75, 0.45, 0.45)      # (dz, dy, dx) en mm, ordre des axes du volume

MASQUE = ListedColormap(["#FFFFFF", "#5F93B4"])
# Virgule décimale : le document est en français, les figures aussi.
VIRGULE = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ","))


def fr(x: float, n: int = 2) -> str:
    return f"{x:.{n}f}".replace(".", ",")


# ── Le vaisseau de démonstration ─────────────────────────────────────────────

def vessel_diameter_mm(z: np.ndarray) -> np.ndarray:
    """Diamètre visé, en mm, le long de l'axe z (mm, du pied vers la tête).

    Primitive large, bulbe en renflement, sténose serrée juste au-dessus, interne distale
    plus fine. Des gaussiennes plutôt que des conditions : un `np.where` laisserait un cran
    dans le contour, qui se lirait comme un artefact de la mesure.
    """
    base = 6.4 - 1.2 * np.clip((z - 34.0) / 30.0, 0.0, 1.0)
    bulbe = 1.7 * np.exp(-(((z - 30.0) / 5.5) ** 2))
    stenose = 3.3 * np.exp(-(((z - 46.0) / 3.2) ** 2))
    return base + bulbe - stenose


def synthetic_vessel(hole_slices: tuple[int, int] | None = None):
    """Masque 3D d'un vaisseau de diamètre connu, avec un trou facultatif.

    Le vaisseau dérive latéralement : un cylindre parfaitement vertical rendrait la mesure
    trop facile, et c'est l'obliquité qui justifie le calcul en 3D.
    """
    dz, dy, dx = SPACING
    nz, ny, nx = 120, 72, 72
    z = np.arange(nz) * dz
    d = vessel_diameter_mm(z)

    yy = (np.arange(ny) * dy)[None, :, None]
    xx = (np.arange(nx) * dx)[None, None, :]
    cy = ny * dy / 2 + 0.06 * z[:, None, None]          # dérive douce
    cx = nx * dx / 2 - 0.04 * z[:, None, None]
    mask = ((yy - cy) ** 2 + (xx - cx) ** 2) <= ((d / 2)[:, None, None]) ** 2

    if hole_slices is not None:
        mask[hole_slices[0]:hole_slices[1]] = False
    return mask, z, d


def raw_profile(mask: np.ndarray) -> np.ndarray:
    """Le profil AVANT la règle des bords en z : la sphère inscrite, sans refus.

    Reproduit les deux lignes utiles de `diameter_profile` pour montrer ce que la règle
    retire. Le volume de démonstration est petit : inutile d'y recadrer.
    """
    edt = ndimage.distance_transform_edt(mask, sampling=SPACING)
    out = np.full(mask.shape[0], np.nan)
    for k in range(mask.shape[0]):
        if mask[k].any():
            out[k] = 2.0 * float(edt[k].max())
    return out


def _habiller(ax, *, titre=None, grille=True, virgule=True):
    for cote in ("top", "right"):
        ax.spines[cote].set_visible(False)
    for cote in ("left", "bottom"):
        ax.spines[cote].set_color(STEEL)
    ax.tick_params(colors=STEEL, labelsize=9)
    if virgule:
        ax.xaxis.set_major_formatter(VIRGULE)
        ax.yaxis.set_major_formatter(VIRGULE)
    if grille:
        ax.grid(True, color=LIGHT, lw=0.6, alpha=0.6)
        ax.set_axisbelow(True)
    if titre:
        ax.set_title(titre, color=NAVY, fontsize=11.5, fontweight="bold", pad=9)


def _enregistrer(fig, nom):
    IMAGES.mkdir(parents=True, exist_ok=True)
    chemin = IMAGES / nom
    fig.savefig(chemin, dpi=190, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"  {chemin.relative_to(RACINE)}")


# ── 1. Les segments à mesurer, et les fenêtres où ils sont cherchés ──────────

def figure_segments():
    """Le masque, le profil mesuré, et les trois fenêtres de `pick_diameters`."""
    mask, z, vrai = synthetic_vessel()
    profil = cm.diameter_profile(mask, SPACING)
    d = cm.pick_diameters(profil, z, floor_mm=2 * SPACING[1])

    fig, (ax_m, ax_p) = plt.subplots(
        1, 2, figsize=(10.0, 6.4), gridspec_kw={"width_ratios": [0.8, 1.6], "wspace": 0.30},
        sharey=True)

    # Vue coronale du masque : projection sur y.
    coronal = mask.any(axis=1)
    ax_m.imshow(np.where(coronal, 1.0, np.nan), origin="lower", aspect="equal",
                extent=[0, mask.shape[2] * SPACING[2], z[0], z[-1]],
                cmap=ListedColormap([NAVY]), interpolation="nearest")
    ax_m.set_xlim(9, 31)
    ax_m.set_xlabel("x (mm)", color=STEEL, fontsize=10)
    ax_m.set_ylabel("z (mm) — du pied vers la tête", color=STEEL, fontsize=10)
    _habiller(ax_m, titre="Le masque, vu de face", grille=False)

    for k, valeur, nom, couleur in ((d.k_distal, d.d_distal, "$D_{distal}$", STEEL),
                                    (d.k_stenosis, d.d_stenosis, "$D_{sténose}$", RED),
                                    (d.k_bulb, d.d_bulb, "$D_{bulbe}$", AMBER)):
        xs = np.where(coronal[k])[0] * SPACING[2]
        ax_m.annotate("", xy=(xs.min(), z[k]), xytext=(xs.max(), z[k]),
                      arrowprops=dict(arrowstyle="<->", color=couleur, lw=1.8,
                                      shrinkA=0, shrinkB=0))
        # La cote est déportée hors du vaisseau : posée dessus, elle serait illisible.
        ax_m.plot([xs.max(), 20.4], [z[k], z[k]], color=couleur, lw=0.9, alpha=0.55)
        ax_m.text(20.8, z[k], f"{nom}\n{fr(valeur)} mm", color=couleur,
                  fontsize=9.5, va="center", ha="left", fontweight="bold")

    # Les fenêtres, telles que la fonction les découpe.
    valid = np.where(~np.isnan(profil))[0]
    order = valid[np.argsort(z[valid])]
    n = len(order)
    distal = order[int(n * 0.75):]
    sous_distal = order[: int(n * 0.75)]
    entre = [k for k in order if z[k] > z[d.k_bulb] and k not in set(distal)]

    ax_p.plot(vrai, z, color=STEEL, lw=1.4, ls="--", alpha=0.9,
              label="diamètre vrai du fantôme")
    ax_p.plot(profil, z, color=NAVY, lw=2.2, label="profil mesuré")

    for coupes, couleur, etiquette in (
            (distal, STEEL, "quart supérieur\nmédiane → $D_{distal}$"),
            (entre, RED, "entre bulbe et distal\nminimum → $D_{sténose}$")):
        z0, z1 = z[min(coupes)], z[max(coupes)]
        ax_p.axhspan(z0, z1, color=couleur, alpha=0.11, lw=0)
        ax_p.text(9.5, (z0 + z1) / 2, etiquette, color=couleur, fontsize=9,
                  va="center", ha="right", style="italic")

    # La fenêtre du bulbe RECOUVRE celle de la sténose : un aplat de plus la cacherait.
    # Une accolade dit l'étendue sans prétendre à une zone exclusive.
    z0, z1 = z[min(sous_distal)], z[max(sous_distal)]
    ax_p.annotate("", xy=(0.55, z0), xytext=(0.55, z1),
                  arrowprops=dict(arrowstyle="|-|,widthA=0.4,widthB=0.4", color=AMBER,
                                  lw=1.6, shrinkA=0, shrinkB=0))
    ax_p.text(0.95, (z0 + z1) / 2, "sous le quart distal\nmaximum → $D_{bulbe}$",
              color=AMBER, fontsize=9, va="center", ha="left", style="italic")

    for k, couleur in ((d.k_distal, STEEL), (d.k_stenosis, RED), (d.k_bulb, AMBER)):
        ax_p.plot(profil[k], z[k], "o", color=couleur, ms=8, zorder=5)
    ax_p.axvline(2 * SPACING[1], color=RED, ls=":", lw=1.2)
    ax_p.text(2 * SPACING[1] + 0.2, 1.2, "plancher\n2 voxels", color=RED, fontsize=8.5,
              va="bottom", ha="left")
    ax_p.set_xlim(0, 9.8)
    ax_p.set_xlabel("diamètre de la sphère inscrite (mm)", color=STEEL, fontsize=10)
    ax_p.legend(loc="upper left", bbox_to_anchor=(0.0, 0.99), fontsize=9, frameon=False,
                labelcolor=NAVY)
    _habiller(ax_p, titre="Ce que diameter_profile en tire")

    fig.suptitle("Les trois diamètres, et les fenêtres où ils sont cherchés",
                 color=NAVY, fontsize=13.5, fontweight="bold", y=1.0)
    _enregistrer(fig, "mesure-segments.png")
    return d, vrai


# ── 2. La transformée de distance, et ce que `sampling` change ───────────────

def figure_edt():
    """`distance_transform_edt` sur une section, avec et sans `sampling`."""
    dz, dx = SPACING[0], SPACING[2]
    nz, nx = 26, 34
    zz = (np.arange(nz) * dz)[:, None]
    xx = (np.arange(nx) * dx)[None, :]
    coupe = ((zz - nz * dz / 2) ** 2 + (xx - nx * dx / 2) ** 2) <= 4.2 ** 2   # 8,4 mm
    etendue = [-dx / 2, nx * dx - dx / 2, -dz / 2, nz * dz - dz / 2]

    fig, axes = plt.subplots(1, 3, figsize=(12.0, 4.6), layout="constrained")

    axes[0].imshow(coupe, origin="lower", extent=etendue, cmap=MASQUE, vmin=0, vmax=1,
                   interpolation="nearest", aspect="equal")
    axes[0].set_title("le masque, sur sa grille\n(un voxel : 0,45 mm en plan, 0,75 mm en z)",
                      color=NAVY, fontsize=10.5, fontweight="bold", pad=8)

    # Avec `sampling` : la distance est en millimètres.
    edt_mm = ndimage.distance_transform_edt(coupe, sampling=(dz, dx))
    k, i = np.unravel_index(int(np.argmax(edt_mm)), edt_mm.shape)
    r_mm = float(edt_mm[k, i])
    im = axes[1].imshow(np.where(coupe, edt_mm, np.nan), origin="lower", extent=etendue,
                        cmap="viridis", interpolation="nearest", aspect="equal")
    axes[1].add_patch(Circle((i * dx, k * dz), r_mm, fill=False, color=RED, lw=2.0))
    axes[1].plot(i * dx, k * dz, "x", color=RED, ms=9, mew=2.4)
    axes[1].set_title(f"sampling=spacing\nrayon {fr(r_mm)} mm → diamètre {fr(2 * r_mm)} mm",
                      color=NAVY, fontsize=10.5, fontweight="bold", pad=8)
    barre = fig.colorbar(im, ax=axes[1], fraction=0.046, pad=0.02, location="bottom")
    barre.set_label("distance au fond (mm)", color=STEEL, fontsize=9)
    barre.ax.tick_params(colors=STEEL, labelsize=8)
    barre.ax.xaxis.set_major_formatter(VIRGULE)

    # Sans `sampling` : la distance est en voxels, et ne désigne aucune longueur.
    edt_vox = ndimage.distance_transform_edt(coupe)
    kv, iv = np.unravel_index(int(np.argmax(edt_vox)), edt_vox.shape)
    r_vox = float(edt_vox[kv, iv])
    axes[2].imshow(coupe, origin="lower", extent=etendue, cmap=MASQUE, vmin=0, vmax=1,
                   interpolation="nearest", aspect="equal")
    axes[2].add_patch(Ellipse((iv * dx, kv * dz), 2 * r_vox * dx, 2 * r_vox * dz,
                              fill=False, color=RED, lw=2.0, ls="--"))
    axes[2].plot(iv * dx, kv * dz, "x", color=RED, ms=9, mew=2.4)
    axes[2].set_title(f"sans sampling\nrayon {r_vox:.0f} — mais {fr(r_vox * dz)} mm en z\n"
                      f"et {fr(r_vox * dx)} mm en plan",
                      color=RED, fontsize=10.5, fontweight="bold", pad=8)

    for ax in axes:
        ax.set_xlabel("x (mm)", color=STEEL, fontsize=9)
        ax.tick_params(colors=STEEL, labelsize=8)
        for cote in ax.spines.values():
            cote.set_color(STEEL)
        ax.xaxis.set_major_formatter(VIRGULE)
        ax.yaxis.set_major_formatter(VIRGULE)
    axes[0].set_ylabel("z (mm)", color=STEEL, fontsize=9)

    fig.suptitle("ndimage.distance_transform_edt : le rayon inscrit, et son unité",
                 color=NAVY, fontsize=13, fontweight="bold")
    _enregistrer(fig, "mesure-edt.png")


# ── 3. La boîte englobante : pourquoi le résultat ne change pas ──────────────

def figure_boite():
    """Le recadrage de l'EDT, et l'argument qui le rend sans effet sur le résultat."""
    fig, axes = plt.subplots(1, 2, figsize=(11.4, 5.2),
                             gridspec_kw={"width_ratios": [1, 1], "wspace": 0.10})

    # Les deux panneaux partagent le MÊME cadrage : sans cela leurs boîtes d'axes
    # diffèrent, et les deux titres ne s'alignent plus.
    for ax in axes:
        ax.add_patch(Rectangle((0, 0), 20, 15, facecolor=PALE, lw=0))
        ax.set_xlim(-0.5, 20.5)
        ax.set_ylim(-0.5, 15.5)
        ax.set_aspect("equal")
        ax.axis("off")

    # Gauche : le coût du calcul naïf.
    ax = axes[0]
    ax.plot(10 + 0.7 * np.sin(np.linspace(0, 6, 200)), np.linspace(1.2, 13.8, 200),
            color=NAVY, lw=4.0, solid_capstyle="round")
    ax.text(10, 7.5, "le masque occupe\n0,08 % des voxels", color=NAVY, fontsize=10,
            va="center", ha="center", style="italic",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="none",
                      alpha=0.85))
    ax.text(10, -1.2, "float64 sur TOUT le volume\n419 Mo — 11,44 s", color=RED,
            fontsize=11, ha="center", va="top", fontweight="bold")
    ax.set_title("distance_transform_edt(side_mask, ...)", color=NAVY, fontsize=11,
                 fontweight="bold", pad=10)

    # Droite : la boîte, sa bordure, et la démonstration.
    ax = axes[1]
    ax.add_patch(Rectangle((3.2, 2.6), 8.2, 9.4, facecolor=AMBER, alpha=0.22, lw=0))
    ax.add_patch(Rectangle((3.2, 2.6), 8.2, 9.4, facecolor="none", edgecolor=NAVY,
                           lw=1.5, ls="--"))
    ax.add_patch(Rectangle((4.3, 3.7), 6.0, 7.2, facecolor=STEEL, alpha=0.55, lw=0))
    ax.text(7.3, 7.3, "masque", color="white", fontsize=10.5, ha="center", va="center",
            fontweight="bold")
    ax.annotate("couche de fond\n(1 voxel)", xy=(7.3, 3.15), xytext=(3.0, 0.6),
                color=AMBER, fontsize=9.5, ha="center", va="bottom", fontweight="bold",
                arrowprops=dict(arrowstyle="->", color=AMBER, lw=1.3))

    # `croisement` est SUR le segment [v, b] et DANS la couche de fond (x entre 10,3 et
    # 11,4) : c'est tout l'argument, une position approchée le perdrait.
    v, b = (7.6, 6.0), (17.6, 12.6)
    t = (10.85 - v[0]) / (b[0] - v[0])
    croisement = (10.85, v[1] + t * (b[1] - v[1]))
    ax.annotate("", xy=b, xytext=v, arrowprops=dict(arrowstyle="->", color=RED, lw=1.5,
                                                    ls=":", shrinkA=4, shrinkB=4))
    ax.plot(*v, "o", color=NAVY, ms=7)
    ax.text(v[0] - 0.4, v[1] - 0.5, "$v$, un voxel\ndu masque", color=NAVY, fontsize=9.5,
            ha="center", va="top")
    ax.plot(*b, "o", color=RED, ms=7)
    ax.text(b[0], b[1] + 0.7, "$b$, un fond\nhors de la boîte", color=RED, fontsize=9.5,
            ha="center", va="bottom")
    ax.plot(*croisement, "o", color=AMBER, ms=9)
    ax.text(croisement[0] + 0.9, croisement[1] - 0.5, "$b\'$, du fond aussi —\n"
            "et plus proche de $v$", color=AMBER, fontsize=9.5, ha="left", va="top",
            fontweight="bold")
    ax.text(10, -1.2, "le même calcul sur la boîte\n2,3 Mo — 0,04 s", color=NAVY,
            fontsize=11, ha="center", va="top", fontweight="bold")
    ax.set_title("distance_transform_edt(side_mask[box], ...)", color=NAVY, fontsize=11,
                 fontweight="bold", pad=10)

    fig.suptitle("Sortir de la boîte obligerait à traverser la couche de fond : "
                 "le plus proche fond y est déjà", color=NAVY, fontsize=12.5,
                 fontweight="bold", y=1.02)
    _enregistrer(fig, "mesure-boite.png")


# ── 4. La règle des bords en z ───────────────────────────────────────────────

def figure_bords_z():
    """Ce que `_z_edges` et `binary_dilation` retirent du profil, et pourquoi."""
    trou = (62, 66)
    mask, z, _ = synthetic_vessel(hole_slices=trou)
    brut = raw_profile(mask)
    final = cm.diameter_profile(mask, SPACING)

    presence = mask.any(axis=(1, 2))
    bords = cm._z_edges(presence)
    rayon = max(int(round(3.0 / SPACING[0])), 1)
    suspect = ndimage.binary_dilation(bords, np.ones(2 * rayon + 1, dtype=bool))

    fig, (ax_p, ax_s) = plt.subplots(
        2, 1, figsize=(10.4, 6.6), gridspec_kw={"height_ratios": [3.0, 1.0], "hspace": 0.30},
        sharex=True)

    k = np.arange(len(brut))
    ax_p.plot(k, brut, color=RED, lw=1.6, ls="--",
              label="sphère inscrite seule — le bord du masque limite le rayon")
    ax_p.plot(k, final, color=NAVY, lw=2.4, label="profil rendu — les coupes de bord en NaN")
    creux = int(np.nanargmin(np.where(k < trou[0], brut, np.nan)))
    ax_p.annotate(f"{fr(brut[creux])} mm\nsur une artère intacte",
                  xy=(creux, brut[creux]), xytext=(creux - 28, 3.4),
                  color=RED, fontsize=10, fontweight="bold", ha="center",
                  arrowprops=dict(arrowstyle="->", color=RED, lw=1.4))
    ax_p.axvspan(trou[0] - 0.5, trou[1] - 0.5, color=RED, alpha=0.12, lw=0)
    ax_p.text((trou[0] + trou[1]) / 2, 9.3, "trou du masque\n(4 coupes)", color=RED,
              fontsize=9.5, ha="center", va="top", style="italic")
    ax_p.set_ylim(0, 9.6)
    ax_p.set_ylabel("diamètre (mm)", color=STEEL, fontsize=10)
    ax_p.legend(loc="lower left", fontsize=9, frameon=False, labelcolor=NAVY)
    _habiller(ax_p, titre="Un bord de masque en z n'est pas une sténose")

    for rang, (vecteur, nom, couleur) in enumerate((
            (presence, "presence — le masque existe", STEEL),
            (bords, "_z_edges — début, fin, bords de trou", AMBER),
            (suspect, f"binary_dilation sur {2 * rayon + 1} coupes → NaN", RED))):
        y = 2 - rang
        ax_s.imshow(vecteur[None, :], aspect="auto", origin="lower",
                    extent=[-0.5, len(vecteur) - 0.5, y - 0.40, y + 0.40],
                    cmap=ListedColormap(["#FFFFFF", couleur]), vmin=0, vmax=1,
                    interpolation="nearest")
        ax_s.text(len(vecteur) + 1.5, y, nom, color=couleur, fontsize=9.5, va="center",
                  ha="left", fontweight="bold")
    ax_s.set_ylim(-0.6, 2.6)
    ax_s.set_xlim(-0.5, len(presence) - 0.5)
    ax_s.set_yticks([])
    ax_s.set_xlabel("indice de coupe", color=STEEL, fontsize=10)
    _habiller(ax_s, grille=False)
    ax_s.spines["left"].set_visible(False)

    fig.suptitle("La règle des bords en z : trois tableaux booléens longs comme la pile",
                 color=NAVY, fontsize=13, fontweight="bold", y=0.99)
    _enregistrer(fig, "mesure-bords-z.png")


if __name__ == "__main__":
    print("Figures de docs/mesure-diametres.md :")
    d, vrai = figure_segments()
    figure_edt()
    figure_boite()
    figure_bords_z()

    # Contrôle : la mesure doit retrouver la géométrie du fantôme à moins d'un voxel.
    print("\nFantôme (diamètre vrai à la coupe retenue) contre mesure :")
    for nom, k, mesure in (("bulbe", d.k_bulb, d.d_bulb),
                           ("sténose", d.k_stenosis, d.d_stenosis),
                           ("distal", d.k_distal, d.d_distal)):
        print(f"  {nom:8s} coupe {k:3d} : vrai {fr(vrai[k])} mm, mesuré {fr(mesure)} mm, "
              f"écart {fr(mesure - vrai[k])} mm")
    print("  avertissements :", d.warnings or "aucun")
