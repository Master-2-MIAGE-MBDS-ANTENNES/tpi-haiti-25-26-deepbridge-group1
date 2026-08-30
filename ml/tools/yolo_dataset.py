#!/usr/bin/env python3
"""Fabriquer un jeu YOLO 2D à partir du cache de masques TotalSegmentator.

    # ce que le cache permet de produire, sans rien écrire
    ml/tools/.venv/bin/python ml/tools/yolo_dataset.py --dry-run

    # 20 études, une coupe sur 3 — de quoi entraîner un détecteur d'essai
    ml/tools/.venv/bin/python ml/tools/yolo_dataset.py --etudes 20 --pas 3

Le détecteur est un **repérage par coupe**, pas une segmentation : il propose *où* est
chaque vaisseau et *comment il s'appelle*. La mesure des diamètres reste dans
`carotid_measure.py`, qui travaille en millimètres sur un masque — une boîte n'a pas la
résolution nécessaire (`docs/reperage-yolo.md` §3).

Quatre règles portées par ce module :

  - **On part du cache.** `<tâche>/<côté>.nii.gz` donne les masques sans relancer une
    inférence. Le volume, lui, n'est là que dans **17 caches sur 123** : `volume.nii.gz`
    pèse ~300 Mo et a été effacé après extraction des masques. Quand il manque, on relit
    les coupes voulues dans la série DICOM et on recadre avec `crop.json` — reconstruction
    vérifiée **au HU près** (`max|Δ| = 0`), et seules les coupes retenues sont lues.
  - **Les pseudo-étiquettes ne savent pas nommer la carotide EXTERNE.** TotalSegmentator
    n'a pas cette classe (`docs/bifurcation.md` §3a) : les classes `ECA_*` sont déclarées
    dans `classes.txt` et **restent vides**. Un jeu bootstrappé seul reproduit donc le trou
    qu'on cherche à combler — la correction humaine (`annotation_kit.py`) n'est pas une
    option, c'est la condition.
  - **Le partage train/val se fait par ÉTUDE.** Deux coupes voisines de la même série sont
    quasi identiques ; répartir par coupe donnerait un score de validation flatteur et faux.
  - **Rien dans le dépôt.** Les PNG sont des coupes patient, au même titre que le DICOM :
    tout est écrit sous `$DEEPBRIDGE_DATA_ROOT/derived/yolo/` (`docs/decisions.md` §5).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import random

import numpy as np
from scipy import ndimage

import common
from imaging import dicom_volume as dv
from imaging import totalseg as ts

# Six classes, dans l'ordre exact d'`annotation_kit.CLASSES` moins le fond : le jeu de
# détection et le jeu de segmentation doivent nommer les mêmes objets, sinon corriger
# l'un ne sert pas à l'autre.
CLASSES = ["CCA_right", "ICA_right", "ECA_right", "CCA_left", "ICA_left", "ECA_left"]

# {tâche: {côté: classe}} — l'inverse de `totalseg.TASKS`, côté vocabulaire du détecteur.
FROM_MASK = {
    "total": {"right": "CCA_right", "left": "CCA_left"},
    "headneck_bones_vessels": {"right": "ICA_right", "left": "ICA_left"},
}
# Les tâches sont nommées à UN seul endroit — `totalseg.TASKS`. Une divergence ferait
# chercher `headneck/right.nii.gz` dans un cache qui écrit `headneck_bones_vessels/`.
assert set(FROM_MASK) == set(ts.TASKS), "tâches désynchronisées avec totalseg.TASKS"

BOOTSTRAPPABLES = {c for by_side in FROM_MASK.values() for c in by_side.values()}

# Fenêtrage vasculaire, en HU. Un PNG 8 bits sur toute la dynamique CT (−1024 à +3071)
# écraserait la lumière opacifiée (150–600 HU) sur une poignée de niveaux de gris.
HU_WINDOW = (-100.0, 700.0)

# Une composante de moins de 3 pixels est du bruit de masque, pas un vaisseau : une boîte
# de 1x2 pixels n'apprend rien au détecteur et pollue la métrique.
MIN_PIXELS = 3


def cache_dirs(derived: pathlib.Path) -> list[pathlib.Path]:
    """Études dont le masque est en cache, reconnaissables à leur empreinte de recadrage."""
    return sorted(d.parent for d in derived.glob("*/crop.json"))


def _lire_nifti(path: pathlib.Path) -> np.ndarray:
    """Relit un NIfTI (x, y, z) dans le repère du volume (z, y, x) — cf. `totalseg`."""
    import nibabel as nib

    return np.transpose(np.asanyarray(nib.load(path).dataobj), (2, 1, 0))


class SliceSource:
    """Accès paresseux aux coupes HU recadrées d'une étude, quel que soit ce qui reste.

    Deux origines possibles, la seconde étant le cas GÉNÉRAL sur ce corpus :

      - `volume.nii.gz` est encore là (20 caches sur 123) — on le relit ;
      - il a été effacé — on relit la série DICOM et on applique le recadrage décrit par
        `crop.json`. Les coupes sont lues **à la demande** : sur 580 coupes recadrées, un
        jeu au pas 4 n'en ouvre que 145.

    La reconstruction est exacte, pas approchée : `crop.json` fige `z0`, la forme et
    l'espacement, et `dicom_volume.load_series` trie par position anatomique. Vérifié sur
    une étude disposant des deux — écart maximal nul.
    """

    def __init__(self, study: pathlib.Path):
        self.etude = study
        self.forme = tuple(json.loads((study / "crop.json").read_text())["shape"])
        self._nii = None
        self._serie = None
        self._indices = None

        nii = study / "volume.nii.gz"
        if nii.exists():
            self._nii = _lire_nifti(nii)
            self.origine = "cache"
            return

        crop = json.loads((study / "crop.json").read_text())
        folders = [d for d in (common.dataset_dir() / "scan" / study.name).iterdir()
                    if d.is_dir()]
        if len(folders) != 1:
            raise FileNotFoundError(
                f"{study.name} : ni volume.nii.gz, ni série unique à relire "
                f"({len(folders)} dossiers sous dataset/scan)")
        self._serie = dv.load_series(folders[0])
        idx = np.where(self._serie.z >= crop["z0"])[0][: self.forme[0]]
        if len(idx) != self.forme[0]:
            raise ValueError(f"{study.name} : {len(idx)} coupes relues pour "
                             f"{self.forme[0]} attendues — recadrage incohérent")
        self._indices = idx
        self.origine = "DICOM relu"

    def slice_(self, k: int) -> np.ndarray:
        if self._nii is not None:
            return self._nii[k]
        return self._serie.hu(int(self._indices[k]))


def load_masks(study: pathlib.Path) -> dict[str, np.ndarray]:
    """Masques nommés d'une étude en cache.

    Les classes absentes du cache ne sont pas inventées : elles manquent simplement du
    dictionnaire — c'est ce qui distingue « pas segmenté » de « segmenté vide ».
    """
    masks: dict[str, np.ndarray] = {}
    for task, by_side in FROM_MASK.items():
        for side, classe in by_side.items():
            f = study / task / f"{side}.nii.gz"
            if f.exists():
                masks[classe] = _lire_nifti(f) > 0
    return masks


def window_hu(slice_: np.ndarray) -> np.ndarray:
    """Coupe HU → 8 bits, fenêtrage vasculaire fixe.

    Fixe, et non par coupe : un fenêtrage adaptatif ferait varier l'apparence d'un même
    vaisseau d'une coupe à l'autre, et le détecteur apprendrait le contraste plutôt que
    l'anatomie.
    """
    lo, hi = HU_WINDOW
    return (np.clip((slice_ - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)


def boxes(mask_2d: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boîtes englobantes des composantes connexes d'une coupe, en pixels (x0, y0, x1, y1).

    Une composante par boîte, et non une boîte par classe : au-dessus de la bifurcation le
    masque ICA peut se présenter en deux morceaux, et les fondre en une seule boîte
    couvrirait le tissu qui les sépare.
    """
    labels, n = ndimage.label(mask_2d)
    out = []
    for lab, sl in enumerate(ndimage.find_objects(labels), start=1):
        if sl is None or (labels[sl] == lab).sum() < MIN_PIXELS:
            continue
        out.append((sl[1].start, sl[0].start, sl[1].stop, sl[0].stop))
    return out


def yolo_lines(boxes_by_class: dict[str, list], rows: int, cols: int) -> list[str]:
    """Format YOLO : `classe cx cy w h`, tout normalisé dans [0, 1]."""
    lines = []
    for classe, bs in boxes_by_class.items():
        idx = CLASSES.index(classe)
        for x0, y0, x1, y1 in bs:
            cx, cy = (x0 + x1) / 2 / cols, (y0 + y1) / 2 / rows
            w, h = (x1 - x0) / cols, (y1 - y0) / rows
            lines.append(f"{idx} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
    return lines


def annotatable_slices(masks: dict[str, np.ndarray], pas: int) -> list[int]:
    """Indices des coupes portant au moins un masque, échantillonnées un `pas` sur `pas`.

    Les coupes sans aucun vaisseau nommé ne sont pas des négatifs utiles ici : elles sont
    surtout situées hors du cou et n'apprendraient qu'à ne rien voir dans le vide.
    """
    presence = np.zeros(next(iter(masks.values())).shape[0], dtype=bool)
    for m in masks.values():
        presence |= m.any(axis=(1, 2))
    return list(np.where(presence)[0][::pas])


def write_study(study: pathlib.Path, dest: pathlib.Path, split: str, pas: int) -> dict:
    """Écrit les PNG et les .txt d'une étude. Rend un compte-rendu, jamais une exception.

    Une étude illisible est signalée et sautée : sur 123 caches, s'arrêter au premier
    fichier tronqué ferait perdre les 122 autres.
    """
    from PIL import Image

    name = study.name
    empty = {"etude": name, "split": split, "coupes": 0, "boites": 0, "origine": ""}
    try:
        masks = load_masks(study)
        if not masks:
            return {**empty, "erreur": "aucun masque en cache"}
        source = SliceSource(study)
    except Exception as exc:                                  # noqa: BLE001
        return {**empty, "erreur": f"{type(exc).__name__}: {exc}"}

    img_dir = dest / "images" / split
    lab_dir = dest / "labels" / split
    img_dir.mkdir(parents=True, exist_ok=True)
    lab_dir.mkdir(parents=True, exist_ok=True)

    n_slices = n_boxes = 0
    for k in annotatable_slices(masks, pas):
        par_classe = {c: boxes(m[k]) for c, m in masks.items() if m[k].any()}
        par_classe = {c: b for c, b in par_classe.items() if b}
        if not par_classe:
            continue
        slice_ = source.slice_(k)
        rows, cols = slice_.shape
        lines = yolo_lines(par_classe, rows, cols)
        base = f"{name}_{k:04d}"
        Image.fromarray(window_hu(slice_)).save(img_dir / f"{base}.png")
        (lab_dir / f"{base}.txt").write_text("\n".join(lines) + "\n")
        n_slices += 1
        n_boxes += len(lines)

    return {"etude": name, "split": split, "coupes": n_slices, "boites": n_boxes,
            "origine": source.origine, "erreur": ""}


def write_dataset_yaml(dest: pathlib.Path) -> pathlib.Path:
    """Le `data.yaml` attendu par ultralytics. Écrit à la main : pas de dépendance yaml."""
    names = "\n".join(f"  {i}: {c}" for i, c in enumerate(CLASSES))
    f = dest / "data.yaml"
    f.write_text(
        f"# Généré par ml/tools/yolo_dataset.py — NE PAS ÉDITER À LA MAIN.\n"
        f"# Les classes ECA_right / ECA_left sont DÉCLARÉES et VIDES : TotalSegmentator\n"
        f"# n'a pas de classe pour la carotide externe (docs/bifurcation.md §3a).\n"
        f"path: {dest}\ntrain: images/train\nval: images/val\n\nnames:\n{names}\n"
    )
    return f


def build_dataset(dest: pathlib.Path, studies: list[pathlib.Path], pas: int,
               fraction_val: float = 0.2, random_seed: int = 0) -> list[dict]:
    """Construit le jeu complet. Le partage train/val est fait par ÉTUDE (cf. en-tête)."""
    # Créé ici, et pas seulement dans `main` : `data.yaml` et `RAPPORT.json` doivent être
    # écrits même quand AUCUNE étude n'a abouti — c'est ce rapport qui dit pourquoi.
    dest = pathlib.Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    ordre = list(studies)
    random.Random(random_seed).shuffle(ordre)
    n_val = max(1, round(len(ordre) * fraction_val)) if len(ordre) > 1 else 0
    splits = {e: ("val" if i < n_val else "train") for i, e in enumerate(ordre)}

    reports = [write_study(e, dest, splits[e], pas) for e in studies]
    write_dataset_yaml(dest)
    (dest / "classes.txt").write_text("\n".join(CLASSES) + "\n")
    (dest / "RAPPORT.json").write_text(json.dumps(reports, indent=2, ensure_ascii=False))
    return reports


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--etudes", type=int, default=0, help="0 = toutes celles du cache")
    p.add_argument("--pas", type=int, default=3, help="garder 1 coupe annotée sur N")
    p.add_argument("--dest", default=None, help="défaut : $DEEPBRIDGE_DATA_ROOT/derived/yolo")
    p.add_argument("--fraction-val", type=float, default=0.2)
    p.add_argument("--dry-run", action="store_true", help="compter sans rien écrire")
    args = p.parse_args()

    derived = common.data_root() / "derived"
    dispo = cache_dirs(derived)
    if not dispo:
        raise SystemExit(f"Aucun cache de masques sous {derived} — voir ml/notebooks/02.")
    studies = dispo[: args.etudes] if args.etudes else dispo

    if args.dry_run:
        print(f"{len(dispo)} études en cache, {len(studies)} retenues, pas={args.pas}")
        avec_volume = sum(1 for e in studies if (e / "volume.nii.gz").exists())
        print(f"  dont {avec_volume} avec volume.nii.gz en cache, "
              f"{len(studies) - avec_volume} à relire depuis le DICOM")
        for e in studies[:5]:
            print(f"  {e.name}: classes {sorted(load_masks(e))}")
        missing_classes = [c for c in CLASSES if c not in BOOTSTRAPPABLES]
        print(f"Classes jamais bootstrappables : {missing_classes} — correction humaine requise.")
        return

    dest = pathlib.Path(args.dest) if args.dest else derived / "yolo"
    reports = build_dataset(dest, studies, args.pas, args.fraction_val)

    slices = sum(r["coupes"] for r in reports)
    box_count = sum(r["boites"] for r in reports)
    errors = [r for r in reports if r["erreur"]]
    relus = sum(1 for r in reports if r.get("origine") == "DICOM relu")
    print(f"{slices} coupes, {box_count} boîtes, {len(reports) - len(errors)} études "
          f"({relus} relues depuis le DICOM) — {dest}")
    for r in errors:
        print(f"  ! {r['etude']}: {r['erreur']}")
    print("Rappel : aucune boîte ECA_* — TotalSegmentator ne nomme pas la carotide externe.")


if __name__ == "__main__":
    main()
