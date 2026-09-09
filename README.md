[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/dhx6KPmX)

# DeepBridge

Mesure de sténose carotidienne (NASCET) à partir d'examens DICOM.

## Architecture

```mermaid
graph TD
    FE["Frontend Next.js<br/>UI, upload, suivi des jobs"] --> API
    API["Backend .NET<br/>API REST + jobs"] --> KC["Keycloak<br/>Auth JWT"]
    API --> PG["PostgreSQL<br/>données + état des jobs"]
    API --> ML["Worker ML Python<br/>TotalSegmentator + NASCET"]
    API -.-> VOL[("volume dicom_uploads<br/>DICOMs, masques")]
    ML -.-> VOL
```

Le frontend parle directement à l'API .NET, qui valide elle-même les JWT Keycloak (JWKS).
L'API est le seul service qui écrit dans PostgreSQL. Les données partagées (corpus DICOM,
uploads, masques, poids des modèles) sont montées sous `/data`, **aux mêmes chemins dans
l'API et dans le worker ML** — voir [data/README.md](data/README.md). Les choix
d'architecture (pas de passerelle, pas de broker, pas de stockage objet) et les conditions
qui les feraient changer sont documentés dans [docs/decisions.md](docs/decisions.md).

## Structure du dépôt

| Dossier | Contenu |
|---|---|
| `backend/` | API .NET (solution `DeepBridge.slnx`, 4 projets) + son `Dockerfile` |
| `frontend/` | Application Next.js 14 |
| `ml/` | Worker ML Python (à venir) |
| `infra/` | Orchestration Docker (`docker-compose.yml`, realm Keycloak) |
| `data/` | Données partagées API/ML — non versionné, voir `data/README.md` |
| `docs/` | Documentation — **[rapport de projet](docs/rapport.pdf)** et **[support de soutenance](docs/soutenance-deepbridge.pptx)** (les deux livrables), **[prise en main](docs/onboarding.md)** (à lire en premier), [installation](docs/installation.md), [rapport technique](docs/rapport-technique.md), [décisions](docs/decisions.md), [plan segmentation](docs/plan-implementation-segmentation.md), [méthode & état de l'art](docs/methode-segmentation.md), [feuille de route et *definition of done*](docs/feuille-de-route.md), [bifurcation](docs/bifurcation.md), [repérage YOLO](docs/reperage-yolo.md), [contour actif](docs/contour-actif.md), [continuité du masque](docs/continuite-masque.md), [annotation 3D et entraînement](docs/annotation-3d.md), [flux d'une analyse](docs/flux-analyse.md), [comptes de test](docs/comptes-de-test.md), [fixtures frontend](docs/frontend-fixtures.md), [écran d'analyse et visionneuse DICOM](docs/frontend-viewer.md) |

Les `.md` de `docs/` sont la **source**. Les `.tex` et les `.pdf` n'y sont pas versionnés —
sauf les deux livrables, `docs/rapport.pdf` et `docs/soutenance-deepbridge.pptx`. Onze figures
d'imagerie sont versionnées dans `docs/images/` et le rapport en reprend deux : projections et
coupes recadrées sur le cou, sans en-tête ni identifiant, gardées comme **preuve** des défauts
décrits. Aucun DICOM, aucun masque, aucun identifiant n'est dans le dépôt. Le support de
soutenance se refabrique lui aussi, depuis `docs/soutenance/build.js` :
un artefact committé finit toujours par diverger de sa source sans que personne ne le voie,
et certains PDF embarquent des figures de notebooks — c'est-à-dire des coupes de scanner de
patients. Ils se régénèrent :

```bash
cd docs && make            # tous les PDF
make pipeline-analyse.pdf  # un seul
make soutenance            # le .pptx de soutenance et ses schémas
make diagrammes            # PNG et SVG depuis les .puml
make clean                 # efface tout le dérivé
```

Prérequis : `brew install pandoc plantuml && brew install --cask mactex-no-gui`.
Pour le support de soutenance, il faut en plus `npm install -g pptxgenjs` et matplotlib,
que `make` prend dans l'environnement de `ml/tools`.

## Lancer la stack

```bash
cp infra/.env.example infra/.env   # puis renseigner les secrets
docker compose -f infra/docker-compose.yml up -d --build --remove-orphans
```

Toutes les commandes `docker compose` se lancent depuis la **racine** du dépôt avec
`-f infra/docker-compose.yml`.

```bash
docker compose -f infra/docker-compose.yml ps        # état des services
docker compose -f infra/docker-compose.yml logs -f api
docker compose -f infra/docker-compose.yml down
```

Le frontend se lance à part :

```bash
cd frontend && npm install && npm run dev    # http://localhost:3000
```

> **`--remove-orphans` n'est pas décoratif.** Kong et Caddy ont été retirés de la stack.
> Si vous aviez lancé l'ancienne version, les conteneurs `backend-kong-1` et
> `backend-caddy-1` tournent encore et Caddy occupe toujours les ports 7080/7443. Un
> `up -d` classique se contente d'un avertissement.

> **Si vous aviez déjà un `backend/.env`** (avant le déplacement de la config vers
> `infra/`) : déplacez-le avec `mv backend/.env infra/.env`. Ce fichier n'est pas versionné,
> donc le déplacement ne s'est pas fait automatiquement. Sans lui, Compose remplace les
> variables par des chaînes vides — Postgres et Keycloak démarrent sans mot de passe et le
> healthcheck échoue, avec un simple avertissement facile à rater.

## Ports

| Service | Port | Accès |
|---|---|---|
| API .NET | 8000 | http://localhost:8000 |
| Frontend Next.js | 3000 | http://localhost:3000 |
| Keycloak | 9090 | http://localhost:9090 |
| pgAdmin | 5050 | http://localhost:5050 |
| PostgreSQL | 5432 | |

Vérification rapide :

```bash
curl http://localhost:8000/health
curl http://localhost:8000/patients/    # 401 attendu sans token
```

> **Port 8000 déjà pris ?** `up` échoue avec `Bind for 127.0.0.1:8000 failed: port is
> already allocated`. C'est le port qu'attend le frontend par défaut, donc la bonne
> réaction est de libérer 8000 : `docker ps | grep 8000` puis arrêter le conteneur fautif.
> Si ce n'est pas possible, changer le mapping de `api` dans `infra/docker-compose.yml` et
> lancer le frontend avec la variable correspondante, par exemple
> `NEXT_PUBLIC_API_URL=http://localhost:8010 npm run dev`.

## Worker ML

Le service `ml` est derrière un profil Compose, donc **inactif** avec un `up` normal :

```bash
docker compose -f infra/docker-compose.yml --profile ml up -d --build
```

API FastAPI sur le port 8000 (`/health`, `/analyze`), non publiée sur l'hôte. Le calcul
NASCET/ECST y est réel ; seule la mesure des diamètres est simulée. Voir
[ml/README.md](ml/README.md).

## Choix du modèle

Au lancement d'une analyse, l'utilisateur choisit **TotalSegmentator (base)**,
**finetuné CHU Nice**, ou **comparer les deux** — cette dernière option lance deux analyses
sur la même série et affiche l'écart NASCET côte à côte.

Une analyse = un modèle = une ligne en base (colonne `model_variant`). « Comparer » n'est
pas une variante de modèle mais une action d'interface qui crée deux analyses.

Les poids finetunés n'existent pas encore : le worker retombe sur le modèle de base **en le
signalant explicitement** (`model_used`, `warnings`), jamais silencieusement. Déposer le
checkpoint dans `$DEEPBRIDGE_DATA_ROOT/models/totalseg_chu_nice.pt` suffit à l'activer.

Côté .NET, l'implémentation courante est `MockAnalysisEngine` (résultats fixes, délai de
8 s). Le branchement se fait en remplaçant l'adaptateur derrière le port `IAnalysisEngine`
dans `DeepBridge.Infrastructure/DependencyInjection.cs` — aucun autre fichier à toucher.

