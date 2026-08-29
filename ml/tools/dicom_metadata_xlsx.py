#!/usr/bin/env python3
"""Inventaire des métadonnées DICOM de chaque .cab et de chaque série, dans un classeur Excel.

    ml/tools/.venv/bin/python ml/tools/dicom_metadata_xlsx.py            # les 150 études (~17 min)
    ml/tools/.venv/bin/python ml/tools/dicom_metadata_xlsx.py --limit 5  # mise au point

Objectif : **voir quelles jointures sont possibles** entre le corpus d'images et
`BaseCarotideAnonymisee.xlsx`. Le manifeste (`inventory.py`) ne retient que ce qui sert à
choisir une série ; ici on relève tout ce qui pourrait servir de clé — identifiants,
numéro d'accession, dates, provenance, procédure — même les champs qu'on suppose vides.
C'est le seul moyen de le savoir.

Le classeur produit quatre feuilles :

| Feuille | Contenu |
|---|---|
| `series` | une ligne par série, tous les champs relevés |
| `etudes` | une ligne par étude (.cab), avec l'état de la jointure `CODES` |
| `cles_candidates` | **la feuille à lire** : pour chaque champ, taux de remplissage, nombre de valeurs distinctes, unicité par étude, et verdict de jointure |
| `anomalies` | ce qui gênerait une jointure naïve : dossiers à plusieurs patients, patients à plusieurs examens, études sans ligne clinique |
| `colonnes_excel` | les 24 colonnes du fichier clinique, pour comparer de visu |

> **Le classeur contient des identifiants patients pseudonymisés.** Il est écrit **hors du
> dépôt**, sous `$DEEPBRIDGE_DATA_ROOT/dataset/`, comme le reste des données.
"""

from __future__ import annotations

import argparse
import collections
import pathlib
import sys
import tempfile

import pandas as pd
import pydicom

import common

# Champs relevés. Regroupés par ce qu'ils pourraient apporter à une jointure — c'est la
# question posée, pas un inventaire exhaustif du standard DICOM.
CHAMPS = {
    "identité": ["PatientID", "PatientName", "PatientBirthDate", "PatientSex", "PatientAge",
                 "OtherPatientIDs", "OtherPatientNames", "IssuerOfPatientID",
                 "PatientWeight", "PatientSize"],
    "dossier": ["AccessionNumber", "StudyID", "StudyDate", "StudyTime", "StudyDescription",
                "RequestedProcedureID", "RequestedProcedureDescription",
                "ScheduledProcedureStepID", "PerformedProcedureStepID",
                "PerformedProcedureStepStartDate", "AdmissionID"],
    "provenance": ["InstitutionName", "InstitutionalDepartmentName",
                   "ReferringPhysicianName", "PerformingPhysicianName", "OperatorsName",
                   "NameOfPhysiciansReadingStudy", "Manufacturer", "ManufacturerModelName",
                   "StationName", "DeviceSerialNumber", "SoftwareVersions"],
    "acquisition": ["Modality", "SeriesNumber", "SeriesDescription", "SeriesDate",
                    "SeriesTime", "AcquisitionDate", "ProtocolName", "BodyPartExamined",
                    "ContrastBolusAgent", "SliceThickness", "KVP", "Rows", "Columns"],
}
TOUS = [c for groupe in CHAMPS.values() for c in groupe]
GROUPE = {c: g for g, cols in CHAMPS.items() for c in cols}


def lire(ds: pydicom.Dataset, champ: str):
    v = getattr(ds, champ, None)
    if v is None or v == "":
        return None
    if isinstance(v, pydicom.multival.MultiValue):
        return " / ".join(str(x) for x in v)
    return str(v)


def series_of_study(cab_bytes: bytes, study: str) -> list[dict]:
    """Décompresse l'étude une fois, lit un en-tête par série, nettoie."""
    if not any(m.lower().endswith(".dcm") for m in common.cab_members(cab_bytes)):
        return []
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        try:
            common.extract_from_cab(cab_bytes, tmpdir)
        except Exception as exc:                                  # noqa: BLE001
            print(f"  ! {study} : décompression impossible ({exc})", file=sys.stderr)
            return []
        by_series_ = collections.defaultdict(list)
        for f in tmpdir.rglob("*.dcm"):
            by_series_[f.parent].append(f)
        for folder, files in by_series_.items():
            echantillon = sorted(files)[len(files) // 2]
            try:
                ds = pydicom.dcmread(echantillon, stop_before_pixels=True, force=True)
            except Exception:                                     # noqa: BLE001
                continue
            row = {"study_folder": study, "series_dir": folder.name,
                     "n_coupes": len(files),
                     "SeriesInstanceUID": lire(ds, "SeriesInstanceUID"),
                     "StudyInstanceUID": lire(ds, "StudyInstanceUID")}
            row.update({c: lire(ds, c) for c in TOUS})
            rows.append(row)
    return rows


def feuille_cles(series: pd.DataFrame, studies: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque champ : peut-il servir de clé de jointure ? Verdict motivé."""
    n_studies = studies.study_folder.nunique()
    rows = []
    for champ in ["StudyInstanceUID", "SeriesInstanceUID", *TOUS]:
        if champ not in series:
            continue
        col = series[champ]
        rempli = col.notna().sum()
        distinctes = col.nunique(dropna=True)
        # une clé de jointure doit distinguer les ÉTUDES : une valeur par étude, et une seule
        by_study = series.dropna(subset=[champ]).groupby("study_folder")[champ].nunique()
        constant_within_study = bool((by_study <= 1).all()) if len(by_study) else False
        covered_studies = by_study.index.nunique()
        values_by_study = (series.dropna(subset=[champ])
                             .groupby(champ)["study_folder"].nunique())
        unique = bool((values_by_study <= 1).all()) if len(values_by_study) else False

        if rempli == 0:
            verdict = "VIDE — inutilisable"
        elif distinctes == 1:
            verdict = "CONSTANTE — ne distingue rien"
        elif not constant_within_study:
            verdict = "varie DANS une étude — pas une clé d'étude"
        elif covered_studies < n_studies:
            verdict = f"incomplète — {covered_studies}/{n_studies} études"
        elif unique:
            verdict = "CLÉ CANDIDATE — une valeur par étude, sans collision"
        else:
            verdict = "collisions entre études"

        rows.append({
            "champ": champ, "groupe": GROUPE.get(champ, "identifiant"),
            "séries_remplies": int(rempli), "séries_total": len(series),
            "taux_remplissage_%": round(100 * rempli / max(len(series), 1), 1),
            "valeurs_distinctes": int(distinctes),
            "études_couvertes": int(covered_studies),
            "constante_dans_une_étude": constant_within_study,
            "verdict": verdict,
        })
    return pd.DataFrame(rows).sort_values(
        ["verdict", "taux_remplissage_%"], ascending=[True, False])


def anomaly_sheet(series: pd.DataFrame, studies: pd.DataFrame) -> pd.DataFrame:
    """Ce qui gênerait une jointure naïve. Trois cas, tous rencontrés sur ce corpus."""
    rows = []
    for champ in ("PatientName", "PatientID", "StudyInstanceUID"):
        g = series.dropna(subset=[champ]).groupby("study_folder")[champ].nunique()
        for folder in g[g > 1].index:
            rows.append({"type": f"plusieurs {champ} dans un dossier",
                           "cle": folder, "detail": f"{int(g[folder])} valeurs distinctes",
                           "consequence": "le dossier ne désigne pas une acquisition unique"})
    g = series.dropna(subset=["PatientID"]).groupby("PatientID")["study_folder"].nunique()
    for pid in g[g > 1].index:
        sub = series[series.PatientID == pid]
        folders = sorted(sub.study_folder.unique())
        # Même UID d'étude ET de série ⇒ ce n'est pas un second examen, c'est la MÊME
        # acquisition livrée deux fois sous deux noms de dossier.
        doublon = sub.StudyInstanceUID.nunique() == 1 and sub.SeriesInstanceUID.nunique() == 1
        rows.append({
            "type": ("MÊME acquisition livrée en double" if doublon
                     else "PatientID partagé par plusieurs dossiers"),
            "cle": str(pid),
            "detail": " / ".join(d[-24:] for d in folders)
                      + (" — UID d'étude et de série identiques" if doublon else ""),
            "consequence": ("deux lignes cliniques pointent la même image : observations "
                            "NON indépendantes dans toute statistique" if doublon else
                            "même patient, plusieurs examens — une ligne clinique par "
                            "examen n'est pas garantie")})
    for _, r in studies[studies.jointure_CODES != "appariée"].iterrows():
        rows.append({"type": "étude sans ligne clinique", "cle": r.study_folder,
                       "detail": f"StudyDate {r.get('StudyDate')}, sexe {r.get('PatientSex')}",
                       "consequence": "non exploitable pour l'étude complications"})
    return pd.DataFrame(rows or [{"type": "aucune anomalie", "cle": "", "detail": "",
                                    "consequence": ""}])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archive", type=pathlib.Path, default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", type=pathlib.Path,
                    default=common.dataset_dir() / "metadata_dicom.xlsx")
    args = ap.parse_args()

    z = common.open_archive(args.archive)
    cabs = common.list_cabs(z)
    if args.limit:
        cabs = cabs[:args.limit]
    print(f"{len(cabs)} étude(s) .cab à lire\n")

    rows: list[dict] = []
    for i, membre in enumerate(cabs, 1):
        study = common.study_name(membre)
        print(f"[{i:3d}/{len(cabs)}] {study[-28:]} … ", end="", flush=True)
        s = series_of_study(z.read(membre), study)
        rows += s
        print(f"{len(s)} série(s)")

    series = pd.DataFrame(rows)
    if series.empty:
        raise SystemExit("Aucune série lue.")

    # une ligne par étude : ce qui est constant dans l'étude, plus la jointure CODES
    agg = {c: "first" for c in series.columns if c not in ("study_folder", "series_dir")}
    studies = series.groupby("study_folder").agg({**agg, "series_dir": "count"}).reset_index()
    studies = studies.rename(columns={"series_dir": "n_series"})

    clinique = pd.read_excel(common.dataset_dir() / "BaseCarotideAnonymisee.xlsx")
    codes = (clinique[clinique["CODES"].notna()]
             .assign(study_folder=lambda d: d["CODES"].astype(str).str.strip()))
    studies = studies.merge(codes[["study_folder", "Numéro", "DI", "femme/homme"]],
                          on="study_folder", how="left")
    studies["jointure_CODES"] = studies["Numéro"].notna().map(
        {True: "appariée", False: "AUCUNE ligne clinique"})

    cles = feuille_cles(series, studies)
    colonnes_excel = pd.DataFrame({
        "colonne": clinique.columns,
        "renseignées": [int(clinique[c].notna().sum()) for c in clinique.columns],
        "distinctes": [int(clinique[c].nunique(dropna=True)) for c in clinique.columns],
        "exemple": [str(clinique[c].dropna().iloc[0])[:60] if clinique[c].notna().any() else ""
                    for c in clinique.columns],
    })

    args.out.parent.mkdir(parents=True, exist_ok=True)
    anomalies = anomaly_sheet(series, studies)
    with pd.ExcelWriter(args.out, engine="openpyxl") as w:
        cles.to_excel(w, sheet_name="cles_candidates", index=False)
        anomalies.to_excel(w, sheet_name="anomalies", index=False)
        studies.to_excel(w, sheet_name="etudes", index=False)
        series.to_excel(w, sheet_name="series", index=False)
        colonnes_excel.to_excel(w, sheet_name="colonnes_excel", index=False)

    print(f"\n{args.out}")
    print(f"  {len(series)} séries, {studies.study_folder.nunique()} études\n")
    print(cles[["champ", "taux_remplissage_%", "valeurs_distinctes", "verdict"]]
          .to_string(index=False, max_colwidth=44))
    print(f"\njointure CODES : {(studies.jointure_CODES == 'appariée').sum()}/{len(studies)} études")


if __name__ == "__main__":
    main()
