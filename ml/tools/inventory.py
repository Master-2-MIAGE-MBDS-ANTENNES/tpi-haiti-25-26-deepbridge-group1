#!/usr/bin/env python
"""Inventaire du corpus CHU Nice sans le conserver décompressé.

Chaque étude (.cab) est décompressée dans un dossier temporaire, on y lit un en-tête DICOM
par série, puis tout est supprimé. Pic disque ~600 Mo (une étude à la fois) au lieu des
~73 Go qu'occuperait le corpus entier.

Sortie: $DEEPBRIDGE_DATA_ROOT/dataset/manifest.csv
"""

from __future__ import annotations

import argparse
import collections
import csv
import pathlib
import sys
import tempfile

import pydicom

import common

FIELDS = [
    "study_folder", "patient_id", "study_date", "sex", "series_uid",
    "series_description", "n_slices", "slice_thickness", "rows", "cols", "is_tsa",
]


def probe_series(cab_bytes: bytes, study: str) -> list[dict]:
    """Décompresse l'étude UNE fois, lit un en-tête par série, puis nettoie.

    Le CAB est compressé en solide : cibler un membre avec `-F` oblige quand même à
    dérouler tout le flux. Une extraction complète par étude (~600 Mo temporaires) est
    donc ~10x plus rapide qu'une extraction par série, pour un pic disque acceptable.
    """
    members = common.cab_members(cab_bytes)
    if not any(m.lower().endswith(".dcm") for m in members):
        return []

    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        try:
            common.extract_from_cab(cab_bytes, tmpdir)
        except Exception as exc:
            print(f"  ! {study}: décompression impossible ({exc})", file=sys.stderr)
            return []

        by_series = collections.defaultdict(list)
        for f in tmpdir.rglob("*.dcm"):
            by_series[f.parent].append(f)

        for series_dir, files in by_series.items():
            sample = sorted(files)[len(files) // 2]      # une coupe centrale
            try:
                ds = pydicom.dcmread(sample, stop_before_pixels=True, force=True)
            except Exception as exc:
                print(f"  ! {study}/{series_dir.name}: DICOM illisible ({exc})", file=sys.stderr)
                continue
            desc = getattr(ds, "SeriesDescription", "") or ""
            rows.append({
                "study_folder": study,
                "patient_id": getattr(ds, "PatientID", "") or "",
                "study_date": getattr(ds, "StudyDate", "") or "",
                "sex": getattr(ds, "PatientSex", "") or "",
                "series_uid": series_dir.name,
                "series_description": desc,
                "n_slices": len(files),
                "slice_thickness": getattr(ds, "SliceThickness", "") or "",
                "rows": getattr(ds, "Rows", "") or "",
                "cols": getattr(ds, "Columns", "") or "",
                "is_tsa": common.is_tsa(desc),
            })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", type=pathlib.Path, default=common.DEFAULT_ARCHIVE)
    ap.add_argument("--limit", type=int, help="ne traiter que N études (mise au point)")
    args = ap.parse_args()

    out = common.dataset_dir() / "manifest.csv"
    out.parent.mkdir(parents=True, exist_ok=True)

    z = common.open_archive(args.archive)
    cabs = common.list_cabs(z)
    if args.limit:
        cabs = cabs[: args.limit]
    print(f"{len(cabs)} études à inventorier depuis {args.archive.name}")
    before = common.free_bytes()

    all_rows: list[dict] = []
    for i, cab in enumerate(cabs, 1):
        study = common.study_name(cab)
        rows = probe_series(z.read(cab), study)
        all_rows.extend(rows)
        tsa = sum(1 for r in rows if r["is_tsa"])
        print(f"[{i:3d}/{len(cabs)}] {study[-34:]:36s} {len(rows)} série(s), {tsa} TSA")

    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(all_rows)

    used = before - common.free_bytes()
    tsa_rows = [r for r in all_rows if r["is_tsa"]]
    print(f"\n{len(all_rows)} séries écrites dans {out}")
    print(f"  dont TSA (angioscanner carotidien) : {len(tsa_rows)}")
    print(f"  études distinctes                  : {len({r['study_folder'] for r in all_rows})}")
    print(f"  patients distincts                 : {len({r['patient_id'] for r in all_rows if r['patient_id']})}")
    print(f"  espace disque consommé             : {common.human(max(used, 0))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
