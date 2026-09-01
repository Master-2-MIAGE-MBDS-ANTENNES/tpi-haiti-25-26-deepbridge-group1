# Propagation en z — le chantier B, et comment il a été fait

> **Ce que ce document est :** le compte rendu du **chantier B** de
> [`medsam2-suite.md`](medsam2-suite.md). Ce document-là dit ce qu'il fallait régler avant
> de l'ouvrir ; celui-ci dit ce qui a été construit, ce que cela coûte, et ce qui a été
> mesuré.
>
> **Ce qu'il ne décrit pas :** la qualité du modèle à la bifurcation. Elle est jugée au §1
> de `medsam2-suite.md` — IoU 0,75 sur les témoins, aucune coupe vide dans l'interruption —
> et c'est ce verdict qui autorisait ce chantier. Rien ici ne le rejoue.

---

## 1. D'où part ce travail

Le décrochage du masque de TotalSegmentator à la bifurcation n'est pas un accident isolé :
c'est un **segment continu de coupes**. Relevé sur l'analyse `790b617c`, il fait
**17 coupes d'un côté et 14 de l'autre**.

Corriger cela au clic, c'est donc cliquer dix-sept fois dans la lumière du même vaisseau,
en faisant défiler entre chaque. Le geste est correct, le résultat est correct, et il est
assez pénible pour que personne ne le fasse en routine. Un outil de correction qu'on
n'utilise pas ne corrige rien.

**Deux préalables de `medsam2-suite.md` sont tranchés ici, et non contournés :**

| Question laissée ouverte | Réponse retenue |
|---|---|
| §2 — *une invite pendant une analyse : refuser, mettre en file, ou accepter la lenteur ?* | **Refuser avec un motif**, en 409, et le motif nomme le détenteur (§2 ci-dessous) |
| §4 — *le prédicteur vidéo pourrait rendre B plus simple, voire le remplacer* | **Il le remplace.** Mesuré contre une boucle d'invites (§4 ci-dessous) |

L'ordre n'est pas libre : **l'arbitrage mémoire vient avant la propagation**. Celle-ci coûte
deux gigaoctets, et le worker en avait déjà huit au plafond pour une analyse mesurée à 7,65.
Livrer la propagation sans l'arbitrage, c'était livrer un bouton qui fait tuer l'analyse
d'un confrère.

---

## 2. Le préalable — un seul travail lourd à la fois, et il dit lequel

Un verrou existait déjà, mais il ne connaissait qu'un seul détenteur : *une analyse est en
cours*. Il refusait les invites pendant une analyse, et rien pendant une propagation.

`heavy_work` ([`ml/app/main.py:75`](../ml/app/main.py)) le remplace. C'est un gestionnaire
de contexte qui **porte le nom du détenteur avec le verrou** :

```python
with heavy_work("une propagation MedSAM2", wait=False):
    return _segment_propagate(req)
```

Deux décisions y sont prises, et toutes deux sont visibles par le médecin :

- **`wait=True` pour l'analyse, `wait=False` pour les gestes de correction.** L'analyse est
  le livrable clinique : elle patiente plutôt que d'échouer. Le médecin, lui, préfère un
  refus immédiat et lisible à une requête qui pend une minute sans rien dire.
- **409 et non 503.** Le service marche ; c'est l'état du moment qui s'y oppose. Un 503
  ferait croire à une fonction absente et enverrait chercher la mauvaise cause — d'autant
  que 501 signifie déjà, sur ces mêmes routes, *MedSAM2 n'est pas installé*.

Le nom est porté parce que le refus l'affiche. Un message qui dirait toujours « une analyse
est en cours » mentirait dès qu'une propagation tient la mémoire.

**Le verrou est PRIS, et pas seulement consulté.** L'ancienne forme testait
`_ANALYSIS_RUNNING.locked()` puis lançait l'inférence : entre le test et l'appel, une
analyse pouvait démarrer. Un clic coûte peu, mais le tenir protège aussi l'analyse qui
arriverait au milieu.

L'arbitrage est décidé **dans le worker et pas dans l'API**, parce que c'est ce processus
qui détient la mémoire. L'API connaît l'état des analyses en base, mais entre sa
vérification et son appel, la même course se rejoue.

---

## 3. La fenêtre, et rien qu'elle

`load_slice_window` ([`ml/imaging/slice_prompt.py:174`](../ml/imaging/slice_prompt.py))
lit la coupe d'invite et ses `slice_count` voisines, dans le sens demandé. **Seule la
fenêtre est lue** : une série cervicale compte plus de mille coupes, et charger le volume
entier pour en propager dix-sept ferait payer la mémoire d'une analyse complète pour un
geste de correction.

Le sens de propagation est celui de **l'index de série** — l'ordre exact dans lequel le
viewer fait défiler. Le médecin propage donc dans le sens où il fait défiler, et non dans
un ordre de fichiers qu'il ne voit pas. Ce n'est délibérément **pas** une orientation
anatomique : le décrochage est d'un côté ou de l'autre de la coupe où il se trouve, et
c'est la seule chose qu'il ait besoin de désigner.

**Le plafond est à 32** (`MAX_PROPAGATION_SLICES`), le défaut à 16. Le plafond doit
couvrir l'interruption la plus longue relevée — 17 coupes — sinon la fonction s'arrête au
milieu du défaut qu'elle vise ; et il doit rester loin des 1 230 coupes de la série, sans
quoi l'état d'inférence grandirait avec la fenêtre demandée. C'est lui qui borne la pointe
mémoire mesurée au §5.

---

## 4. Le prédicteur vidéo, et non une boucle d'invites

C'est la décision de conception de ce chantier, et elle n'allait pas de soi : la façon
évidente de propager, c'est d'appeler `/segment/prompt` en boucle sur les coupes voisines,
en reportant le point d'une coupe à l'autre. Elle a été écartée.

SAM2 porte un **prédicteur vidéo** (`build_sam2_video_predictor_npz`), qui garde une
mémoire d'une trame à l'autre. Des invites indépendantes repartent de zéro à chaque coupe :
elles ne savent pas que la coupe précédente contenait le même vaisseau.

**Mesuré sur l'interruption gauche de l'analyse `790b617c`**, contre une correction au clic
coupe par coupe :

| | Boucle d'invites | Prédicteur vidéo |
|---|---|---|
| Gestes du médecin | 14 | **1** |
| Plus grand saut d'aire d'une coupe à l'autre | 17 px | **14 px** |
| Décroissance de l'aire | avec exceptions | **monotone, sans exception** |

Écrire la propagation à la main aurait produit moins bien, pour plus de travail.

**Le prix à payer est un prétraitement refait à la main.** La variante NPZ met de côté le
`load_video_frames` de SAM2, qui lisait un dossier de JPEG ; `init_state` reçoit donc la
pile déjà prête, et `_as_frames`
([`ml/models/medsam2.py:148`](../ml/models/medsam2.py)) doit refaire à l'identique ce que
SAM2 faisait — mise à l'échelle du modèle, division par 255, normalisation ImageNet. Les
constantes sont **recopiées et non importées** : elles sont des valeurs par défaut
d'arguments chez SAM2, donc pas une constante publique sur laquelle s'appuyer. Une
normalisation différente ne lève aucune erreur — elle dégrade le masque en silence.

**Deux prédicteurs, deux politiques de cycle de vie, à l'opposé l'une de l'autre :**

- Le prédicteur **d'image** est résident. Il sert des clics de 1,8 s enchaînés sur la même
  coupe ; le recharger à chaque fois se verrait à l'écran.
- Le prédicteur **vidéo** n'est pas gardé. La propagation est rare et dure une demi-minute,
  si bien que les secondes de chargement s'y noient — tandis que son état d'inférence, lui,
  pèse le gigaoctet. Dans un conteneur de 8 Go, ce qui est rare doit rendre sa mémoire.
  `reset_state` puis `gc.collect()` sont appelés dans un `finally`, et non laissés au
  prochain passage du ramasse-miettes : c'est ce qui permet à une analyse de démarrer juste
  après.

---

## 5. Ce que la propagation coûte — mesuré, pas estimé

Sur l'analyse `790b617c`, `offload_video_to_cpu` et `offload_state_to_cpu` activés :

| Fenêtre | Durée | Pointe du conteneur |
|---|---|---|
| 17 coupes | 14,4 s | — |
| 33 coupes (le plafond) | 28,7 s | **2,04 Go** (contre 1,18 au repos) |

Soit environ **une seconde par coupe machine au repos, jusqu'à 3,9 s machine chargée**.

**Recoupé le 1er septembre**, sur la même série, *pendant qu'une reconstruction d'image
Docker occupait la machine* — c'est-à-dire dans le pire cas décrit ci-dessus :

| Fenêtre | Durée | Par coupe |
|---|---|---|
| 9 coupes, worker direct | 14,1 s | 1,6 s |
| 9 coupes, **par l'API .NET** | 40,9 s | 4,5 s |
| 33 coupes (le plafond) | **104,7 s** | 3,2 s |

Pointe du conteneur relevée à **1,82 GiB** sur les 8 alloués, pour un repos à 1,50 — plus
haut que le 1,18 de la première mesure, parce que le prédicteur d'IMAGE était resté
résident après les invites qui précédaient. Les deux mesures s'accordent sur ce qui compte :
la propagation ajoute ~0,3 à 0,9 Go, et c'est l'analyse à 7,65 Go qui rend l'addition
impossible.

Ces chiffres valident le délai de 3 minutes plutôt qu'ils ne l'illustrent : **104,7 s
auraient dépassé l'ancien délai de 60 s**, et l'API aurait abandonné une propagation que le
worker menait à bien.

Deux conséquences ont été tirées de ces chiffres :

- **Le délai du client .NET passe de 60 s à 3 minutes**
  ([`DependencyInjection.cs`](../backend/DeepBridge.Infrastructure/DependencyInjection.cs)).
  Le *même* client relaie l'invite et la propagation : le délai est celui du plus long des
  deux appels, sans quoi la propagation s'interromprait côté API alors que le worker
  travaille encore.
- **L'addition avec une analyse ne passe pas** : 7,65 + 2,04 dépasse les 8 Go du conteneur.
  D'où l'arbitrage du §2, et d'où le fait qu'il vienne en premier.

---

## 6. Enregistrer une correction propagée

**La bonne nouvelle est qu'il n'y avait rien à écrire.** La propagation écrit dans le
**même labelmap** que le pinceau et que le clic, et `exportLabelmapAsSeg`
([`frontend/src/lib/cornerstone/segRevision.ts`](../frontend/src/lib/cornerstone/segRevision.ts))
exporte le labelmap **entier**, pas la coupe courante. Dix-sept coupes propagées partent
donc dans le DICOM SEG comme dix-sept coupes peintes à la main, et
`POST /segment/revision` les remesure sans savoir d'où elles viennent. C'est le bénéfice
d'avoir un seul masque de travail plutôt qu'un par outil.

**La mauvaise nouvelle attendue n'a pas eu lieu.** Le garde-fou de `segRevision.ts:117`
exige exactement deux segments distincts, et il refusait sur les données réelles au
30 août : la conversion pile → volume aplatissait les valeurs de segment, l'export ne rendait
qu'un segment étiqueté « Left carotid artery » contenant les deux carotides fusionnées, et
le worker mesurait deux fois le même masque — diamètres presque doublés, 3,05 → 5,90 mm des
deux côtés. Le refus était **volontaire** : un NASCET faux présenté comme une correction de
médecin est la pire défaillance possible de ce projet.

**Rejoué au navigateur le 1er septembre, sur l'analyse `a33501a0`, il ne refuse plus.**
Après une propagation de 17 coupes, *Enregistrer la correction et remesurer* a déposé
`carotid_seg.rev1.dcm` (35 Mo) et sa provenance, et rendu :

```
Droite : NASCET 11 % (machine 11 %, écart 0 pt)
Gauche : NASCET 59 % (machine 59 %, écart 0 pt)
```

Deux segments distincts, donc, et deux mesures distinctes. L'écart nul est cohérent avec ce
qui a été corrigé : la propagation n'a ajouté que 211 pixels à un masque qui couvrait déjà
le vaisseau, ce qui ne déplace aucun diamètre.

> **Ce que cela ne prouve pas.** L'observation du 30 août portait sur une autre analyse, et
> rien n'a été changé entre-temps qui explique le revirement : la cause du repli à un seul
> segment n'est donc **pas identifiée**, elle est seulement non reproduite ici. Le garde-fou
> reste en place — c'est lui qui fera la différence si le défaut revient, et c'est
> exactement à cela qu'il sert.

---

## 7. Le trajet complet, de bout en bout

```
clic dans la lumière      DicomViewer.inviter        -> POST /segment/prompt
   |                          retient le clic réussi
   v
↑ / ↓ « coupes voisines » DicomViewer.propager:704   -> POST /segment/propagate  (.NET)
                                                     -> POST /segment/propagate  (worker)
                                                        load_slice_window
                                                        propagate_slices
   <- masques RLE, un par coupe atteinte
   writeMasksToSlices  -> labelmap  -> export SEG -> POST /segment/revision
```

Trois règles tiennent ce trajet, et chacune corrige une erreur qui ne se serait pas vue :

- **Les masques sont désignés par leur `SOPInstanceUID`, jamais par un rang.** Le rang
  obligerait le navigateur à refaire l'arithmétique de la fenêtre du worker ; une
  divergence d'un cran décalerait tous les masques sans lever d'erreur.
- **Les coupes non atteintes sont OMISES, pas rendues vides.** Un masque vide effacerait ce
  que le médecin a déjà corrigé sur cette coupe.
- **Le chemin de la série vient de l'analyse, pas du navigateur.** Même règle que
  `/segment/prompt` : le client désigne une analyse, jamais un chemin sous `/data`.

### Le défaut que seul le navigateur pouvait montrer

Éprouvée au navigateur le 1er septembre, la propagation a d'abord rendu ceci :

> **0 pixels ajoutés sur 0 coupes** — *17 coupes segmentées mais non écrites : la
> segmentation chargée ne les référence pas.*

Le worker travaillait, les dix-sept masques arrivaient, et le navigateur les jetait tous.
La cause était dans la déclaration de la segmentation, à un endroit sans rapport apparent :
`SegmentationPanel.tsx` appelait `addSegmentations` avec les `imageIds` du labelmap **et
rien d'autre**. Cornerstone retombe alors sur `layer.referencedImageIds ?? imageIds` et clé
sa table de correspondance par les imageIds DU LABELMAP ; toute recherche partant d'une
coupe source rendait `undefined`.

Le clic simple y échappait — il passe par le viewport
(`getCurrentLabelmapImageIdForViewport`), pas par cette table. La propagation, elle, n'a que
cette table : c'est la première fonction du viewer à en dépendre, et c'est elle qui a
révélé l'omission.

Le correctif tient en un champ, `referencedImageIds`, déjà calculé dix lignes plus haut pour
charger les coupes en cache. L'ordre est le bon sans arithmétique : l'adaptateur construit
`labelMapImages[i]` depuis `referencedImageIds[i]`, dans la même boucle
(`labelmapImagesFromBuffer.js:493`). Après correction, le même geste rend **211 pixels
ajoutés sur 17 coupes**, sans coupe ignorée.

**Aucun test unitaire ne pouvait attraper cela** : il vit dans l'état interne de
Cornerstone, entre deux appels de bibliothèque qui réussissent tous les deux.

Le champ tient aussi **après un enregistrement**, ce qui ne se devinait pas : l'export
appelle `convertStackToVolumeLabelmap`, et rien ne disait que la correspondance survivrait à
la bascule du labelmap en volume. Éprouvé le 1er septembre — clic, propagation
(202 px / 17 coupes), enregistrement, puis **seconde propagation sur le labelmap devenu
volume : 266 px / 17 coupes, aucune coupe ignorée**. `referencedImageIds` vit sur la partie
PARTAGÉE de la donnée de labelmap, celle que les deux formes ont en commun ; c'est ce qui le
fait survivre.

Côté interface, l'écriture des dix-sept coupes est **groupée** : un seul rafraîchissement,
et un seul « Tout annuler ». Défaire dix-sept coupes en dix-sept clics obligerait le médecin
à revenir en arrière aussi péniblement qu'il aurait avancé sans cette fonction.

Les coupes rendues par le modèle mais **hors du masque de travail** sont comptées et
affichées (*« n coupes segmentées mais non écrites »*). La propagation dépasse volontiers la
plage cervicale que la segmentation couvre ; s'arrêter à la première serait pire que
d'écrire les autres, mais le taire laisserait croire que la plage demandée a été couverte.

---

## 8. Ce qui reste ouvert

| | Sujet |
|---|---|
| 1 | **La cause du repli à un seul segment à l'export** (§6). Non reproduite le 1er septembre, non expliquée pour autant. Tant qu'on ne sait pas ce qui la déclenche, on ne sait pas non plus quand elle reviendra. |
| ~~1 bis~~ | ~~**La reconstruction de l'image `ml` n'aboutit plus.**~~ **Réglé le 1er septembre** — voir le Dockerfile : MedSAM2 s'installe à part et sans isolation de build, et pip a désormais 120 s de délai et dix reprises. La couche est passée de trois échecs consécutifs (1 414 s, 1 230 s, 629 s) à **570,9 s et une image complète**, au contenu identique à l'octet près. |
| 2 | **Le repliement des deux côtés dans `AnalyzeCarotid`.** `mem_limit: 8g` rend la panne attribuable ; elle ne la corrige pas. La mesure recharge la série et refait le recadrage à chaque côté. |
| 3 | **La file .NET lance sans plafond.** Le worker refuse proprement en 409, mais rien n'empêche l'API d'empiler les demandes. |
| 4 | **Aucune évaluation quantitative de la propagation** contre une vérité terrain. Les chiffres du §4 comparent deux façons de corriger, ils ne disent pas si le contour est juste. Le corpus ne porte aucune étiquette — c'est le constat de `audit_annotations.py`, et il n'a pas bougé. |

## Voir aussi

- [`medsam2-suite.md`](medsam2-suite.md) — le plan dont ce document est le chantier B,
  et la mesure du modèle à la bifurcation qui l'autorisait
- [`medsam2-correction.md`](medsam2-correction.md) — le clic, les poids, le prédicteur
- [`annotation-3d.md`](annotation-3d.md) — *SAM corrige, Slicer produit les étiquettes*
- [`continuite-masque.md`](continuite-masque.md) — la mesure du décrochage à la bifurcation
- [`decisions.md`](decisions.md) §11 — les poids ne sont pas dans l'image
