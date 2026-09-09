"""Orchestration : appelle chaque producteur et écrit le lot complet.

Ne calcule rien lui-même — il ordonne. C'est le seul module à connaître les autres."""

from __future__ import annotations

import dataclasses
import json
import pathlib

from imaging.totalseg import gap_warnings

from .contract import payload
from .masks import write_dicom_seg, write_masks
from .measurement import measure
from .previews import preview_coronal, preview_points, preview_profile
from .report import report_html, report_markdown


def build(analysis_id, patient, series_, kept, volume, spacing, seg, dest_root,
          model_label="TotalSegmentator (base)", with_dicom_seg=True) -> dict:
    """Écrit le lot complet et retourne son manifeste."""
    dest = pathlib.Path(dest_root) / str(analysis_id)
    dest.mkdir(parents=True, exist_ok=True)
    z = series_.z[kept]

    # Les réserves de trou sont formulées ICI, seul endroit du lot où `kept` et `z`
    # existent : `segment()` ne connaît ni l'un ni l'autre et ne saurait citer que
    # l'indice du volume recadré, que le viewer n'affiche nulle part. `report.py` et
    # `contract.py` lisent tous deux `seg.warnings`, donc l'enrichissement les précède.
    seg = dataclasses.replace(
        seg, warnings=[*seg.warnings,
                       *gap_warnings(seg.gaps, spacing[0], z=z, kept=kept)])

    measurements = measure(seg, spacing, z)
    files = write_masks(dest, seg, spacing, float(z[0]))
    frames = None
    if with_dicom_seg:
        f_seg, frames = write_dicom_seg(dest, series_, kept, seg)
        files.append(f_seg)

    previews = {
        "points": preview_points(dest, volume, spacing, z, seg, measurements),
        "profile": preview_profile(dest, measurements),
        "coronal": preview_coronal(dest, volume, spacing, seg),
    }
    files += list(previews.values())

    profil_json = {c: {k: v for k, v in m.items() if k != "_d"} for c, m in measurements.items()}
    f_profil = dest / "diameter_profile.json"
    f_profil.write_text(json.dumps(profil_json, ensure_ascii=False, indent=1))
    files.append(f_profil)

    md = report_markdown(analysis_id, patient, series_, seg, measurements, previews, model_label)
    f_md = dest / "report.md"
    f_md.write_text(md)
    f_html = report_html(md, dest, previews)
    files += [f_md, f_html]

    artefacts = [
        {"name": f.name,
         "kind": ("dicom_seg" if f.suffix == ".dcm" else
                  "mask" if f.name.startswith("mask_") else
                  "preview" if f.suffix == ".png" else
                  "profile" if f.name.endswith("profile.json") else "report"),
         "bytes": f.stat().st_size,
         "url": f"/analysis/{analysis_id}/outputs/{f.name}"}
        for f in sorted(files)
    ]
    result_payload = payload(analysis_id, patient, measurements, seg, artefacts,
                             model_label=model_label,
                             series_uid=getattr(series_, "series_uid", None) or None)
    f_json = dest / "analysis.json"
    f_json.write_text(json.dumps(result_payload, ensure_ascii=False, indent=1))

    return {"dir": dest, "files": sorted(files) + [f_json], "payload": result_payload,
            "measures": measurements, "seg_frames": frames}
