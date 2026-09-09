"""Segmentation des carotides par TotalSegmentator, avec cache sur disque.

Préfiguration de la partie « masque » de `ml/app/segmentation.py`
(cf. docs/plan-implementation-segmentation.md §2 et D-2). La mesure, elle, vit dans
`ml/tools/carotid_measure.py` et ne dépend pas de la façon dont le masque a été produit.

Quatre règles portées par ce module, chacune apprise en le faisant tourner :

  - **Deux tâches, pas une.** `total` donne les carotides *primitives* (CCA), et seule
    `headneck_bones_vessels` donne les *internes* (ICA) — or c'est l'ICA que le NASCET
    mesure. Les deux masques sont fusionnés par côté, et ils se **recouvrent** en z : le
    raccord n'est pas le problème. Ce qui manque est ailleurs — `headneck_bones_vessels`
    n'a **aucune classe pour la carotide externe**, si bien qu'à la bifurcation le modèle
    doit choisir laquelle des deux branches est l'interne. Il décroche sur 5 à 7 mm, puis
    reprend ~7 mm plus loin : `gaps()` mesure ce décrochage, il ne le répare pas.
  - **`fast=False`.** À 3 mm de résolution, une sténose serrée fait moins d'un voxel
    (plan D-2). L'inférence est lente ; c'est le prix de la mesure.
  - **Sortie multi-label (`-ml`), jamais `--roi_subset`.** Mesuré sur le corpus :
    `-rs common_carotid_artery_{right,left}` recadre l'image sur une pré-segmentation puis
    rend des masques **vides**, alors que la même tâche sans `-rs` trouve ~50 000 voxels
    par côté. On extrait donc les classes voulues du fichier multi-label nous-mêmes.
  - **L'inférence passe par la CLI, pas par l'API Python.** nnU-Net démarre ses processus
    fils en `spawn` : appelée depuis un kernel Jupyter, l'API ré-importe `__main__` et
    casse. Le sous-processus isole ce problème.

Le côté (`right` / `left`) vient du **nom de la classe** TotalSegmentator : c'est un côté
ANATOMIQUE, jamais une position à l'écran (docs/methode-segmentation.md §3.4).

Le cache vit **hors du dépôt**, sous `DEEPBRIDGE_DATA_ROOT/derived/` : un masque dérivé
d'un scanner reste une donnée patient (docs/decisions.md §5).
"""

from __future__ import annotations

import dataclasses
import gc
import logging
import pathlib
import subprocess
import sys
import time
from collections.abc import Callable

import numpy as np

from domain.stenosis import side_adjective

from . import mask_cache

logger = logging.getLogger("deepbridge.ml")

# {tâche: {côté: classe TotalSegmentator}}. `total` = carotide primitive,
# `headneck_bones_vessels` = carotide interne. Les deux sont gratuites (pas de licence).
TASKS: dict[str, dict[str, str]] = {
    "total": {"right": "common_carotid_artery_right",
              "left": "common_carotid_artery_left"},
    "headneck_bones_vessels": {"right": "internal_carotid_artery_right",
                               "left": "internal_carotid_artery_left"},
}

SIDES = ("right", "left")


@dataclasses.dataclass
class Segmentation:
    """Masques carotidiens, par côté du PATIENT, dans le repère du volume (z, y, x)."""
    sides: dict[str, np.ndarray]
    by_task: dict[str, dict[str, np.ndarray]]   # masque de chaque tâche, avant fusion
    source: str                      # "TotalSegmentator" ou "cache"
    tasks: list[str]                 # tâches effectivement fusionnées
    seconds: float
    warnings: list[str]
    # Trous du masque, par côté, en indices du volume RECADRÉ. Pas de valeur par défaut :
    # un champ optionnel laisserait construire une `Segmentation` sans trous, et le
    # rapport perdrait l'avertissement sans que rien n'échoue.
    gaps: dict[str, list[tuple[int, int]]]

    @property
    def mask(self) -> np.ndarray:
        return self.sides["right"] | self.sides["left"]


def available() -> bool:
    try:
        import totalsegmentator.python_api  # noqa: F401
    except ImportError:
        return False
    return True


def write_nifti(volume: np.ndarray, spacing, z0: float, path: pathlib.Path) -> pathlib.Path:
    """Écrit le volume (z, y, x) en HU sous forme NIfTI (x, y, z).

    L'affine convertit LPS (DICOM) en RAS (NIfTI) : `diag(-dx, -dy, dz)`. Se tromper de
    signe sur x échangerait la gauche et la droite du patient — une erreur clinique, pas
    un détail d'affichage. `nibabel.aff2axcodes` doit rendre ('L', 'P', 'S').
    """
    import nibabel as nib

    dz, dy, dx = spacing
    affine = np.diag([-dx, -dy, dz, 1.0])
    affine[:3, 3] = [0.0, 0.0, float(z0)]
    path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(nib.Nifti1Image(np.transpose(volume, (2, 1, 0)).astype(np.float32), affine), path)
    return path


def read_nifti_mask(path: pathlib.Path, shape: tuple[int, int, int]) -> np.ndarray:
    """Relit un masque NIfTI (x, y, z) et le remet dans le repère du volume (z, y, x)."""
    import nibabel as nib

    mask = np.transpose(np.asanyarray(nib.load(path).dataobj), (2, 1, 0)) > 0
    if mask.shape != shape:
        raise ValueError(f"{path.name} : masque {mask.shape} ≠ volume {shape} — "
                         f"TotalSegmentator n'a pas rendu la grille d'entrée")
    return mask


def run_cli(nii: pathlib.Path, out_file: pathlib.Path, task: str, device: str = "mps",
            quiet: bool = True) -> None:
    """Lance la CLI `TotalSegmentator` de l'environnement courant, en sortie multi-label.

    Jamais `-f` / `--fast` (plan D-2), jamais `-rs` (cf. en-tête du module).
    """
    exe = pathlib.Path(sys.executable).with_name("TotalSegmentator")
    cmd = [str(exe) if exe.exists() else "TotalSegmentator",
           "-i", str(nii), "-o", str(out_file), "-ta", task, "-ml", "-d", device]
    if quiet:
        cmd.append("-q")
    subprocess.run(cmd, check=True)


def _extract_sides(multilabel: pathlib.Path, task: str, dest: pathlib.Path) -> list[str]:
    """Écrit un masque binaire par côté depuis le fichier multi-label. Rend les manquants.

    Les masques par côté sont écrits dans le cache pour que sa relecture ne dépende plus
    de TotalSegmentator — on peut rejouer le notebook sans l'avoir installé.
    """
    import nibabel as nib
    from totalsegmentator.registry import get_task_classes

    nii = nib.load(multilabel)
    labels = np.asanyarray(nii.dataobj).astype(np.int16)
    index = {name: i for i, name in get_task_classes(task).items()}
    missing = []
    dest.mkdir(parents=True, exist_ok=True)
    for side, classe in TASKS[task].items():
        m = labels == index[classe]
        if not m.any():
            missing.append(classe)
        nib.save(nib.Nifti1Image(m.astype(np.uint8), nii.affine), dest / f"{side}.nii.gz")
    return missing


def segment(volume: np.ndarray | Callable[[], np.ndarray], spacing, z0: float,
            cache_dir: pathlib.Path,
            tasks: list[str] | None = None, device: str = "mps",
            run_inference: bool = True, keep_by_task: bool = True,
            runner: Callable[..., None] = run_cli) -> Segmentation | None:
    """Masques carotidiens par TotalSegmentator, en réutilisant le cache s'il existe.

    Retourne `None` si aucune tâche n'a abouti — TotalSegmentator absent, inférence
    refusée et cache vide, ou échec. L'appelant doit alors annoncer explicitement son
    repli : jamais de fallback silencieux.

    `volume` accepte un tableau OU un appelable sans argument qui le construit. Le worker
    passe un appelable, et ce n'est pas une coquetterie : tant que l'appelant nomme le
    tableau, sa référence le maintient vivant pendant toute l'inférence. Construit ICI, il
    n'a qu'une seule référence, et peut donc être libéré avant nnU-Net — dont le pic est le
    facteur limitant. Les notebooks et les outils hôtes continuent de passer un tableau.

    `keep_by_task` retient les masques de chaque tâche avant fusion. Seul `annotation_kit`
    s'en sert ; le worker les laisse tomber plutôt que de garder ~300 Mo pendant la
    seconde inférence.

    `runner` est **injecté** : par défaut `run_cli`, mais tout appelable de même signature
    convient. Cette fonction dépend donc de « quelque chose qui sait produire un
    multi-label », pas de la CLI TotalSegmentator — ce qui la rend exerçable sans installer
    1,7 Go de poids. La validité du cache, elle, est déléguée à `mask_cache`.
    """
    tasks = list(TASKS) if tasks is None else tasks
    cache_dir = pathlib.Path(cache_dir)
    volume = volume() if callable(volume) else volume

    # Relevée avant toute libération : c'est tout ce que la suite retient du volume.
    shape = volume.shape
    fingerprint = mask_cache.fingerprint(volume, spacing, z0)
    cache_utilisable, warnings = mask_cache.verify(cache_dir, fingerprint, TASKS, SIDES)

    sides = {c: np.zeros(shape, dtype=bool) for c in SIDES}
    by_task: dict[str, dict[str, np.ndarray]] = {}
    done: list[str] = []
    t0 = time.time()
    from_cache = True

    for task in tasks:
        dest = cache_dir / task
        files = {c: dest / f"{c}.nii.gz" for c in SIDES}

        # `cache_utilisable` faux : des masques périmés subsistent, faute d'avoir pu OU
        # VOULU les purger — montage en lecture seule, ou refus délibéré au-delà du seuil.
        #
        # On ne réinfère PAS dans ce cas, et c'est la correction la plus importante de ce
        # module. `volume.nii.gz` et le multi-label de la tâche sont eux aussi périmés, et
        # les deux tests ci-dessous ne les régénèrent que s'ils sont ABSENTS : la boucle
        # aurait donc réextrait les masques d'un multi-label calculé sur un autre
        # recadrage. Tant que `/data/derived` était en lecture seule, l'écriture échouait
        # et l'analyse s'arrêtait ; en écriture, elle aurait réussi et rendu une mesure
        # fausse sans un mot.
        #
        # Écraser ces fichiers reviendrait à la purge qu'on vient de refuser. On s'arrête
        # donc, et on le dit.
        if not cache_utilisable:
            continue

        if not all(f.exists() for f in files.values()):
            if not available():
                warnings.append("TotalSegmentator n'est pas installé, et le cache est vide.")
                break
            if not run_inference:
                warnings.append(f"{task} : absent du cache, inférence désactivée.")
                continue

            nii = cache_dir / "volume.nii.gz"
            if not nii.exists():
                write_nifti(volume, spacing, z0, nii)
            # Le NIfTI porte désormais les voxels et `shape` la forme : le tableau flottant
            # ne sert plus à rien. Le libérer ICI, et non au retour, rend ~0,7 Go au moment
            # précis où nnU-Net réclame son maximum.
            volume = None
            gc.collect()
            multilabel = cache_dir / f"{task}.nii.gz"
            try:
                if not multilabel.exists():
                    runner(nii, multilabel, task, device=device)
                empty_classes = _extract_sides(multilabel, task, dest)
            except (subprocess.CalledProcessError, FileNotFoundError, KeyError) as exc:
                warnings.append(f"{task} : échec de l'inférence ({type(exc).__name__}: {exc}).")
                continue
            for classe in empty_classes:
                warnings.append(f"{task} : aucune voxel pour {classe}.")
            from_cache = False

        masks = {c: read_nifti_mask(f, shape) for c, f in files.items()}
        for side in SIDES:
            sides[side] |= masks[side]
        if keep_by_task:
            by_task[task] = masks
        del masks
        done.append(task)

    if not done:
        if not cache_utilisable:
            logger.error("Aucune tâche exploitable dans %s : %s", cache_dir,
                         " | ".join(warnings) or "cache périmé et conservé")
        return None
    mask_cache.mark(cache_dir, fingerprint)

    if "headneck_bones_vessels" not in done:
        warnings.append("Carotides INTERNES absentes : seule la primitive est segmentée, "
                        "or le NASCET se mesure sur l'interne.")
    for side in SIDES:
        if not sides[side].any():
            warnings.append(f"Aucun voxel carotidien du côté {side}.")

    # Les trous sont MESURÉS ici et FORMULÉS ailleurs. `segment()` ne manipule qu'un
    # volume recadré : il ignore `kept`, qui situe ces coupes dans la série, et `z`, qui
    # les situe dans le patient. Une phrase composée ici ne pourrait donc citer que
    # l'indice du volume recadré — un nombre que le viewer n'affiche nulle part et qui se
    # lit comme un numéro de coupe. Voir `gap_warnings()`.
    found = {side: gaps(m) for side, m in sides.items()}

    return Segmentation(sides=sides, by_task=by_task,
                        source="cache" if from_cache else "TotalSegmentator",
                        tasks=done, seconds=time.time() - t0, warnings=warnings,
                        gaps=found)




def gaps(mask: np.ndarray) -> list[tuple[int, int]]:
    """Coupes SANS masque situées entre la première et la dernière coupe qui en ont un.

    Une carotide est continue : un trou signale un décrochage du modèle. Mesuré sur le
    corpus, il ne vient PAS du raccord entre les deux tâches — leurs masques se recouvrent
    en z — mais de la classe ICA elle-même, qui s'amenuise puis disparaît à l'approche de
    la **bifurcation**. Toute mesure prise dans ce trou est un artefact, pas une sténose.
    """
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


def gap_warnings(gaps_by_side: dict[str, list[tuple[int, int]]], dz: float, *,
                 z=None, kept=None) -> list[str]:
    """Formule les trous mesurés par `gaps()`, dans le repère que le lecteur possède.

    `gaps()` rend des indices du volume RECADRÉ. Le viewer, lui, numérote les coupes de la
    série ENTIÈRE — « Coupe 549 / 1230 » — et affiche leur cote z. Les deux numérotations
    ne coïncident pas : mesuré le 09/09/2026 sur la série TSA de 1230 coupes, le recadrage
    occupe les indices 255 à 877, si bien que « coupes 293–309 » désignait un étage du cou
    situé 8 cm plus bas que le décrochage. Un médecin qui suivait l'avertissement ne
    trouvait rien d'anormal et concluait que l'avertissement était du bruit.

    D'où les deux paramètres, que seul un appelant connaissant la série peut fournir :

      - `kept` : indices des coupes retenues dans la série, donc `kept[i] + 1` est le
        numéro affiché par le viewer, qui compte à partir de 1 ;
      - `z` : cote de chaque coupe du volume recadré, en millimètres patient. Lue dans le
        tableau et jamais recalculée par `z0 + i * dz` : le pas n'est constant que sur une
        pile axiale régulière, et `Series.spacing_z` en prend la médiane.

    Les deux sont donnés ensemble en pratique. Le z seul reste juste si la numérotation
    des coupes diverge — deux coupes de même cote se départagent par le nom de fichier
    côté worker, par l'ordre d'arrivée des threads côté API. Sans ni l'un ni l'autre, la
    phrase DIT qu'elle parle du volume recadré plutôt que de laisser croire à un numéro de
    coupe.
    """
    out = []
    for side, trous in gaps_by_side.items():
        for start, end in trous:
            ou = (f"coupes {int(kept[start]) + 1}–{int(kept[end]) + 1}" if kept is not None
                  else f"coupes {start}–{end} du volume recadré")
            if z is not None:
                ou += f", z {float(z[start]):+.1f} à {float(z[end]):+.1f} mm"
            out.append(f"Côté {side_adjective(side)} : masque INTERROMPU sur "
                       f"{(end - start + 1) * dz:.1f} mm ({ou}) — la classe ICA décroche "
                       f"à la bifurcation. Un minimum de diamètre situé là est un trou, "
                       f"pas une sténose.")
    return out
