# Activer MedSAM2 dans le viewer, pour corriger avec le médecin

> **Ce que ce document décrit :** comment brancher MedSAM2 sur la visionneuse pour que le
> médecin reprenne un masque à la souris, coupe par coupe, guidé par des points.
>
> **Ce qu'il ne décrit pas :** la production des étiquettes d'entraînement. La ligne de
> partage est déjà tranchée dans [`annotation-3d.md` §8](annotation-3d.md) — *SAM corrige,
> Slicer produit les étiquettes* — et rien ici ne la déplace.

---

## 1. Pourquoi MedSAM2, et à quelle place exactement

TotalSegmentator segmente **un volume** et se trompe de façon reproductible : le masque de
la carotide interne décroche à la bifurcation, sur quelques millimètres. C'est visible dans
le panneau du viewer, capture à l'appui — *« masque INTERROMPU sur 5,1 mm (coupes
293–309) »*.

Corriger cela au pinceau, coupe par coupe, est faisable mais long. MedSAM2 fait exactement
ce qui manque : **un clic dans la lumière du vaisseau, un masque de coupe en retour.**

Trois outils cohabitent alors dans l'étape 3 du viewer, et il faut les distinguer, car ils
n'ont ni le même coût ni la même fiabilité :

| Outil | Où il tourne | Ce qu'il sait faire |
|---|---|---|
| **Croissance de région** | dans le navigateur | suit le contraste depuis un clic ; sans modèle appris, bon sur un vaisseau opacifié, perdu dès que la paroi est floue |
| **MedSAM2** | dans le worker | modèle appris sur de l'imagerie médicale ; tient là où le contraste seul échoue |
| **Pinceau / gomme** | dans le navigateur | le dernier mot du médecin, toujours |

MedSAM2 **ne mesure aucun diamètre** et ne remplace pas TotalSegmentator. Il sert la
correction humaine — et, par ricochet, prépare les étiquettes qui manquent.

---

## 2. État des lieux — ce qui existe déjà

La bonne nouvelle est que la plomberie est posée. Le contrat a été écrit avant le modèle,
et il a survécu.

| Élément | État | Où |
|---|---|---|
| Route worker `POST /segment/prompt` | **existe**, répond 501 | `ml/app/main.py:226` |
| Schémas requête/réponse (points, boîte, RLE) | **existent** | `ml/app/main.py:169-188` |
| Route worker `GET /segment/status` | **existe** et répond | `ml/app/main.py:217` |
| Relais .NET `POST /segment/prompt`, authentifié | **existe** | `backend/DeepBridge.Api/Endpoints/DatasetEndpoints.cs:75` |
| Relais .NET `GET /segment/status`, authentifié | **existe** | même fichier, ligne 61 |
| Entrée du registre, avec URL et licence | **existe** | `ml/models/registry.py:74` |
| Téléchargement des poids (`FileWeightStore.fetch`) | **existe** | `ml/models/store.py` |
| Affichage de l'état dans le viewer | **existe**, réactif | `WorkflowPanel.tsx:143` |
| Masque de travail, export SEG, révision, remesure | **existent** | `SegmentationPanel.tsx`, `segRevision.ts` |
| | | |
| **Les poids `medsam2.pt`** | **manquent** | attendus sous `/data/models/` |
| **Le prédicteur dans le worker** | **manque** | `segment_prompt` lève 501 |
| **L'outil de tracé dans le viewer** | **manque** | aucun appel à `/segment/prompt` |

Il reste donc **trois chantiers**, pas dix. Et un piège, qui vient en premier parce qu'il
décide de leur ordre.

---

## 3. Le piège : l'ordre des étapes n'est pas libre

*Ce piège a été refermé — la section garde sa trace, parce qu'elle explique une contrainte
qui pèse encore sur l'ordre des trois chantiers.*

Le contrôle de disponibilité vérifiait deux choses — le fichier de poids existe, `torch`
s'importe — puis répondait `« prêt »`. Mais `segment_prompt` levait ensuite :

> `MedSAM2 : poids présents mais prédicteur non branché`

**Déposer les poids d'abord suffisait donc à faire mentir l'interface.** L'étape 2 du viewer
serait passée de *« non disponible »* à *« prêt »*, en vert, pendant que chaque clic du
médecin échouait en 503.

C'est précisément le défaut que ce projet passe son temps à traquer : une capacité
**annoncée** que le système n'a pas. Le champ `stub` du `/health` l'a déjà fait, les
avertissements de segmentation mouraient dans le journal, les vignettes affichaient un
rectangle noir au lieu d'un refus d'authentification.

Deux façons d'éviter ça :

- **A — Ordonner les travaux.** Brancher le prédicteur *avant* de déposer les poids dans un
  environnement partagé. Repose sur une discipline humaine : un dépôt par mégarde ramène le
  mensonge.
- **B — Rendre le contrôle honnête.** Faire que la disponibilité teste *aussi* que le
  prédicteur est branché. L'état affiché redevient vrai quel que soit l'ordre.

### ✅ B est retenue, et faite

`MedSAM2.available()` répond désormais sur **deux** conditions : les poids sont là, *et* le
prédicteur est branché. `MedSAM2.predictor_ready()` porte la seconde et rend aujourd'hui :

> `Poids présents (…) mais prédicteur non branché : l'inférence reste à écrire dans
> ml/models/medsam2.py`

Déposer les poids ne fait donc plus passer l'étape 2 du viewer au vert. La route
`POST /segment/prompt` refuse avec **le même motif** que l'état affiché — deux messages
divergents feraient chercher deux causes pour un seul défaut.

**Au moment de brancher l'inférence, `predictor_ready` est le seul endroit à modifier** pour
que l'interface dise de nouveau la vérité. Trois tests verrouillent ce comportement
(`ml/tests/test_worker.py`, classe `TestMedSam2`) : les poids seuls ne suffisent pas, le
motif nomme le prédicteur, et la route dit la même chose que l'état.

---

## 4. Chantier 1 — les poids

### Ce qu'ils sont

156 Mo, `MedSAM2_latest.pt`, publiés par `wanglab/MedSAM2` sur Hugging Face
(arXiv:2504.03600), sous **CC-BY-SA-4.0** — l'attribution est obligatoire, et doit figurer
dans le rapport comme pour les autres modèles.

Le registre les connaît déjà : `ml/models/registry.py`, entrée `medsam2`.

### Où ils vont

Sous `$DEEPBRIDGE_DATA_ROOT/models/medsam2.pt`, **hors du dépôt**. `FileWeightStore` refuse
d'écrire à l'intérieur du dépôt, et c'est voulu : 156 Mo n'ont rien à faire dans un `git
clone`.

Le worker monte ce répertoire **en lecture seule** sur `/data/models`. Un seul service y
écrit — `ml-weights` — ce qui préserve la règle « un seul service écrit à un endroit donné »
([`decisions.md` §5](decisions.md)).

### Comment les déposer

Le service `ml-weights` existe mais ne télécharge aujourd'hui **que** les poids de
TotalSegmentator. Deux voies :

```sh
# Voie 1 — étendre le service, pour que l'installation reste en une commande
docker compose -f infra/docker-compose.yml --profile weights up ml-weights

# Voie 2 — le magasin de poids, depuis l'outillage
ml/tools/.venv/bin/python -c "
from models.store import FileWeightStore
print(FileWeightStore('~/deepbridge-data/models').fetch('medsam2'))"
```

**La voie 1 est à privilégier** : elle garde une seule porte d'entrée pour l'installation,
et c'est celle que `docs/installation.md` décrit. Elle demande d'ajouter la commande de
téléchargement au `command:` du service — les poids TotalSegmentator viennent d'un
utilitaire dédié, MedSAM2 d'une URL, donc les deux mécanismes cohabiteront dans ce service.

---

## 5. Chantier 2 — le prédicteur dans le worker

`ml/app/main.py` porte déjà la marche à suivre en commentaire, à l'endroit exact où le code
manque. Elle tient en quatre temps :

1. **Lire la coupe visée** sous `req.series_path`, désignée par son `sop_instance_uid`.
2. **Normaliser en 8 bits** selon un fenêtrage vasculaire — SAM et ses dérivés attendent une
   image d'apparence naturelle, pas des unités Hounsfield brutes. Le fenêtrage retenu doit
   être **écrit dans le code et justifié** : c'est lui qui décide de ce que le modèle voit.
3. **Passer l'image et l'invite** (points positifs/négatifs, ou boîte) au prédicteur.
4. **Encoder le masque en RLE** et le renvoyer.

`ml/models/medsam2.py` n'implémente aujourd'hui que `available()`. C'est là que
l'inférence doit vivre — pas dans `main.py`, qui est la couche HTTP.

### Le contrat RLE, à respecter des deux côtés

> `rle: list[int]` — **longueurs alternées, en commençant par 0.**

La première longueur compte donc des pixels de **fond**. Un décodeur qui suppose l'inverse
produit le masque en négatif — un défaut silencieux et déroutant. Le décodeur du navigateur
et l'encodeur du worker doivent être **testés ensemble**, sur un aller-retour.

L'encodage existe pour une raison : un masque 512×512 en clair, c'est 262 144 entiers dans
un JSON, à chaque clic.

### Deux décisions à enregistrer

**Le prédicteur reste-t-il résident, ou se recharge-t-il à chaque appel ?** Résident, il
répond vite mais occupe la mémoire en permanence. Rechargé, il libère mais fait attendre le
médecin à chaque clic.

Les modèles de la famille SAM séparent un **encodeur d'image** coûteux d'un **décodeur
d'invite** bon marché. Si l'API de MedSAM2 expose cette séparation — *à vérifier, ne pas le
supposer* — alors mettre en cache l'encodage par `(série, coupe)` rendrait les clics
successifs sur une même coupe presque instantanés. C'est le cas d'usage réel : le médecin
clique plusieurs fois de suite au même endroit pour affiner.

**Que se passe-t-il pendant une analyse ?** Le worker tourne dans un conteneur de 8 Go qui
**bute déjà** sur TotalSegmentator. Une invite MedSAM2 pendant un `/analyze` partage cette
mémoire. Trois postures possibles — il faut en choisir une et l'écrire :

- **refuser** l'invite pendant une analyse, avec un motif lisible ;
- **mettre en file** et faire patienter ;
- **accepter** et assumer la lenteur, voire l'échec.

Refuser avec un motif est le plus honnête tant que le mur mémoire n'est pas levé : un clic
qui tue le worker au milieu d'une analyse coûte bien plus cher qu'un clic refusé.

---

## 6. Chantier 3 — l'outil dans le viewer

### Le point d'architecture qui rend ce chantier petit

**Le masque rendu par MedSAM2 s'écrit dans le même labelmap cornerstone que le pinceau.**

Tout ce qui suit fonctionne alors **sans modification** : l'annulation, l'export en DICOM
SEG, le dépôt de révision par `postMaskRevision`, et la mesure refaite sur le masque
corrigé. L'étape 3 du viewer n'a pas à changer d'un octet.

C'est la raison pour laquelle ce chantier est un outil, et non une refonte.

### Ce qu'il faut construire

Un outil de tracé, à côté du pinceau et de la croissance de région :

1. Le médecin choisit l'outil, puis **clique dans la lumière** du vaisseau — un clic
   positif ; un clic modificateur pose un point négatif, pour exclure une structure voisine.
2. Le viewer rassemble l'invite et appelle **le relais .NET**, jamais le worker.
3. Le masque RLE revenu est décodé et écrit dans le segment actif du labelmap.
4. Le médecin garde, retouche au pinceau, ou annule.

### Les deux valeurs à fournir, et où les prendre

| Champ | Source |
|---|---|
| `sop_instance_uid` | métadonnées cornerstone de l'`imageId` affiché ; l'index de série (`SliceEntry.sop_instance_uid`) fait le lien avec le fichier |
| `series_path` | l'analyse ouverte — `AnalysisResponse.dicom_path` |
| `segment_index` | le segment actif du panneau *Segmentations* |

### Passer par le relais, jamais par le worker

Le worker écoute sur `127.0.0.1:8001` et **n'authentifie rien**. Le relais .NET est
authentifié (`RequireAuthorization()`). Le corpus n'est pas anonymisé : c'est la même règle
que celle qu'on vient d'appliquer aux sorties d'analyse — le navigateur parle à l'API, l'API
parle au worker.

### Une décision de conception à trancher

Aujourd'hui, **le navigateur envoie `series_path`** et le relais le transmet tel quel. Un
utilisateur authentifié peut donc désigner n'importe quelle série montée sous `/data`.

Tous les utilisateurs sont des soignants, donc l'enjeu est limité — mais **dériver
`series_path` côté serveur** à partir de l'identifiant d'analyse serait plus sûr et ne coûte
presque rien. À trancher avant que l'outil ne soit livré, car le changer ensuite casse le
contrat côté navigateur.

---

## 7. Le parcours du médecin, une fois tout branché

1. L'analyse tourne, TotalSegmentator rend un masque et les mesures NASCET.
2. Le viewer signale l'interruption du masque à la bifurcation, en nommant les coupes.
3. Le médecin ouvre les coupes en cause, choisit MedSAM2, **clique dans la lumière**.
4. Le masque se complète, coupe par coupe. Le pinceau reprend ce qui reste.
5. Il **enregistre la révision** : le masque machine est conservé, la correction s'ajoute
   comme une révision de plus, et la mesure est **refaite dessus**.
6. L'écart entre la mesure machine et la mesure corrigée est ce qui a de la valeur — pour le
   patient, et pour le rapport.

Rien dans les étapes 5 et 6 n'est à construire : elles existent.

---

## 8. Correction, annotation : ce que les révisions deviennent

Ces corrections **s'accumulent**. Elles forment un gisement d'étiquettes candidates, et
c'est ce que voulait dire la note de `ml/models/medsam2.py` — *« la correction humaine, qui
prépare les étiquettes manquantes »*.

Mais elles **ne deviennent pas les étiquettes d'entraînement par elles-mêmes**, et
[`annotation-3d.md` §8](annotation-3d.md) explique pourquoi : SAM travaille coupe par coupe,
et une étiquette d'entraînement doit être cohérente en 3D. Cinq cents invites successives
laissent des contours qui tressautent d'une coupe à l'autre.

Les étiquettes de référence continuent donc de se produire dans 3D Slicer, où un seuil
s'applique au volume entier. Les révisions du viewer sont une **matière première** : de quoi
repérer les cas qui posent problème, et de quoi amorcer une annotation — pas un substitut.

Et il reste vrai, quoi qu'il arrive, qu'**une annotation corrigée n'est pas une vérité
terrain**. Le rapport doit le dire.

---

## 9. Récapitulatif des décisions à prendre

| # | Décision | Recommandation |
|---|---|---|
| 1 | ~~Contrôle de disponibilité honnête, ou ordre des travaux imposé~~ | **tranchée : B, et faite** (§3) |
| 2 | Dépôt des poids : service `ml-weights` ou magasin en ligne de commande | étendre `ml-weights` (§4) |
| 3 | Prédicteur résident ou rechargé ; cache d'encodage | à mesurer, après lecture de l'API MedSAM2 (§5) |
| 4 | Invite pendant une analyse : refuser, mettre en file, accepter | refuser avec un motif, tant que le mur mémoire tient (§5) |
| 5 | `series_path` envoyé par le navigateur ou dérivé côté serveur | dériver côté serveur, avant livraison (§6) |
| 6 | Fenêtrage vasculaire du passage en 8 bits | à écrire et justifier dans le code (§5) |

---

## Voir aussi

- [`annotation-3d.md`](annotation-3d.md) §8 — la ligne de partage entre correction et
  apprentissage, et ce que coûte SAM dans un navigateur
- [`frontend-viewer.md`](frontend-viewer.md) — la visionneuse, ses outils, son masque de
  travail
- [`decisions.md`](decisions.md) §5 — les poids hors du dépôt, un seul service écrivain
- [`feuille-de-route.md`](feuille-de-route.md) — l'étape 3, où cette fonction est attendue
