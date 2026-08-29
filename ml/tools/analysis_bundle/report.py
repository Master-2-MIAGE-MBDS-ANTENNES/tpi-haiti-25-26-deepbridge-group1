"""Rapport lisible par le médecin, en Markdown puis en HTML autoportant."""

from __future__ import annotations

import base64
import datetime as _dt
import pathlib
import re

from .labels import LABELS
from .measurement import stenosis_result


def _tableau(measurements) -> str:
    rows = ["| Carotide | D_sténose | D_distal | D_bulbe | NASCET | ECST | Verdict |",
              "|---|---|---|---|---|---|---|"]
    for side, m in measurements.items():
        r = stenosis_result(m)
        if r is None:
            rows.append(f"| {LABELS[side]} | — | — | — | — | — | "
                          f"**mesure non recevable** |")
        else:
            rows.append(f"| {LABELS[side]} | {r['d_stenosis']:.2f} mm | "
                          f"{r['d_distal']:.2f} mm | {r['d_bulb']:.2f} mm | "
                          f"**{r['nascet_percent']} %** | {r['ecst_percent']} % | "
                          f"{r['severity']} |")
    return "\n".join(rows)


def report_markdown(analysis_id, patient, series_, seg, measurements, previews, model_label) -> str:
    horodatage = _dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    warnings_list = list(seg.warnings) + [w for m in measurements.values() for w in m["warnings"]]
    admissibles = [c for c, m in measurements.items() if m["admissible"]]

    blocs = [
        f"# Analyse carotidienne — {patient['display_name']}",
        "",
        "> **Patient fictif.** Aucun lien n'existe entre les images du corpus et les "
        "données cliniques du CHU — l'appariement par date et sexe n'est unique que dans "
        "~9 % des cas (exploration du corpus, notebook 01). Cette identité est donc "
        "inventée pour la démonstration, et n'est rattachée à aucun dossier réel.",
        "",
        "| Champ | Valeur |",
        "|---|---|",
        f"| Analyse | `{analysis_id}` |",
        f"| Série | {series_.description} — {len(series_)} coupes, "
        f"{series_.pixel_spacing[0]:.3f} mm dans le plan |",
        f"| Segmentation | {model_label}, tâches {', '.join(seg.tasks)} |",
        f"| Généré le | {horodatage} |",
        "",
        "## Ce qui a été mesuré",
        "",
        _tableau(measurements),
        "",
        "Le NASCET compare le diamètre au point le plus serré au diamètre de la carotide "
        "interne **distale saine**. Les trois diamètres sont pris par sphère inscrite en 3D, "
        "en millimètres réels — pas en pixels.",
        "",
        f"![Les trois points mesurés]({previews['points'].name})",
        "",
        f"![Profil de diamètre]({previews['profile'].name})",
        "",
        "## La segmentation, vue de face",
        "",
        f"![Projection coronale]({previews['coronal'].name})",
        "",
    ]

    if warnings_list:
        blocs += ["## Ce que la machine refuse d'affirmer", ""]
        blocs += [f"- {w}" for w in warnings_list]
        blocs += [""]
    if len(admissibles) < 2:
        blocs += [
            "> Un côté sans chiffre n'est pas un oubli : le masque y est interrompu, et un "
            "minimum de diamètre lu dans un trou de masque produirait une sténose « sévère » "
            "qui n'existe pas. **Ce côté doit être mesuré à la main sur la console.**", ""]

    blocs += [
        "## Limites — à lire avant toute décision",
        "",
        "- **Aucune validation clinique.** Le corpus ne contient aucune annotation de "
        "référence : ni Dice, ni NASCET de radiologue à opposer à ces chiffres.",
        "- **Probabilité de succès, risque de complication et recommandation sont des "
        "valeurs de remplissage** dans cette version — elles ne proviennent d'aucun modèle "
        "de risque entraîné et ne doivent pas être lues comme un pronostic.",
        "- La mesure suppose la segmentation juste. Les images ci-dessus sont là pour que "
        "ce contrôle soit fait par un médecin, pas pour illustrer.",
        "",
    ]
    return "\n".join(blocs)


def report_html(markdown_text: str, dest: pathlib.Path, previews: dict) -> pathlib.Path:
    """Rapport autonome : images en base64, ouvrable et imprimable sans le reste du lot."""
    text = markdown_text
    for f in previews.values():
        b64 = base64.b64encode(f.read_bytes()).decode()
        text = text.replace(f"({f.name})", f"(data:image/png;base64,{b64})")

    def enrichi(t: str) -> str:
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
        return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)

    body, tableau, liste = [], False, False

    def ferme():
        nonlocal tableau, liste
        if tableau:
            body.append("</table>")
            tableau = False
        if liste:
            body.append("</ul>")
            liste = False

    for row in text.split("\n"):
        if row.startswith("|"):
            cellules = [c.strip() for c in row.strip("|").split("|")]
            if set("".join(cellules)) <= set("-: "):     # ligne de séparation Markdown
                continue
            if liste:
                ferme()
            if not tableau:
                body.append("<table>")
                tableau = True
            body.append("<tr>" + "".join(f"<td>{enrichi(c)}</td>" for c in cellules) + "</tr>")
            continue
        if row.startswith("- "):
            if tableau:
                ferme()
            if not liste:
                body.append("<ul>")
                liste = True
            body.append(f"<li>{enrichi(row[2:])}</li>")
            continue
        ferme()
        if row.startswith("!["):
            alt, src = row[2:].split("](", 1)
            body.append(f'<img alt="{alt}" src="{src[:-1]}">')
        elif row.startswith("### "):
            body.append(f"<h3>{enrichi(row[4:])}</h3>")
        elif row.startswith("## "):
            body.append(f"<h2>{enrichi(row[3:])}</h2>")
        elif row.startswith("# "):
            body.append(f"<h1>{enrichi(row[2:])}</h1>")
        elif row.startswith("> "):
            body.append(f"<blockquote>{enrichi(row[2:])}</blockquote>")
        elif row.strip():
            body.append(f"<p>{enrichi(row)}</p>")
    ferme()

    style = ("body{max-width:52rem;margin:2rem auto;padding:0 1rem;"
             "font:15px/1.6 -apple-system,Segoe UI,sans-serif;color:#1f2937}"
             "img{max-width:100%;border:1px solid #e5e7eb;border-radius:.5rem;margin:1rem 0}"
             "table{border-collapse:collapse;width:100%;margin:1rem 0;font-size:14px}"
             "td{border:1px solid #e5e7eb;padding:.4rem .6rem}"
             "tr:first-child td{background:#f9fafb;font-weight:600}"
             "code{background:#f3f4f6;padding:.1rem .3rem;border-radius:.25rem;font-size:13px}"
             "blockquote{border-left:3px solid #f59e0b;background:#fffbeb;margin:1rem 0;"
             "padding:.6rem 1rem;border-radius:0 .4rem .4rem 0}"
             "h1{font-size:1.6rem}h2{font-size:1.2rem;margin-top:2rem}")
    f = dest / "report.html"
    f.write_text("<!doctype html><meta charset='utf-8'>"
                 "<title>Analyse carotidienne</title>"
                 f"<style>{style}</style>" + "\n".join(body))
    return f

