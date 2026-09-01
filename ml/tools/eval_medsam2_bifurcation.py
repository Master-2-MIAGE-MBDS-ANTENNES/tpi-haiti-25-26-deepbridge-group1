"""Juge MedSAM2 là où il doit servir : le décrochage du masque à la bifurcation.

Pourquoi cet outil existe — docs/medsam2-suite.md §1. Tout ce qu'on savait de la qualité du
modèle tenait en une coupe et un clic. Les chantiers qui restent (points d'exclusion,
propagation en z) AMPLIFIENT ce que le modèle produit : les ouvrir sans l'avoir mesuré là
où il compte reviendrait à répandre une erreur plus vite qu'au pinceau.

La mesure se scinde en deux, et le piège est là :

  - Sur les coupes qui BORDENT l'interruption, la référence existe : on compare (IoU).
  - DANS l'interruption, il n'y a AUCUNE référence — c'est la définition du défaut. Un IoU
    calculé là serait un chiffre sans objet. On juge sur la CONTINUITÉ : l'aire et le
    centre suivent-ils la tendance des deux bords, ou sautent-ils ? Un vaisseau ne change
    pas de section brutalement d'une coupe à l'autre.

Deux détails qui ont coûté un faux départ :

  - Un DICOM SEG n'écrit PAS de trame vide. L'interruption ne s'y lit pas comme un masque
    vide mais comme un SAUT DE POSITION entre deux trames voisines.
  - Les coupes de l'interruption n'existent donc pas dans le SEG : il faut les prendre
    dans la SÉRIE.

Le clic est simulé au centre du masque de référence là où il existe, et interpolé entre les
deux bords dans l'interruption — c'est ce que ferait le médecin, qui clique là où il suit
le vaisseau des yeux.

    PYTHONPATH=/app python tools/eval_medsam2_bifurcation.py --seg ... --series ...
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

import numpy as np


def read_series(series_dir: pathlib.Path) -> list[tuple[float, str]]:
    """(z, SOPInstanceUID) de chaque coupe, triées par position anatomique."""
    import pydicom

    coupes = []
    for f in series_dir.glob("*.dcm"):
        ds = pydicom.dcmread(f, stop_before_pixels=True)
        coupes.append((float(ds.ImagePositionPatient[2]), str(ds.SOPInstanceUID)))
    if not coupes:
        raise SystemExit(f"Aucun .dcm dans {series_dir}")
    coupes.sort()
    return coupes


def read_reference(seg_path: pathlib.Path, segment: int) -> dict[str, np.ndarray]:
    """SOPInstanceUID -> masque, pour UN segment. Les trames absentes sont absentes."""
    import pydicom

    seg = pydicom.dcmread(seg_path)
    pixels = seg.pixel_array
    masques: dict[str, np.ndarray] = {}
    for i, f in enumerate(seg.PerFrameFunctionalGroupsSequence):
        if int(f.SegmentIdentificationSequence[0].ReferencedSegmentNumber) != segment:
            continue
        uid = str(f.DerivationImageSequence[0].SourceImageSequence[0].ReferencedSOPInstanceUID)
        masques[uid] = pixels[i].astype(bool)
    return masques


def find_gap(coupes, masques) -> tuple[int, int] | None:
    """La plus longue suite de coupes SANS référence, entre deux coupes qui en ont une.

    Rend (indice_du_bord_bas, indice_du_bord_haut) dans `coupes`.
    """
    avec = [i for i, (_, uid) in enumerate(coupes) if masques.get(uid) is not None]
    if len(avec) < 2:
        return None
    plus_long, bords = 0, None
    for a, b in zip(avec, avec[1:]):
        if b - a - 1 > plus_long:
            plus_long, bords = b - a - 1, (a, b)
    return bords if plus_long > 0 else None


def centroid(mask: np.ndarray) -> tuple[int, int]:
    """(x, y) du centre des pixels allumés."""
    ys, xs = np.nonzero(mask)
    return int(round(xs.mean())), int(round(ys.mean()))


def iou(a: np.ndarray, b: np.ndarray) -> float | None:
    union = int((a | b).sum())
    return (int((a & b).sum()) / union) if union else None


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seg", required=True, help="carotid_seg.dcm de l'analyse")
    p.add_argument("--series", required=True, help="répertoire de la série DICOM")
    p.add_argument("--weights", default="/data/models/medsam2.pt")
    p.add_argument("--margin", type=int, default=5,
                   help="coupes à évaluer de part et d'autre de l'interruption")
    p.add_argument("--control", type=int, default=8,
                   help="coupes témoins loin de la bifurcation, où la référence est fiable")
    p.add_argument("--out", default="/tmp/eval_medsam2")
    args = p.parse_args()

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from imaging.slice_prompt import load_slice_8bit
    from models.medsam2 import MedSAM2

    series_dir = pathlib.Path(args.series)
    coupes = read_series(series_dir)
    modele = MedSAM2(args.weights)
    pret, motif = modele.available()
    if not pret:
        raise SystemExit(f"MedSAM2 indisponible : {motif}")

    sortie = pathlib.Path(args.out)
    sortie.mkdir(parents=True, exist_ok=True)
    rapport: dict = {"cotes": {}}

    for segment, cote in ((1, "droite"), (2, "gauche")):
        masques = read_reference(pathlib.Path(args.seg), segment)
        if not masques:
            print(f"[{cote}] aucune coupe dans le SEG — ignoré")
            continue
        bords = find_gap(coupes, masques)
        if bords is None:
            print(f"[{cote}] aucune interruption dans la référence — rien à juger ici")
            continue

        bas, haut = bords
        z_bas, z_haut = coupes[bas][0], coupes[haut][0]
        print(f"\n[{cote}] interruption de {haut - bas - 1} coupes "
              f"({abs(z_haut - z_bas):.1f} mm, z {z_bas:.1f} → {z_haut:.1f})")

        c_bas = centroid(masques[coupes[bas][1]])
        c_haut = centroid(masques[coupes[haut][1]])

        premier = max(0, bas - args.margin)
        dernier = min(len(coupes) - 1, haut + args.margin)

        lignes = []
        for i in range(premier, dernier + 1):
            z, uid = coupes[i]
            ref = masques.get(uid)
            dans_le_trou = bas < i < haut

            if dans_le_trou:
                # Aucun masque pour guider le clic : on interpole entre les deux bords.
                t = (i - bas) / (haut - bas)
                point = (int(round(c_bas[0] + t * (c_haut[0] - c_bas[0]))),
                         int(round(c_bas[1] + t * (c_haut[1] - c_bas[1]))))
            elif ref is not None and ref.any():
                point = centroid(ref)
            else:
                continue                   # ni référence ni interpolation : rien à cliquer

            image = load_slice_8bit(series_dir, uid)
            masque = modele.segment_slice(image, points=[(point[0], point[1], 1)])
            score = None if (dans_le_trou or ref is None) else iou(masque, ref)

            lignes.append({
                "z": round(z, 2),
                "dans_le_trou": dans_le_trou,
                "aire_medsam2": int(masque.sum()),
                "aire_reference": 0 if ref is None else int(ref.sum()),
                "iou": None if score is None else round(score, 3),
                "centre": None if not masque.any() else list(centroid(masque)),
            })
            marque = "— INTERRUPTION" if dans_le_trou else f"IoU {lignes[-1]['iou']}"
            print(f"  z={z:8.2f}  MedSAM2 {int(masque.sum()):5d} px  "
                  f"réf {lignes[-1]['aire_reference']:5d} px  {marque}")

        # TÉMOIN — sans lui, les chiffres ci-dessus ne veulent rien dire.
        #
        # Les coupes qui bordent l'interruption sont précisément celles où la référence
        # DÉCROCHE : elle y tombe à quelques pixels avant de disparaître. Un IoU faible
        # mesuré là ne dit pas si MedSAM2 se trompe ou si la référence est déjà fausse.
        #
        # On compare donc aussi loin de la bifurcation, là où TotalSegmentator est réputé
        # fiable. Si l'accord y est bon, le désaccord près du trou parle de la référence ;
        # s'il y est mauvais aussi, il parle du modèle.
        loin = [i for i, (_, uid) in enumerate(coupes)
                if masques.get(uid) is not None and masques[uid].any()
                and not (bas - 40 <= i <= haut + 40)]
        temoins = loin[:: max(1, len(loin) // args.control)][:args.control]
        temoin_lignes = []
        for i in temoins:
            z, uid = coupes[i]
            ref = masques[uid]
            image = load_slice_8bit(series_dir, uid)
            masque = modele.segment_slice(image, points=[centroid(ref) + (1,)])
            s = iou(masque, ref)
            temoin_lignes.append({"z": round(z, 2), "iou": None if s is None else round(s, 3),
                                  "aire_medsam2": int(masque.sum()),
                                  "aire_reference": int(ref.sum())})
            print(f"  TÉMOIN z={z:8.2f}  MedSAM2 {int(masque.sum()):5d} px  "
                  f"réf {int(ref.sum()):5d} px  IoU {temoin_lignes[-1]['iou']}")

        rapport["cotes"][cote] = {"coupes_interrompues": haut - bas - 1,
                                  "z_interruption": [round(z_bas, 2), round(z_haut, 2)],
                                  "lignes": lignes, "temoins": temoin_lignes}

    print()
    for cote, d in rapport["cotes"].items():
        scores = [l["iou"] for l in d["lignes"] if l["iou"] is not None]
        trou = [l["aire_medsam2"] for l in d["lignes"] if l["dans_le_trou"]]
        vides = sum(1 for a in trou if a == 0)
        saut = max((abs(b - a) for a, b in zip(trou, trou[1:])), default=0)
        print(f"=== {cote} ===")
        if scores:
            print(f"  bords        : IoU médian {np.median(scores):.2f} sur {len(scores)} "
                  f"coupes (min {min(scores):.2f}, max {max(scores):.2f})")
        if trou:
            print(f"  interruption : {len(trou)} coupes, aire médiane "
                  f"{np.median(trou):.0f} px, {vides} vide(s), plus grand saut {saut} px")
        t_scores = [l["iou"] for l in d.get("temoins", []) if l["iou"] is not None]
        if t_scores:
            print(f"  TÉMOINS      : IoU médian {np.median(t_scores):.2f} sur "
                  f"{len(t_scores)} coupes loin de la bifurcation")
        d["synthese"] = {
            "iou_median_bords": None if not scores else round(float(np.median(scores)), 3),
            "coupes_vides_dans_interruption": vides,
            "plus_grand_saut_aire": int(saut),
            "iou_median_temoins": None if not t_scores else round(float(np.median(t_scores)), 3),
        }

    (sortie / "rapport.json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False))
    print(f"\nRapport écrit dans {sortie / 'rapport.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
