# MedSAM2 — ce qu'il reste à faire, et dans quel ordre

> **État au 1er septembre 2026.** Le prédicteur répond
> ([medsam2-correction.md](medsam2-correction.md) §5) et l'outil de tracé écrit dans le
> masque au clic. Deux chantiers restent ouverts. Ce document dit ce qu'il faut régler
> **avant** de les ouvrir, et pourquoi l'ordre compte.

---

## Les deux chantiers restants

| | Chantier | Ce qui manque |
|---|---|---|
| **A** | **Points d'exclusion** | Le contrat porte déjà `positive: false` ; aucun geste de l'interface ne l'émet. C'est ce qui manque pour rattraper un masque qui déborde sur la jugulaire voisine. |
| **B** | ~~**Propagation en z**~~ — **fait**, voir [`medsam2-propagation-z.md`](medsam2-propagation-z.md) | Un clic ne concerne qu'une coupe. Le décrochage annoncé fait 17 coupes à droite, 14 à gauche : autant de clics. |

Aucun des deux n'est difficile en soi. Ce qui suit explique pourquoi les ouvrir tout de
suite serait prématuré.

---

## 1. Mesurer MedSAM2 là où on en a besoin — **avant tout le reste**

### Pourquoi c'est bloquant

Tout ce que nous savons de la qualité du modèle tient en une ligne : **une coupe, un clic,
IoU 0,65** contre TotalSegmentator. C'est une illustration, pas une validation — la PR qui
l'a produite le dit explicitement.

Or les deux chantiers **amplifient** ce que le modèle produit :

- **B industrialise** le résultat sur dix-sept coupes. Un modèle médiocre à la bifurcation
  répandrait son erreur plus vite qu'au pinceau, et avec l'apparence d'un travail fait.
- **A suppose** qu'il y a quelque chose à rattraper plutôt qu'à refaire. Si les contours
  sont franchement faux, un point d'exclusion ne les sauve pas.

### Pourquoi c'est bon marché

Le défaut est **localisé et nommé** par l'analyse elle-même :

> Côté droit : masque INTERROMPU sur 5.1 mm (coupes 293–309)
> Côté gauche : masque INTERROMPU sur 4.2 mm (coupes 313–326)

C'est exactement là que MedSAM2 doit servir, et c'est là qu'il faut le juger.

### Ce que la mesure peut et ne peut pas dire

Attention à un piège : **dans le trou, la référence est vide.** C'est la définition du
défaut. Comparer MedSAM2 à un masque absent n'a aucun sens, et un IoU calculé là serait un
chiffre sans objet.

La mesure se scinde donc en deux :

- **Là où la référence existe** — les coupes qui bordent le trou : IoU entre MedSAM2 et
  TotalSegmentator. Cela dit si le modèle *s'accorde* avec un masque réputé bon, au
  voisinage immédiat de la bifurcation.
- **Dans le trou** — aucun IoU possible. On juge sur la **continuité** : l'aire et le
  centre des contours rendus suivent-ils la tendance des deux bords, ou sautent-ils ?
  Un vaisseau ne change pas de section brutalement d'une coupe à l'autre.

### ✅ Résultat — mesuré le 1er septembre 2026

Outil : [`ml/tools/eval_medsam2_bifurcation.py`](../ml/tools/README.md). Analyse
`790b617c`, série CHU Nice du 21/11/2012, un clic simulé par coupe.

| | Carotide droite | Carotide gauche |
|---|---|---|
| **Témoins** — loin de la bifurcation, référence fiable | **IoU 0,75** (8 coupes) | **IoU 0,75** (8 coupes) |
| Bords de l'interruption | IoU 0,09 | IoU 0,12 |
| Interruption | 17 coupes, **0 vide**, aire médiane 100 px | 14 coupes, **0 vide**, aire médiane 137 px |
| Plus grand saut d'aire dans l'interruption | 56 px | 17 px |

**Le témoin renverse la lecture des bords.** Pris seuls, les IoU de 0,09 et 0,12
accuseraient MedSAM2. Mais loin de la bifurcation, là où TotalSegmentator est fiable, les
deux méthodes s'accordent à 0,75 — un bon accord entre deux approches indépendantes sur un
vaisseau de quelques millimètres.

Ce qui change près du trou, ce n'est pas MedSAM2 : c'est la **référence qui s'effondre**.
Elle passe de ~150 px à 14, puis 8, puis 0, pendant que MedSAM2 continue de rendre une
section stable autour de 100 px. Les coupes rendues le montrent à l'œil : le contour de
TotalSegmentator y est un fragment de la lumière visible, quand celui de MedSAM2 en épouse
le bord.

**Le désaccord parle de la référence, pas du modèle.** C'était précisément le défaut que
l'analyse annonçait — « la classe ICA décroche à la bifurcation ».

Dans l'interruption : **aucune coupe vide**, et une évolution régulière — à gauche
particulièrement (171 → 106 px en décroissance continue, plus grand saut 17 px). MedSAM2
comble le trou de façon continue et plausible.

**Ce que ce résultat ne dit pas.** Un patient, un examen. Un accord de 0,75 entre deux
méthodes automatiques n'est pas une vérité terrain — les deux peuvent se tromper ensemble.
Le saut de 56 px du côté droit mérite un œil avant de faire confiance à la propagation sur
ce côté. Et une observation à creuser : loin de la bifurcation MedSAM2 rend
systématiquement un peu MOINS que la référence (111 contre 144, 124 contre 171). Si c'est
parce qu'il rend la lumière quand TotalSegmentator inclut la paroi, cela aurait une
conséquence directe sur le NASCET, qui se mesure sur la lumière. **Hypothèse non
vérifiée** — à trancher avant d'utiliser ces masques pour mesurer.

### Critère de décision

- Accord franc sur les bords **et** continuité plausible dans le trou → les chantiers A et
  B valent leur coût.
- Accord faible, ou contours qui sautent → **ne pas construire la propagation.** Elle
  répandrait l'erreur. Il faudrait alors revoir le modèle, l'invite, ou renoncer.

**Verdict : le critère est rempli.** L'accord est franc là où il peut être jugé, et la
continuité tient dans l'interruption. Les chantiers A et B peuvent s'ouvrir — après les §2
à §4.

---

## 2. Trancher deux décisions du §9, pendant qu'elles sont bon marché

Ces deux décisions figurent déjà au [§9 de medsam2-correction.md](medsam2-correction.md).
Elles cessent d'être théoriques au moment précis où l'on ouvre les chantiers.

### `series_path` envoyé par le navigateur

Le navigateur envoie aujourd'hui le chemin de la série, et le relais le transmet tel quel :
un utilisateur authentifié peut désigner n'importe quelle série montée sous `/data`.

Le changer **casse le contrat côté navigateur**. Il y a aujourd'hui **un seul** appelant ;
la propagation en ajoutera. Le coût de cette décision augmente à chaque chantier — c'est
une raison de la prendre maintenant, pas plus tard.

### Une invite pendant une analyse

Le worker vit dans 8 Go qui butent déjà sur TotalSegmentator. **Un** clic passe.
**Dix-sept clics enchaînés, c'est autre chose** — et c'est exactement ce que fait la
propagation.

Trois postures possibles, à choisir et à écrire : refuser avec un motif, mettre en file, ou
accepter la lenteur. Refuser reste le plus honnête tant que le mur mémoire tient.

> **✅ Tranché le 1er septembre 2026 — refuser avec un motif.** Le worker n'accepte qu'un
> travail lourd à la fois, et son refus NOMME le détenteur : *« une propagation MedSAM2
> détient sa mémoire »*. 409 et non 503 — le service marche, c'est l'état du moment qui s'y
> oppose. L'analyse, elle, attend son tour au lieu d'échouer : elle est le livrable
> clinique, une correction ne l'est pas. Voir
> [`medsam2-propagation-z.md`](medsam2-propagation-z.md) §2.

---

## 3. Fusionner les PR ouvertes avant d'empiler

Les deux chantiers partent du code de l'outil de tracé. Construire dessus tant que sa PR est
ouverte revient à empiler des branches et à payer un rebase à chaque relecture — cela s'est
déjà produit une fois : cinq PR ont été fusionnées pendant qu'une branche était en cours,
qui a dû être rebasée puis revérifiée dans le navigateur.

---

## 4. Vérifier une hypothèse laissée ouverte, qui peut changer le chantier B

Le §5 de [medsam2-correction.md](medsam2-correction.md) dit, à propos du cache
d'encodage : *« à vérifier dans l'API MedSAM2, ne pas le supposer »*. C'est encore vrai, et
cela pèse directement sur la propagation.

**À 1,8 s par clic, dix-sept coupes font une trentaine de secondes d'attente.**

Deux pistes à explorer avant de concevoir quoi que ce soit :

- La famille SAM sépare un **encodeur d'image** coûteux d'un **décodeur d'invite** bon
  marché. Si l'API l'expose, mettre l'encodage en cache par coupe rendrait les clics
  successifs presque instantanés.
- Surtout : le dépôt MedSAM2 livre **`build_sam2_video_predictor_npz`**, que nous
  n'utilisons pas — notre adaptateur passe par `SAM2ImagePredictor`, qui ne voit qu'une
  coupe. Le prédicteur vidéo est fait pour **propager une invite d'une image à la
  suivante** : c'est littéralement le chantier B.

**Cela pourrait rendre B beaucoup plus simple que prévu, voire le remplacer.** Écrire une
propagation maison sans avoir regardé celle que la bibliothèque fournit serait du travail
perdu.

> **✅ Vérifié le 1er septembre 2026 — il le remplace.** `build_sam2_video_predictor_npz`
> est ce que le worker utilise ; il n'y a pas de boucle d'invites. Mesuré sur l'interruption
> gauche de `790b617c` : **un seul geste contre quatorze**, plus grand saut d'aire 14 px
> contre 17, décroissance monotone sans exception. La crainte des « trente secondes
> d'attente » se confirme et se borne : 17 coupes en 14,4 s, 33 — le plafond — en 28,7 s.
> Le cache d'encodage par coupe n'a PAS été exploré : le prédicteur vidéo rend la question
> sans objet pour la propagation, elle resterait ouverte pour des clics répétés sur une
> même coupe. Voir [`medsam2-propagation-z.md`](medsam2-propagation-z.md) §4.

---

## L'ordre retenu

1. ~~**Mesurer** à la bifurcation (§1)~~ — **fait**, le critère est rempli.
2. **Trancher** `series_path` et l'invite pendant analyse (§2) — l'invite pendant analyse
   est ~~tranchée~~ ; `series_path` **reste ouvert**, et la propagation a ajouté le second
   appelant que le §2 annonçait.
3. **Fusionner** les PR ouvertes (§3).
4. ~~**Regarder le prédicteur vidéo** avant de concevoir la propagation (§4)~~ — **fait**,
   et il remplace la propagation maison.
5. ~~Chantier B~~ — **fait**, voir
   [`medsam2-propagation-z.md`](medsam2-propagation-z.md). Reste le **chantier A**, les
   points d'exclusion.

---

## Voir aussi

- [`medsam2-propagation-z.md`](medsam2-propagation-z.md) — le chantier B, tel qu'il a été
  fait et mesuré
- [`medsam2-correction.md`](medsam2-correction.md) — l'activation, les trois chantiers, les
  six décisions
- [`annotation-3d.md`](annotation-3d.md) §8 — SAM corrige, Slicer produit les étiquettes
- [`feuille-de-route.md`](feuille-de-route.md) — l'étape 3
