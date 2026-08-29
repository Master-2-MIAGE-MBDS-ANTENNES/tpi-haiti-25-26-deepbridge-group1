# Suivre le vaisseau, puis délimiter la lumière

**État au 22 août 2026.** Ce document déroule la méthode de **Tang & van Walsum**
(*Med Phys* 40(5), 2013 — PDF dans `docs/studies/`) appliquée à une série du corpus, étape par
étape et en images. Il rend compte de ce qui marche, de ce qui ne marche pas, et **de deux
erreurs commises en chemin** — parce qu'elles enseignent plus que le résultat.

Le principe inverse l'ordre habituel : **on ne segmente pas des voxels pour en déduire un
vaisseau, on suit un vaisseau pour en délimiter les voxels.** C'est ce qui permet de traverser
la bifurcation, là où TotalSegmentator s'abstient ([`bifurcation.md`](bifurcation.md)).

> Reproductible : [`ml/notebooks/06-contour-actif.ipynb`](../ml/notebooks/README.md), qui
> produit les figures. Implémentation : `ml/tools/centerline.py`.
> **Les figures sont des coupes patient** : `docs/images/` et ce PDF ne sont pas versionnés.

---

## 1. Les amorces — là où le réseau est fiable

Le papier demande trois points saisis par un opérateur : un dans la primitive, un dans
l'interne, un dans l'externe. Nous les **déduisons du masque TotalSegmentator**, en les prenant
loin de la bifurcation — en bas dans la primitive, en haut dans l'interne distale. C'est
précisément là où le réseau ne se trompe pas.

Sur l'étude `…20210118173900817_CT` : amorce proximale à z = -142,9 mm, amorce distale à
z = -7,3 mm, et **le trou du masque entre les deux**, de z = -67,3 à -62,5 mm. Le chemin
compte 453 points.

## 2. L'image de coût — et le piège du calcium

Le coût est l'inverse du produit de la **medialness** (distance au bord de la lumière, qui
favorise l'axe) et de la **similarité d'intensité** à la lumière.

Mais la medialness est maximale sur les **calcifications**, plus denses que la lumière : sans
précaution le chemin s'y colle. Le papier corrige par une **suppression des hyper-intensités**
(éq. 1) — ce qui dépasse l'intensité de lumière est replié vers le bas.

![Image brute, hyper-intensités supprimées, coût](images/contour-cout.png)

---

## 3. Première erreur : le chemin descendait la jugulaire

La version sans contrainte de proximité **quittait l'artère**. Mesuré :

| Contrôle | Sans corridor | Avec corridor |
|---|---|---|
| Distance médiane au masque carotidien | **10,5 mm** | **0,0 mm** |
| Points à plus de 5 mm du masque | 85 % | 4 % |
| **Points dans la jugulaire** (étiquetée par le modèle) | **47 %** | **0 %** |

La cause est mécanique : la jugulaire est opacifiée elle aussi, et **plus large**. Sa
medialness est donc plus forte que celle de l'artère, et elle coûte moins cher.

**Deux statistiques rassurantes masquaient le problème.** « 100 % du chemin dans la plage HU de
la lumière » — vrai, mais la jugulaire *est* de la lumière. Et « 11 % des points dans le masque
du réseau », que j'avais lu comme *le masque est trop étroit* quand il fallait lire *le chemin
n'est pas sur la bonne artère*. Une statistique peut être exacte et trompeuse ; seule la
distance au masque carotidien tranchait.

**Le corridor** corrige : le coût croît avec la distance au masque carotidien du réseau. Le
chemin reste dans l'artère là où le réseau la voit, et garde la liberté de traverser là où il
ne la voit plus — ce qui est exactement le but. Les 4 % de points restés éloignés **sont** ceux
qui franchissent le trou.

![Le chemin traverse là où le masque s'interrompt](images/contour-chemin.png)

La **bifurcation** est localisée comme point de divergence des deux branches : z = -84,2 mm.
La branche externe compte 302 points — c'est celle qu'aucun modèle ne nomme.

---

## 4. L'a priori d'intensité local

C'est la nouveauté du papier. L'intensité de référence n'est pas une moyenne globale : pour
chaque voxel, on prend celle du **point de ligne centrale le plus proche** (éq. 4).

Mesuré le long du chemin : l'intensité de lumière varie de **236 à 459 HU**, soit **223 HU
d'amplitude**. Une référence globale unique sur-segmenterait à un bout et sous-segmenterait à
l'autre.

![Intensité de lumière le long du vaisseau](images/contour-intensite.png)

---

## 5. Seconde erreur : les signes des termes régionaux

Le contour actif géodésique met en jeu cinq forces (éq. 9) : courbure, advection vers la vallée
du gradient, terme régional avant-plan, terme régional arrière-plan, et terme spatial qui
repousse le voisinage du calcium.

**Pris à l'envers, les termes régionaux font déborder le contour dans tout ce qui est sombre**
— section médiane **204 mm²** au lieu de quelques dizaines. Les signes se déduisent de l'énergie de l'éq. (2) :
avec phi < 0 à l'intérieur, l'intérieur croît là où l'intensité ressemble à la lumière, et recule
là où elle n'y ressemble pas.

---

## 6. Le résultat

![Coupes du trou, avant et après](images/contour-coupes.png)

| Méthode | Masque continu ? | Section médiane |
|---|---|---|
| TotalSegmentator | **non** | 37,4 mm² |
| composante connexe | **non** | 24,1 mm² |
| **contour actif géodésique** | **OUI** | 16,6 mm² |

**La continuité est acquise.** C'est la propriété qu'aucune autre méthode n'atteignait, et
c'était tout l'objet de la démarche : la bifurcation n'est plus un trou.

![Section le long du vaisseau](images/contour-section.png)

---

## 7. Ce qui reste hors de portée : le réglage

L'étendue du contour dépend fortement de sigma_s :

| sigma_s | alpha | section médiane | NASCET |
|---|---|---|---|
| **90** | **1,0** | **16,6 mm²** | **53 %** |
| 50 | 1,0 | 12,5 mm² | 51 % |
| 35 | 1,0 | 9,5 mm² | 42 % |

Le comportement est monotone et interprétable. Mais l'ordre de grandeur a **changé du tout au
tout entre le chemin fautif et le chemin corrigé** — de 105 mm² à 16 mm² pour les mêmes
réglages. C'est le meilleur argument contre un réglage fait à l'œil : la même valeur de sigma_s
donnait un résultat « plausible » dans les deux cas.

**Choisir revient aujourd'hui à viser l'accord avec TotalSegmentator, dont nous avons établi
qu'il sous-segmente.** C'est circulaire.

Le papier optimise ces paramètres sur **cls2009** — 56 angioscanners avec segmentations de
référence. Sans référence, aucun réglage n'est justifiable. C'est la conclusion qui revient
partout dans ce projet : **il manque des annotations, et elles ne se calculent pas.**

---

## 8. Ce qui reste à implémenter

| Élément du papier | État |
|---|---|
| courbure principale minimale (au lieu de la courbure moyenne) | non fait — préserve mieux les structures tubulaires |
| enveloppe de sphères inscrites pour les branches latérales (VMTK) | non fait |
| raffinement itératif du chemin en reformat curviligne | non fait |
| réglage des paramètres sur données de référence | **impossible ici** — voir §7 |

---

## Régénérer les versions LaTeX et PDF

```bash
cd docs
pandoc contour-actif.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Suivre le vaisseau, puis délimiter la lumière" \
  -V author="DeepBridge 25/26" --syntax-highlighting=tango -o contour-actif.tex
xelatex contour-actif.tex && xelatex contour-actif.tex
```
