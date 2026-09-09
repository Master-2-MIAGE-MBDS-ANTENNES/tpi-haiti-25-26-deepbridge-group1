---
title: "Conception et Développement de DeepBridge"
---

## Résumé {.unnumbered}

La sténose carotidienne est un rétrécissement de l'artère qui irrigue le cerveau, causé
par une plaque d'athérome. Au-delà d'un certain degré, elle expose à l'accident vasculaire
cérébral, et l'ablation chirurgicale de la plaque devient bénéfique. Ce seuil n'est pas une
appréciation : il vient d'un essai contrôlé qui a fixé du même coup la méthode de mesure —
le NASCET — et l'indication opératoire [@NASCET1991].

Toute la décision tient donc à un chiffre : *de combien l'artère est-elle rétrécie ?* Le
radiologue l'obtient aujourd'hui à la main, en cherchant sur des centaines de coupes
l'endroit le plus serré, puis l'artère saine en aval qui sert de référence. C'est long, et
cela se refait à chaque examen. **DeepBridge produit ce chiffre de bout en bout et rend au
médecin la décision, pas le tracé.**

Trois étapes, dont la deuxième est celle qui rend l'ensemble utilisable.

**1. Une première annotation, automatique — et incomplète.** TotalSegmentator
[@Wasserthal2023] segmente les carotides en 3D sur le volume recadré au cou, sans
entraînement ni annotation préalable. Le masque obtenu est exploitable, mais il a des trous :
la carotide primitive et la carotide interne viennent de deux tâches distinctes,
entraînées séparément à deux résolutions, et rien ne garantit qu'elles se rejoignent. Mesuré
sur 54 côtés, **37 présentent une interruption à la bifurcation**, de 1 à 92 coupes. Or la
bifurcation est précisément l'endroit où siège la plaque : le masque décroche là où il faut
mesurer.

**2. Une correction au clic, dans la visionneuse.** Le médecin voit le masque superposé à
l'image, repère le décrochage et clique dans la lumière du vaisseau. MedSAM2 — successeur
de MedSAM [@Ma2024] — rend le masque de la coupe, et l'invite se propage aux coupes
voisines : un clic corrige dix-sept coupes au lieu d'en réclamer dix-sept. Sur les témoins,
l'IoU atteint 0,75 et aucune coupe ne ressort vide dans l'interruption. Le médecin corrige un
tracé, il n'en produit pas un.

**3. Le calcul, sur le masque corrigé.** Il suit l'axe du vaisseau et non les coupes de
l'écran [@Tang2013] : la ligne centrale est extraite du masque, puis en chaque point le
diamètre est celui de la plus grande sphère inscrite dans la lumière — en millimètres, sur la
grille native, jamais en pixels. Trois diamètres en sortent : au point le plus serré, sur
l'artère distale saine, et au bulbe.

```
NASCET % = (1 − D_sténose / D_distal) × 100     référence : artère distale saine
ECST   % = (1 − D_sténose / D_bulbe)  × 100     référence : diamètre du bulbe
```

Le système rend les deux, côté par côté, avec leur gradation — `< 50 %` mild, `50–69 %`
moderate, `≥ 70 %` severe — et le seuil chirurgical à NASCET ≥ 50 %. Il refuse aussi de
mesurer ce qu'il ne peut pas : une coupe à moins de 3 mm d'un bord de masque est déclarée non
recevable et le motif s'affiche, plutôt qu'un chiffre rendu au jugé. Ces seuils sont des
décisions cliniques et restent à valider par le médecin en charge du projet.

---

Le second volet du sujet — relier la morphologie de l'artère aux suites de la chirurgie —
s'est heurté au corpus lui-même : 150 études DICOM et 651 lignes cliniques anonymisées du
CHU de Nice. Deux constats, tous deux mesurés, l'ont façonné plus que n'importe quel choix
technique.

Le premier ne bougera pas : **le corpus ne contient aucune annotation**. Les 138 008 en-têtes
DICOM ont été lus un par un ; il n'en sort ni masque, ni contourage, ni rapport structuré
portant un NASCET de radiologue. Il n'existe donc ni Dice calculable, ni valeur de référence
contre laquelle valider une mesure — c'est la raison pour laquelle la correction passe par
l'œil du médecin dans la visionneuse, et non par un score.

Le second était négatif et ne l'est plus. Relier les images aux dossiers cliniques paraissait
perdu : apparier par le sexe et les dates ne donne un candidat unique que pour 22 % des
études. La clé était dans les données — la colonne `CODES` de l'Excel porte le nom du dossier
d'étude, et **apparie 149 études sur 150**, ce que deux contrôles indépendants confirment.

**Où en est la chaîne.** 122 études sortent avec un NASCET, un ECST et des diamètres en
millimètres, et le calcul s'exécute dans le worker : la chaîne d'imagerie est entrée dans
son image, le bouchon n'est plus qu'un repli annoncé (§4.5). Le médecin obtient donc la mesure
sur une analyse, et de nouveau sur le masque qu'il vient de corriger. Aucune mesure n'est pour
autant *validée* — sans masque de référence, on sait qu'elle est mécaniquement plus juste
qu'elle ne l'était, pas qu'elle est juste.

**Mots-clés** — sténose carotidienne · NASCET · angioscanner des troncs supra-aortiques ·
imagerie DICOM · segmentation 3D · apprentissage profond · TotalSegmentator · MedSAM2 ·
correction de masque au clic · jointure imagerie–données cliniques

## Abstract {.unnumbered}

::: {lang=en}
Carotid stenosis is a narrowing of the artery that supplies the brain, caused by an
atherosclerotic plaque. Past a certain degree it exposes the patient to stroke, and surgical
removal of the plaque becomes beneficial. That threshold is not a matter of opinion: it comes
from a controlled trial that fixed both the measurement method — NASCET — and the
surgical indication [@NASCET1991].

The whole decision rests on one number: *how narrow is the artery?* Today a radiologist
obtains it by hand, searching hundreds of slices for the tightest point and then for the
healthy artery downstream that serves as reference. DeepBridge produces that number end to
end, and hands the clinician the decision rather than the tracing.

**First, an automatic mask.** TotalSegmentator [@Wasserthal2023] segments the carotids in 3D
on a neck-cropped volume, with no training and no prior annotation. The mask is usable but
incomplete: the common and internal carotid come from two separate tasks, trained
independently at two resolutions, and nothing guarantees they meet. Measured on 54 sides,
**37 show a gap at the bifurcation**, from 1 to 92 slices — exactly where the plaque sits.

**Then, a correction by click.** The clinician sees the mask over the image and clicks inside
the vessel lumen. MedSAM2 — successor to MedSAM [@Ma2024] — returns the mask for that slice,
and the prompt propagates to neighbouring slices: one click fixes seventeen. IoU reaches 0.75
on the controls, with no empty slice left in the gap.

Then, the measurement, taken along the vessel axis rather than in screen slices
[@Tang2013]: a centreline is extracted from the mask, and at each point the diameter is that
of the largest sphere inscribed in the lumen — in millimetres, on the native grid, never in
pixels. Three diameters follow — at the tightest point, on the healthy distal artery, and at
the bulb — and from them NASCET and ECST, per side, with their grading. Slices closer than
3 mm to a mask edge are declared not measurable, with the reason shown, rather than guessed.

The second half of the subject — linking vessel morphology to surgical outcome — ran into the
corpus itself. The 138,008 DICOM headers hold no annotation of any kind: no Dice to
compute, no ground truth to measure against, which is why correction goes through the
clinician's eye rather than a score. Linking images to clinical records looked lost too —
matching on sex and dates is unique for only 22% of studies — until the `CODES` column of the
spreadsheet turned out to name the study folder, matching 149 studies out of 150.

122 studies come out with a NASCET, an ECST and millimetre diameters, and the chain now runs
inside the worker itself — the stub is only an announced fallback. The clinician gets the
measurement from an analysis, and again on the mask they have just corrected. No measurement
is *validated* for all that: without a reference mask, we know it is mechanically sounder than
it was, not that it is right.

**Keywords** — carotid stenosis · NASCET · CT angiography · DICOM imaging · 3D segmentation ·
deep learning · TotalSegmentator · MedSAM2 · click-based mask correction · imaging–clinical
record linkage
:::

---

# Le sujet

## La demande

Le sujet s'intitule **« Prédiction sur les risques de complications cardio-vasculaires »**,
avec le CHU, ECRIN et l'INRIA pour partenaires, et annonce un socle technique : *Web,
Mobile, Big Data, Deep Learning, CNN*. Le CHU de Nice fournit la matière — un export
d'angioscanners des troncs supra-aortiques et un tableur de suites opératoires.

Il porte sur les deux versants d'une même décision : poser le degré de sténose sur l'examen
d'un patient donné, et chercher, sur la cohorte, si la morphologie de l'artère annonce les
complications de l'endartériectomie qui suivra.

## Ce que l'on mesure exactement

Le NASCET compare le diamètre au point le plus serré à celui de l'artère saine, plus haut,
là où elle a repris son calibre normal ; l'ECST prend le bulbe pour référence. Les formules
sont au résumé. Trois conséquences en découlent, et elles commandent toute la partie
technique de ce rapport.

**Un NASCET est un rapport de deux longueurs, en millimètres.** Un pourcentage de pixels
n'en est pas un.

Les trois diamètres sont des positions le long de l'artère, pas des mesures dans une
coupe. « Distal » et « bulbe » n'ont de sens que si l'on sait où l'on se trouve sur le
vaisseau — donc en trois dimensions.

**La gradation qui en découle est une décision clinique.** Nous avons retenu `< 50 %` mild,
`50–69 %` moderate, `≥ 70 %` severe, et le seuil chirurgical à NASCET ≥ 50 % ; ces valeurs
sont marquées comme telles dans le code et doivent être validées par le médecin en charge
du projet.

## Le sujet, tel qu'il a été posé

L'énoncé compte **trois demandes**, dont la deuxième se décompose en trois.

| Demande | Ce qu'elle appelle |
|---|---|
| **1.** Conception et implémentation d'une plateforme Big Data d'imageries médicales | recevoir, stocker et servir des séries DICOM |
| **2.** Conception d'un modèle de détection d'anomalies | trois travaux distincts, ci-dessous |
| 2a — classification et catégorisation des images scanners (pré-op / post-op) | étiqueter chaque examen |
| 2b — analyse des corrélations entre complications et critères morphologiques | relier l'image au devenir du patient |
| 2c — entraînement et évaluation d'un modèle, sur les complications de sténoses carotidiennes | prédire le risque opératoire |
| **3.** Assistance au diagnostic médical | rendre la mesure lisible et utilisable par un praticien |

Ce rapport suit les **cinq travaux** que cette décomposition produit — 1, 2a, 2b, 2c, 3 — et
les numérote « item 1 » à « item 5 » dans la partie Réalisations. C'est le même périmètre, à
plat plutôt qu'en arbre : chacun se rend et se juge séparément.

**Deux écarts avec l'énoncé, à dire d'emblée.** Le socle annoncé mentionne le **mobile** ;
il n'y a pas d'application mobile, et le besoin ne s'est pas présenté — la mesure se lit sur
un écran de radiologie, pas sur un téléphone. Et le titre du sujet met la **prédiction** au
premier plan : c'est l'item 2c, le seul des cinq qui ne soit pas entamé, pour une raison
mesurée que la section suivante expose.

## Deux faits mesurés qui réduisent le périmètre

Le corpus a redéfini le sujet. Deux chiffres, établis par l'analyse et non par une
appréciation, retirent leur objet à deux des cinq items.

| Fait mesuré | Conséquence |
|---|---|
| 148 des 149 scanners précèdent l'intervention | l'item 2 est sans objet au sens d'un classifieur : il n'y a pas d'examens post-opératoires à catégoriser. Un modèle entraîné sur 1 positif contre 148 négatifs n'est pas évaluable |
| 12 complications à J30 parmi les études liées — 7 neurologiques, 4 AIT/AVC | l'item 3 se livre en étude descriptive, pas en apprentissage supervisé sur caractéristiques d'imagerie |

Ce n'est pas un renoncement, et le rapport le traite comme un résultat : établir qu'une
question ne peut pas être répondue avec les données disponibles est une réponse, à condition
de le démontrer. Le versant purement clinique, lui, reste dimensionné — 87 événements à
J30 sur 651 lignes — et c'est de ce côté que l'item 4 est atteignable.

---

# Organisation

## L'équipe

Trois personnes, du 11 août au 8 septembre 2026 — quatre semaines. Les rôles ci-dessous ne
sont pas déclaratifs : chacun décrit la couche que la personne a effectivement portée, et non
celle qu'elle s'était vu attribuer au départ.

| Membre | Domaine principal | Empreinte dans l'historique |
|---|---|---|
| Pierre Robentz Cassion | ML, imagerie, intégration, documentation | `ml/tools`, `ml/imaging`, `ml/tests`, plus les couches d'intégration côté API et frontend |
| Carlory Eliantus | Backend .NET | `DeepBridge.Infrastructure`, `.Application`, `.Api`, `.Domain` et leurs tests |
| Ismael Romelus | Frontend | `frontend/src`, `frontend/public` |

Le projet est encadré par Gregory Galli, à l'Université Côte d'Azur — Master 2 MIAGE
MBDS, antenne Haïti.

## La méthode de travail

**Une branche et une pull request par sujet.** Aucun changement n'est arrivé sur la branche
principale sans passer par une relecture ; rien n'y a été poussé directement.

**Les `.md` sont la source de vérité, les PDF en dérivent.** `docs/Makefile` fabrique chaque
document avec pandoc et XeLaTeX. Ni les `.tex` ni les `.pdf` ne sont versionnés — un artefact
committé finit par diverger de sa source sans que personne ne le voie — sauf le présent
rapport, qui est un livrable et doit se lire sans installer la chaîne.

**Sur les images d'imagerie, une position explicite.** Onze figures tirées des notebooks sont
versionnées, et ce rapport en reprend deux. Ce sont des projections et des coupes recadrées
sur le cou, sans en-tête ni identifiant. Nous les gardons parce qu'elles sont la preuve
des défauts décrits — un masque qui ne se referme pas ne se démontre pas en prose. Le dépôt
est privé et pédagogique ; les DICOM, les masques et le tableur clinique, eux, n'y sont pas.
La condition qui renverserait ce choix est un dépôt public ou une diffusion hors de ce
cadre : des données issues d'un CHU relèvent potentiellement de l'hébergement de données de
santé, et le retrait devrait alors porter aussi sur l'historique.

**Chaque décision est écrite avec la condition qui la ferait changer.** `docs/decisions.md`
tient ce registre. Une décision sans condition de renversement est un dogme ; avec, c'est un
choix révisable.

**Une *definition of done* vérifiable par item.** `docs/feuille-de-route.md` est organisé
selon les cinq items du sujet et non selon les couches techniques, parce que c'est au sujet
qu'il faut rendre des comptes. Un critère qu'un tiers ne peut pas constater n'est pas un
critère.

**Identifiants en anglais, prose en français.** La règle est écrite dans `CLAUDE.md` à la
racine et vaut pour tout code nouveau.

## Les étapes qui ont compté

| Date | Étape | Effet |
|---|---|---|
| 11/08 | Ouverture du dépôt de travail | — |
| 19/08 | Revue des huit dépôts des promotions précédentes | fixe la méthode : 3D, pas 2D coupe par coupe (§3.1) |
| 20/08 | Découverte de la colonne `CODES` | débloque l'item 3, qui était réputé perdu |
| 21/08 | Correction du recadrage cervical et des diamètres | rend les NASCET exploitables (§4.3) |
| 30/08 | Premier bout-en-bout réel API → worker | révèle deux défauts invisibles en relecture |
| 01/09 | Propagation d'une invite MedSAM2 en z | un clic corrige dix-sept coupes |

## Ce que la relecture ne voyait pas

Un point de méthode mérite d'être isolé, parce qu'il a coûté plusieurs jours. Le branchement
du worker ML était écrit, relu et fusionné depuis plusieurs jours. Il n'avait jamais
fonctionné. `dotnet build` passait, la suite de tests Python passait, et le code se relisait
bien. Deux défauts l'empêchaient (§4.5), et aucun des deux ne se voyait sans faire tourner
les services ensemble.

C'est la raison d'être de `ml/tools/integration_check.py`, écrit ensuite : une vingtaine de
contrôles qui exercent les services les uns contre les autres une fois la stack debout, avec
un code de retour non nul si l'un échoue. Une revue de code ne remplace pas une exécution.

---

# État de l'art

## Cinq ans de promotions précédentes

Huit dépôts DeepBridge, de 2020-2021 à 2024-2025, ont été ouverts et lus le 19 août 2026.
La question posée était simple : *qu'a-t-on déjà essayé, et pourquoi cela n'a-t-il pas
abouti ?*

| Année | Ce que contient le dépôt | Segmentation ? |
|---|---|---|
| 2020–2024 (4 promotions) | scripts de visualisation, tri des DICOM, une série patient commitée, trois classes Python aux méthodes vides | aucune |
| 2024–2025 G1 | viewer C#/CUDA, détection YOLOv8, U-Net 2D | oui |
| 2024–2025 G3 | U-Net de G1, API Flask, % de sténose | oui |
| 2024–2025 G2 et G4 | viewer DICOM C#, Random Forest exporté en ONNX | aucune |

Deux tentatives réelles en cinq ans, la seconde reprenant le modèle de la première.
Aucune n'a produit un NASCET exploitable, et les raisons sont lisibles dans le code plutôt
que supposées.

Six causes ressortent, toutes conséquences du même choix — mesurer coupe par coupe en 2D :

| # | Cause | Ce qui manque |
|---|---|---|
| 1 | Pas d'unité physique | des aires en pixels² ne deviennent pas des millimètres sans l'espacement des en-têtes |
| 2 | Unités Hounsfield jetées | CLAHE et gamma effacent le contraste absolu, qui *est* le signal du produit de contraste |
| 3 | Coupes triées par nom de fichier | l'ordre anatomique est dans `ImagePositionPatient`, pas dans le nom |
| 4 | Côtés pris à la position à l'écran | la convention d'affichage inverse gauche et droite |
| 5 | La formule n'est pas un NASCET | elle compare deux aires d'une même coupe |
| 6 | « Distal » et « bulbe » n'existent pas | ce sont des positions le long de l'artère |

Le sixième point est le seul qui compte vraiment : il n'est pas corrigeable dans le cadre
2D. C'est ce qui a fixé notre méthode.

## Ce qui a été repris malgré tout

La revue n'était pas à charge. L'idée de borner l'inférence au cou vient de G3, et elle
est bonne : segmenter un volume entier coûte des minutes de CPU pour des structures dont on
sait qu'elles sont dans le cou. Leur *critère* en revanche désigne le sommet du crâne sur ce
corpus — reproduit tel quel, il retient la dernière coupe de la série. Nous l'avons remplacé
par deux bornes anatomiques mesurées (§4.3). L'architecture C# → HTTP → service Python
de G3 est également celle que nous retenons.

## Juger une segmentation : Dice et IoU

Un masque de segmentation est un ensemble de voxels : ceux que la méthode déclare
appartenir au vaisseau. Comparer une segmentation automatique $A$ à une segmentation de
référence $B$ — tracée par un expert — revient donc à comparer deux ensembles, et deux
mesures dominent la littérature d'imagerie médicale.

Le coefficient de Dice (*Dice similarity coefficient*, DSC) rapporte le double du
recouvrement à la somme des deux volumes :

$$\mathrm{DSC}(A,B) \;=\; \frac{2\,|A \cap B|}{|A| + |B|}$$

L'IoU, ou indice de Jaccard, rapporte le recouvrement à l'union :

$$\mathrm{IoU}(A,B) \;=\; \frac{|A \cap B|}{|A \cup B|}$$

Les deux valent 1 quand les masques coïncident exactement et 0 quand ils sont disjoints. Le
facteur 2 du Dice n'est pas décoratif : comme $|A| + |B| = |A \cup B| + |A \cap B|$, il
compense le fait que l'intersection est comptée deux fois au dénominateur. Les deux mesures
sont équivalentes au sens où l'une se déduit de l'autre :

$$\mathrm{DSC} = \frac{2\,\mathrm{IoU}}{1 + \mathrm{IoU}}
\qquad\text{et}\qquad
\mathrm{IoU} = \frac{\mathrm{DSC}}{2 - \mathrm{DSC}}$$

Elles classent donc les méthodes dans le même ordre, mais le Dice est toujours le plus
élevé des deux : l'IoU de 0,75 cité plus loin correspond à un Dice de 0,86, et le Dice de
0,974 d'un modèle entraîné correspond à un IoU de 0,949. Comparer un Dice à un IoU sans
conversion fausse la lecture.

Le Dice est majoritaire en imagerie médicale pour deux raisons. Il est plus indulgent que
l'IoU sur les petites structures, où quelques voxels de bord pèsent lourd. Et il coïncide
avec le score F1 de la classification voxel par voxel — la moyenne harmonique de la
précision et du rappel — ce qui lui donne une lecture familière.

Ce qu'un Dice ne dit pas, et qui compte précisément ici :

- **Il est dominé par le volume.** Sur une carotide de quelques millimètres de diamètre, un
  décalage d'un seul voxel sur tout le contour coûte beaucoup ; sur un foie, rien. Un Dice
  n'est donc pas comparable d'une structure à l'autre — 0,97 sur un organe volumineux et
  0,80 sur un vaisseau fin ne se rangent pas dans cet ordre-là.
- **Il est aveugle à la topologie.** Un masque interrompu sur quinze coupes au milieu d'un
  vaisseau qui en compte trois cents perd 5 % de son volume : son Dice reste excellent, et le
  masque est pourtant inutilisable pour un NASCET, puisque la ligne centrale ne traverse
  plus. C'est exactement le défaut que présentent 37 des 54 côtés
  mesurés (§4.3) — un bon score aurait masqué le problème que
  MedSAM2 vient corriger.
- **Il dit combien, pas où.** Pour une mesure de sténose, une erreur sur le quart supérieur
  du vaisseau — là où se prend $D_{\text{distal}}$, dénominateur du NASCET — n'a pas le même
  effet qu'une erreur au milieu. Le Dice les additionne sans les distinguer.

**Et surtout : ni l'un ni l'autre n'est calculable ici.** Les deux formules exigent $B$, une
segmentation de référence. Le corpus n'en contient aucune (§4.3). L'IoU de 0,75 relevé sur
MedSAM2 ne mesure donc pas une justesse : il mesure l'accord entre deux méthodes
automatiques indépendantes, MedSAM2 et TotalSegmentator, sur des coupes témoins éloignées
de la bifurcation où la seconde est réputée fiable. Près de la bifurcation, l'IoU tombe à
0,09 — et cette chute décrit l'effondrement de la référence, non une faute du modèle. C'est
pour cette raison que la validation passe, à ce stade, par le contrôle visuel du médecin et
non par un score.

## Les outils de segmentation disponibles

Sans annotations, entraîner un réseau de zéro suppose d'abord de les produire. La question
devient donc : *quel modèle pré-entraîné connaît déjà les carotides ?*

| Outil | Ce qu'il apporte | Ce qu'il coûte |
|---|---|---|
| TotalSegmentator [@Wasserthal2023] | 117 structures anatomiques segmentées en 3D sur CT dans la version employée — 104 dans l'article fondateur — dont les carotides primitive et interne, sans entraînement | deux tâches distinctes, à deux résolutions, entraînées séparément — leur jonction n'est pas garantie (§4.3) |
| nnU-Net [@Isensee2021] | l'ossature qui configure seule son entraînement ; c'est ce sur quoi TotalSegmentator repose | suppose des paires image/masque, que nous n'avons pas |
| MedSAM [@Ma2024], dont MedSAM2 est le successeur employé ici | segmentation guidée par un clic : une invite dans la lumière, un masque en retour | corrige, n'annote pas à l'échelle |

Le point de comparaison chiffré vient d'un travail voisin du nôtre : entraîné sur des
contourages de radiologue, un modèle nnU-Net segmente les vaisseaux carotidiens sur
angioscanner avec un Dice de 0,974 et s'accorde avec les médecins sur le degré de
sténose à Kappa 0,930 [@Zhu2022]. C'est l'ordre de grandeur visé — et il suppose
exactement ce qui nous manque : 70 études contourées à la main.

Enfin, la mesure elle-même a une antériorité. Quantifier une sténose carotidienne sur
angioscanner en suivant l'axe du vaisseau, puis en mesurant la section perpendiculairement,
est la démarche décrite par [@Tang2013] — axe d'abord, section ensuite.

## Ce que la revue ne résout pas

Aucune promotion n'a mesuré un diamètre carotidien en millimètres : aucune ne fournit de
valeur de comparaison. La revue explique pourquoi les approches précédentes ne pouvaient
pas aboutir ; elle ne valide pas la nôtre.

Et le point le plus délicat reste entier : le bulbe carotidien n'a de classe dédiée dans
aucun modèle disponible. Sur ce point, cinq promotions n'apportent rien.

---

# Les réalisations

Cette partie suit les cinq items du sujet, et non les couches techniques. Elle s'ouvre
toutefois sur le parcours complet d'une analyse : c'est lui que le médecin voit, et les cinq
items n'en sont que les tranches.

## Le parcours d'une analyse, du choix de la série au chiffre rendu

**1. Le médecin choisit un patient, puis une série.** Les séries viennent de l'API, qui lit
l'inventaire du corpus ; le chemin transmis descend jusqu'au niveau série, si bien qu'un
dossier contient exactement une acquisition, sans ambiguïté.

**2. L'API accepte, et rend la main tout de suite.** Elle valide la demande, crée l'analyse
en `Pending`, la met en file et renvoie un identifiant. L'écran n'attend pas la fin du calcul :
il interroge l'analyse par son identifiant et suit son statut.

**3. Le worker calcule.** Il charge la série dans l'ordre anatomique, recadre au cou entre
poumons et sinus, segmente les carotides, extrait la ligne centrale, mesure les trois
diamètres de chaque côté par sphère inscrite, puis écrit ses sorties — masques, aperçus,
profil de diamètre, rapport.

**4. L'API enregistre tout, y compris ce qui s'est mal passé.** Les chiffres, le modèle
réellement employé — qui peut différer de celui demandé — les avertissements, et la raison
d'un échec plutôt qu'un simple `Failed`.

**5. L'écran restitue.** NASCET et ECST par côté avec leur gradation, les aperçus qui
montrent où chaque diamètre a été pris, les avertissements en tête de résultat et non en bas
de page, puis la visionneuse avec le masque superposé à l'image.

**6. Si le masque décroche, le médecin le reprend.** Un clic dans la lumière du vaisseau, le
masque de la coupe revient, l'invite se propage aux voisines. Le masque corrigé repart au
worker et revient remesuré — sous un nom de révision distinct, à côté de la mesure
machine, jamais à sa place.

Une règle traverse les six étapes : aucune couche ne fabrique une valeur qu'elle n'a pas
mesurée. Un côté non mesurable remonte vide et annoncé, jamais comblé par une estimation.

![Le parcours d'une analyse, du choix de la série au masque remesuré](diagrammes/parcours-analyse.png){width=100%}

## Ce que cela change pour le médecin

**Le geste.** Poser un NASCET demande aujourd'hui de parcourir des centaines de coupes pour
trouver l'endroit le plus serré, puis de remonter chercher l'artère saine qui sert de
référence, et de mesurer les deux. Le système propose les trois positions, les montre sur
l'image, et donne les diamètres en millimètres. Le médecin vérifie au lieu de tracer.

**La reproductibilité.** Deux lectures d'une même série par deux praticiens ne donnent pas le
même trait ; la même série passée deux fois dans la chaîne donne le même chiffre. Cela ne la
rend pas *juste* — cela rend l'écart entre deux mesures interprétable.

**Le refus.** C'est peut-être l'apport le plus utile, et le moins spectaculaire. Une coupe
trop proche d'un bord de masque, un recadrage qui ne trouve pas les poumons, un côté au
plancher de résolution : le système refuse et dit pourquoi, au lieu de rendre un chiffre
plausible. Un outil qui se tait quand il ne sait pas est un outil sur lequel on peut s'appuyer
quand il parle.

**Le coût de la correction.** Le décrochage du masque à la bifurcation fait dix-sept coupes.
Le reprendre au pinceau, c'est dix-sept gestes ; ici c'est un clic. C'est ce qui rend la
correction praticable en consultation plutôt qu'en séance dédiée.

**La traçabilité.** Une révision ne remplace pas la mesure machine, elle s'ajoute à côté
d'elle. On peut dire qui a mesuré quoi, et quand — ce qu'exige un dossier médical.

**Ce que cela ne change pas, et qu'il faut dire.** Ce n'est pas un diagnostic, et ce n'est pas
validé : le corpus ne contient aucune mesure de référence, donc rien n'établit que le chiffre
rendu soit le bon. Les seuils de gradation eux-mêmes attendent l'accord du médecin en charge
du projet. Le système épargne le tracé, pas la décision — et c'est délibérément dans cet ordre
que tout est construit.

## Item 1 — La plateforme

**Architecture.** Un frontend Next.js, une API .NET en architecture hexagonale, un worker ML
Python (FastAPI), PostgreSQL, Keycloak pour l'authentification, le tout orchestré par Docker
Compose sous `infra/`.

Deux couches proposées ont été retirées après analyse. Kong était du passe-plat pur :
trois routes vers un seul upstream, aucun plugin, aucune authentification appliquée, alors
que l'API valide elle-même les JWT Keycloak et gère son CORS. Caddy ne terminait le TLS que
pour `localhost`, avec un certificat auto-signé. L'API a repris le port 8000 de Kong, si
bien que le frontend n'a subi aucune modification. RabbitMQ et MinIO ont été écartés de
la même façon : un broker ne transporterait qu'un GUID alors que l'état des jobs vit déjà
dans une table durable, et le disque local suffit tant que l'hôte en fournit un persistant.
Chaque retrait est écrit dans `decisions.md` avec la condition qui le ferait revenir.

**La règle qui tient l'ensemble.** *Un chemin stocké doit se résoudre à l'identique dans
tout conteneur qui le manipule.* Avant correction, l'API montait le corpus sur `/app/data`
et le worker ne le montait pas du tout : au branchement, toutes les analyses auraient
échoué en « fichier introuvable ».

| Chemin conteneur | `api` | `ml` | Propriétaire |
|---|---|---|---|
| `/data/dataset` | lecture | lecture | corpus en entrée |
| `/data/uploads` | écriture | lecture | api |
| `/data/outputs` | lecture | écriture | ml |
| `/data/models` | — | lecture | ml |
| `/data/derived` | — | écriture | ml (cache de masques) |

L'asymétrie encode la propriété : un seul service écrit à un endroit donné, et cela se
vérifie en une commande.

**Le durcissement, depuis.** La file d'analyses est bornée et relue au démarrage : les
analyses restées `Running` après un arrêt repassent `Pending` et sont réenfilées, et une
analyse qui dépasse son délai est abandonnée proprement plutôt que de tenir le worker. S'y
ajoutent un disjoncteur vers le worker, une limitation de débit, la suppression logique des
patients et des analyses, des index et une recherche trigramme, une journalisation corrélée,
et un projet de tests d'intégration sur conteneurs jetables. Une file pleine répond 503
plutôt que d'accepter ce qu'elle ne traitera pas.

**Le corpus.** 150 études, 195 séries, 148 patients distincts, dont 135 séries TSA —
Troncs Supra-Aortiques, le seul angioscanner utile. Le corpus complet représenterait environ
73 Go décompressé, ce qui ne tient pas sur le disque disponible : l'extraction se fait donc
en flux, une étude à la fois dans un dossier temporaire dont on ne garde que la série
utile. Pic disque : environ 1 Go, quel que soit le nombre d'études traitées.

![Écran d'analyse : sélection de la série et de la variante de modèle](images/ecran-selecteur-variante.png){width=100%}

## Item 2 — La catégorisation pré-op / post-op

**Étiquetable, mais non apprenable.** La jointure `CODES` fournit la date d'intervention,
donc chaque étude reçoit son étiquette. C'est l'entraînement d'un classifieur qui est
impossible, faute de positifs :

| Catégorie | Effectif |
|---|---|
| Pré-opératoire | 148 / 149 |
| Post-opératoire par les dates | 1 |
| Anatomie post-chirurgicale attendue (resténose, réintervention) | 4 |

Cinq cas contre 144 : aucun modèle ne s'entraîne ni ne s'évalue là-dessus. L'item est donc
livré comme une caractérisation descriptive et chiffrée du corpus. C'est un résultat, et
il était impossible à connaître avant d'avoir établi la jointure.

## Item 3 — Morphologie et complications

C'est l'item central, et c'est celui qui a le plus bougé.

### La jointure clinique

L'appariement par déduction ne fonctionne pas. Testé sur 150 études contre 651 lignes avec
`sexe identique` et `0 ≤ DI − StudyDate ≤ fenêtre` :

| Fenêtre | Candidat unique | Ambigu | Aucun |
|---|---|---|---|
| 7 jours | 22,0 % | 63,3 % | 14,7 % |
| 30 jours | 6,7 % | 91,3 % | 2,0 % |
| 60 jours | 0,7 % | 98,0 % | 1,3 % |

Élargir la fenêtre dégrade le résultat. La clé était absente du raisonnement, pas des
données : la 24ᵉ et dernière colonne de l'Excel, nommée `CODES`, contient le nom du dossier
d'étude DICOM. Croisée avec l'inventaire, elle apparie 149 études sur 150, une pour une.

Deux contrôles indépendants le confirment :

| Contrôle | Résultat | Attendu si l'appariement était aléatoire |
|---|---|---|
| Sexe DICOM vs colonne de l'Excel | 137/149 — 91,9 % | ~50 % |
| Le scanner précède-t-il l'intervention ? | 148/149, médiane 17 jours | ~50 %, sans structure |

La leçon que nous en tirons n'est pas statistique : nous avions listé les colonnes de
l'Excel sans ouvrir la dernière. Avant de démontrer qu'une donnée manque, inspecter chaque
colonne.

### L'absence d'annotations

L'audit porte sur la totalité du corpus : les 150 archives ouvertes, la classe SOP lue sur
chacun des 138 008 fichiers DICOM.

| Famille recherchée | Ce qu'elle aurait apporté | Trouvé |
|---|---|---|
| RT Structure Set, Segmentation | contourages, masques d'entraînement | 0 |
| Presentation State | mesures tracées, annotations graphiques | 0 |
| Structured Report | NASCET saisi par le radiologue | 0 |
| Classes hors nomenclature attendue | un type d'objet imprévu | 0 |

Le second zéro compte autant que le premier : aucune classe inattendue, donc pas d'objet
auquel nous n'aurions pas pensé. L'Excel ne contient par ailleurs aucune mesure d'imagerie.

### La chaîne de mesure, et trois corrections silencieuses

Le pipeline réduit la série au cou, segmente avec TotalSegmentator, extrait la ligne
centrale et mesure les diamètres par sphère inscrite le long de l'axe. Trois défauts y ont
été trouvés. Chacun était silencieux : aucun ne levait d'erreur, tous produisaient des
chiffres plausibles et faux.

**a) Le recadrage tombait parfois sur le crâne.** Le critère retenait la *plus longue* plage
sans air intra-corporel. Sur une étude du corpus, la plage du crâne compte 48 échantillons
contre 44 pour le cou : le volume était recadré sur le cerveau, sans le moindre
avertissement. Le cou est désormais la première plage calme au-dessus des poumons —
une contrainte anatomique, pas une heuristique de longueur.

**b) Le recadrage coupait l'artère à mesurer.** La borne haute s'arrêtait au début des
sinus, alors que la carotide interne monte vers la base du crâne. Mesuré sur 54 côtés :
dans 50 cas le masque touchait la dernière coupe du volume. Or `D_distal` — le
dénominateur du NASCET — se prend sur le quart supérieur du profil, donc exactement à
l'endroit de la coupure. Tous les pourcentages en étaient biaisés. La marge passe de 10 à
40 mm.

**c) Les diamètres près d'un bord de masque étaient bornés par le bord.** La sphère inscrite
étant calculée en 3D, son rayon près d'une extrémité est limité par l'extrémité et non par
le vaisseau — d'où un « diamètre » de 0,60 mm sur une artère visiblement normale. Les
coupes à moins de 3 mm d'un bord sont désormais déclarées non mesurables, écartées
plutôt que rattrapées.

Effet mesuré, une même série avant puis après :

| Côté | Avant | Après |
|---|---|---|
| droite | NASCET 12,4 % | NASCET 11 % |
| gauche | non recevable — 0,60 mm au plancher de résolution | NASCET 59 %, sans avertissement |
| masque | touche la dernière coupe | 216–519 sur 616 — l'artère est entière |

Un côté rejeté comme artefact devient mesurable. Ces corrections suppriment des erreurs
*mécaniques* ; elles ne rendent pas la mesure exacte. Sans masque de référence ni NASCET
de radiologue, « plus mécaniquement juste » n'est pas « juste ».

### Le résultat

`features.csv` couvre 134 des 135 études TSA : 122 mesurées, 11 en recadrage refusé,
1 sans côté recevable. Le refus est une sortie normale, pas un échec silencieux.

Le décompte demande de distinguer deux univers, et les confondre a longtemps faussé notre
propre suivi :

| Univers | Effectif |
|---|---|
| études du corpus | 150 |
| études portant une série TSA, donc mesurables | 135 |
| études appariées par la colonne `CODES` | 149 |
| études retenues comme liées dans le rapport de jointure | 148 |
| liées et mesurables | 133 |

> **Un écart d'une étude, non tranché.** La colonne `CODES` apparie 149 études sur 150, mais
> le rapport de jointure n'en retient que 148 comme exploitables. La différence tient à un
> `CODE` qui ne correspond à aucun dossier livré. Elle est sans effet sur les conclusions —
> aucun effectif de cette section n'en dépend — mais elle doit être tranchée avec l'encadrant
> avant qu'un chiffre de « liées » ne serve de dénominateur.

### Ce qui reste ouvert, et qui ne vient pas de nous

La carotide primitive et la carotide interne proviennent de deux tâches TotalSegmentator
distinctes, à deux résolutions (1,5 mm et 0,75 mm), entraînées séparément : rien ne
garantit qu'elles se rejoignent. Sur les mêmes 54 côtés, **37 présentent un trou à la
jonction**, de 1 à 92 coupes. S'y ajoute l'absence de classe pour la carotide externe, qui
laisse le modèle sans critère à la bifurcation.

![Projection coronale d'une série du corpus : la carotide primitive (bleu) et la carotide interne (orange) viennent de deux tâches distinctes, et ne se rejoignent pas](images/bifurcation-coronale.png){width=34%}

## Item 4 — Le modèle de prédiction

**Non commencé, et le rapport le dit plutôt que de le maquiller.** `success_probability` et
`complication_risk` sont écrits en dur aux deux extrémités de la chaîne ; l'interface les
affiche sous un badge « valeurs de démonstration ».

Ce qui est établi, en revanche, c'est lequel des deux modèles est faisable :

| Modèle | Données | Faisable ? |
|---|---|---|
| clinique (âge, sexe, symptomatique, technique → complication J30) | 651 lignes, 87 événements | oui |
| clinique + morphologie | 149 études, 12 événements | non — sous-dimensionné |

Le critère d'évaluation est fixé d'avance, ce qui compte plus que le modèle lui-même :
validation croisée, ligne de base explicite à battre, et AUC et rappel plutôt
qu'exactitude — avec 13 % d'événements, un modèle qui prédit toujours « pas de
complication » atteint 87 % d'exactitude et ne sert à rien.

## Item 5 — L'assistance au diagnostic

**Ce qui fonctionne de bout en bout.** Mesuré le 30 août, stack reconstruite :
`integration_check.py` exerce une vingtaine de contrôles. Le compte au vert a progressé à
chaque livraison — 12 sur 19 au matin du 30 août, 16 le soir même, puis 19 sur 19 une fois
les sorties écrites et les routes servies. Le script en compte une de plus depuis ; le relevé
est donc à rejouer avant d'en citer un état. Une série porte le même chemin
dans l'API et dans le worker ; un `POST /analysis` sur une série du corpus aboutit à
`Completed` et c'est le worker ML qui calcule ; un chemin inexistant est refusé par un
422 au lieu de rendre un résultat ; le repli du modèle finetuné vers le modèle de base est
annoncé dans les avertissements ; Keycloak protège les routes.

![Résultat d'une analyse : NASCET, ECST et gradation ; les probabilités restent sous leur badge « valeurs de démonstration »](images/ecran-resultat-analyse.png){width=100%}

Deux défauts que la relecture ne voyait pas, et qui ont bloqué ce résultat plusieurs
jours :

| Défaut | Effet constaté |
|---|---|
| `ExistsAsync` n'appelait que `File.Exists`, faux pour un répertoire | tout `POST /analysis` sur une série du corpus rendait 404 |
| l'enregistrement DI reconstruisait le client HTTP sans son `BaseAddress` | 125 analyses en échec — « An invalid request URI was provided » |

**La correction du masque avec le médecin.** Le décrochage à la bifurcation n'est pas
rattrapable au pinceau : c'est un segment continu de 17 coupes d'un côté, 14 de l'autre.
MedSAM2 est branché sur la visionneuse — un clic dans la lumière rend le masque de la coupe
— puis l'invite se propage aux coupes voisines : dix-sept coupes corrigées pour un clic.
Sur les témoins, l'IoU est de 0,75 et aucune coupe ne ressort vide dans l'interruption.

![Reprise d'un masque dans la visionneuse, sur une série de fixtures : un clic dans la lumière, le masque de la coupe en retour](images/ecran-viewer-masque.png){width=100%}

### La propagation en z : un prédicteur vidéo, et non une boucle d'invites

Un clic ne concerne qu'une coupe, et l'interruption en compte dix-sept. Propager est donc
nécessaire — mais la façon de le faire n'allait pas de soi, et c'est la décision de
conception la plus structurante de ce volet.

**La solution évidente est la mauvaise.** Appeler la segmentation en boucle sur les coupes
voisines, en reportant le point de l'une à l'autre, produit des invites *indépendantes* :
chacune repart de zéro et ignore que la coupe précédente contenait le même vaisseau. SAM2
porte au contraire un prédicteur vidéo, qui conserve une mémoire d'une trame à l'autre.
La profondeur $z$ y est traitée comme le temps l'est dans une vidéo — les coupes successives
d'un vaisseau sont, de fait, les images successives d'un même objet qui se déforme lentement.

Les deux ont été comparés sur la même interruption :

| | Boucle d'invites | Prédicteur vidéo |
|---|---|---|
| Gestes demandés au médecin | 14 | 1 |
| Plus grand saut d'aire entre deux coupes | 17 px | 14 px |
| Décroissance de l'aire le long du vaisseau | avec exceptions | monotone |

La boucle écrite à la main aurait donc produit un moins bon masque, pour plus de travail.

**Seule la fenêtre est lue.** Une série cervicale compte plus de mille coupes ; en charger
le volume entier pour en propager dix-sept ferait payer la mémoire d'une analyse complète
pour un geste de correction. Le sens de propagation est celui de l'index de série —
l'ordre exact dans lequel la visionneuse fait défiler — et non une orientation anatomique :
le médecin désigne « au-dessus » ou « au-dessous » de la coupe qu'il regarde, ce qui est la
seule chose qu'il ait à dire. Le plafond est fixé à 32 coupes voisines — soit une fenêtre
de 33 avec la coupe d'invite, et c'est cette fenêtre que mesure le tableau ci-dessous. Il doit
couvrir la plus longue interruption relevée (17), sinon la propagation s'arrêterait au milieu
du défaut qu'elle vise.

**Ce que cela coûte, mesuré et non estimé.** Sur une même série, avec déchargement de l'état
vers le CPU :

| Fenêtre | Durée | Pointe mémoire du conteneur |
|---|---|---|
| 17 coupes | 14,4 s | — |
| 33 coupes (le plafond) | 28,7 s | 2,04 Go (1,18 au repos) |
| 33 coupes, machine chargée, via l'API | 104,7 s | 1,82 Gio sur 8 alloués |

Ces chiffres ont eu deux conséquences directes. Le délai du client .NET est passé de 60 s
à 3 minutes : 104,7 s l'auraient dépassé, et l'API aurait abandonné une propagation que le
worker menait à bien. Et l'addition avec une analyse ne passait pas — 7,64 Gio plus
2,04 Go dépassaient les 8 Gio du conteneur. C'est ce qui a motivé la mesure en une passe
décrite plus bas, qui ramène l'analyse à 1,02 Gio.

**D'où un verrou nommé, un seul travail lourd à la fois.** Le refus porte le nom de ce qui
occupe la mémoire, sans quoi un message disant toujours « une analyse est en cours »
mentirait dès qu'une propagation la tient. Une analyse patiente — c'est le livrable
clinique, elle ne doit pas échouer ; un geste de correction est refusé immédiatement,
parce que le médecin préfère un refus lisible à une requête qui pend. Le code de retour est
un 409 et non un 503 : le service fonctionne, c'est l'état du moment qui s'y oppose.

**Un piège assumé.** La variante employée reçoit la pile de coupes déjà préparée, si bien
que le prétraitement de SAM2 — mise à l'échelle, division par 255, normalisation ImageNet —
est refait à la main, avec des constantes recopiées et non importées. Une normalisation
différente ne lèverait aucune erreur : elle dégraderait le masque en silence. C'est le même
type de défaut que ceux du §4.3, et il est signalé dans le code.

### Le verrou levé, et ce qu'il a ouvert

Le worker a longtemps servi un bouchon quelle que soit la série demandée, et pour une
raison de packaging : la chaîne d'imagerie vivait dans `ml/tools/`, que le `Dockerfile` ne
copie pas. En conteneur, l'adaptateur de mesure se déclarait donc indisponible et repliait
toujours.

Cinq modules — lecture DICOM, bornage cervical, segmentation, cache d'empreinte, mesure des
diamètres — ont été déplacés dans `ml/imaging/`, paquet copié par l'image au même titre que
`domain/`, `models/` et `measurement/`. Ce ne sont pas des outils d'atelier : c'est le cœur du
service. `ml/tools/` garde ce qui prépare le corpus et ne tourne que sur l'hôte.

**Les diamètres servis à l'écran proviennent donc du DICOM.** Le bouchon subsiste comme repli,
jamais silencieux : `resolve_measurer` annonce dans `warnings` que la mesure réelle est
indisponible et pourquoi, et le backend transmet ces avertissements jusqu'à l'analyse
enregistrée. Une variable d'environnement permet d'exiger le vrai moteur — il lève alors
plutôt que de replier — ou d'imposer le bouchon pour une démonstration.

Ce déplacement a ouvert la suite : le worker écrit le lot de sorties d'une analyse, le backend
sert `/dataset/series`, `/segment/status` et `/analysis/{id}/outputs` — authentifiées — et le
masque corrigé dans la visionneuse revient au worker pour être remesuré.

![Le même masque avant et après réparation de la continuité — en rouge, les coupes rétablies](images/continuite-avant-apres.png){width=88%}

**La remesure ne remplace pas la mesure : elle s'y ajoute.** Chaque révision est déposée sous
un nom propre — `carotid_seg.rev1.dcm`, `rev2`, et ainsi de suite — si bien que la mesure
machine reste lisible à côté de celle du médecin. C'est une exigence de dossier médical avant
d'être un choix technique : on doit pouvoir dire qui a mesuré quoi, et quand. Un côté que le
médecin laisse vide est déclaré non mesurable avec son motif, jamais remplacé par l'ancienne
valeur — recopier silencieusement ferait passer une correction pour une confirmation.

**Un résultat de mémoire, au passage.** Mesurer les deux côtés en une passe plutôt qu'un côté
à la fois fait tomber la pointe d'une analyse de 7,64 Gio à 1,02 Gio. Côté par côté, la
série était rechargée et le recadrage refait à chaque appel, donc deux volumes cervicaux
coexistaient — assez pour faire tuer le worker dans ses 8 Gio.

---

# Bilan

## Ce qui est acquis

Une plateforme qui tourne, avec une règle de chemins vérifiée en marche et non en lecture.
Une jointure clinique établie et contrôlée deux fois, là où elle était réputée perdue. Une
chaîne de mesure qui produit des millimètres, refuse ce qu'elle ne sait pas mesurer, et dont
122 études sortent avec un NASCET — exécutée dans le worker, et rejouable sur un masque corrigé
à la main. Un état de l'art qui explique, code à l'appui, pourquoi cinq promotions n'ont pas
abouti.

## Ce qui n'est pas acquis, et il faut le dire

**Aucune mesure n'est validée.** Le corpus ne contient ni masque de référence ni NASCET de
radiologue : nous savons que la mesure est mécaniquement plus juste qu'elle ne l'était, nous
ne savons pas qu'elle est juste. La seule validation possible à ce stade est le contrôle
visuel par le médecin en charge du projet.

**Une hypothèse ouverte pèse sur la mesure elle-même.** MedSAM2 semble segmenter la
lumière du vaisseau là où TotalSegmentator inclut la paroi. Si c'est le cas, un masque
corrigé et un masque machine ne mesurent pas la même chose, et le NASCET s'en trouve biaisé.
Elle est relevée, non tranchée — et elle se tranche à l'œil, avec le médecin.

Le modèle de prédiction n'est pas commencé, et la variante utile est la variante
clinique, sans imagerie. C'est le seul des cinq items qui ne soit pas entamé ;
`success_probability` et `complication_risk` restent écrits en dur aux deux extrémités de la
chaîne, sous un badge « valeurs de démonstration ».

Trois points attendent un arbitrage médical : les seuils de gradation, le sens de la
colonne de sexe — `0 = femme, 1 = homme` est une inférence, tirée de l'intitulé et d'un
ratio de 71 % conforme à la littérature, pas une donnée documentée — et les 12 lignes qui
discordent sur le sexe dans la jointure.

## La suite, par ordre de dépendance

1. Trancher lumière contre paroi. MedSAM2 semble segmenter la *lumière* là où
   TotalSegmentator inclut la *paroi*. Si l'hypothèse se confirme, elle biaise le NASCET —
   et elle se tranche à l'œil, sur quelques coupes, avec le médecin. Rien de ce qui suit ne
   vaut tant qu'elle est ouverte.
2. Produire les annotations : pseudo-labels TotalSegmentator corrigés dans la
   visionneuse, ~10–15 min par cas au lieu de 30–60 min pour une annotation *ex nihilo*.
   La boucle de correction existe désormais ; c'est le temps du médecin qui manque.
3. Entraîner le modèle clinique sur les 87 événements, avec sa ligne de base — c'est le
   seul des cinq items du sujet qui ne soit pas entamé.
4. Livrer l'étude descriptive morphologie ↔ complications sur les 133 études liées et
   mesurables.
5. Rejouer le seeding : la lecture du sexe est corrigée dans le code, mais rien ne force
   la reprise des lignes déjà en base — le semeur s'arrête dès qu'un patient existe.

---

# Annexe --- Documentation technique {.unnumbered}

Ce rapport résume. Le détail est dans le dépôt, et chaque affirmation chiffrée ci-dessus y
est traçable :

`rapport-technique.md` (rapport complet et diagrammes de séquence) · `methode-segmentation.md`
(état de l'art, fichier par fichier) · `decisions.md` (chaque décision et la condition qui la
ferait changer) · `feuille-de-route.md` (*definition of done* par item) · `medsam2-*.md`
(correction du masque, propagation) · `onboarding.md` (prise en main).

---

# Références {.unnumbered}

::: {#refs}
:::
