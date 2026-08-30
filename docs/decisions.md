# Décisions d'architecture

## 1. Pas de passerelle (Kong, Caddy) — retirées

**Décision.** Le frontend appelle directement l'API .NET sur le port 8000.

**Pourquoi.** `kong.yml` était du passe-plat pur : 3 routes vers un seul upstream, aucun
plugin, aucune authentification appliquée, `strip_path: false`. L'API valide elle-même les
JWT Keycloak (JWKS, `Program.cs`) et gère son propre CORS. Caddy ne faisait que terminer
le TLS pour `localhost` avec un certificat auto-signé. Deux sauts réseau et deux fichiers
de configuration pour zéro fonction.

**Conséquence.** L'API est publiée sur le port 8000 — celui qu'utilisait Kong — donc le
frontend n'a eu aucune modification à subir (`NEXT_PUBLIC_API_URL` garde sa valeur par
défaut `http://localhost:8000`).

**Quand revenir dessus.** Une passerelle se justifie le jour où il y a plusieurs services
à exposer derrière une seule URL publique, du rate limiting, ou une terminaison TLS avec
un vrai domaine. Pas avant.

---

## 2. Pas de broker de messages (RabbitMQ)

**Décision.** La file d'attente reste en mémoire dans l'API, derrière le port
`IAnalysisQueue`.

**Pourquoi.** L'état des jobs vit déjà dans la table `analyses`
(`pending / running / completed / failed`). Un broker ne transporterait que le
déclencheur — un GUID. Il ne remplace pas la base et ne protège pas d'un changement de
base de données : les deux sujets sont orthogonaux.

**Limite assumée.** La file est un `ConcurrentQueue` en mémoire : les jobs sont perdus au
redémarrage, aucune ligne `pending` n'est rejouée, les lignes `running` orphelines après un
crash ne sont jamais réinitialisées, et il n'y a pas de limite de concurrence.

**Quand revenir dessus.** Le jour où il faut plusieurs workers, des reprises automatiques,
ou une file qui survit au redémarrage. Grâce au port `IAnalysisQueue`, un publisher
RabbitMQ est un changement d'une ligne dans `DependencyInjection.cs` — la couche API n'est
pas touchée.

**À faire avant, moins cher :** une reprise au démarrage (`running` → `pending`, puis
rejouer les `pending`) règle la majeure partie du problème sans nouveau service.

---

## 3. Pas de stockage objet (MinIO, S3)

**Décision.** Les DICOM sont écrits sur disque via `LocalFileStorageService`, dans un
volume Docker `dicom_uploads` partagé entre l'API et le futur worker ML.

**Pourquoi.** Cible de déploiement actuelle : local uniquement. Le disque local gagne dès
que l'hôte fournit un disque persistant — machines de l'équipe, VPS, serveur on-premise.
Le stockage objet ajouterait un service et un SDK pour rien.

**Le cas qui inverserait la décision.** Un hébergement PaaS (Azure App Service, Render,
Railway, Fly) : le système de fichiers y est éphémère, donc les DICOM disparaissent au
redémarrage, au redéploiement et à la mise à l'échelle. La panne est silencieuse en
développement.

**Si le stockage objet devient nécessaire :** utiliser un service managé compatible S3, pas
MinIO. MinIO existe surtout pour reproduire S3 en développement local — un problème que
Docker résout déjà. L'héberger hors Docker revient à installer, patcher et sauvegarder un
démon de plus.

**Contrainte à vérifier avant tout stockage cloud.** Des DICOM identifiants issus d'un jeu
de données de CHU relèvent potentiellement de l'hébergement de données de santé (HDS) en
France, ce qui peut rendre l'on-premise obligatoire et un bucket cloud générique
juridiquement inadapté. À confirmer avec l'encadrant.

**Ce qui rend le report sûr.** `IFileStorageService` renvoie une **référence de stockage
opaque** (`storageRef`), pas un chemin. Aujourd'hui c'est un chemin disque, demain ce
pourrait être une clé d'objet : seul l'adaptateur l'interprète. Le basculement est une
classe et une ligne de DI.

### Réexaminé le 30 août 2026 — la cible devient un serveur

Le contexte a changé : le déploiement visé n'est plus la machine de développement mais un
**serveur**, la machine locale ne servant plus qu'à essayer quelques cas. **La décision ne
change pas**, et le critère écrit plus haut dit pourquoi.

**MinIO et HDS ne sont pas deux options du même axe**, et les confondre fait choisir dans le
mauvais ordre :

| | Ce que c'est |
|---|---|
| **MinIO** | une **technologie** — un logiciel de stockage objet compatible S3, à installer et à exploiter |
| **HDS** | une **certification de l'hébergeur**, au sens du Code de la santé publique. Elle porte sur *qui héberge et sous quel contrat*, pas sur le moteur de stockage |

On peut faire tourner MinIO **sur** un hébergeur HDS, comme on peut y faire tourner un
système de fichiers. Ce sont deux décisions indépendantes, et la seconde commande la
première.

**L'axe juridique domine, et il n'est pas tranché.** §10 a établi que le corpus **n'est pas
entièrement anonymisé** — nom, date de naissance et établissement gravés dans les pixels — et
pseudonymisé n'est pas anonymisé. Si des données identifiantes sont hébergées pour le compte
d'un établissement français, la certification HDS est une contrainte sur l'hébergeur, quel
que soit le moteur. Aucun choix technique ne la contourne, et elle détermine **sur quel
serveur** on déploie. C'est la seule question de ce dossier qui ait un **délai d'obtention** :
à poser à l'encadrant avant de retenir une cible.

**L'axe technique : le système de fichiers gagne ici.** Le critère de cette décision — le
stockage objet gagne quand le système de fichiers est éphémère — répond directement pour un
serveur à disque persistant. Ajouter MinIO serait un démon de plus à installer, patcher,
sauvegarder et superviser, pour aucun gain présent. Et si le stockage objet devenait
nécessaire, la réponse reste celle écrite plus haut : un **service managé compatible S3**,
pas MinIO.

**Ce qui inverserait la décision, réévalué pour un serveur :**

- le système de fichiers de la cible est **éphémère** — conteneurs sans volume persistant, PaaS ;
- **plusieurs nœuds** doivent lire les mêmes artefacts ;
- il faut servir les téléchargements volumineux **sans passer par l'API** — URL pré-signées ;
- l'hébergeur HDS retenu propose **S3 mais pas de disque persistant**. Cas réel : la réponse
  est alors *son* S3, et toujours pas MinIO.

**Second pilier de réversibilité.** §12 pose que *le chemin est dérivé, jamais interprété* :
c'est la même règle que la référence opaque ci-dessus, appliquée aux sorties d'analyse.
Ensemble, elles font du basculement vers S3 un adaptateur et une ligne de DI — à condition
que personne n'écrive jamais un chemin en dur, ce qui est exactement ce que ces deux règles
interdisent.

**Un levier qui reste valable sur un serveur.** Le coût de stockage n'est pas dans le choix
du moteur mais dans la taille de l'artefact : sur un lot d'analyse mesuré, `carotid_seg.dcm`
pèse **34,3 Mo sur 36,4**, soit 94 %, et se compresse au facteur **451**. Stocké compressé au
repos, 365 analyses passent de **13,3 Go à 0,72 Go**. La route qui les sert gzippe déjà à la
volée : le fichier stocké compressé la rend simple passe-plat.

---

## 4. Portabilité de la base de données

**Constat.** Le projet est déjà portable, sans infrastructure supplémentaire :
`DeepBridge.Domain` n'a aucun paquet NuGet, `DeepBridge.Application` ne dépend que de
FluentValidation, et EF Core / Npgsql n'apparaissent que dans `DeepBridge.Infrastructure`.

Aucun type exotique PostgreSQL n'est utilisé : `risk_factors` est un `text` via conversion,
pas un `text[]`. Les artefacts spécifiques (`uuid`, `timestamp with time zone`,
`NpgsqlModelBuilderExtensions`) sont tous dans des fichiers de migration générés.

**Changer de base revient donc à :** remplacer le paquet du provider, remplacer
`UseNpgsql(...)` dans `DependencyInjection.cs`, régénérer les migrations.

La protection vient de l'architecture hexagonale (ports/adaptateurs), pas de l'ajout de
composants d'infrastructure.

---

## 5. Un espace de données commun, aux mêmes chemins dans tous les conteneurs

**Décision.** Les données partagées par l'API et le worker ML sont montées sous `/data`,
**aux mêmes points de montage dans les deux conteneurs**.

| Chemin conteneur | Support | `api` | `ml` | Propriétaire |
|---|---|---|---|---|
| `/data/dataset` | bind hôte | lecture | lecture | — (corpus en entrée) |
| `/data/uploads` | volume `dicom_uploads` | **écriture** | lecture | api |
| `/data/outputs` | **bind hôte** | lecture | **écriture** | ml |
| `/data/derived` | bind hôte | — | lecture | outillage de l'hôte |
| `/data/models` | bind hôte | — | lecture | service d'approvisionnement |

Trois lignes ont changé le 30 août 2026, chacune pour une raison écrite ailleurs dans ce
document :

- **`/data/outputs` passe du volume nommé au bind hôte** (§12). Un volume nommé disparaît
  avec `docker compose down -v`, et une analyse qu'on doit pouvoir reprendre ne peut pas
  dépendre de ça. Son arborescence devient `<patient_id>/analyses/<analysis_id>/`.
- **`/data/derived` apparaît** : le cache de masques, jusque-là écrit par l'outillage de
  l'hôte et invisible du worker. Monté en **lecture seule** tant que le pas d'échantillonnage
  du recadrage vit à deux endroits — en écriture, une empreinte divergente le ferait purger.
- **`/data/models` change de propriétaire** : les poids de TotalSegmentator y sont déposés
  par un service d'approvisionnement distinct (§11), pas par le worker, qui reste lecteur.

La racine hôte est configurable par `DEEPBRIDGE_DATA_ROOT` (défaut : `data/` à la racine du
dépôt, jamais versionné). Elle est volontairement **hors de `backend/`** : ce dossier
appartient autant au ML qu'au backend.

**Pourquoi.** `analyses.dicom_path` est une chaîne produite par l'API et consommée par le
worker ML. Auparavant l'API montait le corpus sur `/app/data` et le worker ne le montait
pas du tout : le chemin stocké était donc ininterprétable côté ML, et toute analyse réelle
aurait échoué en « fichier introuvable » dès le branchement de l'adaptateur HTTP.

**Règle à ne pas casser :** *un chemin stocké doit se résoudre à l'identique dans tout
conteneur qui le manipule.* Ajouter un service qui lit `dicom_path` implique de lui donner
les mêmes montages.

**L'asymétrie lecture/écriture encode la propriété** : un seul service écrit à un endroit
donné. Elle est vérifiable en une commande (`touch` dans un montage `ro` échoue).

**Alternative écartée :** stocker une référence *relative* que chaque service résoudrait
contre sa propre racine. Plus robuste en théorie, mais impose de réécrire
`LocalFileStorageService`, la colonne `dicom_path` et les 365 lignes existantes — coût sans
bénéfice tant que tous les services tournent sous Compose.

---

## 6. Partage du dataset CHU Nice

**Décision.** Nous partageons le corpus entre nous pour le finetuning et les tests de
TotalSegmentator. Jamais via le dépôt git.

> **Corrigé le 29 août 2026.** Nous écrivions ici qu'« environ la moitié de l'archive est
> redondante », et nous en tirions un conseil : repackager **sans les `.cab`**. C'est
> l'inverse. Les `.cab` sont la **seule** copie de 141 études sur 150 : en suivant notre
> propre conseil, nous aurions détruit le corpus. Nous avons vérifié avant de le faire —
> la mesure est au [notebook 01](../ml/notebooks/01-exploration-corpus.ipynb) §1, reprise
> au [rapport technique](rapport-technique.md) §5.1.

- **Volume : 37,5 Go de zip à transférer.** Nous annoncions « ~35 Go » : c'est le total des
  `.cab` (35,1 Go), pas la taille de l'archive. Décompressé en entier, le corpus pèse
  **≈ 73 Go** (ratio `.dcm`/`.cab` que nous avons mesuré à 2,09) — d'où notre extraction en
  flux, une étude à la fois. Support recommandé : stockage fourni par l'université ou disque
  physique. Voir la section 3 pour le stockage cloud.
- **Le zip est notre seule copie complète du corpus.** 150 études, **toutes** en `.cab` ;
  seules **9** sont aussi livrées décompressées (10 089 `.dcm`, 5,3 Go bruts). Supprimer les
  `.cab` détruirait **141 études sur 150**. Ce qu'un repackaging nous ferait réellement
  gagner, ce sont ces 9 arborescences `.dcm` : **2,46 Go compressés, soit 6,5 % du
  transfert** — pas la moitié.
- **Nous ne rediffusons pas l'archive en l'état — voir la section 10.** Des captures d'écran
  de station portent du texte patient **gravé dans les pixels**, que l'anonymisation des
  en-têtes n'a pas touché.
- **La clé de jointure ne vient pas du corpus d'images, mais de l'Excel** — colonne `CODES`,
  149 études sur 150 (§7). Côté DICOM, nous n'avons trouvé **aucune clé de secours** :
  l'anonymisation a vidé `AccessionNumber`, `StudyID`, `PatientBirthDate`,
  `IssuerOfPatientID` (0 % de remplissage), et les identifiants qui restent ne sont pas des
  clés d'étude — `StudyInstanceUID`, `SeriesInstanceUID` et `PatientName` **varient à
  l'intérieur d'une même étude** (`metadata_dicom.xlsx`, feuille `cles_candidates`,
  195 séries).
- **Nous utilisons bien des jointures par identifiant de série, mais elles ne font pas le
  même travail.** Elles apparient une image à elle-même, jamais une image à une ligne
  clinique :

  | Jointure | Identifiant | Ce qu'elle nous donne |
  |---|---|---|
  | dossier ↔ dossier | `StudyInstanceUID` + `SeriesInstanceUID` | les **2 acquisitions livrées en double** sous deux noms de dossier (§7.5) |
  | masque ↔ image | `SeriesInstanceUID`, puis `SOPInstanceUID` par coupe | rattacher un **DICOM SEG** à sa série source et empiler les coupes dans l'ordre, côté visionneuse |
  | manifeste ↔ disque | `study_folder` + `series_uid` | localiser la série extraite sous `/data/dataset/scan/` |

  **Le piège de nommage sur lequel nous sommes tombés :** la colonne `series_uid` de notre
  `manifest.csv` est le **nom du dossier** de série, et **non** le `SeriesInstanceUID` de
  l'en-tête — les deux ont des racines d'UID différentes (`1.2.840.113619…` contre
  `2.16.840.1.113669…`). Un SEG référence le second ; le premier ne le retrouve pas. Nous
  relisons donc l'en-tête pour faire le pont (`ml/tools/fixture_server.py`).
- **`newPatientNameID.txt` — vigilance levée le 20/08/2026.** Les 40 fichiers sont
  **identiques**, font 50 octets, et portent trois clés aux **valeurs vides**
  (`patientName`, `patientID`, `ApplyPatientID = 1`). C'est un gabarit de logiciel
  d'anonymisation, pas une table de correspondance : aucune ré-identification possible, et
  aucune clé de jointure à en tirer (`ml/tools/dicom_metadata_xlsx.py`).
- Le `.gitignore` racine couvre tout `/data` sauf `README.md` et les `.gitkeep`, avec une
  règle large (`/data/*`) et non par extension : les motifs par extension laissaient passer
  `.csv`, `.cab` et les dossiers en majuscules.

---

## 7. Le corpus d'images EST relié aux données cliniques — par la colonne `CODES`

> **Corrigé le 20 août 2026.** Nous affirmions ici l'inverse. La clé de jointure existait
> depuis le début, dans la **24ᵉ et dernière colonne** de `BaseCarotideAnonymisee.xlsx`,
> nommée `CODES` : elle contient le **nom du dossier d'étude DICOM**. Nous conservons notre
> texte précédent plus bas, parce que la mesure qu'il rapporte reste vraie — elle répondait
> simplement à la mauvaise question.

**Constat (mesuré).** La colonne `CODES` porte 150 valeurs, toutes distinctes, du type
`SF103E8_10.241.3.232_20210118173900817_CT`. Croisées avec `manifest.csv` :

| Contrôle | Résultat |
|---|---|
| Correspondances exactes avec un `study_folder` | **149 / 150**, une pour une |
| Contrôle indépendant — sexe DICOM vs colonne `femme/homme` | 137 / 149 concordants (**91,9 %**) |
| Contrôle indépendant — le scanner précède-t-il l'intervention (`DI`) ? | **148 / 149**, délai médian **17 jours** |

Un appariement au hasard donnerait ~50 % sur chacun des deux contrôles. La jointure est donc
établie, et elle se lit — elle ne s'infère pas.

**Deux réserves, à faire trancher par l'encadrant avant toute publication :**

- **12 lignes sur 149 discordent sur le sexe.** Erreur de saisie dans l'Excel, en-tête DICOM
  peu fiable, ou lignes réellement mal attribuées : la cause n'est pas connue.
- **Un `CODE` ne correspond à aucun dossier** du corpus livré.

**Conséquences.**

1. Les suites chirurgicales **peuvent** servir de variable cible pour les 149 études liées.
   C'est l'item central du sujet — « corrélations entre complications et critères
   morphologiques » — qui redevient possible.
2. **La puissance statistique reste faible** : sur ces 149 cas, on compte 12 complications à
   J30, 7 neurologiques, 4 AIT/AVC. Assez pour une étude **descriptive**, pas pour entraîner
   un modèle prédictif sur des caractéristiques d'imagerie. Le modèle de risque *clinique*,
   lui, dispose de 87 événements à J30 sur 651 lignes.
3. Le corpus est **quasi exclusivement pré-opératoire** (148 scanners sur 149 précèdent
   l'intervention) : l'item « catégorisation pré-op / post-op » du sujet n'a pas de données
   post-opératoires à traiter.
4. Écrire en base l'appariement issu de `CODES` est légitime ; l'appariement **par inférence**
   ne l'est toujours pas.
5. **Deux acquisitions sont livrées en double.** Les dossiers des `PatientID` 1351543410 et
   1353703618 partagent le **même `StudyInstanceUID` et le même `SeriesInstanceUID`** : c'est
   une seule image rattachée à **deux interventions** du même patient. Le corpus compte donc
   148 acquisitions distinctes pour 150 dossiers, et ces deux paires ne sont **pas des
   observations indépendantes** dans une statistique (`data/metadata_dicom.xlsx`, feuille
   `anomalies`).
6. **La jointure n'apporte pas d'annotations d'image.** Elle attache aussi deux colonnes de
   texte libre — 3 textes d'anomalie et 22 commentaires sur 149 études. Ils décrivent
   surtout l'après-opératoire (« hématome post-op », « AVC à H+4 »), alors que les images
   sont pré-opératoires, et ne portent ni latéralité ni localisation. Ils ne peuvent donc pas
   servir d'étiquettes. **Ils servent à autre chose** : quelques-uns nomment une anomalie qui
   doit être visible (« Thrombose carot primitive, int et ext », « occlusion CE », « sténose
   radique »). Faute de vérité terrain, ces cas offrent le seul **contrôle de plausibilité
   nommé** dont on dispose (notebook 01 §4.5).

---

### Ce que nous avions mesuré, et pourquoi c'était insuffisant

Le texte ci-dessous est notre version précédente de cette section. Il reste valable pour ce
qu'il mesure : **on ne peut pas reconstituer la jointure par déduction**. Nous avions
répondu juste à une question qu'il ne fallait pas poser, puisque la clé nous était fournie.

Hypothèse testée : le scanner précédant l'intervention de quelques jours, `sexe identique` +
`0 ≤ DI − StudyDate ≤ fenêtre` devait désigner une ligne unique.

| fenêtre | candidat unique | ambigu | aucun |
|---|---|---|---|
| 7 j | **22,0 %** | 63,3 % | 14,7 % |
| 14 j | 9,3 % | 84,0 % | 6,7 % |
| 30 j | 6,7 % | 91,3 % | 2,0 % |
| 60 j | 0,7 % | 98,0 % | 1,3 % |

Élargir la fenêtre dégrade le résultat : signature d'une clé absente *du raisonnement*, pas
d'un paramètre mal réglé. `ml/tools/match_clinical.py` conserve cette mesure ; il ne sert
plus à apparier, mais à documenter pourquoi l'inférence ne remplace pas une clé.

**La leçon que nous en tirons n'est pas statistique.** Nous avions listé les colonnes de
l'Excel, et nous n'avons pas ouvert `CODES` — 24ᵉ sur 24, renseignée pour 150 lignes sur 651.
Avant de démontrer qu'une donnée est absente, ouvrir chaque colonne.

---

## 8. Sélection des séries : TSA

Le corpus contient 195 séries pour 150 études, dont **135 séries TSA** (Troncs
Supra-Aortiques) — l'angioscanner carotidien. Les autres sont des topogrammes (`Scouts`)
ou des acquisitions crâniennes (`CRANE`), inutiles ici.

`SeriesDescription` est donc le critère de sélection (`is_tsa` dans le manifeste), et non
la taille de la série ou son rang. Variantes rencontrées : `TSA`, `TSAO`, `TSA CD`,
`ANGIO TSA`.

**Un défaut de seeding trouvé au passage.** La colonne « femme/homme » est numérique
(`1` ×463, `0` ×188) alors que `ExcelDataSeeder.ParseSex` ne reconnaissait que `"F"` et
renvoyait `"M"` par défaut : **les 365 patients seedés étaient tous enregistrés comme
masculins**. Corrigé en `0 = femme, 1 = homme`, lecture confirmée par **deux sources
indépendantes** :

| source | hommes | femmes |
|---|---|---|
| Excel, colonne G (651 lignes) | 463 — 71 % | 188 — 29 % |
| En-têtes DICOM `PatientSex` (150 études) | 105 — **70 %** | 45 — **30 %** |

Les deux ratios coïncident, et correspondent à la prédominance masculine connue de la
chirurgie carotidienne. Un **re-seed est nécessaire** pour appliquer la correction aux
365 lignes déjà en base (le seeder ne fait rien si des patients `CHU-` existent).

---

## 9. Le corpus ne contient aucune annotation

**Constat, sur la totalité du corpus.** Les 150 `.cab` ont été ouverts et la classe SOP lue
sur chacun des **138 008** fichiers DICOM (`ml/tools/audit_annotations.py`). Ce n'est pas un
échantillon.

| Classe SOP | Fichiers |
|---|---|
| CT Image | 137 941 |
| Secondary Capture | 66 |
| X-Ray Radiation Dose SR | 1 |
| **Annotations ou mesures** | **0** |
| **Classes hors nomenclature attendue** | **0** |

**La recherche ne se limitait pas aux masques.** Un contourage n'est pas la seule forme de
vérité terrain utile :

| Famille recherchée | Ce qu'elle aurait apporté | Trouvé |
|---|---|---|
| RT Structure Set, Segmentation, Surface Segmentation | masques d'entraînement | 0 |
| Presentation State (GSPS…) | mesures tracées, annotations graphiques | 0 |
| Structured Report (Basic Text, Enhanced, Comprehensive) | **NASCET saisi par le radiologue** | 0 |
| Registration, Fiducials | recalages, repères | 0 |

Le second zéro compte autant que le premier : aucune classe SOP inattendue, donc pas de
type d'objet auquel on n'aurait pas pensé.

Les deux pistes qui paraissaient prometteuses n'en sont pas : les *Secondary Capture* sont
des copies d'écran (`DERIVED/SECONDARY/SCREEN SAVE`) de rapports de dose et des
post-traitements TeraRecon (`ComparisonAutoAtlasMatching`) — des images matricielles, pas
des masques exploitables machine. L'unique objet *SR* est un **rapport de dose de
rayonnement** : c'est le sens du suffixe `_CT_SR` dans le nom des dossiers, pas « rapport
de mesures ».

**Méthode.** Un premier comptage par recherche de sous-chaîne dans les octets d'en-tête
donnait des résultats variables selon la fenêtre lue : une *Secondary Capture* référence
l'UID de l'image CT source, donc elle était classée tantôt CT tantôt SC. Seule la lecture
du vrai attribut `SOPClassUID` donne un décompte stable. **Le résultat « zéro annotation »
est robuste aux deux méthodes** : les UID d'annotation n'apparaissent nulle part.

**Conséquences.**

- Le finetuning supervisé suppose de **produire** les labels. L'option la moins coûteuse
  est de corriger des pseudo-labels TotalSegmentator (~10–15 min par cas au lieu de 30–60
  min pour une annotation *ex nihilo*).
- **Aucune évaluation quantitative n'est possible en l'état** : pas de masque pour un Dice,
  pas de NASCET de référence pour comparer la mesure. L'absence de Structured Report ferme
  la seule voie qui aurait permis de valider la mesure sans entraîner quoi que ce soit.
- Si le CHU dispose de contourages ou de comptes rendus structurés dans son PACS, c'est la
  demande à formuler — la table de correspondance, elle, n'est plus à demander : elle est
  dans l'Excel (§7).

Reproductible : [`ml/notebooks/01-exploration-corpus.ipynb`](../ml/notebooks/01-exploration-corpus.ipynb)
section 2, et `ml/tools/audit_annotations.py`.

## 10. Les pixels ne sont pas anonymisés — signalé le 22/08/2026

**Constat.** Le corpus contient des captures d'écran de station GE (`SeriesDescription =
"AW electronic film"`, classe SOP *Secondary Capture*, `BurnedInAnnotation = YES`). Leur
**en-tête DICOM est correctement anonymisé** — `PatientName = CT_<id>`, `PatientBirthDate`
effacée, `InstitutionName` effacé — mais le **texte gravé dans les pixels** porte :

- un nom de patient en clair,
- une date de naissance,
- le sexe et l'âge,
- le nom de l'établissement.

L'anonymisation a traité les métadonnées et **laissé l'image intacte**. Aucune valeur n'est
reproduite ici, ni dans aucun fichier du dépôt.

**Pourquoi nous ne l'avions pas vu.** Notre `audit_annotations.py` ne lit que la **classe
SOP**, et seulement les fichiers `.dcm`. Un texte gravé dans les pixels ne change pas la classe SOP :
du point de vue de l'audit, une capture de station est indiscernable d'un rapport de dose.
Le balayage `ml/tools/deep_scan.py` cherche désormais sept formes d'annotation, dont
`BurnedInAnnotation`.

**Conduite à tenir.**

1. **Signaler à l'encadrant et au CHU.** Le corpus est réputé anonymisé ; il ne l'est pas
   entièrement.
2. **Ne pas rediffuser l'archive en l'état**, ni la partager avec un autre groupe.
3. **Filtrer ces instances** partout où une image sort du corpus — affichage, export,
   visionneuse. Deux critères d'en-tête suffisent : classe SOP *Secondary Capture*
   **ou** `BurnedInAnnotation = YES`. Environ **0,6 %** des instances d'une étude.
4. Vérifier qu'aucun dépôt de promotion précédente ne les a publiées — celui de 2021-2022
   contient une série DICOM patient complète dans un dépôt **public**
   (`methode-segmentation.md` §1).

**Ce que ces captures contiennent par ailleurs.** Des **reformats curvilignes** annotés à la
main par un radiologue (« carotide interne droite », « carotide interne gauche »). C'est un
travail humain réel, mais **pas exploitable pour l'apprentissage** : du texte peint sur une
image, sans masque ni coordonnées. La ligne centrale qui a servi à construire le reformat —
la donnée qui nous manque le plus — n'a pas été enregistrée, seule sa projection l'a été.
Reproductible : [`ml/notebooks/05-annotations-radiologue.ipynb`](../ml/notebooks/README.md).

---

---

## 11. TotalSegmentator : le code dans l'image, les poids sur le volume

**Décision.** Séparer ce que `pip` installe de ce que le modèle télécharge.

| Quoi | Où | Quand |
|---|---|---|
| Paquet `TotalSegmentator`, `nibabel`, torch **CPU** | dans l'image, `ml/requirements.txt` | au `docker build` |
| Poids nnU-Net des deux tâches | sur le volume commun, `/data/models/totalsegmentator/` | par une étape d'approvisionnement, **pas** au build |

`TOTALSEG_HOME_DIR` pointe vers l'emplacement du volume. Le worker lit ; un service Compose
distinct, sous profil, écrit une fois puis s'arrête.

**Pourquoi cette frontière-là.** Le code et les poids n'ont pas le même cycle de vie, et
c'est le seul critère qui tranche. Le code change quand une dépendance change — un rebuild
est alors le geste juste. Les poids changent quand le modèle change : reconstruire et
redistribuer une image de plusieurs gigaoctets pour remplacer un fichier de poids est
disproportionné, et impose à toute l'équipe de la retélécharger.

C'est la pratique courante en apprentissage automatique : **les poids sont de la donnée, pas
du code.** Ils se traitent comme le corpus — montés, versionnés à part, jamais enfermés dans
l'artefact de build. Les variables `TOTALSEG_HOME_DIR`, `HF_HOME`, `TORCH_HOME` et
`nnUNet_results` existent exactement pour ça.

**Faut-il télécharger les poids au `docker build` ? Non — sauf un cas.**

| Ce que le build perd | Effet ici |
|---|---|
| **Sa reproductibilité** | le build dépend d'un serveur distant à l'instant où il tourne. Deux builds à deux dates peuvent produire deux images différentes sans qu'une ligne du `Dockerfile` ait bougé. TotalSegmentator ne publie pas d'empreinte de ses poids : rien ne permet de vérifier qu'on a reçu ce qu'on attendait — alors que `ml/models/store.py` refuse déjà un téléchargement dont la taille ne correspond pas |
| **Sa robustesse** | plusieurs centaines de mégaoctets à chaque invalidation de couche, et un build qui échoue dès que le réseau manque |
| **Sa légèreté** | l'image passe de 594 Mo à plusieurs gigaoctets, et chaque poste la retire. La machine de développement de l'équipe a 30 Gio libres, avec déjà 39 Go d'images Docker |

Le cas où c'est justifié est le déploiement **hermétique** : une image qui doit démarrer sans
réseau *et* sans volume préparé, livrée telle quelle. Ce n'est pas notre situation — le
worker monte déjà un volume commun, et c'est là que vivent le corpus et les poids MedSAM2.

**Ce que cela change dans les montages.** `/data/models` est monté en lecture seule dans
`ml` (§5), et cela reste juste : le worker consomme les poids, il ne les fabrique pas. Le
téléchargement est donc le fait d'un **autre service**, qui monte le même chemin en écriture
et ne tourne qu'à la demande. La règle « un seul service écrit à un endroit donné » est
préservée — l'écrivain est le service d'approvisionnement, pas le worker.

**Ce que cette décision corrige.** `plan-implementation-segmentation.md` §5.3.1 prescrivait
l'inverse : `TOTALSEG_HOME_DIR` **dans l'image** et `totalseg_download_weights` **au build**,
avec la mention « ne pas viser `/data/models`, monté en lecture seule ». Le constat était
juste — on n'écrit pas dans un montage en lecture seule — mais la conclusion ne l'était pas :
la réponse n'est pas de mettre les poids dans l'image, c'est de donner un écrivain au volume.
§5.3.1 est à corriger.

**Alternative écartée : installer aussi le paquet Python sur le volume.** Un `pip install`
dans un dossier monté rendrait l'image non fonctionnelle seule et ferait dépendre
l'environnement d'exécution d'un état extérieur non versionné — l'inverse de ce qu'on
cherche. La frontière tient en une phrase : *ce que `pip` installe va dans l'image, ce que le
modèle télécharge va sur le volume.*

**Trois pièges à traiter en même temps**, sans lien avec l'emplacement des poids mais fatals
au premier démarrage :

- **torch CPU.** Installer depuis l'index CPU (`--index-url .../whl/cpu`) : la roue CUDA par
  défaut ajoute plusieurs gigaoctets pour rien sur cette machine.
- **`device`.** `run_cli` vaut `mps` par défaut — Apple Metal n'existe pas dans un conteneur
  Linux. À passer à `cpu`.
- **`/dev/shm`.** Les chargeurs de données de nnU-Net dépassent les 64 Mo par défaut de
  Docker : `shm_size` est à relever sur le service `ml`.

**Danger à traiter AVANT de monter le cache de masques.** Le worker et l'outillage ne
calculent pas le même recadrage : `ml/tools/feature_table.py` échantillonne le profil d'air
à `len(série) // 150`, `ml/measurement/totalseg_adapter.py` le fait à `1`. Mesuré sur une
étude du corpus, les deux ne retiennent pas le même nombre de coupes — 617 contre 623 — donc
**les empreintes de recadrage diffèrent**. Or `mask_cache.verify()` ne se contente pas
d'avertir sur une empreinte qui ne correspond pas : il **purge**. Monter
`$DEEPBRIDGE_DATA_ROOT/derived` en écriture dans le worker, en l'état, détruirait donc
3,3 Go de masques représentant une douzaine d'heures de calcul, à la première analyse.

Deux conséquences, dans cet ordre : le pas d'échantillonnage doit vivre à **un seul
endroit** et être partagé par les deux appelants ; et tant que ce n'est pas fait, le cache se
monte en **lecture seule**. Ce n'est pas une précaution théorique — c'est la seule chose qui
sépare une reprise d'analyse d'une perte de données irrécupérable depuis le conteneur, qui
n'a pas de quoi les recalculer.

**Condition qui ferait changer cette décision.** Une livraison hors ligne chez le CHU, sans
volume préparable : il faudrait alors une image auto-suffisante, et le coût de build
redeviendrait acceptable puisqu'il serait payé une fois, pour une livraison.

---

## 12. Une analyse est un projet reprenable, pas un résultat jetable

**Décision.** Une analyse est un objet **durable, reprenable et révisable**. Elle est
stockée, on y revient, et une correction du médecin ne détruit jamais ce que la machine avait
proposé.

Trois règles :

1. **La sortie de la machine est immuable.** Une correction ne l'écrase pas, elle ajoute une
   **révision**.
2. **Chaque révision porte sa provenance** : qui, quand, sur quelle base.
3. **L'état distingue « calculée » de « relue ».** Aujourd'hui un résultat non recevable et
   un résultat relu puis approuvé sont indiscernables en base (`flux-analyse.md` §5.1).

**Pourquoi l'immuabilité, et pas une simple mise à jour.** En imagerie médicale, ce qu'on
doit pouvoir établir n'est pas seulement la mesure finale : c'est **ce que la machine avait
proposé et ce que l'humain a changé**. Écraser le masque d'origine détruit précisément
l'information qui permet de répondre à cette question.

Elle a une seconde valeur, propre à ce projet. Le corpus ne contient **aucune annotation**
(§9) : ni Dice calculable, ni NASCET de référence. Les corrections du médecin sont donc la
**seule source d'annotations que ce projet produira jamais**. Les conserver appariées à la
proposition machine, c'est constituer le jeu de validation qui manque — et c'est ce qui rend
mesurable la question qu'on ne sait pas trancher : à quelle fréquence le pipeline se trompe.

**Ce qui existe déjà, et ce qui manque.**

| Besoin | Acquis | Manque |
|---|---|---|
| Stocker les sorties | routes `GET /analysis/{id}/outputs` avec authentification, liste blanche et compression | le worker ne les écrit pas encore, et l'emplacement reste un volume nommé plat |
| Reprendre sans tout refaire | le cache de masques par étude, avec empreinte de recadrage : une reprise ne resegmente pas | rien ne relie une analyse à son cache côté API |
| Tracer ce qui s'est passé | `warnings`, `model_requested`, `model_used`, `error_message` remontent jusqu'au client | ni auteur, ni horodatage de relecture |
| Corriger | `POST /segment/prompt` déclaré, visionneuse capable de charger un DICOM SEG | aucune écriture de révision ; poids MedSAM2 absents |

**Le format d'une révision.** DICOM SEG, comme la sortie machine : il référence chaque frame
par le `SOPInstanceUID` de sa coupe source, donc une révision reste alignée sans recalcul.
Chaque révision est un **fichier de plus** dans le dossier de l'analyse, jamais un
remplacement.

**Ce que la révision doit déclencher.** Une correction qui ne change aucun chiffre est un
outil de dessin. Toute révision **re-déclenche la mesure** et affiche l'écart avec la mesure
machine : c'est cet écart qui a une valeur clinique, et c'est lui qui alimente le §9.

### Corriger dans le navigateur — §5.2 renversé le 30 août 2026

**Décision.** L'édition du masque se fait **dans la visionneuse**, et maintenant. C'est
l'étape 3 de [`flux-analyse.md`](flux-analyse.md) §5.2, qui la plaçait en dernier et sous
condition.

**Ce qui renverse l'argument.** §5.2 écartait l'éditeur intégré au motif que « reconstruire
un pinceau 3D, l'annulation et la propagation entre coupes représente des semaines de
travail ». Ce motif ne tient pas pour ce dépôt : rien de tout cela n'est à reconstruire.

| Ce que §5.2 supposait à écrire | État réel, vérifié |
|---|---|
| un pinceau 3D | `BrushTool` et `EraserTool` sont **déjà enregistrés** dans le viewer |
| la propagation entre coupes | `RegionSegmentPlusTool` déjà enregistré ; `PaintFillTool`, `CircleScissorsTool`, `RectangleScissorsTool`, `LabelmapEditWithContour` livrés par la bibliothèque |
| l'annulation | `createLabelmapMemo` fournit le mécanisme de mémo sur lequel elle se construit |
| lire un masque DICOM SEG | **déjà fait** — `adaptersSEG.Cornerstone3D.Segmentation.createFromDICOMSegBuffer` |

L'estimation de §5.2 valait pour un éditeur écrit de zéro. Elle ne vaut pas pour une pile où
cornerstone3d 5.8 et `@cornerstonejs/adapters` sont installés et où la moitié des outils sont
déjà branchés.

**Ce qui reste réellement à faire**, et c'est court :

| # | Travail | Où |
|---|---|---|
| 1 | Exporter le labelmap corrigé en DICOM SEG — le **symétrique exact** de la lecture déjà écrite | `generateSegmentation` d'`@cornerstonejs/adapters`, dans `SegmentationPanel.tsx` |
| 2 | Une route **POST** pour déposer une révision | `AnalysisOutputEndpoints.cs` n'a aujourd'hui aucun `MapPost` |
| 3 | Re-déclencher la mesure sur le masque corrigé | règle déjà posée plus haut dans ce §12 |

**Ce qui ne change pas.** 3D Slicer reste le bon outil pour l'**annotation de fond** —
produire les 20 à 30 cas d'entraînement où l'on ajoute la carotide externe, absente de
TotalSegmentator. Le navigateur sert la **retouche d'une lumière sur une coupe**, dans le fil
de la lecture. Les deux gestes sont différents, et §12 les traite pareil : chacun produit une
révision, avec sa provenance.

**Ce que cette décision coûte, et qu'il faut regarder en face.** §5.2 avançait un second
argument, celui-là intact : *personne ne connaît le taux de correction*. Ouvrir l'édition
avant de le mesurer, c'est risquer de construire pour un besoin rare. Le contre-argument
retenu est que l'édition **est** l'instrument de mesure — chaque révision enregistrée donne
un point, et §12 en fait la seule source d'annotations que ce projet produira. On accepte
donc de construire l'outil qui produit le chiffre, faute d'un autre dispositif qui le
fournirait.

**Condition qui ferait changer cette décision.** Si les révisions montrent que la
segmentation est jugée juste dans l'immense majorité des cas, l'édition redevient un confort
et l'effort se reporte sur ce que les corrections désignent — vraisemblablement la
bifurcation, déjà identifiée comme le point de rupture.

**La tension à trancher — corriger *où*.** `flux-analyse.md` §5.2 a déjà écarté l'éditeur
intégré au navigateur, avec un argument qui tient : reconstruire un pinceau 3D, l'annulation
et la propagation entre coupes représente des semaines de travail pour un résultat inférieur
à 3D Slicer, que les radiologues utilisent déjà. Il pose un ordre : **l'avis d'abord**
(un formulaire), **l'import d'un masque corrigé** ensuite, **l'édition en ligne en dernier**
— et seulement si l'avis montre qu'on corrige souvent.

La présente décision **ne renverse pas cet ordre** : elle en fournit le socle. Rendre
l'analyse durable, reprenable et révisable est ce qui permet aux trois étapes d'exister sans
rien refaire. L'étape 1 remplit déjà la révision d'un avis ; l'étape 2 y dépose un masque ;
l'étape 3, si elle est jugée utile, ne fait que changer l'endroit où le masque est produit.

### Où vivent les analyses, et sous quelle forme

**Décision.** Les sorties quittent le volume Docker nommé pour un **bind hôte**, et prennent
une hiérarchie centrée patient :

```
$DEEPBRIDGE_DATA_ROOT/outputs/
  <patient_id>/
    analyses/
      <analysis_id>/
        analysis.json          manifeste auto-descriptif
        carotid_seg.dcm        proposition de la machine
        carotid_seg.rev1.dcm   révision du médecin
        …
```

**Pourquoi une hiérarchie plutôt qu'un `outputs/<analysis_id>/` plat.** La question qui
tranche n'est pas l'esthétique du chemin, c'est **qui lit ce répertoire**.

Si seule l'API le lit, l'identifiant plat et opaque est meilleur : l'adresse d'un artefact ne
change jamais, donc aucun lien, cache ou journal ne se périme. Dès qu'un humain doit y
naviguer, sauvegarder, transmettre ou effacer, la hiérarchie gagne. La présente décision a
déjà tranché que l'analyse est un projet qu'on reprend : c'est le second cas.

| Opération | Avec la hiérarchie |
|---|---|
| Voir tout ce qui existe pour un patient | `ls outputs/<patient>/analyses/` |
| Transmettre le dossier d'un patient | copier un répertoire |
| **Effacer un patient** | `rm -rf outputs/<patient>/` — sur des données de santé, ce n'est pas un détail |

C'est le découpage qu'emploient les formats du domaine : DICOM lui-même (patient → étude →
série), BIDS en recherche (`sub-<id>/ses-<id>/`), XNAT (projet → sujet → expérience). Aucun
ne stocke à plat.

**Le piège, et la règle qui le désamorce.** Un chemin qui contient le patient devient faux
si le patient change. Ce corpus a précisément ce défaut : deux `PatientID` présents dans deux
dossiers, anomalie déjà relevée et non tranchée. Fusionner deux fiches déplacerait des
répertoires.

D'où la règle, qui est le vrai enjeu de ce choix :

> **Le chemin est dérivé, jamais interprété.** L'identité d'une analyse est son
> `analysis_id`, et rien d'autre. Le chemin se calcule depuis la base ; on ne lit jamais le
> chemin pour savoir à qui appartient un dossier.

Elle ne coûte rien : `GET /analysis/{id}/outputs` charge déjà l'analyse avant de construire
le chemin, donc le `patient_id` est à portée sans requête supplémentaire. **L'URL publique ne
change pas** — elle reste indexée par `analysis_id`. Un répertoire déplacé n'a alors aucun
effet sur l'API.

**Corollaire obligatoire : le dossier doit être auto-descriptif.** Aujourd'hui
`analysis.json` ne porte que `analysis_id` ; un dossier retrouvé seul n'est attribuable à
personne. Sans manifeste, la hiérarchie deviendrait la seule trace du lien — c'est-à-dire un
schéma de base de données déguisé en arborescence, exactement ce que la règle ci-dessus
interdit. Le manifeste porte donc `patient_id`, `analysis_id`, la série source et
l'horodatage. La hiérarchie est une commodité pour l'humain ; la source de vérité reste la
base, doublée du manifeste.

**Pourquoi un bind hôte et non le volume nommé actuel.** `docker compose down -v` détruit un
volume nommé, et toutes les analyses avec — même classe de danger que la purge du cache :
quelque chose d'irremplaçable derrière une commande d'usage courant. Un bind sous
`DEEPBRIDGE_DATA_ROOT` les rend consultables, sauvegardables et transmissibles.
`data/README.md` annonçait déjà `outputs/` comme le « miroir hôte du volume `ml_outputs` » :
l'intention était écrite, le câblage manquait.

**Ce que ce déplacement n'apporte PAS**, pour que personne ne le croie : ni réduction de
l'image Docker — les sorties n'y ont jamais été, c'est un volume et non une couche — ni
parallélisme. Les limites réelles sont ailleurs : environ **3,1 Go de mémoire par analyse**,
et une file qui lance les traitements **sans plafond** (`_ = ProcessAsync(...)`, sans
attente). Deux analyses simultanées suffisent à faire tuer le conteneur. Les nommer ici évite
de croire qu'on les a traitées en déplaçant des fichiers.

**Confidentialité.** Ces dossiers contiennent des masques dérivés d'un scanner : de la donnée
patient. Sous `DEEPBRIDGE_DATA_ROOT` ils restent hors du dépôt, conformément à §5 et §10, et
le `.gitignore` couvre déjà `/data/*`.

**Condition qui ferait changer cette décision.** Un passage à un stockage objet (§3) : la
hiérarchie deviendrait un préfixe de clé, la règle « le chemin est dérivé, jamais
interprété » resterait la même, et c'est elle qui rendrait la migration possible sans
réécrire les appelants.

**Condition qui ferait changer cette décision.** Si l'encadrant confirme que le livrable est
une démonstration et non un outil de relecture, la révision se réduit à un avis par côté et
l'écriture de masques corrigés disparaît. Inversement, si l'avis montre un taux de correction
élevé, l'édition en ligne cesse d'être un confort et devient le cœur du produit.
