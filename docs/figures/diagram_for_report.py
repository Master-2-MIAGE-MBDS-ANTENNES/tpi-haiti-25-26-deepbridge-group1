"""Variantes « rapport » des diagrammes de séquence : les mêmes, sans les notes.

    python3 docs/figures/diagram_for_report.py

Les diagrammes de `diagrammes-sequence.md` portent de longues notes explicatives. Elles y
sont à leur place — c'est là qu'on vient chercher le détail — mais elles TRIPLENT la largeur
du dessin, et un diagramme réduit à la largeur d'une page devient illisible : mesuré, le
texte tombe sous le millimètre de haut.

Ce script rend donc une variante SANS NOTES, dérivée de la même source. Le rapport porte
l'explication dans sa prose ; le diagramme n'a plus qu'à montrer la séquence.

**Dérivé, jamais écrit à la main.** Un diagramme de rapport recopié divergerait de celui de
la documentation, et personne ne le verrait.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

RACINE = pathlib.Path(__file__).resolve().parents[1]
DIAGRAMMES = RACINE / "diagrammes"

# Les diagrammes que le rapport reprend. `parcours-analyse` n'en fait pas partie : il ne
# porte pas de note, sa variante serait la même image.
SOURCES = ("worker-serie-dicom", "revision-masque-navigateur")

# `note over X` / `note right of X` … jusqu'à `end note`, quelle que soit l'indentation.
BLOC = re.compile(r"^[ \t]*note (?:over|right of|left of|across)\b.*?^[ \t]*end note[ \t]*\n",
                  re.M | re.S)
LIGNE = re.compile(r"^[ \t]*note (?:over|right|left)\b[^\n]*:[^\n]*\n", re.M)


def variante(nom: str) -> pathlib.Path:
    source = DIAGRAMMES / f"{nom}.puml"
    texte = LIGNE.sub("", BLOC.sub("", source.read_text(encoding="utf-8")))
    # Le nom interne décide du nom du PNG rendu par plantuml, pas celui du fichier.
    texte = texte.replace(f"@startuml {nom}", f"@startuml rapport-{nom}")
    texte = texte.replace("' Rendu :", "' VARIANTE RAPPORT, dérivée — ne pas éditer. Rendu :")
    cible = DIAGRAMMES / f"rapport-{nom}.puml"
    cible.write_text(texte, encoding="utf-8")
    return cible


if __name__ == "__main__":
    for nom in SOURCES:
        src = variante(nom)
        subprocess.run(["plantuml", "-tpng", str(src)], check=True)
        rendu = DIAGRAMMES / f"rapport-{nom}.png"
        print(f"  {rendu.relative_to(RACINE.parent)}")
        if not rendu.exists():
            sys.exit(f"plantuml n'a rien rendu pour {nom}")
