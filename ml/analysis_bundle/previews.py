"""Figures PNG destinées au médecin.

Seul module qui dépend de matplotlib : le reste du lot se fabrique sans backend graphique."""

from __future__ import annotations

import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .labels import COLORS, LABELS  # noqa: E402


def _contour(ax, mask_2d, color):
    if mask_2d.any():
        ax.contour(mask_2d.astype(float), levels=[0.5], colors=[color], linewidths=1.2)


def preview_points(dest: pathlib.Path, volume, spacing, z, seg, measurements) -> pathlib.Path:
    """Les trois points mesurés, par côté — c'est CE que le médecin doit pouvoir contester."""
    sides = [c for c in ("right", "left")]
    fig, axes = plt.subplots(len(sides), 3, figsize=(9.6, 3.4 * len(sides)), layout="constrained")
    axes = np.atleast_2d(axes)
    for row, side in enumerate(sides):
        picks = measurements[side]["picks"]
        for col, name in enumerate(("bulb", "stenosis", "distal")):
            ax = axes[row, col]
            p = picks[name]
            if p is None:
                ax.text(0.5, 0.5, "non déterminé", ha="center", va="center", fontsize=9)
                ax.axis("off")
                continue
            k = int(np.argmin(np.abs(z - p["z_mm"])))
            m = seg.sides[side][k]
            ys, xs = np.where(m)
            yc, xc = (int(ys.mean()), int(xs.mean())) if len(xs) else (volume.shape[1] // 2,
                                                                      volume.shape[2] // 2)
            r = 40
            ax.imshow(np.clip(volume[k, yc - r:yc + r, xc - r:xc + r], -160, 240), cmap="gray")
            _contour(ax, m[yc - r:yc + r, xc - r:xc + r], COLORS[side])
            titres = {"bulb": "bulbe", "stenosis": "sténose", "distal": "distal sain"}
            # Un côté non recevable se voit surtout ICI : le vaisseau paraît normal en coupe
            # alors que le diamètre annoncé est au plancher — parce que la sphère inscrite
            # est écrasée par le trou de masque situé juste au-dessus ou au-dessous, en z.
            suspect = name == "stenosis" and not measurements[side]["admissible"]
            ax.set_title(f"carotide {LABELS[side]} — {titres[name]}"
                         f"{' — NON RECEVABLE' if suspect else ''}\n"
                         f"Ø {p['diameter_mm']:.2f} mm  (z = {p['z_mm']:+.1f} mm)",
                         fontsize=9, color="crimson" if suspect else "black")
            ax.axis("off")
    fig.suptitle("Les trois diamètres de référence, à l'endroit exact où ils sont pris",
                 fontsize=11)
    f = dest / "preview_points.png"
    fig.savefig(f, dpi=110)
    plt.close(fig)
    return f


def preview_coronal(dest: pathlib.Path, volume, spacing, seg) -> pathlib.Path:
    mask = seg.mask
    ys = np.where(mask.any(axis=(0, 2)))[0]
    margin = int(round(15.0 / spacing[1]))
    dalle = slice(max(ys.min() - margin, 0), min(ys.max() + margin, volume.shape[1]))
    fond = np.clip(volume[:, dalle, :], -160, 240).mean(axis=1)
    aspect = spacing[2] / spacing[0]
    fig, ax = plt.subplots(figsize=(5.4, 7.2), layout="constrained")
    ax.imshow(fond[::-1], cmap="gray", aspect=aspect)
    for side in ("right", "left"):
        p = seg.sides[side].any(axis=1)[::-1]
        ax.imshow(np.ma.masked_where(~p, p.astype(float)), aspect=aspect, alpha=0.7,
                  cmap=matplotlib.colors.ListedColormap([COLORS[side]]))
        ax.plot([], [], color=COLORS[side], lw=4, label=f"carotide {LABELS[side]}")
    ax.legend(loc="lower center", fontsize=8, framealpha=0.9)
    ax.axis("off")
    ax.set_title("Segmentation sur toute la hauteur du cou", fontsize=10)
    f = dest / "preview_coronal.png"
    fig.savefig(f, dpi=110)
    plt.close(fig)
    return f


def preview_profile(dest: pathlib.Path, measurements) -> pathlib.Path:
    fig, ax = plt.subplots(figsize=(10, 3.6), layout="constrained")
    for side, m in measurements.items():
        z = np.array(m["z_mm"], dtype=float)
        d = np.array([np.nan if v is None else v for v in m["diameter_mm"]], dtype=float)
        ax.plot(z, d, lw=1, color=COLORS[side], label=f"carotide {LABELS[side]}")
        for name, mark in (("bulb", "s"), ("stenosis", "v"), ("distal", "o")):
            p = m["picks"][name]
            if p:
                ax.plot(p["z_mm"], p["diameter_mm"], mark, color=COLORS[side], ms=8)
        ax.axhline(m["floor_mm"], color="crimson", ls=":", lw=1)
    ax.set_xlabel("z (mm) — pieds → tête")
    ax.set_ylabel("diamètre (mm)")
    ax.set_title("Profil de diamètre (carré = bulbe, triangle = sténose, rond = distal ; "
                 "pointillé = plancher de résolution)", fontsize=9)
    ax.legend(fontsize=8)
    f = dest / "preview_profile.png"
    fig.savefig(f, dpi=110)
    plt.close(fig)
    return f

