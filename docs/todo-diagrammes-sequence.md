# TODO — faire respecter les diagrammes de séquence

Les deux diagrammes de [`diagrammes-sequence.md`](diagrammes-sequence.md) décrivent le
comportement **visé**. Ce document liste ce qui manque pour que le code le tienne, et
seulement cela : chaque ligne renvoie à un fichier et à un écart constaté.

**Méthode.** Chaque interaction des deux `.puml` a été confrontée au code de `main` et,
quand c'était possible, à une exécution de la stack reconstruite. Les statuts ne viennent
pas d'une lecture d'intention.

> `ml/tests/test_diagram_matches_code.py` vérifie déjà que les **symboles** nommés dans les
> flèches existent dans le code. C'est une garde utile contre les renommages, mais elle ne
> dit rien du **comportement** : un symbole peut exister et n'être jamais appelé. C'est
> exactement le cas de `analysis_bundle` et de `OUTPUT_ROOT`. Le présent document couvre ce
> que ce test ne peut pas voir.

**État au 30 août 2026** — **3 écarts restants sur 5**, dont un à moitié franchi. A4 et A5
sont faits ; A1 a réglé sa partie structurelle. Le contrôle d'intégration est à **14/19**.

Ce qui reste tient en une phrase : **une seule installation sépare le worker d'une mesure
réelle**. La chaîne est dans l'image depuis le 30 août ; il manque TotalSegmentator, qui
tire torch et nnU-Net. C'est une décision de coût, plus un problème de structure — et A2 et
A3 en dépendent tous les deux.

---

## Diagramme 1 — `worker-serie-dicom`

| Interaction du diagramme | État | Écart |
|---|---|---|
| `POST /analyze` → `AnalysisCommand` | ✅ | |
| `resolve_model`, repli annoncé dans `warnings` | ✅ | vérifié en exécution : `model_used` ≠ `model_requested` |
| série absente → `SeriesUnavailable` → **422** | ✅ | vérifié : 422 rendu sur un chemin inexistant |
| boucle par côté → `Adapter.measure(...)` | ❌ | **A1** — c'est encore `StubMeasurer` qui répond, faute de TotalSegmentator installé |
| `load_series`, `find_neck`, `segment`, `pick_diameters` | ⚠️ | **A1 à moitié** — la chaîne est dans l'image depuis le 30 août ; la segmentation n'y tourne pas encore |
| `find_neck` invalide → `ValueError` → refus | ⚠️ | écrit, jamais exercé (**A2**) |
| minimum au plancher → côté non recevable | ⚠️ | idem (**A2**) |
| `domain.assess`, `domain.recommend` | ✅ | |
| `MeasurementRefused` → **422** | ✅ | vérifié |
| `to_dto()` + rédaction du français | ✅ | |

Le diagramme est donc **respecté dans sa structure** : les couches, les ports et les points
de refus sont en place et exercés. Ce qui manque est que la branche « mesure réelle » n'est
atteignable nulle part en conteneur.

## Diagramme 2 — `flux-frontend-backend-worker`

| Interaction du diagramme | État | Écart |
|---|---|---|
| OIDC Keycloak, jeton | ✅ | 401 sans jeton, 200 avec |
| `POST /patients/{id}/dicom/upload` → écrit `/data/uploads` → 201 | ⚠️ | la route marche ; **B1** l'appel du frontend est cassé |
| `POST /analysis` → `INSERT Pending` → `Enqueue` → 201 | ✅ | |
| `Job` → `MarkRunning` | ✅ | |
| `Job` résout `IAnalysisEngine` | ✅ | |
| `Job` → `POST http://ml:8000/analyze` | ✅ | **acquis le 30 août** — le worker journalise l'appel reçu |
| `ML` lit `/data/dataset` et `/data/uploads` en `ro` | ✅ | chemins identiques dans les deux conteneurs |
| **`ML` écrit `/data/outputs/{analysis_id}/`** | ❌ | **A3** — `/data/outputs` est vide, `analysis_bundle` n'est jamais appelé |
| `ML` → `Job` : 200 `{carotides, warnings, recommendation}` | ✅ | |
| `Job` → `DB` : `Completed` ou `Failed` + motif | ✅ | `Fail(ex.Message)` écrit bien la raison |
| Sondage `GET /analysis/{id}` → statut | ✅ | |
| `GET /analysis/{id}` → 200 résultat + `warnings` | ✅ | **A4 fait** — vérifié en exécution : `model_used: base` pour une demande `finetuned`, avec la raison |
| `GET /analysis/{id}/outputs` → liste | ✅ | **A5 fait** — 9 artefacts servis, `kind` conforme au contrat des fixtures |
| `GET …/outputs/carotid_seg.dcm` → gzip | ✅ | **A5 fait** — 34,33 Mo → 0,073 Mo, facteur **467** |
| auth + liste blanche + compression sur ces routes | ✅ | 401 sans jeton ; `analysis.json` et `../../../etc/passwd` → 404 |

---

## Ce qu'il reste à faire

### A1 — Mettre la chaîne de mesure dans l'image du worker — **à moitié fait**

La chaîne vivait dans `ml/tools/`, que le `Dockerfile` ne copie pas : en conteneur,
`available()` était faux, `resolve_measurer()` retombait sur le bouchon, et **six flèches du
diagramme 1 n'étaient jamais parcourues**.

- [x] Déplacer la chaîne dans un paquet copié par l'image : cinq modules passent de
      `ml/tools/` à **`ml/imaging/`**, à côté de `domain/`, `models/` et `measurement/`.
- [x] Ajouter les dépendances correspondantes — numpy, scipy, pydicom. Image du worker :
      **594 Mo**.
- [ ] **Installer TotalSegmentator dans l'image.** `totalseg.available()` teste
      `import totalsegmentator.python_api`, et `run_cli` appelle ensuite l'exécutable. Le
      paquet tire torch et nnU-Net : plusieurs gigaoctets. C'est une décision de coût, plus
      un problème de structure.
- [ ] Passer le `device` par défaut de `run_cli` de `mps` à `cpu` côté worker. `mps` est
      Apple Metal ; il n'existe pas dans un conteneur Linux.
- [ ] Monter `/data/derived` en écriture pour le worker, **ou** faire écrire le cache de
      masques sous `/data/outputs`. `derived_root` désigne un chemin que
      `infra/docker-compose.yml` ne monte pas — l'écriture partirait dans la couche du
      conteneur.

*Mesure du progrès* — le motif d'indisponibilité a changé de nature, ce qui vaut mieux
qu'un compteur :

| Avant | Après le déplacement |
|---|---|
| « chaîne non importable : `ml/tools/` n'est pas dans l'image du worker » | « **TotalSegmentator n'est pas installé dans cet environnement** » |

Le problème de structure est réglé ; il reste un problème d'installation.

> **Un piège rencontré, à ne pas reproduire.** Ruff classait `imaging` en dépendance tierce
> et le triait donc **avant** `import common`, qui pose la racine `sys.path` — les cinq
> outils de l'hôte ne démarraient plus, alors que `ruff check` était vert. Il a fallu les
> **lancer** pour s'en apercevoir. `imaging` est désormais déclaré première partie.

*Fin :* `DEEPBRIDGE_MEASURER=totalsegmentator` démarre sans lever, et le contrôle
d'intégration ne rapporte plus « Repli sur le BOUCHON ».

### A2 — Exercer la composition de l'adaptateur réel

Les fonctions de la chaîne sont éprouvées une par une dans les notebooks 02 et 04. **Leur
enchaînement par `TotalSegmentatorMeasurer.measure()` n'a jamais tourné de bout en bout**
(`pipeline-analyse.md` §11). Les deux points de refus du diagramme — bornage impossible,
minimum au plancher — sont écrits mais jamais déclenchés en conditions réelles.

- [ ] Faire tourner l'adaptateur sur une série du corpus, hors conteneur, et consigner le
      résultat.
- [ ] Faire tourner l'adaptateur sur la série au champ de vue serré, celle que `find_neck`
      refuse, et vérifier que le refus remonte bien en 422 plutôt qu'en 500.

*Fin :* les deux branches `alt` de refus du diagramme 1 sont observées au moins une fois.

### A3 — Écrire les sorties depuis le worker

Le diagramme montre `ML -> VOL : écrit /data/outputs/{analysis_id}/`. Cela n'arrive jamais :
`analysis_bundle` est complet mais n'est appelé nulle part depuis `/analyze`, et
`OUTPUT_ROOT` est une constante morte — une seule occurrence dans tout `ml/`.

**Bloqué par A1, et pour deux raisons distinctes** — constaté le 30 août en préparant ce
chantier, pas supposé :

1. **`analysis_bundle` n'est toujours pas importable.** Le déplacement de A1 a fait entrer la
   chaîne de mesure dans l'image, mais pas le lot de sorties : `analysis_bundle` est resté
   dans `ml/tools/`, et il tire matplotlib et nibabel. À déplacer à son tour, ou à découper.
2. **Le port ne rend pas de quoi construire un lot.** `build(analysis_id, patient, series_,
   kept, volume, spacing, seg, ...)` exige le volume recadré et la segmentation. Or
   `DiameterMeasurer.measure()` rend **trois flottants**, et rien d'autre. Le bouchon, lui,
   ne produit aucune segmentation.

Le second point est le plus structurant : A3 demande une **décision de conception sur le
port**, pas seulement un appel de fonction. Soit le port rend un objet plus riche, soit le
cas d'usage obtient la segmentation autrement.

- [ ] Faire entrer `analysis_bundle` dans l'image, comme la chaîne de mesure l'a été.
- [ ] Décider ce que le port de mesure rend : trois flottants, ou de quoi écrire un lot.
- [ ] Appeler `analysis_bundle.build(...)` depuis `/analyze`.
- [ ] Prévoir la purge de `/data/outputs` : rien ne l'efface aujourd'hui.

*Fin :* après une analyse, `/data/outputs/{id}/` contient les masques, les aperçus, le
profil, le rapport et le payload.

### A4 — Remonter `warnings` jusqu'à la réponse de l'API — **FAIT le 30 août**

Le diagramme fait remonter `warnings` du worker jusqu'au frontend. L'adaptateur HTTP les
**lisait déjà** et les journalisait, puis les jetait en construisant `AnalysisEngineResult`,
qui ne portait pas ces champs : l'information mourait à un maillon de sa destination.

- [x] `warnings`, `model_requested` et `model_used` traversent `AnalysisEngineResult`,
      l'entité `Analysis`, la base et le DTO. Migration `AddAnalysisWarningsAndModelUsed`.
- [x] Rien à changer côté client : le frontend les typait déjà en optionnel et
      `WarningsPanel` sait les afficher.

*Constaté* — une analyse demandée en `finetuned`, sur une série réelle du corpus :

```
model_requested : finetuned
model_used      : base
warnings        : « Repli sur le BOUCHON : les diamètres servis ne proviennent pas du DICOM »
                  « Poids introuvables pour la variante 'finetuned' »
```

Un repli n'est donc plus invisible. **Tant que A1 n'est pas fait, c'est ce qui empêche une
mesure de bouchon de passer pour une mesure** — la garde compte d'autant plus.

> **Précision apportée par ce chantier.** Ce document affirmait que la raison d'un échec ne
> remontait pas. C'est faux : `ErrorMessage` était **déjà** dans `AnalysisDto` — le
> compilateur l'a signalé par un doublon. La raison remonte jusqu'au client ; c'est le
> **frontend** qui ne la lit pas. L'écart existe, il est côté interface (voir B1).

### A5 — Servir les sorties — **FAIT le 30 août**

- [x] `GET /analysis/{id}/outputs` — la liste `{name, kind, bytes, url}`.
- [x] `GET /analysis/{id}/outputs/{fichier}` — le fichier lui-même.
- [x] Les trois exigences que le diagramme porte en note.

*Constaté*, sur un lot réel déposé dans le volume :

| Exigence | Résultat |
|---|---|
| authentification | 401 sans jeton |
| liste blanche | `analysis.json` → 404, `../../../etc/passwd` → 404, `report.md` → 200 |
| compression | 34,33 Mo → **0,073 Mo**, facteur **467** |

La liste est construite en **lisant le répertoire**, pas en croyant le bloc `artifacts`
d'`analysis.json`. La liste blanche est donc la même pour les deux routes — elles ne peuvent
pas diverger — et le nom demandé doit correspondre à une entrée réellement listée : il n'y a
nulle part de concaténation d'un chemin fourni par l'appelant.

Sur une analyse existante dont le worker n'a rien écrit, la route rend une **liste vide**, pas
un 404 : « analyse inconnue » et « pas encore de sorties » ne sont pas la même chose. **Tant
que A3 n'est pas fait, c'est le cas nominal de toute analyse réelle.**

> **Une régression trouvée par un cas limite de ce chantier.** En demandant `/outputs` sur une
> analyse *antérieure* à la migration de A4, on obtenait un 500 : la colonne `warnings` avait
> été créée avec un défaut de chaîne vide, qui n'est pas du JSON. Les 369 analyses existantes
> étaient devenues illisibles, `GET /analysis/{id}` compris. Corrigé.
>
> **Leçon à retenir pour les migrations :** une colonne non-nullable avec conversion doit être
> éprouvée sur une ligne **antérieure**. Aucun de nos contrôles ne le fait — `integration_check.py`
> crée toujours ses propres données, donc toujours neuves.

### B1 — Réparer l'appel d'upload côté frontend

Le diagramme montre un dépôt de série qui aboutit. La route backend fonctionne, mais l'appel
du frontend ne peut pas réussir :

- [ ] `DicomUploadModal` envoie le champ **`files`** là où l'endpoint attend **`file`**, et
      **sans en-tête `Authorization`**.
- [ ] L'upload produit un **fichier** (`{patientId}/{guid}_{nom}`) là où une analyse porte
      sur un **répertoire** de série : le chemin rendu n'est pas utilisable tel quel par
      `POST /analysis`. À ranger en `patient/étude/série`.

*Fin :* un dépôt depuis l'interface produit un dossier par série, et le chemin rendu est
accepté par `POST /analysis`.

---

## Le diagramme lui-même est à corriger

Faire respecter un diagramme suppose qu'il dise encore la vérité. **`flux-frontend-backend-worker.puml`
est périmé sur deux points**, tous deux en sa faveur :

- [ ] Le bloc `alt` oppose « **AUJOURD'HUI** — MockAnalysisEngine » à « **CIBLE** —
      adaptateur HTTP ». La branche cible est atteinte depuis le 30 août : `MlWorkerAnalysisEngine`
      est enregistré et l'appel `http://ml:8000/analyze` a lieu. Le `alt` n'a plus de raison
      d'être — garder la seule branche réelle.
- [ ] La note finale dit « **Ce qui manque** : l'adaptateur HTTP vers le worker, et les deux
      routes `/outputs` ». L'adaptateur ne manque plus ; les routes si.

Corriger le diagramme fait aussi tomber une incohérence de lecture : le groupe
`CIBLE — routes non écrites à ce jour` reste juste, l'autre non.

---

## Ordre recommandé

**Faits.** A4 (les avertissements remontent), A5 (les sorties sont servies), et la partie
structurelle de A1 — la chaîne d'imagerie est dans l'image.

**Reste, par ordre de dépendance :**

1. **Installer TotalSegmentator dans l'image** — dernier reliquat de A1, et le point qui
   commande tout le reste. Décision de coût : plusieurs gigaoctets. À faire avec le passage
   du `device` de `mps` à `cpu` et le montage de `/data/derived`.
2. **A2** — exercer la composition de l'adaptateur réel, qui n'a jamais tourné de bout en
   bout. Immédiatement possible une fois le point 1 acquis, et c'est lui qui prouve que la
   chaîne tient.
3. **A3** — écrire les sorties. Demande d'abord de faire entrer `analysis_bundle` dans
   l'image, puis de trancher ce que rend le port de mesure.
4. **B1** — l'upload depuis l'interface, indépendant de tout ce qui précède. Y ajouter
   l'affichage d'`error_message`, qui remonte déjà de l'API.
5. Mettre le diagramme à jour, une fois les points 1 à 3 acquis.

Le point 4 ne dépend de rien : à prendre en parallèle si quelqu'un d'autre travaille sur le
frontend.

Les écarts sont suivis en parallèle dans
[`feuille-de-route.md`](feuille-de-route.md), item 1. Ce document-ci les regarde par le
diagramme ; celui-là les regarde par les items du sujet.
