# Feuille de route et *definition of done*

**État au 28 août 2026.** Ce document répond à une seule question : *que reste-t-il à faire,
et comment saura-t-on que c'est fait ?*

Il est organisé selon les **cinq items du sujet** — pas selon les couches techniques — parce
que c'est au sujet qu'il faut rendre des comptes. Chaque item porte trois blocs : ce qui est
**fait** (avec la preuve), ce qui **reste**, et un **critère de fin vérifiable**. Un critère
qui ne peut pas être constaté par quelqu'un d'autre n'est pas un critère.

> Ce document ne crée aucun périmètre nouveau : il rassemble ce qui est déjà établi dans
> [`decisions.md`](decisions.md), [`flux-analyse.md`](flux-analyse.md) §6,
> [`plan-implementation-segmentation.md`](plan-implementation-segmentation.md) et les
> notebooks.

**Ce qui a changé depuis la révision du 20 août.** La mesure du corpus n'est plus le chemin
critique : elle est terminée (§ item 3). Le chemin critique est désormais le **branchement
applicatif**, et il bute sur un verrou de packaging qui n'était pas identifié — voir la
section « Le verrou du moment » ci-dessous. Côté interface, plusieurs lignes de l'item 5
sont tombées et sont retirées des tableaux.

---

## Deux faits qui bornent le projet

Ils sont mesurés, et ils **réduisent le périmètre du sujet**. Les ignorer conduirait à
promettre ce que les données ne permettent pas.

| Fait mesuré | Conséquence sur le sujet |
|---|---|
| **148 des 149 scanners précèdent l'intervention** (notebook 01 §4.4) | l'item « catégorisation pré-op / **post-op** » est **sans objet** : il n'y a pas d'examens post-opératoires à catégoriser |
| **12 complications à J30, 7 neurologiques, 4 AIT/AVC** parmi les études liées | l'étude morphologie ↔ complications est **descriptive**. Un modèle prédictif entraîné sur 12 événements serait du surapprentissage présenté comme un résultat |

---

## Le verrou du moment — la chaîne de mesure n'entre pas dans l'image du worker

Ce point commande les items 1 et 5 : tant qu'il n'est pas tranché, brancher le worker au
backend ne fait que remplacer un bouchon .NET par un bouchon Python.

`TotalSegmentatorMeasurer._chain()` (`ml/measurement/totalseg_adapter.py`) importe
`dicom_volume`, `neck_bounds` et `carotid_measure` — trois modules de `ml/tools/`. Or :

- le `Dockerfile` copie `domain/`, `models/`, `measurement/`, `usecases/` et `app/`,
  **pas `tools/`** ;
- `ml/requirements.txt` tient en trois paquets ; pydicom, scipy et TotalSegmentator y sont
  **en commentaire**.

Dans le conteneur, `available()` renvoie donc toujours faux, `resolve_measurer()` retombe
sur `StubMeasurer` et le worker sert `(2.1, 5.2, 6.1)` — en l'annonçant dans `warnings`,
donc sans mentir, mais sans jamais lire un DICOM. Ce n'est pas une lecture de code : c'est
ce que le service **répond**, sur la stack en marche, à un `POST /analyze` portant sur une
série réelle du corpus :

> *Mesure réelle indisponible (chaîne de mesure non importable (**carotid_measure absent**)
> : `ml/tools/` n'est pas dans l'image du worker). Repli sur le BOUCHON : les diamètres
> servis ne proviennent pas du DICOM.*

Le docstring de l'adaptateur pose lui-même la question comme « à trancher ».

**Deux issues, à choisir :** déplacer la chaîne de mesure dans un paquet copié par l'image,
ou publier `tools` comme dépendance installable. Les deux font grossir l'image ; c'est le
prix d'une mesure réelle en conteneur, et il faut le payer une fois.

**Conséquence d'infra à ne pas oublier :** l'adaptateur écrit son cache de masques sous
`derived_root="/data/derived"`, chemin que le service `ml` de `infra/docker-compose.yml`
**ne monte pas**. En l'état il atterrirait dans la couche du conteneur, ce qui contredit la
règle « `/data/outputs` est le seul emplacement écrivable ».

**Definition of done.**

- [ ] Dans le conteneur `ml`, `GET /health` rend `stub: false` et `resolve_measurer()`
      retient `totalsegmentator` — vérifiable avec `DEEPBRIDGE_MEASURER=totalsegmentator`,
      qui doit démarrer sans lever.
- [ ] `/data/derived` est monté en écriture pour le worker, ou la chaîne écrit son cache
      sous `/data/outputs`. Aucun écrit hors volume monté.

---

## Item 1 — Plateforme d'imageries médicales

**Fait.** Corpus inventorié (150 études, `manifest.csv`), extraction en flux, stockage à
chemins identiques dans tous les conteneurs, contrat de sortie d'analyse
(masques NIfTI + DICOM SEG, aperçus, profil, rapport, payload), fixtures servables
(`fixture_server.py`), authentification Keycloak. Le volume `ml_outputs` est déjà monté en
lecture seule dans le conteneur `api` : servir les sorties ne demande **aucun changement
d'infra**, seulement du code.

**Acquis depuis le 29 août, et vérifié en marche, pas en lecture.** `MlWorkerAnalysisEngine`
remplace `MockAnalysisEngine` ; une analyse lancée depuis l'API est réellement calculée par
le worker, qui journalise l'appel avec le chemin de la série. La colonne de raison d'échec
existe (`AddAnalysisErrorMessage`).

Il a fallu deux correctifs pour y arriver, et aucun des deux ne se voyait sans faire tourner
les services ensemble — `dotnet build` passait, les 112 tests Python passaient :

| Défaut | Effet | Correctif |
|---|---|---|
| `ExistsAsync` n'appelait que `File.Exists`, faux pour un **répertoire** | tout `POST /analysis` sur une série du corpus rendait **404** | `\|\| Directory.Exists(...)` |
| `AddScoped<IAnalysisEngine, MlWorkerAnalysisEngine>` **reconstruisait** le client typé, sans son `BaseAddress` | **125 analyses en `failed`**, « An invalid request URI was provided » | résolution depuis le client typé |

**Reste.**

| Tâche | Où | Note |
|---|---|---|
| Remonter `warnings` jusqu'à la réponse de l'API — le worker les produit, le backend ne les transmet pas | `AnalysisEngineResult.cs`, entité `Analysis`, `AnalysisDto.cs` + **migration EF** | sans eux, un repli sur le bouchon est **invisible à l'écran**. Le frontend les type déjà en optionnel |
| Upload rangé `patient/étude/série` — l'upload produit un **fichier** `{patientId}/{guid}_{nom}`, là où une analyse porte sur un **répertoire** de série | `LocalFileStorageService.cs` | le chemin rendu par l'upload n'est pas utilisable tel quel |
| Écrire réellement les sorties : `analysis_bundle.build` n'est **jamais appelé** depuis `/analyze`, et `OUTPUT_ROOT` est une constante morte | `ml/app/main.py` | le lot de sorties existe et est complet, il n'est pas branché |
| Routes `GET /analysis/{id}/outputs[/{fichier}]` — auth, liste blanche, compression | `AnalysisEndpoints.cs` | |
| `GET /dataset/series` et `/dataset/series/{id}/files` (remplacent `DICOM_SERIES` en dur) | API + `analysis/page.tsx:244` | servies aujourd'hui par `fixture_server.py` seul |
| `GET /segment/status` — relais vers le worker | API | idem |
| Borner le parallélisme : `_ = ProcessAsync(...)` est un *fire-and-forget* sans limite | `AnalysisProcessorService.cs:23` | |
| File d'attente en mémoire : les jobs sont perdus au redémarrage et les analyses restent en `Running` pour toujours | idem | reprise au démarrage, ou statut `Pending` requalifié |
| Purge de `/data/outputs` | infra | |
| `GET /patients/` sans paramètres rend **400** : `skip` et `limit` sont des `int` non-nullables **sans valeur par défaut**, donc la requête est rejetée avant d'entrer dans la route — où `if (limit <= 0) limit = 20;` est du code mort | `PatientEndpoints.cs:16-18` | le frontend passe toujours les deux, ce qui masque le défaut. Correctif : `int skip = 0, int limit = 20` |

**Definition of done.**

- [ ] Un `POST /analysis` sur une série du corpus aboutit à `Completed` avec des mesures
      **issues du DICOM**. La moitié est acquise : `MockAnalysisEngine` n'est plus
      référencé et l'analyse atteint `Completed` en passant par le worker ; les diamètres
      restent ceux du bouchon tant que `ml/tools/` n'est pas dans l'image.
- [ ] La réponse `GET /analysis/{id}` porte `warnings`, `model_requested` et `model_used`.
      Une analyse repliée sur le bouchon le **dit** jusqu'à l'écran.
- [ ] Une analyse échouée porte sa **raison** en base et à l'écran, pas seulement
      `Failed`.
- [ ] `GET /analysis/{id}/outputs` renvoie la liste, et `…/carotid_seg.dcm` se télécharge
      **compressé** (34 Mo → ~0,08 Mo), sous authentification, avec un nom hors liste blanche
      refusé.
- [ ] Un upload de série complète produit **un dossier par série**, et le chemin rendu est
      accepté tel quel par `POST /analysis`.
- [ ] Le frontend obtient sa liste de séries de l'API : `DICOM_SERIES` n'est plus qu'un
      repli, ou disparaît.
- [ ] Deux analyses lancées simultanément ne se chevauchent pas côté worker.
- [ ] Un redémarrage de l'API en cours d'analyse ne laisse aucune analyse bloquée en
      `Running`.
- [ ] **`python3 ml/tools/integration_check.py` passe ses 19 contrôles.** C'est la forme
      exécutable des critères ci-dessus : quand il rend 0, l'item 1 est fait.
      **12/19 au 29 août 2026**, après les deux correctifs ci-dessus.

---

## Item 2 — Catégorisation des images (pré-op / post-op)

**Statut : étiquetable, mais non apprenable.** La distinction se fait maintenant — la
jointure `CODES` fournit la date d'intervention, donc chaque étude reçoit son étiquette.
C'est **entraîner un classifieur** qui reste impossible, faute de positifs :

| Catégorie | Effectif |
|---|---|
| Pré-opératoire (scanner avant `DI`) | **148 / 149** |
| Post-opératoire par les dates | **1** — scanner du 23/02/2017 pour une intervention du 25/05/2013, soit 1 370 jours après |
| Anatomie post-chirurgicale attendue (réintervention, resténose après endartériectomie) | **4** — « Restenose post TEA », « Endart CE - resténose à 8 ans », « endart CE », reprise pour hématome |

Même en réunissant les deux dernières lignes, **5 cas contre 144** : aucun modèle ne
s'entraîne ni ne s'évalue là-dessus. L'item se livre donc comme une **caractérisation
descriptive et chiffrée du corpus**, pas comme un modèle — et c'est un résultat, pas un
renoncement.

**Reste.**

| Tâche | Coût |
|---|---|
| Écrire dans le rapport qu'aucun classifieur n'est entraîné, et pourquoi | une section |
| Confirmation de l'encadrant | question posée, en attente |

**Definition of done.**

- [x] Chaque étude liée porte une étiquette pré/post dérivée de `DI − StudyDate`
      (notebook 01 §4.4).
- [x] Les exceptions sont **nommées** : l'étude post-opératoire et les 4 cas d'anatomie
      post-chirurgicale figurent dans le rapport avec leur commentaire clinique.
- [ ] Le rapport dit explicitement qu'**aucun classifieur n'est entraîné**, et pourquoi
      (1 à 5 positifs). Annoncer une précision sur un tel effectif serait trompeur.
- [ ] L'encadrant confirme, **ou** le CHU livre des examens post-opératoires — seul cas où
      l'item se rouvre comme tâche d'apprentissage.

---

## Item 3 — Corrélations entre complications et critères morphologiques

C'est l'item central, débloqué le 20 août 2026 par la découverte de la colonne `CODES`.

**Fait.** Jointure établie et vérifiée par deux signaux indépendants (149/150 études).
Chaîne de mesure produisant NASCET, ECST, diamètres et **recevabilité** par côté.
`ml/tools/feature_table.py` joint les deux mondes en une table reprenable.

**Le calcul est terminé** — c'est le changement principal depuis le 20 août. Les
~12 h d'extraction et de mesure annoncées sont derrière nous. Mais le compte exact demande
de distinguer **deux univers**, et le tableau du 20 août les confondait :

| Univers | Effectif mesuré | Source |
|---|---|---|
| études du corpus | 150 | `manifest.csv` |
| études portant une **série TSA** (donc mesurables) | **135** | `manifest.csv`, colonne `is_tsa` |
| études **liées** à une ligne clinique | **148** | `join_report.csv`, `meilleur_numero` renseigné |
| liées **et** mesurables | **133** | intersection des deux |

Sur ces 133, `features.csv` en contient **132** — plus 2 études mesurées **sans** ligne
clinique. Répartition des 134 lignes du fichier :

| Statut | Études |
|---|---|
| `ok` — mesurée | **122**, dont **111** avec les deux côtés recevables et 11 avec un seul |
| `recadrage refusé` — `find_neck` a refusé plutôt que de recadrer au hasard | 11 |
| `aucun côté recevable` | 1 |

Ces 12 études sans mesure ne sont pas écartées en silence : elles figurent dans le fichier
avec leur `statut` et leurs `avertissements`. **Deux trous le sont encore**, et c'est le
travail qui reste :

- **15 études liées n'ont aucune série TSA.** Elles ne peuvent pas être mesurées, et
  aujourd'hui elles n'ont **aucune ligne** dans `features.csv` — donc une exclusion
  silencieuse, exactement ce que le critère interdit. Elles doivent y entrer avec un
  `statut` du type « pas de série TSA ».
- **1 étude liée et mesurable n'est pas encore mesurée** :
  `SF103E8_…20210125173026269_CT`.

> **Écart à trancher.** Ce document annonçait « 149/150 études liées » ; le décompte de
> `join_report.csv` sur `meilleur_numero` en donne **148**. Il faut savoir laquelle des deux
> définitions fait foi avant d'écrire un effectif dans le rapport.

**Reste.**

| Tâche | Coût |
|---|---|
| Mesurer l'étude liée et mesurable qui manque (`SF103E8_…20210125173026269_CT`) | ~6 min |
| Porter dans `features.csv` les **15 études liées sans série TSA**, avec un `statut` explicite | 1 passe de `feature_table.py` |
| Trancher l'écart 148 / 149 sur le nombre d'études liées | lecture de `join_report.csv` |
| Décider du sort des **2 études mesurées sans ligne clinique** — les garder hors analyse ou les rattacher | à joindre à la question posée à l'encadrant |
| Trancher les deux anomalies de jointure : 12 lignes discordantes sur le sexe, 1 `CODE` orphelin | question à l'encadrant — **bloquant, et seul bloquant externe** |
| Étude descriptive : NASCET vs complications, effectifs affichés | 1 notebook — les colonnes `cplc_j30`, `ait_avc`, `cplc_neuro` sont déjà jointes aux mesures dans `features.csv` |
| Contrôle de plausibilité sur les commentaires cliniques nommant une anomalie | 1 section du même notebook |

**Definition of done.**

- [ ] `features.csv` couvre les **148 études liées**, chaque ligne portant soit une mesure,
      soit un `statut` disant pourquoi il n'y en a pas. Aucune ligne écartée en silence.
      **132 aujourd'hui** : il manque les 15 études sans série TSA et 1 étude mesurable non
      mesurée.
- [ ] La proportion d'études **non mesurables** est publiée avec sa cause — et les deux
      causes sont distinguées, parce qu'elles ne disent pas la même chose : **12** échecs de
      la chaîne de mesure (recadrage refusé, masque interrompu) et **15** absences de série
      TSA, qui ne sont pas un échec de la méthode mais une limite du corpus.
- [ ] La comparaison NASCET / complications affiche **le nombre d'événements** à côté de
      chaque chiffre, et le mot « descriptive » figure dans la conclusion.
- [ ] Les anomalies de jointure sont tranchées par l'encadrant, ou les lignes concernées
      sont exclues et le nombre d'exclusions est écrit — dossier à deux `StudyInstanceUID`,
      deux `PatientID` présents dans deux dossiers, étude sans ligne clinique, 12 sexes
      discordants (`data/metadata_dicom.xlsx`, feuille `anomalies`).
- [ ] **Contrôle de plausibilité nommé** : sur les études dont le commentaire clinique nomme
      une anomalie visible (« thrombose carotide primitive », « occlusion CE », « sténose
      radique »), le profil de diamètre mesuré est confronté au texte et le résultat est
      écrit — concordant ou non. C'est la seule confrontation possible entre la mesure et une
      observation indépendante, faute de masque de référence.

---

## Item 4 — Modèle de prédiction des complications

**C'est le titre du sujet, et il n'est pas commencé.** Les valeurs sont écrites en dur aux
**deux** extrémités de la chaîne : `success_probability=0.84` et `complication_risk=0.05`
dans `ml/app/main.py`, et leurs équivalents dans `MockAnalysisEngine.cs`. Remplacer l'un
sans l'autre ne changerait rien à l'écran.

**Reste.**

| Étape | Données | Faisable ? |
|---|---|---|
| Modèle **clinique** (âge, sexe, symptomatique, technique, shunt → complication J30) | 651 lignes, **87 événements** | **oui, maintenant** — et sans dépendre d'aucun calcul long ni du branchement du worker |
| Modèle **clinique + morphologie** | 149 études, 12 événements | non — sous-dimensionné |

**Definition of done.**

- [ ] Un modèle clinique est entraîné et évalué en **validation croisée**, avec une ligne de
      base explicite (prévalence) qu'il doit battre.
- [ ] Les métriques sont adaptées au déséquilibre (13 % d'événements) : AUC et rappel, pas
      l'exactitude — un modèle qui prédit toujours « pas de complication » atteint 87 %.
- [ ] Les valeurs en dur ont disparu **des deux côtés** — worker et `MockAnalysisEngine` :
      soit le modèle les remplit, soit les champs sont **nuls** et l'interface le dit.
- [ ] Le rapport indique que le modèle est **clinique**, sans caractéristique d'imagerie, et
      pourquoi.

---

## Item 5 — Assistance au diagnostic médical

**Fait.** Mesure NASCET/ECST en millimètres, aperçus montrant les trois diamètres à
l'endroit où ils sont pris, rapport autonome, **refus motivé** quand la mesure n'est pas
recevable. Et, depuis le 20 août, côté interface :

- l'état vide d'une carotide `null` — la carte affiche le refus au lieu de disparaître ;
- `WarningsPanel` — les réserves sont visibles en tête de résultat ;
- `ArtifactsPanel` — aperçus, rapport et autres sorties ;
- les étapes de progression sont pilotées par le statut, pas par un chronomètre ;
- la visionneuse cornerstone3d est **écrite** — `DicomViewer.tsx`, `SegmentationPanel.tsx`
  (chargement explicite du DICOM SEG, couleurs imposées au rendu), `WorkflowPanel.tsx`.

**Reste.**

| Tâche | Où | Note |
|---|---|---|
| Faire tourner la visionneuse contre l'API et non contre `fixture_server.py` | dépend des routes `outputs`, `dataset/series` et `segment/status` (item 1) | le code frontend est là, il lui manque un serveur |
| Formulaire d'avis du médecin par côté (`flux-analyse.md` §5.1) | API + frontend | **rien n'existe** — ni route, ni entité, ni écran |

**Definition of done.**

- [x] Sur une analyse dont un côté est non recevable, l'écran affiche **explicitement** le
      refus et sa raison. Vérifiable avec la fixture `a1b2c3d4-…`.
- [x] Les avertissements sont visibles **sans dérouler la page**.
- [x] Les trois aperçus et le rapport sont accessibles depuis l'écran d'analyse.
- [ ] Les mêmes écrans fonctionnent contre le backend .NET, `fixture_server.py` arrêté.
- [x] Aucun indicateur de remplissage n'est présenté comme un pronostic sans mention —
      la carte « Indicateurs pronostiques » porte un badge **valeurs de démonstration**.
- [ ] Le médecin peut consigner un avis par côté, et cet avis est relu au chargement.

---

## Transverse — ce qui vaut pour tout le projet

**État de la vérification automatique**, au 28 août 2026 :

| Contrôle | Portée | Résultat |
|---|---|---|
| `pytest ml/tests -q` | le code ML, sans réseau ni disque | **112 passent** |
| `ruff check ml` | style Python | propre |
| `dotnet build` | compilation .NET | **0 erreur**, 11 avertissements |
| `python3 ml/tools/integration_check.py` | **les services entre eux**, stack en marche | **12/19** |

Les trois premiers ne voient pas ce que voit le quatrième : un chemin monté au mauvais
endroit, une route absente ou un adaptateur jamais branché passent tous les tests
unitaires du monde. Ce que le contrôle d'intégration établit, mesuré le 29 août 2026 :

| Vérifié | Constaté |
|---|---|
| **les chemins `/data` sont bien identiques** dans `api` et `ml` | le pari d'architecture central tient |
| le worker **refuse** un chemin inexistant (422) et **annonce** son repli de modèle | conforme |
| l'API **appelle bien le worker** | acquis le 29 août après deux correctifs ; le worker journalise l'`analysis_id` reçu avec le chemin de la série |
| les diamètres **ne viennent pas du DICOM** | le worker le dit dans ses `warnings` — il ne laisse pas croire à une mesure |
| l'API **ne transmet pas** ces `warnings` | le repli sur le bouchon est donc invisible à l'écran : c'est le prochain maillon |
| `/dataset/series`, `/segment/status`, `/analysis/{id}/outputs` | **404** — le DNS `ml` résout pourtant depuis `api`, il ne manque que du code |

**Reste.**

| Tâche | Note |
|---|---|
| 3 paquets NuGet en vulnérabilité haute : `System.IO.Packaging` 6.0.0, `Microsoft.OpenApi` 2.0.0 | `NU1903` au build |
| `CS8625` dans `PatientEndpoints.cs:93` | littéral `null` sur un type non-nullable |
| **Reconstruire les images avant de conclure quoi que ce soit** | un conteneur qui date d'avant le dernier commit fait mesurer autre chose que le dépôt. Les deux défauts du 29 août sont restés invisibles tant que l'image de l'API datait du 24 |
| `GET /patients/` sans paramètres rend **400** : `skip` et `limit` sont des `int` non-nullables sans valeur par défaut | le corps de la route prévoit pourtant un défaut, devenu du code mort. Le frontend passe toujours les deux, ce qui masque le défaut |

**Definition of done.**

- [ ] Aucune affirmation non mesurée dans les documents : chaque chiffre renvoie à un
      notebook ou à un script qui le reproduit.
- [x] Les notebooks sont committés **sorties vidées** (`nbconvert --clear-output`).
- [x] Aucune donnée patient dans le dépôt — ni image, ni masque, ni PDF de rapport. Les
      26 images des notebooks ont été retirées avant versement, et les PDF qui embarquent
      des figures de notebooks ne sont plus versionnés du tout (`docs/Makefile` les
      régénère).
- [ ] Le build .NET ne signale plus de vulnérabilité de sévérité haute.
- [ ] Les conteneurs en service sont construits depuis le dernier commit — un contrôle
      d'intégration exécuté contre une image périmée ne prouve rien.
- [ ] Les limites sont écrites dans le rapport final : pas d'annotation de référence, donc
      pas de Dice ; pas de NASCET de radiologue, donc pas de validation clinique ; puissance
      statistique faible sur le versant imagerie.

---

## Ordre recommandé

Commencer par `docker compose -f infra/docker-compose.yml --profile ml up -d --build`,
puis `python3 ml/tools/integration_check.py` : il donne l'état de départ, et il sert de
mesure d'avancement à chacune des étapes ci-dessous.

Les quatre premières étapes forment une **chaîne** : aucune ne se démontre sans la
précédente.

1. **Trancher le packaging du worker** — sinon tout ce qui suit branche un bouchon.
2. **Ranger l'upload en répertoire de série** — sans quoi aucun `POST /analysis` sur un
   fichier chargé ne peut aboutir.
3. **Élargir le contrat .NET** (`warnings`, `model_used`, raison d'échec) **puis**
   `HttpAnalysisEngine`.
4. **Écrire les sorties dans le worker, puis servir les routes `outputs`, `dataset/series`
   et `segment/status`** — c'est ce qui rend utilisable la visionneuse déjà écrite.
5. **Modèle clinique** (item 4) — c'est le titre du sujet, il ne dépend d'aucune des étapes
   ci-dessus et peut avancer en parallèle.
6. **Étude descriptive morphologie ↔ complications** (item 3), le corpus étant mesuré.
7. Vider les sorties des notebooks — à faire **avant** le prochain commit, pas à la fin.
8. Borner la file, purger les sorties, avis du médecin — dans cet ordre, et seulement si le
   temps le permet.
