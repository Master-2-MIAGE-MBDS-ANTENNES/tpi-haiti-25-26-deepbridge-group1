#!/usr/bin/env python
"""Extrait un échantillon d'études, en ne gardant que la série carotidienne (TSA).

Fonctionne en flux : une étude décompressée à la fois dans un dossier temporaire, on ne
conserve que la série utile, le reste est supprimé avant de passer à la suivante. Pic
disque ~1 Go quel que soit le nombre d'études demandées.

L'archive zip n'est jamais modifiée : elle reste la seule copie complète du corpus.

Sortie: $DEEPBRIDGE_DATA_ROOT/dataset/scan/<étude>/
"""

from __future__ import annotations

import argparse
import csv
import pathlib
import shutil
import sys
import tempfile

import common


def tsa_studies(manifest: pathlib.Path) -> list[dict]:
    """Une entrée par étude possédant une série TSA, la plus fournie en coupes."""
    with manifest.open() as fh:
        rows = [r for r in csv.DictReader(fh) if r["is_tsa"] in ("True", "true", "1")]
    best: dict[str, dict] = {}
    for r in rows:
        cur = best.get(r["study_folder"])
        if cur is None or int(r["n_slices"]) > int(cur["n_slices"]):
            best[r["study_folder"]] = r
    return sorted(best.values(), key=lambda r: r["study_folder"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive", type=pathlib.Path, default=common.DEFAULT_ARCHIVE)
    ap.add_argument("--limit", type=int, default=15, help="nombre d'études à extraire")
    ap.add_argument("--force", action="store_true", help="réextraire si déjà présent")
    ap.add_argument("--only", action="append", metavar="MOTIF", default=None,
                    help="n'extraire que les études dont le nom contient ce motif "
                         "(répétable). Sert à viser des cas précis — l'examen "
                         "post-opératoire, les reprises — plutôt qu'un échantillon.")
    args = ap.parse_args()

    ds = common.dataset_dir()
    manifest = ds / "manifest.csv"
    if not manifest.exists():
        raise SystemExit(f"Manifeste absent: {manifest}\nLancer d'abord inventory.py.")

    targets = tsa_studies(manifest)
    if args.only:
        targets = [r for r in targets
                   if any(motif in r["study_folder"] for motif in args.only)]
        manquants = [m for m in args.only
                     if not any(m in r["study_folder"] for r in targets)]
        for m in manquants:
            print(f"! aucun motif « {m} » dans les séries TSA du manifeste", file=sys.stderr)
    else:
        targets = targets[: args.limit]
    if not targets:
        raise SystemExit("Aucune série TSA correspondante.")
    scan_root = ds / "scan"
    scan_root.mkdir(parents=True, exist_ok=True)

    z = common.open_archive(args.archive)
    cabs = {common.study_name(c): c for c in common.list_cabs(z)}
    print(f"{len(targets)} étude(s) à extraire vers {scan_root}")
    before = common.free_bytes()

    done = 0
    for i, row in enumerate(targets, 1):
        study, series = row["study_folder"], row["series_uid"]
        dest = scan_root / study
        if dest.exists() and not args.force:
            print(f"[{i:2d}/{len(targets)}] {study[-34:]:36s} déjà présent, ignoré")
            continue
        cab = cabs.get(study)
        if cab is None:
            print(f"[{i:2d}/{len(targets)}] {study[-34:]:36s} ! .cab introuvable", file=sys.stderr)
            continue

        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = pathlib.Path(tmp)
            common.extract_from_cab(z.read(cab), tmpdir)
            src = next((p for p in tmpdir.rglob(series) if p.is_dir()), None)
            if src is None:
                print(f"[{i:2d}/{len(targets)}] {study[-34:]:36s} ! série {series} absente",
                      file=sys.stderr)
                continue
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            shutil.copytree(src, dest / series)

        n = len(list((dest / series).glob("*.dcm")))
        size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
        print(f"[{i:2d}/{len(targets)}] {study[-34:]:36s} {n:4d} coupes  {common.human(size)}"
              f"  « {row['series_description']} »")
        done += 1

    used = before - common.free_bytes()
    print(f"\n{done} étude(s) extraite(s). Disque consommé: {common.human(max(used, 0))}")
    print("Ces chemins sont visibles à l'identique dans les conteneurs api et ml, "
          "sous /data/dataset/scan/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
