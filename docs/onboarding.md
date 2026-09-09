# Prise en main — pour un développeur qui arrive

Ce document n'explique pas la plateforme : vingt-cinq documents le font déjà, et mieux.
Il donne le **chemin** — quoi lire, dans quel ordre, quoi faire, et ce qui va vous
faire perdre une journée si personne ne vous le dit.

Comptez une demi-journée pour le §2, une journée pour le §4, et la première semaine
pour le §5.

---

## 0. À savoir avant d'ouvrir la moindre image

> **Le corpus n'est pas entièrement anonymisé.** Les captures d'écran de station
> (`SeriesDescription = "AW electronic film"`) portent un **nom de patient, une date de
> naissance et l'établissement gravés dans les pixels**, alors que leur en-tête DICOM est
> propre. Ne rediffusez pas l'archive, ne publiez pas de capture d'écran sans l'avoir
> regardée, et ne collez jamais une coupe dans un ticket ou une conversation.
> Conduite à tenir : [`decisions.md` §10](decisions.md).

C'est la seule règle de ce document qui n'a pas de rattrapage possible.

---

## 1. Ce que fait la plateforme, en trois phrases

Un médecin dépose une **série DICOM** (un scanner cervical, ~1 200 coupes) rattachée à un
patient. Le worker ML segmente les carotides, mesure les diamètres et calcule le
pourcentage de **sténose NASCET**, avec une indication chirurgicale. Le médecin ouvre le
résultat dans une visionneuse, **corrige le masque** là où le modèle a décroché, et
c'est cette version corrigée qui fait foi.

Le parcours complet, écran par écran et appel par appel :
[`flux-analyse.md`](flux-analyse.md).

---

## 2. Le vocabulaire minimal

Sans ces mots, le code est illisible. Ils viennent tous du domaine, pas de
l'informatique.

| Terme | Ce que c'est |
|---|---|
| **Sténose** | Rétrécissement de l'artère. C'est ce qu'on mesure. |
| **NASCET** | `(1 − Dsténose / Ddistal) × 100`. Référence : l'artère **distale saine**. |
| **ECST** | Même lésion, référence différente — le **bulbe**. Rend toujours un pourcentage plus élevé. Les deux ne sont **pas** interchangeables. |
| **CCA** | Carotide primitive (*common carotid artery*), en amont. |
| **ICA** | Carotide interne, en aval. **C'est elle que le NASCET mesure.** |
| **Bifurcation** | L'endroit où la CCA se divise en interne et externe. C'est là que tout se complique : le modèle n'a pas de classe pour l'externe et décroche sur 5 à 7 mm. |
| **Coupe** (*slice*) | Une image 2D de la pile. Identifiée par son **`SOPInstanceUID`**, jamais par son rang. |
| **Série** | La pile de coupes d'un même examen. C'est l'unité qu'on analyse. |
| **Masque / labelmap** | L'image binaire qui dit « ce pixel est dans la lumière de l'artère ». |

La source de vérité pour les formules : [`ml/domain/stenosis.py`](../ml/domain/stenosis.py)
— une centaine de lignes, à lire en entier le premier jour.

Pourquoi la bifurcation est le cœur du problème :
[`bifurcation.md`](bifurcation.md).

---

## 3. Les quatre couches, et les deux invariants

```
Frontend Next.js  ──HTTP──▶  API .NET  ──HTTP──▶  Worker ML (FastAPI)
   (navigateur)                  │                      │
                                 ▼                      │
                            PostgreSQL                  │
                                 └──────── /data ───────┘
```

- **`frontend/`** — Next.js 14, App Router. La visionneuse est du **cornerstone3d**, pas
  du canvas maison. Le frontend parle **directement** à l'API : pas de passerelle.
- **`backend/`** — .NET, **ports & adaptateurs**. Quatre projets :
  `Domain` (entités, aucune dépendance) → `Application` (`Ports/`, `UseCases/`, `DTOs/`)
  → `Infrastructure` (les adaptateurs concrets) → `Api` (les endpoints).
- **`ml/`** — worker FastAPI. `domain/` (règles cliniques) → `imaging/`, `measurement/`,
  `models/` → `usecases/` → `app/main.py`.
- **`infra/`** — le `docker-compose.yml` et le realm Keycloak.

**Invariant 1 — `/data` est monté aux mêmes chemins dans tous les conteneurs.** L'API
écrit un chemin en base, le worker le lit tel quel. Aucune traduction nulle part. Si
vous introduisez un chemin qui n'existe que d'un côté, ça marchera chez vous et nulle
part ailleurs. ([`decisions.md` §5](decisions.md), [`data/README.md`](../data/README.md))

**Invariant 2 — `domain/` n'importe rien, tout le reste l'importe.** Vrai des deux
côtés : `DeepBridge.Domain` en C#, `ml/domain/` en Python. Les formules NASCET ont
déjà été écrites deux fois, une de chaque côté, et ont divergé. Ne recommencez pas.

**Un seul endroit pour brancher un adaptateur** :
`backend/DeepBridge.Infrastructure/DependencyInjection.cs`. Changer l'implémentation
derrière un port ne doit toucher que ce fichier.

Pour aller plus loin : [`decisions.md`](decisions.md) (les douze choix d'architecture et
ce qui les ferait changer) et [`rapport-technique.md` §2](rapport-technique.md).

---

## 4. Jour 1 — faire tourner la plateforme

Suivez [`installation.md` §1 et §2](installation.md). N'improvisez pas : chaque piège y
est déjà décrit.

Trois points qui décident de la réussite :

1. **`cp infra/.env.example infra/.env`, puis remplacer chaque `change_this_…`.** Sans
   ça, Compose substitue des chaînes vides, Postgres et Keycloak démarrent sans mot de
   passe, et le healthcheck échoue ensuite sans dire pourquoi.
2. **Toujours `--remove-orphans`** au premier `up`. Kong et Caddy ont été retirés de la
   stack ; leurs conteneurs peuvent encore tourner et occuper des ports.
3. **Le port 8000 doit être libre** — c'est celui qu'attend le frontend par défaut.

Vous avez réussi quand ces deux commandes répondent :

```bash
curl http://localhost:8000/health          # 200
curl http://localhost:8000/patients/       # 401 — c'est le résultat attendu
```

Puis `cd frontend && npm install && npm run dev`, et connectez-vous en **`doctor` /
`Doctor@1234`** ([`comptes-de-test.md`](comptes-de-test.md)). Notez tout de suite que
`doctor` et `admin` ont aujourd'hui **exactement les mêmes droits** : les rôles sont
transportés jusqu'au backend, personne ne les lit encore pour décider. Ne construisez
rien en supposant le contraire sans avoir vérifié.

**Vous travaillez sur le frontend ?** Vous n'avez pas besoin de Docker.
[`frontend-fixtures.md`](frontend-fixtures.md) explique comment servir une analyse
figée sur un port local et brancher le frontend dessus.

**Vous travaillez sur le ML ?** Le service `ml` est derrière un profil Compose, donc
inactif avec un `up` normal :

```bash
docker compose -f infra/docker-compose.yml --profile ml up -d --build
```

---

## 5. Semaine 1 — le parcours de lecture

Dans cet ordre. Le reste attendra le jour où vous y toucherez.

| # | Document | Lire pour… |
|---|---|---|
| 1 | [`README.md`](../README.md) | la carte du dépôt et les commandes. 10 min. |
| 2 | [`flux-analyse.md`](flux-analyse.md) | suivre une analyse de bout en bout. **Le plus utile des vingt-cinq.** |
| 3 | [`decisions.md`](decisions.md) | comprendre pourquoi il n'y a ni broker, ni stockage objet, ni passerelle — et arrêter de proposer d'en ajouter. |
| 4 | [`feuille-de-route.md`](feuille-de-route.md) | savoir ce qui est fini, ce qui ne l'est pas, et la *definition of done*. |
| 5a | [`frontend-viewer.md`](frontend-viewer.md) | *(si frontend)* l'écran d'analyse et la visionneuse cornerstone3d. |
| 5b | [`medsam2-suite.md`](medsam2-suite.md) puis [`medsam2-propagation-z.md`](medsam2-propagation-z.md) | *(si ML)* la segmentation interactive et sa propagation en z. |
| 6 | [`methode-segmentation.md`](methode-segmentation.md) | l'état de l'art et pourquoi les approches des promotions précédentes ne produisent pas un NASCET. |

Ensuite, et seulement ensuite : `bifurcation.md`, `continuite-masque.md`,
`contour-actif.md`, `reperage-yolo.md`, `annotation-3d.md`,
`plan-implementation-segmentation.md`.

---

## 6. Conventions

**Commits** — Conventional Commits, **message en français** :

```
feat(viewer): propager une invite aux coupes voisines, un clic pour dix-sept
fix(frontend): déclarer les coupes source du labelmap, sinon rien ne s'y retrouve
docs(medsam2): ce qui reste à faire, et la mesure qui décide de l'ordre
```

Le sujet dit **ce que le changement fait**, pas quel fichier il touche.

**Branches** — `type/sujet-en-kebab-case` (`feat/medsam2-propagation-z`,
`fix/navigation-coupe-sans-metadonnees`, `docs/installation`). Une PR par branche, vers
`main`.

**Nommage** — les **identifiants sont en anglais** (fonctions, variables, classes,
fichiers) ; la **prose reste en français** (docstrings, commentaires, messages d'erreur
affichés, docs). Cette règle vit dans `CLAUDE.md` à la racine — **qui n'est pas encore
versionné à ce jour** : à committer et à valider en équipe. Le code existant porte encore
beaucoup d'identifiants français ; on les renomme par lots explicites, pas au fil de
l'eau.

**Commentaires** — c'est la convention la plus forte du dépôt, et celle qui surprend le
plus en arrivant : **un commentaire explique le POURQUOI, et cite la mesure qui a décidé.**
Pas ce que fait la ligne. L'étalon à imiter, dans
[`ml/app/main.py`](../ml/app/main.py) :

```python
# Les mesures qui motivent ce garde-fou : une analyse complète a été relevée jusqu'à
# 7,65 Go, une propagation atteint 2,04 Go à son plafond, et le conteneur en a 8. La
# somme ne passe pas — et ce qui serait tué, c'est l'analyse, c'est-à-dire le
# livrable clinique, pour un geste de confort.
```

Un lecteur doit pouvoir contester la décision sans avoir à refaire la mesure.

**Documentation** — les `.md` de `docs/` sont **la source**. Les `.tex` et `.pdf` ne sont
pas versionnés et se régénèrent (`cd docs && make`).

---

## 7. Vérifier avant de pousser

Il n'y a **aucune CI** sur ce dépôt : ces commandes sont le seul filet. Lancez celles de
la couche que vous avez touchée.

```bash
# Frontend
cd frontend && npx tsc --noEmit && npm run lint

# Backend
cd backend && dotnet build

# ML — style, puis tests
cd ml && uvx ruff check .
```

Pour les tests Python, **l'extra `test` de `pyproject.toml` ne suffit pas à lancer la
suite** (il manque `pydicom`, `scipy`, `httpx`, `python-multipart`, `pillow`, `torch`).
La ligne qui marche, en attendant que le fichier soit corrigé :

```bash
cd ml && uv run --python 3.13 \
  --with "pytest==8.3.4" --with "numpy>=1.26" \
  --with "fastapi==0.115.6" --with "pydantic==2.10.4" \
  --with pydicom --with scipy --with httpx --with python-multipart \
  --with pillow --with torch \
  python -m pytest tests
```

Attendu : **175 tests, 171 passent**. Les 4 échecs restants
(`test_host_tools_start`, `test_segmentation_memory`) viennent de TotalSegmentator et des
outils hôte absents de l'environnement, pas du code.

---

## 8. Les pièges connus

**Stack**
- Port 8000 occupé, conteneurs orphelins Kong/Caddy, `infra/.env` absent — les trois sont
  décrits dans le [README](../README.md), avec la manœuvre exacte.

**Documents périmés — ne vous y fiez pas**
- Le README affirme que l'implémentation courante d'`IAnalysisEngine` est
  `MockAnalysisEngine`. **C'est faux** : `DependencyInjection.cs:48` enregistre
  `MlWorkerAnalysisEngine`. Le mock existe encore mais n'est plus branché.
- `ml/README.md` annonce 112 tests ; il y en a 175.
- `frontend/README.md` est le texte d'origine de `create-next-app`. Il ne dit rien du
  projet. Ignorez-le.

**Frontend / visionneuse**
- Le labelmap d'une segmentation doit déclarer **`referencedImageIds`**
  (`SegmentationPanel.tsx`). Sans ce champ, cornerstone indexe sa table par les imageIds
  du labelmap, toute recherche partant d'une coupe source rend `undefined`, et les
  masques sont **écrits nulle part sans qu'aucune erreur ne le dise**. Un correctif a
  déjà coûté une demi-journée sur ce point exact.
- Une coupe se désigne par son `SOPInstanceUID`, **jamais par son rang**. Le rang oblige
  à refaire l'arithmétique de la fenêtre côté navigateur, et un décalage d'un cran passe
  inaperçu.

**ML**
- `GET /segment/status` répond « indisponible » tant que **les poids** *et* **torch** ne
  sont pas là tous les deux. Les poids seuls ne suffisent pas — c'est délibéré, et testé.
- Un seul travail lourd à la fois dans le worker (verrou `heavy_work`). Une invite
  MedSAM2 pendant une analyse est refusée en **409**, pas mise en file.

**Backend**
- Le relais vers le worker replie **404, 422 et 501 en 503** (`DatasetEndpoints.cs:112`
  et `:161`). Un `slice_count` hors bornes remonte donc au médecin en « service
  indisponible ». À corriger — voir §9.

---

## 9. Une première tâche

Trois chantiers courts, réels, et qui font traverser toute la boucle (lire → corriger →
vérifier → PR). Prenez-en un.

1. **Validation des bornes côté API.** Ajouter `[Range]` sur `SliceCount` et contraindre
   `Direction` dans `SegmentPropagateRequestDto` (`DatasetDto.cs:218` et `:222`), puis
   distinguer 404/422 de 503 dans `DatasetEndpoints.cs`. *Touche : backend. Apprend :
   ports & adaptateurs, codes HTTP, DTOs.*
2. **Remplacer `frontend/README.md`** par un vrai README du frontend : structure de
   `src/`, comment lancer avec et sans backend, où vit la visionneuse. *Touche :
   documentation. Apprend : le frontend, en le décrivant.*
3. **Nettoyer les avertissements de lint** : la variable inutilisée de
   `patients/[id]/page.tsx:346`, et les cinq erreurs ruff de
   `ml/tools/eval_medsam2_bifurcation.py`. *Touche : les deux couches. Apprend : les
   outils de vérification.*

---

## 10. Où demander

Lisez d'abord [`feuille-de-route.md`](feuille-de-route.md) : la question « est-ce que
c'est censé marcher ? » y a souvent déjà sa réponse, et beaucoup de choses sont
volontairement inachevées. Ensuite, `git log` sur le fichier concerné — les messages de
commit de ce dépôt disent *pourquoi*, et vous y trouverez souvent la personne à qui
parler.
