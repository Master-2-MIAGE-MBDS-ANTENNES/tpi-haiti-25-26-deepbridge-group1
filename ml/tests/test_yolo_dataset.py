"""Ce que fige ce fichier : la conversion masque → boîtes YOLO, et le partage train/val.

Deux erreurs de ce module seraient invisibles à l'exécution :

  - une **inversion d'axes** dans `boites` produirait des boîtes parfaitement valides, au
    mauvais endroit. Rien ne planterait, et le détecteur apprendrait du bruit ;
  - un **partage train/val par coupe** au lieu de par étude donnerait un score de
    validation flatteur et faux, puisque deux coupes voisines sont quasi identiques.

On fige aussi le fait que les classes `ECA_*` restent VIDES : c'est la limite centrale de
l'approche (docs/reperage-yolo.md §4.2), et un jour où le bootstrap se mettrait à les
peupler, ce serait qu'il invente une étiquette que TotalSegmentator ne fournit pas.
"""

import numpy as np

import yolo_dataset as yd


def test_bbox_respects_axis_order():
    """Un masque (y, x) rend (x0, y0, x1, y1) — pas l'inverse."""
    m = np.zeros((20, 30), dtype=bool)
    m[5:9, 12:20] = True                      # lignes 5–8, colonnes 12–19
    assert yd.boxes(m) == [(12, 5, 20, 9)]


def test_two_components_give_two_boxes():
    """À la bifurcation le masque se présente en deux morceaux : les fondre couvrirait le
    tissu qui les sépare."""
    m = np.zeros((20, 20), dtype=bool)
    m[2:6, 2:6] = True
    m[12:16, 12:16] = True
    assert len(yd.boxes(m)) == 2


def test_mask_noise_is_discarded():
    m = np.zeros((10, 10), dtype=bool)
    m[3, 3] = True                            # 1 pixel — sous MIN_PIXELS
    assert yd.boxes(m) == []


def test_yolo_lines_normalise_to_unit():
    rows = yd.yolo_lines({"CCA_right": [(0, 0, 50, 100)]}, rows=200, cols=100)
    classe, cx, cy, w, h = rows[0].split()
    assert int(classe) == yd.CLASSES.index("CCA_right")
    assert (float(cx), float(cy), float(w), float(h)) == (0.25, 0.25, 0.5, 0.5)
    assert all(0.0 <= float(v) <= 1.0 for v in (cx, cy, w, h))


def test_windowing_saturates_without_overflow():
    slice_ = np.array([[-1024.0, 0.0, 3071.0]])
    out = yd.window_hu(slice_)
    assert out.dtype == np.uint8
    assert out[0, 0] == 0 and out[0, 2] == 255


def test_eca_n_est_jamais_bootstrappable():
    """La classe est DÉCLARÉE mais ne peut pas être remplie depuis TotalSegmentator."""
    assert {"ECA_right", "ECA_left"}.isdisjoint(yd.BOOTSTRAPPABLES)
    assert {"ECA_right", "ECA_left"} <= set(yd.CLASSES)


def test_tasks_follow_totalseg():
    """Une divergence ferait chercher des masques dans un dossier que le cache n'écrit pas."""
    from imaging import totalseg as ts
    assert set(yd.FROM_MASK) == set(ts.TASKS)


def test_val_split_never_cuts_a_study(tmp_path):
    """Le garde-fou central : une étude est entièrement train, ou entièrement val."""
    studies = [tmp_path / f"etude_{i}" for i in range(10)]
    reports = yd.build_dataset(tmp_path / "out", studies, pas=1)
    by_study = {}
    for r in reports:
        by_study.setdefault(r["etude"], set()).add(r["split"])
    assert all(len(splits) == 1 for splits in by_study.values())
    assert {r["split"] for r in reports} == {"train", "val"}


def test_unreadable_study_does_not_stop_others(tmp_path):
    """Sur 123 caches, s'arrêter au premier dossier vide ferait perdre les 122 autres."""
    reports = yd.build_dataset(tmp_path / "out", [tmp_path / "absente"], pas=1)
    assert reports[0]["erreur"]
    assert (tmp_path / "out" / "data.yaml").exists()
