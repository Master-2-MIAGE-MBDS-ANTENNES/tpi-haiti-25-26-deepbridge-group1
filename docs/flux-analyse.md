# Flux d'une analyse de sténose : frontend → backend → worker ML

Ce document décrit **ce que l'application doit faire**, étape par étape, entre le moment où
un médecin demande une analyse et celui où il lit un résultat. Il décrit aussi **ce qu'elle
fait aujourd'hui**, qui n'est pas la même chose : les écarts sont signalés là où ils se
trouvent, avec le fichier concerné.

Il répond enfin à une question d'organisation posée directement : **faut-il un dossier par
patient contenant les DICOM ajoutés et les annotations produites par TotalSegmentator ?**
(§4 — la réponse est *oui pour les DICOM, non pour les annotations*, et la raison compte
plus que la réponse). Le §5 répond à la question suivante : **faut-il donner au médecin une
interface pour corriger ces annotations et enregistrer l'analyse ?**

> Documents liés : [`plan-implementation-segmentation.md`](plan-implementation-segmentation.md)
> (le quoi et le pourquoi de la segmentation), [`frontend-fixtures.md`](frontend-fixtures.md)
> (comment développer le frontend sans backend), [`comptes-de-test.md`](comptes-de-test.md).

---

## 1. Le flux en un coup d'œil

```
  MÉDECIN            FRONTEND              BACKEND .NET             WORKER ML
     │                   │                      │                       │
     │ choisit patient   │                      │                       │
     │ + série ─────────▶│                      │                       │
     │                   │ POST /analysis ─────▶│                       │
     │                   │                      │ valide, crée          │
     │                   │◀── 201 {id, pending} │ Analysis(Pending)     │
     │                   │                      │ met en file           │
     │  écran d'attente  │                      │                       │
     │                   │ GET /analysis/{id}   │ Running               │
     │                   │  (polling) ─────────▶│ POST /analyze ───────▶│
     │                   │                      │                       │ charge la série
     │                   │                      │                       │ recadre le cou
     │                   │                      │                       │ segmente (2 tâches)
     │                   │                      │                       │ mesure les diamètres
     │                   │                      │                       │ écrit /data/outputs/{id}/
     │                   │                      │◀──── AnalysisResult ──│
     │                   │                      │ Completed (ou Failed) │
     │                   │◀── résultat + warnings                       │
     │                   │ GET /analysis/{id}/outputs ─▶ liste des fichiers
     │◀── chiffres,      │ GET .../outputs/preview_points.png
     │    images,        │ GET .../outputs/carotid_seg.dcm ─▶ visionneuse
     │    avertissements │                      │                       │
```

Une version PlantUML de ce flux, avec les conteneurs, les volumes et la distinction
entre l'existant et la cible, est dans [`diagrammes-sequence.md`](diagrammes-sequence.md) §2.

Douze étapes, trois responsables, une règle qui les traverse : **aucune couche ne fabrique
une valeur qu'elle n'a pas mesurée.** Un côté non mesurable remonte vide et annoncé, jamais
comblé par une estimation.

---

## 2. Ce que l'application fait aujourd'hui

Vérifié dans le code, pas supposé.

| # | Étape | Où | État |
|---|---|---|---|
| 1 | Le frontend liste 4 séries en dur | `page.tsx` → `DICOM_SERIES` | fonctionne, mais chemins en dur |
| 2 | `POST /analysis/` | `AnalysisEndpoints.cs:26` | **fait** |
| 3 | Validation patient + variante, création `Pending` | `CreateAnalysisUseCase.cs` | **fait** |
| 4 | Mise en file | `queue.Enqueue()` → `AnalysisProcessorService` | **fait** — file *en mémoire* |
| 5 | `MarkRunning`, appel du moteur | `ProcessAsync` | **fait** |
| 6 | Le moteur… | `DependencyInjection.cs` | **MANQUE** — lié à `MockAnalysisEngine` |
| 7 | `Complete` / `Fail`, statut en base | `Analysis.cs` | **fait** |
| 8 | Le frontend interroge le statut | `getAnalysis` | **fait** |
| 9 | Restitution des masques et aperçus | — | **MANQUE — routes inexistantes** |

### Quatre écarts à corriger avant de parler de flux complet

1. **Le worker n'est pas branché.** `IAnalysisEngine` est lié à `MockAnalysisEngine` :
   le service `ml` peut tourner, rien ne l'appelle. Il manque un `HttpAnalysisEngine`
   (`POST http://ml:8000/analyze`) et son enregistrement.
2. **L'upload est cassé.** Le frontend appelle `POST /images/upload/{patientId}`
   (`api.ts:153`), le backend expose `POST /patients/{id}/dicom/upload`
   (`PatientEndpoints.cs:98`). Les deux ne se rencontrent pas.
3. **L'upload dépose les fichiers à plat.** `LocalFileStorageService` écrit dans
   `/data/uploads/dicom/<patientId>/` un fichier à la fois, renommé `<guid>_<nom>.dcm`,
   tous mélangés dans un seul dossier. Or `dicom_path` doit désigner **une série et une seule**
   (`data/README.md`) — `load_series` refuse un dossier qui en contient plusieurs. Une série
   de 1 355 coupes uploadée ainsi est inutilisable. Voir §4.
4. **La file est en mémoire, sans limite de parallélisme.** `ProcessAsync` est lancé en
   *fire-and-forget* (`_ = ProcessAsync(...)`) : dix demandes simultanées lancent dix
   inférences concurrentes, et un redémarrage de l'API perd les analyses en attente.

---

## 3. Le flux cible, étape par étape

### 3.1 Choisir la série — frontend

Deux origines possibles, et elles ne se ressemblent pas :

| Origine | Chemin transmis dans `dicom_path` |
|---|---|
| **Corpus CHU** (recherche, démonstration) | `/data/dataset/scan/<étude>/<série>/` |
| **Upload** (cas réel d'un patient) | `/data/uploads/dicom/<patientId>/…/<série>/` |

Le corpus est monté en **lecture seule** et n'est jamais dupliqué ; l'upload, lui, *est*
l'original — il n'existe nulle part ailleurs.

La liste des séries du corpus doit venir de `GET /dataset/series` (construit sur
`manifest.csv`) et non d'une constante : les chemins en dur cassent dès qu'un poste utilise
un `DEEPBRIDGE_DATA_ROOT` différent.

### 3.2 Demander l'analyse — frontend → backend

```http
POST /analysis/
{ "patient_id": "…", "dicom_path": "/data/dataset/scan/…/…", "model_variant": "base" }
```

Le backend valide, crée l'analyse en `Pending`, **répond immédiatement** et met en file. Il
ne bloque jamais sur l'inférence : elle dure des minutes.

À ajouter aux validations existantes : **`dicom_path` doit exister, être un dossier, et être
sous un préfixe autorisé** (`/data/dataset/scan/` ou `/data/uploads/dicom/`). Un chemin
arbitraire venant du client est une traversée de répertoire en attente.

### 3.3 Traiter — backend → worker

```http
POST http://ml:8000/analyze
{ "analysis_id": "…", "dicom_path": "…", "model_variant": "base" }
```

Quatre exigences que le squelette actuel n'a pas :

- **Délai d'attente généreux et explicite.** L'inférence mesurée est de ~2 min par tâche,
  deux tâches par série : un `HttpClient` par défaut (100 s) échouerait systématiquement.
  Compter 15 min, et le dire dans la configuration plutôt que dans le code.
- **Un seul travail à la fois.** Un sémaphore autour de l'appel : deux inférences
  simultanées sur la même machine se disputent la mémoire et doublent la durée des deux.
- **Idempotence.** Si le worker a déjà écrit `/data/outputs/{patient_id}/analyses/{analysis_id}/analysis.json`,
  ne pas recalculer — c'est ce qui rend un réessai sûr.
- **Distinguer les deux échecs.** Worker injoignable ou erreur 5xx → `Failed`, on peut
  réessayer. Série illisible ou refus de recadrage (422) → `Failed` **définitif**, réessayer
  ne changera rien : le message doit remonter tel quel au médecin.

### 3.4 Segmenter et mesurer — worker

Dans l'ordre, chaque étape pouvant refuser :

| Étape | Refus possible | Ce qui remonte |
|---|---|---|
| Charger la série (tri sur `ImagePositionPatient`, unités Hounsfield) | plusieurs séries dans le dossier | 422, l'analyse échoue |
| Recadrer sur le cou (poumons ↔ sinus) | aucun poumon vu → `valid=False` | avertissement + bornes manuelles requises |
| Segmenter (`total` puis `headneck_bones_vessels`) | masque interrompu à la bifurcation | avertissement, la mesure continue |
| Mesurer (sphère inscrite 3D, en mm) | diamètre au plancher de résolution | **côté rendu `null`** + avertissement |
| Écrire le lot dans `/data/outputs/{patient_id}/analyses/{analysis_id}/` | disque plein | 500 |

Le worker répond le payload décrit en annexe et **n'écrit rien en base** : la base
appartient au backend.

### 3.5 Enregistrer — backend

`Complete(...)` puis `Completed`. Un point de vocabulaire qui a des conséquences :

> **Une mesure non recevable n'est pas un échec.** L'analyse a abouti, elle a produit des
> masques, des images et un refus motivé. Statut `Completed`, carotide concernée à `null`,
> avertissement rempli. Marquer `Failed` ferait disparaître les images qui permettent
> justement au médecin de comprendre le refus.

Deux ajustements de contrat en découlent (détaillés au
[notebook 03 §4](../ml/notebooks/README.md)) : les deux carotides en `Optional` côté worker,
et `recommendation` nullable — `Analysis.Complete()` prend aujourd'hui un `string` non
nullable alors que la propriété est `string?`.

### 3.6 Restituer — backend → frontend

| Route | Rôle |
|---|---|
| `GET /analysis/{id}` | chiffres, statut, avertissements, `artifacts` |
| `GET /analysis/{id}/outputs` | la liste des fichiers produits |
| `GET /analysis/{id}/outputs/{fichier}` | un aperçu, un masque, le rapport |

Sous `RequireAuthorization()`, avec liste blanche d'extensions et compression (le DICOM SEG
fait 34 Mo brut, 0,08 Mo gzippé).

Côté écran : les chiffres, **les images**, les avertissements en évidence, puis la
visionneuse (labelmap cornerstone3d chargé depuis `carotid_seg.dcm`).

---

## 4. Où vivent les fichiers — la question posée

### 4.1 Les DICOM ajoutés pour un patient : **oui, un dossier par patient**

Mais un dossier par patient **et par série** :

```
/data/uploads/dicom/
    <patientId>/
        <studyInstanceUid>/
            <seriesInstanceUid>/*.dcm
```

Quatre raisons, dans l'ordre d'importance :

1. **Le contrat l'exige.** `dicom_path` doit désigner exactement une série ; un dossier plat
   par patient mélange les acquisitions et rend le chargement impossible dès la deuxième.
2. **L'effacement d'un patient devient une opération unique** — supprimer une sous-arborescence.
   Avec des fichiers à plat préfixés par un GUID, il faut ouvrir chaque en-tête pour savoir
   à qui il appartient.
3. **Les noms de fichiers d'origine sont conservés.** Le préfixe `<guid>_` actuel n'empêche
   aucune collision utile (les UID le font déjà) et interdit de reconnaître un doublon.
4. **L'arborescence dit la vérité sans base de données.** Patient → étude → série est la
   hiérarchie DICOM elle-même.

**Ce que cela implique pour l'upload :** il doit accepter *plusieurs* fichiers (ou une
archive), lire `StudyInstanceUID` / `SeriesInstanceUID` de chaque en-tête et ranger en
conséquence, puis rendre **le chemin de la série**, pas celui d'un fichier. C'est ce chemin
que `POST /analysis` recevra.

> **Le corpus CHU ne se copie pas.** Une série fait 300 à 700 Mo. Analyser une série du
> corpus référence `/data/dataset/scan/…` en lecture seule ; dupliquer 150 études dans des
> dossiers patients remplirait le disque sans rien apporter — et le corpus n'est de toute
> façon destiné à un dossier patient : il est rattaché à une étude via la colonne `CODES`
> de l'Excel (`decisions.md` §7), ce qui sert la recherche, pas le suivi d'un patient.

### 4.2 Les annotations produites par TotalSegmentator : **non, pas dans le dossier patient**

Elles vont dans un espace indexé par **analyse** :

```
/data/outputs/<analysisId>/
    analysis.json  carotid_seg.dcm  mask_right.nii.gz  mask_left.nii.gz
    diameter_profile.json  preview_*.png  report.md  report.html
```

Quatre raisons :

1. **L'unité de reproductibilité est l'analyse, pas le patient.** La même série analysée
   avec le modèle de base puis avec le finetuné produit deux masques différents, tous deux
   légitimes. Rangés par patient, le second écraserait le premier ou exigerait un
   sous-dossier… qui serait l'identifiant d'analyse.
2. **La base possède déjà le lien patient → analyse.** Le réinscrire dans les chemins crée
   une seconde vérité, qui divergera.
3. **Ces URL partent dans le navigateur.** `…/outputs/preview_points.png` finit dans les
   journaux d'accès et l'historique. Y faire figurer un identifiant patient ferait fuir
   l'identité hors de la base sans nécessité.
4. **Les droits d'écriture disent la responsabilité.** Le compose monte
   `dicom_uploads` en écriture pour l'API et `ml_outputs` en écriture pour le worker,
   chacun en lecture seule chez l'autre. Mélanger uploads et sorties dans une même
   arborescence casserait ce cloisonnement.

### 4.3 Les annotations **corrigées à la main** : un troisième espace

Ne pas les confondre avec les précédentes. Un masque produit par TotalSegmentator est le
résultat d'un calcul, jetable et reproductible. Un masque **corrigé par un médecin** est une
donnée d'apprentissage, coûteuse et irremplaçable — c'est ce qui débloquera le finetuning
(plan §5.5).

```
/data/annotations/<seriesInstanceUid>/
    mask_corrected.nii.gz
    provenance.json     # analyse d'origine, correcteur, date, outil, version du modèle
```

Indexé par **série**, pas par patient : une annotation décrit une image, pas une personne.

### 4.4 Récapitulatif

| Espace | Clé | Écrit par | Effaçable ? | Rétention |
|---|---|---|---|---|
| `/data/dataset/` | étude / série | personne (lecture seule) | non | permanent |
| `/data/uploads/dicom/` | **patient** / étude / série | API | oui, avec le patient | selon la politique de conservation |
| `/data/outputs/` | **analyse** | worker | oui, à tout moment | purgeable — se recalcule |
| `/data/annotations/` | **série** | outil de correction | non sans décision explicite | permanent — c'est du travail humain |

Deux conséquences pratiques :

- **`/data/outputs` grossit vite** : ~36 Mo par analyse, dont 34 pour le DICOM SEG. Cent
  analyses = 3,6 Go. Prévoir une purge des analyses anciennes ; elles se régénèrent.
- **`/data/outputs` est purgeable, `/data/annotations` ne l'est pas.** C'est la distinction
  qui doit gouverner les sauvegardes.

---

## 5. Corriger et valider — quelle interface donner au médecin

Deux demandes se ressemblent et n'ont pas la même réponse : **enregistrer l'analyse d'un
patient**, et **laisser le médecin corriger les annotations**.

### 5.1 Enregistrer l'analyse : c'est déjà fait, ce qui manque est la relecture

L'analyse est persistée automatiquement, rattachée à son patient, avec ses mesures et son
statut. Ce qui n'existe pas, c'est la **trace d'une relecture humaine** : l'entité
`Analysis` n'a aucun champ de validation. Un résultat non recevable et un résultat relu puis
approuvé sont aujourd'hui indiscernables en base.

C'est l'ajout le moins cher du lot : trois champs et une route.

| Champ | Contenu |
|---|---|
| `ReviewedBy` | l'utilisateur Keycloak qui a relu |
| `ReviewedAt` | horodatage |
| `ReviewVerdict` | par côté : `juste` / `faux` / `non évaluable`, plus un commentaire libre |

### 5.2 Corriger : oui, mais pas en peignant dans le navigateur d'abord

> **Renversé le 30 août 2026 — voir [`decisions.md`](decisions.md) §12.** L'ordre posé
> ci-dessous reste juste sur le fond, mais son estimation de coût était fausse pour ce
> dépôt : `BrushTool`, `EraserTool` et `RegionSegmentPlusTool` sont déjà enregistrés dans le
> viewer, la bibliothèque livre le reste, et la lecture d'un DICOM SEG est déjà écrite.
> L'étape 3 ne demande donc pas des semaines — il manque l'export du masque corrigé, une
> route de dépôt, et la re-mesure. Elle est décidée. Le second argument de cette section,
> lui, tient toujours : personne ne connaît le taux de correction — et c'est précisément
> l'édition qui le mesurera.

L'outil de correction est **déjà tranché** : 3D Slicer ou ITK-SNAP (§5.5 du plan
d'implémentation), pas un éditeur maison. Reconstruire un pinceau 3D, l'annulation et la
propagation entre coupes dans cornerstone3d représente des semaines de travail, pour un
résultat inférieur à un outil que les radiologues connaissent déjà.

Ce qui manque n'est donc pas un éditeur, c'est **le circuit** : faire entrer un masque
corrigé dans le système, et savoir quelles séries méritent d'être corrigées.

| Étape | Ce que le médecin fait | Coût | Ce que cela débloque |
|---|---|---|---|
| **1. L'avis** | par côté : juste / faux / non évaluable, avec un commentaire | un formulaire | la mesure qui manque aujourd'hui : **à quelle fréquence le pipeline se trompe** — et la liste priorisée des séries à corriger |
| **2. L'import** | corrige dans Slicer, dépose le masque (SEG ou NIfTI) | une route d'upload et un `provenance.json` | le **Dice** auto contre corrigé, et les pseudo-étiquettes du finetuning |
| **3. L'édition en ligne** | retouche le contour dans le navigateur | des semaines | du confort — **seulement si l'étape 1 montre qu'on corrige souvent** |

L'ordre n'est pas négociable : **l'étape 1 dit si l'étape 3 vaut son prix.** Si la
segmentation est jugée juste dans 90 % des cas, un éditeur intégré est un luxe ; si c'est
40 %, la correction *est* le projet. Personne ne connaît ce chiffre — le corpus ne contient
aucune annotation de référence. La machine sait déjà déclarer certains côtés non recevables
(§3.4) ; ce qu'elle ne sait pas, c'est si les côtés qu'elle déclare **recevables** le sont.

### 5.3 Quatre règles, quelle que soit l'option retenue

1. **Une correction ne modifie jamais l'analyse d'origine.** Elle crée un enregistrement
   dérivé. Écraser le masque automatique détruirait la seule chose qui permet de mesurer le
   modèle — la comparaison auto/corrigé — et la reproductibilité avec.
2. **Traçabilité complète** : qui, quand, sur quelle analyse, avec quel outil et quelle
   version de modèle. C'est le `provenance.json` de §4.3.
3. **Un NASCET recalculé sur un masque corrigé n'a pas le même statut** qu'un NASCET
   automatique : c'est une mesure assistée par un humain. L'interface doit le distinguer,
   sinon les deux se mélangent dans le dossier du patient.
4. **Le vocabulaire de l'interface engage.** Le pipeline n'a **aucune validation clinique** :
   ni Dice, ni NASCET de radiologue à lui opposer. Un bouton « Valider » transforme un outil
   non validé en ce qui ressemble à un acte médical signé. Tant que la validation n'existe
   pas, écrire « avis sur la segmentation », jamais « validation du diagnostic » — et
   afficher la finalité réelle : *améliorer le modèle*, pas *produire un document clinique*.

### 5.4 Recommandation

Faire l'**étape 1 maintenant** : elle est petite, elle ne bloque rien, et c'est la seule
façon d'obtenir le chiffre qui manque. Faire l'**étape 2** quand le finetuning devient la
priorité, puisque c'est elle qui l'alimente. Ne faire l'**étape 3** que si l'étape 1 la
justifie.

Le rapport destiné au médecin existe déjà (`report.md` / `report.html` dans le lot
d'analyse) : ce qui lui manque, c'est d'être rattaché au dossier patient et figé en version
— ce que l'étape 1 apporte au passage.

---

## 6. Ce qu'il reste à écrire

| Brique | À faire |
|---|---|
| Backend | `HttpAnalysisEngine` + enregistrement à la place du bouchon ; validation du préfixe de `dicom_path` ; routes `outputs` (auth, liste blanche, compression) ; `GET /dataset/series` ; upload multi-fichiers rangé par série ; corriger l'URL d'upload ; **champs de relecture (§5.1) et route d'avis** |
| Worker | brancher `segmentation.py` sur `main.py` ; carotides en `Optional` ; bloc `artifacts` ; écriture du lot dans `/data/outputs/{patient_id}/analyses/{analysis_id}/` |
| Frontend | état vide pour une carotide non mesurable ; affichage des `warnings` ; affichage des aperçus et du rapport ; étapes pilotées par le statut et non par un chronomètre ; **formulaire d'avis par côté (§5.1)** ; visionneuse cornerstone3d |
| Infra | limiter le parallélisme des inférences ; politique de purge de `/data/outputs` ; **espace `/data/annotations/` et son import (§5.2, étape 2)** |

---

## Annexe — le payload du worker

Forme rendue au backend, telle que produite par
[`ml/tools/analysis_bundle/`](../ml/tools/README.md) et vérifiée sur une série réelle :

```json
{
  "analysis_id": "a1b2c3d4-0000-4000-8000-000000000001",
  "model_requested": "base",
  "model_used": "base",
  "warnings": [
    "Côté left : masque INTERROMPU sur 1.2 mm — l'ICA décroche à la bifurcation.",
    "D_sténose (0.60 mm) au PLANCHER DE RÉSOLUTION : NASCET non recevable."
  ],
  "right_carotid": {
    "d_stenosis": 3.05, "d_distal": 3.48, "d_bulb": 7.71,
    "nascet_percent": 12, "ecst_percent": 60, "severity": "mild"
  },
  "left_carotid": null,
  "success_probability": 0.84,
  "complication_risk": 0.05,
  "recommendation": "monitoring",
  "recommendation_rationale": "Sténose à 12 % (NASCET) à droite, surveillance
                               — sur un seul côté mesurable.",
  "llm_report": "Voir report.md — TotalSegmentator (base).",
  "artifacts": [
    { "name": "carotid_seg.dcm", "kind": "dicom_seg",
      "bytes": 34335234, "url": "/analysis/…/outputs/carotid_seg.dcm" }
  ]
}
```

`success_probability`, `complication_risk` et `recommendation` restent des **valeurs de
remplissage** tant qu'aucun modèle de risque n'est entraîné. Toute interface qui les affiche
doit le dire.

---

## Régénérer les versions LaTeX et PDF

Ce fichier Markdown est la **source unique**. Le `.tex` et le `.pdf` en sont dérivés :
les modifier à la main les ferait diverger.

```bash
cd docs
pandoc flux-analyse.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  -V documentclass=article -V fontsize=10pt -V lang=fr \
  -V title="Flux d'une analyse de sténose" \
  -V subtitle="frontend, backend, worker ML — et où vivent les fichiers" \
  -V author="DeepBridge 25/26" -V date="20 août 2026" \
  --syntax-highlighting=tango -o flux-analyse.tex
xelatex flux-analyse.tex && xelatex flux-analyse.tex     # deux passes
```

Trois détails de fabrication, chacun corrigeant un défaut silencieux :

- **`--from=markdown`, pas `gfm`** : seul ce lecteur calcule des largeurs de colonnes.
  Avec `gfm`, les tableaux sortent en colonnes `l`, ne se coupent pas, et débordent de la page.
- **`preambule-deepbridge.tex` fixe la police à chasse fixe sur DejaVu Sans Mono** : le
  schéma du §1 est dessiné avec `│ ─ ▶ ◀`, que Latin Modern ne possède pas — XeLaTeX les
  **effacerait sans erreur**, laissant un schéma vide.
- **Pas de chemins longs dans les cellules de tableau** : une chaîne à chasse fixe ne se
  coupe pas et déborde sur la colonne voisine. Les chemins vont dans le texte ou dans un
  bloc de code.
