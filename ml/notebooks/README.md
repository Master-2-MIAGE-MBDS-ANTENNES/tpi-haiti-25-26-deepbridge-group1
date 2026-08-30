# Notebooks d'exploration

Analyses reproductibles du corpus CHU Nice. Chaque conclusion consignée dans
[`docs/decisions.md`](../../docs/decisions.md) peut être re-vérifiée ici, plutôt que d'avoir à
faire confiance au rapport.

| Notebook | Contenu |
|---|---|
| `01-exploration-corpus.ipynb` | Volumétrie, recherche d'annotations, sélection des séries, test de la jointure clinique |
| `02-segmentation-et-mesure.ipynb` | Chaîne complète sur une série : DICOM entier → repérage du cou → volume recadré → segmentation → diamètres et NASCET |
| `03-sorties-et-contrat.ipynb` | Ce qu'une analyse rend : masques (NIfTI et DICOM SEG), aperçus, profil, rapport médecin, payload JSON, et ce que backend et frontend doivent en faire. Côté frontend, la suite est dans [`docs/frontend-fixtures.md`](../../docs/frontend-fixtures.md) |
| `04-continuite-du-masque.ipynb` | Pourquoi le masque carotidien est interrompu, comment on le répare et quand on refuse de le faire, voir [`docs/continuite-masque.md`](../../docs/continuite-masque.md) |
| `05-annotations-radiologue.ipynb` | Les annotations gravées dans les pixels par le radiologue, et le fait que **ces images ne sont pas anonymisées** ([decisions §10](../../docs/decisions.md)) |
| `06-contour-actif.ipynb` | Suivre le vaisseau puis délimiter la lumière : méthode de Tang & van Walsum, et les deux erreurs rencontrées ([`docs/contour-actif.md`](../../docs/contour-actif.md)) |
| `07-reperage-yolo.ipynb` | Détection par coupe avec YOLO11 : ce qu'elle apporte à la bifurcation, et pourquoi le jeu bootstrappé ne suffit pas ([`docs/reperage-yolo.md`](../../docs/reperage-yolo.md)) |

## Lancer

Python 3.13 est requis. Python 3.14 fait échouer matplotlib (`RecursionError` dans
`Path.deepcopy`) et n'est pas encore couvert par pandas 2.2.

```bash
python3.13 -m venv ml/tools/.venv
ml/tools/.venv/bin/pip install -r ml/tools/requirements.txt
ml/tools/.venv/bin/jupyter lab ml/notebooks/
```

Le venv est partagé avec les scripts de [`ml/tools/`](../tools/README.md) : les notebooks
importent `common.py` et réutilisent `manifest.csv` au lieu de dupliquer la logique.

## Prérequis de données

| Notebook | Section | Dépend de |
|---|---|---|
| 01 | 1 et 2 (volumétrie, annotations) | l'archive zip seule |
| 01 | 2.bis (audit exhaustif) | `annotation_audit.csv`, produit par `ml/tools/audit_annotations.py` (~17 min) |
| 01 | 3 et 4 (séries, jointure) | `manifest.csv`, produit par `ml/tools/inventory.py` (~17 min) |
| 02 | 1 à 3 (chargement, cou, recadrage) | le corpus extrait sous `$DEEPBRIDGE_DATA_ROOT/dataset/scan/` |
| 02 | 4 (segmentation, mesure) | idem, plus TotalSegmentator pour la vraie segmentation, sinon repli signalé |
| 02 | 4, ré-exécutions | le cache des masques sous `$DEEPBRIDGE_DATA_ROOT/derived/<série>/` |
| 03 | tout | le cache du 02 pour la série `20120611_TSA` (aucune inférence relancée) et `highdicom` |
| 07 | 1 à 2 | le cache des masques, et une source d'image par étude : `volume.nii.gz` s'il a survécu, sinon la série extraite sous `dataset/scan/` |
| 07 | 3 à 5 | ultralytics (`pip install ultralytics`), sinon les sections s'annoncent sautées |
| 07 | 4, ré-exécutions | les poids sous `$DEEPBRIDGE_DATA_ROOT/derived/yolo_runs/` ; `ENTRAINER = False` interdit tout réentraînement |

Le notebook 02 n'installe pas TotalSegmentator. Il pèse environ 1,7 Go avec torch et les poids
nnU-Net, et l'inférence se compte en minutes. Sans lui, la section 4 bascule sur une
segmentation de secours par seuillage HU en l'affichant en clair : la chaîne de mesure est
démontrée, les chiffres n'ont aucune valeur clinique. Pour la vraie segmentation :

```bash
ml/tools/.venv/bin/pip install TotalSegmentator nibabel SimpleITK
```

Mesuré sur ce corpus (MacBook Apple Silicon, `device="mps"`, `fast=False`, volume cervical
d'environ 520 coupes) : environ 2 min par tâche, deux tâches par série. Le résultat est mis en
cache sous `$DEEPBRIDGE_DATA_ROOT/derived/<série>/`, hors du dépôt puisqu'un masque dérivé d'un
scanner reste une donnée patient, si bien qu'une deuxième exécution du notebook est immédiate.
Régler `INFERENCE = False` dans la cellule 4.1 pour interdire toute inférence et n'utiliser que
ce cache.

Le notebook 01, section 2, comporte une contre-épreuve qui décompresse une étude entière. Elle
demande `cabextract` (`brew install cabextract`), environ 30 s et 700 Mo temporaires, nettoyés
automatiquement.

## Conventions

**Aucune donnée patient dans les sorties.** Les cellules affichent des agrégats, des
identifiants d'étude anonymisés et des comptages, jamais un nom, une date de naissance ou un
identifiant patient exploitable. `ml/notebooks/` est versionné, contrairement à `data/`.

**Les notebooks 02 et 07 écrivent hors du dépôt.** Le jeu YOLO (`derived/yolo/`) est fait de PNG
de coupes patient. Ultralytics a deux comportements qui salissent le dépôt si on les laisse
faire, et le notebook 07 neutralise les deux : `project=` renvoie les sorties d'entraînement
vers `derived/yolo_runs/`, sans quoi `runs/` atterrit dans le dépôt ; et les poids COCO sont
demandés par chemin absolu sous `derived/poids/`, car appelé `YOLO("yolo11n.pt")` ultralytics
télécharge 5 Mo dans le répertoire courant, c'est-à-dire `ml/notebooks/`.

**Les notebooks affichant des coupes scanner** sont tout le notebook 02, le 07, et dans le 01 la
cellule « À quoi ressemble une série TSA ? » (section 3), laissée non exécutée dans le fichier
versionné. Leurs sorties doivent être vidées avant tout commit (commande ci-dessous). Un
notebook versionné avec ses images serait une diffusion d'imagerie patient dans un dépôt Git,
exactement ce qui est reproché à un dépôt d'une promotion précédente dans
[`docs/methode-segmentation.md`](../../docs/methode-segmentation.md) §1.

**Ne pas dupliquer la logique des scripts.** Le notebook explique et visualise ; les traitements
longs (inventaire, extraction, appariement) restent dans `ml/tools/` et sont appelés depuis le
notebook. Une divergence entre les deux serait un piège.

**Vider les sorties avant de committer**, obligatoire pour le notebook 02 qui produit plusieurs
Mo d'images :

```bash
ml/tools/.venv/bin/jupyter nbconvert --clear-output --inplace ml/notebooks/*.ipynb
```

## Exporter en PDF

```bash
ml/tools/.venv/bin/python ml/tools/notebook_pdf.py ml/notebooks/02-*.ipynb
```

À faire avant d'avoir vidé les sorties, le PDF reprenant celles du `.ipynb`. Il atterrit sous
`$DEEPBRIDGE_DATA_ROOT/derived/`, hors du dépôt, parce qu'il contient les mêmes coupes patient
que le notebook. Détail des correctifs LaTeX : [`ml/tools/README.md`](../tools/README.md) §6.

## Résultats principaux

| Question | Réponse |
|---|---|
| Travailler depuis le zip ? | Non, et ne pas tout extraire non plus (environ 73 Go) |
| Des annotations exploitables ? | Aucune : 138 008 en-têtes audités, 0 trouvée |
| Quelles séries ? | Les TSA (troncs supra-aortiques) |
| Relier images et clinique ? | Oui, par la colonne `CODES` de l'Excel : 149/150 études appariées, vérifié par le sexe et par l'antériorité du scanner ([decisions §7](../../docs/decisions.md)) |
| Peut-on réduire le volume avant l'inférence ? | Oui, d'un facteur 2,4 environ, mais pas avec le critère de la promotion précédente (notebook 02 §2) |
| TotalSegmentator trouve-t-il les carotides sur ce corpus ? | Oui, sur le volume cervical seul, à condition de ne pas utiliser `--roi_subset`, qui rend des masques vides (notebook 02 §4.1) |
| Que rend une analyse au backend et au frontend ? | Un lot sous `/data/outputs/{patient_id}/analyses/{analysis_id}/` : `analysis.json` (contrat worker), `carotid_seg.dcm` (DICOM SEG pour cornerstone3d), masques NIfTI, aperçus PNG, `report.{md,html}`. Fixtures réelles produites par le notebook 03 |
| YOLO peut-il aider ? | En complément, jamais en remplacement. Il individue et nomme deux vaisseaux voisins, ce qu'une segmentation sémantique ne fait pas ; il ne mesure aucun diamètre. Mais un jeu bootstrappé depuis TotalSegmentator ne peut pas peupler la classe `ECA` : il hérite du trou (notebook 07 §2 et §5) |
| Le NASCET est-il mesurable en l'état ? | Non. Le masque ICA lâche à la bifurcation sur 5 à 7 mm puis reprend environ 7 mm plus loin, sur l'autre branche : `headneck_bones_vessels` n'a aucune classe pour la carotide *externe*. Le vaisseau est pourtant bien opacifié, c'est l'étiquette qui manque. La chaîne le détecte et déclare la mesure non recevable (notebook 02 §4.1–4.2) |

## Modèles pré-entraînés utilisés

| Notebook | Modèle | Installé par |
|---|---|---|
| 02, 04 | TotalSegmentator (nnU-Net) | `pip install TotalSegmentator nibabel SimpleITK` |
| 07 | YOLO11 (`yolo11n.pt`, poids COCO puis affinés) | `pip install ultralytics` |

Ni l'un ni l'autre n'est dans `ml/tools/requirements.txt` : ils tirent torch et des poids, et
tous les notebooks n'en ont pas besoin. Chacun est annoncé absent plutôt que contourné.
