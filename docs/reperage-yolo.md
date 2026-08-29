# Repérer les vaisseaux carotidiens avec YOLO

**État au 26 août 2026.** Ce document répond à une question qui nous a été posée : *peut-on
utiliser YOLO — YOLO11 ou une autre version — dans DeepBridge, et qu'est-ce que cela
apporterait à la mesure de sténose carotidienne (CAS) ?*

La réponse tient en trois phrases, et chacune est étayée plus bas.

1. **Oui, mais pas à la place de TotalSegmentator.** YOLO ne mesure pas de diamètre ; il
   dit *où* est un objet et *comment il s'appelle*. Ce sont deux métiers différents.
2. **Le service qu'il rend est précisément celui qui nous manque** : nommer les branches à
   la bifurcation, là où TotalSegmentator s'abstient sur **119 études sur 134**.
3. **Le coût réel n'est pas le modèle, c'est l'étiquetage.** Le corpus ne contient aucune
   annotation, et le cache TotalSegmentator ne peut pas en fabriquer pour la carotide
   externe — celle-là même qui manque.

> Reproductible : [`ml/notebooks/07-reperage-yolo.ipynb`](../ml/notebooks/README.md).
> La fabrication du jeu de données vit dans
> [`ml/tools/yolo_dataset.py`](../ml/tools/README.md), pas dans le notebook.
>
> **Les figures du notebook sont des coupes scanner de patients** : ses sorties sont vidées
> avant commit, et le jeu YOLO est écrit sous `$DEEPBRIDGE_DATA_ROOT/derived/yolo/`, hors du
> dépôt ([`decisions.md`](decisions.md) §5).

---

## 1. Ce que YOLO fait, et ce qu'il ne fait pas

YOLO (*You Only Look Once*) est un détecteur **une passe** : il découpe l'image en une
grille et prédit directement, pour chaque cellule, des boîtes englobantes et une classe.
Il n'y a ni proposition de régions, ni second réseau de classification — d'où sa vitesse.

La famille compte aujourd'hui plusieurs lignées maintenues par des équipes différentes
(v5, v8, v11 et v12 chez Ultralytics ; v7 et v9 ailleurs ; RT-DETR à côté). **Nous ne
choisissons pas la version la plus récente pour elle-même** : l'intérêt ici est
l'écosystème `ultralytics`, qui fournit d'une même interface la détection, la segmentation
d'instances et le suivi, et qui accepte un dossier d'images PNG avec un `.txt` par image.
Le notebook affiche la version réellement installée plutôt que d'en supposer une.

Quatre tâches sont disponibles, et il faut les distinguer :

| Tâche | Sortie | Utile ici ? |
|---|---|---|
| `detect` | boîte + classe | **Oui** — c'est le nommage qui nous manque |
| `segment` | masque d'instance + classe | Oui, en complément — un masque **par objet**, ce que TotalSegmentator ne donne pas |
| `classify` | une classe pour l'image entière | Non — une coupe contient plusieurs vaisseaux |
| `pose` | points-clés | Non |

**Ce que YOLO ne fera pas, et qu'il ne faut pas lui demander.** Une boîte englobante n'a
pas de résolution sous-pixellique. Nos voxels font 0,49 mm dans le plan (médiane du
corpus) et une sténose serrée mesure 1,5 à 2 mm : mesurer un diamètre sur une boîte
donnerait une erreur de l'ordre de 30 %. **La mesure reste dans
[`carotid_measure.py`](../ml/tools/README.md)**, qui travaille en millimètres sur un
masque, par transformée de distance. YOLO alimente cette chaîne, il ne la remplace pas.

Deuxième limite, structurelle : YOLO travaille **coupe par coupe**. Il ne connaît pas la
continuité en z, qui est justement l'argument anatomique sur lequel repose toute notre
correction de masque ([`continuite-masque.md`](continuite-masque.md)). Un détecteur 2D
produit des propositions ; c'est la chaîne 3D qui décide.

---

## 2. Le problème qu'il peut résoudre

Le blocage de DeepBridge est documenté et chiffré ([`bifurcation.md`](bifurcation.md)) :
la tâche `headneck_bones_vessels` possède une classe `internal_carotid_artery_{right,left}`
mais **aucune classe pour la carotide externe**. Au-dessus de la division, le modèle doit
donc désigner laquelle des deux branches est l'interne alors qu'on ne lui a jamais montré
l'autre. Il s'abstient, et le masque se troue.

Mesuré sur `features.csv`, les 134 études traitées :

| Constat | Chiffre |
|---|---|
| Études présentant **au moins une** interruption de masque | **119 / 134** |
| Interruptions relevées au total | **270** |
| Longueur médiane d'une interruption | **5,7 mm** |
| Interruption la plus longue | **43,2 mm** |

Et le point décisif, déjà vérifié : **au milieu du trou, le HU local monte à 458–690**. La
lumière est parfaitement opacifiée. **L'image contient le vaisseau ; c'est l'étiquette qui
manque.** Or nommer un objet visible dans une image est exactement la tâche d'un détecteur.

C'est là toute la thèse de ce document. Nous n'ajoutons pas YOLO parce qu'il est rapide ou
à la mode — la vitesse ne nous intéresse pas, une analyse tourne déjà en 6 minutes et
personne ne la regarde en direct. Nous l'ajoutons parce qu'il fait la seule chose que
TotalSegmentator refuse de faire à la bifurcation : **attribuer un nom à chacune des deux
branches.**

---

## 3. Où il s'insère dans la chaîne

Trois usages, du plus sûr au plus spéculatif. Ils ne demandent pas le même effort et ne
méritent pas la même confiance.

### 3.1 Amorcer le suivi de la branche externe — le gain le plus direct

`ml/tools/centerline.py` contient déjà `_external_seed()`, dont le nom dit l'embarras :
« trouver la branche que personne ne nomme ». Pour suivre la carotide externe par contour
actif, il faut un point de départ, et aujourd'hui ce point est **deviné par géométrie** —
sur la même coupe que l'interne, on retient le vaisseau opacifié le plus proche dont la
section est plausible et qui se trouve entre 3 et 20 mm. Aucune de ces conditions ne dit
que c'est une carotide externe : une jugulaire opacifiée les remplit toutes.

Un détecteur qui annonce « `ECA_right`, boîte (x, y), confiance 0,82 » remplace cette
heuristique par une proposition **nommée et notée**. La confiance est ce qui manque le plus :
elle permet de *refuser* l'amorce, là où le critère géométrique rend toujours quelque chose.

C'est le point d'insertion le plus intéressant parce qu'il est **local** : il ne change
rien au reste de la chaîne, et son échec est visible — soit le détecteur propose une boîte
dans le trou, soit il n'en propose pas.

### 3.2 Trier les coupes avant l'inférence lourde

Une série TSA fait 1 110 coupes (médiane du corpus) pour ~170 mm de cou utile. Une passe
YOLO sur des PNG 512×512 se compte en millisecondes par coupe, là où TotalSegmentator
demande ~6 minutes pour deux tâches. Faire passer le détecteur d'abord permettrait de
restreindre le volume envoyé au segmenteur.

**À pondérer honnêtement :** `dicom_volume.find_neck()` fait déjà ce recadrage, gratuitement,
à partir du profil d'air. Le gain de YOLO ici serait marginal. Cet usage n'est mentionné que
pour être écarté — c'est celui qu'on cite spontanément quand on parle de YOLO, et ce n'est
pas celui qui compte.

### 3.3 Contrôler la plausibilité d'un masque

Un détecteur entraîné sur le corpus apprend à quoi ressemble une coupe carotidienne
normale. Une coupe où il ne détecte rien, alors que le masque en revendique un, est un
signal de contradiction utilisable dans `avertissements` — la colonne que `feature_table.py`
remplit déjà. Ce n'est pas une validation clinique, c'est un garde-fou.

---

## 4. Les données d'entraînement — le vrai coût

**Le corpus ne contient aucune annotation** : 138 008 en-têtes DICOM audités, zéro objet de
contourage ([`decisions.md`](decisions.md) §9). Entraîner exige donc d'en créer, et c'est
ici que se joue la faisabilité.

### 4.1 Ce que le cache donne gratuitement

Les masques TotalSegmentator sont déjà calculés et mis en cache pour **123 études** sous
`$DEEPBRIDGE_DATA_ROOT/derived/`. `yolo_dataset.py` les convertit en boîtes YOLO sans
relancer une seule inférence : composantes connexes par coupe, boîte englobante par
composante, PNG fenêtré en HU vasculaires (−100 à 700 HU).

**Mais le goulot n'est pas là où on l'attend.** Ce sont les *images* qui manquent, pas les
masques. Relevé sur le disque :

| Ressource | Disponible |
|---|---|
| Caches de masques (`crop.json` présent) | **123 études** |
| Caches conservant `volume.nii.gz` | **17** — il pèse ~300 Mo et a été effacé après extraction des masques |
| Séries DICOM extraites sous `dataset/scan/` | **20** |
| Études du corpus au total | 150 |
| **Exploitables aujourd'hui** (masque **et** source d'image) | **17** |

`yolo_dataset.py` sait relire une coupe dans la série DICOM et lui appliquer le recadrage
figé par `crop.json` quand `volume.nii.gz` a disparu — reconstruction **vérifiée au HU
près**, écart maximal nul sur une étude disposant des deux. Cela ne règle donc que le cas
où la série est extraite ; pour les 106 autres, il faut d'abord relancer
[`extract_studies.py`](../ml/tools/README.md), au prix de ~500 Mo par étude.

Mesuré sur ce qui est disponible — 14 études exploitées, une coupe annotée sur 8 :
**694 coupes, 1 399 boîtes.** Au pas 1 sur les 17 études, on serait autour de 5 500 coupes ;
sur le corpus entier ré-extrait, de l'ordre de 45 000. **Le volume n'est pas le facteur
limitant** — c'est le contenu des étiquettes, section suivante.

### 4.2 Ce que le cache ne donnera jamais

Et c'est le point à ne pas escamoter. Les pseudo-étiquettes héritent des classes de
TotalSegmentator :

| Classe | Bootstrappable depuis le cache ? |
|---|---|
| `CCA_right`, `CCA_left` | oui — tâche `total` |
| `ICA_right`, `ICA_left` | oui — tâche `headneck_bones_vessels` |
| **`ECA_right`, `ECA_left`** | **non — la classe n'existe pas en amont** |

Un détecteur entraîné uniquement sur ce jeu **reproduira exactement le trou qu'on cherche à
combler**. Il ne connaîtra pas la carotide externe, donc il ne saura pas dire laquelle des
deux branches est l'interne, donc il s'abstiendra au même endroit — pour la même raison.

`yolo_dataset.py` déclare néanmoins les six classes dans `data.yaml` et écrit `ECA_*`
**vides**, plutôt que de produire un jeu à quatre classes. C'est délibéré : un jeu à quatre
classes laisserait croire que le problème est ailleurs.

### 4.3 La conséquence : la correction humaine n'est pas optionnelle

Le chemin réaliste est celui que [`annotation_kit.py`](../ml/tools/README.md) prépare déjà,
avec les **mêmes six classes** :

1. exporter des cas avec leur pseudo-étiquette TotalSegmentator ;
2. les corriger dans 3D Slicer — **en ajoutant la carotide externe**, 10 à 15 min par cas ;
3. reverser les corrections dans le jeu YOLO.

Ordre de grandeur : **20 à 30 cas corrigés**, soit 5 à 8 heures de travail, suffisent pour
un détecteur d'essai. C'est le poste de coût dominant du projet, très loin devant
l'entraînement lui-même. Toute présentation de YOLO qui n'annonce pas ce chiffre est une
présentation malhonnête.

### 4.4 Une difficulté propre à ce corpus : les cibles sont minuscules

Mesuré sur les 1 399 boîtes du jeu bootstrappé :

| | Valeur |
|---|---|
| Largeur médiane d'une boîte | **12 px** sur 512 (0,023 en normalisé) |
| Aire médiane | **132 px²** |
| 5e et 95e percentiles de largeur | 6 – 19 px |

C'est **petit** pour un détecteur : la tête la plus fine de YOLO travaille au pas de 8 pixels,
donc une carotide occupe une à deux cellules. La détection de petits objets est le régime où
YOLO est le plus faible, et cela a trois conséquences pratiques, à prévoir plutôt qu'à
découvrir :

- **ne pas réduire `imgsz`** — descendre à 320 ferait passer la cible sous le pas de la grille ;
- **la convergence est lente** ; un entraînement écourté donne un mAP proche de zéro qu'il
  serait faux d'interpréter comme « YOLO ne sait pas faire ». La courbe est dans
  `derived/yolo_runs/*/results.csv`, et c'est elle qu'il faut lire, pas un score isolé ;
- **la variante `segment` mérite d'être essayée** avant de conclure : un masque d'instance est
  supervisé plus densément qu'une boîte de 12 px de côté.

### 4.5 Deux pièges d'étiquetage, déjà identifiés

- **Partage train/val par ÉTUDE, jamais par coupe.** Deux coupes voisines de la même série
  sont quasi identiques : réparties au hasard, le modèle validerait sur des images qu'il a
  vues, et le score serait flatteur et faux. `yolo_dataset.py` répartit par étude.
- **Le côté est ANATOMIQUE, pas une position à l'écran.** `CCA_right` est la carotide droite
  du *patient*, qui apparaît à *gauche* de l'image en convention radiologique. C'est déjà la
  règle du dépôt ([`methode-segmentation.md`](methode-segmentation.md) §3.4) ; elle interdit
  au passage l'augmentation par **miroir horizontal**, qui échangerait les classes droite et
  gauche sans changer l'étiquette. Une erreur invisible à l'œil, et clinique.

---

## 5. Comparaison avec TotalSegmentator

Les deux ne sont pas en concurrence — c'est la conclusion du tableau, pas son préambule.

| | TotalSegmentator | YOLO11 (`detect` / `segment`) |
|---|---|---|
| Nature | segmentation sémantique 3D (nnU-Net) | détection / segmentation d'instances 2D |
| Entrée | volume NIfTI | image, coupe par coupe |
| Sortie | un masque par classe, sur tout le volume | boîtes ou masques **par objet**, avec confiance |
| Sépare deux vaisseaux voisins ? | non — une classe, un masque | **oui** — c'est le principe d'une instance |
| Score de confiance par objet | non | **oui** — exploitable pour refuser |
| Carotide externe | **aucune classe** | possible, si on l'annote |
| Anatomie couverte | ~117 structures, prête à l'emploi | rien — tout est à entraîner |
| Continuité en z | implicite (3D) | aucune — à reconstruire |
| Précision de mesure | voxel, exploitable en mm | boîte — **inexploitable pour un diamètre** |
| Coût sur ce corpus | ~6 min / étude (Apple Silicon, `mps`) | quelques ms / coupe en inférence |
| Prêt à l'emploi | **oui**, aucune annotation requise | non — annotation obligatoire |
| Licence | Apache-2.0 (code) | **AGPL-3.0** — voir §7 |

**Lecture.** TotalSegmentator apporte l'anatomie et la mesure ; YOLO apporte l'individuation
et le nommage. La ligne qui décide est « sépare deux vaisseaux voisins » : à la bifurcation,
il y a deux vaisseaux ronds et bien contrastés dans la même image, et c'est exactement ce
qu'une segmentation sémantique ne sait pas distinguer alors qu'un détecteur d'instances le
fait par construction.

**On ne remplace donc pas l'un par l'autre.** Le jour où le détecteur fonctionne, la chaîne
devient : TotalSegmentator pour le masque et la mesure, YOLO pour nommer les branches dans
les zones où le premier s'abstient.

---

## 6. Plan d'implémentation

Quatre étapes, chacune avec un critère d'arrêt explicite. On ne passe pas à la suivante
sans que la précédente soit vérifiée.

| Étape | Contenu | Critère pour continuer | Coût |
|---|---|---|---|
| **A. Jeu bootstrappé** | `yolo_dataset.py` sur les études exploitables ; ré-extraire les séries manquantes pour aller au-delà de 17 | le détecteur retrouve CCA et ICA sur des études jamais vues | fait — minutes ; ~60 Go de disque pour tout le corpus |
| **B. Ligne de base** | fine-tuning `yolo11n` sur ce jeu, 4 classes réellement peuplées | rappel correct hors bifurcation, **et abstention confirmée dans le trou** | fait — mAP50 **0,80**, ~50 min sur MPS |
| **C. Annotation ECA** | 20–30 cas corrigés dans 3D Slicer via `annotation_kit.py` | la classe `ECA_*` est peuplée et relue sans erreur | **5–8 h humaines** |
| **D. Intégration** | le détecteur alimente `_external_seed()` dans `centerline.py` | le nombre de côtés recevables augmente dans `features.csv` | ~1 j |

L'étape B a une particularité qu'il faut assumer : **son résultat attendu est un échec
partiel.** Un modèle entraîné sans classe externe doit décrocher à la bifurcation. S'il ne
décroche pas, ce n'est pas une bonne nouvelle — c'est que le partage train/val fuit, ou que
la métrique ne regarde pas la bonne zone.

**Les étapes A et B sont faites, et elles confirment exactement cela.** Sur 14 études
exploitées (508 coupes d'entraînement, 186 de validation, partage par étude), `yolo11n`
affiné 40 époques atteint un mAP50 de **0,80** — le bootstrap fonctionne. Puis le sondage de
la section 5 du notebook, sur une étude du split **validation** dont la carotide interne
droite est interrompue sur 5,1 mm :

| Coupe | Côté du trou (`right`) | Côté opposé, sain |
|---|---|---|
| 289 — hors trou | rien | `CCA_left` (0,33) |
| 293 — **dans le trou** | **rien** | `ICA_left` (0,40) |
| 301 — **dans le trou** | **rien** | `ICA_left` (0,57) |
| 309 — **dans le trou** | **rien** | `ICA_left` (0,64) |
| 313 — hors trou | `ICA_right` (0,26) | `ICA_left` (0,41) |

Le détecteur est **muet dans le trou, et seulement là**. Il nomme sans difficulté la carotide
controlatérale sur les mêmes coupes — il n'est donc pas aveugle à ces images — et il retrouve
l'interne droite dès la sortie du trou, au même endroit que TotalSegmentator. **Il a hérité
de l'angle mort de son professeur, précisément et rien de plus.** C'est la démonstration
directe que le bootstrap ne franchira pas la bifurcation, et que l'étape C n'est pas
négociable.

**Ce que ce plan ne touche pas.** Ni `ml/app/main.py`, ni `ml/requirements.txt`, ni le
conteneur du worker. YOLO reste dans `ml/tools/` et dans les notebooks tant que l'étape D
n'a pas produit un gain mesuré. Le worker embarque trois paquets figés ; y ajouter torch et
ultralytics pour un modèle non validé ferait grossir l'image de plusieurs centaines de
mégaoctets sans contrepartie.

---

## 7. Ce qui peut faire abandonner

Quatre risques, tous identifiables avant l'étape C — donc avant la dépense réelle.

**La licence.** `ultralytics` est distribué sous **AGPL-3.0**. Le code de TotalSegmentator
est en Apache-2.0. L'AGPL comporte une clause réseau : un service qui l'utilise et qui est
exposé à des tiers doit pouvoir en fournir les sources. `ml/app` **est** un service. Tant
que YOLO reste dans `ml/tools/` et les notebooks — travaux internes, non exposés — la
question ne se pose pas. Elle se pose à l'étape D, et elle se tranche à ce moment-là :
licence commerciale Ultralytics, ou implémentation sous une autre licence. **Ce point doit
être arbitré avant l'étape D, pas après.**

**L'annotation ne converge pas.** Si deux annotateurs ne s'accordent pas sur où finit la
primitive et où commence l'interne, les étiquettes seront bruitées et le modèle apprendra
le bruit. Test à faire dès les 5 premiers cas : faire annoter le même cas par deux personnes
et comparer.

**Le détecteur 2D reste instable en z.** Une boîte qui apparaît et disparaît d'une coupe à
l'autre est inexploitable pour amorcer un suivi. Mesurable dès l'étape B, sans aucune
annotation supplémentaire : compter, sur une même étude, les coupes consécutives où la
détection change d'état.

**Un chemin plus court existe peut-être.** Réentraîner nnU-Net avec six classes — ce que
`annotation_kit.py` prépare déjà — utilise **les mêmes annotations corrigées** et rend
directement un masque mesurable, sans détecteur intermédiaire. Si l'étape C est faite, elle
sert aux deux voies. **Décider laquelle poursuivre après l'étape C, pas avant** : à ce
moment-là on disposera des annotations, et le choix se fera sur une mesure plutôt que sur
une préférence.

---

## 8. Ce que ce document n'affirme pas

- **Que YOLO résoudra la bifurcation.** Il en a la forme ; ce n'est pas démontré. La
  démonstration demande l'étape C, qui n'est pas faite.
- **Que le mAP de 0,80 dise quoi que ce soit de la justesse clinique.** Il est mesuré contre
  des étiquettes produites par TotalSegmentator, pas contre une vérité terrain : le détecteur
  est noté sur sa capacité à **imiter** le segmenteur. Un score élevé dit « le bootstrap
  fonctionne », jamais « la mesure est juste ». Le corpus ne contenant aucune annotation de
  référence, rien ne permet aujourd'hui de départager les deux. Aucun chiffre venant d'un
  autre corpus (COCO ou autre) n'est repris ici.
- **Que la version 11 soit le bon choix.** Elle est celle installée et testée dans le
  notebook. Le raisonnement de ce document tient pour tout détecteur d'instances ; la
  version se rediscute au moment de l'étape D, avec la licence.

---

## Régénérer les versions LaTeX et PDF

```bash
cd docs
pandoc reperage-yolo.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Repérer les vaisseaux carotidiens avec YOLO" \
  -V subtitle="ce que la détection apporte à la mesure de sténose, et ce qu'elle coûte" \
  -V author="DeepBridge 25/26" -V date="26 août 2026" \
  --syntax-highlighting=tango -o reperage-yolo.tex
xelatex reperage-yolo.tex && xelatex reperage-yolo.tex     # deux passes
```
