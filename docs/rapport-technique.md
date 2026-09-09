---
title: "DeepBridge — Rapport technique"
---

## Abstract

::: {lang=en}
DeepBridge measures carotid stenosis (NASCET) from CTA studies. This report records the
architecture and the corpus analysis, and above all the reasons behind each decision.

Two measured results shape everything else.

The first is negative and will not change. The CHU Nice corpus carries no annotation at
all: 138,008 DICOM headers were read, and not one segmentation or measurement object came
back — no RTSTRUCT, no SEG, no structured report holding a radiologist's NASCET. There is
no Dice to compute and no ground truth to measure against. Any supervised finetuning has
to start by producing the labels.

The second was negative and no longer is. Linking the 150 imaging studies to the 651
clinical rows looked unrecoverable by inference: matching on sex and dates is unique for
only 22% of studies. The key was in the data. The `CODES` column of the spreadsheet names
the study folder, and it matches 149 studies out of 150 — confirmed by two independent
signals.

Between those two, the measurement chain was corrected. Cervical cropping could land on
the skull, and the internal carotid mask touched the last slice of the volume in 50 sides
out of 54, so the NASCET denominator was being read on a truncated vessel. 134 of the 135
carotid CTA series have gone through the chain, 122 of them with a usable measurement. The junction between the two TotalSegmentator tasks
still breaks on 37 of those 54 sides; repairing that mask in the viewer is the current
work. The measurements are mechanically sounder than they were — they are not validated,
and cannot be until a ground truth exists.
:::

---

## 1. Résumé

Ce document décrit les travaux d'architecture et d'analyse de données menés sur DeepBridge,
et surtout **les raisons** de chaque choix. Trois axes :

1. **Simplification de l'architecture** — retrait de deux couches de passerelle qui
   n'apportaient rien, durcissement des interfaces qui, elles, comptent.
2. **Choix du modèle de segmentation à l'analyse** — TotalSegmentator de base, finetuné,
   ou comparaison des deux côte à côte.
3. **Analyse du corpus CHU Nice** — inventaire complet, et deux constats qui conditionnent
   la suite du projet : l'absence totale d'annotations, et la façon dont les images se
   relient aux données cliniques.

Deux résultats structurent ce rapport, et tous deux sont **mesurés**.

Le premier est négatif et ne bougera pas : le corpus **ne contient aucune annotation** —
138 008 en-têtes DICOM lus, zéro objet de mesure ou de segmentation. Il n'existe donc ni
Dice calculable, ni NASCET de radiologue pour valider une mesure. Tout finetuning supervisé
devra commencer par produire les étiquettes.

Le second était négatif et ne l'est plus. La correspondance entre les 150 études d'imagerie
et les 651 lignes cliniques semblait irrécupérable par inférence, et le rapport a longtemps
conclu qu'il fallait la demander au CHU. Elle a finalement été trouvée dans les données
elles-mêmes : la colonne `CODES` de l'Excel porte le nom du dossier d'étude DICOM, ce qui
relie **149 études sur 150**, vérifié par deux signaux indépendants (§5.4). C'est ce qui rend
l'étude morphologie / complications possible.

---

## 2. Architecture

> Le diagramme de séquence complet — frontend, backend, worker, conteneurs et volumes,
> avec la distinction entre l'existant et la cible — est en **annexe A.2**.

### 2.1 Orchestration Docker déplacée de `backend/` vers `infra/`

`docker-compose.yml` orchestrait six services, dont un seul relevait du backend. Postgres,
pgAdmin, Keycloak, Kong et Caddy sont des composants de plateforme : les ranger sous le
dossier source d'une équipe obligeait le frontend et le ML à venir y chercher leur
orchestration.

Déplacé avec `git mv` (historique préservé), avec deux précautions :

- `name: backend` figé en tête du fichier. Compose dérive le nom de projet du dossier
  parent : sans cette ligne, les volumes seraient devenus `infra_postgres_data` et les
  données existantes auraient été orphelines.
- Le contexte de build devient `../backend`, le `.dockerignore` continue de s'appliquer
  (Docker le résout comme `<contexte>/.dockerignore`).

### 2.2 Kong et Caddy retirés

**Constat.** `kong.yml` était du passe-plat pur : trois routes vers un seul upstream, aucun
plugin, aucune authentification appliquée, `strip_path: false`. L'API valide elle-même les
JWT Keycloak via JWKS et gère son propre CORS. Caddy ne faisait que terminer le TLS pour
`localhost` avec un certificat auto-signé.

**Décision.** Les deux sont supprimés. L'API est publiée sur le port **8000** — celui
qu'occupait Kong — donc `NEXT_PUBLIC_API_URL` garde sa valeur par défaut et **le frontend
n'a subi aucune modification**. Les routes Kong étant en `strip_path: false`, les chemins
sont identiques avec ou sans passerelle.

**Quand revenir dessus.** Plusieurs services à exposer derrière une seule URL publique, du
rate limiting, ou une terminaison TLS avec un vrai domaine.

### 2.3 Ni broker de messages, ni stockage objet

Une architecture cible proposée ajoutait RabbitMQ et MinIO. Analyse :

- **RabbitMQ ne protège pas d'un changement de base de données.** L'état des jobs vit dans
  la table `analyses` ; un broker ne transporterait que le déclencheur, un GUID. Changer de
  SGBD imposerait de toute façon de migrer la table. Les deux sujets sont orthogonaux.
- **La portabilité vient déjà de l'architecture hexagonale.** `DeepBridge.Domain` n'a aucun
  paquet NuGet, `Application` ne dépend que de FluentValidation, EF Core et Npgsql
  n'apparaissent que dans `Infrastructure`. Aucun type exotique PostgreSQL n'est utilisé
  (`risk_factors` est un `text` via conversion, pas un `text[]`).
- **MinIO répond à une question de cible d'hébergement, pas de base de données.** Le disque
  local suffit tant que l'hôte fournit un disque persistant. Le cas qui inverserait la
  décision est un PaaS à système de fichiers éphémère (Azure App Service, Render, Railway),
  où les DICOM disparaîtraient au redémarrage — panne silencieuse en développement.
  Le cas échéant : un service managé compatible S3, **pas** MinIO auto-hébergé, dont la
  raison d'être est la parité S3 en développement local.

**Contrainte à vérifier avant tout stockage cloud** : des DICOM issus d'un CHU relèvent
potentiellement de l'hébergement de données de santé (HDS) en France.

### 2.4 Durcissement des ports (~40 lignes, aucun service ajouté)

C'est ce qui rend les décisions ci-dessus réversibles à faible coût.

| Avant | Après |
|---|---|
| `AnalysisEndpoints` injectait la classe concrète `AnalysisProcessorService` | port `IAnalysisQueue` dans la couche Application |
| `IFileStorageService` n'avait que `SaveDicomAsync` | ajout de `GetDicomAsync` et `ExistsAsync` |
| paramètre nommé `path` | paramètre nommé **`storageRef`** |

Le renommage n'est pas cosmétique : `SaveDicomAsync` renvoie une **référence de stockage
opaque**, que seul l'adaptateur sait interpréter. Chemin disque aujourd'hui, clé d'objet si
l'on passe un jour à S3 — le basculement reste confiné à une classe et une ligne de DI.

### 2.5 Espace de données commun `/data`

**Le défaut corrigé.** L'API montait le corpus sur `/app/data`, le worker ML ne le montait
pas du tout, et le frontend envoyait `dicom_path = /app/data/dicom/serie_01`. Le service
chargé de la segmentation ne voyait pas le dossier dont on lui donnait le chemin : au
branchement de l'adaptateur HTTP, **toutes les analyses auraient échoué** en « fichier
introuvable ».

**Règle posée.** *Un chemin stocké doit se résoudre à l'identique dans tout conteneur qui
le manipule.*

| Chemin conteneur | Support | `api` | `ml` | Propriétaire |
|---|---|---|---|---|
| `/data/dataset` | bind hôte | lecture | lecture | — (corpus en entrée) |
| `/data/uploads` | volume `dicom_uploads` | **écriture** | lecture | api |
| `/data/outputs` | volume `ml_outputs` | lecture | **écriture** | ml |
| `/data/models` | bind hôte | — | lecture | ml |

L'asymétrie lecture/écriture encode la propriété : un seul service écrit à un endroit donné.
Elle se vérifie en une commande (`touch` dans un montage `ro` échoue).

La racine hôte est configurable par `DEEPBRIDGE_DATA_ROOT`. Le dossier `data/` est à la
**racine du dépôt**, volontairement pas sous `backend/` : il appartient autant au ML.

### 2.6 Compilation locale débloquée

`dotnet build` échouait en `NU1008`/`NU1011`. Cause : deux fichiers d'un projet voisin dans
le dossier parent du dépôt, remontés par MSBuild. Ils imposaient Central Package Management,
`TreatWarningsAsErrors`, et surtout un `ArtifactsPath` qui **écrivait les binaires hors du
dépôt**.

`backend/Directory.Build.props` neutralise le tout. Il faut **deux** propriétés :
`ImportDirectoryPackagesProps=false` (car `Directory.Packages.props` a sa propre recherche
ascendante, indépendante) et `ManagePackageVersionsCentrally=false`.

---

## 3. Choix du modèle de segmentation

### 3.1 Modélisation

L'énumération du domaine ne contient que **deux** valeurs : `Base` et `FineTuned`.

« Comparer les deux » **n'est pas une variante de modèle** : c'est une action d'interface
qui crée **deux analyses** sur la même série. Une analyse = un modèle = une ligne en base.
Cela garde le domaine propre, l'historique patient lisible, et évite une troisième branche
dans tout le backend.

### 3.2 Chaîne complète

`ModelVariant` (domaine) → colonne `model_variant` → `CreateAnalysisRequest` → validateur →
use case → `IAnalysisEngine.AnalyzeAsync` → worker ML → sélecteur frontend.

La migration porte `defaultValue: "base"` et non `""` : les 365 lignes existantes sont
relues via `Enum.Parse<ModelVariant>`, qui échouerait sur une chaîne vide.

Dans la vue comparée, chaque colonne est identifiée par `analysis.model_variant`, **jamais
par l'ordre du tableau** : les deux POST partent quasi simultanément et le polling se fait
par identifiant.

![Le sélecteur de variante sur l'écran d'analyse](images/ecran-selecteur-variante.png){width=100%}

Un défaut préexistant a été corrigé au passage : `handleLaunch` lisait `selectedSerie` sans
l'avoir en dépendance de `useCallback`. Changer de série après avoir choisi le patient
pouvait poster l'ancien chemin.

### 3.3 Résultat vérifié

```
base       droite = 60 % (moderate)   gauche = 24 % (mild)
finetuned  droite = 69 % (severe)     gauche = 29 % (mild)
                   Δ NASCET droite = +9 points
```

Les deux variantes renvoient des mesures **délibérément différentes** dans le bouchon : si
elles étaient identiques, la vue comparée serait invérifiable.

![Vue comparée : les deux variantes côte à côte, chaque colonne identifiée par `model_variant`](images/ecran-vue-comparee.png){width=100%}

### 3.4 Le modèle finetuné n'existe pas encore

Il est traité comme un **emplacement déclaré** : entrée de registre plus chemin de poids
attendu (`/data/models/totalseg_chu_nice.pt`). Tant que les poids sont absents, le worker
retombe sur le modèle de base **en le signalant explicitement** — `model_used` différent de
`model_requested`, et un `warnings` non vide.

Jamais de repli silencieux : sans cela, une comparaison base/finetuné afficherait deux
colonnes identiques sans que personne ne comprenne pourquoi.

### 3.5 Recadrage cervical et mesure des diamètres — trois corrections mesurées

Le pipeline réduit la série au cou avant l'inférence, puis mesure les diamètres par sphère
inscrite le long de l'axe du vaisseau ; mesurer ainsi, axe d'abord et section ensuite, est
la démarche que suit aussi la quantification de sténose carotidienne sur angioscanner
décrite par [@Tang2013]. Trois défauts y ont été trouvés et corrigés en août 2026. Chacun était **silencieux** :
aucun ne levait d'erreur, tous produisaient des chiffres plausibles et faux.

**a) Le recadrage pouvait tomber sur le crâne.** Le critère retenait la *plus longue* plage
contiguë sans air intra-corporel. Sur l'étude `…161006228_CT`, la plage du **crâne**
(au-dessus des sinus) compte 48 échantillons contre 44 pour le cou : le volume était donc
recadré sur le cerveau, et `valid=True` ne signalait rien. Le cou est désormais la
**première** plage calme **au-dessus des poumons** — une contrainte anatomique, pas une
heuristique de longueur.

**b) Le recadrage coupait l'artère à mesurer.** La borne haute s'arrêtait au début des sinus,
alors que la carotide interne monte vers la base du crâne. Mesuré sur **54 côtés : dans 50 cas
le masque ICA touchait la dernière coupe du volume**. Or `D_distal` — le dénominateur du
NASCET — est pris sur le quart supérieur du profil, donc précisément à l'endroit de la coupure,
sur un vaisseau tronqué. **Tous** les pourcentages en étaient biaisés. La marge haute passe de
10 à **40 mm** ; le volume conservé passe d'environ 40 % à 47 % de la série.

**c) Les diamètres près d'un bord de masque étaient limités par le bord.** La sphère inscrite
est calculée en 3D : à quelques voxels d'une extrémité en z, son rayon est borné par
l'extrémité, pas par le vaisseau. C'est ce qui produisait un « diamètre » de **0,60 mm sur une
artère visiblement normale**, juste au-dessus d'un trou de jonction. Les coupes situées à moins
de **3 mm** d'un bord de masque sont désormais déclarées **non mesurables** — écartées, pas
rattrapées.

**Effet mesuré**, série `20120611_TSA`, avant puis après :

| Côté | Avant | Après |
|---|---|---|
| droite | NASCET 12,4 % | NASCET 11 % |
| gauche | **non recevable** — `D_sténose` 0,60 mm au plancher de résolution | **NASCET 59 %**, sans avertissement |
| masque ICA | touche la dernière coupe | 216–519 sur 616 — l'artère est entière |

Un côté rejeté comme artefact devient mesurable, avec un diamètre minimal de 1,63 mm, soit
environ trois voxels.

**Un quatrième défaut, dans le cache.** Les masques sont mis en cache par étude. Le cache ne
mémorisait pas le recadrage sur lequel il avait été calculé : après la correction, un masque
d'hier aurait été relu pour un volume différent. Une empreinte (`crop.json`) est désormais
écrite, et — point important — **un cache sans empreinte est traité comme invalide**, non comme
valide par défaut. Le contrôle de géométrie de `read_nifti_mask` a d'ailleurs intercepté le cas
réel : `masque (517, 512, 512) ≠ volume (617, 512, 512)`.

> **Ce que ces corrections n'établissent pas.** Elles suppriment des erreurs *mécaniques* — une
> référence prise sur un vaisseau coupé, un rayon borné par un bord. Elles ne rendent pas la
> mesure **exacte** : le corpus ne contient aucun masque de référence ni aucun NASCET de
> radiologue. « Plus mécaniquement faux » n'est pas « juste ».

**Ce qui reste ouvert, et qui ne vient pas de nous.** La carotide primitive et la carotide
interne proviennent de **deux tâches TotalSegmentator distinctes**, à deux résolutions (1,5 mm
et 0,75 mm), entraînées séparément : rien ne garantit qu'elles se rejoignent. Mesuré sur les
mêmes 54 côtés, **37 présentent un trou à la jonction**, de 1 à 92 coupes. S'y ajoute l'absence
de classe pour la carotide **externe**, qui laisse le modèle sans critère à la bifurcation.
Six côtés sur soixante ressortent avec un masque entièrement vide.

---

## 4. Worker ML

> Le traitement d'une série DICOM à l'intérieur du worker, couche par couche et avec
> ses points de refus, est en **annexe A.1**.

Service Python (FastAPI) derrière un profil Compose, non publié sur l'hôte — joignable
seulement depuis le réseau Compose à `http://ml:8000`.

**Le calcul NASCET/ECST est réel et complet.** Seule la mesure des diamètres est simulée,
isolée dans une fonction unique :

```python
measure_diameters(dicom_path, side, variant) -> (d_stenosis, d_distal, d_bulb)
```

Nous remplaçons cette seule fonction par TotalSegmentator ; le reste du fichier ne
change pas.

```
NASCET % = (1 − D_sténose / D_distal) × 100     référence : artère distale saine
ECST   % = (1 − D_sténose / D_bulbe)  × 100     référence : diamètre du bulbe
```

Gradation retenue : `< 50 %` mild, `50–69 %` moderate, `≥ 70 %` severe. Seuil de
recommandation chirurgicale : NASCET ≥ 50 %. **Ces deux seuils sont des décisions
cliniques et doivent être validés par le médecin en charge du projet**, ils sont marqués
comme tels dans le code.

Depuis l'extraction du corpus, un `dicom_path` introuvable renvoie **422** au lieu d'un
simple avertissement.

---

## 5. Analyse du corpus CHU Nice

### 5.1 Faut-il travailler depuis le zip ? Non — et il ne faut pas tout extraire

| Constat mesuré | Conséquence |
|---|---|
| `dcm2niix`, TotalSegmentator et nnU-Net lisent des dossiers, pas des archives | lecture directe impossible |
| Les `.dcm` sont DEFLATE dans le zip (ratio 0,46) ; les `.cab` n'ont aucun accès aléatoire | lecture à la demande coûteuse |
| Ratio `.dcm`/`.cab` mesuré = **2,09** → corpus complet ≈ **73 Go** | ne tient pas dans l'espace disponible |

**Le zip est la seule copie complète du corpus.** Il y a 150 études, **toutes** en `.cab`
(35,1 Go) ; seules 9 sont aussi livrées décompressées (5,3 Go). Supprimer les `.cab`
détruirait 141 études sur 150.

La bonne forme est un **flux** : une étude décompressée à la fois dans un dossier
temporaire, on ne garde que la série utile, le reste est supprimé. Pic disque ~1 Go quel que
soit le nombre d'études traitées.

### 5.2 Inventaire

```
150 études · 195 séries · 148 patients distincts
135 séries TSA (angioscanner carotidien)
36 Ko de disque consommé pour inventorier l'ensemble
```

**TSA = Troncs Supra-Aortiques** — c'est l'angioscanner carotidien, la seule série utile.
`SeriesDescription` est donc le critère de sélection ; les autres séries sont des
topogrammes (`Scouts`) ou des acquisitions crâniennes (`CRANE`). Variantes rencontrées :
`TSA`, `TSAO`, `TSA CD`, `ANGIO TSA`.

Note de performance : cibler un membre d'un `.cab` avec `-F` oblige quand même à dérouler
tout le flux, la compression étant solide. Une extraction complète par étude est **~7×**
plus rapide (7 s contre 47 s par étude), pour un pic disque acceptable.

### 5.3 Aucune annotation, nulle part

Reproductible : [`ml/notebooks/01-exploration-corpus.ipynb`](../ml/notebooks/01-exploration-corpus.ipynb)
et `ml/tools/audit_annotations.py`.

**L'audit porte sur la totalité du corpus** : les 150 `.cab` ouverts, la classe SOP lue sur
chacun des **138 008** fichiers DICOM. Ce n'est plus une extrapolation depuis un échantillon.

| Classe SOP | Fichiers |
|---|---|
| CT Image | 137 941 |
| Secondary Capture | 66 |
| X-Ray Radiation Dose SR | 1 |
| **Objets d'annotation ou de mesure** | **0** |
| **Classes hors nomenclature attendue** | **0** |

La recherche était volontairement large — pas seulement les masques :

| Famille recherchée | Ce qu'elle aurait apporté | Trouvé |
|---|---|---|
| RT Structure Set, Segmentation, Surface Segmentation | contourages, masques d'entraînement | 0 |
| Presentation State (GSPS…) | mesures tracées, annotations graphiques | 0 |
| Structured Report (Basic Text, Enhanced, Comprehensive) | **NASCET saisi par le radiologue** | 0 |
| Registration, Fiducials | recalages, repères | 0 |

Le second zéro compte autant que le premier : **aucune classe SOP inattendue**, donc pas
de type d'objet auquel on n'aurait pas pensé. Les 66 *Secondary Capture* sont des copies
d'écran (rapports de dose, post-traitements TeraRecon) — des images matricielles. L'unique
*SR* est un rapport de dose de rayonnement, ce qui est le sens du suffixe `_CT_SR`.

Zéro RTSTRUCT, zéro SEG. L'Excel ne contient par ailleurs **aucune** mesure d'imagerie : ni
NASCET, ni ECST, ni diamètre — uniquement démographie et suites chirurgicales.

**Conséquence.** Le finetuning supervisé d'un modèle de segmentation exige des paires
image/masque. Il faudra **créer** les labels. L'option la moins coûteuse est de produire des
pseudo-labels avec TotalSegmentator puis de les faire corriger (~10–15 min par cas au lieu
de 30–60 min pour une annotation *ex nihilo*).

L'ordre de grandeur atteignable est connu : entraîné sur des contourages de radiologue, un
modèle nnU-Net segmente les vaisseaux carotidiens avec un Dice de 0,974 et s'accorde avec
les médecins sur le degré de sténose à Kappa 0,930 [@Zhu2022]. Ce résultat suppose
exactement ce qui nous manque — 70 études contourées à la main.

### 5.4 La jointure clinique existe — colonne `CODES`

> **Corrigé le 20 août 2026.** Nous concluions ici à l'absence de clé de jointure. C'est
> faux : la **24ᵉ colonne** de `BaseCarotideAnonymisee.xlsx`, nommée `CODES`, contient le nom
> du dossier d'étude DICOM. Elle est renseignée pour 150 lignes sur 651.

Croisée avec `manifest.csv`, elle apparie **149 études sur 150**, une pour une. Deux
contrôles indépendants confirment l'appariement :

| Contrôle | Résultat | Attendu si l'appariement était aléatoire |
|---|---|---|
| Sexe DICOM vs colonne `femme/homme` | 137/149 (**91,9 %**) | ~50 % |
| Le scanner précède-t-il l'intervention (`DI`) ? | 148/149, médiane **17 jours** | ~50 %, sans structure |

Deux réserves subsistent, à faire trancher par l'encadrant : **12 lignes discordent sur le
sexe**, et un `CODE` ne correspond à aucun dossier livré.

**Ce que cela débloque et ce que cela ne débloque pas.** Les suites opératoires peuvent
désormais servir de variable cible pour les 149 études liées — c'est l'item central du sujet.
Mais la puissance statistique reste faible : **12 complications à J30, 7 neurologiques, 4
AIT/AVC** sur ces 149 cas. C'est le domaine de l'étude descriptive, pas de l'apprentissage
supervisé sur caractéristiques d'imagerie. Le versant clinique, lui, dispose de **87
événements à J30 sur 651 lignes**.

Enfin, le corpus est **quasi exclusivement pré-opératoire** : 148 des 149 scanners précèdent
l'intervention. L'item « catégorisation pré-op / post-op » du sujet n'a pas de données
post-opératoires à traiter.

**Ce que la jointure n'apporte pas.** Elle attache aussi deux colonnes de texte libre — 3
textes d'anomalie et 22 commentaires sur 149 études. Ils décrivent surtout l'après-opératoire
alors que les images sont pré-opératoires, et ne portent ni latéralité ni localisation : ce ne
sont **pas** des annotations d'image. En revanche, quelques-uns nomment une anomalie qui doit
être visible (« thrombose carotide primitive », « occlusion CE », « sténose radique ») : faute
de vérité terrain, ces cas fournissent le seul **contrôle de plausibilité nommé** disponible.

#### Ce que nous avions mesuré — et pourquoi c'était insuffisant

Nous avions testé l'appariement par déduction (`sexe identique` +
`0 ≤ DI − StudyDate ≤ fenêtre`) sur 150 études contre 651 lignes :

| Fenêtre | Candidat unique | Ambigu | Aucun |
|---|---|---|---|
| 7 jours | **22,0 %** | 63,3 % | 14,7 % |
| 14 jours | 9,3 % | 84,0 % | 6,7 % |
| 30 jours | 6,7 % | 91,3 % | 2,0 % |
| 60 jours | 0,7 % | 98,0 % | 1,3 % |

Élargir la fenêtre dégrade le résultat : la clé était absente **du raisonnement**, pas des
données. La mesure reste valable pour ce qu'elle établit — on ne reconstitue pas une jointure
par inférence — et `ml/tools/match_clinical.py` la conserve à ce titre.

> **La leçon que nous en tirons n'est pas statistique.** Nous avions listé les colonnes de
> l'Excel, et nous n'avons pas ouvert `CODES` — dernière des 24, renseignée pour 150 lignes
> sur 651. Avant de démontrer qu'une donnée manque, inspecter chaque colonne.

### 5.5 Un défaut de seeding : tous les patients étaient masculins

La colonne « femme/homme » est **numérique**, alors que `ExcelDataSeeder.ParseSex` ne
reconnaissait que `"F"` et renvoyait `"M"` par défaut. Les 365 patients seedés étaient donc
tous enregistrés comme masculins.

Corrigé en `0 = femme, 1 = homme`, lecture confirmée par **deux sources indépendantes** :

| Source | Hommes | Femmes |
|---|---|---|
| Excel, colonne G (651 lignes) | 463 — 71 % | 188 — 29 % |
| En-têtes DICOM `PatientSex` (150 études) | 105 — **70 %** | 45 — **30 %** |

Les deux ratios coïncident et correspondent à la prédominance masculine connue de la
chirurgie carotidienne. **Un re-seed est nécessaire** pour appliquer la correction aux
lignes déjà en base.

---

## 6. Outillage de préparation du corpus

Trois scripts dans `ml/tools/`, exécutés **sur l'hôte et non dans le conteneur**. C'est
délibéré : `/data/dataset` y est monté en lecture seule, le worker lit le corpus et ne le
fabrique pas. Préparer les données est une tâche humaine ponctuelle ; la faire sur l'hôte
évite d'affaiblir cette règle pour un besoin one-shot.

| Script | Rôle |
|---|---|
| `inventory.py` | inventorie les 150 études sans conserver quoi que ce soit décompressé → `manifest.csv` |
| `match_clinical.py` | mesure le taux d'unicité de la jointure clinique → `join_report.csv` |
| `extract_studies.py` | extrait un échantillon, en ne gardant que la série TSA |

134 des 135 études TSA ont depuis été extraites et passées à la chaîne de mesure — 122
en ressortent mesurées (§7). Elles sont visibles à
l'identique dans les deux conteneurs, sous
`/data/dataset/scan/<étude>/<série>/`. Le chemin descend **jusqu'au niveau série** : un
dossier contient exactement une série, sans ambiguïté pour `dicom_path`.

---

## 7. État actuel et suites

**Mesuré le 30 août 2026**, stack reconstruite depuis le dernier commit. Les chiffres de
cette section sont ceux d'une exécution, pas d'une lecture du code : la distinction a son
importance, comme le montre le premier point ci-dessous.

### Ce qui fonctionne de bout en bout

`ml/tools/integration_check.py` exerce les services entre eux une fois la stack debout —
une vingtaine de contrôles, code de retour non nul si l'un échoue. **12 passaient au matin du
30 août, 16 le soir même.** Le décompte n'a pas été relevé depuis : c'est la première chose à
refaire avant de conclure quoi que ce soit de cette section.

- Une série DICOM porte **le même chemin dans `api` et dans `ml`**. C'est le pari
  d'architecture central — un `dicom_path` écrit par l'API doit se résoudre à l'identique
  dans le worker — et il tient.
- Un `POST /analysis` sur une série du corpus aboutit à `Completed`, **et c'est le worker
  ML qui calcule**, pas un bouchon .NET. Le worker journalise l'appel reçu avec le chemin
  de la série.
- Le worker **refuse** un chemin inexistant (422) au lieu de rendre un résultat.
- Le repli finetuné → base est **annoncé** : `model_used` diffère de `model_requested`, et
  la raison figure dans `warnings`.
- Keycloak protège les routes : 401 sans jeton, 200 avec.

![Résultat d'une analyse : NASCET, ECST et gradation ; plus bas, `success_probability` et `complication_risk` sous leur badge « valeurs de démonstration »](images/ecran-resultat-analyse.png){width=100%}

### Deux défauts qui ont empêché ce résultat jusqu'au 30 août

Ils méritent d'être rapportés parce qu'ils illustrent la limite des contrôles statiques :
`dotnet build` passait, les 112 tests Python passaient, et le code se relisait bien.

| Défaut | Effet constaté | Correctif |
|---|---|---|
| `ExistsAsync` n'appelait que `File.Exists`, qui rend faux pour un **répertoire** | tout `POST /analysis` sur une série du corpus rendait **404** | `\|\| Directory.Exists(...)` |
| `AddScoped<IAnalysisEngine, MlWorkerAnalysisEngine>` **reconstruisait** le client typé sans son `BaseAddress` | **125 analyses en `failed`** — « An invalid request URI was provided » | résolution depuis le client typé |

Le branchement du worker était écrit, relu et fusionné depuis plusieurs jours. Il n'avait
jamais fonctionné. C'est la raison d'être du contrôle d'intégration.

### Ce qui a été fait depuis cet instantané

Le tableau de cette section annonçait dix chantiers ouverts le 30 août. **Sept sont
tombés**, et l'un d'eux commandait les autres.

**Le verrou principal est levé.** `ml/measurement/` importait `ml/tools/`, que le
`Dockerfile` ne copie pas : en conteneur, seul le bouchon était atteignable. Cinq modules —
lecture DICOM, bornage cervical, segmentation, cache d'empreinte, mesure des diamètres —
sont passés dans **`ml/imaging/`**, paquet copié par l'image au même titre que `domain/`,
`models/` et `measurement/`. Un garde-fou d'import fait désormais échouer `docker build` si
la chaîne en sort. **Les diamètres servis proviennent du DICOM** ; le bouchon subsiste en
repli, toujours annoncé dans `warnings`.

| Chantier | Où il en est |
|---|---|
| `warnings` remontés jusqu'à l'API | **fait**, sur cinq sauts : worker → `MlWorkerAnalysisEngine` → entité `Analysis` (deux migrations) → `AnalysisDto` → `WarningsPanel` |
| Routes `/dataset/series`, `/segment/status`, `/analysis/{id}/outputs` | **servies** par le backend, sous authentification. `fixture_server.py` n'est plus le seul serveur |
| Écriture des sorties par le worker | **faite** — `analysis_bundle.build` est appelé depuis la chaîne de mesure, `OUTPUT_ROOT` est injecté et n'est plus une constante morte |
| `/data/derived` | **monté en écriture** dans le service `ml` |
| Parallélisme des analyses | **borné** : file de 500, un seul lecteur, traitement séquentiel, délai de 15 min par analyse. Au démarrage, les analyses restées `Running` repassent `Pending` et sont réenfilées |
| Test bout en bout dans le navigateur | **exécuté**, et à plusieurs reprises — un clic, une propagation, un masque déposé et remesuré |
| Correction du masque à la bifurcation | **livrée** : MedSAM2 branché sur la visionneuse, propagation en z (dix-sept coupes pour un clic), masque corrigé remesuré côté worker |

S'y ajoute ce que le tableau du 30 août ne prévoyait pas : la pointe mémoire d'une analyse
est tombée de **7,64 à 1,02 Gio** en mesurant les deux côtés en une passe, et une vague de
durcissement du backend a apporté disjoncteur vers le worker, limitation de débit,
suppression logique, index et recherche trigramme, journalisation corrélée et un projet de
tests d'intégration sur conteneurs jetables.

### Ce qui reste

| Sujet | État |
|---|---|
| **Lumière ou paroi ?** | **le verrou du moment.** MedSAM2 semble segmenter la lumière du vaisseau là où TotalSegmentator inclut la paroi. Si c'est le cas, une mesure révisée n'est pas comparable à une mesure machine, et le NASCET est biaisé. Se tranche à l'œil, avec le médecin |
| Modèle de prédiction des complications | non commencé — seul des cinq items dans ce cas. `success_probability` et `complication_risk` restent en dur des deux côtés, sous un badge « valeurs de démonstration » |
| Annotations pour le finetuning | à produire — **aucune n'existe dans le corpus**, 138 008 en-têtes lus. La boucle de correction existe désormais ; c'est le temps du médecin qui manque |
| Re-seed après la correction du sexe | la lecture est corrigée dans le code depuis le 29 août, mais **rien ne force la reprise** des lignes déjà en base : le semeur s'arrête dès qu'un patient `CHU-` existe |
| Points d'exclusion dans la visionneuse | le contrat porte `positive: false` ; aucun geste de l'interface ne l'émet |
| `fixture_server.py` coupé | les routes existent ; reste à arrêter la fixture et à vérifier que les écrans tiennent |
| Purge de `/data/outputs` | une analyse par série et par variante s'accumule |
| Relais 404/422/501 replié en **503** | un `slice_count` hors bornes remonte au médecin en « service indisponible » |

![Reprise d'un masque dans la visionneuse : un clic dans la lumière, le masque de la coupe en retour](images/ecran-viewer-masque.png){width=100%}

### Ce qui a été achevé depuis la version précédente de cette section

- **Le corpus est mesuré.** `features.csv` couvre **134 des 135 études TSA** : 122 mesurées,
  11 en « recadrage refusé », 1 sans côté recevable. La section précédente annonçait
  15 séries.
- La jointure clinique est établie et vérifiée par deux signaux indépendants.
- Les notebooks sont versés **sorties vidées** : les 26 images qu'ils portaient sont des
  coupes de scanner de patients. **Onze d'entre elles ont ensuite été versées à part**, dans
  `docs/images/`, et c'est un choix assumé : ce sont les seules preuves visuelles des défauts
  que la documentation décrit. Elles sont recadrées sur le cou, sans en-tête ni identifiant.
  Le choix se renverse si le dépôt devient public.
- Les `.tex` ne sont pas versionnés — `docs/Makefile` les régénère. Le `.tex` qui traînait
  dans le dépôt avait 29 lignes de préambule de retard. Les PDF non plus, hors le rapport de
  projet, qui est un livrable.

### Défauts identifiés, non corrigés

Trois des cinq défauts de cette liste ont été corrigés depuis. `GET /patients/` porte ses
valeurs par défaut (`skip = 0`, `limit = 20`, bornés à 200). L'upload rend un **répertoire**
de série, accepté tel quel par `POST /analysis`. Et le champ `files` au pluriel était en fait
correct des deux côtés — l'endpoint lie une `IFormFileCollection` — la requête portant bien
son en-tête `Authorization`. Restent :

- Les avertissements **`NU1903`** au build : `System.IO.Packaging` via ClosedXML et
  `Microsoft.OpenApi` présentent des vulnérabilités de sévérité haute. Les versions n'ont pas
  bougé et aucune suppression n'est posée ; le décompte exact demande un `dotnet build`.
- Le sens `0 = femme, 1 = homme` retenu au *seeding* est une **inférence** — ordre de
  l'intitulé de la colonne et ratio observé de 71 % — et non une donnée documentée. À faire
  confirmer par le médecin en charge du projet.

---

## 8. Récapitulatif des décisions

| # | Décision | Raison principale |
|---|---|---|
| 1 | Orchestration Docker dans `infra/` | elle concerne toute la plateforme, pas le seul backend |
| 2 | Kong et Caddy retirés | passe-plat pur ; l'API gère déjà JWT et CORS |
| 3 | Pas de RabbitMQ | orthogonal à la portabilité ; `analyses` est déjà un stockage durable |
| 4 | Pas de MinIO/S3 | disque local suffisant ; report sûr grâce à `IFileStorageService` |
| 5 | `/data` monté à l'identique partout | un chemin stocké doit avoir le même sens des deux côtés |
| 6 | Deux variantes de modèle, pas trois | « comparer » est une action d'interface, pas un modèle |
| 7 | Repli finetuné → base explicite | un repli silencieux rendrait la comparaison trompeuse |
| 8 | Sélection des séries par `TSA` | seul l'angioscanner carotidien est pertinent |
| 9 | Jointure clinique par la colonne `CODES`, jamais par inférence | `CODES` apparie 149/150 études, vérifié par deux contrôles indépendants (§5.4). L'appariement déduit du sexe et des dates plafonne à 22 % d'unicité et attribuerait de mauvais antécédents |
| 10 | Outils de corpus sur l'hôte | ne pas affaiblir le montage lecture seule du worker |

Le détail de chaque décision, avec les conditions qui la feraient changer, est dans
[`decisions.md`](decisions.md).

---

## Références

::: {#refs}
:::

---

# Annexe A — Diagrammes de séquence

Les deux pages qui suivent sont en **paysage** : ces diagrammes sont trop denses pour une
page portrait. Les sources PlantUML sont versionnées dans
[`diagrammes/`](diagrammes/) et les images en sont dérivées ; le commentaire de chacune est
dans [`diagrammes-sequence.md`](diagrammes-sequence.md).

## A.1 Traitement d'une série DICOM dans le worker

Les quatre couches du worker — `app`, `usecases`, `measurement`, `domain` — et la chaîne
de mesure de `ml/tools`. Trois branches de refus y sont visibles : série absente, aucun
poumon vu lors du bornage cervical, et minimum de diamètre au plancher de résolution.

```{=latex}
\begin{landscape}
\thispagestyle{fancy}
```

![Traitement d'une série DICOM dans le worker ML](diagrammes/worker-serie-dicom.png){height=95%}

```{=latex}
\end{landscape}
```

## A.2 Frontend, backend, worker et Docker

> **Ce diagramme est daté.** Il a été tracé quand `DependencyInjection.cs` enregistrait
> encore `MockAnalysisEngine` : son bloc rouge montre cet état, et ses blocs verts la cible
> — l'adaptateur HTTP vers `http://ml:8000/analyze` et les deux routes `/outputs`. **La
> cible est atteinte** : l'adaptateur est branché, les routes sont servies sous
> authentification, et le conteneur `ml` calcule réellement les analyses. Le diagramme reste
> ici parce qu'il montre la structure des échanges, qui n'a pas changé ; seule la couleur
> des blocs est à lire au passé.

```{=latex}
\begin{landscape}
\thispagestyle{fancy}
```

![Flux entre frontend, backend et worker ML](diagrammes/flux-frontend-backend-worker.png){height=95%}

```{=latex}
\end{landscape}
```

---

## Régénérer les versions LaTeX et PDF

Ce fichier Markdown est la **source unique**. Le `.tex` et le `.pdf` en sont dérivés.

```bash
cd docs
pandoc rapport-technique.md -s --from=markdown --columns=60 --to=latex \
  --include-in-header=preambule-deepbridge.tex \
  --citeproc --bibliography=deepbridge.bib -M lang=fr \
  -V documentclass=article -V fontsize=11pt -V papersize=a4 -V lang=fr \
  -V title="\vspace{-1.5cm}\color{deepblue}\bfseries DeepBridge — Rapport technique" \
  -V author="Mesure de sténose carotidienne (NASCET) à partir d'angioscanners DICOM" \
  -V date="Dataset CHU Nice, export 2020–2021 (acquisitions 2010–2017) \\\\[0.3em] 8 septembre 2026" \
  --syntax-highlighting=tango -o rapport-technique.tex
xelatex rapport-technique.tex && xelatex rapport-technique.tex
```

Les blocs `` ```{=latex} `` de l'annexe A passent le `\begin{landscape}` tel quel à
LaTeX ; ils n'ont pas d'effet en lecture Markdown. Le paquet `pdflscape` est chargé par
`preambule-deepbridge.tex`, et **fait pivoter la page dans le PDF** plutôt que le seul
contenu.

Les captures d'écran encore absentes de `images/` ne bloquent pas la compilation :
`preambule-deepbridge.tex` intercepte `\includegraphics` et dessine à la place un cadre
portant le nom du fichier attendu. Déposer le PNG sous ce nom suffit à le remplacer, sans
toucher au Markdown.

Le quadruple antislash de `-V date` n'est pas une coquille : le shell en consomme la
moitié, et pandoc doit recevoir `\\\\[0.3em]`. Avec deux antislashs, LaTeX reçoit
`\\[0.3em]`, ce qui **ouvre le mode mathématique** — la date passe en italique math et
le « û » de « août » disparaît sans erreur.
