#!/usr/bin/env python
"""Teste une jointure candidate entre l'Excel clinique et les études d'imagerie.

Il n'existe AUCUNE clé de jointure dans les données : la colonne `Numéro` de l'Excel est un
compteur 1..658, sans rapport avec le `PatientID` DICOM (10 chiffres anonymisés), et la date
de naissance a été effacée des en-têtes DICOM.

Hypothèse testée ici : le scanner précède l'intervention de quelques jours, donc
    (sexe identique) ET (0 <= DI - StudyDate <= fenêtre)
devrait désigner une ligne unique.

C'est une HYPOTHÈSE. Ce script ne fait que mesurer son taux d'unicité et écrire un rapport ;
il n'écrit rien en base. Tant que le taux n'est pas jugé acceptable, aucun appariement ne
doit être considéré comme acquis.

Sortie: $DEEPBRIDGE_DATA_ROOT/dataset/join_report.csv
"""

from __future__ import annotations

import argparse
import csv
import datetime
import pathlib

import openpyxl

import common

EXCEL_EPOCH = datetime.date(1899, 12, 30)   # décalage Excel (bug 1900 inclus)

COL_NUMERO, COL_DDN, COL_DI, COL_SEXE = 2, 3, 4, 7   # B, C, D, G


def to_date(value) -> datetime.date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return EXCEL_EPOCH + datetime.timedelta(days=int(float(value)))
    except (TypeError, ValueError):
        return None


def norm_sex(value) -> str:
    """Normalise la colonne « femme/homme » de l'Excel vers le M/F du DICOM.

    La colonne est NUMÉRIQUE, pas textuelle : 1 (463 lignes) et 0 (188 lignes).
    Le sens retenu est **0 = femme, 1 = homme** :
      - l'intitulé « femme/homme » énumère dans cet ordre ;
      - le ratio observé 71/29 en faveur de la valeur 1 correspond à la prédominance
        masculine connue de la chirurgie carotidienne (~70/30).
    Une inversion de ce mapping ne réduirait pas le nombre d'appariements : elle
    exclurait le bon et pourrait promouvoir un mauvais candidat au rang d'« unique ».
    À reconfirmer auprès de l'encadrant.
    """
    s = str(value or "").strip().upper()
    if s in {"0", "0.0"} or s.startswith("F") or s.startswith("W"):
        return "F"
    if s in {"1", "1.0"} or s.startswith("H") or s.startswith("M"):
        return "M"
    return ""


def load_clinical(path: pathlib.Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r or len(r) < COL_SEXE:
            continue
        numero = r[COL_NUMERO - 1]
        di = to_date(r[COL_DI - 1])
        if numero is None or di is None:
            continue
        rows.append({
            "numero": str(numero).strip(),
            "ddn": to_date(r[COL_DDN - 1]),
            "di": di,
            "sex": norm_sex(r[COL_SEXE - 1]),
        })
    wb.close()
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--window", type=int, default=60,
                    help="fenêtre max en jours entre le scanner et l'intervention")
    args = ap.parse_args()

    ds = common.dataset_dir()
    manifest = ds / "manifest.csv"
    excel = ds / "BaseCarotideAnonymisee.xlsx"
    for p in (manifest, excel):
        if not p.exists():
            raise SystemExit(f"Fichier manquant: {p}")

    clinical = load_clinical(excel)
    print(f"{len(clinical)} lignes cliniques exploitables (DI + Numéro renseignés)")

    with manifest.open() as fh:
        series = list(csv.DictReader(fh))
    studies = {}
    for row in series:
        key = row["study_folder"]
        if key not in studies and row["study_date"]:
            studies[key] = row
    print(f"{len(studies)} études avec une date d'acquisition")

    out = ds / "join_report.csv"
    stats = {"unique": 0, "ambigu": 0, "aucun": 0}
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["study_folder", "n_candidats", "study_date", "sex",
                    "meilleur_numero", "meilleur_di", "ecart_jours"])
        for study, row in sorted(studies.items()):
            try:
                sdate = datetime.datetime.strptime(row["study_date"], "%Y%m%d").date()
            except ValueError:
                continue
            sex = row["sex"].strip().upper()
            cands = [c for c in clinical
                     if (not sex or not c["sex"] or c["sex"] == sex)
                     and 0 <= (c["di"] - sdate).days <= args.window]
            cands.sort(key=lambda c: (c["di"] - sdate).days)
            best = cands[0] if cands else None
            w.writerow([study, len(cands), sdate, sex,
                        best["numero"] if best else "",
                        best["di"] if best else "",
                        (best["di"] - sdate).days if best else ""])
            stats["unique" if len(cands) == 1 else "ambigu" if cands else "aucun"] += 1

    total = sum(stats.values()) or 1
    print(f"\nRapport écrit dans {out}  (fenêtre = {args.window} j)")
    for k in ("unique", "ambigu", "aucun"):
        print(f"  {k:8s} {stats[k]:4d}  ({100*stats[k]/total:5.1f} %)")

    # Unicité INVERSE : deux études peuvent revendiquer la même ligne clinique et
    # paraître « uniques » chacune de son côté. Sans ce contrôle, la jointure semble
    # bonne alors qu'elle attribue le même patient à deux scanners différents.
    with out.open() as fh:
        claimed = [r["meilleur_numero"] for r in csv.DictReader(fh)
                   if r["n_candidats"] == "1" and r["meilleur_numero"]]
    dupes = {n for n in claimed if claimed.count(n) > 1}
    print(f"\n  lignes cliniques revendiquées par 2 études ou plus : {len(dupes)}")
    if dupes:
        print(f"    ex. {sorted(dupes)[:8]}")
        print("    -> l'unicité n'est vraie que dans un sens : jointure NON exploitable telle quelle.")

    print("\nLa jointure n'est exploitable que si 'unique' domine ET que l'unicité inverse tient.")
    print("Vérifier 3 appariements à la main avant d'en tirer la moindre conclusion.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
