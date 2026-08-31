"""Les outils de l'hôte démarrent-ils encore ?

Question naïve, et pourtant : un déplacement de module a déjà cassé les CINQ d'un coup
alors que `ruff check` et `pytest` étaient verts. Ruff triait `imaging` avant `common`,
qui pose la racine `sys.path` — les imports partaient dans le désordre et aucun outil ne
démarrait. Il a fallu les LANCER pour s'en apercevoir.

`--help` suffit : il exerce toute la chaîne d'import du module sans toucher au corpus ni
au réseau. C'est le moins cher des tests qui vérifie ce que ni le lint ni les tests
unitaires ne regardent.
"""

import pathlib
import subprocess
import sys

import pytest

TOOLS = pathlib.Path(__file__).resolve().parents[1] / "tools"

# Les cinq outils appelés à la main dans le README et les notebooks. Un outil ajouté ici
# le jour où il gagne une entrée dans `ml/tools/README.md`.
NAMES = ["feature_table", "annotation_kit", "audit_annotations", "deep_scan",
         "extract_studies"]


@pytest.mark.parametrize("name", NAMES)
def test_tool_starts(name):
    script = TOOLS / f"{name}.py"
    assert script.exists(), f"{script} a disparu — mettre à jour cette liste"
    done = subprocess.run([sys.executable, str(script), "--help"],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, (
        f"`{name}.py --help` a échoué ({done.returncode}). C'est presque toujours un "
        f"import, pas un argument :\n{done.stderr[-800:]}")
