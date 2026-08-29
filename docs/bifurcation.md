# Pourquoi la bifurcation carotidienne n'apparaît pas dans les masques TotalSegmentator

**État au 22 août 2026.** Ce document répond à une question précise : *pourquoi ne voit-on
pas, dans les masques, l'endroit où la carotide primitive se divise ?*

La réponse tient en une phrase, et elle est vérifiée : **le modèle n'y met aucune étiquette.**
Pas une mauvaise étiquette — aucune. Ce n'est pas une défaillance ponctuelle, c'est la
conséquence de cinq choix de conception, tous mesurables.

> Reproductible : [`ml/notebooks/02-segmentation-et-mesure.ipynb`](../ml/notebooks/README.md)
> §4.1 et [`04-continuite-du-masque.ipynb`](../ml/notebooks/README.md).
> **Les figures sont des coupes patient** : `docs/images/` et ce PDF ne sont pas versionnés.

---

## 1. Ce qui manque, exactement

La bifurcation est l'endroit où la **primitive** (CCA) se divise en **interne** (ICA, qui
monte au cerveau) et **externe** (ECA, qui irrigue la face). Juste avant la division se trouve
le **bulbe**, un renflement naturel.

C'est précisément la zone que le NASCET mesure. Et c'est celle qui manque.

![Projection coronale par tâche](images/bifurcation-coronale.png)

Sur cette vue d'ensemble, le masque de la primitive (cyan) et celui de l'interne (orange) ne
se rejoignent pas. Mesuré sur **54 côtés** :

| Constat | Chiffre |
|---|---|
| Côtés présentant un **trou** à la jonction | **37 / 54** — de 1 à 92 coupes (0,3 à 28 mm) |
| Côtés où les deux masques se recouvrent | 17 / 54 |
| Côtés au masque **entièrement vide** | 6 / 60 |

---

## 2. La preuve : à la coupe du trou, rien n'est étiqueté

Étude `…20210118173900817_CT`, côté droit, coupe située au **milieu** du trou (z = −65,0 mm).
On y cherche tous les vaisseaux opacifiés de calibre plausible (5 à 120 mm², 150–600 HU) à
moins de 20 mm du dernier point carotidien connu, et on demande au modèle ce qu'il en dit :

| Section | Distance au dernier point carotidien | Étiquette du modèle |
|---|---|---|
| 16,1 mm² | **1,4 mm** | **aucune (fond)** |
| 8,7 mm² | 9,0 mm | aucune (fond) |
| 22,5 mm² | 9,0 mm | aucune (fond) |
| 40,9 mm² | 17,7 mm | aucune (fond) |
| 5,6 mm² | 18,1 mm | aucune (fond) |
| 5,9 mm² | 19,5 mm | jugulaire interne droite |

**Cinq vaisseaux opacifiés, cinq fois « fond ».** Le plus proche est à 1,4 mm du dernier point
segmenté, avec une section de 16,1 mm² : c'est la carotide elle-même, qui continue. Le modèle
la voit dans l'image et ne lui donne pas de nom.

![Coupes autour du trou](images/bifurcation-coupes.png)

En cyan, ce que le modèle étiquette : un contour minuscule avant le trou, plus rien pendant,
un contour qui réapparaît après. En rouge pointillé, les vaisseaux opacifiés sans étiquette.
Au milieu du trou, **deux vaisseaux ronds bien contrastés** — l'interne et l'externe après la
division — et pas la moindre étiquette sur l'un ou l'autre.

---

## 3. Les cinq causes

### a) Il n'existe aucune classe pour la carotide externe

La tâche `headneck_bones_vessels` produit douze classes :

```
larynx_air, thyroid_cartilage, hyoid, cricoid_cartilage,
zygomatic_arch_{right,left}, styloid_process_{right,left},
internal_carotid_artery_{right,left}, internal_jugular_vein_{right,left}
```

**Pas d'`external_carotid_artery`.** Au-dessus de la division, le modèle doit donc désigner
laquelle des deux branches est l'interne, alors qu'on ne lui a **jamais montré l'autre**. Face
à deux objets semblables dont un seul a un nom, s'abstenir est le comportement le plus
prévisible — et c'est ce qu'il fait.

### b) Deux tâches distinctes, à deux résolutions, entraînées séparément

| | primitive | interne |
|---|---|---|
| tâche | `total` | `headneck_bones_vessels` |
| ré-échantillonnage | **1,5 mm** | **0,75 mm** |
| modèle | `3d_fullres` | `3d_fullres_high` |

Deux réseaux entraînés indépendamment, sur deux grilles différentes. **Rien dans leur
conception ne garantit que leurs masques se rencontrent** — et la jonction tombe exactement à
la bifurcation.

### c) Le bulbe n'a de classe nulle part

Ni dans `total`, ni dans `headneck_bones_vessels`. Or c'est le renflement qui précède la
division : la zone la plus large, celle qui sert de référence à l'ECST, et le repère
anatomique qui permettrait de raccorder les deux masques.

### d) La connexité ne pèse rien dans la fonction de perte

Les réseaux optimisent un **Dice**, un recouvrement de voxels. Un trou de 2 mm sur 15 cm
d'artère coûte quelques dixièmes de Dice : rien ne pousse le modèle à préserver la continuité.
Un masque en trois morceaux et un masque continu peuvent avoir le même score.

### e) Le modèle sous-segmente la lumière

Mesuré sur une étude : les coupes délimitées par un seuil HU font **58,9 mm²** de section
médiane, contre **17,4 mm²** pour leurs voisines immédiates segmentées par le réseau — un
facteur **3,4**. Le contour du modèle est *à l'intérieur* du disque opacifié. À la
bifurcation, où le vaisseau est déjà le plus fin, cette sous-estimation suffit à faire
disparaître le masque.

---

## 4. Ce que cela coûte

Ce n'est pas une zone quelconque. **C'est la seule qui compte pour la mesure :**

- le **bulbe** est la référence de l'ECST ;
- la **sténose** siège dans les deux premiers centimètres de l'interne, juste après la
  division ;
- le **NASCET** compare le point le plus serré au diamètre de l'interne distale.

Un pipeline qui perd la bifurcation ne perd pas un détail anatomique : il perd son objet.
Concrètement, la chaîne y lit un diamètre de 0,60 mm — la largeur d'un bord de masque — et en
déduirait une sténose « sévère » qui n'existe pas. Le garde-fou du plancher de résolution
rattrape le cas et **déclare la mesure non recevable**, ce qui explique la proportion élevée de
refus.

---

## 5. La méthode qui traite la cause : suivre la ligne centrale

La littérature converge vers une approche qui inverse l'ordre des opérations : **on ne
segmente pas des voxels pour en déduire un vaisseau, on suit un vaisseau pour en délimiter
les voxels.** La référence est Tang & van Walsum, *Med Phys* 40(5), 2013 — « Lumen
segmentation and stenosis quantification of atherosclerotic carotid arteries in CTA utilizing
a centerline intensity prior » (PDF dans `docs/studies/`).

Trois étapes, à partir de trois amorces (primitive, interne, externe) :

1. **Lignes centrales de l'interne ET de l'externe**, par chemin de coût minimal. Le coût est
   l'inverse du produit d'une *medialness* et d'une similarité d'intensité à la lumière —
   précédé d'une **suppression des hyper-intensités** (éq. 1) sans laquelle le chemin est
   attiré par le calcium.
2. **Délimitation par contour actif géodésique** (éq. 8-9), guidé par le gradient, l'intensité
   régionale, et surtout un **a priori d'intensité local** pris au point de ligne centrale le
   plus proche (éq. 3-4) — ce qui absorbe la non-uniformité du produit de contraste. Le
   calcium **et son voisinage** sont explicitement exclus (éq. 5-6).
3. **Suppression des branches latérales** par contrainte de forme sur l'enveloppe des sphères
   inscrites maximales (via VMTK).

Résultats publiés sur le jeu **cls2009** : Dice **90,2 %**, distance de surface 0,34 mm, et
une erreur moyenne de **15,7 %** sur la sténose en diamètre. Ce dernier chiffre calibre les
attentes : une méthode dédiée, publiée, se trompe en moyenne de 16 points.

### Pourquoi elle répond à nos cinq causes

| Cause mesurée | Ce que la ligne centrale y oppose |
|---|---|
| aucune classe pour l'externe | on **suit** la branche externe, on ne demande à personne de la nommer |
| deux tâches, deux résolutions | **un seul critère** de lumière sur toute la longueur |
| le bulbe sans classe | le bulbe est un endroit le long du chemin |
| la connexité absente du Dice | un chemin est **continu par construction** |
| la sous-segmentation | c'est le contour actif qui délimite, plus le réseau |

### Peut-on réutiliser le modèle de l'étude ?

**Non — il n'y a pas de modèle.** C'est un algorithme semi-automatique de 2013, pas un réseau
entraîné : rien à télécharger. Aucune implémentation publique n'a été trouvée. En revanche :

- **la méthode est décrite au complet**, équations comprises — elle est réimplémentable, et
  c'est ce qui a été fait (voir plus bas) ;
- **VMTK**, qu'elle utilise pour l'enveloppe des sphères inscrites, est libre ;
- **le jeu de validation cls2009** existe : **56 angioscanners multi-centres avec segmentation
  de lumière et gradation de sténose de référence**. C'est exactement ce qui nous manque —
  aucune référence dans le corpus CHU. Le site `cls2009.bigr.nl` ne répond plus (certificat
  invalide) : **à demander à l'équipe BIGR de Rotterdam**. Ce serait le seul moyen d'évaluer
  notre chaîne autrement qu'à l'œil.

### Premier jet : ce qui marche, ce qui ne marche pas

`ml/tools/centerline.py` implémente les étapes 1 et 3 du papier, avec la suppression des
hyper-intensités, l'a priori d'intensité local et l'exclusion du calcium. Les amorces ne sont
pas saisies par un opérateur : elles sont **déduites du masque TotalSegmentator**, loin de la
bifurcation — là où le réseau est fiable.

**Ce qui marche, mesuré sur l'étude `…173900817_CT` :**

| Constat | Chiffre |
|---|---|
| Points du chemin situés dans la plage HU de la lumière | **100 %** (HU médian 291) |
| Points du chemin tombant dans le masque TotalSegmentator | **11 %** — le réseau est trop étroit, le chemin passe par l'axe réel |
| **Bifurcation localisée**, comme point de divergence des deux chemins | côté droit **z = −63,8 mm**, côté gauche **z = −89,2 mm** |
| Branche externe | **trouvée des deux côtés** — celle qu'aucun modèle ne nomme |

Le point le plus parlant : la bifurcation détectée à la coupe 305 tombe **à l'intérieur du
trou** du masque (coupes 297–312). La méthode trouve précisément l'endroit où le réseau
s'abstient.

### La délimitation : contour actif géodésique (éq. 8-9)

Une première version délimitait par simple composante connexe du seuil. Elle **fuyait vers la
jugulaire** et rejetait 205 points sur 531 — un échec attendu, puisque c'est exactement ce que
le contour actif du papier sert à éviter.

Le contour actif géodésique est désormais implémenté, avec ses cinq forces : courbure,
advection vers la vallée du gradient, terme régional avant-plan, terme régional arrière-plan,
et terme spatial excluant le voisinage du calcium. L'a priori d'intensité est **local** —
`I_m(x)` est pris au point de ligne centrale le plus proche (éq. 4), calculé par transformée
de distance à indices.

**Un piège de signe, qui vaut d'être noté.** Les termes régionaux pris à l'envers font
déborder le contour dans tout ce qui est sombre : section médiane **204 mm²** au lieu de 37.
Les signes se déduisent de l'énergie de l'éq. (2) — avec φ < 0 à l'intérieur, l'intérieur doit
croître là où `s(x)` est grand et reculer là où il est petit.

**Résultat, côté droit de l'étude `…173900817_CT` :**

| Méthode | Masque continu ? | Section médiane | NASCET |
|---|---|---|---|
| TotalSegmentator | **non** | 37,4 mm² | 43 % |
| composante connexe | **non** | 109,3 mm² | 17 % |
| **contour actif géodésique** | **OUI** | 53,2 mm² | 34 % |

**La continuité est acquise** — c'est la propriété qu'aucune autre méthode n'atteignait, et
c'était tout l'objet de la démarche. La bifurcation n'est plus un trou.

### Mais les paramètres ne peuvent pas être réglés ici

Le contour reste plus large que celui du réseau, et son étendue dépend fortement de σ_s :

| σ_s | α | section médiane | NASCET |
|---|---|---|---|
| 90 | 1,0 | 105,7 mm² | −5 % |
| 50 | 1,0 | 83,2 mm² | 16 % |
| 35 | 1,0 | 66,5 mm² | 27 % |
| **35** | **2,0** | **53,2 mm²** | **34 %** |

Le comportement est monotone et interprétable — resserrer la similarité d'intensité resserre
le contour. Mais **choisir la valeur revient aujourd'hui à viser l'accord avec
TotalSegmentator, dont on a établi qu'il sous-segmente.** C'est circulaire.

Le papier, lui, optimise ces paramètres sur **cls2009**, qui fournit des segmentations de
référence. **C'est la pièce manquante, et elle ne s'obtient pas par le calcul** : il faut soit
le jeu cls2009, soit des contourages faits à la main sur notre corpus
([`annotation-3d.md`](annotation-3d.md)).

**Conclusion d'étape :** le suivi est acquis, la continuité est acquise, **le réglage ne l'est
pas** — et il ne le sera pas sans référence.

Restent également à implémenter : la courbure principale minimale (au lieu de la courbure
moyenne), l'enveloppe de sphères inscrites pour les branches latérales, et le raffinement
itératif du chemin en reformat curviligne.

## 6. Ce que ce document établit — et ce qu'il n'établit pas

**Établi :**

- À la bifurcation, le modèle **n'étiquette rien** : cinq vaisseaux opacifiés, tous rendus au
  fond, dont un à 1,4 mm du dernier point segmenté.
- La cause principale est **l'absence de classe pour la carotide externe**, aggravée par
  l'emploi de deux tâches distinctes à deux résolutions.
- Le trou touche **37 côtés sur 54**, et c'est exactement la zone de mesure.

**Non établi :**

- **Qu'une classe `ECA` suffirait.** C'est l'hypothèse la plus probable, elle n'est pas
  démontrée : il faudra l'annoter puis réentraîner pour le savoir.
- **Que le seuil HU délimite la vraie lumière.** Il donne des contours plus larges que le
  modèle ; lequel est juste demande un contourage de référence, qui n'existe pas dans ce
  corpus.

---

## Régénérer les versions LaTeX et PDF

```bash
cd docs
pandoc bifurcation.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Pourquoi la bifurcation carotidienne n'apparaît pas dans les masques" \
  -V author="DeepBridge 25/26" --syntax-highlighting=tango -o bifurcation.tex
xelatex bifurcation.tex && xelatex bifurcation.tex
```
