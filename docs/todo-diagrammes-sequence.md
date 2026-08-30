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

**État au 30 août 2026.** A2, A4, A5 et A6 sont faits, A1 a réglé sa partie structurelle. Le contrôle
d'intégration est à **14/19**.

Deux entrées ont été ajoutées depuis, à la suite des décisions §§11-12 de
[`decisions.md`](decisions.md) : **A6**, poser les emplacements décidés — les analyses
survivent aujourd'hui à un `docker compose down -v` par chance, pas par conception — et
**B2**, corriger le masque dans le navigateur.

**Une tâche est prioritaire sur toutes les autres, et ce n'est pas la plus visible.** Le pas
d'échantillonnage du recadrage vit à deux endroits, avec deux résultats différents (617
coupes contre 623). Tant que ce n'est pas unifié, monter le cache de masques en écriture
**détruit 3,3 Go** de calcul irrécupérable. C'est du risque, pas de la conception.

---

## Diagramme 1 — `worker-serie-dicom`

| Interaction du diagramme | État | Écart |
|---|---|---|
| `POST /analyze` → `AnalysisCommand` | ✅ | |
| `resolve_model`, repli annoncé dans `warnings` | ✅ | vérifié en exécution : `model_used` ≠ `model_requested` |
| série absente → `SeriesUnavailable` → **422** | ✅ | vérifié : 422 rendu sur un chemin inexistant |
| boucle par côté → `Adapter.measure(...)` | ✅ | repliée en `measure_sides()` : les deux côtés en **une** passe, `/health` rend `stub:false` |
| `load_series`, `find_neck`, `segment`, `pick_diameters` | ✅ | exercé en conteneur : valeurs identiques à `data/features.csv` |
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
| **`ML` écrit `/data/outputs/{patient_id}/analyses/{analysis_id}/`** | ❌ | **A3** — `/data/outputs` est vide, `analysis_bundle` n'est jamais appelé |
| `ML` → `Job` : 200 `{carotides, warnings, recommendation}` | ✅ | |
| `Job` → `DB` : `Completed` ou `Failed` + motif | ✅ | `Fail(ex.Message)` écrit bien la raison |
| Sondage `GET /analysis/{id}` → statut | ✅ | |
| `GET /analysis/{id}` → 200 résultat + `warnings` | ✅ | **A4 fait** — vérifié en exécution : `model_used: base` pour une demande `finetuned`, avec la raison |
| `GET /analysis/{id}/outputs` → liste | ✅ | **A5 fait** — 9 artefacts servis, `kind` conforme au contrat des fixtures |
| `GET …/outputs/carotid_seg.dcm` → gzip | ✅ | **A5 fait** — 34,33 Mo → 0,073 Mo, facteur **467** |
| auth + liste blanche + compression sur ces routes | ✅ | 401 sans jeton ; `analysis.json` et `../../../etc/passwd` → 404 |

---

## Ce qu'il reste à faire

### A1 — Mettre la chaîne de mesure dans l'image du worker — **FAIT le 30 août**

La chaîne vivait dans `ml/tools/`, que le `Dockerfile` ne copie pas : en conteneur,
`available()` était faux, `resolve_measurer()` retombait sur le bouchon, et **six flèches du
diagramme 1 n'étaient jamais parcourues**.

- [x] Déplacer la chaîne dans un paquet copié par l'image : cinq modules passent de
      `ml/tools/` à **`ml/imaging/`**, à côté de `domain/`, `models/` et `measurement/`.
- [x] Ajouter les dépendances correspondantes — numpy, scipy, pydicom. Image du worker :
      **594 Mo**.
- [x] **Installer le paquet TotalSegmentator dans l'image** — code seulement, avec torch
      depuis l'index **CPU** (la roue CUDA ajoute des gigaoctets pour rien).
      `totalseg.available()` teste `import totalsegmentator.python_api`, et `run_cli` appelle
      ensuite l'exécutable : les deux doivent être satisfaits.
- [x] **Déposer les poids sur le volume**, pas dans l'image : `/data/models/totalsegmentator/`
      désigné par `TOTALSEG_HOME_DIR`, rempli par un **service d'approvisionnement** distinct
      sous profil Compose. Décidé en [`decisions.md`](decisions.md) §11 — le code et les poids
      n'ont pas le même cycle de vie, et un build qui télécharge cesse d'être reproductible.
- [x] Passer le `device` par défaut de `run_cli` de `mps` à `cpu` côté worker. `mps` est
      Apple Metal ; il n'existe pas dans un conteneur Linux.
- [x] **Unifier le pas d'échantillonnage du recadrage — FAIT.** `profile_step()` dans
      `ml/imaging/neck_bounds.py` est désormais le seul endroit qui décide du pas.
      Constat d'origine :
      `ml/tools/feature_table.py` échantillonne le profil d'air à `len(série) // 150`,
      `ml/measurement/totalseg_adapter.py` à `1`. Mesuré sur une étude : 617 coupes contre
      623, donc **des empreintes différentes**. Or `mask_cache.verify()` ne se contente pas
      d'avertir sur une empreinte qui diverge : il **purge**. Monter `/data/derived` en
      écriture avant cette correction détruirait **3,3 Go de masques** — une douzaine
      d'heures de calcul que le conteneur ne sait pas refaire.
- [x] Monter `/data/derived` en **lecture seule** d'ici là ; en écriture seulement une fois
      le pas unifié. **Le pas est unifié, mais le montage n'a pas été basculé** : la bascule
      redonne à `verify()` le pouvoir de purger, et attend une décision explicite. Tant
      qu'elle n'est pas prise, le worker ne peut pas inférer en conteneur — il sert des
      masques pré-calculés par l'outillage hôte.

*Mesure du progrès* — le motif d'indisponibilité a changé de nature, ce qui vaut mieux
qu'un compteur :

| Avant | Après le déplacement |
|---|---|
| « chaîne non importable : `ml/tools/` n'est pas dans l'image du worker » | « **TotalSegmentator n'est pas installé dans cet environnement** » |
| « TotalSegmentator n'est pas installé » | `/health` : `{"stub": false, "measurer": "totalsegmentator"}` |

Le problème de structure puis celui d'installation sont réglés : le mesureur réel répond
en conteneur, sans avertissement de repli.

> **Un piège rencontré, à ne pas reproduire.** Ruff classait `imaging` en dépendance tierce
> et le triait donc **avant** `import common`, qui pose la racine `sys.path` — les cinq
> outils de l'hôte ne démarraient plus, alors que `ruff check` était vert. Il a fallu les
> **lancer** pour s'en apercevoir. `imaging` est désormais déclaré première partie.

*Fin :* `DEEPBRIDGE_MEASURER=totalsegmentator` démarre sans lever, et le contrôle
d'intégration ne rapporte plus « Repli sur le BOUCHON ».

### A2 — Exercer la composition de l'adaptateur réel — **FAIT le 30 août**

Les fonctions de la chaîne sont éprouvées une par une dans les notebooks 02 et 04. **Leur
enchaînement par `TotalSegmentatorMeasurer.measure()` n'a jamais tourné de bout en bout**
(`pipeline-analyse.md` §11). Les deux points de refus du diagramme — bornage impossible,
minimum au plancher — sont écrits mais jamais déclenchés en conditions réelles.

- [x] Faire tourner l'adaptateur sur une série du corpus, hors conteneur, et consigner le
      résultat. Étude `…20210118174910223_CT`, masques relus depuis le cache, **~75 s par
      côté** :

      | Côté | d_sténose | d_distal | d_bulbe | NASCET |
      |---|---|---|---|---|
      | droite | 3,05 mm | 3,44 mm | 7,71 mm | 11 % |
      | gauche | 1,63 mm | 3,93 mm | 7,99 mm | 59 % |

      **Identiques au chiffre près** à ce que `feature_table.py` avait mesuré et consigné
      dans `features.csv` (11,3 % et 58,6 %). Le worker et l'outillage calculent enfin la
      même chose — c'est ce que le point 0 visait, vérifié par la composition et non par
      comparaison d'empreintes.
- [x] Faire tourner l'adaptateur sur la série au champ de vue serré, celle que `find_neck`
      refuse, et vérifier que le refus remonte bien en 422 plutôt qu'en 500. Étude
      `…20210119121245201_CT` : `ValueError` en 6 s, requalifiée en `MeasurementRefused` par
      le cas d'usage — donc **422**, avec un motif lisible : « Bornage cervical impossible :
      Plage cervicale suspecte (57 mm < 60 mm) ».

*Dépend de* [#39](https://github.com/Master-2-MIAGE-MBDS-ANTENNES/tpi-haiti-25-26-deepbridge-group1/pull/39) :
sans l'unification du pas d'échantillonnage, l'adaptateur n'aurait pas trouvé le cache — il
aurait déclenché une inférence complète, ou purgé.

*Fin :* les deux branches `alt` de refus du diagramme 1 sont observées au moins une fois.

### A3 — Écrire les sorties depuis le worker

Le diagramme montre `ML -> VOL : écrit /data/outputs/{patient_id}/analyses/{analysis_id}/`. Cela n'arrive jamais :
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
- [ ] Écrire sous `/data/outputs/{patient_id}/analyses/{analysis_id}/` : `analysis_bundle`
      reçoit déjà `dest_root` en paramètre, donc c'est l'appelant qui compose la hiérarchie.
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

### A6 — Poser les emplacements décidés — **FAIT le 30 août**

- [x] `/data/outputs` passe du volume nommé `ml_outputs` à un **bind hôte**. Le volume était
      **vide** au moment de la bascule : rien à migrer, sa déclaration est retirée.
- [x] Arborescence `<patient_id>/analyses/<analysis_id>/`. N'a rien coûté : la route
      chargeait déjà l'analyse avant de construire le chemin. **L'URL servie ne mentionne
      pas le patient** — `/analysis/{id}/outputs/{fichier}` — donc un dossier déplacé n'a
      aucun effet sur l'API.
- [x] Dossier **auto-descriptif** : `payload()` recevait `patient` sans jamais s'en servir.
      Le manifeste porte maintenant `patient`, `series_instance_uid` et `generated_at`.
- [x] `shm_size: 2gb` et `mem_limit: 6g` sur le service `ml`.

*Constaté après déploiement* :

```
bind  /data/outputs  rw=true    écriture OK
bind  /data/derived  rw=false   136 études visibles, écriture refusée
mem_limit 6 Go       shm_size 2 Go
```

Le contrôle d'intégration passe de **14/19 à 15/19**.

> **Un effet de bord qui n'en est pas un.** `Series` lisait le `SeriesInstanceUID` pour
> valider qu'un dossier ne contient qu'une série, puis le **jetait**. Il est conservé : sur
> l'étude testée, le nom du répertoire porte `1.2.840.113619…` et l'UID réel
> `2.16.840.1.113669…`. Sans lui, un lot sorti de son contexte ne se rattache plus à son
> DICOM.

> **Ce que `mem_limit` ne fait pas.** Il ne corrige pas la file : `AnalysisProcessorService`
> lance toujours les traitements sans plafond (`_ = ProcessAsync(...)`). La limite rend la
> panne **attribuable** au lieu d'un code 137 muet. Borner la file reste à faire.

---

### B2 — Corriger le masque dans le navigateur

Décidé le 30 août ([`decisions.md`](decisions.md) §12), en renversant `flux-analyse.md` §5.2 :
son estimation — « des semaines de travail » — supposait un éditeur écrit de zéro. Vérifié
dans ce dépôt : `BrushTool`, `EraserTool` et `RegionSegmentPlusTool` sont **déjà enregistrés**
dans le viewer, la bibliothèque livre les ciseaux et `LabelmapEditWithContour`,
`createLabelmapMemo` fournit l'annulation, et la **lecture** d'un DICOM SEG est déjà écrite.

- [ ] **Exporter** le labelmap corrigé en DICOM SEG — `generateSegmentation`
      d'`@cornerstonejs/adapters`, le symétrique exact de `createFromDICOMSegBuffer` déjà
      utilisé dans `SegmentationPanel.tsx`.
- [ ] **Une route POST** pour déposer une révision : `AnalysisOutputEndpoints.cs` n'a
      aujourd'hui aucun `MapPost`. Une révision est un fichier **de plus**
      (`carotid_seg.revN.dcm`), jamais un remplacement.
- [ ] **Re-déclencher la mesure** sur le masque corrigé et afficher l'écart avec la mesure
      machine. Une correction qui ne change aucun chiffre est un outil de dessin.

*Fin :* un médecin retouche une lumière, la révision est enregistrée avec sa provenance, et
le NASCET affiché change.

---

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

0. ~~**Unifier le pas d'échantillonnage du recadrage**~~ — fait le 30 août (PR #39). C'est
   ce qui a rendu A2 et A6 possibles sans risque.
1. ~~**A6 — poser les emplacements**~~ — fait le 30 août.
2. ~~**Installer TotalSegmentator**~~ — fait le 30 août (PR #43). Paquet dans l'image
   (2,88 Go, torch CPU), **poids sur le volume** via le service `ml-weights` (§11), `device`
   passé à `cpu`.
3. ~~**A2 / A1 — exercer la composition de l'adaptateur réel**~~ — fait le 30 août. Deux
   corrections l'ont rendue tenable, l'une et l'autre trouvées **en exécutant**, pas en
   relisant :
   - *le repliement* (PR #43) — un appel par côté rechargeait et resegmentait tout.
     `measure_sides()` fait les deux côtés en une passe ;
   - *le pic mémoire* (PR #44) — **7,64 Gio → 1,02 Gio**. Le pic n'était pas dans nnU-Net
     mais dans `distance_transform_edt`, appelée sur le masque entier : 1,29 Go de float64
     pour une carotide qui occupe moins d'un centième du volume. Elle est désormais
     calculée sur la boîte englobante, bordée d'une couche de fond — résultat identique,
     vérifié au chiffre près contre `data/features.csv`.
4. **A3** — écrire les sorties. Demande d'abord de faire entrer `analysis_bundle` dans
   l'image, puis de trancher ce que rend le port de mesure.
5. **B2 — corriger dans le navigateur.** Dépend de A6 (où déposer la révision) et d'une route
   POST ; le reste est déjà installé.
6. **B1** — l'upload depuis l'interface. Y ajouter l'affichage d'`error_message`, qui remonte
   déjà de l'API.
7. **Basculer `/data/derived` en écriture** — le pas d'échantillonnage étant unifié, la
   raison de le garder en lecture seule a disparu. Tant que ce n'est pas fait, le worker ne
   sait pas inférer en conteneur : il sert des masques pré-calculés par l'outillage hôte.
   La bascule redonne à `verify()` le pouvoir de purger, d'où une décision explicite.
8. Mettre le diagramme à jour, une fois les points 2 à 4 acquis.

**B1 ne dépend de rien** : à prendre en parallèle si quelqu'un travaille sur le frontend.
**Le point 0 ne se reporte pas** : il ne coûte presque rien et il évite une perte sèche.

Les écarts sont suivis en parallèle dans
[`feuille-de-route.md`](feuille-de-route.md), item 1. Ce document-ci les regarde par le
diagramme ; celui-là les regarde par les items du sujet.
