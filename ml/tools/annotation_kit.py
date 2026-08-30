#!/usr/bin/env python3
"""Préparer les cas à annoter, puis contrôler les annotations rendues.

    # 1. exporter 25 cas vers un dossier de travail, avec leur pseudo-étiquette
    ml/tools/.venv/bin/python ml/tools/annotation_kit.py export --n 25

    # 2. après correction dans 3D Slicer, contrôler ce qui revient
    ml/tools/.venv/bin/python ml/tools/annotation_kit.py check

Le corpus ne contient **aucune** annotation : 138 008 en-têtes DICOM lus, zéro objet de
contourage (`docs/decisions.md` §9). Entraîner exige donc d'en créer. Le moins coûteux est
de partir des masques TotalSegmentator et de les **corriger** — 10 à 15 min par cas au lieu
de 30 à 60 pour un contourage *ex nihilo*.

Ce module ne segmente rien : il **met en forme** et il **contrôle**. Deux rôles séparés,
parce que le second doit pouvoir refuser le travail du premier.

Arborescence produite, directement exploitable par nnU-Net v2 :

    <dest>/imagesTr/carotide_XXX_0000.nii.gz     volume, unités Hounsfield
    <dest>/labelsTr/carotide_XXX.nii.gz          pseudo-étiquette À CORRIGER
    <dest>/dataset.json                          6 classes, généré
    <dest>/PROVENANCE.csv                        quelle étude, quel modèle, quelle date
"""

from __future__ import annotations

import argparse
import csv
import json
import pathlib

import numpy as np
import pandas as pd

import common
from imaging import dicom_volume as dv
from imaging import totalseg as ts

# Six classes, et non deux. L'absence de classe pour la carotide EXTERNE est ce qui fait
# décrocher le modèle de base à la bifurcation (docs/continuite-masque.md §1) : si nos
# étiquettes ne la nomment pas non plus, le modèle réentraîné héritera du même défaut.
CLASSES = {
    "background": 0,
    "CCA_right": 1, "ICA_right": 2, "ECA_right": 3,
    "CCA_left": 4, "ICA_left": 5, "ECA_left": 6,
}
DEPART = {"total": {"right": "CCA_right", "left": "CCA_left"},
          "headneck_bones_vessels": {"right": "ICA_right", "left": "ICA_left"}}


def cas_disponibles() -> pd.DataFrame:
    """Études dont le masque est en cache, avec de quoi stratifier le choix."""
    derived = common.data_root() / "derived"
    f = derived / "features.csv"
    if not f.exists():
        raise SystemExit(f"{f} absent — lancer feature_table.py d'abord.")
    t = pd.read_csv(f)
    t = t[t.study_folder.map(lambda d: (derived / d / "crop.json").exists())]
    return t


def choisir(t: pd.DataFrame, n: int) -> pd.DataFrame:
    """Échantillon STRATIFIÉ : les cas faciles seuls donneraient un modèle facile.

    On veut, dans l'ordre : des mesures recevables ET des refus, des complications ET des
    suites simples, des acquisitions de dates différentes. Prendre les n premiers cas
    mesurables entraînerait le modèle sur ce qu'il sait déjà faire.
    """
    t = t.copy()
    t["groupe"] = np.where(t.statut.eq("ok"), "mesurable", "refusé")
    if "cplc_j30" in t:
        t["groupe"] += np.where(pd.to_numeric(t.cplc_j30, errors="coerce").fillna(0) > 0,
                                " + complication", "")
    parts, restant = [], n
    groupes = list(t.groupby("groupe"))
    for i, (_, g) in enumerate(groupes):
        k = restant // (len(groupes) - i)
        parts.append(g.sample(min(k, len(g)), random_state=0))
        restant -= len(parts[-1])
    return pd.concat(parts).sort_values("study_folder")


def exporter(dest: pathlib.Path, n: int) -> None:
    import nibabel as nib

    t = choisir(cas_disponibles(), n)
    (dest / "imagesTr").mkdir(parents=True, exist_ok=True)
    (dest / "labelsTr").mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(common.dataset_dir() / "manifest.csv")
    provenance = []

    for i, (_, r) in enumerate(t.iterrows(), 1):
        name = f"carotide_{i:03d}"
        uid = manifest[(manifest.study_folder == r.study_folder) & manifest.is_tsa]
        if uid.empty:
            continue
        folder = common.dataset_dir() / "scan" / r.study_folder / uid.series_uid.iloc[0]
        if not folder.is_dir():
            print(f"  ! {name} : série purgée du disque, à ré-extraire")
            continue

        series_ = dv.load_series(folder)
        z_ech, air = dv.air_profile(series_, step=max(1, len(series_) // 150))
        bornes = dv.find_neck(z_ech, air)
        kept = dv.crop_indices(series_, bornes)
        volume = series_.volume(kept)
        spacing = (abs(series_.spacing_z), series_.pixel_spacing[0], series_.pixel_spacing[1])
        seg = ts.segment(volume, spacing, z0=float(series_.z[kept[0]]),
                         cache_dir=common.data_root() / "derived" / r.study_folder,
                         run_inference=False)
        if seg is None:
            print(f"  ! {name} : masque absent du cache")
            continue

        etiquettes = np.zeros(volume.shape, dtype=np.uint8)
        for task, by_side in seg.by_task.items():
            for side, m in by_side.items():
                etiquettes[m] = CLASSES[DEPART[task][side]]

        ts.write_nifti(volume, spacing, float(series_.z[kept[0]]),
                       dest / "imagesTr" / f"{name}_0000.nii.gz")
        model = nib.load(dest / "imagesTr" / f"{name}_0000.nii.gz")
        nib.save(nib.Nifti1Image(np.transpose(etiquettes, (2, 1, 0)), model.affine),
                 dest / "labelsTr" / f"{name}.nii.gz")
        provenance.append({"nom": name, "study_folder": r.study_folder,
                           "statut_mesure": r.statut, "n_coupes": len(kept),
                           "origine": "TotalSegmentator base — À CORRIGER"})
        print(f"  {name}  {r.study_folder[-22:]}  {len(kept)} coupes  ({r.statut})")

    (dest / "dataset.json").write_text(json.dumps({
        "channel_names": {"0": "CT"},
        "labels": CLASSES,
        "numTraining": len(provenance),
        "file_ending": ".nii.gz",
        "description": "Carotides CHU Nice — pseudo-étiquettes TotalSegmentator À CORRIGER",
    }, indent=1, ensure_ascii=False))
    with (dest / "PROVENANCE.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(provenance[0])) if provenance else None
        if w:
            w.writeheader()
            w.writerows(provenance)
    print(f"\n{len(provenance)} cas exportés vers {dest}")
    print("Ces fichiers sont des PSEUDO-étiquettes : elles doivent être corrigées avant "
          "tout entraînement.")


def controler(dest: pathlib.Path) -> None:
    """Contrôle qualité des annotations rendues. Refuse plutôt que de laisser passer."""
    import nibabel as nib
    from scipy import ndimage

    labels = sorted((dest / "labelsTr").glob("*.nii.gz"))
    if not labels:
        raise SystemExit(f"Aucune étiquette dans {dest / 'labelsTr'}")
    inverse = {v: k for k, v in CLASSES.items()}
    print(f"{'cas':16s} {'classes':>28s} {'composantes':>12s}  verdict")
    for f in labels:
        arr = np.asanyarray(nib.load(f).dataobj).astype(np.uint8)
        present_ = sorted(set(np.unique(arr)) - {0})
        morceaux, defauts = {}, []
        for v in present_:
            _, n = ndimage.label(arr == v)
            morceaux[inverse[v]] = n
            if n > 1:
                defauts.append(f"{inverse[v]} en {n} morceaux")
        for side in ("right", "left"):
            attendues = {f"CCA_{side}", f"ICA_{side}"}
            if not attendues <= set(morceaux):
                defauts.append(f"{side} : {sorted(attendues - set(morceaux))} manquante(s)")
        print(f"{f.stem:16s} {str([inverse[v] for v in present_]):>28s} "
              f"{str(morceaux):>12s}  {'OK' if not defauts else ' ; '.join(defauts)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["export", "check"])
    ap.add_argument("--dest", type=pathlib.Path,
                    default=common.data_root() / "annotations" / "Dataset001_Carotide")
    ap.add_argument("--n", type=int, default=25)
    args = ap.parse_args()
    if args.action == "export":
        exporter(args.dest, args.n)
    else:
        controler(args.dest)


if __name__ == "__main__":
    main()
