# Méthode de segmentation — état de l'art des promotions précédentes

Huit dépôts DeepBridge, de 2020-2021 à 2024-2025, ont été ouverts et lus. Ce document
répond à deux questions :

1. **Qu'ont réellement essayé les promotions précédentes ?**
2. **Quelle méthode retenir ici, et pourquoi une autre ?**

La réponse à la seconde question — segmentation **3D** par TotalSegmentator, ligne centrale,
diamètres sous-voxel — est détaillée dans
[`plan-implementation-segmentation.md`](plan-implementation-segmentation.md). Le présent
document apporte ce qui manquait à ce plan : **les preuves**. Cinq promotions ont abordé la
mesure coupe par coupe en 2D ; aucune n'a produit un NASCET exploitable, et les raisons
sont lisibles dans leur code.

> **Sur le ton.** Ce document critique du **code**, pas des personnes. Aucun auteur n'est
> nommé, bien que les dépôts les nomment — au-delà des identifiants de dépôt, qui figurent
> dans les URL et ne peuvent pas en être retirés. Chaque reproche est accompagné du fichier
> concerné, cliquable : on peut le vérifier plutôt que me croire.

---

## 1. Panorama des huit dépôts

| Année | Dépôt | Ce que contient le dépôt | Segmentation ? |
|---|---|---|---|
| 2020–2021 | [dépôt 2020-2021](https://gitlab.com/mbds_projects/2020_2021/deep-bridge-tpt) | un script de visualisation/rotation, `requirements.txt`, un rapport PDF | **aucun code de segmentation** |
| 2021–2022 | [dépôt 2021-2022](https://gitlab.com/mbds_projects/2021_2022/tpi-5-deep-bridge) | **une série DICOM patient**, et rien d'autre (hors `.DS_Store`) | **aucun code** |
| 2022–2023 | [dépôt 2022-2023](https://github.com/Master-2-MIAGE-MBDS/tpi-deep-bridge) | tri et organisation des DICOM, analyse de l'arborescence, scripts de rotation | **aucune** — le dépôt le dit lui-même |
| 2023–2024 | [dépôt 2023-2024](https://github.com/MBDS-23-24/tpi-deepbridge23-24) | trois classes Python de quelques lignes, méthodes vides (`pass`) | **aucune** |
| 2024–2025 G1 | [dépôt G1](https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-rocamora-quatela-lafaire-canavaggio) | viewer C#/CUDA + **détection YOLOv8** + **U-Net 2D** | **oui** |
| 2024–2025 G2 | [dépôt G2](https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-barrali-choubrac-colin) | viewer DICOM C# uniquement | **aucune** |
| 2024–2025 G3 | [dépôt G3](https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe1-tpi) | reprend le U-Net de G1, l'expose en **API Flask**, calcule un % de sténose | **oui** |
| 2024–2025 G4 | [dépôt G4](https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe2-tpi) | viewer C# + **Random Forest exporté en ONNX** (complications) | **aucune** |

**Deux tentatives réelles de segmentation en cinq ans** : G1 et G3, toutes deux en
2024-2025, la seconde reprenant le modèle de la première.

> Les colonnes décrivent **ce que contient le dépôt**. Les rapports PDF de 2020-2021 et
> 2022-2023 n'ont pas été lus ; une réflexion menée mais non versionnée ne serait pas
> visible ici.

### Un signalement, à part

Le dépôt **2021-2022 est public et contient une série DICOM patient complète commitée dans
git** — plusieurs centaines de fichiers, aucun code. Le fait est signalé ici pour être
remonté à l'encadrant : il rejoint l'avertissement « données de santé » de
[`data/README.md`](../data/README.md) et la raison pour laquelle `data/` n'est pas versionné
dans ce dépôt-ci. Ni les identifiants ni la liste des fichiers ne sont reproduits.

---

## 2. Ce qu'ont fait G1 et G3

### G1 — deux modèles 2D, annotation manuelle

| Brique | Contenu |
|---|---|
| `IADetectionCarotide/` | **YOLOv8n**, détection de boîtes englobantes « carotide gauche / droite », 100 époques, images 640×640, split 70/15/15 |
| `IACarotideU-Net/` | **U-Net 2D** Keras, entrée 256×256×1, perte BCE pondérée + Dice, métriques Dice / IoU |
| Annotation | manuelle, dans **VGG Image Annotator (VIA)**, boîtes englobantes exportées en CSV puis converties au format YOLO |
| Prétraitement | double **CLAHE**, correction gamma, filtre bilatéral, assombrissement, grille d'aide à l'annotation |

Le [README du U-Net](https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-rocamora-quatela-lafaire-canavaggio/blob/main/IACarotideU-Net/imagesdata/Readme.md)
décrit un outil pour **images échographiques**. Le corpus CHU Nice est un **angioscanner**.
Le prétraitement (CLAHE, gamma, bilatéral) est celui qu'on applique à une image en niveaux
de gris sans unité — voir §3.2 pour ce que cela coûte sur du scanner.

Le [README de détection](https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-rocamora-quatela-lafaire-canavaggio/blob/main/IADetectionCarotide/README.md)
range d'ailleurs « mesure automatique des diamètres et calcul du pourcentage de sténose »
dans ses **développements futurs**. G1 détecte et segmente ; G1 ne mesure pas.

### G3 — le U-Net de G1, une API Flask, une formule d'aires

G3 reprend explicitement le modèle de G1 (`carotide_detector_v2.h5`) et construit autour :

```
Application C# (StenosisApiClient.cs)
        │  POST /api/detect-stenosis-center  { dicom_folder, center_slice }
        ▼
API Flask (flask_api.py) — U-Net Keras chargé au démarrage
        │  ±30 coupes autour de center_slice → masque par coupe
        │  aires des contours → formule de sténose
        ▼  { stenosis_left_percent, stenosis_right_percent, ... }
```

**C'est la même forme d'architecture que la nôtre** : une application métier qui appelle un
service Python de modèle par HTTP. C'est une confirmation utile — voir §4.2.

La mesure, elle, tient dans deux fonctions de
[`flask_api.py`](https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe1-tpi/blob/main/StenoseDetection_U-Net/flask_api.py) :

- `extract_carotid_areas(mask)` — contours OpenCV, tri par abscisse `cx`, on garde les deux
  premiers, on renvoie leurs **aires en pixels²** ;
- `calculate_stenosis(...)` — pour chaque côté :
  `moyenne sur les coupes de (1 − √(Aᵢ / A_max)) × 100`, où `A_max` est l'aire **maximale
  observée dans la pile**.

---

## 3. Pourquoi aucune de ces approches ne produit un NASCET

Six défauts, chacun vérifiable dans le fichier cité. Ils ne sont pas listés pour accabler :
**chacun désigne une exigence de notre méthode.**

### 3.1 La mesure n'a pas d'unité physique

Les aires sont en **pixels²**. `PixelSpacing` — l'attribut DICOM qui donne la taille du
pixel en millimètres — n'est lu nulle part dans `flask_api.py`. Pire, `preprocess_image`
fait un `cv2.resize(image, (256, 256))` : même si l'on voulait convertir, le
redimensionnement a déjà détruit le rapport pixel ↔ millimètre, et de façon **anisotrope**
si l'image d'origine n'est pas carrée.

> **Conséquence pour nous.** Un diamètre se mesure en millimètres, sur la géométrie
> d'origine. C'est la raison de la décision D-2 du plan (mesure sur la grille native,
> sous-voxel) — et pas seulement une préférence de rigueur.

### 3.2 Les unités Hounsfield sont jetées

`detect_stenosis_from_center` normalise **chaque coupe** par son propre min/max :

```python
img_normalized = ((img_array - img_array.min()) /
                  (img_array.max() - img_array.min()) * 255).astype(np.uint8)
```

`RescaleSlope` et `RescaleIntercept` ne sont jamais appliqués. Or en scanner, les HU sont
une échelle **absolue** : une lumière artérielle opacifiée se situe dans une plage
caractéristique, et c'est précisément ce qui distingue une artère injectée d'une veine ou
d'un muscle. Une normalisation par coupe fait varier l'intensité d'une même structure d'une
coupe à l'autre, en fonction de ce que la coupe contient par ailleurs.

Le CLAHE, la correction gamma et le filtre bilatéral hérités de l'échographie aggravent le
problème : ce sont des rehaussements de contraste **relatifs**, adaptés à une image sans
unité. Sur du scanner, ils détruisent l'information qui portait le signal.

> **Conséquence pour nous.** Le prétraitement d'un angioscanner, c'est un fenêtrage HU, pas
> une égalisation d'histogramme. TotalSegmentator travaille nativement en HU — un argument
> de plus en sa faveur.

### 3.3 Les coupes sont triées par nom de fichier

```python
dicom_files = sorted(list(dicom_path.glob("*.dcm")))
```

Les fichiers du corpus sont nommés d'après l'UID de l'instance, suffixé par le numéro
d'instance : `….1.dcm`, `….2.dcm`, …, `….10.dcm`, …, `….100.dcm`. Un tri **lexicographique**
place `….10.dcm` et `….100.dcm` avant `….2.dcm`. **L'ordre des coupes est mélangé.**

Ce n'est pas cosmétique : `center_slice ± 30` est un intervalle d'**indices dans cette liste
triée**. Avec un tri lexicographique, les 61 coupes analysées ne sont pas 61 coupes
contiguës du cou — ce sont 61 coupes prises un peu partout dans l'examen.

> **Conséquence pour nous.** Le tri se fait sur `ImagePositionPatient`, jamais sur le nom.
> C'est déjà inscrit dans `load_series` au plan (§5.3.2), avec le rejet d'un dossier
> contenant plusieurs `SeriesInstanceUID`.

### 3.4 Gauche et droite sont attribuées par la position à l'écran

```python
shapes.sort(key=lambda s: s["cx"])   # tri par abscisse
return shapes[0]["area"], shapes[1]["area"]   # « gauche », « droite »
```

Deux problèmes cumulés :

- **La convention radiologique inverse les côtés.** Sur une coupe axiale, la gauche du
  patient apparaît **à droite** de l'image. Le code n'applique aucune correction et ne lit
  pas `ImageOrientationPatient`. Une inversion gauche/droite sur un compte rendu de sténose
  carotidienne désigne le mauvais côté à opérer.
- **S'il y a plus de deux contours** — un faux positif, une veine jugulaire, une vertébrale —
  la fonction garde silencieusement **les deux plus à gauche**, sans avertissement.

> **Conséquence pour nous.** TotalSegmentator produit des classes **anatomiques**
> (`..._right` / `..._left`), pas des contours triés par position. Le côté vient du modèle,
> pas d'une heuristique de tri. C'est un argument discriminant en faveur de la méthode
> retenue, pas un simple confort.

### 3.5 La formule n'est pas un NASCET

```python
stenosis_left = np.mean([1 - np.sqrt(a / A_left_max) for a in areas_left]) * 100
```

La racine carrée est correcte en soi : elle convertit un rapport d'aires en rapport de
diamètres, en supposant la section circulaire. Le reste ne l'est pas.

| Élément | Ce que fait le code | Ce qu'exige NASCET |
|---|---|---|
| Référence | `A_max` = aire **maximale observée** dans la pile | `D_distal` = carotide interne **distale saine** |
| Point de mesure | **moyenne sur les 61 coupes** | le **minimum**, au point de sténose |

Les deux écarts vont dans le même sens et se cumulent :

- **La moyenne dilue.** Une sténose focale de 70 % sur trois coupes, noyée parmi 58 coupes
  saines, ressort à quelques pour cent. C'est cohérent avec les valeurs d'exemple du
  [README de l'API](https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe1-tpi/blob/main/tpi-deepbridge-24-25-itu-groupe1/StenoseDetection_U-Net/README_API.md)
  (9,13 % et 36,89 %).
- **`A_max` est auto-référencé.** Si le bulbe est dans la pile, `A_max` est le bulbe : on
  calcule alors quelque chose qui ressemble à un ECST, pas à un NASCET. Si la plus grande
  aire est un faux positif, la référence est du bruit.

> Le README de G3 et son code **divergent** (pondération `wᵢ`, présence de la racine). Le
> code fait autorité : c'est lui qui tourne.

> **Conséquence pour nous.** Les trois diamètres sont des **définitions cliniques**, pas des
> extrema commodes. C'est pourquoi le plan isole `pick_diameters` et exige que le profil de
> diamètres soit écrit en JSON : pour que le médecin en charge du projet puisse dire si
> le point retenu est le bon.

### 3.6 En 2D coupe par coupe, « distal » et « bulbe » n'existent pas

C'est le défaut qui englobe tous les autres. Une coupe axiale ne sait pas où elle se situe
le long de l'artère. Sans continuité 3D et sans ligne centrale, il n'y a aucun moyen de
dire « ceci est le bulbe », « ceci est la carotide interne distale saine » — donc aucun moyen
de choisir une référence. Il reste à prendre un extremum ou une moyenne sur la pile, ce que
G3 a fait.

**NASCET et ECST sont des rapports à une référence anatomique nommée.** Une méthode qui ne
sait pas nommer les points qu'elle mesure ne peut pas les calculer — quelle que soit la
qualité du réseau de segmentation.

---

## 4. Ce qu'on reprend

La revue n'est pas à charge. Quatre éléments sont directement réutilisables.

### 4.1 L'idée de borner la plage Z — mais pas leur critère

`NeckDetectionService.cs` (G3, côté C#) localise le cou sans modèle : il parcourt les coupes
et retient celle dont la **proportion de pixels vides est maximale** — au motif qu'au niveau
du cou, la section du patient est la plus étroite, donc le fond occupe le plus de surface.

**L'idée de restreindre l'inférence au cou est la bonne. Leur critère ne fonctionne pas sur
ce corpus.** Reproduit tel quel dans
[`ml/notebooks/02-segmentation-et-mesure.ipynb`](../ml/notebooks/02-segmentation-et-mesure.ipynb)
§2.1, il désigne **la dernière coupe de la série** — le sommet du crâne.

La raison est physique : « le cou est la section la plus étroite » n'est vrai que si
l'acquisition s'arrête au-dessus des épaules. Les séries TSA du corpus montent jusqu'au
vertex, et le haut du crâne est plus étroit que le cou. Le profil croît alors de façon
monotone vers le haut : son maximum ne *peut pas* tomber ailleurs qu'à la dernière coupe.
G3 masquait le symptôme en ne cherchant que dans une fenêtre centrale (±35 % autour du
milieu), ce qui déplace le maximum sans corriger le raisonnement.

**Critère retenu à la place — deux bornes anatomiques.** Le cou est encadré en bas par les
poumons et en haut par les sinus de la face. Entre les deux, seule la trachée contient de
l'air. Mesuré sur le corpus :

| Structure | Aire d'air intra-corporel |
|---|---|
| Poumons | 9 000 – 17 000 mm² |
| Sinus de la face | 1 000 – 2 100 mm² |
| Trachée cervicale | 100 – 300 mm² |

Le cou est la **première plage contiguë sous 800 mm² située au-dessus des poumons** — et non la plus longue. Mesuré le 21/08/2026 sur l'étude `…161006228_CT` : quand l'acquisition monte jusqu'au vertex, la plage calme du **crâne** peut être plus longue que celle du cou (48 échantillons contre 44), et le critère « la plus longue » recadrait alors sur le cerveau **sans le moindre avertissement**. Le cou commence juste au-dessus des apex pulmonaires : c'est une contrainte anatomique, pas une heuristique de longueur. Sur les
quatre séries câblées dans le frontend, le critère borne correctement **trois** — réduction
d'environ **2,4×** — et **refuse explicitement** sur la quatrième, dont le champ de vue
coupe la paroi thoracique : les poumons n'y sont pas une cavité fermée, donc pas détectés.
Ce refus (`valid=False` plus un avertissement) est la seule conduite acceptable ; recadrer
au jugé donnerait un volume sans carotides.

**La borne HAUTE prend une marge de 40 mm, pas 10.** La carotide interne ne s'arrête pas où
commencent les sinus : elle monte vers la base du crâne. Mesuré sur **54 côtés le 21/08/2026 :
dans 50 cas le masque ICA touchait la dernière coupe du volume recadré** — l'artère était
coupée par le recadrage. Or `D_distal`, dénominateur du NASCET, se prend sur le quart supérieur
du profil, donc exactement à l'endroit de la coupure. **Tous** les pourcentages en étaient
biaisés. Avec 40 mm, le volume conservé passe d'environ 40 % à 47 % de la série — un surcoût
d'inférence assumé, contre une référence distale qui existe vraiment.

**Corollaire sur la mesure : une coupe proche d'un bord de masque n'est pas mesurable.** La
sphère inscrite étant calculée en 3D, son rayon près d'une extrémité en z est borné par
l'extrémité, pas par le vaisseau — d'où un « diamètre » de 0,60 mm relevé sur une artère
visiblement normale. Les coupes situées à moins de **3 mm** d'un bord (début, fin, ou bord de
trou) sont déclarées non mesurables plutôt que corrigées.

L'implémentation est dans [`ml/tools/dicom_volume.py`](../ml/tools/dicom_volume.py) et
[`ml/tools/carotid_measure.py`](../ml/tools/carotid_measure.py), et préfigure `crop_neck` du
worker. C'est le levier le plus direct sur le **risque R-2 du plan**
(inférence CPU en minutes), et le seul qui ne coûte rien sur la mesure — contrairement à
`--fast`, écarté en D-2 parce qu'il la dégrade.

### 4.2 L'architecture C# → HTTP → service Python de modèle

G3 fait exactement ce que fait notre `IAnalysisEngine` : l'application métier appelle par
HTTP un service Python qui détient le modèle. Deux différences, à notre avantage :

| | G3 | DeepBridge 2025-2026 |
|---|---|---|
| Transport de l'image | chemin de dossier passé en JSON, résolu par le service | chemin `/data/...` **monté à l'identique** dans les deux conteneurs (decisions.md §5) |
| Coupe de départ | `center_slice` fourni **manuellement** par l'utilisateur | à déterminer automatiquement (§4.1) |

La première ligne est ce qui rend l'approche reproductible : chez G3, le chemin n'a de sens
que si le service tourne sur la même machine que les données.

### 4.3 L'annotation manuelle est incontournable — confirmation indépendante

G1 a annoté ses images **à la main dans VIA**. Aucune promotion n'a trouvé d'annotations
dans le corpus, aucune n'en a réutilisé. C'est une confirmation par l'usage du résultat
établi par l'audit des 138 008 en-têtes DICOM ([decisions.md §9](decisions.md)) : **le
corpus n'en contient pas.**

**Mais l'outil de G1 ne convient pas ici.** VIA produit des **boîtes englobantes 2D**, ce
qu'exige YOLO. La phase 5 du plan a besoin de **masques volumiques** : l'outil est 3D Slicer
ou ITK-SNAP, et le travail porte sur des volumes, pas sur des coupes isolées. Ce qui se
reprend de G1, c'est le constat du coût, pas la chaîne d'outils.

### 4.4 Random Forest → ONNX → .NET, pour le modèle de risque

G4 entraîne un Random Forest en Python (scikit-learn) et l'exporte en **ONNX** pour le
consommer directement depuis .NET, sans service Python.

C'est une piste sérieuse pour `success_probability` et `complication_risk`, aujourd'hui des
constantes (0.84 / 0.05). Le pattern est bon : un modèle tabulaire n'a pas besoin d'un
service HTTP, ONNX Runtime suffit côté .NET.

**Mais ces deux champs restent hors périmètre du plan de segmentation**, et pour une raison
qui n'est pas de l'organisation : un modèle de risque a besoin d'apparier les images aux
données cliniques, et cette jointure est **impossible en l'état**
([decisions.md §7](decisions.md)). G4 a pu entraîner son modèle parce qu'il travaillait sur
le seul fichier clinique, sans jamais le relier aux images. Nous en avons besoin des deux.

---

## 5. Méthode retenue

**Segmentation 3D par TotalSegmentator, ligne centrale, diamètres sous-voxel.** Le détail
d'implémentation — phases, fichiers, recettes — est dans
[`plan-implementation-segmentation.md`](plan-implementation-segmentation.md). Ce qui suit
est le lien entre chaque choix et ce que la revue vient d'établir.

| Choix | Justifié par |
|---|---|
| **3D**, volume entier, pas coupe par coupe | §3.6 — sans continuité 3D, « distal » et « bulbe » ne sont pas définissables |
| **Ligne centrale**, mesure perpendiculaire | §3.5, §3.6 — les trois diamètres sont des positions le long de l'artère |
| **Millimètres**, grille native, sous-voxel | §3.1 — les pixels² ne sont pas une mesure |
| **HU natives**, pas de CLAHE ni gamma | §3.2 — le contraste absolu est le signal, pas du bruit à corriger |
| Tri par **`ImagePositionPatient`** | §3.3 — le nom de fichier ne porte pas l'ordre anatomique |
| Côtés par **classes anatomiques** du modèle | §3.4 — la position à l'écran inverse les côtés |
| **Modèle pré-entraîné** plutôt qu'un U-Net maison | §4.3 — sans annotations, entraîner de zéro suppose d'abord de les produire |
| **Découpage Z préalable** (bornes poumons / sinus) | §4.1 — le seul gain de temps qui ne dégrade pas la mesure |

### La contrainte que la revue ne lève pas

Aucune promotion n'a mesuré un diamètre carotidien en millimètres, donc **aucune ne fournit
de valeur de comparaison**. La revue ne remplace pas la vérité terrain qui manque : elle
explique pourquoi les approches précédentes ne pouvaient pas aboutir, elle ne valide pas la
nôtre. La validation reste ce que dit le plan — contrôle visuel par le médecin en charge
du projet, en l'absence de tout Dice et de tout NASCET de référence.

Et le point le plus délicat de notre méthode n'est pas résolu par l'antériorité non plus :
**le bulbe n'a de classe dédiée dans aucun modèle disponible** (risque R-1 du plan). Sur ce
point précis, cinq promotions n'apportent rien — aucune n'y est arrivée.

---

## 6. Apports de la revue, reportés dans le plan

Aucun de ces points n'était dans la première version de
[`plan-implementation-segmentation.md`](plan-implementation-segmentation.md) ; ils y ont
tous été reportés à l'issue de cette revue — les quatre premiers dans le corps du plan, le
cinquième (ONNX) dans sa section hors périmètre.

| Élément | Origine |
|---|---|
| Découper le volume en Z avant l'inférence | **nouveau** — l'idée vient de G3, le critère non : le leur désigne le vertex (§4.1), remplacé par les bornes poumons/sinus. Atténue R-2 |
| Interdire CLAHE / gamma / normalisation par coupe | **nouveau** — §3.2, un piège que deux promotions ont franchi |
| Vérifier explicitement l'orientation gauche/droite en recette | **nouveau** — §3.4 |
| Annotation phase 5 en 3D Slicer, **pas** VIA | **précisé** — §4.3 |
| ONNX pour le modèle de risque | **noté**, hors périmètre — §4.4 |

---

## Sources

Tous les fichiers cités ont été lus dans les dépôts, le 19 août 2026.

| Année | Dépôt |
|---|---|
| 2020–2021 | https://gitlab.com/mbds_projects/2020_2021/deep-bridge-tpt |
| 2021–2022 | https://gitlab.com/mbds_projects/2021_2022/tpi-5-deep-bridge |
| 2022–2023 | https://github.com/Master-2-MIAGE-MBDS/tpi-deep-bridge |
| 2023–2024 | https://github.com/MBDS-23-24/tpi-deepbridge23-24 |
| 2024–2025 G1 | https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-rocamora-quatela-lafaire-canavaggio |
| 2024–2025 G2 | https://github.com/Master-2-MIAGE-MBDS/projets-d-innovation-24-25-barrali-choubrac-colin |
| 2024–2025 G3 | https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe1-tpi |
| 2024–2025 G4 | https://github.com/MBDS-ANTENNES-24-25/projets-d-innovation-deepbridge-groupe2-tpi |
