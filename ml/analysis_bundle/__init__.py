"""Fabrique le **lot de sorties** d'une analyse : masques, aperçus, profils, rapport, payload.

Préfiguration de `write_outputs` (docs/plan-implementation-segmentation.md §5.3.2) et des
routes `GET /analysis/{id}/outputs[/{fichier}]` (§5.4). Le worker écrira exactement ces
fichiers sous `/data/outputs/{analysis_id}/` ; ici on les écrit sur l'hôte pour que le
backend et le frontend puissent coder contre des fixtures réelles avant que la chaîne ne
tourne en conteneur.

Trois formats de masque, parce qu'ils ne servent pas au même public :

| Fichier | Pour qui | Pourquoi |
|---|---|---|
| `mask_{right,left}.nii.gz` | ML, scripts, 3D Slicer | format interne, léger, ré-inférençable |
| `carotid_seg.dcm` (DICOM SEG) | **frontend / cornerstone3d** | référence chaque frame par le `SOPInstanceUID` de la coupe source : l'alignement avec la série affichée est porté par le fichier, pas recalculé côté client |
| `preview_*.png` | médecin | lisible sans visionneuse, va dans le rapport |

Le DICOM SEG est volumineux (masque binaire non compressé, ~34 Mo pour 500 coupes) mais se
gzippe à ~0,1 Mo : **activer la compression sur la route qui le sert**, c'est un facteur 300.

Découpé en modules depuis le 27/08/2026 : un producteur de sortie par module, chacun
changeant pour sa propre raison (le format d'échange, le rapport médecin, le contrat
backend). Ce fichier n'est qu'une façade : `import analysis_bundle as ab` puis
`ab.build(...)` continue de fonctionner à l'identique.
"""

from .assembly import build
from .contract import payload
from .labels import COLORS, LABELS
from .masks import write_dicom_seg, write_masks
from .measurement import measure, stenosis_result
from .previews import preview_coronal, preview_points, preview_profile
from .report import report_html, report_markdown

__all__ = [
    "build", "measure", "stenosis_result", "write_masks", "write_dicom_seg",
    "preview_points", "preview_coronal", "preview_profile",
    "report_markdown", "report_html", "payload", "COLORS", "LABELS",
]
