[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/dhx6KPmX)

# DeepBridge

Mesure de sténose carotidienne (NASCET) à partir d'examens DICOM.

## Livrables

| Livrable | Fichier |
|---|---|
| Rapport de projet (19 pages) | **[Rapport_DeepBridge_2025_2026.pdf](Rapport_DeepBridge_2025_2026.pdf)** |
| Support de soutenance | **[DeepBridge_Soutenance_10_septembre_2025_2026.pptx](DeepBridge_Soutenance_10_septembre_2025_2026.pptx)** |

Le rapport est rédigé en LaTeX ; sa source est [`docs/rapport.tex`](docs/rapport.tex) et il se
recompile avec `cd docs && make rapport.pdf`.

## Le problème résolu

Le degré d'une sténose carotidienne commande la décision opératoire, et il tient à un seul
pourcentage : le rapport NASCET. Sur un angioscanner, ce pourcentage se mesure encore à la
main — le radiologue parcourt des centaines de coupes pour trouver l'endroit le plus serré,
puis remonte chercher l'artère saine qui sert de référence, à chaque examen. DeepBridge produit
ce chiffre de bout en bout et rend au médecin la décision plutôt que le tracé.

![Le parcours d'une analyse, du choix de la série au masque remesuré](docs/diagrammes/parcours-analyse.png)

Deux obstacles s'y opposaient. Le corpus ne contient **aucune annotation de référence** — les
138 008 en-têtes DICOM ont été lus un par un —, ce qui interdit tout entraînement supervisé.
Et les modèles pré-entraînés laissent un trou à la bifurcation, précisément là où siège la
plaque.

### TotalSegmentator annote, MedSAM2 répare

**TotalSegmentator** segmente les carotides en 3D sans entraînement de notre part : il doit
cette capacité aux annotations de référence vérifiées par des experts sur lesquelles il a été
appris. Son masque est exploitable, mais incomplet. La carotide primitive et la carotide
interne proviennent de deux tâches distinctes, à deux résolutions (1,5 mm et 0,75 mm),
entraînées séparément, et rien ne garantit qu'elles se rejoignent : **sur 54 côtés mesurés, 37
présentent une interruption**, d'une à 92 coupes.

<img src="docs/images/bifurcation-coronale.png" width="260" alt="Projection coronale : la carotide primitive (bleu) et la carotide interne (orange) ne se rejoignent pas">

**MedSAM2** referme ces trous. Le médecin clique une fois dans la lumière du vaisseau à
l'endroit où le masque décroche ; l'invite se propage ensuite aux coupes voisines par un
prédicteur vidéo, qui conserve une mémoire d'une coupe à l'autre au lieu de repartir de zéro à
chacune. **Un clic corrige dix-sept coupes**, avec un IoU de 0,75 sur les témoins.

![Le même masque avant et après réparation de la continuité — en rouge, les coupes rétablies](docs/images/continuite-avant-apres.png)

### La mesure

Le masque corrigé est **remesuré par la même chaîne que le masque machine**, ce qui rend les
deux comparables et permet d'afficher l'écart. La mesure suit l'axe du vaisseau plutôt que les
coupes de l'écran : en chaque point, le diamètre est celui de la plus grande sphère inscrite
dans la lumière, en millimètres sur la grille native — jamais en pixels. Trois positions en
sortent, que les définitions cliniques imposent : `D_distal` (médiane sur le quart supérieur),
`D_bulbe` (maximum sous ce segment) et `D_sténose` (minimum entre les deux).

![Les trois diamètres et les fenêtres où ils sont cherchés ; à droite, le profil mesuré comparé au diamètre vrai d'un fantôme](docs/images/mesure-segments.png)

NASCET et ECST en sortent pour chaque côté, avec leur gradation. Ce qui ne peut pas être mesuré
est **refusé avec son motif** plutôt qu'estimé : coupe trop proche d'un bord de masque,
recadrage qui ne trouve pas les poumons, diamètre au plancher de résolution. Sur les 135 séries
exploitables du corpus, **122 sortent avec un NASCET, un ECST et des diamètres en
millimètres**. Aucune n'est pour autant validée cliniquement : sans masque de référence, la
chaîne est mécaniquement plus juste que ce qui la précédait, sans qu'on sache qu'elle est juste.

Le détail — algorithmique, corrections apportées, limites — est dans le
[rapport](Rapport_DeepBridge_2025_2026.pdf) et dans
[`docs/mesure-diametres.md`](docs/mesure-diametres.md).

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
| `ml/` | Worker ML Python : recadrage cervical, segmentation, mesure des diamètres |
| `infra/` | Orchestration Docker (`docker-compose.yml`, realm Keycloak) |
| `data/` | Données partagées API/ML — non versionné, voir `data/README.md` |
| `docs/` | Documentation — **[prise en main](docs/onboarding.md)** (à lire en premier), [installation](docs/installation.md), [rapport technique](docs/rapport-technique.md), [décisions](docs/decisions.md), [plan segmentation](docs/plan-implementation-segmentation.md), [méthode & état de l'art](docs/methode-segmentation.md), [feuille de route et *definition of done*](docs/feuille-de-route.md), [bifurcation](docs/bifurcation.md), [repérage YOLO](docs/reperage-yolo.md), [contour actif](docs/contour-actif.md), [continuité du masque](docs/continuite-masque.md), [annotation 3D et entraînement](docs/annotation-3d.md), [flux d'une analyse](docs/flux-analyse.md), [comptes de test](docs/comptes-de-test.md), [fixtures frontend](docs/frontend-fixtures.md), [écran d'analyse et visionneuse DICOM](docs/frontend-viewer.md) |

Les `.md` de `docs/` sont la **source** de la documentation technique. Le rapport de
soutenance fait exception depuis qu'il est rédigé en LaTeX : sa source est `docs/rapport.tex`,
versionnée, et `make rapport-depuis-markdown` — la conversion d'origine — l'écraserait. Les
autres `.tex` et les `.pdf` ne sont pas versionnés, sauf les livrables. Onze figures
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

API FastAPI sur le port 8000 (`/health`, `/analyze`), non publiée sur l'hôte. Le calcul y est
réel de bout en bout : chargement de la série, recadrage cervical, segmentation, mesure des
diamètres par sphère inscrite, puis NASCET et ECST. Un bouchon subsiste en repli si la chaîne
d'imagerie est indisponible, mais `resolve_measurer` l'annonce alors dans `warnings`, jamais
silencieusement. Voir [ml/README.md](ml/README.md).

## Choix du modèle

Au lancement d'une analyse, l'utilisateur choisit **TotalSegmentator (base)**,
**finetuné CHU Nice**, ou **comparer les deux** — cette dernière option lance deux analyses
sur la même série et affiche l'écart NASCET côte à côte.

Une analyse = un modèle = une ligne en base (colonne `model_variant`). « Comparer » n'est
pas une variante de modèle mais une action d'interface qui crée deux analyses.

Les poids finetunés n'existent pas encore : le worker retombe sur le modèle de base **en le
signalant explicitement** (`model_used`, `warnings`), jamais silencieusement. Déposer le
checkpoint dans `$DEEPBRIDGE_DATA_ROOT/models/totalseg_chu_nice.pt` suffit à l'activer.

Côté .NET, le port `IAnalysisEngine` est désormais servi par `MlWorkerAnalysisEngine`, qui
appelle le worker Python : `DeepBridge.Infrastructure/DependencyInjection.cs` résout
l'adaptateur depuis le client typé, afin qu'il conserve son `BaseAddress`. Les diamètres
affichés proviennent donc du DICOM.

