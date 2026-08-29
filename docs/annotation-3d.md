# Produire des annotations 3D pour entraîner le modèle

**État au 21 août 2026.** Ce document décrit comment fabriquer les étiquettes qui manquent,
comment entraîner dessus, et répond à une question posée directement : **peut-on faire cette
annotation dans le frontend, avec cornerstone et SAM ?**

---

## 1. Pourquoi il faut en créer

Le corpus n'en contient aucune. Ce n'est pas une supposition : `audit_annotations.py` a ouvert
les **150 `.cab`** et lu la classe SOP de **chacun des 138 008 fichiers** — RT Structure Set,
Segmentation, Presentation States, Structured Reports compris. **Zéro.**

Tout entraînement supervisé est donc bloqué en amont. La voie la moins coûteuse est de partir
des masques TotalSegmentator et de les **corriger** : 10 à 15 min par cas, contre 30 à 60 pour
un contourage *ex nihilo*.

---

## 2. Combien de cas, et lesquels

**25 à 30 cas d'entraînement, plus 5 cas de test jamais vus.** Ce n'est pas un chiffre de
confort : nnU-Net produit des résultats utilisables à partir d'une vingtaine de volumes bien
annotés, et en dessous la validation croisée ne veut plus rien dire.

**L'échantillon doit être stratifié.** Prendre les 25 premiers cas mesurables entraînerait le
modèle sur ce qu'il sait déjà faire. `annotation_kit.py` équilibre donc :

| Axe | Pourquoi |
|---|---|
| mesurables **et** refusés | les refus sont précisément les cas que le modèle rate |
| avec **et** sans complication | pour ne pas corréler l'annotation à l'issue clinique |
| dates d'acquisition variées | 2010–2017, plusieurs générations de scanners |

Les **5 cas de test se réservent avant d'annoter**, pas après. Un cas vu pendant la mise au
point n'est plus un cas de test.

```bash
ml/tools/.venv/bin/python ml/tools/annotation_kit.py export --n 25
```

---

## 3. Quoi annoter — six classes, pas deux

| Étiquette | Valeur | Étiquette | Valeur |
|---|---|---|---|
| `CCA_right` | 1 | `CCA_left` | 4 |
| `ICA_right` | 2 | `ICA_left` | 5 |
| `ECA_right` | 3 | `ECA_left` | 6 |

**La carotide externe doit être annotée**, alors qu'on ne la mesure pas. C'est le point le
plus important de ce protocole : l'absence de classe ECA dans `headneck_bones_vessels` est
exactement ce qui fait décrocher le modèle de base à la bifurcation — il doit désigner
laquelle des deux branches est l'interne, sans qu'on lui ait jamais montré l'autre. Si nos
étiquettes ne la nomment pas non plus, le modèle réentraîné héritera du même défaut.

**Ce qu'on annote :** la **lumière opacifiée**, pas la paroi, pas la plaque calcifiée.
**Jusqu'où :** de la base du cou jusqu'au sommet du volume recadré, sans s'arrêter au niveau
de la bifurcation.

---

## 4. Comment, dans 3D Slicer

L'outil est tranché : **3D Slicer** (ou ITK-SNAP), pas un éditeur maison — reconstruire un
pinceau 3D dans un navigateur coûte des semaines pour un résultat inférieur.

1. Charger `imagesTr/carotide_XXX_0000.nii.gz`, puis `labelsTr/carotide_XXX.nii.gz` **comme
   segmentation** (et non comme volume).
2. Fenêtrage **−160 / 240 HU** — jamais une égalisation automatique : les HU sont une échelle
   absolue, c'est le signal principal d'un angioscanner injecté.
3. Dans *Segment Editor*, l'ordre qui va le plus vite :
   - **Threshold** 150–600 HU pour dégrossir la lumière ;
   - **Islands → Keep largest island** par segment ;
   - **Grow from seeds** pour séparer interne et externe au-dessus de la bifurcation ;
   - **Scissors / Paint** pour finir, en priorité **à la bifurcation et au bulbe** — la zone
     que le modèle de base couvre le moins bien.
4. Enregistrer **au même nom**, au même endroit, en `.nii.gz`.

---

## 5. Quand une annotation est-elle terminée ?

Cinq critères, tous vérifiables — `annotation_kit.py check` les contrôle automatiquement :

- [ ] **Une seule composante connexe par classe.** Une carotide ne s'interrompt pas ; une
      étiquette en trois morceaux est fausse par construction.
- [ ] **Les six classes attendues sont présentes** — y compris `ECA`, absente des
      pseudo-étiquettes de départ.
- [ ] **Aucune fuite dans la jugulaire**, opacifiée elle aussi sur ces acquisitions.
- [ ] **Continuité de la CCA à l'ICA distale**, en passant par le bulbe.
- [ ] **Relecture d'un échantillon par un second annotateur** — au moins 5 cas sur 25.

Sur les pseudo-étiquettes brutes, le contrôle rend par exemple :

```
carotide_001  ['CCA_right','ICA_right','CCA_left','ICA_left']
              CCA_right en 3 morceaux ; CCA_left en 2 morceaux
```

Trois défauts d'un coup : deux classes fragmentées, et `ECA` absente. **C'est le travail à
faire**, et c'est mesurable.

---

## 6. Entraîner

L'arborescence produite est celle de **nnU-Net v2** (version installée : 2.8.1) :

```
Dataset001_Carotide/
    imagesTr/carotide_001_0000.nii.gz     # le suffixe _0000 est la modalité, obligatoire
    labelsTr/carotide_001.nii.gz
    dataset.json                          # channel_names, labels, numTraining, file_ending
    PROVENANCE.csv                        # étude d'origine, modèle, date — non standard, utile
```

```bash
export nnUNet_raw=$DEEPBRIDGE_DATA_ROOT/annotations
export nnUNet_preprocessed=$DEEPBRIDGE_DATA_ROOT/nnunet_preprocessed
export nnUNet_results=$DEEPBRIDGE_DATA_ROOT/models/nnunet

nnUNetv2_plan_and_preprocess -d 1 --verify_dataset_integrity
nnUNetv2_train 1 3d_fullres 0        # puis les plis 1 à 4
```

**`--verify_dataset_integrity` n'est pas optionnel** : il attrape les géométries incohérentes
entre image et étiquette, l'erreur la plus fréquente et la plus silencieuse.

> **Un GPU est nécessaire.** L'entraînement ne se fait pas sur le poste de développement
> (risque R-4 du plan). L'inférence, elle, tourne sur CPU ou MPS.

**Ajouter une perte sensible à la topologie.** C'est la continuité qui manque, et elle
s'apprend : la littérature 2025 montre qu'une *skeleton-recall loss* améliore la continuité de
la lumière dans les vaisseaux sténosés — avec la réserve qu'elle « crée occasionnellement de
fausses connexions ». Le clDice joue le même rôle. Cela demande un `nnUNetTrainer` dérivé.

---

## 7. Évaluer

Sur les **5 cas réservés**, jamais vus :

| Métrique | Ce qu'elle dit |
|---|---|
| **Dice** par classe | le recouvrement — insuffisant seul, il ignore la connexité |
| **clDice** | le recouvrement des lignes centrales — sensible aux ruptures |
| **Nombre de composantes connexes** par classe | doit valoir **1**. C'est la métrique qui compte pour nous |
| Longueur cumulée des trous | comparable au **37 côtés sur 54** du modèle de base |

Et une comparaison obligatoire : **modèle de base contre modèle réentraîné, sur les mêmes
cas**. Sans elle, on ne saura pas si l'annotation a servi à quelque chose.

> **Ce que cela n'établira pas.** Un Dice contre des masques **corrigés à la main** n'est pas
> un Dice contre une vérité terrain. La distinction doit figurer dans le rapport : nous
> mesurerons un accord avec notre propre correction, pas une exactitude clinique.

---

## 8. Peut-on faire cette annotation dans le frontend, avec cornerstone et SAM ?

**Oui pour corriger, non pour produire les étiquettes d'entraînement.** La distinction est
technique, pas dogmatique.

### Ce qui existe déjà

Il ne s'agit pas de tout construire : **OHIF 3.10** — la visionneuse bâtie sur cornerstone3D —
intègre déjà **SAM pour étendre une segmentation existante à la coupe suivante ou
précédente**, ainsi qu'un utilitaire d'**interpolation de labelmap** qui remplit les coupes
sautées. C'est précisément la propagation en z dont nous aurions besoin. SAM 2 s'exécute par
ailleurs dans un navigateur via `onnxruntime-web` et WebGPU.

### Ce que cela coûte

| Point | Réalité |
|---|---|
| Notre frontend | Next.js **sans aucune brique d'imagerie** : il faudrait soit embarquer cornerstone3D, soit adopter OHIF — un choix d'architecture, pas une dépendance de plus |
| Le modèle | SAM est entraîné sur des **images naturelles** ; une carotide fait 3 à 8 mm, c'est un très petit objet. MedSAM / SAM-Med3D sont les adaptations médicales, et elles ne sont pas dans OHIF |
| Le calcul | encodeur SAM en ONNX dans le navigateur : lourd, WebGPU souhaitable |
| La cohérence | SAM travaille **coupe par coupe** ; une étiquette d'entraînement doit être **cohérente en 3D**. 500 invites successives produiront des contours irréguliers d'une coupe à l'autre |

### La ligne de partage

- **Produire les 25 étiquettes d'entraînement → 3D Slicer.** Un seuil HU appliqué en 3D est
  homogène par construction ; c'est exactement ce que SAM ne garantit pas.
- **Corriger une segmentation au fil de l'eau, devant un patient → cornerstone + SAM.** Le
  médecin clique sur deux coupes, la propagation fait le reste. C'est l'étape 3 de la
  [feuille de route](feuille-de-route.md), et c'est là que ça vaut son coût.

En clair : **SAM sert la correction, Slicer sert l'apprentissage.** Vouloir que SAM fasse les
deux ferait perdre sur les deux tableaux.

---

## 9. Ce qui reste vrai quoi qu'il arrive

- **nnU-Net n'est pas une alternative à TotalSegmentator : c'en est le moteur.** Les modèles
  de TotalSegmentator *sont* des nnU-Net v2. « Passer à nnU-Net » veut dire entraîner nos
  propres poids — donc annoter d'abord.
- **Sans les 5 cas réservés, il n'y a pas d'évaluation**, seulement une impression.
- **Une annotation corrigée n'est pas une vérité terrain**, et le rapport doit le dire.

---

## Sources

- OHIF v3.10 — extension d'une segmentation par SAM et interpolation de labelmap :
  <https://ohif.org/release-notes/3p10/>
- Segmentations dans cornerstone3D : <https://www.cornerstonejs.org/docs/concepts/cornerstone-tools/segmentation/>
- SAM 2 dans le navigateur (onnxruntime-web, WebGPU) :
  <https://medium.com/@geronimo7/in-browser-image-segmentation-with-segment-anything-model-2-c72680170d92>
- *skeleton-recall loss* et continuité de la lumière carotidienne (JACC, 2025) :
  <https://www.jacc.org/doi/10.1016/S0735-1097(25)02574-4>

## Régénérer les versions LaTeX et PDF

```bash
cd docs
pandoc annotation-3d.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Produire des annotations 3D pour entraîner le modèle" \
  -V author="DeepBridge 25/26" --syntax-highlighting=tango -o annotation-3d.tex
xelatex annotation-3d.tex && xelatex annotation-3d.tex
```
