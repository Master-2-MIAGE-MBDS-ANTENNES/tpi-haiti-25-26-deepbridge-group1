"""Schémas du support de soutenance.

Deux figures que ni PowerPoint ni PlantUML ne dessinent bien : la carotide et
l'endroit où se prennent les trois diamètres, puis l'interruption du masque à la
bifurcation et ce que MedSAM2 y change.

    ml/tools/.venv/bin/python3 docs/soutenance/figures.py

Les PNG sortent en fond transparent : le fond de la diapositive les traverse, donc
la même figure sert sur une diapositive claire ou sombre.

`set_aspect("equal")` n'est pas un détail de style : sans lui, matplotlib étire les
abscisses pour remplir la figure et une artère de 1 mm de large devient une dalle.
"""

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

NAVY = "#0F2233"
RED = "#B5392F"
STEEL = "#5B7B8C"
LIGHT = "#BFCCD6"

FIGURES = Path(__file__).parent / "figures"

BIFURCATION = 5.0


def vessel_radius(y):
    """Rayon de la carotide primitive puis interne, le long de l'axe.

    Le bulbe est le renflement au pied de la bifurcation ; la sténose est le
    rétrécissement juste au-dessus. Les valeurs sont choisies pour lire à l'écran,
    pas pour reproduire une anatomie. Tout est en gaussiennes plutôt qu'en
    conditions : un `np.where` sur le rayon laisse un cran visible dans le contour.
    """
    base = 0.52 - 0.06 * np.clip((y - BIFURCATION) / 5.0, 0.0, 1.0)
    bulbe = 0.34 * np.exp(-(((y - 4.1) / 0.85) ** 2))
    stenose = 0.36 * np.exp(-(((y - 6.2) / 0.42) ** 2))
    return base + bulbe - stenose


def ica_center(y):
    """La carotide interne s'écarte de l'axe après la bifurcation."""
    return -0.85 * np.clip((y - BIFURCATION) / 5.0, 0.0, 1.0)


def draw_vessel(ax, y, color=NAVY, alpha=1.0, gap=None):
    r, c = vessel_radius(y), ica_center(y)
    if gap is None:
        ax.fill_betweenx(y, c - r, c + r, color=color, alpha=alpha, linewidth=0)
        return
    for garde in (y <= gap[0], y >= gap[1]):
        ax.fill_betweenx(y[garde], (c - r)[garde], (c + r)[garde],
                         color=color, alpha=alpha, linewidth=0)


def draw_eca(ax, color=LIGHT, alpha=1.0):
    """La carotide externe — visible à l'image, sans classe dans le modèle."""
    y = np.linspace(BIFURCATION - 0.1, 9.4, 300)
    t = np.clip((y - BIFURCATION) / 4.4, 0.0, 1.0)
    c = 1.15 * t
    r = 0.42 - 0.14 * t
    ax.fill_betweenx(y, c - r, c + r, color=color, alpha=alpha, linewidth=0)


def cote(ax, y0, label, x_label=2.6):
    """Une cote horizontale : le diamètre se lit là où il est pris."""
    r = float(vessel_radius(np.array([y0]))[0])
    c = float(ica_center(np.array([y0]))[0])
    ax.annotate("", xy=(c - r, y0), xytext=(c + r, y0),
                arrowprops=dict(arrowstyle="<->", color=RED, lw=1.8,
                                shrinkA=0, shrinkB=0))
    ax.plot([c + r, x_label - 0.12], [y0, y0], color=RED, lw=0.9, alpha=0.55)
    ax.text(x_label, y0, label, color=RED, fontsize=15, va="center", ha="left",
            fontweight="bold")


def cadre(ax):
    ax.set_aspect("equal")
    ax.set_xlim(-3.0, 5.2)
    ax.set_ylim(0.0, 10.0)
    ax.axis("off")


def figure_diametres():
    fig, ax = plt.subplots(figsize=(6.0, 6.4))
    y = np.linspace(0.2, 9.8, 900)

    draw_eca(ax)
    draw_vessel(ax, y)

    cote(ax, 8.7, "$D_{distal}$")
    cote(ax, 6.2, "$D_{sténose}$")
    cote(ax, 4.1, "$D_{bulbe}$")

    ax.text(1.55, 9.0, "carotide externe", color=STEEL, fontsize=11,
            va="center", ha="left", style="italic")
    ax.text(-2.9, 1.4, "carotide\nprimitive", color=STEEL, fontsize=11,
            va="center", ha="left", style="italic")
    ax.text(-2.9, 8.4, "carotide\ninterne", color=STEEL, fontsize=11,
            va="center", ha="left", style="italic")

    cadre(ax)
    fig.tight_layout(pad=0.1)
    fig.savefig(FIGURES / "diametres.png", dpi=220, transparent=True)
    plt.close(fig)


def figure_interruption():
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 5.0))
    y = np.linspace(0.2, 9.8, 900)
    trou = (4.6, 6.6)

    for ax, titre, corrige in ((axes[0], "TotalSegmentator seul", False),
                               (axes[1], "après un clic MedSAM2", True)):
        draw_vessel(ax, y, color=STEEL, alpha=0.20)   # la lumière visible à l'image
        draw_vessel(ax, y, gap=trou)                  # ce que le masque contient

        if corrige:
            comble = y[(y >= trou[0]) & (y <= trou[1])]
            r, c = vessel_radius(comble), ica_center(comble)
            ax.fill_betweenx(comble, c - r, c + r, color=RED, alpha=0.95, linewidth=0)
            ax.text(1.4, (trou[0] + trou[1]) / 2, "17 coupes\ncomblées", color=RED,
                    fontsize=12, va="center", ha="left", fontweight="bold")
        else:
            ax.annotate("", xy=(0.95, trou[0]), xytext=(0.95, trou[1]),
                        arrowprops=dict(arrowstyle="<->", color=RED, lw=1.8))
            ax.text(1.4, (trou[0] + trou[1]) / 2, "17 coupes\nmanquantes", color=RED,
                    fontsize=12, va="center", ha="left", fontweight="bold")

        ax.set_title(titre, color=NAVY, fontsize=14, fontweight="bold", pad=14)
        ax.set_aspect("equal")
        ax.set_xlim(-2.2, 4.4)
        ax.set_ylim(0.0, 10.0)
        ax.axis("off")

    fig.tight_layout(pad=0.2)
    fig.savefig(FIGURES / "interruption.png", dpi=220, transparent=True)
    plt.close(fig)


if __name__ == "__main__":
    FIGURES.mkdir(parents=True, exist_ok=True)
    figure_diametres()
    figure_interruption()
    print("figures écrites dans", FIGURES)
