# Outils de préparation du corpus

Scripts ponctuels pour inventorier et extraire le dataset CHU Nice.

## Ils tournent sur l'hôte, pas dans le conteneur

C'est délibéré. Dans le conteneur `ml`, `/data/dataset` est monté en **lecture seule** :
le worker lit le corpus, il ne le fabrique pas (voir
[../../docs/decisions.md](../../docs/decisions.md) §5). Préparer les données est une tâche
humaine ponctuelle — la faire sur l'hôte évite d'affaiblir cette règle pour un besoin
one-shot. Ni le `Dockerfile`, ni `requirements.txt`, ni le compose ne sont concernés.

## Installation

Prérequis : `cabextract` (`brew install cabextract`).

Python **3.13** (pas 3.14 : matplotlib y échoue, cf. `requirements.txt`).

```bash
python3.13 -m venv ml/tools/.venv
ml/tools/.venv/bin/pip install -r ml/tools/requirements.txt
```

Les scripts lisent `DEEPBRIDGE_DATA_ROOT` dans `infra/.env` et écrivent sous
`$DEEPBRIDGE_DATA_ROOT/dataset/`. L'archive est lue là où elle se trouve
(`~/Downloads/dataset_chu_nice_2020_2021.zip` par défaut, sinon `--archive`) : inutile de
déplacer 35 Go, et elle n'est **jamais** modifiée.

## Tests et style

```bash
ml/tools/.venv/bin/pip install -e "ml[test]" ruff
ml/tools/.venv/bin/python -m pytest ml/tests -q      # 60 tests
ml/tools/.venv/bin/python -m ruff check ml --config ml/pyproject.toml
```

Les réglages sont dans [`ml/pyproject.toml`](../pyproject.toml) — un seul endroit pour
ruff et pytest. Les deux `requirements.txt` restent séparés : celui du worker tient en
trois paquets figés, celui des outils pèse plusieurs centaines de mégaoctets. Les fondre
ferait grossir l'image du conteneur pour rien.

**Ce que les tests couvrent**, et pourquoi ceux-là :

| Fichier | Ce qu'il fige |
|---|---|
| `test_mesure.py` | NASCET, ECST et la gradation. Une inversion de dénominateur entre les deux formules ne se verrait pas à l'écran — les deux rendent un pourcentage plausible |
| `test_reperage.py` | Que `find_neck` prenne la **première** plage calme au-dessus des poumons et non la plus longue (le crâne en offre une plus longue), et que `gaps` repère une interruption interne sans confondre avec les bornes du masque |
| `test_corpus.py` | `is_tsa`, qui décide de ce qui entre dans l'analyse : trop laxiste, on mesure une sténose sur un scanner du cerveau |
| `test_yolo_dataset.py` | La conversion masque → boîtes YOLO : l'**ordre des axes** (une inversion rendrait des boîtes valides au mauvais endroit, sans rien casser), le partage train/val **par étude** (par coupe, le score serait flatteur et faux), et le fait que `ECA_*` reste **vide** |
| `test_worker.py` | Que `carotid_measure` et `app/main.py` — qui implémentent **chacun** le NASCET — calculent la même chose, et que les replis de modèle ne soient jamais silencieux |

**Comment les modules s'importent.** `tools/` n'est pas un paquet : les modules
s'importent entre eux en absolu (`import common`), avec `tools/` sur `sys.path`. C'est ce
que Python fait tout seul quand on exécute `ml/tools/inventory.py`, ce que font les
notebooks, et ce que reproduit `tests/conftest.py`. Un `__init__.py` annoncerait un
chemin `tools.common` que les modules ne savent pas honorer : une seule convention vaut
mieux que deux qui divergent.

## 1. `inventory.py` — que contient le corpus ?

```bash
ml/tools/.venv/bin/python ml/tools/inventory.py            # ~17 min pour 150 études
ml/tools/.venv/bin/python ml/tools/inventory.py --limit 5  # mise au point
```

Décompresse chaque étude dans un dossier temporaire, lit un en-tête DICOM par série, puis
supprime. Pic disque ~600 Mo au lieu des ~73 Go du corpus décompressé.

Produit `manifest.csv` : une ligne par série, avec `series_description`, `n_slices`,
`slice_thickness` et surtout **`is_tsa`**.

> **TSA = Troncs Supra-Aortiques** — c'est l'angioscanner carotidien, la seule série utile
> ici. Les autres (`Scouts`, `CRANE`…) sont des topogrammes ou des acquisitions crâniennes.

## 2. `match_clinical.py` — relier l'Excel aux images

```bash
ml/tools/.venv/bin/python ml/tools/match_clinical.py [--window 60]
```

> **Obsolète pour apparier — corrigé le 20/08/2026.** La clé de jointure **existe** : la
> colonne `CODES` de l'Excel porte le nom du dossier d'étude DICOM, et apparie 149 études sur
> 150 ([decisions §7](../../docs/decisions.md)). Ce script ne sert plus qu'à documenter
> pourquoi l'inférence ne remplace pas une clé.

Il teste une hypothèse : *le scanner précède l'intervention de quelques jours*, donc
`sexe identique` + `0 ≤ DI − StudyDate ≤ fenêtre` devrait désigner une ligne unique.

Il écrit `join_report.csv` et affiche le taux **unique / ambigu / aucun**. Rien n'est écrit
en base : c'est une mesure, pas une conclusion. Vérifier 3 appariements à la main avant
d'en tirer quoi que ce soit.

## 3. `audit_annotations.py` — y a-t-il des annotations ?

```bash
ml/tools/.venv/bin/python ml/tools/audit_annotations.py     # ~17 min, pic disque ~700 Mo
```

Ouvre les **150** `.cab` et lit la classe SOP de **chaque** fichier DICOM (138 008 en-têtes).
La recherche est large : contourages, masques, *presentation states*, *structured reports*
(un NASCET saisi par le radiologue serait là), recalages. Signale aussi toute classe SOP
hors nomenclature attendue.

Résultat : **0 annotation, 0 classe inattendue**. Écrit `annotation_audit.csv`.

## 4. `extract_studies.py` — matérialiser un échantillon

```bash
ml/tools/.venv/bin/python ml/tools/extract_studies.py --limit 15
```

Une étude à la fois : décompression en temporaire, on ne garde que la série TSA, le reste
est supprimé. Pic disque ~1 Go quel que soit `--limit`. Écrit dans
`$DEEPBRIDGE_DATA_ROOT/dataset/scan/<étude>/`, que `api` et `ml` voient tous deux sous
`/data/dataset/scan/`.

## 5. La chaîne de mesure — déplacée dans [`ml/imaging/`](../imaging/)

> **Depuis le 30 août, ces modules ne sont plus ici.** Ils forment le cœur du service, pas
> de l'outillage d'atelier : tant qu'ils vivaient dans `ml/tools/`, que le `Dockerfile` ne
> copie pas, le worker repliait toujours sur le bouchon. Ils sont dans `ml/imaging/`, copié
> par l'image. Les appelants écrivent `from imaging import dicom_volume`.
>
> La description ci-dessous reste valable — seul le chemin a changé.

Ce ne sont pas des scripts mais des **modules**, appelés par
[`ml/notebooks/02-segmentation-et-mesure.ipynb`](../notebooks/README.md) et préfigurant
`ml/app/segmentation.py` (cf. `docs/plan-implementation-segmentation.md` §5.3.2).

| Module | Rôle |
|---|---|
| `dicom_volume.py` | lecture d'une série : tri sur `ImagePositionPatient`, conversion en unités Hounsfield. Ré-exporte les noms de `neck_bounds` pour les notebooks |
| `neck_bounds.py` | profil d'air intra-corporel et bornes du cou. Séparé de la lecture depuis le 27/08/2026 : lire un DICOM et décider où commence le cou changent pour des raisons différentes |
| `totalseg.py` | masques carotidiens par TotalSegmentator. `segment()` reçoit son `runner` en paramètre (`run_cli` par défaut), ce qui permet de l'exercer sans installer les 1,7 Go de poids |
| `mask_cache.py` | validité du cache : empreinte du recadrage, purge, marquage. `totalseg` décide *comment segmenter*, ce module décide *quand un masque déjà calculé est encore valable* |
| `carotid_measure.py` | diamètres de la sphère inscrite, choix des trois points, NASCET / ECST — et une segmentation de **secours** par seuillage HU |

Trois choses apprises en les faisant tourner, qu'il ne faut pas défaire :

- **Deux tâches TotalSegmentator, pas une.** `total` donne les carotides primitives, seule
  `headneck_bones_vessels` donne les internes — et c'est l'interne que le NASCET mesure.
  Leurs masques se **recouvrent** en z : le raccord n'est pas le point faible. Le point
  faible est la **bifurcation**, où la classe ICA décroche sur 5–7 mm faute de classe pour
  la carotide externe — `gaps()` mesure ce décrochage, il ne le répare pas.
- **Jamais `--roi_subset`.** Avec `-rs common_carotid_artery_{right,left}`, la tâche `total`
  recadre l'image puis rend des masques **vides** ; sans lui, elle trouve ~50 000 voxels par
  côté. On passe donc par la sortie multi-label (`-ml`) et on extrait les classes soi-même.
- **La CLI, pas l'API Python.** nnU-Net démarre ses processus fils en `spawn` : appelée
  depuis un kernel Jupyter, l'API ré-importe `__main__` et casse.

Le cache est écrit sous `$DEEPBRIDGE_DATA_ROOT/derived/<série>/`, **hors du dépôt** : un
masque dérivé d'un scanner reste une donnée patient (`docs/decisions.md` §5).

## 6. `eval_medsam2_bifurcation.py` — MedSAM2 tient-il là où on en a besoin ?

Cet outil tourne **dans le conteneur** et non sur l'hôte : il lui faut MedSAM2 et les poids
montés sur `/data/models`.

```sh
docker cp ml/tools/eval_medsam2_bifurcation.py backend-ml-1:/tmp/
docker exec -e PYTHONPATH=/app backend-ml-1 python /tmp/eval_medsam2_bifurcation.py \
  --seg /data/outputs/<patient>/analyses/<analyse>/carotid_seg.dcm \
  --series /data/dataset/scan/<etude>/<serie>
```

Il juge le modèle **là où le masque de TotalSegmentator s'interrompt**, c'est-à-dire à la
bifurcation. Trois mesures, et la troisième est celle qui rend les deux autres lisibles :

| Mesure | Ce qu'elle dit |
|---|---|
| **Bords** de l'interruption | IoU contre la référence, juste avant qu'elle disparaisse |
| **Interruption** | Aucun IoU possible — la référence n'existe pas. On juge la **continuité** : aire et centre sautent-ils d'une coupe à l'autre ? |
| **Témoins**, loin de la bifurcation | IoU là où TotalSegmentator est fiable. **Sans eux, un IoU faible aux bords n'apprend rien** : on ne saurait pas s'il accuse le modèle ou la référence |

Deux pièges qui ont coûté un faux départ, et que le code commente : un DICOM SEG n'écrit
**pas** de trame vide — l'interruption s'y lit comme un saut de position, pas comme un
masque vide ; et les coupes de l'interruption n'existant pas dans le SEG, il faut les
prendre dans la série.

Résultat de la première passe : [`docs/medsam2-suite.md`](../../docs/medsam2-suite.md) §1.

---

## 7. `notebook_pdf.py` — exporter un notebook en PDF

```bash
ml/tools/.venv/bin/python ml/tools/notebook_pdf.py ml/notebooks/02-*.ipynb
# -> $DEEPBRIDGE_DATA_ROOT/derived/02-segmentation-et-mesure.pdf   (~2,5 Mo, 19 pages)
```

Prérequis : `pandoc` et une distribution TeX fournissant `xelatex` (MacTeX/TeX Live).

Le PDF reprend les **sorties déjà présentes** dans le fichier `.ipynb` : il faut donc
l'exporter **avant** d'avoir vidé les sorties. Sinon le script prévient et produit un
document sans figure.

`jupyter nbconvert --to pdf` échoue tel quel ; le script applique trois correctifs au
`.tex` intermédiaire :

| Correctif | Pourquoi |
|---|---|
| `\newcounter{none}` | pandoc ≥ 3.1.7 émet `\def\LTcaptype{none}` avant chaque tableau ; sans le compteur, XeLaTeX s'arrête sur « No counter 'none' defined » |
| `≤ ≥ ≠ ⚠` → ASCII | ces caractères manquent à Latin Modern et XeLaTeX les **efface sans rien dire** — un « ≤ 1,01 mm » devenu « 1,01 mm » change le sens d'un avertissement |
| marges à 2 cm | les montages de coupes font 13 pouces de large ; à 1 pouce de marge ils sont illisibles |

> **Le PDF contient des coupes scanner de patients.** Il est écrit **hors du dépôt**, sous
> `$DEEPBRIDGE_DATA_ROOT/derived/` (`--out` pour changer). Ne pas le committer ni le
> diffuser par un canal non maîtrisé.

## 7. `analysis_bundle/` — le lot de sorties d'une analyse

> **Déplacé le 30/08/2026 vers [`ml/analysis_bundle/`](../analysis_bundle/).** Ce n'est plus
> un outil d'hôte : le worker l'appelle depuis `/analyze` (A3), et le `Dockerfile` ne copie
> pas `ml/tools/`. Même trajet que la chaîne d'imagerie avant lui. `common.py` mettant `ml/`
> sur `sys.path`, `import analysis_bundle as ab` continue de marcher dans les notebooks.
> La description ci-dessous reste valable ; seul l'emplacement a changé.

Paquet, pas script : appelé par [`ml/notebooks/03-sorties-et-contrat.ipynb`](../notebooks/README.md)
et par `measurement/totalseg_adapter.py`.
Préfiguration de `write_outputs` (`docs/plan-implementation-segmentation.md` §5.3.2).

Découpé le 27/08/2026 en un producteur par module, chacun changeant pour sa propre raison.
`__init__.py` est une façade : `import analysis_bundle as ab` puis `ab.build(...)` marche
comme avant.

| Module | Rôle |
|---|---|
| `measurement.py` | profil de diamètre et points de référence, par côté — aucun fichier écrit |
| `masks.py` | masques NIfTI (ML) et DICOM SEG (visionneuse) |
| `previews.py` | figures PNG pour le médecin ; seul module dépendant de matplotlib |
| `report.py` | rapport Markdown puis HTML autoportant |
| `contract.py` | le JSON rendu au backend, forme de `AnalysisResult` |
| `assembly.py` | orchestration : appelle chaque producteur, ne calcule rien |
| `labels.py` | couleurs et libellés de côté, partagés |

Il écrit sous `{dest_root}/{analysis_id}/`. **`dest_root` est un paramètre** : c'est
l'appelant qui compose la hiérarchie, et le worker lui passe
`/data/outputs/{patient_id}/analyses`. Le lot lui-même ignore le patient — il reçoit un
dossier où écrire, ce qui le laisse utilisable depuis un notebook comme depuis le service :

| Fichier | Pour qui |
|---|---|
| `analysis.json` | backend .NET — forme de `AnalysisResult` |
| `carotid_seg.dcm` | **frontend / cornerstone3d** — DICOM SEG à 2 segments |
| `mask_{right,left}.nii.gz` | ML, 3D Slicer, ré-inférence |
| `diameter_profile.json` | courbe frontend, contrôle par le médecin en charge du projet |
| `preview_points.png`, `preview_profile.png`, `preview_coronal.png` | médecin |
| `report.md`, `report.html` | médecin — le HTML embarque les images en base64, il s'envoie seul |

Quatre points appris en le faisant tourner :

- **DICOM SEG plutôt que NIfTI pour le frontend.** Le masque ne couvre que le cou recadré ;
  en NIfTI, son calage sur la série affichée devrait être refait en TypeScript. Le SEG
  référence le `SOPInstanceUID` de chaque coupe source : l'alignement est porté par le
  fichier. L'aller-retour écriture/relecture a été vérifié voxel à voxel.
- **`source_images` doit suivre exactement l'ordre de l'axe z du masque.** Une permutation
  décale le masque sans lever la moindre erreur.
- **34 Mo bruts, 0,08 Mo gzippés** (facteur ~450) : activer la compression sur la route qui
  sert le SEG.
- **Une carotide non mesurable rend `None`, pas un chiffre.** Sur un masque interrompu, le
  NASCET calculable est un artefact ; le contrat worker doit donc passer les deux carotides
  en `Optional` (`ml/app/main.py` les déclare obligatoires, le DTO .NET les accepte déjà
  nulles).

> Les sorties contiennent des coupes patient : écrire **hors du dépôt**
> (`$DEEPBRIDGE_DATA_ROOT/outputs/`), comme `derived/`.

## 8. `fixture_server.py` — servir les fixtures au frontend

```bash
ml/tools/.venv/bin/python ml/tools/fixture_server.py     # http://localhost:8000
# puis, dans frontend/ :
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Expose le lot du notebook 03 exactement comme le fera l'API .NET : `GET /analysis/{id}`,
`/analysis/{id}/outputs[/{fichier}]`, `/patients/`, `/dataset/series` et les coupes DICOM
pour `wadouri:`. Il fait surtout une traduction que rien d'autre ne fait — le payload
**worker** (`analysis.json`) vers la forme **backend** (`AnalysisResponse` enveloppée dans
`{success, data}`), sans laquelle `fetchAPI` lève une erreur.

Vérifié dans un navigateur : les écrans existants s'affichent sans toucher au code du
frontend. Mode d'emploi complet, y compris le branchement cornerstone3d :
[`docs/frontend-fixtures.md`](../../docs/frontend-fixtures.md).

> **Outil de développement.** CORS ouvert, aucune authentification, aucune écriture — il ne
> doit jamais tourner ailleurs que sur un poste de développement.

## 9. `dicom_metadata_xlsx.py` — quelles jointures sont possibles ?

```bash
ml/tools/.venv/bin/python ml/tools/dicom_metadata_xlsx.py     # 150 études, ~10 min
# -> $DEEPBRIDGE_DATA_ROOT/dataset/metadata_dicom.xlsx
```

Relève, pour chaque `.cab` et chaque série, tout ce qui pourrait servir de clé — identité,
numéro d'accession, dates, provenance, procédure — y compris les champs supposés vides,
seul moyen de le savoir. Cinq feuilles, dont `cles_candidates` (verdict par champ) et
`anomalies`.

**Résultat sur ce corpus (195 séries, 150 études) :**

- **L'anonymisation a vidé toutes les clés classiques** : `AccessionNumber`, `StudyID`,
  `PatientBirthDate`, `IssuerOfPatientID`, `InstitutionName`, `ScheduledProcedureStepID`,
  les noms de médecins — 0 % de remplissage. Il n'existe donc **aucune clé de secours** en
  dehors de la colonne `CODES` de l'Excel (`docs/decisions.md` §7).
- `PatientID` est renseigné à 100 % mais donne **148 valeurs pour 150 dossiers** : deux
  patients ont deux examens chacun.
- Un dossier contient **deux `StudyInstanceUID` et deux `PatientName`** — il ne désigne pas
  une acquisition unique.
- Une étude n'a **aucune ligne clinique** correspondante.
- Les 40 `newPatientNameID.txt` de l'archive sont un **gabarit vide** (50 octets, valeurs
  non renseignées, identiques) : aucune ré-identification, aucune clé.

> Le classeur contient des identifiants patients pseudonymisés : il est écrit **hors du
> dépôt**, sous `$DEEPBRIDGE_DATA_ROOT/dataset/`.

## 10. `vessel_repair.py` — rétablir la continuité d'un masque

Une carotide ne s'interrompt pas : un masque troué est **faux**. Ce module comble les trous
en **relisant l'image** — jamais en interpolant une forme — et **refuse** dans deux cas :

| Refus | Seuil | Motif |
|---|---|---|
| trou trop long | > 15 mm | plus rien ne garantit qu'il s'agisse du même vaisseau |
| extrémités écartées | > 4 mm | changement de branche — reboucher fabriquerait une artère inexistante |

Le remplissage est **tout-ou-rien par trou**, et les coupes comblées sont **marquées** :
une mesure prise dessus doit le dire.

> **Attention, mesuré :** les coupes comblées (critère HU) sont **3,4× plus larges** que
> leurs voisines segmentées par le réseau. La réparation rétablit la **topologie**, pas la
> mesure — un profil de diamètre qui mélange les deux n'est pas homogène. Détail et figures :
> [`docs/continuite-masque.md`](../../docs/continuite-masque.md) §4.

## 11. `annotation_kit.py` — préparer et contrôler les annotations d'entraînement

```bash
ml/tools/.venv/bin/python ml/tools/annotation_kit.py export --n 25   # cas à corriger
ml/tools/.venv/bin/python ml/tools/annotation_kit.py check          # après correction
```

`export` produit l'arborescence **nnU-Net v2** (`imagesTr/`, `labelsTr/`, `dataset.json`)
avec les pseudo-étiquettes TotalSegmentator **à corriger**, sur un échantillon **stratifié**
— cas mesurables *et* refusés, avec *et* sans complication. Prendre les 25 premiers cas
faciles entraînerait le modèle sur ce qu'il sait déjà faire.

`check` refuse plutôt que de laisser passer : une classe en plusieurs morceaux, une classe
manquante. Sur les pseudo-étiquettes brutes il rend par exemple `CCA_right en 3 morceaux ;
CCA_left en 2 morceaux` — c'est le travail à faire.

**Six classes, pas deux** : `CCA`, `ICA` et **`ECA`** par côté. L'absence de classe pour la
carotide externe est ce qui fait décrocher le modèle de base à la bifurcation ; ne pas la
nommer reproduirait le défaut. Protocole complet :
[`docs/annotation-3d.md`](../../docs/annotation-3d.md).

## 12. `centerline.py` — suivre le vaisseau au lieu de classer des voxels

Premier jet de la méthode de Tang & van Walsum (*Med Phys* 40(5), 2013 — PDF dans
`docs/studies/`) : chemin de coût minimal entre deux amorces, avec suppression des
hyper-intensités (éq. 1), a priori d'intensité **local** (éq. 3-4) et exclusion du calcium
(éq. 5-6). Les amorces viennent du masque TotalSegmentator, **loin de la bifurcation**.

**Acquis, mesuré** : 100 % des points du chemin sont dans la plage HU de la lumière ; seuls
11 % tombent dans le masque du réseau (trop étroit) ; la **bifurcation est localisée** comme
point de divergence des chemins interne et externe — à l'intérieur même du trou du masque.

Le **contour actif géodésique** (éq. 8-9) est implémenté — cinq forces, a priori d'intensité
local, exclusion du calcium — et il donne le premier masque **continu** : 53,2 mm² de section
médiane contre 37,4 pour TotalSegmentator, NASCET 34 % contre 43 %.

**Non acquis : le réglage.** Le papier optimise α, β, γ, δ, σ sur le jeu cls2009 et ses
segmentations de référence. Sans référence, choisir ces valeurs revient à viser l'accord avec
un masque dont on sait qu'il sous-segmente — c'est circulaire. Détail et tableau de balayage :
[`docs/bifurcation.md`](../../docs/bifurcation.md) §5.

> Dijkstra est borné à la boîte englobante des masques : sur le volume entier (163 millions
> de voxels), il ne se termine pas en temps utile.

## 13. `yolo_dataset.py` — fabriquer un jeu de détection 2D

```bash
ml/tools/.venv/bin/python ml/tools/yolo_dataset.py --dry-run          # compter sans écrire
ml/tools/.venv/bin/python ml/tools/yolo_dataset.py --etudes 30 --pas 8
```

Convertit le cache de masques TotalSegmentator en jeu YOLO — un PNG fenêtré et un `.txt` de
boîtes par coupe — sans relancer une seule inférence. Le raisonnement d'ensemble est dans
[`docs/reperage-yolo.md`](../../docs/reperage-yolo.md) ; la démonstration dans le
[notebook 07](../notebooks/README.md).

> **Les deux classes `ECA_right` / `ECA_left` sont déclarées et restent VIDES.**
> TotalSegmentator n'a aucune classe pour la carotide externe : c'est exactement le trou
> qu'on cherche à combler, et le bootstrap en hérite. Les peupler demande la correction
> humaine que prépare `annotation_kit.py`, avec les **mêmes six classes**. Le module déclare
> quand même les six plutôt que d'en produire quatre — un jeu à quatre classes laisserait
> croire que le problème est ailleurs.

Trois garde-fous, chacun corrigeant une erreur qui ne se verrait pas :

- **Partage train/val par ÉTUDE.** Deux coupes voisines de la même série sont quasi
  identiques ; réparties par coupe, le score de validation serait flatteur et faux.
- **Une boîte par composante connexe**, pas par classe : au-dessus de la bifurcation le
  masque se présente parfois en deux morceaux, et les fondre couvrirait le tissu entre eux.
- **Rien dans le dépôt.** Les PNG sont des coupes patient : tout va sous
  `$DEEPBRIDGE_DATA_ROOT/derived/yolo/`.

Le volume source n'est plus en cache dans la plupart des études (`volume.nii.gz` pèse ~300 Mo
et a été effacé après extraction des masques). Le module relit alors les coupes voulues dans
la série DICOM et applique le recadrage figé par `crop.json` — reconstruction vérifiée **au
HU près**, et seules les coupes retenues sont ouvertes. Les études dont la série n'est pas
extraite sont signalées et sautées, jamais devinées.

## 14. `integration_check.py` — la stack se parle-t-elle ?

```bash
python3 ml/tools/integration_check.py          # aucune dépendance, aucun venv
python3 ml/tools/integration_check.py --api http://localhost:8010
```

Le seul outil de ce dossier qui ne prépare pas le corpus : il vérifie que les **services
déjà lancés** tiennent leur contrat. Les tests de `ml/tests/` exercent le code sans réseau
ni disque, ce qui est le bon choix pour eux — mais un chemin monté au mauvais endroit, une
route absente ou un adaptateur jamais branché passent tous les tests unitaires du monde.

Prérequis : la stack tourne, worker ML compris.

```bash
docker compose -f infra/docker-compose.yml --profile ml up -d --build
```

Dix-neuf contrôles, en six groupes : services debout, authentification Keycloak,
**identité des chemins `/data` entre `api` et `ml`**, contrat du worker (repli de modèle
annoncé, refus d'un chemin inexistant), routes attendues par le frontend, et enfin le
bout en bout — l'API appelle-t-elle réellement le worker, ou son bouchon ?

Un échec n'est pas forcément une panne : c'est le plus souvent une ligne encore ouverte de
[la feuille de route](../../docs/feuille-de-route.md), et le libellé le dit. Le script rend
**1** si un contrôle échoue, donc il s'utilise tel quel en CI.

Deux partis pris. **Bibliothèque standard seulement** — il tourne avec n'importe quel
`python3`, sans le venv de ce dossier. **Il pilote les conteneurs par `docker exec`** :
le worker n'est pas publié sur l'hôte (`expose`, pas `ports`), et le tester depuis le
réseau Compose, c'est le tester tel qu'il est déployé plutôt que percer un port pour la
circonstance.

Le contrôle de bout en bout crée une analyse en base et **la supprime ensuite** : rejouer
le script ne doit rien laisser derrière lui. Il n'existe pas de `DELETE /analysis`, et en
ouvrir une pour les besoins d'un script serait la pire des raisons d'ajouter une route —
la suppression passe donc par `psql`, sur ce seul identifiant.

## Rappels sur le corpus

- 150 études, **toutes** en `.cab`. Seules 9 sont aussi livrées décompressées.
  **Ne jamais supprimer les `.cab` de l'archive** : ce sont 141 études qui n'existent nulle
  part ailleurs.
- Corpus complet décompressé ≈ **73 Go** (ratio `.dcm`/`.cab` mesuré = 2,09).
- **Aucune annotation dans TOUT le corpus** — 138 008 en-têtes lus : 137 941 *CT Image*,
  66 *Secondary Capture*, 1 *X-Ray Radiation Dose SR*, et zéro objet d'annotation ou de
  mesure. Le finetuning supervisé exigera de créer les labels.
- L'Excel ne contient **aucune** mesure d'imagerie (ni NASCET, ni diamètre) — mais il
  contient la **clé de jointure** vers les études, colonne `CODES` (149/150).
- Les suites opératoires y sont : complications à J30 (87/650), neurologiques (33/650),
  AIT/AVC (17/650). Ce sont les variables cibles du sujet.
