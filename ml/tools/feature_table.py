#!/usr/bin/env python3
"""Table de caractéristiques : morphologie mesurée + suites opératoires, une ligne par étude.

    ml/tools/.venv/bin/python ml/tools/feature_table.py --limit 5      # mise au point
    ml/tools/.venv/bin/python ml/tools/feature_table.py                # toutes les séries

C'est le livrable qui rend possible l'item central du sujet — « corrélations entre
complications et critères morphologiques ». Il joint deux mondes :

  - le **morphologique**, mesuré par notre pipeline (NASCET, diamètres, recevabilité) ;
  - le **clinique**, lu dans `BaseCarotideAnonymisee.xlsx`, relié aux images par la colonne
    `CODES` — 149 études sur 150 (docs/decisions.md §7).

Trois règles portées par ce script :

  - **Aucune ligne inventée.** Une série non extraite, ou dont la mesure n'est pas recevable,
    produit une ligne avec des `NaN` et une colonne `statut` qui dit pourquoi. Écarter
    silencieusement les cas difficiles biaiserait l'étude dans le sens le plus flatteur.
  - **Reprise.** Chaque série mesurée est écrite immédiatement ; relancer le script reprend
    où il s'est arrêté. Une inférence coûte ~4 min, 149 séries en coûtent 10 heures.
  - **Le nombre d'événements est affiché à la fin.** Une corrélation sur 12 événements n'est
    pas un modèle : le script le rappelle à chaque exécution.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import tempfile
import time

import pandas as pd

import common
from imaging import carotid_measure as cm
from imaging import dicom_volume as dv
from imaging import totalseg as ts

# Colonnes cliniques reprises telles quelles, avec un nom lisible.
CLINICAL = {
    "Numéro": "numero_excel",
    "Age arrondi": "age",
    "femme/homme": "sexe_h1",
    "S+": "symptomatique",
    "patch = 1, eversion = 2": "technique",
    "shunt": "shunt",
    "cplction N (stroke + periph)": "cplc_neuro",
    "AIT/AVC": "ait_avc",
    "cplication J30": "cplc_j30",
    "Hématomes": "hematome",
    "re inter": "reintervention",
    # Textes libres : ce ne sont PAS des annotations d'image, mais ils nomment l'anomalie
    # vasculaire quand il y en a une. Utiles pour un contrôle de plausibilité par cas.
    "Anomalie": "anomalie",
    "Anomalie comm": "anomalie_texte",
    "commentaires ": "commentaire",
}
# En dessous, on s'arrête : une série extraite pèse ~500 Mo et le disque plein casse tout.
RESERVE_DISQUE = 8_000_000_000

CIBLES = ["cplc_neuro", "ait_avc", "cplc_j30", "hematome", "reintervention"]

# Statuts qui ne sont PAS le résultat d'une mesure : ces lignes doivent être retentées à
# chaque exécution. Sans cette distinction, une première passe `--limit 1` fige 133 lignes
# « non traitée » et la passe suivante croit avoir tout fait.
A_RETENTER = {"série non extraite", "non traitée (--limit)"}


def clinical_link() -> pd.DataFrame:
    """Les études reliées à une ligne clinique par la colonne `CODES`."""
    d = pd.read_excel(common.dataset_dir() / "BaseCarotideAnonymisee.xlsx")
    d = d[d["CODES"].notna()].copy()
    d["study_folder"] = d["CODES"].astype(str).str.strip()
    m = pd.read_csv(common.dataset_dir() / "manifest.csv")
    m = m[m.is_tsa].drop_duplicates("study_folder")
    j = d.merge(m, on="study_folder", how="inner")
    j = j.rename(columns=CLINICAL)
    for c in CIBLES + ["symptomatique", "shunt", "technique", "age", "sexe_h1", "anomalie"]:
        if c in j:
            j[c] = pd.to_numeric(j[c], errors="coerce")
    return j


def measure_study(folder: pathlib.Path, cache: pathlib.Path, device: str,
            inference: bool) -> dict:
    """Mesure une série. Ne lève jamais : un échec devient un `statut`."""
    start = time.time()
    out: dict = {"statut": "ok", "avertissements": ""}
    try:
        series_ = dv.load_series(folder)
    except Exception as exc:                                   # noqa: BLE001
        return {"statut": f"lecture impossible ({type(exc).__name__})", "avertissements": str(exc)[:200]}

    out["n_coupes"] = len(series_)
    out["spacing_xy_mm"] = round(series_.pixel_spacing[0], 3)
    out["spacing_z_mm"] = round(abs(series_.spacing_z), 3)

    z_ech, air = dv.air_profile(series_, step=max(1, len(series_) // 150))
    bornes = dv.find_neck(z_ech, air)
    out["cou_valide"] = bool(bornes.valid)
    out["cou_hauteur_mm"] = round(bornes.height_mm, 1)
    if not bornes.valid:
        out["statut"] = "recadrage refusé"
        out["avertissements"] = " | ".join(bornes.warnings)[:300]
        return out

    kept = dv.crop_indices(series_, bornes)
    volume = series_.volume(kept)
    spacing = (abs(series_.spacing_z), series_.pixel_spacing[0], series_.pixel_spacing[1])
    seg = ts.segment(volume, spacing, z0=float(series_.z[kept[0]]), cache_dir=cache,
                     device=device, run_inference=inference)
    if seg is None:
        out["statut"] = "segmentation indisponible"
        return out

    z = series_.z[kept]
    plancher = 2 * series_.pixel_spacing[0]
    warnings_list = list(seg.warnings)
    for side in ("right", "left"):
        profil = cm.diameter_profile(seg.sides[side], spacing)
        d = cm.pick_diameters(profil, z, floor_mm=plancher)
        warnings_list += d.warnings
        p = "d" if side == "right" else "g"
        out[f"voxels_{p}"] = int(seg.sides[side].sum())
        admissible = bool(d.d_stenosis and d.d_distal
                         and not any("PLANCHER" in w for w in d.warnings))
        out[f"recevable_{p}"] = admissible
        if admissible:
            out[f"d_stenose_{p}"] = round(d.d_stenosis, 2)
            out[f"d_distal_{p}"] = round(d.d_distal, 2)
            out[f"d_bulbe_{p}"] = round(d.d_bulb, 2)
            out[f"nascet_{p}"] = round(cm.nascet(d.d_stenosis, d.d_distal), 1)
            out[f"ecst_{p}"] = round(cm.ecst(d.d_stenosis, d.d_bulb), 1)

    n = [out.get("nascet_d"), out.get("nascet_g")]
    dispo = [v for v in n if v is not None]
    out["nascet_max"] = max(dispo) if dispo else None
    out["cotes_recevables"] = int(out.get("recevable_d", False)) + int(out.get("recevable_g", False))
    if out["cotes_recevables"] == 0:
        out["statut"] = "aucun côté recevable"
    out["avertissements"] = " | ".join(dict.fromkeys(warnings_list))[:600]
    out["secondes"] = round(time.time() - start, 1)
    return out


def extract_series(z, cabs: dict, study_folder: str, series_uid: str,
             scan_root: pathlib.Path) -> bool:
    """Extrait UNE série depuis son .cab. Pic disque ~1 Go, quel que soit le total."""
    cab = cabs.get(study_folder)
    if cab is None:
        return False
    dest = scan_root / study_folder
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        try:
            common.extract_from_cab(z.read(cab), tmpdir)
        except Exception:                                          # noqa: BLE001
            return False
        src = next((d for d in tmpdir.rglob(series_uid) if d.is_dir()), None)
        if src is None:
            return False
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        shutil.copytree(src, dest / series_uid)
    return True


def purge_study(scan_folder: pathlib.Path, cache: pathlib.Path) -> int:
    """Supprime ce que cette exécution a extrait, et les gros intermédiaires du cache.

    Ce qui est CONSERVÉ : les masques par côté (~1 Mo), qui sont le résultat. Ce qui part :
    les DICOM (ré-extractibles depuis l'archive, jamais modifiée) et les NIfTI de travail —
    `volume.nii.gz` pèse ~190 Mo par étude, soit 22 Go pour le corpus.
    """
    freed = 0
    if scan_folder.exists():
        freed += sum(f.stat().st_size for f in scan_folder.rglob("*") if f.is_file())
        shutil.rmtree(scan_folder)
    for reason in ("volume.nii.gz", "total.nii.gz", "headneck_bones_vessels.nii.gz"):
        f = cache / reason
        if f.exists():
            freed += f.stat().st_size
            f.unlink()
    return freed


def _arguments() -> argparse.Namespace:
    """Interface en ligne de commande. Seule fonction du module qui connaît argparse."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=pathlib.Path,
                    default=common.data_root() / "derived" / "features.csv")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--device", default="mps")
    ap.add_argument("--no-inference", action="store_true",
                    help="n'utiliser que les masques déjà en cache")
    ap.add_argument("--extract", action="store_true",
                    help="extraire depuis l'archive les séries absentes du disque")
    ap.add_argument("--purge", action="store_true",
                    help="après mesure, supprimer les DICOM extraits PAR CETTE EXÉCUTION "
                         "et les NIfTI de travail. Sans cette option, 119 études "
                         "demandent ~76 Go — plus que l'espace disponible.")
    return ap.parse_args()


def _load_corpus(scan: pathlib.Path, with_archive: bool):
    """Études TSA reliées par CODES, et l'archive si l'extraction est demandée."""
    link = clinical_link()
    archive = cabs = None
    if with_archive:
        archive = common.open_archive()
        cabs = {common.study_name(c): c for c in common.list_cabs(archive)}
        print(f"archive ouverte : {len(cabs)} .cab disponibles")
    link["dossier"] = link.apply(lambda r: scan / r.study_folder / r.series_uid, axis=1)
    link["extraite"] = link.dossier.map(lambda p: p.is_dir())
    print(f"{len(link)} études TSA reliées par CODES ; "
          f"{int(link.extraite.sum())} extraites sur disque\n")
    return link, archive, cabs


def _previous_rows(out: pathlib.Path) -> dict:
    """Lignes déjà mesurées d'une exécution précédente, celles à retenter exclues."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        return {}
    previous = pd.read_csv(out)
    already_done = {r.study_folder: r for r in previous.itertuples()
            if str(getattr(r, "statut", "")) not in A_RETENTER}
    print(f"reprise : {len(already_done)} ligne(s) réellement mesurées dans {out.name}, "
          f"{len(previous) - len(already_done)} à (re)tenter\n")
    return already_done


def process_studies(link, already_done: dict, scan: pathlib.Path, archive, cabs,
              args: argparse.Namespace) -> list[dict]:
    """Extraction, mesure et purge, étude par étude. Rend une ligne par étude."""
    rows, done_count = [], 0
    for _, r in link.iterrows():
        base = {k: r[k] for k in ["study_folder", "series_uid", "study_date",
                                  *CLINICAL.values()] if k in r}
        if r.study_folder in already_done:
            rows.append({**base, **{k: v for k, v in already_done[r.study_folder]._asdict().items()
                                      if k not in base and k != "Index"}})
            continue
        # Le contrôle de --limit vient AVANT l'extraction : l'inverse extrait des dizaines
        # d'études qui ne seront jamais mesurées, donc jamais purgées. Mesuré : 55 Go
        # consommés en une exécution `--limit 1`.
        if args.limit is not None and done_count >= args.limit:
            rows.append({**base, "statut": "non traitée (--limit)"})
            continue

        extraite_ici = False
        if not r.extraite:
            if not args.extract:
                rows.append({**base, "statut": "série non extraite"})
                continue
            if common.free_bytes() < RESERVE_DISQUE:
                print(f"\n! ARRÊT : moins de {RESERVE_DISQUE / 1e9:.0f} Go libres. "
                      f"Les études restantes ne sont pas traitées.")
                rows.append({**base, "statut": "arrêt — disque plein"})
                break
            print(f"  {r.study_folder[-24:]} extraction … ", end="", flush=True)
            if not extract_series(archive, cabs, r.study_folder, r.series_uid, scan):
                print("ÉCHEC")
                rows.append({**base, "statut": "extraction impossible"})
                continue
            extraite_ici = True
            print("ok, ", end="", flush=True)

        if not extraite_ici:
            print(f"  {r.study_folder[-24:]} … ", end="", flush=True)
        cache = common.data_root() / "derived" / r.study_folder
        measurement = measure_study(r.dossier, cache, args.device, not args.no_inference)
        print(f"{measurement['statut']}"
              + (f" — NASCET max {measurement.get('nascet_max')} %" if measurement.get("nascet_max") else "")
              + f" ({measurement.get('secondes', 0):.0f} s)")
        rows.append({**base, **measurement})
        done_count += 1
        pd.DataFrame(rows).to_csv(args.out, index=False, encoding="utf-8-sig")
        if args.purge and extraite_ici:
            freed = purge_study(scan / r.study_folder, cache)
            print(f"      purge : {freed / 1e9:.2f} Go libérés, "
                  f"{common.free_bytes() / 1e9:.0f} Go restants")
    return rows


def _write(t: pd.DataFrame, out: pathlib.Path) -> None:
    """CSV pour les scripts, XLSX pour la lecture humaine."""
    # utf-8-sig : le BOM fait qu'Excel reconnaît l'UTF-8. Sans lui, tous les accents des
    # colonnes `avertissements` et `commentaire` s'affichent en mojibake — le fichier
    # paraît corrompu alors qu'il est parfaitement valide.
    t.to_csv(out, index=False, encoding="utf-8-sig")
    # Doublon en .xlsx : pas d'ambiguïté d'encodage ni de séparateur décimal.
    try:
        t.to_excel(out.with_suffix(".xlsx"), index=False)
    except Exception as exc:                                       # noqa: BLE001
        print(f"! export .xlsx impossible ({exc})")


def _summary(t: pd.DataFrame, out: pathlib.Path) -> None:
    """Ce que l'exécution a produit, et la mise en garde qui va avec."""
    print(f"\n{out}  —  {len(t)} lignes\n")
    print(t.statut.value_counts().to_string())

    measured = t[t.get("cotes_recevables", pd.Series(dtype=float)).fillna(0) > 0]
    print(f"\n{len(measured)} étude(s) avec au moins un côté recevable")
    if len(measured):
        print(f"\n{'variable cible':16s} {'événements / mesurés':>22s}")
        for c in CIBLES:
            if c in measured:
                v = pd.to_numeric(measured[c], errors="coerce")
                print(f"{c:16s} {int(v.sum()):8d} / {int(v.notna().sum()):<8d}")
        print("\n! Une corrélation établie sur une dizaine d'événements est DESCRIPTIVE.")
        print("! Ne pas en tirer un modèle prédictif : voir docs/decisions.md §7.")


def main() -> None:
    """Orchestration : appelle chaque étape, n'en réalise aucune."""
    args = _arguments()
    scan = common.dataset_dir() / "scan"
    link, archive, cabs = _load_corpus(scan, args.extract)
    already_done = _previous_rows(args.out)
    rows = process_studies(link, already_done, scan, archive, cabs, args)
    t = pd.DataFrame(rows)
    _write(t, args.out)
    _summary(t, args.out)


if __name__ == "__main__":
    main()
