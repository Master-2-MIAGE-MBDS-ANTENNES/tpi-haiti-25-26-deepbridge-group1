# Diagrammes de séquence

Deux diagrammes, à deux échelles. Le premier zoome sur le worker ML : ce qui arrive à une
série DICOM entre la requête et les trois diamètres. Le second prend de la hauteur :
frontend, backend, worker, et le découpage Docker qui les sépare.

Les sources sont des fichiers PlantUML versionnés dans [`diagrammes/`](diagrammes/) ; les
PNG et SVG en sont dérivés (`cd docs && make diagrammes`). **Modifier les images à la main
les ferait diverger du code qu'elles décrivent.**

Ces diagrammes décrivent le comportement **visé**. L'écart entre eux et le code est mesuré
et suivi dans [`todo-diagrammes-sequence.md`](todo-diagrammes-sequence.md), qui porte le
décompte à jour — inutile de le recopier ici, il deviendrait faux.

---

## 1. Traitement d'une série DICOM dans le worker

Ce diagramme suit les quatre couches du worker — `app`, `usecases`, `measurement`,
`domain` — plus la chaîne de `ml/tools`. Il montre surtout **les endroits où la chaîne
refuse** : série absente, aucun poumon vu, minimum de diamètre au plancher de résolution.

![Traitement d'une série DICOM dans le worker](diagrammes/worker-serie-dicom.png)

Trois choses que le schéma rend visibles et que le code seul ne montre pas :

- **Le cache porte une empreinte du recadrage.** Si les bornes du cou changent, les masques
  d'hier ne décrivent plus ce volume : ils sont purgés plutôt que relus.
- **Le port a une granularité par côté.** La boucle sur `right` puis `left` refait
  `load_series` et `find_neck` une seconde fois. Le cache absorbe la segmentation, qui est
  la partie coûteuse — environ 2 min par tâche — mais pas la relecture DICOM.
- **Chaque refus est nommé.** `SeriesUnavailable` et `MeasurementRefused` remontent avec
  leur motif jusqu'au 422 ; rien n'est comblé par une valeur inventée.

Le détail de chaque étape est dans [`pipeline-analyse.md`](pipeline-analyse.md).

---

## 2. Frontend, backend, worker, Docker

![Flux entre frontend, backend et worker](diagrammes/flux-frontend-backend-worker.png)

Le parcours complet est en place : authentification Keycloak, dépôt DICOM, création d'une
analyse, mise en file dans un `ConcurrentQueue` en processus, appel réel du worker,
écriture du lot de sorties, puis restitution.

Les deux écarts que ce schéma signalait autrefois sont fermés :

| Écart d'alors | Aujourd'hui |
|---|---|
| Le worker n'était jamais appelé — `MockAnalysisEngine` était enregistré | `IAnalysisEngine` est résolu DEPUIS le client typé `MlWorkerAnalysisEngine`. Le reconstruire depuis le conteneur perdait son `BaseAddress`, et chaque analyse échouait sur « An invalid request URI was provided ». |
| Les routes de sortie n'existaient pas | `GET /analysis/{id}/outputs` et `/outputs/{fichier}` servent le lot, sous liste blanche et authentification. |

**Ce qui reste** tient à un montage : `/data/derived`, le cache de masques, est en lecture
seule pour le worker. Il sert donc des masques pré-calculés par l'outillage de l'hôte et ne
sait pas encore inférer en conteneur.

### Ce que les volumes encodent

Les points de montage ne sont pas de la plomberie : **les droits d'écriture y encodent la
propriété des données.**

| Volume | `api` | `ml` |
|---|---|---|
| `/data/dataset` | lecture seule | lecture seule |
| `/data/uploads` | **écrit** | lecture seule |
| `/data/outputs` | lecture seule | **écrit** |

Le corpus n'est modifiable par personne. L'API dépose les séries ajoutées, le worker dépose
les masques, et chacun ne peut relire que le travail de l'autre. Le montage est identique
des deux côtés, si bien qu'un chemin stocké en base se résout à l'identique dans les deux
conteneurs.

Le frontend, lui, **n'est pas dans le `docker-compose`** : il tourne sur l'hôte en serveur
de développement.

---

## 3. Corriger un masque au navigateur

![Correction d'un masque et remesure](diagrammes/revision-masque-navigateur.png)

Le seul parcours où le médecin *écrit*. Il n'apparaissait dans aucun des deux schémas
précédents, alors qu'il traverse toutes les couches — la visionneuse, cornerstone, l'API,
le worker et les volumes.

Trois décisions s'y lisent, et chacune répond à une contrainte, pas à une préférence :

**Le worker écrit, l'API relaie.** `/data/outputs` est monté en lecture seule côté API. Une
révision *est* un masque, et la règle des volumes désigne donc le worker. Il possède par
ailleurs la chaîne de mesure : remesurer là-bas garantit que la révision et l'analyse
d'origine partagent le même recadrage, donc qu'elles se comparent.

**Le rattachement se fait par `SOPInstanceUID`, jamais par indice de trame.** Le médecin ne
corrige presque jamais toutes les coupes : un DICOM SEG de quarante trames pour une série
qui en compte six cents est le cas normal. Compter les trames décalerait le masque sans
lever d'erreur — et un masque décalé rend un NASCET plausible, donc invérifiable à l'œil.

**Une révision s'ajoute, elle ne remplace pas.** Écraser le masque machine ferait
disparaître la seule référence permettant de dire ce que la correction a changé. Le serveur
numérote, et la provenance — auteur tiré du jeton, horodatage, mesures — vit dans un JSON à
côté du fichier.

L'export refuse d'ailleurs de produire un fichier dont le nombre de segments n'est pas
deux. Le garde-fou passe aujourd'hui ; il a été posé le jour où l'export perdait une
carotide en silence, et rendait des diamètres presque doublés sur les deux côtés.

---

## Régénérer les images

```bash
cd docs/diagrammes
plantuml -tpng *.puml     # pour les documents et le PDF
plantuml -tsvg *.puml     # pour l'affichage web, redimensionnable
```

`plantuml` s'installe avec `brew install plantuml` et demande Java ; `graphviz`
(`brew install graphviz`) n'est pas nécessaire pour des diagrammes de séquence, mais l'est
pour les diagrammes de classes ou de composants si vous en ajoutez.
