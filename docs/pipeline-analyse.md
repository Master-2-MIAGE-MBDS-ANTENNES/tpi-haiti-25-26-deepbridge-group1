# Le pipeline d'analyse : d'une série DICOM à un NASCET

Ce document décrit **la chaîne de traitement ML** : ce qui arrive à une série
d'angioscanner entre son chargement et le pourcentage de sténose rendu au backend. Il
décrit aussi **où vit chaque étape dans le code**, et **ce que la chaîne refuse de faire**,
qui compte autant que ce qu'elle fait.

Trois documents voisins couvrent le reste, et ne sont pas répétés ici :

| Document | Question traitée |
|---|---|
| [`methode-segmentation.md`](methode-segmentation.md) | ce qu'ont fait les promotions précédentes, et pourquoi leurs mesures ne sont pas des NASCET |
| [`plan-implementation-segmentation.md`](plan-implementation-segmentation.md) | le quoi et le pourquoi des décisions de segmentation |
| [`flux-analyse.md`](flux-analyse.md) | le flux applicatif : frontend, backend, stockage des fichiers, correction par le médecin |

---

## 1. La chaîne en un coup d'œil

```
   série DICOM  —  environ 700 coupes, du thorax au vertex
        │
        ▼
   ┌──────────────────────────┐
   │ 1. Lecture               │   dicom_volume.load_series
   │    tri sur z, HU         │
   └────────────┬─────────────┘
                ▼
   ┌──────────────────────────┐
   │ 2. Bornage du cou        │   neck_bounds.find_neck
   │    ou REFUS explicite    │
   └────────────┬─────────────┘
                ▼
   ┌──────────────────────────┐         ┌──────────────┐
   │ 3. Segmentation          │ ◀────── │  mask_cache  │
   │    2 tâches TotalSeg     │ ──────▶ │  empreinte   │
   └────────────┬─────────────┘         └──────────────┘
                ▼
   ┌──────────────────────────┐
   │ 4. Continuité du masque  │   vessel_repair  /  centerline
   │    NON intégrée (§5)     │
   └────────────┬─────────────┘
                ▼
   ┌──────────────────────────┐
   │ 5. Diamètres             │   carotid_measure
   │    sphère inscrite 3D    │
   └────────────┬─────────────┘
                ▼
   ┌──────────────────────────┐
   │ 6. Gradation, décision   │   domain.stenosis, domain.decision
   └────────────┬─────────────┘
                ▼
   ┌──────────────────────────┐
   │ 7. Lot de sorties        │   analysis_bundle.build
   └──────────────────────────┘
```

Une version PlantUML de ce schéma, avec les couches du worker et les points de refus,
est dans [`diagrammes-sequence.md`](diagrammes-sequence.md) §1.

Chaque étape est reproductible dans un notebook : la 1 à la 3 au
[notebook 02](../ml/notebooks/02-segmentation-et-mesure.ipynb), la 4 aux notebooks 04 et
06, la 5 et la 6 au notebook 02, la 7 au [notebook 03](../ml/notebooks/03-sorties-et-contrat.ipynb).

---

## 2. Étape 1 — Lire la série

`dicom_volume.load_series` fait deux choses dont dépend tout le reste, et que les
implémentations précédentes ne faisaient pas.

**Le tri se fait sur `ImagePositionPatient`, jamais sur le nom de fichier.** Les fichiers
du corpus se terminent par `.1.dcm`, `.2.dcm`, … `.100.dcm` : un tri alphabétique place
`.100` avant `.2` et mélange les coupes. Deux coupes voisines dans l'anatomie doivent être
voisines dans le tableau, sinon toute mesure en z est fausse.

**Les intensités sont converties en unités Hounsfield** via `RescaleSlope` et
`RescaleIntercept`. Les HU sont une échelle absolue — l'air à −1000, l'eau à 0, l'os au
delà de 700 — et c'est ce qui permet des seuils fixes aux étapes suivantes. Une
normalisation min/max par coupe la détruirait.

La fonction refuse un dossier contenant plusieurs `SeriesInstanceUID` : un dossier
désigne une série et une seule.

Le repère : `z` est `ImagePositionPatient[2]`, en millimètres, croissant vers la tête.
L'origine est celle du scanner, donc arbitraire — seuls les écarts ont un sens, et des `z`
négatifs sont normaux. L'espacement est anisotrope sur ce corpus : environ 0,3 mm entre
coupes, 0,5 mm dans le plan.

---

## 3. Étape 2 — Borner le cou

L'acquisition va du thorax au vertex ; la mesure NASCET ne concerne que la portion
cervicale. Tout le reste est du calcul payé pour rien, et sur une inférence CPU qui se
compte en minutes, c'est le premier levier — la réduction mesurée est d'un facteur 2,4 à 3.

### Le critère qui ne marche pas

La promotion 2024-2025 cherchait la coupe où la proportion de pixels vides est maximale,
en supposant le cou la section la plus étroite. Reproduit sur ce corpus, ce critère
**désigne le sommet du crâne**. La raison est physique : « le cou est la section la plus
étroite » n'est vrai que si l'acquisition s'arrête au-dessus des épaules. Ici elle monte
jusqu'au vertex, le haut du crâne est plus étroit que le cou, et le profil croît de façon
monotone : le maximum tombe forcément sur la dernière coupe.

### Le critère retenu — deux bornes anatomiques

On encadre le cou par deux repères que le scanner montre sans ambiguïté : en bas le sommet
des poumons, en haut les sinus de la face. Entre les deux, seule la trachée contient de
l'air. Mesuré sur le corpus :

| Structure | Aire d'air intra-corporel |
|---|---|
| Poumons | 9 000 – 17 000 mm² |
| Sinus de la face | 1 000 – 2 100 mm² |
| Trachée cervicale | 100 – 300 mm² |

Le cou est la **première plage contiguë sous 800 mm² au-dessus des poumons** — la
première, pas la plus longue. Sur au moins une étude du corpus, la plage du crâne compte
48 échantillons contre 44 pour le cou : prendre la plus longue recadrait sur le cerveau,
sans le moindre avertissement.

L'air *extérieur* au patient est exclu en ne comptant que ce qui tombe dans le corps
rempli, c'est-à-dire la plus grande composante connexe au-dessus de −400 HU. Cela écarte
aussi la table d'examen.

### Le critère refuse plutôt que de deviner

Sur les quatre séries câblées au frontend, il tient sur trois. La quatrième a un champ de
vue plus serré : la paroi thoracique est coupée par le bord de l'image, le corps n'est
donc pas une région fermée et les poumons ne comptent pas comme air intra-corporel.
`find_neck` détecte ce cas et renvoie `valid=False` avec le motif, **au lieu de recadrer
sur le cerveau**. C'est la règle générale de la chaîne : aucun repli silencieux.

La borne haute prend une marge bien plus large que la borne basse. La carotide interne ne
s'arrête pas où commencent les sinus, elle monte vers la base du crâne : mesuré sur
54 côtés, dans 50 cas le masque touchait la dernière coupe du volume, donc l'artère était
tronquée par le recadrage et le diamètre distal — pris sur le quart supérieur du profil —
était mesuré sur ce vaisseau coupé.

---

## 4. Étape 3 — Segmenter

**Deux tâches TotalSegmentator, pas une.**

| Tâche | Classes reprises | Ce qu'elles couvrent |
|---|---|---|
| `total` | `common_carotid_artery_right` / `_left` | carotides primitives |
| `headneck_bones_vessels` | `internal_carotid_artery_right` / `_left` | carotides internes |

Le NASCET se mesure sur l'**interne** : la seconde tâche n'est pas un supplément. Les deux
masques sont fusionnés par côté, et le côté vient du **nom de la classe** — un côté
anatomique, jamais une position à l'écran.

Trois points de mise en œuvre, chacun appris en le faisant tourner :

- **`fast=False`.** À 3 mm de résolution, une sténose serrée fait moins d'un voxel.
  L'inférence coûte environ 2 min par tâche pour 520 coupes sur Apple MPS ; c'est le prix
  de la mesure.
- **Sortie multi-label, jamais `--roi_subset`.** Mesuré sur le corpus, cette option recadre
  l'image sur une pré-segmentation puis rend des masques **vides**, là où la même tâche
  sans elle trouve environ 50 000 voxels par côté. On extrait donc les classes du fichier
  multi-label nous-mêmes.
- **L'inférence passe par la ligne de commande, pas par l'API Python.** nnU-Net démarre ses
  processus fils en `spawn` : appelée depuis un kernel Jupyter, l'API ré-importe `__main__`
  et casse.

### Le cache, et son empreinte

Les masques sont mis en cache hors du dépôt, sous `derived/` : un masque dérivé d'un
scanner reste une donnée patient. `mask_cache` y inscrit une **empreinte du recadrage**
— forme du volume, `z0`, espacement. Si les bornes du cou changent, les masques d'hier ne
décrivent plus ce volume et le cache est purgé. Un cache **sans** empreinte est traité
comme invalide : on ne sait pas sur quel recadrage il a été calculé, donc on ne peut pas
le croire.

### Le défaut connu : le masque lâche à la bifurcation

`headneck_bones_vessels` n'a **aucune classe pour la carotide externe**. Juste au-dessus
de la bifurcation, l'interne et l'externe sont deux vaisseaux ronds, opacifiés, à quelques
millimètres l'un de l'autre : le modèle doit désigner laquelle est l'interne, il hésite, le
masque s'amenuise jusqu'à quelques voxels, disparaît, puis **reprend environ 7 mm plus
loin, sur l'autre branche**.

Le trou mesure 5 à 7 mm par côté, et **37 côtés sur 54** présentent une interruption à la
jonction des deux tâches. Ce n'est pas un problème de raccord : les masques des deux
tâches se *recouvrent* en z. Le vaisseau est bien présent et opacifié — environ 460 HU au
milieu du trou. **C'est l'étiquette qui manque, pas l'image.**

`totalseg.gaps()` mesure ce décrochage et `gap_warnings()` le formule. Aucune des deux ne
le répare.

La formulation se fait **là où les coordonnées de la série sont connues** — dans
`measurement/totalseg_adapter.py` et dans `analysis_bundle/assembly.py`, qui tiennent
`kept` et `z` — et non dans `segment()`, qui ne manipule qu'un volume recadré. La phrase
cite ainsi le numéro de coupe affiché par le viewer, pas l'indice interne : sur la série
TSA de 1230 coupes, le recadrage commence à l'indice 255, et les deux numérotations
diffèrent de 8 cm.

---

## 5. Étape 4 — La continuité, et pourquoi elle n'est pas branchée

Deux approches ont été étudiées. **Aucune n'est intégrée à la chaîne de mesure**, et la
raison est la même dans les deux cas.

**La réparation guidée par l'image** (`vessel_repair`) comble une interruption en relisant
le signal : on interpole une amorce, on fait croître la composante connexe dans la plage
HU de la lumière, coupe par coupe. Elle **refuse** deux fois — au-delà de 15 mm de trou, et
au-delà de 4 mm d'écart latéral entre les barycentres de part et d'autre, signature d'un
changement de branche. Et elle est en tout-ou-rien : si une seule coupe échoue, le trou
reste ouvert.

Elle fonctionne, et pourtant elle **fausse la mesure**. Le masque du réseau sous-estime la
lumière opacifiée ; les coupes comblées, dont le critère est un seuil HU, sont plusieurs
fois plus larges que les coupes voisines produites par le réseau, à anatomie quasi
identique. Un profil de diamètre qui mélange les deux n'est pas homogène : le minimum ne
tombera jamais sur une coupe comblée, donc la sténose sera cherchée ailleurs. Mesuré, le
NASCET passe de 23 % à 48 % sans qu'aucune sténose nouvelle n'ait été vue.

**Le contour actif géodésique** (`centerline`, d'après Tang & van Walsum, *Med Phys* 2013)
inverse l'ordre : on suit le vaisseau pour en délimiter les voxels, au lieu de segmenter
des voxels pour en déduire un vaisseau. Il produit le premier masque continu à travers la
bifurcation. Mais son étendue dépend fortement du paramètre `σ_s`, et **choisir sa valeur
reviendrait à viser l'accord avec TotalSegmentator, dont on a établi qu'il sous-segmente** :
c'est circulaire. Le papier optimise ce paramètre sur 56 angioscanners avec segmentations
de référence ; sans référence, aucun réglage n'est justifiable.

**Conclusion de l'étape 4 :** rétablir la topologie ne suffit pas. Pour mesurer, il faut un
**seul critère de délimitation sur tout le vaisseau** — laisser le modèle *localiser* la
carotide, et confier la *délimitation de la lumière* à un critère unique et homogène. C'est
le travail suivant, et il n'est pas fait.

---

## 6. Étape 5 — Mesurer les diamètres

Le diamètre est celui de la **sphère inscrite** : transformée de distance en 3D, puis
`diamètre = 2 × rayon maximal` sur la coupe. Deux détails font toute la différence.

**La transformée reçoit l'espacement réel.** L'espacement est anisotrope — 0,3 mm en z
contre 0,5 mm dans le plan — et sans cet argument le résultat sort en voxels. C'est
exactement l'erreur des « aires en pixels² » des promotions précédentes : un nombre sans
unité physique, dont on ne peut tirer aucun NASCET.

**La distance est calculée en 3D**, donc le rayon reste juste même quand le vaisseau est
oblique. Une mesure dans le plan de coupe surestimerait.

Trois points sont ensuite choisis sur le profil : le minimum (la sténose), une référence
distale saine prise sur le quart supérieur, et le bulbe. `pick_diameters` reçoit un
**plancher de résolution** valant deux voxels dans le plan : un minimum qui descend à ce
plancher n'est pas une sténose, c'est un masque interrompu. Sans ce garde-fou, la chaîne
lit dans le trou de la bifurcation un diamètre de 0,6 mm et annonce un NASCET « sévère »
des deux côtés — un artefact. Avec lui, la mesure est déclarée **non recevable**.

Le profil complet est écrit en JSON à côté des masques. Ce n'est pas décoratif : il rend le
choix des trois points **contestable** par le médecin en charge du projet, au lieu d'être
à croire sur parole.

---

## 7. Étape 6 — Grader et décider

Cette étape ne touche plus à l'image. Elle vit dans `ml/domain/`, qui n'importe que la
bibliothèque standard.

| Formule | Définition | Référence |
|---|---|---|
| NASCET | `(1 − Dsténose / Ddistal) × 100` | artère distale saine |
| ECST | `(1 − Dsténose / Dbulbe) × 100` | diamètre estimé du bulbe |

Les deux mesurent la même lésion avec une référence différente et ne sont pas
interchangeables : pour une même sténose, ECST rend un pourcentage plus élevé. Les deux
refusent une référence nulle plutôt que de rendre un infini.

La gradation est inclusive vers le haut : en dessous de 50 % `mild`, de 50 à 70 %
`moderate`, à partir de 70 % `severe`. Le seuil d'indication chirurgicale vaut également
50 % — il coïncide aujourd'hui avec le seuil `moderate`, mais reste déclaré séparément :
graduer une sténose et décider d'opérer sont deux décisions cliniques, révisables
indépendamment.

**Ces trois nombres n'existent qu'à un seul endroit du dépôt.** Ils étaient auparavant
recopiés dans le worker et dans l'outillage ; une révision par le médecin en charge du
projet demandait de se souvenir des deux.

---

## 8. Étape 7 — Ce qu'une analyse rend

`analysis_bundle.build` écrit un lot complet, dont chaque pièce a un consommateur
différent :

| Sortie | Consommateur | Format |
|---|---|---|
| `analysis.json` | backend .NET | JSON, forme de `AnalysisResult` |
| `carotid_seg.dcm` | frontend, cornerstone3d | DICOM SEG, 2 segments |
| `mask_right.nii.gz`, `mask_left.nii.gz` | ML, 3D Slicer, ré-inférence | NIfTI |
| `diameter_profile.json` | frontend, médecin en charge du projet | JSON |
| aperçus PNG, `report.md`, `report.html` | médecin | images et rapport |

Le DICOM SEG est retenu plutôt que le NIfTI pour la visionneuse parce que **son alignement
est porté par le fichier** : chaque frame référence le `SOPInstanceUID` de sa coupe source,
donc un masque partiel se superpose au bon endroit sans arithmétique côté client. Il pèse
environ 34 Mo non compressé, mais un masque est presque vide : gzippé il tombe à 0,1 Mo,
soit un facteur 300. **La compression doit être activée sur la route qui le sert.**

La règle qui gouverne le rapport médecin : une mesure doit pouvoir être contestée, donc
chaque chiffre est montré à l'endroit d'où il vient. Un côté mesuré et un côté refusé avec
sa raison valent mieux que deux chiffres dont l'un est faux.

---

## 9. Où vit chaque étape

Depuis le remaniement d'août 2026, le code du worker est en quatre couches, et les
dépendances ne vont que vers l'intérieur.

```
   app/          FastAPI, pydantic, routes, rédaction du français
     │
     ▼
   usecases/     AnalyzeCarotid — l'enchaînement, sans HTTP ni disque
     │
     ├──────────────▶  measurement/   port DiameterMeasurer + adaptateurs
     ▼
   domain/       NASCET, ECST, gradation, indication — stdlib seulement
```

| Couche | Contenu | Dépendances tierces |
|---|---|---|
| `domain/` | formules, seuils, entités | `dataclasses`, `typing` |
| `measurement/` | le port et ses deux adaptateurs | aucune au chargement |
| `usecases/` | `AnalyzeCarotid` | aucune |
| `app/` | routes, DTO, présentation | `fastapi`, `pydantic` |

`fastapi` et `pydantic` n'apparaissent que dans `app/`. Le cas d'usage s'exerce sans
serveur, sans disque et sans modèle : ses trois dépendances — le mesureur, le résolveur de
modèle, l'existence de la série — sont injectées.

Le **port** `DiameterMeasurer` est ce qui sépare « comment on obtient un diamètre » du
reste. Deux adaptateurs l'implémentent : un bouchon à valeurs fixes, et un adaptateur
TotalSegmentator qui enchaîne les étapes 1 à 5. Le choix se fait au démarrage, et le repli
est **annoncé** dans le champ `warnings` de la réponse. La variable d'environnement
`DEEPBRIDGE_MEASURER` force l'un ou l'autre.

Les étapes 1 à 5 vivent aujourd'hui dans `ml/tools/`, qui tourne sur l'hôte et n'est pas
copié dans l'image du worker — celle-ci tient en trois paquets, là où l'outillage tire
scipy, pydicom et TotalSegmentator. **En conteneur, l'adaptateur réel se déclare donc
indisponible** en nommant ce qui manque, et le bouchon prend le relais. Le rendre
utilisable demande une décision de packaging qui n'est pas prise.

---

## 10. Ce que ce pipeline n'établit pas

Cette section est aussi importante que les précédentes.

**Rien sur l'exactitude.** Le corpus ne contient aucune annotation : 138 008 en-têtes DICOM
audités, zéro RT Structure Set, zéro Segmentation. Il n'existe donc ni Dice calculable, ni
NASCET de radiologue à opposer aux chiffres produits. Un profil de diamètre plausible n'est
pas pour autant un profil juste.

**Le NASCET lui-même reste non mesurable en l'état** tant que le masque lâche à la
bifurcation. La chaîne le détecte et déclare la mesure non recevable — mais détecter n'est
pas mesurer.

**Les seuils de la réparation** — 15 mm et 4 mm — sont motivés par l'anatomie et par les
écarts observés, pas optimisés. Ils doivent être discutés avec le médecin en charge du
projet.

**L'adaptateur TotalSegmentator n'a jamais tourné de bout en bout.** Les fonctions qu'il
enchaîne sont éprouvées dans les notebooks 02 et 04 ; la composition, elle, ne l'est pas.

**`success_probability`, `complication_risk` et le rapport en langage naturel** sont des
valeurs de remplissage. Aucun modèle de risque n'a été entraîné, et le rapport le dit.

---

## Régénérer les versions LaTeX et PDF

Ce fichier Markdown est la **source unique**. Le `.tex` et le `.pdf` en sont dérivés.

```bash
cd docs
pandoc pipeline-analyse.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Le pipeline d'analyse" \
  -V subtitle="d'une série DICOM à un NASCET" \
  -V author="DeepBridge 25/26" -V date="28 août 2026" \
  --syntax-highlighting=tango -o pipeline-analyse.tex
xelatex pipeline-analyse.tex && xelatex pipeline-analyse.tex
```

`--from=markdown` et non `gfm` : seul ce lecteur calcule des largeurs de colonnes, sans
quoi les tableaux débordent de la page. `preambule-deepbridge.tex` fixe la police à chasse
fixe sur DejaVu Sans Mono, sans laquelle les schémas des §1 et §9 — dessinés avec
`│ ─ ▶ ◀` — seraient **effacés sans erreur**.
