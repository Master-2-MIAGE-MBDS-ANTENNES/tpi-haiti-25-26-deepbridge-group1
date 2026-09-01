# Installation

Comment obtenir une instance de DeepBridge qui tourne, depuis un dépôt fraîchement cloné.

Deux niveaux, et le premier suffit pour la plupart des besoins :

| Niveau | Ce qu'on obtient | Ce qu'il faut |
|---|---|---|
| **Minimal** | L'application complète — connexion, patients, écran d'analyse, visionneuse — avec des **résultats de mesure simulés** | Docker et Node. Rien d'autre. |
| **Complet** | La même chose, avec la **mesure réelle** par TotalSegmentator | En plus : le corpus CHU Nice (~35 Go), les poids des modèles, et une VM Docker généreuse |

Le niveau minimal ne demande ni données ni poids parce que le backend .NET est encore
branché sur `MockAnalysisEngine` : il rend des résultats fixes après un délai de 8 s. Une
installation sans corpus n'est donc pas une installation dégradée à moitié cassée — c'est
l'état nominal du dépôt aujourd'hui.

---

## 1. Prérequis

| Outil | Version | Pourquoi |
|---|---|---|
| **Docker Desktop** (ou Docker Engine) + Compose v2 | Compose **v2** obligatoire | Le `docker-compose.yml` utilise la clé `name:` et les **profils**, ignorés par Compose v1 |
| **Node.js** | 18.17 ou plus (20 LTS conseillé) | Le frontend Next.js 14 se lance hors Docker |
| **Git** | — | |

Ne sont **pas** nécessaires :

- **le SDK .NET** — l'API se construit dans son image Docker (`mcr.microsoft.com/dotnet/sdk:10.0`) ;
- **Python** — sauf pour l'outillage de préparation du corpus (§5) ;
- **pandoc / MacTeX** — ils ne servent qu'à régénérer les PDF de `docs/`, pas à faire tourner l'application.

Vérification :

```bash
docker --version
docker compose version    # doit afficher v2.x
node --version
```

---

## 2. Installation minimale

### 2.1 Cloner et configurer les secrets

```bash
git clone <url-du-depot> deepbridge
cd deepbridge
cp infra/.env.example infra/.env
```

Puis **ouvrir `infra/.env` et remplacer chaque valeur `change_this_…`**. Ce fichier n'est
pas versionné ; sans lui, Compose substitue des chaînes vides aux variables et démarre
Postgres et Keycloak sans mot de passe — avec un simple avertissement, facile à rater, et
un healthcheck qui échoue ensuite sans dire pourquoi.

| Variable | À renseigner |
|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` | identifiants de la base |
| `JWT_SECRET` | **32 caractères minimum** |
| `PGADMIN_EMAIL` / `PGADMIN_PASSWORD` | accès à pgAdmin |
| `KEYCLOAK_ADMIN` / `KEYCLOAK_ADMIN_PASSWORD` | console d'administration Keycloak |
| `FRONTEND_URL` | `http://localhost:3000` — sert à la configuration CORS de l'API |
| `DEEPBRIDGE_DATA_ROOT` | **laisser vide** pour l'installation minimale (revient à `data/` du dépôt) |

> **Si vous aviez déjà un `backend/.env`** d'une version antérieure : la configuration a
> déménagé dans `infra/`. `mv backend/.env infra/.env`. Le fichier n'étant pas versionné, le
> déplacement ne s'est pas fait tout seul au `git pull`.

### 2.2 Lancer la pile Docker

Toutes les commandes `docker compose` se lancent **depuis la racine du dépôt**, avec
`-f infra/docker-compose.yml`.

```bash
docker compose -f infra/docker-compose.yml up -d --build --remove-orphans
```

La première construction prend plusieurs minutes : l'image de l'API compile la solution
.NET, et Keycloak importe son realm.

> **`--remove-orphans` n'est pas décoratif.** Kong et Caddy ont été retirés de la pile. Si
> vous aviez lancé l'ancienne version, les conteneurs `backend-kong-1` et `backend-caddy-1`
> tournent encore, et Caddy occupe toujours les ports 7080/7443. Un `up -d` sans ce drapeau
> se contente d'un avertissement.

Cinq services démarrent : `api`, `postgres`, `keycloak`, `pgadmin`, `mailpit`. Les services
`ml` et `ml-weights` sont derrière des profils Compose et restent **à l'arrêt** — c'est
voulu (§3).

Suivre le démarrage :

```bash
docker compose -f infra/docker-compose.yml ps
docker compose -f infra/docker-compose.yml logs -f api
```

Attendre que `postgres` et `keycloak` soient `healthy` : l'API ne démarre qu'après eux.

### 2.3 Lancer le frontend

Le frontend ne fait pas partie de la pile Docker ; il se lance à part, en mode
développement.

```bash
cd frontend
npm install
npm run dev            # http://localhost:3000
```

Aucun fichier `.env.local` n'est requis : `NEXT_PUBLIC_API_URL` retombe sur
`http://localhost:8000` et la configuration Keycloak sur `http://localhost:9090`, realm
`deepbridge`, client `deepbridge-frontend` — exactement ce que publie la pile. Créer un
`frontend/.env.local` ne sert qu'à pointer ailleurs, par exemple vers le
[serveur de fixtures](frontend-fixtures.md).

### 2.4 Vérifier

```bash
curl http://localhost:8000/health
curl http://localhost:8000/patients/    # 401 attendu : la route exige un jeton
```

Puis ouvrir http://localhost:3000. Toute page redirige vers l'écran de connexion Keycloak.
Deux comptes sont créés automatiquement à l'import du realm :

| Identifiant | Mot de passe |
|---|---|
| `doctor` | `Doctor@1234` |
| `admin` | `Admin@1234` |

Détail des rôles, des durées de session et de la façon de réinitialiser ces comptes :
[comptes-de-test.md](comptes-de-test.md).

Contrôle plus poussé, une fois la pile debout — il vérifie que les services se parlent
vraiment (chemins montés, routes présentes, contrat du worker) :

```bash
python3 ml/tools/integration_check.py
```

Ce script n'utilise que la bibliothèque standard : n'importe quel `python3` fait l'affaire,
sans environnement virtuel.

### 2.5 Ports

| Service | Port hôte | Accès |
|---|---|---|
| API .NET | 8000 | http://localhost:8000 |
| Frontend Next.js | 3000 | http://localhost:3000 |
| Keycloak | 9090 | http://localhost:9090 |
| Mailpit (courriels de test) | 8025 | http://localhost:8025 |
| pgAdmin | 5050 | http://localhost:5050 |
| PostgreSQL | 5432 | |
| Worker ML | 8001 | `127.0.0.1` uniquement, et seulement avec le profil `ml` |

### 2.6 Arrêter

```bash
docker compose -f infra/docker-compose.yml down       # arrête, garde les données
docker compose -f infra/docker-compose.yml down -v    # SUPPRIME les volumes (base, uploads)
```

---

## 3. Installation complète — mesure réelle

À ne faire que si l'on veut des mesures calculées sur de vraies séries DICOM. Trois choses
s'ajoutent : les données, les poids, le worker.

### 3.1 Le corpus CHU Nice

L'archive `dataset_chu_nice_2020_2021.zip` n'est **pas distribuée dans ce dépôt** — la
demander à l'encadrant. Elle pèse ~35 Go.

> ### ⚠️ Données de santé, corpus non entièrement anonymisé
>
> Les captures d'écran de station (`SeriesDescription = "AW electronic film"`) portent un
> **nom de patient, une date de naissance et l'établissement gravés dans les pixels**, alors
> que leur en-tête DICOM est propre. Ne pas rediffuser l'archive, ne pas afficher ces
> instances : les filtrer sur classe SOP *Secondary Capture* ou `BurnedInAnnotation = YES`.
> Conduite à tenir détaillée : [decisions.md](decisions.md) §10.

Deux pièges à l'extraction :

- l'archive contient à la fois des `.cab` **et** les arborescences déjà décompressées des
  mêmes études — environ la moitié du volume est redondante, on peut ignorer les `.cab` ;
- le nom du fichier Excel utilise un encodage hérité (`é` non-UTF-8) que `unzip` refuse sur
  macOS. Extraire avec Python (`zipfile`) et renommer en `BaseCarotideAnonymisee.xlsx`,
  nom attendu par la variable `Dataset__ExcelPath`.

### 3.2 Déclarer où vivent les données

Le corpus n'a pas sa place dans le dépôt. Renseigner dans `infra/.env` :

```
DEEPBRIDGE_DATA_ROOT=/chemin/absolu/vers/deepbridge-data
```

**Chemin absolu obligatoire** : les fichiers `.env` de Compose ne développent pas `~`.
`DEEPBRIDGE_DATA_ROOT=~/deepbridge-data` crée un dossier littéralement nommé `~`.

L'arborescence attendue sous cette racine (`dataset/`, `derived/`, `models/`, `outputs/`) et
les droits de chaque montage sont décrits dans [../data/README.md](../data/README.md). La
règle à ne pas casser : `/data` a le **même sens** dans le conteneur `api` et dans le
conteneur `ml`, parce qu'un chemin stocké en base doit y désigner le même fichier.

Après modification de `.env`, recréer les conteneurs pour que les nouveaux montages soient
pris en compte :

```bash
docker compose -f infra/docker-compose.yml up -d --force-recreate
```

### 3.3 Télécharger les poids

Les poids ne sont pas dans l'image Docker — le code et les poids n'ont pas le même cycle de
vie, et un build qui télécharge cesse d'être reproductible ([decisions.md](decisions.md)
§11). Un service dédié les dépose **une fois** sur le volume commun, puis s'arrête :

```bash
docker compose -f infra/docker-compose.yml --profile weights up ml-weights
```

Une seule commande, deux modèles :

| Modèle | Ce qu'il dépose | Taille | Licence |
|---|---|---|---|
| **TotalSegmentator** | les deux tâches `total` et `headneck_bones_vessels`, sous `models/totalsegmentator/` | plusieurs Go | Apache-2.0 |
| **MedSAM2** | `models/medsam2.pt` | 156 Mo | **CC-BY-SA-4.0** |

Compter un bon moment pour TotalSegmentator. `ml-weights` est le seul service qui monte
`/data/models` **en écriture** ; le worker reste lecteur.

Le téléchargement de MedSAM2 passe par le magasin de poids du projet, qui **compare la
taille annoncée par la source à celle du registre** (`ml/models/registry.py`) et refuse si
elle a changé — des poids remplacés en amont ne doivent pas entrer sans qu'on l'ait vu.
L'écriture se fait dans un fichier `.partial` renommé à la fin : jamais de fichier tronqué
portant le nom définitif, que le worker prendrait pour des poids valides.

Les étapes sont chaînées : la première qui échoue arrête le service sur un code non nul.
Vérifier que tout est là :

```bash
ls -l "$DEEPBRIDGE_DATA_ROOT/models"          # medsam2.pt (156040129 octets) + totalsegmentator/
```

> **MedSAM2 est sous CC-BY-SA-4.0** : l'attribution est obligatoire, et doit figurer dans le
> rapport — `wanglab/MedSAM2` (Hugging Face), arXiv:2504.03600.

### 3.4 Lancer le worker ML

```bash
docker compose -f infra/docker-compose.yml --profile ml up -d --build
```

> **Régler la mémoire de Docker Desktop avant.** Une mesure a été relevée le 30 août : une
> série coûte 4,96 Go pour un seul côté, 7,65 Go pour les deux. Le conteneur est plafonné à
> `mem_limit: 8g`, et ce plafond suppose une VM Docker d'au moins ~10 Go. Avec les réglages
> par défaut de Docker Desktop, l'inférence se fait tuer — code de sortie 137, sans autre
> explication. *Réglages → Resources → Memory*.

Le worker n'est joignable qu'à `http://ml:8000` depuis le réseau Compose (et à
`127.0.0.1:8001` depuis l'hôte, pour l'outillage). Vérifier :

```bash
docker compose -f infra/docker-compose.yml exec ml \
  python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read())"
```

### 3.5 Ce qui reste simulé même à ce stade

Lancer le worker ne suffit pas à ce que l'application affiche des mesures réelles : côté
.NET, l'implémentation câblée reste `MockAnalysisEngine`. Le branchement se fait en
remplaçant l'adaptateur derrière le port `IAnalysisEngine` dans
`DeepBridge.Infrastructure/DependencyInjection.cs` — aucun autre fichier à toucher.

De même, les poids finetunés CHU Nice n'existent pas encore : le worker retombe sur le
modèle de base **en le signalant** (`model_used`, `warnings`), jamais en silence. Déposer un
checkpoint dans `$DEEPBRIDGE_DATA_ROOT/models/totalseg_chu_nice.pt` suffit à l'activer.
Voir [../ml/README.md](../ml/README.md).

### 3.6 MedSAM2 — segmentation interactive dans le viewer

Les poids déposés au §3.3 servent la **correction du masque par le médecin**, coupe par
coupe. MedSAM2 ne mesure aucun diamètre et ne remplace pas TotalSegmentator.

Une fois les poids en place et le worker relancé, l'étape 2 du viewer passe à **« prêt »**.
Vérifier sans passer par l'écran :

```bash
curl -s http://127.0.0.1:8001/segment/status        # le worker, depuis l'hôte
```

```json
{"available": true, "reason": "prêt",
 "model": "MedSAM2", "weights_path": "/data/models/medsam2.pt"}
```

**La disponibilité teste DEUX choses** : le fichier de poids, et le paquet `MedSAM2`
installé par `ml/requirements.txt`. Les poids seuls ne suffisent pas — sans le code
d'inférence, le checkpoint n'est qu'un state_dict sans structure. Si l'une des deux manque,
`reason` dit laquelle, et `POST /segment/prompt` refuse avec **le même motif** : deux
messages divergents feraient chercher deux causes pour un seul défaut.

> **Le paquet ne livre pas ses configurations.** La roue MedSAM2 installe le code mais aucun
> `.yaml` — omission de son `setup.py`. Le dépôt embarque donc
> `ml/models/configs/sam2.1_hiera_t512.yaml`, repris à l'identique du commit épinglé, et le
> `Dockerfile` le dépose dans le paquet installé, là où Hydra le cherche. Sans lui, rien ne
> se charge.

**Compter une dizaine de secondes au premier clic**, le temps de charger le modèle ; les
suivants répondent en une à deux secondes. Le prédicteur reste résident d'une invite à
l'autre — le médecin clique plusieurs fois de suite sur la même coupe pour affiner.

Ce que MedSAM2 fait et ne fait pas, et les décisions qui restent ouvertes — notamment le
partage de la mémoire avec une analyse en cours — sont dans
[medsam2-correction.md](medsam2-correction.md).

---

## 4. Outillage de préparation du corpus (facultatif)

Les scripts qui inventorient et extraient le corpus tournent **sur l'hôte**, pas dans le
conteneur : dans `ml`, `/data/dataset` est monté en lecture seule — le worker lit le corpus,
il ne le fabrique pas.

Prérequis : `cabextract` (`brew install cabextract`) et **Python 3.13** — pas 3.14, où
matplotlib échoue.

```bash
python3.13 -m venv ml/tools/.venv
ml/tools/.venv/bin/pip install -r ml/tools/requirements.txt
```

Les scripts lisent `DEEPBRIDGE_DATA_ROOT` dans `infra/.env` et écrivent sous
`$DEEPBRIDGE_DATA_ROOT/dataset/`. L'archive est lue là où elle se trouve, jamais modifiée.
Catalogue complet des outils : [../ml/tools/README.md](../ml/tools/README.md).

Pour lancer les tests Python :

```bash
ml/tools/.venv/bin/pip install -e "ml[test]" ruff
ml/tools/.venv/bin/python -m pytest ml/tests -q
ml/tools/.venv/bin/python -m ruff check ml --config ml/pyproject.toml
```

---

## 5. Documentation (facultatif)

Les `.md` de `docs/` sont la **source** ; les `.tex` et `.pdf` ne sont pas versionnés et se
régénèrent :

```bash
brew install pandoc plantuml && brew install --cask mactex-no-gui
cd docs && make            # tous les PDF
make diagrammes            # PNG et SVG depuis les .puml
make clean                 # efface tout le dérivé
```

---

## 6. Pannes fréquentes

| Symptôme | Cause | Correction |
|---|---|---|
| `Bind for 127.0.0.1:8000 failed: port is already allocated` | Un autre conteneur occupe le port 8000 | `docker ps \| grep 8000`, puis arrêter le fautif. Si impossible : changer le mapping de `api` dans `infra/docker-compose.yml` et lancer le frontend avec `NEXT_PUBLIC_API_URL=http://localhost:8010 npm run dev` |
| Postgres ou Keycloak démarrent sans mot de passe, healthcheck en échec | `infra/.env` absent ou incomplet | `cp infra/.env.example infra/.env` puis renseigner **toutes** les variables |
| Ports 7080/7443 occupés, conteneurs `backend-kong-1` / `backend-caddy-1` | Reliquats d'une ancienne version de la pile | Relancer avec `--remove-orphans` |
| `Invalid redirect_uri` à la connexion | Le frontend est servi sur un port autre que 3000 | Le client Keycloak n'accepte que `http://localhost:3000/*`. Servir sur 3000, ou ajouter le port aux `redirectUris` et `webOrigins` de `infra/keycloak/realm-export.json` |
| Un dossier nommé `~` apparaît | `DEEPBRIDGE_DATA_ROOT` avec un tilde | Chemin absolu — les `.env` de Compose ne développent pas `~` |
| Le conteneur `ml` meurt avec le code 137 | Mémoire de la VM Docker insuffisante | Porter la mémoire de Docker Desktop à ~10 Go minimum (§3.4) |
| Le service `ml` ne démarre pas au `up` | Il est derrière un profil | `--profile ml up -d --build` |
| La visionneuse n'affiche pas les coupes | `/dataset/series/{id}/files` n'est pas encore implémenté côté .NET | Passer par le [serveur de fixtures](frontend-fixtures.md) |
| Modifications perdues dans la console Keycloak | Le service n'a aucun volume de persistance | Ce qui doit survivre va dans `realm-export.json` — voir [comptes-de-test.md](comptes-de-test.md) |

---

## 7. Pour aller plus loin

- [decisions.md](decisions.md) — pourquoi pas de passerelle, pas de broker, pas de stockage objet
- [../data/README.md](../data/README.md) — arborescence des données partagées et droits de chaque montage
- [../ml/README.md](../ml/README.md) — contrat du worker, registre des modèles, règle de repli
- [comptes-de-test.md](comptes-de-test.md) — comptes, rôles, sessions
- [frontend-fixtures.md](frontend-fixtures.md) — travailler sur le frontend sans la pile complète
- [feuille-de-route.md](feuille-de-route.md) — ce qui est fait et ce qui reste

> ### ⚠️ Cette procédure vise un poste de développement
>
> Les mots de passe des comptes de test sont **en clair dans le dépôt** (`realm-export.json`,
> `temporary: false`), Keycloak tourne en `start-dev`, et l'API accepte des métadonnées non
> HTTPS. Acceptable pour un realm de développement ; ce serait une faille en production. Les
> précautions à prendre avant tout déploiement hors poste de développement sont listées en
> fin de [comptes-de-test.md](comptes-de-test.md).
