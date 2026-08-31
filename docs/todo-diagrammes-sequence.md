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

Le diagramme est donc **respecté**, structure et branche « mesure réelle » comprises : cette
dernière est atteignable en conteneur depuis le 30 août, et rend les mêmes chiffres que
l'outillage hôte. Ce qui manque désormais tient à un montage — `/data/derived` est en lecture
seule, donc le worker ne sait pas *inférer* en conteneur : il sert des masques pré-calculés.

## Diagramme 2 — `flux-frontend-backend-worker`

| Interaction du diagramme | État | Écart |
|---|---|---|
| OIDC Keycloak, jeton | ✅ | 401 sans jeton, 200 avec |
| `POST /patients/{id}/dicom/upload` → écrit `/data/uploads` → 201 | ✅ | **B1 fait** — un dépôt rend un répertoire de série, analysable tel quel |
| `POST /analysis` → `INSERT Pending` → `Enqueue` → 201 | ✅ | |
| `Job` → `MarkRunning` | ✅ | |
| `Job` résout `IAnalysisEngine` | ✅ | |
| `Job` → `POST http://ml:8000/analyze` | ✅ | **acquis le 30 août** — le worker journalise l'appel reçu |
| `ML` lit `/data/dataset` et `/data/uploads` en `ro` | ✅ | chemins identiques dans les deux conteneurs |
| **`ML` écrit `/data/outputs/{patient_id}/analyses/{analysis_id}/`** | ✅ | **A3 fait** — `analysis_bundle` est dans l'image et appelé depuis `/analyze` |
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

### A3 — Écrire les sorties depuis le worker — **FAIT le 30 août**

Le diagramme montre `ML -> VOL : écrit /data/outputs/{patient_id}/analyses/{analysis_id}/`. Cela n'arrive jamais :
`analysis_bundle` est complet mais n'est appelé nulle part depuis `/analyze`, et
`OUTPUT_ROOT` est une constante morte — une seule occurrence dans tout `ml/`.

**Était bloqué par A1, pour deux raisons distinctes** — constatées le 30 août en préparant
ce chantier, pas supposées :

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

- [x] Faire entrer `analysis_bundle` dans l'image : déplacé de `ml/tools/` à
      `ml/analysis_bundle/`, copié par le `Dockerfile`, matplotlib ajouté aux dépendances
      (`previews.py` force le backend Agg, donc rien de graphique n'entre).
- [x] **Décider ce que le port de mesure rend.** Ni trois flottants, ni la segmentation :
      `measure_sides` reçoit un `OutputRequest` optionnel et rend un `SidesMeasurement`
      (`sides`, `warnings`, `bundle`). Le lot s'écrit dans la MÊME passe, pendant que la
      segmentation est encore en main. Un port séparé la relirait depuis le cache — une
      passe de plus sur des centaines de mégaoctets pour un résultat identique. Et rendre
      `seg` ou `volume` à l'appelant ferait revivre le tableau de 0,7 Go dans plusieurs
      cadres à la fois, c'est-à-dire exactement ce qui faisait tuer le conteneur.
- [x] Appeler `analysis_bundle.build(...)` depuis `/analyze`.
- [x] Écrire sous `/data/outputs/{patient_id}/analyses/{analysis_id}/`. **Ce que le document
      ne disait pas :** `POST /analyze` ne recevait aucun `patient_id`, alors que
      `AnalysisOutputEndpoints.OutputDirectory` lit cette hiérarchie. A3 traverse donc les
      deux côtés — le champ est ajouté au contrat du worker et envoyé par
      `MlWorkerAnalysisEngine`. Il reste **optionnel** : les sondes du contrôle
      d'intégration n'ont pas de patient, elles mesurent sans rien déposer plutôt que
      d'être refusées ou de semer des dossiers orphelins.
- [ ] Prévoir la purge de `/data/outputs` : rien ne l'efface aujourd'hui.

> **Un lot manquant ne fait pas échouer l'analyse.** Les diamètres sont le livrable
> clinique ; le rapport les accompagne. Faire échouer l'analyse entière parce qu'un PNG n'a
> pas pu s'écrire retirerait au médecin le chiffre qu'il attend. L'échec est en revanche
> **annoncé** dans `warnings` : un lot silencieusement absent ressemble à une analyse
> réussie.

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
>
> *Refermé le 30 août avec B1* : le frontend déclare et affiche `error_message`, et l'API
> ne l'enrobe plus de JSON avant de le lui rendre.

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

### A7 — Servir les routes attendues par le frontend — **FAIT le 30 août**

Trois contrôles rouges portaient sur des routes interrogées au chargement de l'interface.
Deux n'existaient pas côté .NET : elles étaient servies par `ml/tools/fixture_server.py`,
d'où le contournement inscrit dans `frontend/.env.local`. La troisième était un défaut de
liaison.

- [x] **`GET /patients/` sans paramètres rendait 400.** `skip` et `limit` étaient déclarés
      non nullables : la requête était rejetée **avant** d'entrer dans la route, ce qui
      rendait `if (limit <= 0) limit = 20;` inatteignable. Valeurs par défaut posées ; le
      garde-fou reste utile pour un `limit` négatif.
- [x] **`GET /segment/status`** relaie le worker par un client typé **distinct** de celui de
      l'analyse, à 5 s — partager le client de l'analyse lui imposerait son délai de dix
      minutes. Un worker injoignable rend **200 avec `available: false` et son motif**,
      jamais 502 : une 502 ferait afficher « Erreur API » à la place du motif, qui est
      justement ce que le médecin doit lire.
- [x] **`GET /dataset/series`** lit `manifest.csv`, ne retient que les séries `is_tsa` et
      écarte celles inscrites au manifeste mais absentes du disque. Proposer une série qui
      échouera à l'analyse est pire que ne pas la proposer.

> **Un défaut du contrat de fixtures, corrigé au passage.** L'identifiant de série y était
> construit comme `date_description`. Cette forme n'est **pas unique** : sur les 135 séries
> TSA du manifeste, **sept paires la partagent** — même jour, même description. La
> visionneuse s'en sert comme clé ; deux séries indiscernables lui feraient afficher l'une
> pour l'autre. Invisible tant que 20 séries seulement sont extraites, certain au premier
> corpus complet. L'identifiant est désormais le **chemin relatif**, unique par
> construction (135/135) ; l'affichage passait déjà par `label`.

**Laissé de côté sciemment :** `GET /dataset/series/{id}/files` et le service des coupes.
D'où l'**omission de `files_url`** — publier une URL qui rend 404 rendrait la visionneuse
pire qu'avec son repli actuel. `series_instance_uid` reste nul : le lire demande d'ouvrir un
DICOM, donc une dépendance .NET nouvelle (fo-dicom), et le frontend le déclare optionnel.

*Fin :* le contrôle d'intégration passe de **16/19 à 19/19**. Vérifié par requêtes
authentifiées directes ; **le test par l'interface n'a pas été mené à son terme**, il
s'arrête à l'écran de connexion Keycloak.

---

### B2 — Corriger le masque dans le navigateur — **FAIT le 30 août**

Décidé le 30 août ([`decisions.md`](decisions.md) §12), en renversant `flux-analyse.md` §5.2 :
son estimation — « des semaines de travail » — supposait un éditeur écrit de zéro. Vérifié
dans ce dépôt : `BrushTool`, `EraserTool` et `RegionSegmentPlusTool` sont **déjà enregistrés**
dans le viewer, la bibliothèque livre les ciseaux et `LabelmapEditWithContour`,
`createLabelmapMemo` fournit l'annulation, et la **lecture** d'un DICOM SEG est déjà écrite.

- [x] **Exporter** le labelmap corrigé en DICOM SEG. `generateSegmentation` et
      `generateLabelMaps2DFrom3D` sont bien exportés par la version installée des adapters
      — vérifié dans `node_modules`, et non supposé d'après ce document.
- [x] **Une route POST** pour déposer une révision. Elle n'écrit PAS elle-même :
      `/data/outputs` est monté en lecture seule côté API, en écriture côté worker, et une
      révision est un masque — la règle de propriété inscrite dans le compose désigne donc
      le worker. L'API authentifie, tire l'auteur du JETON et **relaie** vers
      `POST /segment/revision`. Une révision est un fichier de plus
      (`carotid_seg.revN.dcm`), jamais un remplacement, et c'est le serveur qui numérote —
      deux onglets ouverts sur la même analyse ne doivent pas se donner le même numéro.
- [x] **Re-déclencher la mesure** et afficher l'écart. Le worker remesure dans la même
      requête : il possède la chaîne, et le recadrage étant déterministe, les deux mesures
      sont comparables par construction. Aucune inférence — dix secondes, pas trois minutes.

*Constaté*, sur l'analyse `5563ffda` :

```
révision 1 : le SEG machine renvoyé tel quel
  droite 33 %  ->  33 %   IDENTIQUE      (le rattachement par SOPInstanceUID est juste)
  gauche 42 %  ->  42 %   IDENTIQUE

révision 2 : lumière droite resserrée (61 430 -> 44 119 voxels)
  droite 33 %  ->  29 %   écart -4 pt
  gauche 42 %  ->  42 %   écart +0 pt     (côté non touché, donc inchangé)
```

Le premier essai est l'invariant qui compte : renvoyer le masque de la machine doit
redonner **exactement** son chiffre. Un décalage de trame ou un recadrage divergent aurait
rendu un NASCET plausible, donc invérifiable à l'œil.

### Ce que l'essai au navigateur a donné — six défauts, tous corrigés

Éprouvé le 30 août, connecté, masque chargé. Quatre défauts se sont succédé, chacun
invisible au typecheck :

- [x] `generateLabelMaps2DFrom3D` attend un labelmap de **volume** (`scalarData`,
      `dimensions`) ; on lui passait un labelmap de **pile**. Signature déclarée `any`,
      donc rien ne le signalait. Corrigé via `convertStackToVolumeLabelmap`.
- [x] dcmjs exige `SegmentedPropertyCategoryCodeSequence`, `SegmentedPropertyTypeCodeSequence`,
      `SegmentLabel` et `SegmentAlgorithmType`. Les codes SNOMED posés sont ceux de
      `analysis_bundle/masks.py` — une révision décrite autrement que son original ne se
      comparerait plus.
- [x] `datasetToBuffer` prend le dataset **naturalisé** : le dénaturaliser d'abord
      supprimait `_meta` et l'export mourait sur `TransferSyntaxUID`.
- [x] Le SEG du navigateur ne déclare pas `SpatialLocationsPreserved`, que highdicom
      exige. Passé outre côté worker — le masque est dessiné SUR les coupes sources, sans
      rééchantillonnage, donc les positions sont préservées par construction.

- [x] **Un segment perdu.** L'export ne rendait qu'un segment, portant le libellé du
      SECOND. `collectSegmentSequence` fait `key = segment.SegmentNumber ?? index` : les
      métadonnées doivent être posées sur l'objet PASSÉ à `generateLabelMaps2DFrom3D` et
      indexées par numéro de segment, rang 0 laissé vide. Alignées sur 0, la carotide
      droite prenait la clé 0 — numéro invalide — et disparaissait sans erreur.
- [x] **Les mauvaises coupes source.** On passait les 1355 images de la série là où le
      masque n'en couvre que 517 : l'adaptateur référençait les 517 PREMIÈRES coupes de
      l'examen, et le masque était mesuré à un tout autre étage du cou — diamètres presque
      doublés à voxels identiques, ce qui rendait le défaut invisible aux compteurs. Les
      coupes viennent désormais du masque lui-même, par `referencedImageId`, et dans
      l'ordre inverse qu'impose le rangement `dimensions[2] - 1 - z` de l'adaptateur.

*Constaté au navigateur, révision 4* — l'aller-retour est **exact** :

```
révision : 2 segments, 1030 trames, 134 127 voxels   (les chiffres du SEG machine)
  droite  D 3,05 / 3,48 / 7,71 mm -> NASCET 12 %   machine : 12 %   écart 0 pt
  gauche  D 2,86 / 3,76 / 8,39 mm -> NASCET 24 %   machine : non recevable
```

Le garde-fou est conservé : `exportLabelmapAsSeg` refuse si le nombre de segments diffère
de deux. Il passe aujourd'hui, et retiendra la prochaine régression du même genre — un
NASCET faux présenté comme la correction d'un médecin est la pire défaillance possible de
ce projet.

---

### B1 — Réparer l'appel d'upload côté frontend — **FAIT le 30 août**

> **Rectification.** Les deux versions précédentes de cette section décrivaient l'appel du
> frontend comme cassé — champ `files` contre `file`, jeton absent. C'était **faux** : le
> constat portait sur une copie de travail périmée, et la PR #42 avait déjà tout corrigé.
> Établi cette fois **en exécutant** : un dépôt de deux coupes réelles rend
> `{"dicom_path": "/data/uploads/dicom/{patient}/serie_…", "series_ref": …, "file_count": 2}`.
> La leçon vaut d'être écrite, c'est la deuxième fois dans ce chantier qu'une lecture
> remplace mal une exécution.

- [x] `DicomUploadModal` passe par `api.uploadDicomBatch` : en-tête `Authorization`, champ
      `files`, et `seriesRef` transmis pour que les lots successifs retombent dans le même
      dossier.
- [x] L'upload produit un **répertoire** de série, accepté tel quel par `POST /analysis`.
- [x] **Afficher `error_message`.** Il remontait jusqu'à l'écran sans jamais être lu :
      `page.tsx` affichait « Analyse échouée. Veuillez réessayer. » — un conseil FAUX dans
      le cas le plus fréquent, un côté non mesurable ou un bornage impossible redonnant le
      même résultat au deuxième essai. Le champ est déclaré dans `AnalysisResponse` et rendu
      tel quel ; plusieurs analyses échouées listent leurs motifs distincts.
- [x] **Déballer le motif du worker côté API.** `MlWorkerAnalysisEngine` enrobait l'erreur en
      `ML Worker error 422: {"detail":"…"}`, et ce texte finit sous les yeux d'un médecin. Le
      `detail` de FastAPI est extrait ; un corps qui n'a pas cette forme retombe sur une
      phrase, jamais sur du JSON.

*Constaté après correction*, sur une série de deux coupes non mesurable :

```
statut        : failed
error_message : Bornage cervical impossible : Aucun poumon détecté (air intra-corporel
                max 85 mm² < 5000). Le repérage automatique ne s'applique pas à cette
                série : fournir des bornes manuelles.
```

---

## Ce qu'un utilisateur voit encore

- [x] **La visionneuse ne peut PAS charger le masque contre l'API .NET.** — RÉGLÉ
      `SegmentationPanel` cherche le masque dans `analyse.artifacts`, mais
      `GET /analysis/{id}` ne renvoie ni `artifacts` ni `source_series_uid` — vérifié sur
      huit analyses réelles. Le bouton « Charger la segmentation » n'apparaît donc jamais,
      et **tout le parcours de correction (B2) lui est inatteignable**. Le serveur de
      fixtures remplissant ce champ, l'écart est resté invisible jusqu'ici : l'essai
      navigateur de B2 tournait contre lui.

      `source_series_uid` manquant a un second effet : la visionneuse ouvre la première
      série du catalogue au lieu de celle que l'analyse a réellement traitée, si bien que
      le masque ne correspondrait à rien de ce qui est affiché.

      *Réglé le 31 août, en trois points.* La visionneuse appelle
      `GET /analysis/{id}/outputs` quand `artifacts` manque — une fois, à l'ouverture ;
      les porter dans la réponse d'analyse coûterait une lecture de disque à chaque
      sondage, qui tourne toutes les deux secondes. `AnalysisDto` rend `dicom_path`, par
      lequel la visionneuse retrouve la série analysée. Et le téléchargement du masque
      porte enfin le JETON : il partait par un `fetch` nu, l'API rendait 401, et dcmjs
      annonçait « Invalid DICOM file, expected header is missing » — un message qui ne
      désigne pas la cause. C'était le QUATRIÈME défaut de cette famille, tous invisibles
      contre `fixture_server.py`, qui n'authentifie rien.

      Vérifié à l'écran : la bonne série s'ouvre seule, les deux segments sont listés et
      le bouton d'enregistrement est actif.

- [ ] **`loadArtifacts` avale ses erreurs.** `catch { return [] }` ne distingue pas
      « route absente » de « erreur serveur » : une panne de la liste blanche `KindOf` se
      lirait « pas de sorties », sans un mot.

---

## Pièges rencontrés — et le garde-fou posé — **FAIT le 31 août**

Chacun de ces défauts a coûté du temps, et **aucun n'aurait été vu par un lint ou un
compilateur**. Ils sont écrits ici comme des tâches, pas comme des anecdotes : tant que le
garde-fou n'existe pas, le piège se retend tout seul.

- [x] **La liste blanche des sorties se corrige à la main.** `KindOf` compare des noms
      EXACTS. `carotid_seg.rev1.dcm` a d'abord été écrit sur le disque tout en restant
      **invisible** dans `GET /outputs`, la même liste servant à lister et à télécharger.
      Chaque nouveau fichier du lot rejouera ça en silence.
      *Garde-fou :* un test qui prend les noms que `analysis_bundle.build` produit
      réellement et vérifie que `KindOf` les reconnaît tous. Il tomberait au premier
      artefact ajouté sans mise à jour de la liste.

- [x] **Une route minimale qui reçoit un `IFormFile` rend 500.** ASP.NET y attache des
      métadonnées anti-CSRF, et cette application n'appelle pas `app.UseAntiforgery()`. Vu
      deux fois : à l'upload DICOM, puis au dépôt d'une révision. La troisième route
      multipart le revivra.
      *Garde-fou :* le dire à l'endroit où on l'oublie — un commentaire au-dessus de
      `MapGroup("/analysis")` et de `MapGroup("/patients")`, ou une extension maison qui
      pose `.DisableAntiforgery()` en même temps que le reste.

- [x] **Une dépendance d'exécution peut manquer dans l'image sans que rien ne le dise
      avant l'appel.** `highdicom` manquait : l'analyse a rendu ses diamètres et n'a déposé
      que deux masques sur dix fichiers. Le repli était correct — c'est justement pourquoi
      personne n'aurait remarqué le trou sans lire l'avertissement.
      *Garde-fou :* un test qui importe, dans l'image, tout ce dont le lot a besoin. Il
      coûte une seconde et transforme un échec silencieux en échec de construction.

- [x] **Les outils de l'hôte cassent sans que `ruff` ni `pytest` ne bronchent.** Déjà
      documenté en A1 : ruff triait `imaging` avant `common`, qui pose la racine
      `sys.path`, et les cinq outils ne démarraient plus alors que le lint était vert. Le
      déplacement d'`analysis_bundle` en A3 présentait le même risque.
      *Garde-fou :* un test qui lance `--help` sur les cinq outils. C'est la seule
      vérification qui exerce leur chaîne d'import réelle.

- [x] **La limite de corps de Kestrel est à ~28,6 Mio, le DICOM SEG à 28,2 Mo.** La marge
      est plus mince que la variabilité des séries. Le dépôt d'une révision relève sa
      limite à 128 Mio ; rien ne protège les autres routes.
      *Garde-fou :* fixer la limite explicitement là où un fichier transite, plutôt que
      d'hériter d'un défaut qui rend un 413 ressemblant à une erreur CORS.

- [x] **Le cache de masques se purge sur empreinte divergente.** Le pas d'échantillonnage
      est unifié depuis le point 0, mais `verify()` garde le pouvoir d'effacer 3,3 Go que
      le conteneur ne sait pas recalculer. Le montage en lecture seule est ce qui l'en
      empêche aujourd'hui — donc la bascule du point 8 doit s'accompagner de ce garde-fou,
      pas le suivre.
      *Garde-fou :* refuser la purge et se contenter d'avertir quand le cache dépasse une
      taille donnée, ou déplacer plutôt qu'effacer.

> **Un piège de méthode, celui qui a le plus coûté.** Trois fois dans ce chantier, une
> lecture de code a remplacé une exécution, et trois fois elle a menti : le pic mémoire
> attribué à nnU-Net alors qu'il était dans la transformée de distance, l'appel d'upload
> déclaré cassé sur une copie de travail périmée, la série « la plus grosse » choisie par
> un échappement shell fautif. Aucune de ces erreurs n'a survécu à une exécution. Quand un
> constat porte sur le comportement, il se vérifie en lançant.

---

## Le diagramme lui-même est à corriger — **FAIT le 31 août**

Faire respecter un diagramme suppose qu'il dise encore la vérité. **`flux-frontend-backend-worker.puml`
est périmé sur deux points**, tous deux en sa faveur :

- [x] Le bloc `alt` oppose « **AUJOURD'HUI** — MockAnalysisEngine » à « **CIBLE** —
      adaptateur HTTP ». La branche cible est atteinte depuis le 30 août : `MlWorkerAnalysisEngine`
      est enregistré et l'appel `http://ml:8000/analyze` a lieu. Le `alt` n'a plus de raison
      d'être — garder la seule branche réelle.
- [x] La note finale dit « **Ce qui manque** : l'adaptateur HTTP vers le worker, et les deux
      routes `/outputs` ». Ni l'un ni les autres ne manquent plus (A5). Ce qui manque
      aujourd'hui est l'**écriture** des sorties par le worker (A3).

Corriger le diagramme fait aussi tomber une incohérence de lecture : le groupe
`CIBLE — routes non écrites à ce jour` reste juste, l'autre non.

---

## Ordre recommandé

**Faits.** A1 et A2 (la mesure réelle tourne en conteneur et rend les chiffres de
l'outillage hôte), A4 (les avertissements remontent), A5 (les sorties sont servies),
A6 (les emplacements sont posés) et A7 (les routes du frontend répondent). Le contrôle
d'intégration est à **19/19**.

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
4. ~~**A3 — écrire les sorties**~~ — fait le 30 août. Le point structurant était le port :
   `measure_sides` reçoit un `OutputRequest` optionnel et écrit le lot dans la même passe,
   plutôt que d'exposer la segmentation. `POST /analyze` gagne un `patient_id` optionnel,
   sans lequel la hiérarchie de dépôt n'existe pas.
5. ~~**A7 — servir les routes attendues par le frontend**~~ — fait le 30 août (PR #46).
   `/patients/` sans paramètres, `/dataset/series`, `/segment/status`. Contrôle
   d'intégration **19/19**.
6. ~~**B2 — corriger dans le navigateur**~~ — fait le 30 août, éprouvé à l'écran : le
   médecin retouche, la révision part, le worker remesure, et l'écart s'affiche. Six
   défauts de l'export ont été trouvés en cliquant, aucun n'était visible au typecheck. `/segment/status` répond désormais, donc l'écran sait
   dire pourquoi MedSAM2 est indisponible au lieu de proposer un bouton mort.
7. ~~**B1 — l'upload depuis l'interface**~~ — fait le 30 août. Le dépôt lui-même l'était
   depuis la PR #42 ; restaient l'affichage d'`error_message`, qui remontait de l'API sans
   être lu, et le déballage du motif du worker côté .NET.
8. **Basculer `/data/derived` en écriture** — le pas d'échantillonnage étant unifié, la
   raison de le garder en lecture seule a disparu. Tant que ce n'est pas fait, le worker ne
   sait pas inférer en conteneur : il sert des masques pré-calculés par l'outillage hôte.
   La bascule redonne à `verify()` le pouvoir de purger, d'où une décision explicite.
9. ~~**Mettre les diagrammes à jour**~~ — fait le 31 août. Les deux schémas décrivaient un
   état dépassé, et le seul parcours où le médecin ÉCRIT n'était dessiné nulle part : un
   troisième, `revision-masque-navigateur`, l'a rejoint. C'est en y portant les routes
   `/analysis` que l'écart de la visionneuse s'est révélé.
10. ~~**Poser les garde-fous**~~ — les six sont en place (PR #54). Aucun n'était urgent
    pris isolément ; ensemble ils fermaient les endroits où ce dépôt échouait en silence.
    Celui des imports a d'ailleurs servi avant d'être livré : il a révélé que B1 et B2
    n'étaient pas dans `main`.

**Il ne reste que DEUX cases**, et aucune n'est un chantier : la purge de `/data/outputs`,
qui demande une décision plutôt qu'un ramasse-miettes écrit à la volée, et le `catch`
silencieux de `loadArtifacts`. S'y ajoute le point 8, la bascule de `/data/derived`, dont
le garde-fou est désormais posé — elle attend ton feu vert, pas du code.
**Plus aucune flèche des deux diagrammes n'est rouge.** Ce qui reste tient à un montage
(`/data/derived` en lecture seule, donc pas d'inférence en conteneur), à l'interface (B1,
B2), et à la purge de `/data/outputs`, que rien n'efface encore.

Les écarts sont suivis en parallèle dans
[`feuille-de-route.md`](feuille-de-route.md), item 1. Ce document-ci les regarde par le
diagramme ; celui-là les regarde par les items du sujet.
