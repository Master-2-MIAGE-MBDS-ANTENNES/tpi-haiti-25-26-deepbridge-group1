<!--
CE FICHIER N'EST PLUS LA SOURCE DU RAPPORT.

Depuis le 10 septembre 2026, le rapport de soutenance est rédigé directement en LaTeX :
la source est `rapport.tex`, versionnée, et c'est elle que `make rapport.pdf` compile.
Ce Markdown est conservé comme état d'origine de la conversion ; le modifier n'a plus
aucun effet sur le PDF, et `make rapport-depuis-markdown` écraserait la rédaction faite
depuis dans le .tex.
-->

---
title: "Conception et Développement de DeepBridge"
---

## Résumé {.unnumbered}

La sténose carotidienne est le rétrécissement de l'artère qui irrigue le cerveau, sous l'effet
d'une plaque d'athérome. Au-delà d'un certain degré elle expose à l'accident vasculaire
cérébral, et retirer la plaque devient bénéfique : la décision tient donc à un pourcentage,
dont le seuil et la méthode de mesure — le rapport NASCET — proviennent d'un essai contrôlé
[@NASCET1991].

Plusieurs examens le détectent. L'écho-Doppler cervical vient en première intention, mais
dépend de l'opérateur ; l'angiographie par soustraction numérique (DSA) a longtemps servi de
référence, au prix d'un geste invasif ; l'angioscanner des troncs supra-aortiques (CTA) s'est
imposé en pratique courante, non invasif et volumique ; l'angiographie par résonance magnétique
(ARM) en est l'alternative sans irradiation. Ce travail part de l'angioscanner, parce que c'est
ce dont dispose le service — et parce que le pourcentage s'y mesure encore à la main, coupe par
coupe.

Le problème résolu est celui-là : produire ce chiffre automatiquement, et le rendre vérifiable
par le médecin. Deux obstacles s'y opposent — le corpus ne contient aucune annotation de
référence, ce qui interdit tout entraînement supervisé, et les modèles pré-entraînés laissent
un trou à la bifurcation, sur 37 côtés de 54, précisément là où siège la plaque.

La méthode proposée combine donc deux modèles. TotalSegmentator [@Wasserthal2023] segmente les
carotides en 3D sans entraînement de notre part ; MedSAM2, successeur de MedSAM [@Ma2024],
referme les trous qu'il laisse — un clic du médecin dans la lumière, propagé aux coupes
voisines, en corrige dix-sept. Le masque corrigé est ensuite remesuré par la même chaîne que le
masque machine, ce qui rend les deux comparables : le long de l'axe du vaisseau [@Tang2013], le
diamètre est celui de la plus grande sphère inscrite dans la lumière, en millimètres, d'où le
NASCET et l'ECST de chaque côté — et un refus motivé lorsque la mesure n'est pas fiable.

Sur 150 études du CHU de Nice et 651 lignes cliniques anonymisées, 122 études sortent avec un
NASCET, un ECST et des diamètres en millimètres. Aucune mesure n'est pour autant validée
cliniquement : sans masque de référence, la chaîne est mécaniquement plus juste que ce qui la
précédait, sans qu'on sache qu'elle est juste.

**Mots-clés** — sténose carotidienne · NASCET · angioscanner des troncs supra-aortiques ·
imagerie DICOM · segmentation 3D · apprentissage profond · TotalSegmentator · MedSAM2 ·
correction de masque au clic · jointure imagerie–données cliniques

## Abstract {.unnumbered}

::: {lang=en}
Carotid stenosis is the narrowing of the artery that supplies the brain, caused by an
atherosclerotic plaque; past a certain degree it exposes the patient to stroke, and the
decision to operate rests on a percentage whose threshold and measurement method — the NASCET
ratio — come from a controlled trial [@NASCET1991]. It is detected by cervical duplex
ultrasound, by digital subtraction angiography (DSA), long the invasive reference, and above
all by CT angiography (CTA), the routine examination this work starts from — on which the
percentage is still measured by hand, slice by slice. Producing that number automatically is
the problem solved here, against two obstacles: the corpus holds no reference annotation, and
pre-trained models leave a gap at the bifurcation, on 37 of 54 sides, exactly where the plaque
sits. The proposed method combines two models: TotalSegmentator [@Wasserthal2023] segments the
carotids in 3D with no training on our part, and MedSAM2, successor to MedSAM [@Ma2024], closes
the gaps it leaves — one click, propagated to neighbouring slices, fixes seventeen. The
corrected mask is re-measured by the same chain as the machine mask, along the vessel axis
[@Tang2013] and by largest inscribed sphere, in millimetres. On 150 studies, 122 come out with
a NASCET and an ECST; none is clinically validated at this stage.

**Keywords** — carotid stenosis · NASCET · CT angiography · DICOM imaging · 3D segmentation ·
deep learning · TotalSegmentator · MedSAM2 · click-based mask correction · imaging–clinical
record linkage
:::

---

```{=latex}
\tableofcontents
```

# Définitions et terminologie {.unnumbered}

Les termes ci-dessous reviennent tout au long du rapport ; ils sont définis ici une fois, et
employés ensuite sans être redéfinis. La liste des sigles, en fin de section, est produite
automatiquement à partir des déclarations du préambule.

Sténose carotidienne
:   Rétrécissement de la lumière de l'artère carotide sous l'effet d'une plaque d'athérome,
    exprimé en pourcentage et commandant la décision opératoire.

Bulbe carotidien
:   Dilatation de l'artère à la bifurcation, là où la primitive se divise en interne et
    externe. Il sert de référence au calcul ECST.

Sphère inscrite
:   En un point du vaisseau, la plus grande sphère entièrement contenue dans la lumière ; son
    diamètre est le diamètre retenu en ce point, sans supposer aucune forme de section.

Transformée de distance (EDT)
:   Tableau donnant, pour chaque voxel du masque, la distance au fond le plus proche ; son
    maximum sur une coupe est le rayon de la sphère inscrite.

Espacement
:   Dimensions physiques d'un voxel en millimètres, lues dans les en-têtes DICOM. Une série
    cervicale est anisotrope : l'espacement en plan diffère de celui entre deux coupes.

Ligne centrale
:   Suite de points suivant l'axe du vaisseau, le long de laquelle le profil de diamètre est
    calculé — et non les coupes de l'écran, qui coupent l'artère obliquement.

Recadrage cervical
:   Réduction déterministe de la série aux coupes du cou, bornée par les poumons et les sinus,
    opérée avant toute inférence.

Plancher de résolution
:   Diamètre en deçà duquel une mesure n'est plus distinguable de la taille du voxel ; la
    chaîne refuse alors de mesurer.

Masque
:   Volume d'étiquettes de même géométrie que la série, un entier par voxel désignant la
    structure à laquelle il appartient.

Annotation de référence
:   Segmentation tracée à la main puis vérifiée par des experts, servant d'étalon à
    l'entraînement comme à l'évaluation — le *gold standard*.

Invite
:   Point cliqué par le médecin dans la lumière, à partir duquel MedSAM2 rend le masque de la
    coupe. Traduction de *prompt*.

Propagation en z
:   Report d'une invite aux coupes voisines par un prédicteur vidéo, qui conserve une mémoire
    d'une coupe à l'autre.

Révision
:   Masque corrigé par le médecin, transporté comme objet DICOM SEG, déposé sous un numéro
    propre à côté du masque machine et remesuré par la même chaîne.

```{=latex}
\printabbreviations[title=Sigles employés,style=mcolindex]
```

---

---

# Le sujet

## La demande

Le sujet s'intitule « Prédiction sur les risques de complications cardio-vasculaires »,
avec le CHU, ECRIN et l'INRIA pour partenaires, et annonce un socle technique : *Web,
Mobile, Big Data, Deep Learning, CNN*. Le CHU de Nice fournit la matière — un export
d'angioscanners des troncs supra-aortiques et un tableur de suites opératoires.

Il porte sur les deux versants d'une même décision : poser le degré de sténose sur l'examen
d'un patient donné, et chercher, sur la cohorte, si la morphologie de l'artère annonce les
complications de l'endartériectomie qui suivra.

## Définition de la grandeur mesurée

Le NASCET compare le diamètre au point le plus serré à celui de l'artère saine, plus haut,
là où elle a repris son calibre normal ; l'ECST prend le bulbe pour référence :

```
NASCET % = (1 − D_sténose / D_distal) × 100     référence : artère distale saine
ECST   % = (1 − D_sténose / D_bulbe)  × 100     référence : diamètre du bulbe
```

Trois conséquences en découlent, et elles commandent toute la partie technique de ce rapport.
La première tient à l'unité : un NASCET est un rapport de deux longueurs en millimètres, ce
qu'un pourcentage de pixels n'est pas. La deuxième est géométrique, les trois diamètres
désignant des positions le long de l'artère et non des mesures prises dans une coupe, puisque
« distal » et « bulbe » n'ont de sens qu'en trois dimensions. La troisième est clinique : la
gradation qui en découle — `< 50 %` mild, `50–69 %` moderate, `≥ 70 %` severe, seuil chirurgical
à NASCET ≥ 50 % — relève d'une décision médicale. Ces valeurs sont marquées comme telles dans le
code et devront être validées par le médecin en charge du projet.

## L'énoncé du sujet

L'énoncé compte trois demandes, dont la deuxième se décompose en trois.

| Demande | Ce qu'elle appelle |
|---|---|
| 1. Conception et implémentation d'une plateforme Big Data d'imageries médicales | recevoir, stocker et servir des séries DICOM |
| 2. Conception d'un modèle de détection d'anomalies | trois travaux distincts, ci-dessous |
| 2a — classification et catégorisation des images scanners (pré-op / post-op) | étiqueter chaque examen |
| 2b — analyse des corrélations entre complications et critères morphologiques | relier l'image au devenir du patient |
| 2c — entraînement et évaluation d'un modèle, sur les complications de sténoses carotidiennes | prédire le risque opératoire |
| 3. Assistance au diagnostic médical | rendre la mesure lisible et utilisable par un praticien |

Ce rapport suit les cinq travaux que cette décomposition produit — 1, 2a, 2b, 2c et 3 —
numérotés « item 1 » à « item 5 » dans la partie Réalisations : même périmètre, présenté à plat plutôt qu'en arbre,
chaque item pouvant être rendu et jugé séparément. Deux écarts avec l'énoncé méritent d'être
signalés dès maintenant. Le socle technique annoncé mentionne le mobile, mais le besoin ne s'est
pas présenté : la mesure se lit sur un écran de radiologie. Le titre du sujet met par ailleurs
la prédiction au premier plan alors qu'elle correspond à l'item 2c, le seul des cinq qui ne soit
pas entamé — pour une raison mesurée qu'expose la section suivante.

## Deux faits mesurés qui réduisent le périmètre

Le corpus a redéfini le sujet : deux chiffres établis par l'analyse retirent leur objet à deux
des cinq items.

| Fait mesuré | Conséquence |
|---|---|
| 148 des 149 scanners précèdent l'intervention | l'item 2 est sans objet au sens d'un classifieur : il n'y a pas d'examens post-opératoires à catégoriser. Un modèle entraîné sur 1 positif contre 148 négatifs n'est pas évaluable |
| 12 complications à J30 parmi les études liées — 7 neurologiques, 4 AIT/AVC | l'item 3 se livre en étude descriptive, pas en apprentissage supervisé sur caractéristiques d'imagerie |

Ce n'est pas un renoncement : établir qu'une question ne peut pas être répondue avec les
données disponibles est une réponse, à condition de le démontrer. Le versant purement clinique
reste en revanche dimensionné — 87 événements à J30 sur 651 lignes — et c'est de ce côté que
l'item 4 est atteignable.

---

# Organisation

## L'équipe

L'équipe réunit trois personnes et le projet s'est déroulé du 11 août au 8 septembre 2026,
soit quatre semaines. Les rôles ci-dessous ne sont pas déclaratifs : chacun décrit la couche
effectivement portée.

| Membre | Domaine principal | Empreinte dans l'historique |
|---|---|---|
| Pierre Robentz Cassion | ML, imagerie, intégration, documentation | `ml/tools`, `ml/imaging`, `ml/tests`, plus les couches d'intégration côté API et frontend |
| Carlory Eliantus | Backend .NET | `DeepBridge.Infrastructure`, `.Application`, `.Api`, `.Domain` et leurs tests |
| Ismael Romelus | Frontend | `frontend/src`, `frontend/public` |

Le projet est encadré par le professeur Gregory Galli, à l'Université Côte d'Azur — Master 2 MIAGE
MBDS, antenne Haïti.

## La méthode de travail

Chaque sujet a fait l'objet d'une branche et d'une pull request, et aucun changement n'a été
fusionné sans relecture. La documentation est rédigée en Markdown, qui fait foi, et les PDF en
sont dérivés par une chaîne reproductible ; seuls les livrables sont versionnés au format
composé.

Le traitement des images obéit à une règle explicite. Les figures versionnées sont des
projections et des coupes recadrées sur le cou, dépourvues de tout identifiant ; nous les
conservons parce qu'elles établissent les défauts décrits, un masque qui ne se referme pas ne se
démontrant pas en prose. Le dépôt reste privé et pédagogique, et les DICOM, les masques comme le
tableur clinique en sont absents. Chaque décision y est consignée avec la condition qui la
ferait changer, et la *definition of done* suit les cinq items du sujet.

Une dernière leçon mérite d'être tirée : une revue de code ne remplace pas une exécution. Le
branchement du worker ML, relu et fusionné depuis plusieurs jours, n'avait en réalité jamais
fonctionné. `dotnet build` passait, les tests Python passaient, et deux défauts l'en empêchaient
([§](#item-assistance)) sans qu'aucun soit visible tant que les services ne tournaient pas
ensemble. Nous en avons tiré `ml/tools/integration_check.py`, une vingtaine de contrôles qui
exercent les services les uns contre les autres.

---

# État de l'art

## Les travaux des promotions précédentes

Huit dépôts DeepBridge, couvrant les promotions de 2020-2021 à 2024-2025, ont été ouverts et
lus le 19 août 2026 avec une question précise : qu'a-t-on déjà essayé, et pourquoi cela n'a-t-il
pas abouti ?

| Année | Ce que contient le dépôt | Segmentation ? |
|---|---|---|
| 2020–2024 (4 promotions) | scripts de visualisation, tri des DICOM, une série patient commitée, trois classes Python aux méthodes vides | aucune |
| 2024–2025 G1 | viewer C#/CUDA, détection YOLOv8, U-Net 2D | oui |
| 2024–2025 G3 | U-Net de G1, API Flask, % de sténose | oui |
| 2024–2025 G2 et G4 | viewer DICOM C#, Random Forest exporté en ONNX | aucune |

En cinq ans, deux tentatives seulement ont porté sur la segmentation, la seconde reprenant le
modèle de la première, et aucune n'a produit un NASCET exploitable. Six causes ressortent de la
lecture du code, toutes issues du même choix : mesurer coupe par coupe en deux dimensions.

| # | Cause | Ce qui manque |
|---|---|---|
| 1 | Pas d'unité physique | des aires en pixels² ne deviennent pas des millimètres sans l'espacement des en-têtes |
| 2 | Unités Hounsfield jetées | CLAHE et gamma effacent le contraste absolu, qui *est* le signal du produit de contraste |
| 3 | Coupes triées par nom de fichier | l'ordre anatomique est dans `ImagePositionPatient`, pas dans le nom |
| 4 | Côtés pris à la position à l'écran | la convention d'affichage inverse gauche et droite |
| 5 | La formule n'est pas un NASCET | elle compare deux aires d'une même coupe |
| 6 | « Distal » et « bulbe » n'existent pas | ce sont des positions le long de l'artère |

La sixième est la seule qui soit rédhibitoire, puisqu'elle n'est pas corrigeable dans un cadre
bidimensionnel. Elle a déterminé la méthode retenue ici.

## Les éléments repris

Cette revue n'était pas menée à charge. L'idée de borner l'inférence au cou revient à G3 et
elle est bonne : segmenter un volume entier coûte plusieurs minutes de CPU pour des structures
dont on sait qu'elles sont cervicales. Leur *critère*, en revanche, désigne le sommet du crâne
sur ce corpus, et nous l'avons remplacé par deux bornes anatomiques mesurées
([§](#chaine-de-mesure)). Nous retenons également leur architecture C# → HTTP → service
Python.

## Évaluer une segmentation en l'absence de référence

Le coefficient de Dice et l'IoU comparent un masque automatique à un masque de référence, et
trois de leurs limites pèsent sur notre usage. Le Dice est d'abord dominé par le volume, ce qui
le rend incomparable d'une structure à l'autre. Il est ensuite aveugle à la topologie : un
masque interrompu sur quinze coupes d'un vaisseau qui en compte trois cents ne perd que 5 % de
son volume, conserve un excellent score et reste pourtant inutilisable pour un NASCET, la ligne
centrale ne le traversant plus. C'est précisément le défaut relevé sur 37 des 54 côtés mesurés
([§](#limites-outils)). Il indique enfin combien, mais pas où, alors qu'une erreur située sur le
quart supérieur du vaisseau n'a pas les mêmes conséquences qu'une erreur au milieu.

Ni l'un ni l'autre n'est du reste calculable ici, faute de segmentation de référence. L'IoU de
0,75 relevé sur MedSAM2 ne mesure donc pas une justesse mais l'accord entre deux méthodes
automatiques indépendantes, sur des coupes témoins éloignées de la bifurcation ; près de la
bifurcation il tombe à 0,09, ce qui décrit l'effondrement de la référence et non une faute du
modèle. La validation passe donc, à ce stade, par le contrôle visuel du médecin.

## Les outils de segmentation disponibles

En l'absence d'annotations, entraîner un réseau de zéro supposerait de les produire d'abord.
La question se déplace alors : quel modèle pré-entraîné connaît déjà les carotides ? Deux
modèles y répondent, et le projet les emploie tous les deux, l'un pour annoter, l'autre pour
réparer. TotalSegmentator produit la première segmentation sans que nous ayons à l'entraîner. Il
doit cette capacité à ce qui nous fait défaut : des structures segmentées à la main puis
vérifiées par des experts sur des examens CT — l'annotation de référence, le *gold standard* —
qui lui permettent de reconnaître les carotides sur nos angioscanners. MedSAM2, lui, ne segmente
pas la série ; il en referme les trous. Un clic du médecin à l'endroit où le masque décroche
rend le masque de la coupe, que l'invite propage ensuite aux coupes voisines
([§](#propagation-z)). Le premier couvre donc tout le vaisseau sauf là où il compte le plus, et
le second rend cet endroit mesurable ; aucun ne suffirait seul.

| Outil | Ce qu'il apporte | Ce qu'il coûte |
|---|---|---|
| TotalSegmentator [@Wasserthal2023] | 117 structures anatomiques segmentées en 3D sur CT dans la version employée — 104 dans l'article fondateur — dont les carotides primitive et interne, sans entraînement | deux tâches distinctes, à deux résolutions, entraînées séparément — leur jonction n'est pas garantie ([§](#limites-outils)) |
| nnU-Net [@Isensee2021] | l'ossature qui configure seule son entraînement ; c'est ce sur quoi TotalSegmentator repose | suppose des paires image/masque, que nous n'avons pas |
| MedSAM [@Ma2024], dont MedSAM2 est le successeur employé ici | segmentation guidée par un clic : une invite dans la lumière, un masque en retour | corrige, n'annote pas à l'échelle |

Le point de comparaison chiffré vient d'un travail voisin du nôtre : entraîné sur des
contourages de radiologue, un modèle nnU-Net segmente les vaisseaux carotidiens sur
angioscanner avec un Dice de 0,974 et s'accorde avec les médecins sur le degré de
sténose à Kappa 0,930 [@Zhu2022]. C'est l'ordre de grandeur visé — et il suppose
exactement ce qui nous manque : 70 études contourées à la main.

La mesure elle-même a une antériorité : suivre l'axe du vaisseau puis mesurer
perpendiculairement est la démarche décrite par Tang et coll. [@Tang2013].

Deux questions restent entières au terme de cette revue. Aucune promotion n'ayant mesuré de
diamètre carotidien en millimètres, aucune ne fournit de valeur de comparaison : l'état de l'art
explique pourquoi les approches précédentes ne pouvaient pas aboutir, il ne valide pas la nôtre.
Le point le plus délicat demeure par ailleurs sans réponse, puisque le bulbe carotidien ne
dispose de classe dédiée dans aucun modèle disponible.

---

# Les réalisations

Cette partie suit les cinq items du sujet plutôt que les couches techniques, mais s'ouvre sur
le parcours complet d'une analyse : c'est lui que le médecin voit, et les cinq items n'en sont
que des tranches.

## Le parcours d'une analyse, du choix de la série au chiffre rendu

![Le parcours d'une analyse, du choix de la série au masque remesuré](diagrammes/parcours-analyse.png){width=76%}

Le parcours est représenté figure 1. Le médecin choisit un patient puis une série ; l'API
valide la demande, crée l'analyse en `Pending`, la met en file et rend aussitôt un identifiant
que l'écran interroge pour suivre le statut. Le worker charge la série dans l'ordre anatomique,
la recadre au cou, segmente les carotides, extrait la ligne centrale, mesure les trois diamètres
de chaque côté puis écrit ses sorties. L'API enregistre l'ensemble, y compris ce qui s'est mal
passé : le modèle réellement employé, les avertissements, et la raison d'un échec plutôt qu'un
simple `Failed`. L'écran restitue le NASCET et l'ECST par côté, les aperçus qui montrent où
chaque diamètre a été pris et les avertissements en tête de résultat ; si le masque décroche, le
médecin le reprend d'un clic et le masque corrigé repart au worker pour revenir remesuré.

Une même règle traverse ces étapes : aucune couche ne fabrique une valeur qu'elle n'a pas
mesurée. Un côté non mesurable remonte vide, et annoncé comme tel, plutôt que comblé par une
estimation.

## Apports pour le clinicien

Le geste change en premier lieu. Le système propose les trois positions, les montre sur
l'image et donne les diamètres en millimètres : le médecin vérifie au lieu de tracer. La mesure
gagne du même coup en reproductibilité. Là où deux praticiens ne posent jamais tout à fait le
même trait, une série passée deux fois dans la chaîne rend le même chiffre — ce qui ne la rend
pas pour autant *juste*, mais rend interprétable l'écart entre deux mesures.

Vient ensuite l'apport le plus utile, et le moins spectaculaire : le refus. Coupe trop proche
d'un bord de masque, recadrage qui ne trouve pas les poumons, côté tombé au plancher de
résolution — dans chacun de ces cas, le système s'abstient et dit pourquoi. Le coût de la
correction diminue par ailleurs dans les mêmes proportions, dix-sept gestes au pinceau devenant
un seul clic. La traçabilité, enfin, est préservée : une révision s'ajoute à la mesure machine
au lieu de s'y substituer, de sorte qu'on peut établir qui a mesuré quoi, et quand, comme
l'exige un dossier médical.

Rien de tout cela ne vaut diagnostic et rien n'est validé ; les seuils attendent l'accord du
médecin. Le système épargne le tracé, pas la décision, et cet ordre est délibéré.

## Item 1 — La plateforme

L'architecture retenue associe un frontend Next.js, une API .NET en architecture hexagonale,
un worker ML Python (FastAPI), PostgreSQL et Keycloak, orchestrés par Docker Compose sous
`infra/`.

Quatre couches proposées ont été retirées après analyse — Kong, Caddy, RabbitMQ et MinIO —
parce qu'aucune n'apportait ici ce qu'elle apporte ailleurs : passe-plat vers un seul upstream
quand l'API valide elle-même ses JWT, TLS terminé pour le seul `localhost`, broker ne
transportant qu'un GUID quand l'état des jobs vit dans une table durable, stockage objet que le
disque local remplace. Chaque retrait est consigné avec la condition qui le ferait
revenir.

Une règle tient l'ensemble : *un chemin stocké doit se résoudre à l'identique dans tout
conteneur qui le manipule.* Avant correction, l'API montait le corpus sur `/app/data`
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

Le durcissement mené depuis a porté sur la file d'analyses, bornée et relue au démarrage, sur
un disjoncteur vers le worker, une limitation de débit, la suppression logique, des index avec
recherche trigramme et une journalisation corrélée. L'un d'eux s'est retourné contre la
visionneuse : en affichant une série de 623 coupes, le plafond de 100 requêtes par minute a
produit 867 réponses 429, donc un masque incomplet et une erreur d'écran qui ne nommait rien.
Une protection dimensionnée pour des appels d'API ne convient pas à un transport d'images.

Le corpus compte 150 études, 195 séries et 148 patients distincts, dont 135 séries TSA, le
seul angioscanner utile. Ses 73 Go décompressés ne tiennent pas sur le disque : l'extraction se
fait donc en flux, une étude à la fois, et seule la série utile est conservée. La pointe
d'occupation reste ainsi d'environ 1 Go, quel que soit le nombre d'études traitées.

## Item 2 — La catégorisation pré-op / post-op

Le corpus se révèle étiquetable sans être pour autant apprenable. La jointure `CODES` fournit
la date d'intervention, et donc son étiquette à chaque étude ; c'est l'entraînement d'un
classifieur qui devient impossible, faute de positifs :

| Catégorie | Effectif |
|---|---|
| Pré-opératoire | 148 / 149 |
| Post-opératoire par les dates | 1 |
| Anatomie post-chirurgicale attendue (resténose, réintervention) | 4 |

Cinq cas contre 144 : aucun modèle ne s'entraîne sur un tel déséquilibre. L'item est donc
livré sous la forme d'une caractérisation descriptive du corpus, ce qui constitue en soi un
résultat — et un résultat qu'il était impossible de connaître avant la jointure.

## Item 3 — Morphologie et complications {#item-morphologie}

C'est l'item central du sujet, et celui dont le périmètre a le plus évolué.

### La jointure clinique

L'appariement par déduction ne fonctionne pas — testé sur 150 études contre 651 lignes, avec
`sexe identique` et `0 ≤ DI − StudyDate ≤ fenêtre` :

| Fenêtre | Candidat unique | Ambigu | Aucun |
|---|---|---|---|
| 7 jours | 22,0 % | 63,3 % | 14,7 % |
| 30 jours | 6,7 % | 91,3 % | 2,0 % |
| 60 jours | 0,7 % | 98,0 % | 1,3 % |

Élargir la fenêtre ne fait que dégrader le résultat. La clé manquait au raisonnement, non aux
données : la 24ᵉ et dernière colonne de l'Excel, `CODES`, contient le nom du dossier d'étude
DICOM et apparie 149 études sur 150, une pour une. Deux contrôles indépendants le confirment, là
où un appariement aléatoire donnerait 50 % — le sexe DICOM concorde avec la colonne de l'Excel
dans 137 cas sur 149 (91,9 %), et le scanner précède l'intervention dans 148 cas sur 149, avec
une médiane de 17 jours.

La leçon à en tirer n'est pas statistique. Nous avions listé les colonnes de l'Excel sans ouvrir
la dernière : avant de démontrer qu'une donnée manque, il faut inspecter chaque colonne.

### L'absence d'annotations

L'audit porte sur la totalité du corpus : les 150 archives ouvertes, la classe SOP lue sur
chacun des 138 008 fichiers DICOM.

| Famille recherchée | Ce qu'elle aurait apporté | Trouvé |
|---|---|---|
| RT Structure Set, Segmentation | contourages, masques d'entraînement | 0 |
| Presentation State | mesures tracées, annotations graphiques | 0 |
| Structured Report | NASCET saisi par le radiologue | 0 |
| Classes hors nomenclature attendue | un type d'objet imprévu | 0 |

Le dernier zéro compte autant que les autres : aucune classe inattendue n'apparaît, ce qui
écarte l'hypothèse d'un type d'objet auquel nous n'aurions pas pensé. L'Excel, de son côté, ne
contient aucune mesure d'imagerie.

### La méthode de calcul d'un diamètre

Le principe tient en une phrase : le diamètre d'une coupe est le double du rayon de la plus
grande sphère inscrite dans le masque en cette coupe. Une transformée de distance euclidienne,
`scipy.ndimage.distance_transform_edt`, rend pour chaque voxel du masque sa distance au fond le
plus proche, c'est-à-dire le rayon de la plus grosse bille qui tienne à cet endroit ; le maximum
sur une coupe donne le rayon cherché. Le calcul ne suppose aucune forme de section, ni cercle ni
ellipse — un bulbe carotidien n'est pas un disque, et une sténose excentrée l'est encore
moins.

L'unité, elle, vient du DICOM et non de la grille. La transformée reçoit `sampling=spacing`,
c'est-à-dire l'espacement réel des voxels. Privée de cet argument, elle compte en voxels, et sur
un volume anisotrope — 0,45 mm en plan pour 0,75 mm entre deux coupes — le nombre qu'elle rend
ne désigne plus aucune longueur. On retrouve là le premier défaut relevé dans l'état de l'art,
réduit à une ligne de code : un « diamètre » sans unité physique produit un NASCET dépourvu de
signification (figure 2).

![La transformée de distance sur une section. Au centre, avec `sampling` : chaque voxel porte sa distance au fond en millimètres, et le maximum donne le cercle inscrit. À droite, sans `sampling` : le même calcul rend « 6 », un nombre de voxels — la forme qu'il désigne dans le patient n'est pas un cercle, mais l'ellipse en pointillés](images/mesure-edt.png){width=72%}

Le passage en trois dimensions n'est pas un raffinement de confort. Un vaisseau cervical est
oblique et sa section axiale est une ellipse, si bien qu'une formule d'aires y lit un diamètre
trop grand : sur un fantôme de 6,00 mm incliné de 30°, elle rend 6,44 mm, soit +7 %, ce que la
géométrie prédit exactement puisque le grand axe vaut `D / cos 30°`. C'est le cinquième défaut
sous une autre forme, une formule d'aires appliquée à une coupe mesurant la coupe et non le
vaisseau. La sphère inscrite, contrainte par toute la frontière et non par le seul plan de
coupe, rend 5,91 mm sur ce même fantôme, contre 6,30 mm pour le cercle inscrit coupe par
coupe.

Restent à choisir trois positions, et non trois coupes au hasard. Le profil compte une valeur
par coupe quand le NASCET n'en demande que trois, que les définitions cliniques traduisent en
règles géométriques le long de l'axe. `D_distal` est la médiane sur le quart supérieur du
segment ; une médiane, parce qu'une référence saine ne doit pas dépendre d'une coupe aberrante.
`D_bulbe` est le maximum sous ce segment et `D_sténose` le minimum entre les deux. Lorsque
`D_sténose` tombe au plancher de résolution — deux voxels, soit la largeur d'un masque
interrompu — la mesure est refusée plutôt que de produire une sténose de 85 % issue d'un trou
(figure 3).

![Les trois diamètres, et les fenêtres où ils sont cherchés. À gauche le masque d'un fantôme, à droite le profil mesuré ; la courbe pointillée est le diamètre vrai du fantôme, que la mesure suit à moins d'un quart de millimètre](images/mesure-segments.png){width=56%}

Une dernière contrainte pèse sur ce calcul : il doit tenir dans la mémoire du worker. La
transformée rend un tableau `float64` de la taille de son entrée, soit 1,29 Go sur une série de
617 coupes en 512 × 512, pour une carotide qui occupe moins d'un centième du volume. Elle est
donc calculée sur la boîte englobante du masque, bordée d'une couche de fond. Le résultat n'est
pas seulement proche, il est identique : tout segment qui sort de la boîte traverse cette
couche, de sorte que le fond le plus proche d'un voxel du masque s'y trouve déjà. Sur un
vaisseau synthétique dans un volume de 200 × 512 × 512, le calcul demande 2,3 Mo et 0,04 s
contre 419 Mo et 11,44 s, pour un résultat identique au bit près, que le test compare au calcul
naïf sur le volume complet.

Le détail — complexité, biais de discrétisation, sensibilité du NASCET à un demi-millimètre,
et les questions que ce calcul appelle — est traité dans la documentation technique, dont ces
figures sont issues. Elles sont calculées et non dessinées : le script appelle les fonctions du dépôt
sur un vaisseau synthétique de diamètre connu.

### La chaîne de mesure et trois corrections silencieuses {#chaine-de-mesure}

La chaîne réduit la série au cou, segmente avec TotalSegmentator, extrait la ligne centrale
puis mesure les diamètres par sphère inscrite le long de l'axe. Trois défauts y ont été
découverts, tous silencieux : aucun ne levait d'erreur, et tous produisaient des chiffres
plausibles mais faux.

a) Le recadrage tombait parfois sur le crâne. Le critère retenait la *plus longue* plage sans
air intra-corporel ; or sur une étude du corpus, la plage du crâne compte 48 échantillons contre
44 pour le cou, et le volume se trouvait recadré sur le cerveau sans le moindre avertissement.
Le cou est désormais défini comme la première plage calme au-dessus des poumons, ce qui est une
contrainte anatomique et non une heuristique de longueur.

b) Le recadrage coupait l'artère à mesurer. La borne haute s'arrêtait au début des sinus,
alors que la carotide interne monte vers la base du crâne : sur 54 côtés examinés, le masque
touchait la dernière coupe du volume dans 50 cas. Comme `D_distal`, dénominateur du NASCET, se
prend sur le quart supérieur du profil, il tombait exactement à l'endroit de la coupure et tous
les pourcentages en étaient biaisés. La marge est passée de 10 à 40 mm.

c) Les diamètres proches d'un bord de masque étaient bornés par ce bord. La sphère inscrite
étant calculée en trois dimensions, son rayon près d'une extrémité se trouve limité par
l'extrémité elle-même plutôt que par le vaisseau, d'où un « diamètre » de 0,60 mm sur une artère
visiblement normale. Les coupes situées à moins de 3 mm d'un bord sont désormais déclarées non
mesurables et écartées, plutôt que rattrapées (figure 4).


L'effet se mesure sur une même série, analysée avant puis après les trois corrections ;
les deux côtés y changent de statut :

| Côté | Avant | Après |
|---|---|---|
| droite | NASCET 12,4 % | NASCET 11 % |
| gauche | non recevable — 0,60 mm au plancher de résolution | NASCET 59 %, sans avertissement |
| masque | touche la dernière coupe | 216–519 sur 616 — l'artère est entière |

![La règle des bords en z, sur un masque troué de quatre coupes. En pointillés rouges, la sphère inscrite seule : elle plonge à 1,50 mm au bord du trou, sur une artère intacte. En bas, les trois tableaux booléens qui décident des coupes déclarées non mesurables](images/mesure-bords-z.png){width=52%}

Un côté jusque-là rejeté comme artefact redevient mesurable. Ces corrections suppriment des
erreurs *mécaniques* sans pour autant rendre la mesure exacte : en l'absence de masque de
référence et de NASCET de radiologue, « plus mécaniquement juste » ne signifie pas « juste ».
La figure 5 situe ces contrôles dans la chaîne du worker.

![Traitement d'une série DICOM dans le worker : les quatre couches, et surtout les endroits où la chaîne refuse — série absente, aucun poumon vu, diamètre au plancher de résolution. Le même diagramme, avec ses notes explicatives, accompagne la documentation technique](diagrammes/rapport-worker-serie-dicom.png){width=86%}

### Les résultats de la mesure

`features.csv` couvre 134 des 135 études TSA : 122 mesurées, 11 en recadrage refusé et 1 sans
côté recevable. Le refus constitue ici une sortie normale de la chaîne, non un échec silencieux.

Le décompte impose de distinguer deux ensembles que nous avons longtemps confondus. Le corpus
compte 150 études, dont 135 portent une série TSA et sont donc mesurables ; 149 sont appariées
par `CODES`, 148 retenues comme liées, et 133 sont à la fois liées et mesurables. Un écart d'une
étude reste à trancher — la colonne `CODES` en apparie 149 quand le rapport de jointure n'en
retient que 148, soit un `CODE` sans dossier livré. Il n'affecte aucune conclusion, mais devra
être élucidé avant qu'un chiffre d'études « liées » ne serve de dénominateur.

### Les limites héritées des outils {#limites-outils}

La carotide primitive et la carotide interne proviennent de deux tâches TotalSegmentator
distinctes, exécutées à deux résolutions (1,5 mm et 0,75 mm) et entraînées séparément : rien ne
garantit qu'elles se rejoignent. Sur les mêmes 54 côtés, 37 présentent un trou à la jonction,
d'une à 92 coupes. À cela s'ajoute l'absence de classe pour la carotide externe, qui laisse le
modèle sans critère à la bifurcation (figure 6).

![Projection coronale d'une série du corpus : la carotide primitive (bleu) et la carotide interne (orange) viennent de deux tâches distinctes, et ne se rejoignent pas](images/bifurcation-coronale.png){width=26%}

## Item 4 — Le modèle de prédiction

Cet item n'a pas été commencé, et le rapport l'énonce plutôt que de le masquer :
`success_probability` et `complication_risk` sont écrits en dur, sous un badge « valeurs de
démonstration » à l'écran. Ce qui est en revanche établi, c'est lequel des deux modèles
envisageables est faisable. Le modèle clinique — âge, sexe, caractère symptomatique et technique
opératoire vers la complication à J30 — l'est, avec 651 lignes et 87 événements. Celui qui y
ajouterait la morphologie ne l'est pas : 149 études et 12 événements le laissent
sous-dimensionné.

Le critère d'évaluation est fixé d'avance, ce qui compte plus que le modèle : validation
croisée, ligne de base explicite à battre, AUC et rappel plutôt qu'exactitude — avec 13 %
d'événements, prédire toujours « pas de complication » atteint 87 % d'exactitude et ne sert à
rien.

## Item 5 — L'assistance au diagnostic {#item-assistance}

Le fonctionnement de bout en bout fait l'objet d'un contrôle automatique.
`integration_check.py` exerce une vingtaine de vérifications sur la stack reconstruite : le
30 août, 12 étaient au vert le matin, 19 sur 19 le soir une fois les sorties
écrites et les routes servies. Une série porte le même chemin dans l'API et dans le worker ; un
`POST /analysis` sur une série du corpus aboutit à `Completed`, le calcul revenant bien au
worker ML ; un chemin inexistant est refusé par un 422 ; Keycloak protège les routes. Le script
en compte une de plus depuis, si bien que le relevé est à rejouer avant d'en citer un état
(figure 7).

![Résultat d'une analyse : un NASCET par côté avec sa gradation, et sous chacun la réserve que la chaîne a émise — ici le masque interrompu à la bifurcation, qui explique pourquoi le minimum de diamètre ne doit pas être lu comme une sténose](images/screenshots/fin_analyse.png){width=58%}

Deux défauts que la relecture ne voyait pas ont bloqué ce résultat plusieurs jours.
`ExistsAsync` n'appelait que `File.Exists`, faux pour un répertoire, si bien que tout
`POST /analysis` sur une série du corpus rendait 404 ; et l'enregistrement par injection de
dépendances reconstruisait le client HTTP sans son `BaseAddress`, d'où 125 analyses en échec
sur « An invalid request URI was provided ».

La correction du masque se fait avec le médecin. Le décrochage à la bifurcation n'est pas
rattrapable au pinceau, puisqu'il s'agit d'un segment continu de 17 coupes d'un côté et de 14 de
l'autre. MedSAM2 est donc branché sur la visionneuse : un clic dans la lumière rend le masque de
la coupe, et l'invite se propage ensuite aux coupes voisines, ce qui revient à corriger dix-sept
coupes pour un seul geste. Sur les témoins, l'IoU s'établit à 0,75 et aucune coupe ne ressort
vide dans l'interruption (figure 8).

![MedSAM2 dans la visionneuse : le parcours guide le médecin, le clic est armé, et le segment où le masque s'écrira est rappelé avant le premier geste — « Écrit dans : Right carotid artery »](images/screenshots/viewer_medsam2.png){width=58%}

### La propagation en z : un prédicteur vidéo, et non une boucle d'invites {#propagation-z}

Un clic ne concerne qu'une coupe, et l'interruption en compte dix-sept. Propager est donc
nécessaire — mais la façon de le faire n'allait pas de soi, et c'est la décision de
conception la plus structurante de ce volet.

La solution la plus évidente est aussi la moins bonne. Appeler la segmentation en boucle sur
les coupes voisines, en reportant le point de l'une à l'autre, produit des invites
*indépendantes* : chacune repart de zéro et ignore que la coupe précédente contenait déjà le
même vaisseau. SAM2 propose au contraire un prédicteur vidéo, qui conserve une mémoire d'une
trame à l'autre. La profondeur $z$ y est traitée comme le temps l'est dans une vidéo, les coupes
successives d'un vaisseau étant les images successives d'un même objet qui se déforme
lentement.

Les deux approches ont été comparées sur une même interruption de dix-sept coupes, à partir du
même clic et avec le même plafond de propagation :

| | Boucle d'invites | Prédicteur vidéo |
|---|---|---|
| Gestes demandés au médecin | 14 | 1 |
| Plus grand saut d'aire entre deux coupes | 17 px | 14 px |
| Décroissance de l'aire le long du vaisseau | avec exceptions | monotone |

La boucle écrite à la main aurait donc produit un moins bon masque, pour plus de travail.

Seule la fenêtre utile est chargée. Lire les mille coupes d'une série pour n'en propager que
dix-sept reviendrait à payer la mémoire d'une analyse complète pour un simple geste de
correction. Le sens de propagation suit l'index de série : le médecin désigne « au-dessus » ou
« au-dessous » de la coupe qu'il regarde, ce qui est la seule indication qu'on ait à lui
demander. Le plafond a été fixé à 32 coupes voisines, de manière à couvrir la plus longue
interruption relevée (17 coupes) ; en deçà, la propagation s'arrêterait au milieu du défaut
qu'elle vise.

Le coût de cette propagation a été mesuré, et non estimé. Sur une même série, avec
déchargement de l'état vers le CPU :

| Fenêtre | Durée | Pointe mémoire du conteneur |
|---|---|---|
| 17 coupes | 14,4 s | — |
| 33 coupes (le plafond) | 28,7 s | 2,04 Go (1,18 au repos) |
| 33 coupes, machine chargée, via l'API | 104,7 s | 1,82 Gio sur 8 alloués |

Ces chiffres ont eu deux conséquences directes. Le délai du client .NET est passé de 60 s à
3 minutes : les 104,7 s l'auraient dépassé et l'API aurait abandonné une propagation que le
worker menait pourtant à bien. Le cumul avec une analyse ne passait pas davantage, 7,64 Gio plus
2,04 Go dépassant les 8 Gio du conteneur — c'est ce qui a motivé la mesure en une passe décrite
plus bas, qui ramène l'analyse à 1,02 Gio.

De là un verrou nommé, qui n'autorise qu'un seul travail lourd à la fois. Le refus porte le
nom de ce qui occupe effectivement la mémoire, faute de quoi un message annonçant toujours
« une analyse est en cours » mentirait dès qu'une propagation détient le verrou. Une analyse
patiente, parce qu'elle constitue le livrable clinique et ne doit pas échouer ; un geste de
correction est au contraire refusé immédiatement, le médecin préférant un refus lisible à une
requête qui reste en attente. Le code de retour est un 409 et non un 503 : le service
fonctionne, seul l'état du moment s'y oppose.

### Le verrou levé et ses conséquences

Le worker a longtemps servi un bouchon quelle que soit la série demandée, pour une raison de
packaging : la chaîne d'imagerie résidait dans `ml/tools/`, que le `Dockerfile` ne copie pas, de
sorte qu'en conteneur l'adaptateur de mesure se déclarait indisponible. Les cinq modules
concernés ont été déplacés dans `ml/imaging/`, que l'image copie. Les diamètres affichés
proviennent donc bien du DICOM, le bouchon ne subsistant que comme repli, et jamais
silencieusement : `resolve_measurer` signale dans `warnings` que la mesure réelle est
indisponible, ainsi que la raison.

Ce déplacement a ouvert la suite : le worker écrit le lot de sorties d'une analyse, le backend
sert les routes authentifiées qui l'exposent, et le masque corrigé dans la visionneuse revient
au worker pour être remesuré (figures 9 et 10).

![Le même masque avant et après réparation de la continuité — en rouge, les coupes rétablies](images/continuite-avant-apres.png){width=52%}

L'avertissement, lui, désignait un endroit introuvable. « Masque INTERROMPU sur 17,0 mm,
coupes 293–309 » : ces numéros étaient des indices du volume *recadré*, alors que la visionneuse
compte sur la série entière. Le recadrage commençant à l'indice 255, les coupes 293–309 du
rapport correspondent aux coupes 549–565 à l'écran, et un médecin qui suivait l'avertissement à
la lettre arrivait à huit centimètres du décrochage, sur du tissu sain. Plutôt que de traduire
les numéros à l'affichage, nous avons déplacé l'endroit où la phrase est *fabriquée* : la
segmentation rend les trous bruts, et la couche qui connaît le recadrage les formule en citant
les deux repères.

La remesure ne remplace pas la mesure d'origine, elle s'y ajoute. Chaque révision est déposée
sous un nom propre — `carotid_seg.rev1.dcm`, `rev2`, et ainsi de suite — de sorte que la mesure
machine demeure lisible à côté de celle du médecin. L'exigence est d'abord celle d'un dossier
médical, avant d'être un choix technique : il faut pouvoir établir qui a mesuré quoi, et quand.
Un côté que le médecin laisse vide est déclaré non mesurable avec son motif et n'est jamais
remplacé par l'ancienne valeur, une recopie silencieuse faisant passer une correction pour une
confirmation.

Encore fallait-il que la remesure soit aussi sévère que la mesure qu'elle corrige, ce qu'elle
n'était pas. Après une propagation, le seul retour consistait en un décompte — « écrit sur
17 coupes » — qui ne dit rien de la fermeture du décrochage, alors que c'est précisément ce que
le geste vise. La remesure ignorait par ailleurs le plancher de résolution appliqué par la
chaîne d'analyse : corriger un masque pouvait donc faire *apparaître* un chiffre là où la
machine s'était tue, le panneau présentant les deux côte à côte comme s'ils avaient passé les
mêmes contrôles. Ces contrôles sont désormais identiques des deux côtés, et le panneau affiche
l'écart à la mesure machine, un écart de deux points ne se lisant pas comme un écart de
trente.

Un incident a conduit à ajouter une garde. Après une correction MedSAM2 à gauche, la réserve
émise sur ce côté restait mot pour mot celle d'avant : 363 voxels avaient disparu à gauche et
étaient réapparus à droite, aux mêmes positions. L'écriture dans le labelmap ne vérifiait pas le
segment actif, si bien que le décrochage gauche restait ouvert et que le NASCET droit avait été
refait sur un masque contenant un fragment de l'artère opposée. La garde mise en place
n'interdit pas d'écrire à gauche : elle *saute* les voxels appartenant déjà à un autre segment,
écrit le reste, et rapporte combien ont été laissés et à qui. Le segment actif est en outre
devenu un choix explicite à l'écran, rappelé avant le premier clic.

![Corriger un masque au navigateur : le clic part au worker, MedSAM2 rend la coupe, et le masque corrigé revient se faire remesurer — la révision s'ajoute au masque machine au lieu de le remplacer, ce qui permet d'afficher l'écart entre les deux](diagrammes/rapport-revision-masque-navigateur.png){width=86%}

Un résultat de mémoire mérite d'être noté au passage : mesurer les deux côtés en une seule
passe, plutôt qu'un côté à la fois, fait tomber la pointe d'une analyse de 7,64 Gio à 1,02 Gio.
Traitée côté par côté, la série était rechargée et le recadrage refait à chaque appel, de sorte
que deux volumes cervicaux coexistaient en mémoire — assez pour faire tuer le worker dans ses
8 Gio.

---

# Bilan

## Les acquis

Trois résultats peuvent être considérés comme acquis. Une plateforme fonctionne, avec une
règle de chemins vérifiée en marche et non en lecture. Une jointure clinique a été établie puis
contrôlée deux fois, là où elle était réputée perdue. Une chaîne de mesure, enfin, produit des
millimètres, refuse ce qu'elle ne sait pas mesurer, fait sortir 122 études avec un NASCET et se
rejoue sur un masque corrigé à la main.

Ce à quoi tout cela sert, en dernière analyse, est du temps de médecin. Mesurer une sténose à
la main suppose de parcourir des centaines de coupes pour trouver l'endroit le plus serré, puis
de remonter chercher l'artère saine servant de référence — à chaque examen, pour chaque patient.
La chaîne rend ce chiffre en une passe, des deux côtés, assorti de ses réserves, et le médecin
valide ou corrige au lieu de chercher et de tracer. L'ordre de grandeur attendu est celui retenu
pour l'annotation, soit 10 à 15 minutes pour corriger un masque proposé contre 30 à 60 pour un
tracé *ex nihilo* ; il s'agit d'une estimation de planification, que nous n'avons pas
chronométrée. C'est sur ce terrain que le projet se juge : non pas remplacer le radiologue, mais
lui rendre la décision sans lui faire refaire le comptage. Le geste diagnostique lui-même reste
à chronométrer avec le médecin en charge du projet.

## Limites

Aucune mesure n'est validée à ce jour. Le corpus ne contient ni masque de référence ni NASCET
de radiologue : la mesure est mécaniquement plus juste qu'elle ne l'était, sans qu'on sache
qu'elle est juste, et la seule validation possible à ce stade est le contrôle visuel par le
médecin en charge du projet.

Une hypothèse ouverte pèse en outre sur la mesure elle-même : MedSAM2 semble segmenter la
lumière du vaisseau là où TotalSegmentator inclut la paroi. Si c'est le cas, un masque corrigé
et un masque machine ne mesurent pas la même chose et le NASCET s'en trouve biaisé. Elle est
relevée, non tranchée.

Le modèle de prédiction, enfin, n'est pas commencé : `success_probability` et
`complication_risk` restent écrits en dur sous un badge « valeurs de démonstration ». Trois
points attendent un arbitrage médical — les seuils de gradation, le sens de la colonne de sexe
(`0 = femme, 1 = homme` est une inférence) et les 12 lignes qui y discordent.

## Les travaux à venir, par ordre de dépendance

1. Trancher lumière contre paroi : MedSAM2 semble segmenter la *lumière* là où
   TotalSegmentator inclut la *paroi*, ce qui biaiserait le NASCET. Cela se tranche à l'œil,
   sur quelques coupes, avec le médecin — et rien de ce qui suit ne vaut tant que la question
   est ouverte.
2. Produire les annotations, en corrigeant dans la visionneuse des pseudo-labels
   TotalSegmentator. La boucle existe ; c'est le temps du médecin qui manque.
3. Entraîner le modèle clinique sur les 87 événements, avec sa ligne de base.
4. Livrer l'étude descriptive morphologie ↔ complications sur les 133 études liées et
   mesurables.
5. Rejouer le seeding sur une base propre : les corrections sont dans le code, mais le semeur
   s'arrête dès qu'un patient existe, et les lignes déjà en base ont été reprises à la main.

---

# Annexe --- Documentation technique {.unnumbered}

Chaque affirmation chiffrée de ce rapport est traçable dans la documentation technique qui
accompagne le dépôt : un rapport technique complet, avec ses diagrammes de séquence annotés ;
une étude des fonctions de mesure, de leur algorithmique et de leurs limites ; un état de l'art
de la segmentation, fichier par fichier ; un journal des décisions, chacune assortie de la
condition qui la ferait changer ; une *definition of done* par item du sujet ; deux notes sur
la correction de masque par MedSAM2 et sa propagation ; et un guide de prise en main.
