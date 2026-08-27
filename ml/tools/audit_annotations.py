#!/usr/bin/env python
"""Audit EXHAUSTIF : cherche des annotations dans la totalité du corpus.

Les vérifications précédentes ne couvraient que les 10 089 fichiers livrés décompressés
plus UN .cab ouvert par sondage. Ce script ouvre les **150 .cab** et lit la classe SOP de
**chaque** fichier DICOM — soit ~138 000 en-têtes.

La recherche est volontairement LARGE. Un masque de segmentation n'est pas la seule forme
d'annotation exploitable :

  - RT Structure Set / Segmentation / Surface Segmentation : contourages
  - Presentation State (GSPS…)   : annotations graphiques, flèches, mesures superposées
  - Structured Report            : mesures structurées (un NASCET saisi par le radiologue)
  - Registration                 : recalages, parfois accompagnés de repères

Tout ce qui n'est ni une image CT, ni une copie d'écran, ni un rapport de dose est
signalé et détaillé.

Sortie : $DEEPBRIDGE_DATA_ROOT/dataset/annotation_audit.csv
"""

from __future__ import annotations

import argparse
import collections
import csv
import pathlib
import sys
import tempfile

import pydicom
from pydicom.uid import UID

import common

# Classes SOP porteuses d'annotation ou de mesure, au sens large
ANNOTATION_UIDS = {
    "1.2.840.10008.5.1.4.1.1.481.3": "RT Structure Set (contourage)",
    "1.2.840.10008.5.1.4.1.1.66.4": "Segmentation (masque)",
    "1.2.840.10008.5.1.4.1.1.66.5": "Surface Segmentation",
    "1.2.840.10008.5.1.4.1.1.66.1": "Registration",
    "1.2.840.10008.5.1.4.1.1.66.2": "Fiducials",
    "1.2.840.10008.5.1.4.1.1.66.3": "Deformable Registration",
    "1.2.840.10008.5.1.4.1.1.11.1": "Grayscale Softcopy Presentation State",
    "1.2.840.10008.5.1.4.1.1.11.2": "Color Softcopy Presentation State",
    "1.2.840.10008.5.1.4.1.1.11.3": "Pseudo-Color Presentation State",
    "1.2.840.10008.5.1.4.1.1.11.4": "Blending Presentation State",
    "1.2.840.10008.5.1.4.1.1.88.11": "Basic Text SR (mesures possibles)",
    "1.2.840.10008.5.1.4.1.1.88.22": "Enhanced SR (mesures possibles)",
    "1.2.840.10008.5.1.4.1.1.88.33": "Comprehensive SR (mesures possibles)",
    "1.2.840.10008.5.1.4.1.1.88.34": "Comprehensive 3D SR",
    "1.2.840.10008.5.1.4.1.1.88.40": "Procedure Log",
    "1.2.840.10008.5.1.4.1.1.128": "PET (hors sujet mais signalé)",
}

# Classes attendues, sans intérêt comme label
BANALES = {
    "1.2.840.10008.5.1.4.1.1.2": "CT Image",
    "1.2.840.10008.5.1.4.1.1.7": "Secondary Capture",
    "1.2.840.10008.5.1.4.1.1.88.67": "X-Ray Radiation Dose SR",
}


def sop_class(path: pathlib.Path) -> str:
    """Classe SOP lue dans l'en-tête de fichier (groupe 0002), très rapide."""
    try:
        ds = pydicom.dcmread(path, stop_before_pixels=True, force=True,
                             specific_tags=[(0x0008, 0x0016), (0x0008, 0x0060),
                                            (0x0008, 0x103E)])
        uid = str(getattr(ds, "SOPClassUID", "") or "")
        if uid:
            return uid
        meta = getattr(ds, "file_meta", None)
        return str(getattr(meta, "MediaStorageSOPClassUID", "") or "") if meta else ""
    except Exception:
        return "(illisible)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", type=pathlib.Path, default=common.DEFAULT_ARCHIVE)
    ap.add_argument("--limit", type=int, help="n'auditer que N études (mise au point)")
    args = ap.parse_args()

    z = common.open_archive(args.archive)
    cabs = common.list_cabs(z)
    if args.limit:
        cabs = cabs[: args.limit]

    out = common.dataset_dir() / "annotation_audit.csv"
    out.parent.mkdir(parents=True, exist_ok=True)

    print(f"Audit exhaustif de {len(cabs)} études — lecture de CHAQUE en-tête DICOM.")
    print("Recherche large : contourages, masques, presentation states, SR, recalages.\n")

    global_counts: collections.Counter[str] = collections.Counter()
    suspects: list[dict] = []
    lignes: list[dict] = []
    total = 0

    for i, cab in enumerate(cabs, 1):
        etude = common.study_name(cab)
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = pathlib.Path(tmp)
            try:
                common.extract_from_cab(z.read(cab), tmpdir)
            except Exception as exc:
                print(f"[{i:3d}/{len(cabs)}] {etude[-32:]:34s} ! décompression KO ({exc})",
                      file=sys.stderr)
                continue

            fichiers = list(tmpdir.rglob("*.dcm"))
            locaux: collections.Counter[str] = collections.Counter()
            for f in fichiers:
                uid = sop_class(f)
                locaux[uid] += 1
                if uid in ANNOTATION_UIDS:
                    ds = pydicom.dcmread(f, stop_before_pixels=True, force=True)
                    suspects.append({
                        "etude": etude,
                        "fichier": f.name,
                        "sop_uid": uid,
                        "libelle": ANNOTATION_UIDS[uid],
                        "modality": str(getattr(ds, "Modality", "")),
                        "series_description": str(getattr(ds, "SeriesDescription", "")),
                    })

            global_counts.update(locaux)
            total += len(fichiers)
            annot = sum(v for u, v in locaux.items() if u in ANNOTATION_UIDS)
            inconnu = sum(v for u, v in locaux.items()
                          if u not in ANNOTATION_UIDS and u not in BANALES)
            lignes.append({"etude": etude, "fichiers": len(fichiers),
                           "annotations": annot, "hors_nomenclature": inconnu})
            marque = "  <-- ANNOTATION" if annot else ("  <-- classe inattendue" if inconnu else "")
            print(f"[{i:3d}/{len(cabs)}] {etude[-32:]:34s} {len(fichiers):5d} fichiers{marque}")

    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["etude", "fichiers", "annotations",
                                           "hors_nomenclature"])
        w.writeheader()
        w.writerows(lignes)

    print(f"\n{'=' * 70}\nRÉSULTAT — {total} fichiers DICOM audités\n{'=' * 70}")
    for uid, n in global_counts.most_common():
        nom = ANNOTATION_UIDS.get(uid) or BANALES.get(uid) or UID(uid).name or uid
        drapeau = "  <-- ANNOTATION" if uid in ANNOTATION_UIDS else ""
        print(f"  {n:7d}  {nom}{drapeau}")

    total_annot = sum(v for u, v in global_counts.items() if u in ANNOTATION_UIDS)
    hors = {u: v for u, v in global_counts.items()
            if u not in ANNOTATION_UIDS and u not in BANALES}
    print(f"\nObjets d'annotation ou de mesure : {total_annot}")
    print(f"Classes hors nomenclature attendue : {len(hors)} {list(hors)[:3] if hors else ''}")
    if suspects:
        print("\nDétail des objets porteurs d'annotation :")
        for s in suspects[:20]:
            print(f"  {s['etude'][-26:]:28s} {s['libelle']:34s} "
                  f"{s['modality']:4s} {s['series_description'][:24]}")
    print(f"\nRapport par étude : {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
