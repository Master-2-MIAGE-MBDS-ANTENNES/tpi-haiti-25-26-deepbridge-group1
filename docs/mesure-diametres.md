# Mesurer les diamètres : les fonctions, et leur algorithmique Python

**État au 9 septembre 2026.** Ce document décrit les fonctions qui transforment un **masque
de carotide** en **trois diamètres**, puis en **pourcentage NASCET** : ce qu'elles
calculent, *comment* elles le calculent en Python, ce que ce calcul coûte, et ce qu'il ne
sait pas faire. La section 8 rassemble les questions qu'un jury peut poser, avec la réponse
qu'on peut tenir devant lui.

Le principe tient en une phrase : **le diamètre d'une coupe est le double du rayon de la
plus grande sphère inscrite dans le masque en cette coupe**, ce rayon étant une distance
**en millimètres**, jamais en voxels.

> Tous les chiffres de ce document ont été remesurés le 9 septembre 2026 avec numpy 2.4.6
> et scipy 1.15.1, dans l'environnement `ml/tools/.venv`. Les scripts qui les produisent
> sont donnés en section 9 : aucune valeur citée ici n'est à croire sur parole.
>
> **Les figures sont calculées, pas dessinées.** Elles sortent de
> [`figures/diameter_measurement.py`](figures/diameter_measurement.py), qui appelle les
> vraies fonctions du dépôt sur un **vaisseau synthétique de diamètre connu** — aucune image
> de patient n'entre dans ce document. Une figure dessinée à la main pourrait décrire
> l'algorithme faux sans que personne ne le voie ; celle-ci se trompe en même temps que le
> code, ou pas du tout.

![Les trois diamètres à mesurer, et les fenêtres où `pick_diameters` les cherche. À gauche le
masque du fantôme, à droite le profil que `diameter_profile` en tire — la courbe pointillée est
le diamètre vrai du fantôme, que la mesure suit à moins d'un quart de millimètre.](images/mesure-segments.png)

---

## 1. La chaîne, et où vit chaque fonction

La mesure est volontairement **indépendante de la façon dont le masque a été produit**.
C'est ce qui permet de mesurer indifféremment un masque de TotalSegmentator, un masque
corrigé à la main dans le navigateur, ou un masque de secours obtenu par seuillage.

- **[`ml/imaging/carotid_measure.py`](../ml/imaging/carotid_measure.py)** — le cœur du
  sujet. `diameter_profile` rend le profil de diamètre coupe par coupe, en millimètres ;
  `pick_diameters` y choisit `D_sténose`, `D_distal` et `D_bulbe`. Le même fichier porte
  `proxy_lumen_mask` et `split_sides`, une segmentation **de secours** par seuillage HU qui
  n'est pas la production (section 4).
- **[`ml/domain/stenosis.py`](../ml/domain/stenosis.py)** — `nascet`, `ecst`, `severity`,
  `assess` : du diamètre au pourcentage, et la gradation. Ni numpy ni DICOM à ce niveau.
- **[`ml/measurement/ports.py`](../ml/measurement/ports.py)** — le contrat
  `DiameterMeasurer`, déclaré en `Protocol` : « savoir rendre trois diamètres pour une
  carotide », sans dire comment.
- **[`ml/measurement/totalseg_adapter.py`](../ml/measurement/totalseg_adapter.py)** —
  l'orchestration réelle, `measure_sides` : lecture de la série, bornage du cou,
  segmentation, puis mesure des deux côtés en une seule passe.
- **[`ml/measurement/stub.py`](../ml/measurement/stub.py)** — `StubMeasurer`, trois valeurs
  fixes pour les tests et la démonstration. Il annonce qu'il ne lit pas le DICOM.
- **[`ml/analysis_bundle/measurement.py`](../ml/analysis_bundle/measurement.py)** — publie
  le profil complet et les trois repères, et décide de l'`admissible` du résultat.
- **[`ml/imaging/seg_revision.py`](../ml/imaging/seg_revision.py)** — `measure_masks` et
  `measure_revision` : la remesure du masque **corrigé par le médecin**, avec les mêmes
  fonctions et la même règle d'admissibilité.

L'ordre d'appel d'une analyse complète, dans `TotalSegmentatorMeasurer.measure_sides` :

```
load_series        lit la série DICOM, trie les coupes par z (jamais par nom de fichier)
air_profile        profil d'air intra-corporel, échantillonné
find_neck          borne la région cervicale, ou refuse (valid=False)
crop_indices       les indices des coupes conservées -> `kept`
segment            TotalSegmentator, puis fusion des tâches -> seg.sides["right"/"left"]
diameter_profile   un profil de diamètre par côté                   <-- la mesure
pick_diameters     trois diamètres par côté, plus des avertissements <-- la mesure
assess             NASCET, ECST, gradation — ou un refus
```

Deux fonctions seulement font la mesure. Les autres lisent, recadrent, segmentent ou
mettent en forme. **C'est ce découpage qui rend la mesure testable sans scanner** : les
tests de `diameter_profile` n'ouvrent aucun DICOM, ils construisent des masques en numpy.

---

## 2. `diameter_profile` — la sphère inscrite, coupe par coupe

### 2.1 L'algorithme

```python
edt = ndimage.distance_transform_edt(side_mask[box], sampling=spacing)
for k in range(edt.shape[0]):
    if edt[k].any():
        out[box[0].start + k] = 2.0 * float(edt[k].max())
```

Trois décisions tiennent dans ces quatre lignes.

**La transformée de distance euclidienne (EDT).** `distance_transform_edt` rend, pour chaque
voxel du masque, la distance au voxel de fond le plus proche — c'est-à-dire **le rayon de la
plus grande sphère centrée sur ce voxel et entièrement contenue dans le masque**. Le maximum
sur une coupe est donc le rayon de la plus grande sphère inscrite qui passe par cette coupe.
L'algorithme de scipy est **exact** — sa documentation l'annonce ainsi, « Exact Euclidean
distance transform » — et séparable par dimension : une passe par axe, pas de comparaison de
paires de voxels. Ce n'est **ni** une approximation par masque de chanfrein, **ni** un
parcours en O(n²). Son coût suit le nombre de voxels traités, ce que les mesures de 2.2
confirment à l'échelle utile.

**`sampling=spacing`.** Sans cet argument, la distance serait comptée **en voxels**, et un
volume anisotrope — typiquement 0,45 × 0,45 mm en plan pour 0,75 mm entre deux coupes —
rendrait un nombre qui ne veut rien dire. C'est exactement l'erreur relevée chez les
promotions précédentes ([`methode-segmentation.md` §3.1](methode-segmentation.md)) : un
« diamètre » sans unité physique, donc un NASCET sans signification. Le tuple est passé dans
l'ordre des axes du volume, `(dz, dy, dx)`.

![`ndimage.distance_transform_edt` sur une section. Au centre, avec `sampling` : chaque voxel
porte sa distance au fond en millimètres, et le maximum donne le cercle inscrit. À droite, sans
`sampling` : le même calcul rend « 6 », un nombre de voxels — la forme qu'il désigne dans le
patient n'est pas un cercle, mais l'ellipse en pointillés.](images/mesure-edt.png)

**Le calcul est en 3D, pas coupe par coupe.** La sphère inscrite voit le vaisseau dans les
trois directions. Mesuré sur un cylindre de 6,00 mm incliné de 30° (section 9) :

| Méthode | Diamètre rendu | Écart |
|---|---|---|
| **sphère inscrite 3D** (retenue) | **5,91 mm** | −1,5 % |
| cercle inscrit 2D, coupe par coupe | 6,30 mm | +5,0 % |
| diamètre équivalent en aire de section | 6,44 mm | +7,3 % |

**Ce que l'obliquité casse exactement.** La section axiale d'un vaisseau oblique est une
**ellipse** : petit axe `D`, grand axe `D / cos 30° = 6,93 mm`. Une mesure **par l'aire de
section** en déduit un diamètre équivalent `sqrt(6,00 × 6,93) = 6,45 mm` — et c'est à un
centième près ce qui a été mesuré. C'est la méthode employée par G3 ; l'obliquité la fausse
de 7 %, par construction.

Le **cercle inscrit en 2D**, lui, ne tombe pas dans ce piège : le plus grand cercle inscrit
dans une ellipse a pour diamètre son **petit axe**, donc `D`. Son écart de +5 % ici n'est pas
dû à l'obliquité mais au même effet de discrétisation que celui décrit en 2.4. Les raisons de
préférer la 3D sont ailleurs, et il faut les dire telles quelles :

- elle ne suppose pas que **le plan axial soit une section pertinente** — ce qui est faux dans
  un coude et à la bifurcation, là précisément où se trouve la sténose ;
- la sphère est contrainte par **toute** la frontière, y compris par la coupe voisine : c'est
  pourquoi elle rend ici 5,91 mm quand le cercle rend 6,30 mm, et pourquoi son écart de
  discrétisation est plus petit ;
- le prix en est l'artefact de bord en z, que la règle de 2.3 traite en refusant ces coupes.

C'est la même contrainte par les coupes voisines qui explique pourquoi le signe du biais de
2.4 n'est pas garanti.

### 2.2 La boîte englobante : une optimisation qui ne change pas le résultat

`distance_transform_edt` rend un tableau **float64 de la taille de son entrée**. Sur une
série cervicale de 617 coupes en 512 × 512, cela fait `617 × 512 × 512 × 8 = 1,29 Go` —
pour une carotide qui occupe moins d'un centième du volume. C'est de quoi faire tuer le
conteneur du worker.

La transformée est donc calculée sur la **boîte englobante du masque, bordée d'une couche de
fond** :

```python
box = tuple(slice(max(int(i[0]) - 1, 0), int(i[-1]) + 2)
            for i in (np.nonzero(side_mask.any(axis=(1, 2)))[0],
                      np.nonzero(side_mask.any(axis=(0, 2)))[0],
                      np.nonzero(side_mask.any(axis=(0, 1)))[0]))
```

`any(axis=...)` réduit le volume sur deux axes à la fois et donne la projection du masque sur
le troisième ; `nonzero` en prend les bornes. Les trois `slice` forment un index que numpy
accepte directement.

**Pourquoi le résultat est identique, et pas seulement proche.** Soit `v` un voxel du masque
et `b` le voxel de fond le plus proche de `v` dans le volume entier. Si `b` est hors de la
boîte, le segment `[v, b]` sort de la boîte, donc il traverse la couche de bordure — qui est
entièrement du fond, par construction. Le voxel de la bordure ainsi rencontré est du fond et
est **plus proche de `v` que `b`**, ce qui contredit le choix de `b`. Donc `b` est dans la
boîte. Là où la boîte touche le bord du volume, il n'y a pas de bordure à ajouter : le volume
entier se comportait déjà ainsi.

![La boîte englobante et sa couche de fond. Tout segment qui sort de la boîte traverse cette
couche : le fond le plus proche de `v` s'y trouve donc déjà, et le recadrage ne peut pas changer
la distance calculée.](images/mesure-boite.png)

L'argument est géométrique, donc vérifiable — et il est **vérifié par un test** qui compare
au calcul naïf sur le volume complet, y compris dans le cas limite d'un masque collé au bord
(`test_matches_full_volume`, dans [`ml/tests/test_mesure.py`](../ml/tests/test_mesure.py)). Une optimisation
de mémoire n'a le droit d'exister que si elle ne change rien au résultat ; ici, on le prouve
et on le teste.

Mesuré sur un vaisseau synthétique dans un volume de 200 × 512 × 512 (section 9) :

| | Volume entier | Boîte englobante |
|---|---|---|
| Voxels traités | 52,4 M (100 %) | 0,28 M (0,54 %) |
| float64 alloué | 419 Mo | **2,3 Mo** |
| Temps | 11,44 s | **0,04 s** |

Soit un facteur **180 sur la mémoire** et **280 sur le temps**, pour un résultat au bit près
identique.

### 2.3 La règle des bords en z : refuser plutôt que corriger

La sphère inscrite est calculée en 3D ; près d'une extrémité du masque en z, son rayon est
limité par **le bord du masque**, pas par le vaisseau. C'est ce qui produisait un
« diamètre » de 0,60 mm sur une artère visiblement normale, juste au-dessus d'un trou de
jonction.

```python
presence = side_mask.any(axis=(1, 2))            # coupes où le masque existe
edges = _z_edges(presence)                        # début, fin, et bords de trou
rayon = max(int(round(edge_margin_mm / spacing[0])), 1)
suspect = ndimage.binary_dilation(edges, np.ones(2 * rayon + 1, dtype=bool))
out[suspect] = np.nan
```

![La règle des bords en z, sur un masque troué de quatre coupes. En pointillés rouges, la sphère
inscrite seule : elle plonge à 1,50 mm au bord du trou, sur une artère intacte. En bas, les trois
tableaux booléens qui décident des coupes rendues `NaN`.](images/mesure-bords-z.png)

L'astuce est de travailler sur un **tableau 1D de présence** : la dilatation morphologique
d'un vecteur booléen par un élément structurant de largeur `2·rayon + 1` élargit chaque bord
de `edge_margin_mm` de part et d'autre, en une ligne. Ces coupes sont déclarées **non
mesurables** (`NaN`), pas corrigées : on ne sait pas ce que vaut le diamètre là, et le dire
vaut mieux que l'inventer.

`NaN` n'est pas un détail de présentation. C'est ce qui fait que `pick_diameters` travaille
ensuite sur `np.where(~np.isnan(profile))` — un masque de validité qui voyage avec les
données, sans tableau parallèle à maintenir.

À noter pour la section 8 : `presence` est calculé sur le masque **non recadré**, donc la
boîte englobante de 2.2 n'a aucune influence sur la règle des bords. Les deux mécanismes sont
indépendants, et c'est pourquoi le test de 2.2 peut exclure les coupes `NaN` sans rien
affaiblir.

### 2.4 Ce que « diamètre » veut dire ici — et ce qu'il ne veut pas dire

L'EDT mesure une distance **entre centres de voxels** : la distance d'un voxel du masque au
**centre** du voxel de fond le plus proche, et non à la surface physique du vaisseau. Le
diamètre rendu porte donc un **biais de discrétisation de l'ordre d'un demi-voxel sur le
rayon**, dont le signe dépend de la façon dont la frontière tombe sur la grille. Deux cas
mesurés :

| Cas de test | Diamètre vrai | Rendu | Écart |
|---|---|---|---|
| Barreau de 5 voxels de large, spacing 0,5 mm | 2,50 mm | 3,00 mm | **+0,50 mm** |
| Cylindre oblique 30°, spacing 0,45 mm | 6,00 mm | 5,91 mm | **−0,09 mm** |
| Fantôme des figures — bulbe | 8,10 mm | 7,89 mm | −0,21 mm |
| Fantôme des figures — sténose | 2,65 mm | 2,55 mm | −0,10 mm |
| Fantôme des figures — distale | 5,20 mm | 5,07 mm | −0,13 mm |

Autrement dit : **l'écart est sous-voxel, mais son signe n'est pas garanti.** On ne le
corrige pas, parce qu'une correction qui suppose une frontière lisse se tromperait sur un
masque corrigé à la main, dont la frontière est franchement anguleuse.

Reste à savoir ce que cela coûte au NASCET. `NASCET = (1 − D_sténose / D_distal) × 100`
n'est pas linéaire : une erreur **commune** aux deux diamètres ne s'annule pas. Sur un cas
typique `D_sténose = 2,0` et `D_distal = 5,0` mm, soit 60 % :

| Perturbation | NASCET | Écart |
|---|---|---|
| aucune | 60 % | — |
| +0,45 mm sur **les deux** diamètres | 55 % | −5 points |
| −0,45 mm sur **les deux** diamètres | 66 % | +6 points |
| +0,45 mm sur `D_sténose` **seul** | 51 % | **−9 points** |

C'est le chiffre important du document : **un demi-millimètre d'erreur sur le seul diamètre
de sténose déplace le NASCET de neuf points**, là où les seuils cliniques sont à 50 % et
70 %. La mesure ne peut donc pas être plus fine que le voxel, et tout ce qui abîme le masque
à l'endroit le plus étroit — un trou, une liaison filiforme — est bien plus grave qu'un
biais global. C'est la raison d'être du plancher de résolution de la section suivante.

---

## 3. `pick_diameters` — choisir trois points dans un profil

Le profil compte une valeur par coupe ; le NASCET en demande trois. Les définitions
cliniques sont traduites en règles géométriques :

| Diamètre | Règle | Python |
|---|---|---|
| `D_distal` | **médiane** sur le quart supérieur du segment | `np.median(profile[distal])` |
| `D_bulbe` | **maximum** sous ce segment distal | `np.argmax(profile[below])` |
| `D_sténose` | **minimum** entre le bulbe et le segment distal | `np.argmin(profile[between])` |

Le point de départ est un tri :

```python
valid = np.where(~np.isnan(profile))[0]          # les coupes mesurables
order = valid[np.argsort(z[valid])]              # du pied vers la tête
```

`np.argsort(z[valid])` rend les **positions** dans `valid`, pas les coupes ; l'indexation
`valid[...]` les retraduit en indices de coupe. Ce double niveau d'indirection est ce qui
permet de garder `profile` et `z` indexés par coupe d'un bout à l'autre, sans jamais
renuméroter.

Trier par `z` plutôt que par indice n'est pas de la prudence. `z` vient de
`ImagePositionPatient` : l'ordre des indices dépend de la série, le sens de `z` dépend du
patient. Une série acquise tête-pieds inverserait `D_distal` et `D_bulbe` sans qu'aucune
erreur ne soit levée — et un NASCET calculé à l'envers reste un pourcentage plausible.

**Trois refus, et aucune valeur de remplacement.** Moins de 10 coupes mesurables, segment
sous-distal de moins de 5 coupes, aucune coupe entre le bulbe et le distal : la fonction rend
un `Diameters` partiel avec un avertissement en français. Elle ne lève pas — l'autre côté
peut être mesurable — et elle ne comble rien.

**Le plancher de résolution.** `floor_mm` est passé par tous les appelants à `2 × spacing[1]`,
soit deux voxels en plan. Ce n'est pas un nombre arbitraire : un objet **large d'un seul
voxel** rend exactement `2 × spacing` (vérifié en section 9 — 1,0 mm pour un spacing de
0,5 mm), parce que l'EDT y vaut un voxel. Un `D_sténose` au plancher ne dit donc pas « la
sténose est serrée », il dit **« le masque est large d'un voxel ici »** — la signature d'un
trou mal refermé ou d'une liaison filiforme. L'avertissement le formule ainsi, et
`analysis_bundle.measurement` en fait un refus (`admissible = False`) qui remonte jusqu'au
contrat HTTP : `stenosis_result` rend `None` plutôt qu'un pourcentage.

**Un point à connaître avant qu'on ne le demande :** `k_distal` n'est pas la coupe où
`D_distal` a été mesuré. C'est `distal[len(distal) // 2]`, le **milieu de la fenêtre
distale** ; `D_distal` est une **médiane sur la fenêtre**, qu'aucune coupe ne porte
nécessairement. Conséquence concrète, visible dans
[`ml/analysis_bundle/measurement.py`](../ml/analysis_bundle/measurement.py) : le bloc `picks`
publie `profile[k_distal]` — la valeur **à cette coupe** — tandis que le NASCET de
`stenosis_result` utilise `d_distal`, la médiane. Les deux nombres peuvent différer de
quelques centièmes sans que rien ne soit faux ; `picks` situe un repère à l'écran, `d_distal`
entre dans la formule. Pour `D_sténose` et `D_bulbe`, qui sont un minimum et un maximum, les
deux coïncident exactement.

---

## 4. Le chemin de secours : `proxy_lumen_mask` et `split_sides`

Ces deux fonctions **ne sont pas la production**. Elles produisent un masque par seuillage
Hounsfield pour exercer la chaîne de mesure quand TotalSegmentator n'est pas installé, et
toute fonction qui les appelle doit le signaler. Elles méritent quand même d'être comprises,
parce qu'elles sont dans le fichier et qu'un jury qui l'ouvre les y verra.

**Seuillage, puis filtrage morphologique.** `(volume >= 150) & (volume <= 600)` garde la
lumière opacifiée, `binary_opening` avec un élément `(1, 3, 3)` — donc **en plan
uniquement**, pour ne pas rompre la continuité en z — efface le bruit isolé. `ndimage.label`
étiquette les composantes connexes, `find_objects` rend la boîte de chacune.

Le tri des composantes utilise une table de correspondance :

```python
keep = np.zeros(n + 1, dtype=bool)
...
keep[lab] = True
mask = keep[labels]
```

`keep[labels]` est une **indexation avancée** : numpy remplace chaque étiquette par le
booléen correspondant, en une passe et sans boucle Python. C'est le moyen idiomatique de
filtrer des composantes connexes : `np.isin(labels, gardees)` ferait la même chose en passant
par une recherche dans la liste des étiquettes gardées. Les critères retenus sont géométriques : au moins 40 mm de hauteur, et
une section moyenne sous 150 mm² (au-delà, c'est une vertèbre ou la mandibule).

**La séparation des côtés**, elle, illustre ce qu'on ne fait **pas** en production :

```python
midline = (xs.min() + xs.max()) / 2.0
grid_x = np.arange(mask.shape[2])[None, None, :]
low_x = mask & (grid_x < midline)
```

`[None, None, :]` crée deux axes de taille 1 pour que la comparaison se diffuse sur tout le
volume sans jamais construire de grille 3D. Élégant, mais **géométrique** : la ligne médiane
est déduite de l'étendue du masque, et l'étiquette anatomique ne vient qu'ensuite de
`ImageOrientationPatient`. En production, les côtés viennent du **nom de la classe
TotalSegmentator** (`common_carotid_artery_right`, `internal_carotid_artery_left`) : c'est un
côté anatomique, pas une position à l'écran. `split_sides` n'est jamais appelé par le worker.

---

## 5. Du diamètre au pourcentage

[`ml/domain/stenosis.py`](../ml/domain/stenosis.py) ne connaît ni numpy ni DICOM : trois
flottants entrent, un pourcentage sort.

```python
def nascet(d_stenosis, d_distal):  return (1 - d_stenosis / d_distal) * 100
def ecst(d_stenosis, d_bulb):      return (1 - d_stenosis / d_bulb) * 100
```

Les deux formules ne diffèrent **que par leur dénominateur**. Le bulbe étant plus large que
la distale saine, ECST rend toujours un pourcentage plus élevé pour la même lésion : les
confondre surestime la sténose et pousse à opérer. Un test le vérifie explicitement, parce
qu'une inversion de dénominateur ne se verrait pas à l'écran — les deux rendent un
pourcentage plausible.

`assess` **refuse un NASCET négatif** plutôt que de l'afficher. Un pourcentage négatif
signifie que la « sténose » mesurée est plus large que la référence distale : les deux
diamètres ne décrivent pas le même vaisseau. Constaté en conditions réelles — l'inférence des
carotides internes tuée par manque de mémoire, la mesure se faisant sur la primitive seule,
et le worker rendant −2 % et −6 % sans un mot.

---

## 6. Ce que ça coûte

`N` est le nombre de voxels de la boîte englobante du masque, `S` le nombre de coupes, `n` le
nombre de coupes mesurables d'un côté.

| Étape | Complexité | Mémoire | Mesuré |
|---|---|---|---|
| `any(axis=...)` × 3, bornes | O(voxels du volume) | négligeable (projections) | — |
| `distance_transform_edt` | **O(N)**, exacte | **8·N octets** (float64) | 2,3 Mo / 0,04 s contre 419 Mo / 11,44 s |
| boucle des maxima par coupe | O(N), `S` itérations Python | — | incluse ci-dessus |
| `_z_edges` + dilatation 1D | O(S) | O(S) | — |
| `argsort(z[valid])` | O(n log n) | O(n) | — |
| médiane, argmin, argmax | O(n) | O(n) | — |
| `nascet`, `ecst`, `severity` | O(1) | O(1) | — |

La boucle `for k in range(edt.shape[0])` est du Python pur, mais elle itère sur les **coupes**
(quelques centaines), pas sur les voxels : chaque itération est un `max()` numpy sur une
coupe entière. La vectoriser en `edt.reshape(S, -1).max(axis=1)` ne gagnerait rien de mesurable
et perdrait le test `if edt[k].any()`.

**Un point d'honnêteté.** Dans `pick_diameters`, la sélection des coupes intermédiaires
s'écrit :

```python
between = [k for k in order if z[k] > z[k_bulb] and k not in set(distal)]
```

`set(distal)` est dans la **condition** de la compréhension : Python le reconstruit à chaque
élément, ce qui rend la ligne **quadratique**. Mesuré (section 9) : 0,40 ms pour n = 200,
7,3 ms pour n = 800, 113 ms pour n = 3200, contre 0,08 / 0,15 / 0,60 ms en sortant `set()` de
la boucle. À l'échelle réelle — une centaine à quelques centaines de coupes mesurables par
côté — c'est **invisible** devant les minutes d'inférence, et la ligne n'a donc jamais été
corrigée. Elle reste quadratique, et il vaut mieux le savoir que de l'apprendre d'un jury.

---

## 7. Ce que ces fonctions ne savent pas faire

- **Elles ne segmentent pas.** Un masque faux donne un diamètre faux, proprement calculé.
  La qualité du NASCET est celle du masque, et c'est pourquoi la correction au navigateur
  (MedSAM2, pinceau) existe, avec une **remesure** par `seg_revision.measure_masks`.
- **Elles ne mesurent pas une aire ni un volume.** Seul le diamètre de la sphère inscrite.
  Une plaque excentrée, qui laisse une lumière en croissant, est mal résumée par un diamètre
  — mais c'est précisément ce que la définition NASCET demande.
- **Elles ne savent pas si le vaisseau mesuré est le bon.** L'identité anatomique vient des
  classes de TotalSegmentator, en amont.
- **Elles ne descendent pas sous le voxel.** Voir 2.4 : le biais est sous-voxel, et le NASCET
  y est sensible à hauteur de neuf points pour un demi-millimètre sur `D_sténose`.
- **Trois paramètres sont empiriques et attendent une validation médicale** :
  `edge_margin_mm = 3.0`, `distal_fraction = 0.25`, et les seuils de gradation 50 / 70 %.
  Le profil complet est publié dans le lot de sorties pour que ces choix soient
  **contestables**, pas à croire sur parole.

---

## 8. Questions qu'un jury peut poser

### 8.1 Sur l'algorithme et sur Python

**Pourquoi une transformée de distance, et pas un ajustement de cercle ou d'ellipse sur le
contour ?** Parce que l'EDT ne suppose aucune forme. Un bulbe carotidien n'est pas un cercle,
une sténose excentrée encore moins, et un masque corrigé à la main a une frontière anguleuse.
L'ajustement d'ellipse donnerait un chiffre plus joli et moins vrai. L'EDT répond exactement
à la question posée : « quelle est la plus grosse bille qui passe ici ? »

**Pourquoi `sampling=spacing` ?** Sans lui, la distance est en voxels. Sur un volume
anisotrope (0,45 × 0,45 × 0,75 mm), un diamètre en voxels n'a pas de sens physique. C'est
l'erreur précise relevée chez deux promotions précédentes.

**Quelle est la complexité de `distance_transform_edt` ?** Linéaire en nombre de voxels,
pour une transformée **exacte** : scipy en calcule une passe par axe, sans comparer les
paires de voxels. Ce n'est pas une approximation par masque de chanfrein, et ce n'est pas
quadratique. Le coût se vérifie en faisant varier la taille du volume.

**Pourquoi calculer sur une boîte englobante, et comment savoir que le résultat ne change
pas ?** Pour la mémoire : 1,29 Go de float64 sur une série de 617 coupes, contre quelques
mégaoctets. Le résultat est identique parce que la boîte est bordée d'une couche de fond —
voir la démonstration en 2.2 — et c'est vérifié par un test qui compare au calcul naïf sur le
volume entier, cas limite du masque collé au bord inclus.

**Votre test exclut les coupes `NaN` de la comparaison. Le recadrage ne les change-t-il pas,
justement ?** Non, et c'est vérifiable : la règle des bords lit `presence`, calculé sur le
masque **non recadré**, tandis que la boîte ne touche que le tableau passé à l'EDT. Les deux
mécanismes sont disjoints.

**Pourquoi une boucle Python pour les maxima par coupe ?** Parce qu'elle itère sur les coupes,
pas sur les voxels : quelques centaines d'itérations, chacune un `max()` numpy vectorisé. La
vectoriser complètement ne changerait rien de mesurable.

**Quelle est la complexité de `pick_diameters` ?** `O(n log n)` pour le tri, `O(n)` pour le
reste — **à une ligne près** : `k not in set(distal)` reconstruit l'ensemble à chaque élément
de la compréhension, ce qui la rend quadratique. Mesuré : 0,4 ms à n = 200, 113 ms à n = 3200.
C'est invisible à l'échelle réelle, et assumé comme tel.

**Pourquoi `NaN` plutôt qu'un tableau de validité séparé ?** Parce que `NaN` voyage avec la
donnée. Un tableau parallèle se désynchronise au premier recadrage ; `np.isnan` ne peut pas
mentir. Et le profil publié dans le lot traduit `NaN` en `null` JSON, ce qui reste lisible.

**Pourquoi trier par `z` et non par indice de coupe ?** L'ordre des indices dépend de la
série, le sens de `z` du patient. Une série tête-pieds échangerait `D_distal` et `D_bulbe`
silencieusement, et le NASCET resterait plausible. `z` vient de `ImagePositionPatient`.

**Et si `z` n'est pas monotone — acquisition entrelacée, deux séries concaténées ?**
`argsort` remet les coupes dans l'ordre physique quoi qu'il arrive. Le vrai risque n'est pas
le désordre mais les **doublons** de `z` : deux coupes à la même position, que le tri ne
distingue pas. Et il n'est pas couvert : `load_series` trie par position anatomique mais ne
déduplique pas, et la mesure ne verrait rien. C'est un trou connu, pas une garantie.

### 8.2 Sur les choix de méthode

**Pourquoi une sphère inscrite en 3D, et non un cercle inscrit coupe par coupe ?** Attention
au raccourci : l'obliquité ne gêne pas un cercle inscrit, car le plus grand cercle inscrit
dans une section elliptique a pour diamètre le **petit axe**, c'est-à-dire le diamètre du
vaisseau. Ce que l'obliquité casse, c'est la mesure **par l'aire** — 6,44 mm mesurés pour
6,00 mm vrais, exactement les `sqrt(D × D / cos 30°)` que prédit la géométrie. La 3D est
préférée parce qu'elle ne suppose pas que le plan axial soit une section pertinente (coude,
bifurcation), et parce que la sphère est contrainte par toute la frontière : 5,91 mm contre
6,30 mm pour le cercle sur le même cylindre. Son prix est l'artefact de bord en z, que la
règle des `NaN` traite.

**Qu'est-ce qui garantit que le maximum d'une coupe correspond bien à la lumière, et non à
un empâtement du masque ?** Rien dans la mesure — c'est le rôle du masque. La mesure, elle,
**refuse** plutôt que d'arbitrer : plancher de résolution, NASCET négatif, coupes de bord.

**Pourquoi une médiane pour `D_distal` et un extremum pour les deux autres ?** `D_distal` est
une référence « saine » : une médiane sur un quart du segment résiste à une coupe aberrante.
Le bulbe est par définition un maximum et la sténose un minimum — y mettre une médiane
effacerait ce qu'on cherche.

**D'où vient le quart, dans `distal_fraction = 0.25` ?** De l'observation du corpus, pas
d'une recommandation. C'est un paramètre à faire valider par le médecin en charge du projet,
au même titre que les seuils 50 / 70 %. Le profil complet est publié pour qu'on puisse le
contester.

**Et les 3 mm de `edge_margin_mm` ?** Empirique également, calibré sur un cas réel : un
« diamètre » de 0,60 mm mesuré sur une artère normale, juste au-dessus d'un trou de jonction.
Trois millimètres couvrent quatre coupes à 0,75 mm.

**Le marqueur « distal » de vos figures est-il la coupe où `D_distal` a été mesuré ?** Non.
`k_distal` est le milieu de la fenêtre distale ; `D_distal` est la médiane sur cette fenêtre.
Le repère situe, la médiane calcule — voir la fin de la section 3.

**Pourquoi publier NASCET *et* ECST ?** Parce que la littérature utilise les deux et qu'ils
ne sont pas interchangeables : même lésion, dénominateur différent, ECST toujours plus élevé.
Les afficher tous deux évite qu'on prenne l'un pour l'autre.

**En production, `split_sides` sert-il ?** Non. Les côtés viennent du nom de classe
TotalSegmentator — un côté anatomique. `split_sides` appartient au chemin de secours par
seuillage, avec `proxy_lumen_mask`.

**Le seuillage HU 150–600 est-il utilisé pour un résultat clinique ?** Jamais. Il ne
distingue pas l'artère de la veine et confond une carotide avec une jugulaire opacifiée. Il
existe pour exercer la chaîne de mesure sans installer 1,7 Go de poids, et il l'annonce dans
ses propres avertissements.

### 8.3 Sur la précision et la validité

**Quelle est la précision de la mesure ?** Sous-voxel sur le diamètre, de signe non garanti :
+0,50 mm sur un barreau aligné sur la grille, −0,09 mm sur un cylindre oblique. L'EDT mesure
des distances entre centres de voxels, pas jusqu'à la surface physique.

**Pourquoi ne pas corriger ce biais d'un demi-voxel ?** Parce que la correction suppose une
frontière lisse. Elle serait fausse sur un masque corrigé à la main, dont la frontière est
anguleuse par construction. Mieux vaut un biais connu et borné qu'une correction qui se
trompe là où le médecin est intervenu.

**Ce biais s'annule-t-il dans le rapport NASCET ?** Non, le rapport n'est pas linéaire. Un
décalage commun de 0,45 mm sur les deux diamètres déplace un NASCET de 60 % à 55 % ; le même
décalage sur `D_sténose` seul l'amène à 51 %. **Neuf points pour un demi-millimètre**, quand
les seuils cliniques sont à 50 et 70 %.

**Donc votre mesure peut faire changer de classe un patient ?** Oui, et c'est pourquoi la
chaîne refuse dans les cas douteux au lieu de produire un chiffre : plancher de résolution,
NASCET négatif, coupes de bord, avertissements remontés jusqu'à l'écran. Le but n'est pas
d'arbitrer seul, c'est de rendre un chiffre dont le médecin voit les réserves.

**Qu'est-ce qui est validé, et par quoi ?** Les propriétés algorithmiques (équivalence de la
boîte englobante, formules, seuils, traductions, refus) le sont par les tests de
`ml/tests/test_mesure.py`. La **justesse clinique** des définitions et des seuils ne l'est pas
par nous : elle attend le médecin en charge du projet. Le document ne prétend pas l'inverse.

**Avez-vous comparé à une mesure de radiologue ?** Non — c'est la limite assumée du projet à
cette date. Ce qui est comparé, c'est la mesure machine et la mesure sur masque corrigé par
un opérateur, que le viewer affiche côte à côte.

### 8.4 Sur la robustesse et l'ingénierie

**Que se passe-t-il si le masque est vide d'un côté ?** `diameter_profile` rend un profil
entièrement `NaN`, `pick_diameters` refuse faute de coupes mesurables, l'adaptateur note
« Côté droit non mesurable : ... » et met `None` pour ce côté. L'autre côté est mesuré
normalement.

**Si le masque est troué ?** Les bords de trou sont des bords en z : les coupes voisines
passent à `NaN`. Si le trou a laissé une liaison filiforme, `D_sténose` tombe au plancher de
résolution et la mesure est refusée — précisément pour ne pas publier une sténose qui n'est
qu'un défaut de masque.

**Pourquoi mesurer les deux côtés en une seule passe ?** Pour la mémoire. Côté par côté, la
série était relue et recadrée à chaque appel, donc deux volumes cervicaux coexistaient :
7,65 Go mesurés pour une analyse complète contre 4,96 Go pour un seul côté — assez pour faire
tuer le conteneur.

**Pourquoi `DiameterMeasurer` est-il un `Protocol` et non une classe de base ?** Typage
structurel : un adaptateur n'hérite de rien, il lui suffit d'exposer `name`, `available`,
`measure`, `measure_sides`. Le worker ne connaît plus la manière dont les diamètres sont
obtenus, seulement le fait qu'on sache les obtenir. Le bouchon et TotalSegmentator sont
interchangeables sans toucher au cas d'usage.

**Le bouchon rend des valeurs fixes : comment être sûr de ne pas les prendre pour une
mesure ?** `resolve_measurer` ajoute un avertissement explicite — « les diamètres servis ne
proviennent pas du DICOM » — qui remonte jusqu'à la réponse HTTP, et `StubMeasurer` journalise
chaque appel. Un worker qui servirait des valeurs fixes en silence serait pire qu'un worker
qui refuse.

**Et si `analysis_bundle` n'est pas installé, ou si l'écriture du lot échoue ?** La mesure
reste rendue, l'échec est annoncé dans `warnings`. Les diamètres sont le livrable clinique ;
le rapport les accompagne. Faire échouer l'analyse parce qu'un PNG n'a pas pu s'écrire
retirerait au médecin le chiffre qu'il attend — mais un lot absent sans un mot ressemblerait
à une analyse réussie.

**Que devient la mesure quand le médecin corrige le masque ?** `seg_revision.measure_revision`
relit le DICOM SEG corrigé, **refait le même recadrage déterministe**, et remesure avec les
mêmes fonctions et la même règle d'admissibilité. Le rattachement des coupes se fait par
`SOPInstanceUID`, jamais par numéro de trame : le navigateur n'envoie que les coupes
dessinées, et compter les trames décalerait le masque en rendant un NASCET plausible.

### 8.5 Sur les tests

**Comment teste-t-on une mesure sans scanner ?** En construisant des masques en numpy dont la
géométrie est connue : un barreau, un cylindre oblique, un masque vide, un masque collé au
bord du volume. La mesure ne dépend pas du DICOM, seulement d'un tableau booléen et d'un
espacement — ce découpage est ce qui la rend testable.

**Qu'est-ce qui est réellement testé ?** L'équivalence entre le calcul sur boîte englobante et
le calcul naïf (deux positions de masque), le masque vide, les formules NASCET et ECST, le
fait qu'ECST dépasse NASCET pour la même lésion, les six bornes de gradation, le refus du
NASCET négatif et le message qui nomme les deux diamètres, enfin les traductions affichées au
médecin.

**Qu'est-ce qui ne l'est pas ?** Deux manques, et il vaut mieux les annoncer que les laisser
trouver. D'abord **`pick_diameters` n'a aucun test qui l'appelle** : les tests couvrent le
profil et les formules, mais pas le choix des trois points — la fonction n'apparaît dans
`ml/tests/` que citée par nom dans `test_diagram_matches_code.py`, et les `measure_sides` des
tests d'orchestration sont des doublures. Ensuite la règle des bords en z n'a pas de test
dédié ; elle est seulement contournée par le test d'équivalence. Les deux premiers tests à
écrire sont donc : un profil synthétique en forme de bulbe-sténose-distal dont on connaît les
trois réponses, et un trou de jonction dont on vérifie que les coupes voisines passent à
`NaN`.

---

## 9. Refaire les mesures de ce document

Depuis `ml/`, avec l'environnement de `ml/tools` :

```python
import sys; sys.path.insert(0, ".")
import numpy as np
from scipy import ndimage
from imaging import carotid_measure as cm

# 2.4 — biais sur un barreau aligné sur la grille : 3,00 mm pour 2,50 mm de large
spacing = (1.0, 0.5, 0.5)
mask = np.zeros((40, 64, 64), bool); mask[10:30, 20:26, 30:35] = True
print(np.nanmax(cm.diameter_profile(mask, spacing)))            # 3.0

# 3 — plancher de résolution : un objet large d'UN voxel rend 2 x spacing
m1 = np.zeros((40, 64, 64), bool); m1[10:30, 30, 30] = True
print(np.nanmax(cm.diameter_profile(m1, spacing)))              # 1.0 = 2 x 0.5

# 2.1 — cylindre oblique de 6,00 mm incliné de 30°
spacing = (0.75, 0.45, 0.45); shape = (160, 160, 160)
zc, yc, xc = np.indices(shape).astype(float)
zc *= spacing[0]; yc *= spacing[1]; xc *= spacing[2]
axe = np.array([np.cos(np.deg2rad(30)), np.sin(np.deg2rad(30)), 0.0])
p0 = [s * d / 2 for s, d in zip(shape, spacing)]
v = np.stack([zc - p0[0], yc - p0[1], xc - p0[2]], axis=-1)
t = v @ axe
perp = np.linalg.norm(v - t[..., None] * axe, axis=-1)
mask = (perp <= 3.0) & (np.abs(t) < 25)
print(np.nanmedian(cm.diameter_profile(mask, spacing)))         # 5.91 (3D)
print(np.nanmedian([2 * ndimage.distance_transform_edt(mask[k], sampling=spacing[1:]).max()
                    for k in range(shape[0]) if mask[k].any()]))  # 6.30 (2D)
```

Le gain de la boîte englobante (2.2) se mesure en comparant `cm.diameter_profile(mask,
spacing)` à `ndimage.distance_transform_edt(mask, sampling=spacing)` sur un volume de
200 × 512 × 512 contenant un vaisseau de quelques millimètres : 0,04 s contre 11,44 s,
2,3 Mo contre 419 Mo.

Le coût quadratique de la section 6 se reproduit avec `timeit` sur la compréhension de
`pick_diameters`, en comparant `set(distal)` dans la condition et hors de la condition, pour
n = 200, 800 et 3200.

Et les tests, simplement :

```bash
cd ml && tools/.venv/bin/python3 -m pytest tests/test_mesure.py -v
```

Les quatre figures se refont d'une commande. Elle imprime aussi le contrôle du fantôme —
diamètre vrai contre diamètre mesuré, aux trois coupes retenues :

```bash
ml/tools/.venv/bin/python3 docs/figures/diameter_measurement.py
```

---

## Régénérer ce document

```bash
cd docs && make mesure-diametres.pdf     # les figures se refont si le script a changé
```
