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

Le schéma distingue **ce qui tourne aujourd'hui** (bloc rouge) de **ce qui est visé**
(blocs verts). Deux écarts, tous deux vérifiables dans le code :

| Écart | Constat |
|---|---|
| Le worker n'est jamais appelé | `DependencyInjection.cs` enregistre `MockAnalysisEngine`. Aucun client HTTP vers `http://ml:8000/analyze` n'existe. Le service `ml` est derrière le profil Compose « ml » et n'expose aucun port hôte. |
| Les routes de sortie n'existent pas | `AnalysisEndpoints.cs` déclare `POST /analysis`, `GET /analysis/{id}` et `GET /analysis/patient/{patientId}`. Ni `/outputs`, ni `/outputs/{fichier}`. |

Ce qui existe et fonctionne : l'authentification Keycloak, le dépôt DICOM, la création
d'une analyse, sa mise en file dans un `ConcurrentQueue` en processus, le passage en
`Running` puis `Completed`, et le sondage par le frontend.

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

## Régénérer les images

```bash
cd docs/diagrammes
plantuml -tpng *.puml     # pour les documents et le PDF
plantuml -tsvg *.puml     # pour l'affichage web, redimensionnable
```

`plantuml` s'installe avec `brew install plantuml` et demande Java ; `graphviz`
(`brew install graphviz`) n'est pas nécessaire pour des diagrammes de séquence, mais l'est
pour les diagrammes de classes ou de composants si vous en ajoutez.
