"""Chemin d'import des tests.

Les modules de `tools/` s'importent avec `tools/` sur `sys.path` : c'est ce que fait
Python quand on exécute `ml/tools/inventory.py`, et ce que font les notebooks. On
reproduit la même convention ici plutôt que d'en introduire une deuxième — deux façons
d'importer les mêmes modules finissent toujours par diverger.

C'est aussi pourquoi `tools/` n'a **pas** de `__init__.py` : il annoncerait un chemin
`tools.common` que les modules eux-mêmes ne savent pas honorer, puisqu'ils s'importent
entre eux en absolu (`import common`).
"""

import pathlib
import sys

ML = pathlib.Path(__file__).resolve().parents[1]
for dossier in (ML / "tools", ML / "app"):
    chemin = str(dossier)
    if chemin not in sys.path:
        sys.path.insert(0, chemin)
