"""Profil de diamètre et points de référence, par côté.

Ne produit aucun fichier : cette étape décide des chiffres, `fichiers`, `apercus`,
`rapport` et `contrat` décident de leur mise en forme."""

from __future__ import annotations

import numpy as np

from imaging import carotid_measure as cm


def measure(seg, spacing, z) -> dict:
    """Profil de diamètre et trois points de référence, par côté.

    `admissible` est faux dès qu'un avertissement de `pick_diameters` signale le plancher
    de résolution : le NASCET existe alors arithmétiquement mais ne veut rien dire.
    """
    plancher = 2 * spacing[1]
    out = {}
    for side, m in seg.sides.items():
        profil = cm.diameter_profile(m, spacing)
        d = cm.pick_diameters(profil, z, floor_mm=plancher)
        admissible = bool(d.d_stenosis and d.d_distal and
                          not any("PLANCHER" in w for w in d.warnings))
        out[side] = {
            "z_mm": [round(float(v), 2) for v in z],
            "diameter_mm": [None if np.isnan(v) else round(float(v), 3) for v in profil],
            "picks": {
                name: (None if k is None else
                      {"z_mm": round(float(z[k]), 2), "diameter_mm": round(float(profil[k]), 3)})
                for name, k in (("stenosis", d.k_stenosis), ("distal", d.k_distal),
                               ("bulb", d.k_bulb))
            },
            "floor_mm": round(plancher, 3),
            "admissible": admissible,
            "warnings": list(d.warnings),
            "_d": d,          # objet Diameters, retiré avant sérialisation
        }
    return out


def stenosis_result(measurement: dict) -> dict | None:
    """Bloc `StenosisResult` du contrat worker — `None` si la mesure n'est pas recevable.

    Rendre `None` plutôt qu'un chiffre est un choix : `ml/app/main.py` déclare aujourd'hui
    `right_carotid` / `left_carotid` obligatoires, il faudra les passer en `Optional`.
    Servir 85 % de sténose issus d'un trou de masque serait pire qu'un champ vide.
    """
    d = measurement["_d"]
    if not measurement["admissible"]:
        return None
    n = cm.nascet(d.d_stenosis, d.d_distal)
    return {
        "d_stenosis": round(d.d_stenosis, 2), "d_distal": round(d.d_distal, 2),
        "d_bulb": round(d.d_bulb, 2), "nascet_percent": round(n),
        "ecst_percent": round(cm.ecst(d.d_stenosis, d.d_bulb)), "severity": cm.severity(n),
    }

