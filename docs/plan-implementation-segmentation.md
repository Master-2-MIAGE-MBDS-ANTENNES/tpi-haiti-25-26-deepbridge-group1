# Plan d'implémentation — segmentation carotidienne

Ce document décrit **comment brancher la segmentation réelle** dans les trois couches du
projet (ML, backend .NET, frontend Next.js), dans quel ordre, et ce qui bloque quoi.

Il complète, sans les répéter :

- [`decisions.md`](decisions.md) — les décisions d'architecture déjà prises (§5 `/data`
  monté à l'identique, §8 sélection des séries TSA, §9 **aucune annotation dans le corpus**) ;
- [`rapport-technique.md`](rapport-technique.md) — l'état vérifié de la plateforme ;
- [`methode-segmentation.md`](methode-segmentation.md) — la revue des huit dépôts DeepBridge
  précédents, qui justifie la méthode retenue ici.

**Ce document ne modifie aucun code.** C'est un plan.

---

## 0. Point de départ

Ce qui existe et fonctionne aujourd'hui :

| Couche | État |
|---|---|
| Worker ML | FastAPI, `/health` + `/analyze`, calcul **NASCET/ECST réel**, mesure des diamètres **simulée** (`measure_diameters`) |
| Backend .NET | `IAnalysisEngine` → **`MockAnalysisEngine`** (bouchon C#, `Task.Delay(8s)`) ; file d'attente en mémoire ; entité `Analysis`, statuts, `ModelVariant` |
| Frontend | Sélection patient + série + modèle, lancement, polling 2 s, vue simple et vue comparée base/finetuné |
| Données | Corpus CHU Nice extrait, `/data/dataset` monté à l'identique dans `api` et `ml`, `ml_outputs` déjà monté en lecture dans `api` |

Et le trou à combler, en une phrase : **le worker ML ne lit pas le DICOM, et le backend .NET
ne parle pas encore au worker ML.** Ce sont deux manques distincts, à traiter dans cet ordre.

```mermaid
graph LR
    FE["Frontend<br/>POST /analysis"] --> API["API .NET<br/>AnalysisProcessorService"]
    API -->|"① adaptateur HTTP<br/>MANQUANT"| ML["Worker ML<br/>/analyze"]
    ML -->|"② measure_diameters<br/>STUB"| SEG["TotalSegmentator<br/>+ mesure"]
    SEG -.->|"③ masques<br/>NON ÉCRITS"| OUT[("/data/outputs")]
    OUT -.->|"④ restitution<br/>NON BRANCHÉE"| FE
```

---

## 1. Ce que « segmentation » recouvre exactement

La chaîne complète, du DICOM au pourcentage affiché :

| # | Étape | Où | État |
|---|---|---|---|
| 1 | Charger la série DICOM (tri des coupes, espacement voxel) | ML | à écrire |
| 2 | Segmenter les carotides → masque binaire par côté | ML | à écrire |
| 3 | Extraire la ligne centrale de chaque carotide | ML | à écrire |
| 4 | Mesurer `D_sténose`, `D_distal`, `D_bulbe` | ML | à écrire |
| 5 | Calculer NASCET / ECST / sévérité | ML | **fait** |
| 6 | Transporter le résultat jusqu'à la base | .NET | adaptateur à écrire |
| 7 | Afficher chiffres, avertissements, masques | Frontend | partiellement fait |

Les étapes 1 à 4 sont derrière une **seule fonction** aujourd'hui — c'est le point d'entrée
prévu par le squelette :

```python
measure_diameters(dicom_path, side, variant) -> (d_stenosis, d_distal, d_bulb)
```

Ce contrat reste valable, mais il devra **s'élargir** (voir §5.3) : une segmentation réelle
échoue parfois sur un côté, et renvoyer trois nombres ne permet pas de dire « je n'ai pas
trouvé la carotide gauche ».

---

## 2. Contrainte n°1 — la couverture anatomique de TotalSegmentator

C'est la contrainte qui structure tout le reste du plan ML. Elle a été vérifiée dans la
documentation de TotalSegmentator, pas supposée.

**La tâche `total` ne segmente que les carotides *primitives*** (`common_carotid_artery_right`
et `..._left`, classes 57–58). Elle s'arrête donc **sous la bifurcation**.

Or la mesure NASCET se joue précisément **au-dessus** :

| Diamètre | Localisation anatomique | Couvert par `total` ? |
|---|---|---|
| `D_sténose` | plaque, bulbe / carotide interne proximale | **non** |
| `D_distal` | carotide interne distale saine — référence NASCET | **non** |
| `D_bulbe` | bulbe carotidien — référence ECST | **non** |

**Segmenter uniquement avec la tâche `total` ne permet donc pas de calculer un NASCET.**

### Décision D-1 — combiner deux tâches

La sous-tâche **`headneck_bones_vessels`** de TotalSegmentator fournit
`internal_carotid_artery_right` / `..._left`. Elle est distribuée sous **Apache-2.0**, sans
clé de licence (contrairement à `coronary_arteries`, `brain_aneurysm`, etc.). Elle est donc
utilisable ici sans démarche.

Le plan retenu : exécuter les **deux** tâches, puis **fusionner CCA + ICA en un arbre
carotidien par côté**.

```
total                  → common_carotid_artery_right / _left
headneck_bones_vessels → internal_carotid_artery_right / _left
                       → union par côté → masque carotidien CCA→ICA
```

> **Corrigé après essai — `--roi_subset` est écarté.** Ce plan prévoyait de passer
> `--roi_subset` pour ne pas payer les 117 classes. Mesuré sur le corpus dans
> [`ml/notebooks/02-segmentation-et-mesure.ipynb`](../ml/notebooks/README.md) : avec
> `-rs common_carotid_artery_{right,left}`, TotalSegmentator recadre l'image sur une
> pré-segmentation puis écrit des masques **vides** ; la même tâche sans `-rs` trouve
> ~50 000 voxels par côté. On demande donc la sortie multi-label (`-ml`) et on extrait les
> deux classes soi-même — c'est ce que fait `ml/tools/totalseg.py`.

> **Corrigé après essai — le masque ICA décroche à la bifurcation.** Sur la série
> `20121121_TSA`, les masques CCA et ICA se **recouvrent** en z : l'union n'a donc pas de
> problème de raccord. Le trou de **5 à 7 mm** est *à l'intérieur* de la classe ICA, à
> l'aplomb de la bifurcation. Cause : `headneck_bones_vessels` n'a **aucune classe pour la
> carotide externe**, donc au-dessus de la bifurcation le modèle doit désigner laquelle des
> deux branches est l'interne ; le masque s'amenuise à 1,8 mm² de section, disparaît, puis
> reprend **7 mm plus loin dans le plan — sur l'autre branche**. Le vaisseau est pourtant
> présent et opacifié (~460 HU). `pick_diameters` lit dans ce trou un diamètre de 0,6 mm et
> en déduirait une sténose « sévère » : artefact. La chaîne le détecte (plancher de
> résolution) et déclare la mesure non recevable ; le suivi de branche reste à traiter.

### Ce qui reste non couvert : le bulbe

**Aucune des deux tâches n'a de classe « bulbe » ni « bifurcation ».** Le bulbe est la zone
de transition entre les deux masques. Il sera donc identifié **géométriquement**, le long de
la ligne centrale, comme la région où le diamètre est maximal entre la fin de la CCA et le
début de l'ICA — pas par une classe du modèle.

C'est fragile, et cela a une conséquence à écrire noir sur blanc : **le finetuning n'est pas
un raffinement optionnel.** La zone où se joue la mesure est exactement celle que le modèle
de base couvre le moins bien. Voir §5.5 et le risque R-1.

---

## 3. Contrainte n°2 — le temps d'inférence et la résolution

### Durée

Les séries du corpus font **558 à 1 355 coupes**. TotalSegmentator annonce ~30–40 s sur GPU
(RTX 3090) pour la tâche `total` à 1,5 mm. Le poste de développement est un **macOS sans
CUDA** : l'inférence CPU se compte en **minutes à dizaines de minutes**, pour deux tâches.

Le bouchon actuel répond en 8 s. Ce n'est pas un détail cosmétique : **quatre endroits du
code sont calibrés sur cet ordre de grandeur** et deviendront faux.

| Point de contact | Valeur actuelle | À faire |
|---|---|---|
| `HttpClient` de l'adaptateur .NET | défaut **100 s** | timeout explicite ≥ 30 min, configurable |
| Healthcheck Compose du service `ml` | `start_period: 10s` | à augmenter (chargement des poids torch) |
| `getActiveStage(elapsedMs)` (frontend) | seuils en dur : 1,2 s / 4 s / 6 s / 7,5 s | devient une fiction — voir §5.4 |
| Polling frontend | 2 s, sans limite de durée | ajouter un plafond et un message « analyse longue » |

### Le levier : réduire le volume, pas la résolution

Une série de 1 355 coupes couvre bien plus que le cou. **Borner la plage Z sur la région
carotidienne avant l'inférence** réduit le volume traité dans les mêmes proportions, sans
toucher à la résolution — c'est le seul gain de temps qui ne coûte rien sur la mesure.

La localisation ne demande pas de modèle, mais **pas non plus le critère de la promotion
précédente** : « le cou est la section la plus étroite » est faux dès que l'acquisition monte
jusqu'au vertex, ce qui est le cas de toutes les séries TSA du corpus. Reproduit sur données
réelles, ce critère désigne la dernière coupe de la série
([notebook 02](../ml/notebooks/02-segmentation-et-mesure.ipynb) §2.1,
[`methode-segmentation.md`](methode-segmentation.md) §4.1).

**Critère retenu : deux bornes anatomiques.** Le cou est encadré en bas par les poumons, en
haut par les sinus de la face ; entre les deux, seule la trachée contient de l'air.

| Structure | Aire d'air intra-corporel mesurée |
|---|---|
| Poumons | 9 000 – 17 000 mm² |
| Sinus de la face | 1 000 – 2 100 mm² |
| Trachée cervicale | 100 – 300 mm² |

Le cou est la **première** plage contiguë sous **800 mm²** au-dessus des poumons (et non la plus longue — voir methode-segmentation.md). Implémenté dans
[`ml/tools/dicom_volume.py`](../ml/tools/dicom_volume.py), il devient `crop_neck` dans le
module du worker (§5.3.2).

**Résultat mesuré sur les 4 séries du frontend** : 3 bornées correctement, réduction
**≈ 2,4×** ; 1 refusée — son champ de vue coupe la paroi thoracique, les poumons ne
constituent pas une cavité fermée et ne sont pas détectés.

> **Le refus fait partie du contrat.** `find_neck` renvoie `valid=False` avec un
> avertissement plutôt qu'un recadrage au jugé : sur cette série, la plage « calme » la plus
> longue est le cerveau, et découper dessus produirait un volume sans carotides. Même règle
> que `resolve_model` — jamais de repli silencieux. Le worker devra alors traiter la série
> entière (et le signaler), ou recevoir des bornes manuelles.

**À mesurer en 5.3.4** : la durée avec et sans découpage. C'est ce chiffre qui dira si les
autres leviers sont encore nécessaires.

### Résolution — et pourquoi `--fast` est à écarter

`--fast` fait tourner le modèle à **3 mm** au lieu de 1,5 mm. C'est tentant sur CPU, mais
regardons ce qu'on mesure : une carotide saine fait ~5 mm de diamètre, une sténose serrée
~1,5–2 mm. À 3 mm de résolution, **une sténose serrée fait moins d'un voxel**.

L'ordre de grandeur de l'erreur, avec les valeurs du bouchon (`D_sténose` 2,1 mm,
`D_distal` 5,2 mm → NASCET 60 %) :

| Incertitude sur `D_sténose` | NASCET obtenu |
|---|---|
| ± 0 mm | 60 % |
| ± 0,75 mm (grille 1,5 mm) | **45 % – 74 %** |
| ± 1,5 mm (grille 3 mm) | 31 % – 88 % |

À 1,5 mm, l'incertitude fait déjà **traverser les deux seuils cliniques** (50 % et 70 %).

### Décision D-2 — trois conséquences

1. **`--fast` interdit** pour la mesure. Le bon levier de vitesse est `crop_neck` (moins de
   coupes) : il réduit le **travail**, là où `--fast` réduit la **précision**.
   `--roi_subset`, envisagé ici comme second levier, s'est révélé produire des masques
   vides (voir D-1) ; il est écarté. Mesuré : ~2 min par tâche sur ~520 coupes cervicales
   (Apple MPS).
2. **La mesure se fait sur la grille d'origine**, pas sur la grille de segmentation :
   TotalSegmentator ré-échantillonne les masques vers la géométrie d'entrée, il faut
   s'appuyer là-dessus.
3. **La mesure doit être sous-voxel** : diamètre par transformée de distance interpolée
   (sphère inscrite) plutôt que par comptage de voxels, et **une incertitude est à remonter
   avec le résultat**. Un NASCET affiché « 60 % » sans marge est une précision fausse.

> Le seuil chirurgical NASCET ≥ 50 % et la gradation mild/moderate/severe sont **des
> décisions cliniques**, déjà marquées comme telles dans le code. La marge d'incertitude
> ci-dessus est à présenter au médecin en charge du projet **en même temps** que ces
> seuils : elle change la façon de les lire.

---

## 4. Ordre des phases

Chaque phase est livrable et vérifiable seule. L'ordre n'est pas arbitraire : il fait
tomber le risque d'intégration **avant** d'introduire le risque ML.

| Phase | Contenu | Dépend de | Bloquée par |
|---|---|---|---|
| 1 | Adaptateur HTTP .NET → worker (worker encore stub) | — | rien |
| 2 | Propagation `model_used` / `warnings` / cause d'échec | 1 | rien |
| 3 | Segmentation réelle, variante `base` | 1 | rien |
| 4 | Restitution : masques, séries, visionneuse | 2, 3 | rien |
| 5 | Modèle finetuné | 3 | **annotations à produire** (decisions.md §9) |

---

## 5. Détail des phases

### 5.1 Phase 1 — Adaptateur HTTP .NET → worker ML

*Le worker reste un bouchon.* On branche le tuyau avant d'y mettre quelque chose : si
l'intégration casse, on saura que ce n'est pas la faute du ML.

**Fichiers**

| Fichier | Action |
|---|---|
| `DeepBridge.Infrastructure/ML/HttpAnalysisEngine.cs` | **nouveau** — implémente `IAnalysisEngine` par appel à `POST {MlBaseUrl}/analyze` |
| `DeepBridge.Infrastructure/DependencyInjection.cs` | `AddHttpClient<IAnalysisEngine, HttpAnalysisEngine>` ; garder `MockAnalysisEngine` sélectionnable par configuration |
| `DeepBridge.Api/appsettings.json` | section `Ml:BaseUrl`, `Ml:TimeoutMinutes` |
| `infra/docker-compose.yml` | `Ml__BaseUrl=http://ml:8000` sur le service `api` ; retirer `profiles: ["ml"]` **quand** la phase 3 est livrée, pas avant |

**Sérialisation.** Le worker parle **snake_case**, le .NET PascalCase. Cible `net10.0`, donc
`JsonNamingPolicy.SnakeCaseLower` est disponible — pas d'attributs `[JsonPropertyName]` à
semer sur chaque champ.

**Gestion des erreurs.** Le worker renvoie déjà **422** sur un `dicom_path` introuvable.
L'adaptateur doit distinguer :

| Réponse worker | Traitement |
|---|---|
| 200 | résultat normal |
| 422 | échec **définitif** — pas de retry, la cause remonte à l'utilisateur (phase 2) |
| 5xx / timeout / connexion refusée | échec **transitoire** — un retry, puis `Fail()` |

Sans cette distinction, `AnalysisProcessorService` avale tout dans son `catch (Exception)`
et l'interface affiche « Analyse échouée. Veuillez réessayer. » pour un chemin qui n'existe
pas — un message qui envoie l'utilisateur réessayer indéfiniment.

**Recette.** Lancer avec `--profile ml`, demander `model_variant: "finetuned"`. Les poids
finetunés n'existent pas → le worker doit répondre `model_used: "base"` avec un `warnings`
non vide. C'est **la** preuve que le résultat vient du worker Python et non du bouchon C# :
`MockAnalysisEngine` n'a pas ces champs.

> **Où l'observer.** En phase 1, ces champs ne remontent **pas** encore jusqu'à la réponse
> de l'API : `AnalysisEngineResult` ne les porte qu'à partir de la phase 2. La vérification
> se fait donc dans les journaux — `HttpAnalysisEngine` doit journaliser le `model_used` et
> les `warnings` désérialisés, et `docker compose logs ml` montre le repli côté worker.
> Sans cette trace, la recette de la phase 1 n'est pas vérifiable.

---

### 5.2 Phase 2 — Propager `model_used`, `warnings` et la cause d'échec

Le worker **produit déjà** `model_requested`, `model_used` et `warnings`. Rien ne les
transporte : `AnalysisEngineResult`, l'entité `Analysis`, `AnalysisDto` et le type frontend
`AnalysisResponse` les ignorent tous les quatre. Le repli explicite décrit dans
[`rapport-technique.md`](rapport-technique.md) §3.4 s'arrête donc aux logs du worker et
**n'atteint jamais l'écran** — ce qui vide de sa substance la règle « jamais de repli
silencieux ».

**Chaîne complète à modifier**

| Fichier | Action |
|---|---|
| `Application/DTOs/AnalysisEngineResult.cs` | ajouter `ModelUsed`, `Warnings` |
| `Domain/Entities/Analysis.cs` | champs `ModelUsed`, `Warnings`, `FailureReason` ; élargir `Complete(...)` ; `Fail(string? reason)` |
| `Infrastructure/Persistence/Configurations/AnalysisConfiguration.cs` | colonnes `model_used`, `warnings`, `failure_reason` |
| `Persistence/Migrations/` | nouvelle migration ; `model_used` avec `defaultValue: "base"` — **pas** `""`, même piège que la migration `AddModelVariant` |
| `Infrastructure/BackgroundJobs/AnalysisProcessorService.cs` | passer les nouveaux champs ; `Fail(reason)` |
| `Application/DTOs/AnalysisDto.cs` | **ajouter les champs à la FIN du record positionnel** |
| `frontend/src/services/api.ts` | `model_used`, `warnings`, `failure_reason` sur `AnalysisResponse` |
| `frontend/src/app/analysis/page.tsx` | bandeau d'avertissement, message d'échec réel |

> ⚠️ `AnalysisDto` est un **record positionnel** et son propre commentaire le dit :
> « Ajouté en dernier : toute insertion ailleurs décalerait `FromEntity` ». Un champ inséré
> au milieu compile sans erreur et décale silencieusement toutes les valeurs suivantes.

**Stockage de `warnings`.** Liste de chaînes ; le plus simple sous PostgreSQL est une
colonne `jsonb` avec un `HasConversion`. Pas de table fille : ces avertissements ne sont
jamais requêtés, seulement affichés.

**Affichage.** Quand `model_used !== model_variant`, la colonne concernée de la vue comparée
doit porter un bandeau explicite — sinon les deux colonnes affichent le même modèle sous
deux titres différents, exactement le scénario que le repli explicite cherchait à éviter.

---

### 5.3 Phase 3 — Segmentation réelle (variante `base`)

C'est le cœur du travail ML.

#### 5.3.1 Dépendances et image

`ml/requirements.txt` :

```
TotalSegmentator
nibabel
pydicom
SimpleITK          # lecture de série DICOM, tri des coupes, géométrie
scikit-image       # squelettisation
scipy              # transformée de distance
numpy
```

`ml/Dockerfile` — trois points à traiter, chacun est un piège connu :

1. **torch CPU.** Installer depuis l'index CPU (`--index-url .../whl/cpu`) : la roue CUDA
   par défaut ajoute plusieurs gigaoctets à l'image pour rien sur cette machine.
> **Corrigé par [`decisions.md`](decisions.md) §11.** Le point 2 ci-dessous prescrit de
> mettre les poids **dans l'image**, au build. La décision retenue est l'inverse : le paquet
> Python va dans l'image, les **poids vont sur le volume commun**, déposés par un service
> d'approvisionnement. Le constat du point 2 reste juste — on n'écrit pas dans un montage en
> lecture seule — mais la conclusion ne l'était pas : il fallait donner un écrivain au
> volume, pas enfermer 1,7 Go dans chaque image. Les points 1 et 3 sont inchangés.

2. **Poids pré-téléchargés au build.** Par défaut TotalSegmentator télécharge ses poids au
   premier appel, dans `~/.totalsegmentator/nnunet/results`. Dans le conteneur, la première
   analyse deviendrait un téléchargement de plusieurs centaines de Mo — lent, et cassé si le
   réseau est absent. Fixer `TOTALSEG_HOME_DIR` vers un dossier de l'image, puis
   `totalseg_download_weights -t <tâche>` au build, **pour les deux tâches** du §2.
   **Ne pas** viser `/data/models`, monté en lecture seule.
3. **Scratch d'écriture.** La conversion NIfTI et les sorties intermédiaires ont besoin d'un
   dossier temporaire. `/data/outputs` est le seul point de montage inscriptible du worker —
   y créer un sous-dossier par analyse, nettoyé en fin de traitement.

#### 5.3.2 Nouveau module `ml/app/segmentation.py`

`main.py` ne doit **pas** grossir : il porte le contrat HTTP et les formules. La chaîne
d'imagerie va dans un module dédié.

| Fonction | Rôle |
|---|---|
| `load_series(dicom_path)` | lit la série (SimpleITK), trie par `ImagePositionPatient`, applique `RescaleSlope`/`Intercept` (**unités Hounsfield**), retourne volume + espacement. **Rejette** un dossier contenant plusieurs `SeriesInstanceUID` |
| `crop_neck(volume)` | borne la plage Z sur la région du cou avant l'inférence — bornes poumons / sinus (§3), prototype dans [`ml/tools/dicom_volume.py`](../ml/tools/dicom_volume.py). **Principal levier contre R-2.** Doit propager son `valid=False` jusqu'aux `warnings` de l'analyse |
| `segment_carotids(volume, variant)` | lance les deux tâches TotalSegmentator (§2), fusionne CCA + ICA par côté, retourne deux masques binaires |
| `centerline(mask)` | squelettisation 3D, plus grande composante connexe, lissage, retourne une polyligne ordonnée de la CCA vers l'ICA distale |
| `diameter_profile(mask, line)` | pour chaque point : diamètre de la sphère inscrite via transformée de distance **interpolée** (sous-voxel, §3) |
| `pick_diameters(profile)` | `D_distal` = médiane sur le segment ICA distal jugé sain ; `D_bulbe` = maximum dans la région de bifurcation ; `D_sténose` = minimum entre les deux |
| `write_outputs(analysis_id, ...)` | masques `.nii.gz`, profil de diamètres `.json`, aperçus `.png` dans `/data/outputs/{patient_id}/analyses/{analysis_id}/` |

> **Pas de CLAHE, pas de correction gamma, pas de normalisation min/max par coupe.** Ce sont
> des rehaussements de contraste *relatifs*, hérités de l'imagerie sans unité. En scanner,
> les HU sont une échelle **absolue** et constituent le signal principal d'un angioscanner
> injecté : les égaliser le détruit. Deux promotions précédentes sont tombées dans ce piège
> — [`methode-segmentation.md`](methode-segmentation.md) §3.2.

**`pick_diameters` est la fonction qui demandera le plus d'itérations.** Les trois diamètres
ne sont pas des extrema globaux : « distal sain » et « bulbe » sont des définitions
cliniques. Le profil de diamètres écrit en JSON n'est pas un artefact de debug, c'est ce qui
permettra au médecin en charge du projet de dire si le point choisi est le bon.

#### 5.3.3 Élargir le contrat de `measure_diameters`

Une segmentation réelle peut ne rien trouver d'un côté (champ de vue tronqué, artefact).
Trois nombres ne savent pas dire ça. La signature devient :

```python
measure_diameters(dicom_path, side, variant) -> MeasurementOutcome
    # diameters: (d_stenosis, d_distal, d_bulb) | None
    # warnings:  list[str]
    # confidence: float | None
```

Le domaine .NET **accepte déjà** ce cas : `AnalysisEngineResult.RightCarotid` et
`LeftCarotid` sont nullables, et `AnalysisDto` les transporte en `null`. Il n'y a donc rien
à changer côté backend — seulement le frontend, qui doit afficher « non mesurable » plutôt
qu'une jauge à 0 %.

**Règle** : jamais de valeur inventée en cas d'échec de segmentation. Un `null` plus un
avertissement, pas un chiffre plausible.

#### 5.3.4 Recette

- Les 4 séries déclarées dans `DICOM_SERIES` passent sans exception.
- Masques non vides des deux côtés, volume dans un ordre de grandeur vasculaire.
- Diamètres dans une plage plausible (3–8 mm en carotide saine) — un `D_distal` à 40 mm
  signale qu'on a segmenté la jugulaire ou la trachée.
- **Orientation gauche/droite vérifiée explicitement** sur au moins un cas : en convention
  radiologique, la gauche du patient apparaît à droite de l'image. Les classes anatomiques
  de TotalSegmentator (`..._right` / `..._left`) doivent rendre le contrôle trivial — c'est
  justement pour cela qu'il faut le faire une fois plutôt que le supposer
  ([`methode-segmentation.md`](methode-segmentation.md) §3.4).
- **Durée mesurée et consignée** pour la série de 1 355 coupes : c'est le chiffre qui
  calibre les timeouts de la phase 1.
- Contrôle **visuel** des masques par l'encadrant sur au moins 3 cas. Il n'existe aucune
  vérité terrain pour un contrôle chiffré (decisions.md §9) — c'est le seul contrôle
  possible, et il doit être fait, pas remplacé par « ça a l'air cohérent ».

---

### 5.4 Phase 4 — Restitution : masques, séries, visionneuse

#### Backend

| Endpoint | Rôle |
|---|---|
| `GET /analysis/{id}/outputs` | liste les fichiers produits pour l'analyse |
| `GET /analysis/{id}/outputs/{fichier}` | sert un masque ou un aperçu |
| `GET /dataset/series` | remplace la constante `DICOM_SERIES` du frontend |

> **Précisé après essai — les fixtures existent.**
> [`ml/notebooks/03-sorties-et-contrat.ipynb`](../ml/notebooks/README.md) produit un lot
> complet et réel (`analysis.json`, `carotid_seg.dcm`, masques NIfTI, aperçus PNG,
> `report.{md,html}`) : le backend et le frontend peuvent être écrits contre lui avant que
> la chaîne ne tourne en conteneur. Trois conséquences mesurées :
>
> 1. **Le contrat worker doit évoluer.** `right_carotid` / `left_carotid` doivent passer en
>    `Optional` — sur un masque interrompu, le seul chiffre calculable est un artefact — et
>    un bloc `artifacts: [{name, kind, bytes, url}]` doit être ajouté, sans quoi le frontend
>    devrait deviner les noms de fichiers. Le DTO .NET accepte déjà des carotides nulles.
> 2. **Le masque servi au frontend est un DICOM SEG**, pas un NIfTI : il ne couvre que le cou
>    recadré, et seul le SEG porte l'alignement (référence `SOPInstanceUID` par frame) sans
>    arithmétique côté client.
> 3. **Compression obligatoire sur la route** : le SEG fait 34 Mo bruts et 0,08 Mo gzippé.

Le montage existe déjà : `api` monte `ml_outputs:/data/outputs:ro`. C'est précisément à ça
qu'il sert — aucun changement de compose.

**Deux règles de sécurité, non négociables** : ces routes sont sous `RequireAuthorization()`
comme le reste de `/analysis`, et le nom de fichier est validé contre une liste blanche
(`Path.GetFileName`, extension autorisée). Servir un chemin venant du client depuis un
volume monté est une traversée de répertoire en attente.

`GET /dataset/series` s'appuie sur `manifest.csv` (colonne `is_tsa`, cf. decisions.md §8).
Le commentaire au-dessus de `DICOM_SERIES` annonce déjà cet endpoint : les chemins en dur
cassent dès qu'un poste utilise un `DEEPBRIDGE_DATA_ROOT` différent.

#### Frontend

**`analysis/page.tsx` — étapes pilotées par le statut, plus par le chronomètre.**
`getActiveStage(elapsedMs)` fabrique aujourd'hui une progression à partir de seuils en dur
calés sur les 8 s du bouchon. Avec une inférence de plusieurs minutes, la barre atteint
« Rapport LLM » alors que la segmentation commence à peine. Deux options :

| Option | Coût | Ce qu'on y gagne |
|---|---|---|
| Étapes dérivées de `status` (`pending` → `running` → `completed`) | faible | honnête, mais grossier : tout le temps passe dans `running` |
| Le worker publie une progression (colonne `progress_stage` mise à jour) | moyen | vraie granularité, mais touche à l'entité et au polling |

Recommandation : l'option 1 en phase 4, l'option 2 seulement si la durée réelle mesurée en
5.3.4 la rend nécessaire. **Ne pas garder les seuils en dur** : une barre de progression qui
ment est pire que pas de barre.

**`viewer/page.tsx` — aujourd'hui un `/viewer — à build_dataset`.** Progression en deux temps :

1. **Aperçus PNG** produits par le worker (coupe au niveau de la sténose, avec contour du
   masque). Aucune bibliothèque d'imagerie côté client, livrable immédiatement.
2. **Visionneuse DICOM** (cornerstone3d) avec superposition du masque, défilé des coupes,
   fenêtrage. Chantier à part entière — à ne pas mettre sur le chemin critique de la
   segmentation. Le format d'échange est déjà tranché (DICOM SEG, ci-dessus) et le chargement
   tient en quelques lignes : `@cornerstonejs/adapters` →
   `adaptersSEG.Cornerstone3D.Segmentation.generateToolState(imageIds, seg, metaData)` rend
   un labelmap aligné (segment 1 = carotide droite, 2 = gauche). C'est ce labelmap qui rendra
   possible la **correction manuelle du contour à la bifurcation** — donc les pseudo-labels
   dont dépend la phase 5.

---

### 5.5 Phase 5 — Modèle finetuné : bloquée, et pourquoi

**Le corpus ne contient aucune annotation.** Ce n'est pas une hypothèse : 138 008 fichiers
DICOM ont été audités, classe SOP par classe SOP, et le résultat est zéro — zéro masque,
zéro *Structured Report*, zéro classe inattendue (decisions.md §9).

Deux conséquences, à énoncer avant tout planning :

1. **Les étiquettes sont à produire.** La voie la moins coûteuse est de corriger des
   pseudo-étiquettes issues du modèle de base (~10–15 min par cas, contre 30–60 min *ex
   nihilo*). Cela suppose du temps clinicien, pas du temps développeur.
2. **Aucune évaluation quantitative n'est possible en l'état** : pas de masque de référence
   pour un Dice, pas de NASCET de référence pour valider la mesure.

**La phase 3 rend la phase 5 possible** — c'est l'ordre logique : le modèle de base produit
les pseudo-étiquettes que l'on corrige pour entraîner le modèle finetuné.

#### Déroulé proposé

| Étape | Contenu |
|---|---|
| 1 | Sélectionner 20–30 séries TSA représentatives (`manifest.csv`) |
| 2 | Générer les pseudo-étiquettes avec le pipeline de la phase 3 |
| 3 | Corriger dans 3D Slicer / ITK-SNAP — **priorité à la bifurcation et au bulbe**, la zone que le modèle de base couvre le moins bien (§2). **Pas VIA** : il produit des boîtes 2D, on a besoin de masques volumiques ([`methode-segmentation.md`](methode-segmentation.md) §4.3) |
| 4 | Réserver 5 cas en test, jamais vus à l'entraînement |
| 5 | Entraîner (nnU-Net, sur GPU — pas sur le poste de dev) |
| 6 | Évaluer : Dice sur les 5 cas réservés **contre des masques corrigés à la main**, pas contre la vérité terrain — la distinction doit être écrite dans le rapport |
| 7 | Déposer le checkpoint dans `$DEEPBRIDGE_DATA_ROOT/models/` |

#### Un détail de format à trancher maintenant

Le registre `MODELS` du worker attend **un fichier** : `/data/models/totalseg_chu_nice.pt`.
Or nnU-Net / TotalSegmentator produisent un **dossier** (plusieurs *folds*, plus la
configuration). Deux options :

| Option | Conséquence |
|---|---|
| `weights` devient un chemin de **dossier** | plus honnête ; `resolve_model` teste `os.path.isdir` au lieu de `os.path.exists` — 1 ligne |
| Conserver un `.pt` unique | demande un ré-empaquetage du modèle à chaque entraînement |

Recommandation : la première. Le changement est trivial **maintenant** et coûteux une fois
la documentation et le compose écrits autour du nom de fichier.

#### Ce qu'il faut demander au CHU

À demander à l'encadrant (la table de correspondance clinique, elle, existe déjà — decisions.md §7) :
des contourages carotidiens, ou des comptes rendus structurés contenant un NASCET. L'un ou
l'autre changerait complètement le plan — le second permettrait de **valider la mesure sans
entraîner quoi que ce soit**.

---

## 6. Risques et points de décision

| # | Risque / décision | Impact | Traitement |
|---|---|---|---|
| R-1 | **CONFIRMÉ, en pire (notebook 02)** — non seulement le bulbe n'a aucune classe, mais la carotide **externe** non plus : à la bifurcation la classe ICA décroche sur 5–7 mm et reprend ~7 mm plus loin, sur l'autre branche ; de plus `headneck_bones_vessels` cible le scanner tête-cou, pas forcément l'angioscanner injecté du corpus | c'est exactement la zone de mesure | fusion CCA+ICA + repérage géométrique (§2) ; le contrôle visuel de 5.3.4 porte **en priorité sur les masques ICA** — c'est lui qui dira si la tâche tient sur des acquisitions injectées ; renforce la nécessité du finetuning |
| R-2 | Inférence CPU en minutes | timeouts, healthcheck, barre de progression | `crop_neck` avant l'inférence : ≈ 2,4× mesuré sur 3 séries sur 4 (§3) ; mesurer en 5.3.4 **avant** de fixer les valeurs |
| R-7 | `crop_neck` refuse sur les séries à champ de vue serré (1 série sur 4 testée) | pas de gain de temps, ou recadrage faux si on force | refus explicite déjà implémenté ; prévoir des bornes manuelles et remonter l'avertissement à l'interface |
| R-3 | Incertitude de mesure ≈ ± 15 points de NASCET à 1,5 mm | traverse les deux seuils cliniques | mesure sous-voxel, incertitude affichée, arbitrage médical |
| R-4 | Pas de GPU sur le poste de développement | entraînement (phase 5) impossible localement | machine GPU à prévoir ; l'inférence reste faisable sur CPU |
| R-5 | Étiquettes inexistantes | phase 5 bloquée | correction de pseudo-étiquettes ; demande au CHU |
| R-6 | Nouvelles routes servant des fichiers d'un volume monté | traversée de répertoire | authentification + liste blanche (§5.4) |
| D-1 | `total` + `headneck_bones_vessels` plutôt que `total` seule | +1 tâche à l'inférence | tranché — sans ICA, pas de NASCET |
| D-2 | `--fast` écarté, **et `--roi_subset` aussi** (masques vides, mesuré) | inférence plus lente | tranché — 3 mm ne permet pas de mesurer une sténose ; sortie `-ml` + extraction des classes |
| D-3 | Poids finetunés = dossier, pas fichier `.pt` | 1 ligne dans `resolve_model` | à trancher **avant** la phase 5 |
| D-4 | Progression : statut simple ou progression publiée | UX | trancher après la mesure de durée (R-2) |

---

## 7. Hors périmètre

Ces points sont réels et déjà recensés dans [`rapport-technique.md`](rapport-technique.md)
§7. Ils ne sont **pas** traités par ce plan et ne doivent pas s'y greffer :

- **Chemin d'upload cassé** — `api.ts` poste vers `/images/upload/{id}`, route inexistante ;
  `DicomUploadModal` envoie `files` là où l'endpoint attend `file`, sans `Authorization`.
  Sans impact ici : les analyses portent sur des séries du corpus, pas sur des uploads.
- **Re-seed** pour appliquer la correction du sexe aux 365 lignes existantes.
- **`GET /patients/` sans paramètres renvoie 400**, `NU1903` sur `System.IO.Packaging`.
- **`success_probability` et `complication_risk` restent des constantes** (0.84 / 0.05).
  Un vrai modèle de risque suppose la jointure clinique, impossible aujourd'hui
  (decisions.md §7). Ils sont **affichés** dans l'interface : à marquer comme simulés tant
  qu'ils le sont. Piste pour le jour où la jointure existera : un modèle tabulaire exporté
  en **ONNX** et consommé directement depuis .NET, sans service Python — approche déjà
  éprouvée par une promotion précédente
  ([`methode-segmentation.md`](methode-segmentation.md) §4.4).
- **`llm_report`** reste un gabarit assemblé à la main, pas un appel à un LLM.

---

## 8. Checklist

**Phase 1 — adaptateur HTTP**
- [ ] `HttpAnalysisEngine` + enregistrement DI + `Ml__BaseUrl` dans le compose
- [ ] Sérialisation snake_case, timeout explicite
- [ ] 422 distingué des erreurs transitoires
- [ ] Recette : `finetuned` demandé → `model_used: base` + `warnings` non vide

**Phase 2 — propagation**
- [ ] `ModelUsed`, `Warnings`, `FailureReason` : DTO → entité → migration → `AnalysisDto` (**en fin de record**)
- [ ] Types frontend + bandeau si `model_used !== model_variant`
- [ ] Message d'échec réel à la place de « Veuillez réessayer »

**Phase 3 — segmentation**
- [ ] Dépendances, torch CPU, poids pré-téléchargés au build
- [ ] `segmentation.py` : chargement (HU), `crop_neck`, `total` + `headneck_bones_vessels`, fusion, ligne centrale, diamètres sous-voxel
- [ ] `measure_diameters` élargi (`None` + `warnings` autorisés)
- [ ] Masques et profil écrits dans `/data/outputs/{patient_id}/analyses/{analysis_id}/`
- [ ] 4 séries passent ; **durée mesurée** ; orientation G/D vérifiée ; contrôle visuel encadrant sur 3 cas

**Phase 4 — restitution**
- [ ] `GET /analysis/{id}/outputs` (+ liste blanche, authentification)
- [ ] `GET /dataset/series` remplace `DICOM_SERIES`
- [ ] Étapes pilotées par le statut, seuils en dur supprimés
- [ ] `/viewer` : aperçus PNG, puis visionneuse DICOM

**Phase 5 — finetuning**
- [ ] `weights` = dossier (D-3)
- [ ] 20–30 cas pseudo-étiquetés puis corrigés, 5 réservés en test
- [ ] Entraînement sur GPU, checkpoint déposé
- [ ] Contourages / comptes rendus structurés demandés au CHU
