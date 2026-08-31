# Rétablir la continuité du masque carotidien

**État au 21 août 2026.** Ce document décrit **comment nous procédons** pour corriger les
interruptions du masque carotidien, et montre **un processus complet sur un cas réel**.

Le point de départ est une évidence anatomique : **une carotide ne s'interrompt pas**. Un
masque troué n'est donc pas incertain, il est **faux**. Reste à savoir quoi faire — et
surtout ce qu'il ne faut *pas* faire.

> Tout ce qui suit est reproductible :
> [`ml/notebooks/04-continuite-du-masque.ipynb`](../ml/notebooks/README.md), qui produit les
> figures de ce document. La logique vit dans
> [`ml/tools/vessel_repair.py`](../ml/tools/README.md).
>
> **Les figures sont des coupes scanner de patients**, recadrées sur le cou et sans aucun
> identifiant incrusté — ni nom, ni date, ni établissement. Celles que ce document cite sont
> versionnées, pour qu'il reste lisible sur GitHub. `docs/images/` demeure ignoré par git :
> les rendus que le notebook produit en passant ne sont pas ramassés d'office, et le PDF qui
> les embarque n'est pas versionné non plus. Toutes se régénèrent en exécutant le notebook.

---

## 1. D'où viennent les trous

Trois causes, toutes mesurées sur le corpus. Aucune n'est un bug au sens strict.

| Cause | Constat |
|---|---|
| **La connexité ne pèse rien dans la fonction de perte** | les réseaux optimisent un Dice, un recouvrement de voxels ; un trou de 2 mm sur 15 cm d'artère coûte quelques dixièmes de Dice |
| **Deux modèles séparés** | la primitive vient de la tâche `total` (1,5 mm), l'interne de `headneck_bones_vessels` (0,75 mm) — rien ne garantit qu'elles se rejoignent. **37 côtés sur 54** présentent un trou à la jonction |
| **Aucune classe pour la carotide externe** | au-dessus de la bifurcation, le modèle doit désigner laquelle des deux branches est l'interne ; il s'abstient |

Et un constat qui rend la correction légitime : **le signal est là.** Au milieu d'un trou, le
HU maximal local mesuré atteint **458 à 690** — la lumière est parfaitement opacifiée. C'est
l'étiquette qui manque, pas l'image. On relira donc l'image ; on n'inventera pas une forme.

![Masque brut, l'interruption est visible](images/continuite-masque-brut.png)

---

## 2. La procédure, trou par trou

Quatre étapes — dont **deux sont des refus**. C'est ce qui distingue une correction d'une
fabrication.

| Étape | Décision |
|---|---|
| 1. Mesurer la longueur du trou | **refus** au-delà de **15 mm** : plus rien ne garantit qu'il s'agisse du même vaisseau |
| 2. Comparer les barycentres avant / après | **refus** si l'écart latéral dépasse **4 mm** — signature d'un changement de branche |
| 3. Amorcer et croître, coupe par coupe | on garde la composante connexe de la plage HU de la lumière (150–600 HU) contenant l'amorce interpolée, avec un contrôle de section (< 150 mm²) |
| 4. Écrire, ou rien | **tout-ou-rien** par trou : si une seule coupe échoue, le trou reste ouvert — pas de vaisseau à moitié reconstitué |

L'étape 2 est la plus importante. Des sauts de **7 à 27 mm** ont été mesurés entre les deux
côtés d'un trou : à cette distance, reboucher relierait l'interne à l'externe et fabriquerait
une artère qui n'existe pas.

---

## 3. Un processus complet, sur un cas réel

Étude `…20210119140009230_CT`, 279 coupes retenues, cou de −150 à +23 mm. Trois trous, trois
décisions différentes :

| Côté | Longueur | Écart latéral | Décision |
|---|---|---|---|
| droite | 1,2 mm | **26,8 mm** | **refusé** — changement de branche |
| droite | 6,9 mm | 0,8 mm | **réparé** — 11 coupes comblées |
| gauche | 7,5 mm | **6,0 mm** | **refusé** — changement de branche |

Un trou court peut être refusé (1,2 mm mais 26,8 mm d'écart) et un trou plus long accepté
(6,9 mm avec 0,8 mm d'écart) : **c'est l'alignement qui décide, pas la longueur seule.**

![Avant et après réparation](images/continuite-avant-apres.png)

### Les coupes comblées, vues de près

C'est ici que se joue la légitimité de la méthode.

![Coupes comblées](images/continuite-coupes-comblees.png)

Le vaisseau **est** dans l'image, avec un contraste franc (HU max 566 à 1295 selon la coupe).
En cyan, ce que le modèle avait segmenté ; en rouge, ce que la réparation a comblé.

---

## 4. Le piège que cette figure révèle

Regardez les contours : le **cyan** du modèle est nettement plus petit que le disque clair de
la lumière, que le **rouge** épouse. Mesuré sur ce cas :

| | Section médiane |
|---|---|
| coupes segmentées par le modèle | 27,0 mm² |
| coupes comblées (critère HU) | **58,9 mm²** |
| voisines immédiates du trou (modèle) | 17,4 mm² |

**Les coupes comblées sont 3,4× plus larges que leurs voisines segmentées par le modèle** — à
anatomie pourtant quasi identique, puisqu'elles sont contiguës. Le masque du réseau
**sous-estime la lumière opacifiée**.

> **Conséquence : un profil de diamètre qui mélange coupes du modèle et coupes comblées n'est
> pas homogène.** Deux critères y cohabitent. Le minimum ne tombera jamais sur une coupe
> comblée — elle paraît large — donc la sténose sera cherchée ailleurs. C'est exactement ce
> qu'on observe : le NASCET passe de **23 % à 48 %** sans qu'aucune sténose nouvelle n'ait
> été vue.

![Profil de diamètre avant et après](images/continuite-profil.png)

**La réparation rétablit la topologie, pas la mesure.** Un masque continu est la condition
d'une ligne centrale, mais il ne suffit pas à mesurer. Pour mesurer, il faut **un seul critère
sur tout le vaisseau**.

---

## 5. Comment nous procédons — l'ordre des étapes

| # | Étape | Coût | Ce qu'elle apporte |
|---|---|---|---|
| **1** | **Réparation guidée par l'image** — fait, ce document | quelques jours | la continuité, sans annotation ni entraînement |
| **1 bis** | **Délimitation homogène de la lumière** sur tout le vaisseau, amorcée par le masque du modèle | quelques jours | un profil mesuré avec **un seul critère** — sans quoi la réparation fausse le NASCET (§4) |
| 2 | Intégration dans `feature_table.py`, colonne `masque_repare` | 1 jour | chaque mesure dit si elle repose sur un masque réparé |
| 3 | **Avis du médecin** par côté (juste / faux / non évaluable) | un formulaire | le chiffre qui manque : **à quelle fréquence on se trompe** |
| 4 | Correction manuelle dans 3D Slicer sur 20–30 cas | ~15 min/cas | les étiquettes qui n'existent nulle part dans le corpus |
| 5 | Réentraînement nnU-Net, perte **sensible à la topologie** (skeleton-recall, clDice) | GPU + semaines | la continuité **apprise**, plus rattrapée après coup |

> **nnU-Net n'est pas une alternative à TotalSegmentator : c'en est le moteur.** Les modèles
> de TotalSegmentator *sont* des nnU-Net v2 — trainers `nnUNetTrainerNoMirroring`,
> architecture `3d_fullres`. « Passer à nnU-Net » signifie entraîner nos propres poids, ce qui
> exige les étapes 3 et 4 d'abord. C'est le bout du chemin, pas un raccourci.

---

## 6. Ce que ce document établit — et ce qu'il n'établit pas

**Établi :**

- Les trous viennent d'un défaut de **métrique** et d'un montage à deux modèles, pas d'une
  absence de signal.
- La réparation guidée par l'image comble les interruptions bien alignées et **refuse** celles
  où les extrémités changent de branche.
- Elle **modifie le NASCET**, parfois du simple au double. D'où le marquage obligatoire de
  toute mesure prise sur un masque réparé.
- Le masque du modèle **sous-estime la lumière** : 3,4× d'écart de section avec le critère HU
  sur des coupes contiguës.

**Non établi :**

- **Que le résultat soit juste.** Le corpus ne contient aucun masque de référence : ni Dice,
  ni comparaison à un contourage. Une continuité rétablie n'est pas une segmentation validée.
- **Que les seuils soient les bons.** 15 mm et 4 mm sont motivés par l'anatomie et par les
  écarts observés, pas optimisés. À discuter avec le médecin en charge du projet.
- **Lequel des deux contours est le bon.** Le modèle sous-segmente-t-il, ou le seuil HU
  sur-segmente-t-il ? Trancher demande un contourage de référence — c'est l'étape 4.

---

## Régénérer ce document

```bash
# 1. les figures
ml/tools/.venv/bin/jupyter nbconvert --to notebook --execute --inplace \
  ml/notebooks/04-continuite-du-masque.ipynb
# puis exporter les figures des cellules 4, 8, 10 et 12 vers docs/images/

# 2. le PDF
cd docs
pandoc continuite-masque.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Rétablir la continuité du masque carotidien" \
  -V author="DeepBridge 25/26" --syntax-highlighting=tango -o continuite-masque.tex
xelatex continuite-masque.tex && xelatex continuite-masque.tex
```
