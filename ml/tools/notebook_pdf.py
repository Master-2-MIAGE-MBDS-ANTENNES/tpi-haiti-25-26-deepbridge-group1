#!/usr/bin/env python3
"""Exporte un notebook exécuté en PDF (nbconvert → LaTeX → XeLaTeX).

    ml/tools/.venv/bin/python ml/tools/notebook_pdf.py ml/notebooks/02-*.ipynb

`jupyter nbconvert --to pdf` échoue tel quel sur ces notebooks. Trois correctifs sont
appliqués au `.tex` intermédiaire, chacun pour une raison précise :

  1. **`\\newcounter{none}`.** pandoc ≥ 3.1.7 émet `\\def\\LTcaptype{none}` avant chaque
     tableau ; sans ce compteur, XeLaTeX s'arrête sur « No counter 'none' defined ».
  2. **Caractères hors police.** `≤`, `≥`, `≠`, `⚠` n'existent pas dans Latin Modern :
     XeLaTeX les **supprime silencieusement**. Un « ≤ 1,01 mm » qui devient « 1,01 mm »
     change le sens d'un avertissement — ils sont donc remplacés par leur équivalent maths.
  3. **Marges resserrées.** Les montages de coupes font 13 pouces de large ; avec les
     marges par défaut ils deviennent illisibles.

> **Le PDF contient les sorties du notebook, donc des coupes scanner de patients.** Il est
> écrit par défaut sous `$DEEPBRIDGE_DATA_ROOT/derived/`, **hors du dépôt** (voir
> `docs/decisions.md` §5). Ne pas le committer, ne pas l'envoyer par un canal non maîtrisé.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import common

# Remplacements appliqués au .tex : sans eux, XeLaTeX les efface sans rien dire.
# Volontairement en ASCII et non en mode mathématique : ces caractères apparaissent aussi
# dans les sorties `Verbatim`, où `$\leq$` serait interprété comme une commande.
SUBSTITUTIONS = {"≤": "<=", "≥": ">=", "≠": "!=", "⚠️": "!!", "⚠": "!!"}

PREAMBULE = r"\newcounter{none}  % pandoc >= 3.1.7 émet \def\LTcaptype{none}"

# Les montages de coupes font 13 pouces de large : avec les marges d'un pouce du gabarit
# nbconvert, ils deviennent illisibles.
MARGINS = (re.compile(r"\\geometry\{verbose,tmargin=[^}]*\}"),
          r"\geometry{verbose,tmargin=2cm,bmargin=2cm,lmargin=2cm,rmargin=2cm}")


def has_outputs(notebook: pathlib.Path) -> bool:
    import json
    nb = json.loads(notebook.read_text())
    return any(c.get("outputs") for c in nb["cells"] if c["cell_type"] == "code")


def export(notebook: pathlib.Path, out_dir: pathlib.Path, keep_tex: bool = False) -> pathlib.Path:
    notebook = notebook.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not has_outputs(notebook):
        print(f"! {notebook.name} n'a aucune sortie : le PDF n'aura ni figure ni résultat.\n"
              f"! Exécuter le notebook d'abord (Jupyter, ou nbconvert --execute).")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "latex",
                        "--output-dir", str(tmp), str(notebook)], check=True)
        tex = tmp / f"{notebook.stem}.tex"
        source = tex.read_text()

        ancre = re.search(r"^\s*\\usepackage\{longtable\}.*$", source, re.M)
        if not ancre:
            raise SystemExit("Préambule inattendu : \\usepackage{longtable} introuvable.")
        source = source[:ancre.end()] + "\n    " + PREAMBULE + source[ancre.end():]
        # lambda : le remplacement contient \g, que re.sub lirait comme une référence.
        source, n = MARGINS[0].subn(lambda _: MARGINS[1], source)
        if not n:
            print("! marges du gabarit non trouvées : les figures larges seront tassées")
        for brut, remplacement in SUBSTITUTIONS.items():
            source = source.replace(brut, remplacement)
        tex.write_text(source)

        for passe in (1, 2):        # deux passes : références et longtables
            r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error",
                                tex.name], cwd=tmp, capture_output=True, text=True)
            if r.returncode:
                journal = (tmp / f"{notebook.stem}.log").read_text(errors="replace")
                errors = [row for row in journal.splitlines() if row.startswith("!")][:5]
                raise SystemExit(f"XeLaTeX a échoué (passe {passe}) :\n  " + "\n  ".join(errors))

        missing = re.findall(r"Missing character: There is no (\S+)",
                               (tmp / f"{notebook.stem}.log").read_text(errors="replace"))
        if missing:
            print(f"! caractères absents de la police, EFFACÉS du PDF : {sorted(set(missing))}\n"
                  f"! les ajouter à SUBSTITUTIONS dans {pathlib.Path(__file__).name}")

        cible = out_dir / f"{notebook.stem}.pdf"
        shutil.copy(tmp / f"{notebook.stem}.pdf", cible)
        if keep_tex:
            shutil.copy(tex, out_dir / tex.name)
    return cible


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("notebooks", nargs="+", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=None,
                    help="dossier de sortie (défaut : $DEEPBRIDGE_DATA_ROOT/derived, "
                         "hors du dépôt — le PDF contient des coupes patient)")
    ap.add_argument("--keep-tex", action="store_true", help="conserver aussi le .tex")
    args = ap.parse_args()

    out_dir = args.out or (common.data_root() / "derived")
    for nb in args.notebooks:
        pdf = export(nb, out_dir, keep_tex=args.keep_tex)
        print(f"{pdf}  ({pdf.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
