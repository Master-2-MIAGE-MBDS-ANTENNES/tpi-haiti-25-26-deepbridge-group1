#!/usr/bin/env python3
"""Balayage EXHAUSTIF du corpus à la recherche d'annotations, sous toutes leurs formes.

    ml/tools/.venv/bin/python ml/tools/deep_scan.py            # 150 .cab, ~15 min
    ml/tools/.venv/bin/python ml/tools/deep_scan.py --limit 3  # mise au point

`audit_annotations.py` a établi qu'aucun fichier `.dcm` ne porte de classe SOP d'annotation.
C'est vrai, et insuffisant : il ne lisait **que les `.dcm`** (`rglob("*.dcm")`) et **que la
classe SOP**. Une mesure de radiologue peut se cacher ailleurs :

| Piste | Où elle se loge |
|---|---|
| Fichiers non-`.dcm` | 195 `.tmp` et 195 `.txt` dans les `.cab`, jamais ouverts |
| **Plans d'overlay** | groupes `60xx`, élément `3000` — annotations gravées, forme ancienne et courante |
| **Données de courbe** | groupes `50xx` — retirées du standard, mais présentes dans de vieux exports |
| **Champs de texte libre** | `ImageComments`, `StudyComments`, `AdditionalPatientHistory`, `PatientComments`… |
| `BurnedInAnnotation` | `(0028,0301)` — le fichier déclare lui-même du texte gravé dans les pixels |
| Séquences graphiques | `GraphicAnnotationSequence`, `TextObjectSequence` |
| **Tags privés** | un constructeur peut y stocker une mesure |

Le script ne conclut pas à partir d'un total : il **liste chaque trouvaille** avec son
fichier. Un compte global à zéro ne prouve rien si l'on n'a pas cherché au bon endroit.
"""

from __future__ import annotations

import argparse
import collections
import csv
import pathlib
import re
import sys
import tempfile

import pydicom

import common

# Un corpus réel contient des tags privés malformés — vu ici : (01F1,1026) déclaré 'UN'
# avec 6 octets pour un format qui en attend 8. Sans cette tolérance, pydicom lève et un
# seul élément corrompu interrompt le balayage des 150 études.
pydicom.config.convert_wrong_length_to_UN = True

ANNOTATION_UIDS = {
    "1.2.840.10008.5.1.4.1.1.481.3": "RT Structure Set",
    "1.2.840.10008.5.1.4.1.1.66.4": "Segmentation",
    "1.2.840.10008.5.1.4.1.1.66.5": "Surface Segmentation",
    "1.2.840.10008.5.1.4.1.1.11.1": "Grayscale Softcopy Presentation State",
    "1.2.840.10008.5.1.4.1.1.11.2": "Color Softcopy Presentation State",
    "1.2.840.10008.5.1.4.1.1.88.11": "Basic Text SR",
    "1.2.840.10008.5.1.4.1.1.88.22": "Enhanced SR",
    "1.2.840.10008.5.1.4.1.1.88.33": "Comprehensive SR",
}

# Champs de texte libre où un radiologue peut écrire une mesure.
TEXTS = ["ImageComments", "StudyComments", "SeriesDescription", "StudyDescription",
          "AdditionalPatientHistory", "PatientComments", "AdmittingDiagnosesDescription",
          "RequestedProcedureComments", "ReasonForStudy", "DerivationDescription",
          "ImageType", "ContentDescription", "TextValue"]

# Ce qui ressemble à une mesure : un pourcentage, un diamètre, un mot du domaine.
INTERESSANT = re.compile(
    r"(\d{1,3}\s?%|\bmm\b|st[ée]nos|nascet|ecst|carotid|diam|plaque|calcif|occlus)", re.I)

# Valeurs de description banales : les signaler noierait les vraies trouvailles.
BANAL = re.compile(r"^(TSA|TSAO|CRANE|Scout|SCOUT|DOSE|Dose Report|ORIGINAL|DERIVED|"
                   r"AXIAL|HELIX|SECONDARY|PRIMARY|LOCALIZER|CT_SR|[\d./\\ -]*)$")


def _elements(ds: pydicom.Dataset):
    """Parcourt les éléments un à un, en sautant ceux qui ne se décodent pas.

    `for elem in ds` échoue en bloc dès qu'un élément est illisible : on perdrait tout
    l'en-tête à cause d'un seul octet. Ici on perd l'élément, pas le fichier.
    """
    for tag in list(ds.keys()):
        try:
            yield ds[tag]
        except Exception:                                          # noqa: BLE001
            continue


def sonder(ds: pydicom.Dataset, path: str) -> list[dict]:
    """Toutes les traces d'annotation d'un en-tête. Une ligne par trouvaille."""
    findings = []
    uid = str(getattr(ds, "SOPClassUID", "") or "")
    if uid in ANNOTATION_UIDS:
        findings.append({"type": "classe SOP d'annotation",
                            "detail": ANNOTATION_UIDS[uid], "fichier": path})

    for elem in _elements(ds):
        g = elem.tag.group
        if 0x6000 <= g <= 0x601E:
            findings.append({"type": "plan d'overlay",
                                "detail": f"({g:04x},{elem.tag.element:04x}) {elem.name}",
                                "fichier": path})
        elif 0x5000 <= g <= 0x501E:
            findings.append({"type": "données de courbe",
                                "detail": f"({g:04x},{elem.tag.element:04x})",
                                "fichier": path})

    if str(getattr(ds, "BurnedInAnnotation", "")).upper() == "YES":
        findings.append({"type": "BurnedInAnnotation = YES",
                            "detail": "texte gravé déclaré dans les pixels",
                            "fichier": path})

    for champ in ("GraphicAnnotationSequence", "TextObjectSequence",
                  "ContentSequence", "MeasuredValueSequence"):
        if champ in ds:
            findings.append({"type": "séquence graphique ou de mesure",
                                "detail": champ, "fichier": path})

    for champ in TEXTS:
        v = getattr(ds, champ, None)
        if v is None:
            continue
        text = " / ".join(str(x) for x in v) if isinstance(v, pydicom.multival.MultiValue) else str(v)
        text = text.strip()
        if text and INTERESSANT.search(text) and not BANAL.match(text):
            findings.append({"type": f"texte libre : {champ}",
                                "detail": text[:120], "fichier": path})

    prives = [e for e in _elements(ds) if e.tag.is_private and e.VR in ("LO", "LT", "ST", "UT", "SH")]
    for e in prives:
        text = str(e.value).strip()
        if text and INTERESSANT.search(text) and not BANAL.match(text):
            findings.append({"type": "tag privé porteur de texte",
                                "detail": f"({e.tag.group:04x},{e.tag.element:04x}) "
                                          f"{text[:90]}", "fichier": path})
    return findings


def scan_study(cab_bytes: bytes, study: str) -> tuple[list[dict], collections.Counter]:
    compte = collections.Counter()
    findings: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)
        try:
            common.extract_from_cab(cab_bytes, tmpdir)
        except Exception as exc:                                    # noqa: BLE001
            print(f"  ! {study} : décompression impossible ({exc})", file=sys.stderr)
            return findings, compte

        for f in sorted(tmpdir.rglob("*")):
            if not f.is_file():
                continue
            compte[f.suffix.lower() or "(sans extension)"] += 1
            octets = f.read_bytes() if f.stat().st_size < 2_000_000 else f.open("rb").read(4096)
            est_dicom = len(octets) > 132 and octets[128:132] == b"DICM"
            if not est_dicom:
                # fichier non-DICOM : on regarde s'il porte du texte exploitable
                compte["non-DICOM"] += 1
                if f.stat().st_size == 0:
                    compte["non-DICOM vide"] += 1
                    continue
                try:
                    text = octets.decode("latin-1")
                except Exception:                                   # noqa: BLE001
                    continue
                if INTERESSANT.search(text):
                    findings.append({"type": "fichier non-DICOM porteur de texte",
                                        "detail": text[:120].replace("\n", " | "),
                                        "fichier": f"{study}/{f.name}"})
                continue
            try:
                ds = pydicom.dcmread(f, stop_before_pixels=True, force=True)
            except Exception:                                       # noqa: BLE001
                compte["illisible"] += 1
                continue
            compte["DICOM lus"] += 1
            try:
                findings += sonder(ds, f"{study}/{f.name}")
            except Exception as exc:                                # noqa: BLE001
                compte["en-tête partiellement illisible"] += 1
                findings.append({"type": "en-tête illisible",
                                    "detail": f"{type(exc).__name__}: {exc}"[:110],
                                    "fichier": f"{study}/{f.name}"})
    return findings, compte


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--archive", type=pathlib.Path, default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", type=pathlib.Path,
                    default=common.dataset_dir() / "deep_scan.csv")
    args = ap.parse_args()

    z = common.open_archive(args.archive)
    cabs = common.list_cabs(z)[: args.limit]
    print(f"{len(cabs)} étude(s) à balayer\n")

    toutes: list[dict] = []
    global_compte = collections.Counter()
    for i, membre in enumerate(cabs, 1):
        study = common.study_name(membre)
        t, c = scan_study(z.read(membre), study)
        toutes += t
        global_compte.update(c)
        mark = f"  <-- {len(t)} trouvaille(s)" if t else ""
        print(f"[{i:3d}/{len(cabs)}] {study[-26:]} {c['DICOM lus']:5d} DICOM, "
              f"{c['non-DICOM']:3d} autres{mark}", flush=True)

    print("\n" + "=" * 72)
    print("COMPTES")
    for k, v in sorted(global_compte.items()):
        print(f"  {k:22s} {v:7d}")

    print("\nTROUVAILLES")
    if not toutes:
        print("  aucune — et cette fois la recherche portait sur TOUS les fichiers,")
        print("  les overlays, les courbes, les textes libres et les tags privés.")
    else:
        par_type = collections.Counter(t["type"] for t in toutes)
        for k, v in par_type.most_common():
            print(f"  {v:5d}  {k}")
        print("\n  Détail (30 premières) :")
        for t in toutes[:30]:
            print(f"    [{t['type']}] {t['detail']}")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["type", "detail", "fichier"])
        w.writeheader()
        w.writerows(toutes)
    print(f"\n{args.out}  ({len(toutes)} ligne(s))")


if __name__ == "__main__":
    main()
