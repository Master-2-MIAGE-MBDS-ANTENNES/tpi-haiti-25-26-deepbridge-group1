# L'écran d'analyse et la visionneuse DICOM

Ce document décrit ce qui a changé dans `frontend/` : les défauts corrigés sur l'écran
d'analyse, la visionneuse Cornerstone3D construite sur `/viewer`, et les quelques
contraintes techniques qui ont dicté les choix. Il complète
[`frontend-fixtures.md`](frontend-fixtures.md), qui explique **comment** brancher le
frontend sur une analyse sans backend ; celui-ci dit **ce que le frontend en fait**.

| Brique | Avant | Après |
|---|---|---|
| `/analysis` | 756 lignes, un côté non mesuré disparaissait sans un mot | les deux côtés rendus, réserves affichées, aperçus, sorties |
| `/viewer` | 7 lignes : `/viewer — à build_dataset` | pile de coupes, MPR, outils, overlay, parcours |
| Imagerie | **aucune dépendance** | Cornerstone3D 5.8.2 |

---

## 1. Le défaut principal : l'écran mentait par omission

Un test navigateur mené sur les fixtures réelles a montré quatre choses, dans l'ordre de
gravité décroissante.

**1. Un côté non mesuré disparaissait.** Le rendu était gardé par un `&&` :

```tsx
{analysis.left_carotid && <StenosisGauge … />}
```

Quand la chaîne de mesure refuse un côté — ce qui est le cas de la carotide gauche du lot
de fixtures, dont le masque est interrompu à la bifurcation
([`continuite-masque.md`](continuite-masque.md)) — la carte ne rendait **rien**. Le médecin
voyait une seule jauge, sans indication qu'un côté manquait : visuellement indiscernable
d'un patient dont l'autre carotide serait saine. C'est l'erreur de lecture la plus coûteuse
que cet écran pouvait provoquer.

**2. Les réserves n'étaient affichées nulle part.** Le lot en produit deux, dont :

> D_sténose (0,60 mm) au PLANCHER DE RÉSOLUTION (≤ 1,10 mm, soit deux voxels) : c'est la
> signature d'un masque interrompu, pas d'une sténose. **Le NASCET calculé ici n'est pas
> recevable.**

Le champ `warnings` n'était ni dans le type `AnalysisResponse` ni rendu. Le chiffre
« 12 % » s'affichait donc seul, sans la phrase qui l'invalide.

**3. Des valeurs de remplissage passaient pour des prédictions.** `success_probability`
s'affichait « 84 % — Probabilité de succès opératoire ». Aucun modèle de risque n'est
entraîné : le worker produit ce nombre en dur.

**4. La progression était inventée.** `getActiveStage(elapsedMs)` faisait avancer cinq
étapes sur des seuils codés en dur — 1200, 4000, 6000, 7500 ms — calibrés sur le moteur de
démonstration, qui répond en 8 secondes. Sur une vraie inférence, qui se compte en minutes,
la barre affichait « Rapport LLM » pendant que la segmentation démarrait.

À quoi s'ajoutaient : un `catch` de polling vide (API tombée = écran qui tourne
indéfiniment), aucune image affichée alors que trois `preview_*.png` et un `report.html`
sont produits, et une liste de séries DICOM codée en dur.

---

## 2. Ce que fait l'écran d'analyse maintenant

**Les deux côtés sont toujours rendus.** Un côté non mesuré affiche « Non mesurée » sur un
fond neutre — pas une jauge à 0 % — avec la réserve qui le concerne, attribuée par lecture
du texte (`Côté left : …`). Même traitement dans la vue comparée.

**Les réserves sont dépliées au-dessus des mesures**, jamais derrière un « voir plus ».
Celles qui visent un côté précis sont répétées sous la jauge correspondante.

**Les indicateurs pronostiques portent une étiquette « valeurs de démonstration »** et une
phrase qui dit qu'ils n'ont aucune portée clinique et ne doivent pas être reportés dans un
dossier.

**L'avancement ne montre que ce que le serveur rapporte** : trois états lus sur `status`
(en file d'attente → traitement → terminée), une barre indéterminée pendant le traitement,
le temps écoulé réel, et la mention explicite que l'API ne détaille pas l'étape courante.
Les cinq étapes du worker restent listées, dans un repli, comme information descriptive.

**Trois échecs de polling consécutifs** font passer en erreur avec un bouton « Réessayer ».
Un hoquet réseau isolé ne déclenche rien.

**Les sorties sont affichées** : les aperçus en vignettes cliquables, un lien vers le
compte-rendu complet, un lien « Ouvrir dans le viewer » qui transporte l'identifiant
d'analyse, et les autres artefacts avec leur taille.

**Le catalogue de séries est sondé** sur `GET /dataset/series`. Si la route n'existe pas —
c'est le cas du backend .NET actuel — la liste locale de quatre séries reprend la main,
signalée par une pastille « liste locale ». Aucun message d'erreur : c'est l'état normal,
pas une panne.

### La vue comparée, et pourquoi elle ne peut pas trancher sur les fixtures

Le mode « comparer les deux » lance deux analyses sur la même série. Les colonnes étaient
identifiées par le `model_variant` renvoyé par le serveur — ce qui ne peut pas marcher : un
moteur qui n'a pas les poids finetunés répercute `base` pour les deux. Résultat, la garde
`baseAnalysis && tunedAnalysis` échouait et **plus rien ne s'affichait sous la barre de
progression** : exactement le défaut que cet écran devait éliminer.

Les colonnes sont désormais attribuées d'après le modèle **demandé**, retenu au lancement.
Et quand le départage reste impossible — le serveur de fixtures ne possédant qu'un seul lot,
il renvoie le **même identifiant** pour les deux analyses — l'écran le dit et retombe sur
l'affichage simple, avec toutes les mesures :

> Les deux analyses ont abouti, mais elles ne peuvent pas être attribuées à une colonne : le
> serveur leur a donné le même identifiant (`a1b2c3d4-…-000000000001`) — c'est le cas du
> serveur de fixtures, qui ne possède qu'un seul lot.

---

## 3. La visionneuse

`/viewer` était un fichier de sept lignes et `package.json` ne contenait que `next`,
`react`, `react-dom` et `keycloak-js` : il n'y avait pas d'intégration Cornerstone3D à
améliorer, il fallait la construire.

Dépendances ajoutées : `@cornerstonejs/core`, `tools`, `dicom-image-loader`, `adapters`,
`dcmjs` — plus `@babel/runtime`, que `adapters` importe sans le déclarer.

### Ce qu'elle fait

Deux dispositions, choisies dans la barre d'outils : **Axial** (la pile acquise, par
défaut) et **MPR** (les trois plans reliés). Dans les deux :

| Geste | Effet |
|---|---|
| Molette | coupe suivante / précédente |
| Bouton du milieu | déplacer |
| Bouton droit | zoomer |
| Bouton gauche | l'outil choisi : fenêtrage, zoom, déplacement, mesure, pinceau, gomme |

Préréglages de fenêtrage **Angio** (800/300), **Parties molles** (400/40), **Os**
(2000/400) — le premier est celui d'un angioscanner des troncs supra-aortiques, sans lequel
la lumière opacifiée est saturée. Bandeau d'information en surimpression : série, coupe
`n/total`, position `z` en millimètres, fenêtre et niveau, et un rappel « Images patient —
usage restreint ». Curseur de navigation sous l'image. Mesure de distance en millimètres
réels (vérifié : 71,1 mm sur une coupe cervicale).

Le fond est sombre — convention de lecture radiologique. Le reste de l'application ne
change pas de charte.

### Pile par défaut, volume à la demande

Le plan initial affirmait qu'un viewport « volume » était obligatoire pour l'overlay de
segmentation. C'est faux en Cornerstone 5 : le modèle de labelmap accepte une
représentation indexée par `imageIds` (`LabelmapSegmentationDataStack`), qui fonctionne sur
une pile.

L'écart compte : une série de ce corpus fait **1355 coupes de 512 × 512 en int16**, soit
**0,66 Gio** une fois chargée en volume, et rien ne s'affiche avant la fin du chargement.
Un viewport « stack » ne charge que la coupe affichée. La première image apparaît
immédiatement.

Le volume reste néanmoins nécessaire pour les reconstructions multiplanaires. Il est donc
chargé **à la demande**, quand le médecin bascule en MPR, et jamais à l'ouverture.

### Les trois plans (MPR)

La géométrie du corpus justifie la fonction plus qu'ailleurs. La série mesurée :

| Grandeur | Valeur |
|---|---|
| `PixelSpacing` | 0,551 × 0,551 mm |
| Pas entre coupes | **0,300 mm** |
| `SliceThickness` | 0,625 mm |

L'échantillonnage selon `z` est donc **plus fin que dans le plan d'acquisition** —
reconstruction chevauchante, habituelle en angioscanner. Le sagittal et le coronal ne sont
pas les images étirées d'un scanner en coupes épaisses : ils ont la même finesse que
l'axial. C'est d'ailleurs pourquoi le lot d'analyse produit déjà un `preview_coronal.png`.

Le mode MPR reprend la **disposition d'ITK-SNAP**, que plusieurs de nos utilisateurs
connaissent déjà. L'ordre des quadrants a été relevé sur une capture du logiciel, et non
supposé — ma première version plaçait le coronal en bas à gauche et le 3D en bas à
droite, c'est l'inverse :

| | gauche | droite |
|---|---|---|
| **haut** | Axial | Sagittal |
| **bas** | **3D** | Coronal |

Les trois plans sont reliés par un **curseur en croix**, bleu comme celui d'ITK-SNAP — le
vert par défaut de cornerstone se confond avec les calcifications sur un angioscanner
fenêtré en « os ». Chaque vue porte, sur ses bords, les **lettres d'orientation** (R/L,
A/P, S/I), sur son bord droit une **barre verticale de défilement**, et en bas à droite
son **compteur de coupe** avec un bouton « Ajuster », équivalent du *zoom to fit*.

La barre verticale n'est pas un ornement : elle situe la coupe dans la pile d'un coup
d'œil, ce qu'un compteur seul ne fait pas — sur 1354 coupes, « 678 » ne dit pas où l'on
est. C'est un `input[type=range]` retourné plutôt qu'une barre dessinée à la main : on
hérite du clavier, du glisser et du clic sur la piste sans les réécrire.

Deux repères complètent la vue :

- **La vignette de repérage**, en haut à droite, montre la coupe **entière** pendant que
  la vue principale est zoomée, avec un cadre ambre sur la portion visible. Sans elle, un
  zoom serré sur une carotide fait perdre le contexte : on ne sait plus de quel côté du
  cou on regarde. C'est un viewport miniature de plus par plan, non interactif — aucun
  coût mémoire, cornerstone partageant le volume entre viewports. Sa caméra suit la coupe
  de la grande vue mais garde l'échelle « vue entière », et le cadre se calcule en
  reportant les coins de la grande vue dans le repère patient puis sur la vignette.
- **La règle graduée** (`ScaleOverlayTool`), en vert comme celle d'ITK-SNAP. Elle vaut
  mieux qu'un facteur de zoom affiché : elle reste juste quelle que soit la taille de la
  fenêtre et se lit directement sur l'image.

L'intérêt clinique est immédiat sur ce corpus — **la vue coronale montre d'un coup d'œil
l'interruption du masque** dont parlent les réserves
([`continuite-masque.md`](continuite-masque.md)), là où la vue axiale ne la laisse voir
qu'en faisant défiler coupe après coupe.

Deux autres emprunts à ITK-SNAP :

- **L'inspecteur de curseur**, en haut du panneau latéral et actif dans les deux modes,
  dans l'ordre d'ITK-SNAP : position en voxels (x,y,z), **intensité en unités
  Hounsfield**, étiquette sous le curseur, puis le repère en millimètres. Sur un
  angioscanner, l'intensité est la valeur qui sépare une lumière opacifiée (~200-400 UH)
  d'une plaque calcifiée (> 600) ou d'un thrombus (~50) : un viewer qui ne la donne jamais
  oblige à juger au gris perçu, lequel dépend du fenêtrage choisi.
- **Le maillage 3D à la demande.** Comme le panneau 3D d'ITK-SNAP, le quadrant reste vide
  jusqu'à ce qu'on clique le bouton placé en bas à gauche — là où ITK-SNAP met « update ».
  La surface des deux carotides est alors calculée à partir du masque et affichée en 3D
  orientable.

Trois précautions dans l'implémentation :

- **Un second groupe d'outils.** Le curseur en croix veut le bouton gauche, que le groupe
  de la pile réserve à l'outil choisi. Deux groupes distincts évitent de reconfigurer
  toutes les liaisons à chaque bascule — et laissent le mode axial intact.
- **Le plafond de cache est relevé à 3 Go** avant de créer le volume. Le défaut de
  cornerstone, 1 Go, serait dépassé **sans erreur** par les 0,66 Gio du volume plus les
  coupes déjà en cache : l'éviction produirait un rendu partiel, pas un refus franc.
- **La pile n'est pas démontée**, seulement masquée. La remonter signifierait rejouer toute
  l'activation du viewport. Son conteneur est remesuré au retour, faute de quoi l'image
  reviendrait déformée.
- **Le maillage se fait attendre.** `addSurfaceRepresentationToViewport` rend la main avant
  que l'acteur ne soit dans la scène : la conversion masque → surface tourne dans un
  *worker*. Un recadrage immédiat visait une scène encore vide, et le maillage — pourtant
  calculé, cornerstone le confirmait dans la console — restait hors champ. Le code attend
  donc l'acteur avant de cadrer, avec une minute de budget : les dix secondes d'abord
  retenues faisaient conclure à un échec pendant que le maillage arrivait.
- **`CAMERA_MODIFIED` est émis sur l'élément du viewport**, pas seulement sur la cible
  globale. N'écouter que cette dernière laissait les compteurs de coupe figés pendant que
  l'image défilait : une barre qui bouge au-dessus d'un chiffre qui ment. Les deux sont
  désormais écoutés.
- **Le canevas doit être remesuré une fois la disposition stabilisée.** Deux choses la
  font bouger après l'activation des viewports : la bascule axial/MPR, et l'apparition de
  la barre de navigation sous l'image, qui retire une quarantaine de pixels. Le canevas
  restait alors plus haut que sa boîte — l'image revenait déformée et la règle graduée,
  placée « en bas de l'image », tombait hors du cadre visible. C'est ce qui l'a fait
  paraître absente alors qu'elle était bien dessinée dans le SVG.
- **La règle ne s'allume qu'une image affichée.** Elle s'initialise en lisant les coins de
  la vue ; sur un viewport encore vide elle crée une annotation sans points, et son rendu
  plante ensuite dans gl-matrix (`Cannot read properties of undefined`).
- **Les couleurs sont réaffirmées trois fois** : sur les coupes reconstruites, et sur la
  surface. Elles sont attachées au viewport et à la représentation, non à la segmentation ;
  sans ces rappels la carotide gauche sortait verte alors que la légende la donne en bleu.
  Pour la surface, les fixer ne suffit pas : un acteur surfacique prend sa couleur à la
  construction, et il faut déclarer la représentation modifiée pour qu'il se repeigne.

La segmentation suit : le masque est un labelmap de **pile**, converti une fois en labelmap
de **volume** (`convertStackToVolumeLabelmap`) puis ajouté aux trois vues, couleurs
comprises — les couleurs sont attachées au viewport, et sans ce rappel les reformations
reprendraient la palette par défaut, contredisant la légende du panneau.

La **retouche reste sur la vue axiale** : en MPR le bouton gauche pilote le curseur, et un
coup de pinceau porté sur le labelmap volumique ne serait pas reporté sur la pile. Les
boutons sont désactivés et le panneau dit pourquoi.

Le maillage impose une dépendance de plus, `@cornerstonejs/polymorphic-segmentation`, sans
laquelle cornerstone refuse toute conversion entre représentations. Son module WebAssembly
a demandé un réglage webpack : sa glue Emscripten récupère le `.wasm` par URL, et webpack,
en l'analysant comme un module WebAssembly, butait sur ses imports internes
(`Can't resolve 'a'`). Les `.wasm` sont donc traités en simples ressources.

> **Suite naturelle, non faite :** le MIP à épaisseur de dalle — ce que les radiologues
> vasculaires utilisent réellement pour juger une sténose. C'est un `setBlendMode` et un
> `setSlabThickness` sur les viewports qui existent maintenant.

### L'overlay de segmentation, et son prix

Le **DICOM SEG** (`carotid_seg.dcm`) est le seul artefact utilisable pour l'overlay. Les
masques NIfTI du lot sont exprimés sur le volume cervical **recadré** et ne s'alignent pas
sur la série complète ; le SEG, lui, référence ses coupes source par `SOPInstanceUID`. Il
pèse 34 Mo bruts mais environ 0,08 Mo une fois gzippé, ce que le serveur fait déjà.

Le chargement est **explicite, jamais automatique**. Pour construire le labelmap,
Cornerstone dérive la géométrie de chaque coupe référencée : elles doivent être en cache.
Le SEG en référence **517 sur 1355**, soit environ 270 Mo à lire. Déclencher cela tout seul
à l'ouverture serait une surprise coûteuse. Un bouton le propose, en annonçant le coût, et
une barre indique l'avancement (« Lecture des coupes référencées — 270 / 517 »).

Une fois chargé, le panneau **Segmentations** liste un segment par ligne : case de
visibilité, pastille de couleur, curseur d'opacité (défaut 50 %), et la réserve qui vise ce
côté. Les couleurs sont **imposées au rendu**, pas seulement affichées dans la légende :
la palette par défaut de Cornerstone ne correspond à rien, et une légende qui ment sur la
couleur d'un masque est pire qu'aucune légende.

### Le parcours

Panneau **Parcours**, en trois étapes qui portent leur état réel :

**① Modèle spécialisé** — le modèle réellement utilisé, les réserves émises, et un bouton
**« Analyser cette série »** : l'analyse se lance sans quitter le viewer, sur la série
affichée. Le dossier vient de l'analyse déjà ouverte ou du paramètre `?patient=` ; sans
l'un des deux le bouton reste éteint, une analyse sans dossier n'ayant nulle part où
s'attacher. À l'aboutissement, le masque est chargé **automatiquement** : le clic sur
« Analyser » vaut consentement à la lecture des coupes, ce qui n'est pas le cas à
l'ouverture de la page — d'où le bouton explicite dans l'autre sens.

> Le serveur de fixtures ne possède qu'un seul lot : une analyse lancée depuis une autre
> série renvoie quand même celui-là, et le viewer bascule alors sur la série que
> l'analyse couvre réellement. Le chargement du masque attend cette bascule — sans quoi
> il confrontait le SEG aux coupes de l'ancienne série et concluait, à tort, qu'il
> appartenait à une autre.

**② MedSAM2** — le worker expose désormais `GET /segment/status` et
`POST /segment/prompt`, relayés par le serveur de fixtures parce que le frontend ne parle
qu'à une seule origine. L'écran **sonde la disponibilité au chargement** et affiche le
motif exact quand elle manque — « poids absents : /data/models/medsam2.pt », « torch n'est
pas installé », « worker injoignable ». Un bouton qui échoue à tous les coups ne vaut pas
mieux qu'aucun bouton.

Trois choix de contrat, écrits avant le modèle :

- l'image passe **par référence** (chemin de série + `SOPInstanceUID`), jamais en pixels —
  quelques octets contre 500 000 pour une coupe ;
- l'invite et le masque sont en **coordonnées de la coupe**, pas de l'écran ;
- le masque rendu ne concerne **qu'une coupe**. SAM et ses dérivés médicaux travaillent
  coupe par coupe ; promettre un volume cohérent serait promettre ce que le modèle ne fait
  pas ([`annotation-3d.md`](annotation-3d.md)).

**③ Correction et validation** — deux outils, deux modes, parce que les données ne sont
pas au même endroit :

| Outil | Mode | Travaille sur |
|---|---|---|
| **Croissance de région** | MPR | le **volume** |
| Pinceau, gomme, annulation | axial | le masque de la **pile** |

La croissance de région (`RegionSegmentPlusTool`) est une aide réelle : un clic dans la
lumière, l'algorithme suit le contraste et s'arrête à la paroi. Sur un vaisseau opacifié
elle est efficace. **Ce n'est pas MedSAM2** — c'est un algorithme classique, sans modèle
appris — et l'écran le dit en toutes lettres, pour que personne ne croie l'étape ② faite.

La correction vit dans la session du navigateur : **aucune route ne permet de la renvoyer
au serveur**. Chaque outil reste éteint hors de son mode, avec la raison affichée.

---

## 4. Les routes qu'il a fallu ajouter au serveur de fixtures

Trois informations manquaient, sans lesquelles aucune visionneuse n'est possible sur cette
source. Elles sont ajoutées à [`ml/tools/fixture_server.py`](../ml/tools/fixture_server.py)
— **le seul fichier hors `frontend/` modifié** — et décrivent ce que le vrai backend devra
exposer.

**`GET /dataset/series/{id}/files`** — l'index des coupes. Le navigateur ne peut déduire ni
l'ordre d'empilement ni le rattachement d'un SEG :

- Les fichiers s'appellent `<préfixe>.<n>.dcm`. Le tri lexicographique donne
  `.1, .10, .100` : les coupes seraient mélangées. L'index trie sur
  `ImagePositionPatient[2]`, la position réelle.
- Le nom du répertoire de série n'est **pas** le `SeriesInstanceUID`. Ici le répertoire
  s'appelle `1.2.840.113619…` alors que l'en-tête porte `2.16.840.1.113669…`. Aucune
  correspondance n'est devinable côté navigateur.

L'index renvoie donc, par coupe, `{name, sop_instance_uid, instance_number, z}`, plus le
`series_instance_uid` de la série. Lire 1355 en-têtes prend un peu plus d'une seconde ; le
résultat est mis en cache.

**`series_instance_uid` sur `/dataset/series`** — pour la même raison.

**`source_series_uid` sur `AnalysisResponse`** — le lot du worker ne nomme pas sa série
source. Sans ce champ, « Ouvrir dans le viewer » ouvrirait une série au hasard et la
segmentation ne correspondrait à rien de ce qui est affiché. Le serveur de fixtures le
déduit du `ReferencedSeriesSequence` du SEG ; le vrai backend le connaît sans avoir à le
déduire, puisqu'il reçoit `dicom_path` dans la demande d'analyse.

---

## 5. Ne rien casser contre le backend actuel

Tout ce que la visionneuse consomme n'existe aujourd'hui que sur le serveur de fixtures.
Donc, sans exception :

- les nouveaux champs TypeScript sont **optionnels** (`warnings?`, `artifacts?`,
  `source_series_uid?`) ;
- `GET /dataset/series` est **sondé**, avec repli sur la constante locale ;
- une route absente masque la section avec un message explicite, jamais une erreur.

Branchée sur le backend .NET actuel, l'application se comporte exactement comme avant.
Vérifié en coupant le serveur de fixtures : repli sur la liste locale sur `/analysis`, et
sur `/viewer` un état vide qui nomme la route attendue, l'outil qui la sert et l'URL
interrogée — aucun écran blanc, aucune boucle de polling infinie.

---

## 6. Deux correctifs trouvés en testant

**Un saut de coupe faisait tomber la page.** `vp.setImageIdIndex(i)` rend une promesse qui
peut être rejetée quand la coupe visée n'est pas encore chargée
(`Cannot read properties of undefined (reading 'imageOrientationPatient')`). Sans `catch`,
le rejet remontait en erreur non gérée — pour un simple déplacement de curseur.

**Le pinceau faisait 25 mm de rayon** par défaut. Sur une carotide de 5 mm, un seul clic
recouvrait tout le cou. Ramené à 2 mm.

Un troisième correctif touche un fichier hors périmètre initial,
`KeycloakProvider.tsx` : le rafraîchissement de jeton appelait `logout()` dès que
`updateToken` échouait. Contre un Keycloak injoignable — le mode de développement décrit
dans [`comptes-de-test.md`](comptes-de-test.md) — l'application se déconnectait donc toute
seule **toutes les 60 secondes**. Le rafraîchissement ne s'exécute plus que sur une session
authentifiée.

---

## 7. Ce qui n'est pas fait

**L'export du masque corrigé.** Il était prévu. `generateSegmentation` de
`@cornerstonejs/adapters` attend une géométrie de volume, pas la pile utilisée ici, et je
n'ai pas voulu livrer un export non vérifié : un fichier DICOM SEG mal formé serait pire
que pas d'export du tout. L'annulation, elle, est en place. La correction reste donc
consultable à l'écran mais non exportable.

**`/reports`** reste un fichier de sept lignes, hors du périmètre demandé.

**MedSAM2 lui-même** n'est pas branché : les poids ne sont pas dans le dépôt — ils pèsent
plusieurs centaines de mégaoctets — et torch n'est pas installé dans le worker. Le contrat
et le relais existent ; il ne manque que le modèle. `MEDSAM2_WEIGHTS` désigne où le
déposer.

---

## 8. Vérification

```bash
# 1. Compilation
cd frontend && npm run build && npx tsc --noEmit

# 2. Fixtures — port 8010, parce que Docker occupe déjà 8000 en IPv6
ml/tools/.venv/bin/python ml/tools/fixture_server.py --port 8010

# 3. Frontend branché dessus
NEXT_PUBLIC_API_URL=http://127.0.0.1:8010 \
NEXT_PUBLIC_KEYCLOAK_URL=http://keycloak.invalid \
  npm run dev
```

> `localhost` se résout d'abord en IPv6, où Docker écoute : utiliser `127.0.0.1`, sans quoi
> les requêtes n'atteignent jamais le serveur de fixtures. Et `keycloak.invalid` rend
> Keycloak injoignable, ce qui fait rendre l'application sans utilisateur.

Ce qui a été vérifié dans un navigateur, contre les fixtures :

| Point | Résultat |
|---|---|
| Côté gauche non mesuré | « Non mesurée » + la réserve, au lieu de rien |
| Réserves | visibles sans interaction |
| Pronostics | étiquetés « valeurs de démonstration » |
| Aperçus et sorties | les trois PNG et les liens s'affichent |
| Comparaison de modèles | départage impossible **expliqué**, mesures affichées |
| Viewer | série 1355 coupes, molette, curseur, préréglages |
| MPR | grille 2×2 (axial, sagittal / 3D, coronal), curseur bleu, lettres d'orientation |
| Repères | lettres d'orientation, barre verticale, vignette de repérage, règle graduée |
| Défilement | glisser la barre change la coupe **et** le compteur (678 → 1101 sur 1354) |
| Analyse depuis le viewer | lancée sur la série affichée, bascule de série, masque chargé seul |
| Croissance de région | un clic dans la lumière élargit le masque de la carotide gauche |
| Sonde MedSAM2 | affiche le motif exact : « worker ML injoignable sur 127.0.0.1:8001 » |
| Masque en MPR | reporté sur les trois vues, couleurs conformes à la légende |
| Inspecteur | position, voxel et densité en UH sous le curseur, dans les deux modes |
| Maillage 3D | les deux carotides reconstruites, orientables, aux bonnes couleurs |
| Mesure | 71,1 mm sur une coupe cervicale |
| Overlay | les deux carotides aux bons endroits, couleurs conformes à la légende |
| Visibilité / opacité | masquer un segment le retire de l'image |
| Pinceau et annulation | trait fin posé puis retiré, masques intacts |
| Serveur coupé | repli sur la liste locale, message explicite, aucun écran blanc |
| Non-régression | `/patients` inchangé |

---

## 9. Fichiers

Chemins relatifs à `frontend/src/`, sauf mention contraire.

| Fichier | Nature |
|---|---|
| `app/analysis/page.tsx` | modifié — sections 1 et 2 |
| `services/api.ts` | modifié — types optionnels, routes dataset, `apiUrl()` |
| `app/viewer/page.tsx` | réécrit — import client seul |
| `components/viewer/DicomViewer.tsx` | nouveau — moteur, outils, bandeau |
| `components/viewer/SegmentationPanel.tsx` | nouveau — SEG, visibilité, opacité |
| `components/viewer/WorkflowPanel.tsx` | nouveau — le parcours en trois étapes |
| `components/viewer/InspectorPanel.tsx` | nouveau — inspecteur de curseur |
| `lib/cornerstone/init.ts` | nouveau — init idempotente, deux groupes d'outils |
| `components/ui/index.tsx` | nouveau — primitives extraites de l'existant |
| `types/dcmjs.d.ts` | nouveau — `dcmjs` n'a pas de déclarations |
| `components/KeycloakProvider.tsx` | modifié — déconnexion automatique |
| `frontend/next.config.mjs` | modifié — codecs WebAssembly du décodeur |
| `ml/tools/fixture_server.py` | modifié — index des coupes, UID de série, relais `/segment/status` |
| `ml/app/main.py` | modifié — contrat `/segment/prompt` et `/segment/status` |

Non touchés : `backend/`, `layout.tsx`, `NavLinks.tsx`, `UserMenu.tsx`, `HeroSlider.tsx`,
`patients/**`, `DicomUploadModal.tsx`.

### Un détail de configuration

Les décodeurs WebAssembly de `@cornerstonejs/dicom-image-loader` sont compilés par
Emscripten : leur glue JavaScript teste la présence de `fs` et `path` pour savoir si elle
tourne sous Node. Ces branches sont mortes dans un navigateur, mais webpack tente quand
même de les résoudre et le build échoue. D'où le `resolve.fallback` dans
`next.config.mjs` — c'est le point de friction connu de cette intégration sous Next.

---

## Régénérer les versions LaTeX et PDF

```bash
cd docs
pandoc frontend-viewer.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="L'écran d'analyse et la visionneuse DICOM" \
  -V subtitle="ce qui a changé dans frontend/, et les contraintes qui l'ont dicté" \
  -V author="DeepBridge 25/26" -V date="22 août 2026" \
  --syntax-highlighting=tango -o frontend-viewer.tex
xelatex frontend-viewer.tex && xelatex frontend-viewer.tex
```

> XeLaTeX **efface sans erreur** un caractère absent de la police. Le préambule mappe
> `→ ↔ ≤ ≥ ×` pour cette raison. Après toute compilation, relire le PDF — un code de
> retour nul ne prouve rien.
