# Worker ML — segmentation carotidienne et mesure NASCET

Service Python (FastAPI) appelé par le backend .NET pour analyser une série DICOM et
renvoyer les pourcentages de sténose.

## État actuel : squelette

Le calcul **NASCET / ECST est réel et complet**. Seule la **mesure des diamètres** est
simulée, et elle l'est derrière le port `DiameterMeasurer` :

```
measurement/totalseg_adapter.py  ->  TotalSegmentatorMeasurer   mesure réelle, écrite
measurement/stub.py              ->  StubMeasurer               valeurs fixes, ne lit rien
```

L'adaptateur réel **est écrit** — il enchaîne lecture de série, bornage du cou,
segmentation et sphère inscrite. Ce qui manque n'est plus du code de mesure mais du
**packaging** : les modules qu'il importe vivent dans `ml/tools/`, que le `Dockerfile` ne
copie pas. En conteneur, `available()` est donc faux et le worker retombe sur le bouchon —
en l'annonçant dans `warnings`. Voir « Ce qui reste à faire » plus bas.

`app/main.py` expose aussi le contrat de la **segmentation interactive** :
`GET /segment/status` dit si MedSAM2 est installé et **pourquoi** il ne l'est pas ;
`POST /segment/prompt` attend une coupe par référence et une invite en points ou boîte.
Les poids ne sont pas dans le dépôt — `MEDSAM2_WEIGHTS` désigne où les déposer.

## Organisation

```
ml/
├─ pyproject.toml     réglages ruff et pytest, dépendances de test
├─ requirements.txt   le worker : trois paquets figés, pour le conteneur
├─ domain/            règles cliniques (NASCET, ECST, gradation, indication) — stdlib seulement
├─ models/            registre des modèles, ports Segmenter/Detector/Trainer/WeightStore,
│                    adaptateurs — voir models/README.md
├─ imaging/           la chaîne : lecture DICOM, bornage cervical, segmentation, mesure
├─ measurement/       port `DiameterMeasurer` + adaptateurs (bouchon, TotalSegmentator)
├─ usecases/          `AnalyzeCarotid` — l'enchaînement, sans HTTP ni disque
├─ app/main.py        le service FastAPI
├─ tools/             outils de préparation du corpus, sur l'HÔTE (README dédié)
├─ tests/             112 tests — voir tools/README.md pour ce qu'ils couvrent
└─ notebooks/         analyses reproductibles (README dédié)
```

`domain/` est la seule couche que les deux autres importent, et elle n'importe rien
qu'elles : `app/` et `tools/` en dépendent, jamais l'inverse. Les formules NASCET/ECST et
les seuils de gradation y étaient auparavant écrits deux fois, une fois de chaque côté.
Le Dockerfile copie `domain/`, `measurement/` et `usecases/` à côté de `app/`, si bien que les imports
résolvent aussi bien sur l'hôte que dans le conteneur.

`measurement/` isole la façon dont les diamètres sont obtenus derrière un `Protocol` :
`app/` ne connaît plus que le port. `DEEPBRIDGE_MEASURER=stub` force le bouchon ;
sans cette variable, le vrai moteur est pris s'il est disponible et le repli est annoncé
dans le champ `warnings` de la réponse.

```bash
ml/tools/.venv/bin/python -m pytest ml/tests -q
ml/tools/.venv/bin/python -m ruff check ml --config ml/pyproject.toml
```

Ces tests exercent le code **sans réseau ni disque**. Pour vérifier que les services se
parlent une fois la stack debout — chemins `/data`, contrat du worker, routes de l'API —
c'est `python3 ml/tools/integration_check.py` (voir [tools/README.md](tools/README.md) §14).

## Lancer

Le service est derrière un profil Compose, donc **il ne démarre pas** avec un `up` normal :

```bash
docker compose -f infra/docker-compose.yml --profile ml up -d --build
```

Il n'est pas publié sur l'hôte (`expose`, pas `ports`) : il n'est joignable que depuis le
réseau Compose, à l'adresse `http://ml:8000`. Pour le tester directement :

```bash
docker compose -f infra/docker-compose.yml exec ml \
  python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/health').read())"
```

## Contrat

`GET /health` → `{"status": "ok", "stub": true}`

`POST /analyze`

```json
{
  "analysis_id": "uuid",
  "dicom_path": "/data/uploads/dicom/<patient>/<fichier>",
  "model_variant": "base"
}
```

Réponse — correspond à `AnalysisEngineResult` côté .NET (JSON snake_case) :

```json
{
  "model_requested": "finetuned",
  "model_used": "base",
  "warnings": ["Poids '/data/models/totalseg_chu_nice.pt' introuvables …"],
  "right_carotid": {
    "d_stenosis": 2.1, "d_distal": 5.2, "d_bulb": 6.1,
    "nascet_percent": 60, "ecst_percent": 66, "severity": "moderate"
  },
  "left_carotid": { "...": "idem" },
  "success_probability": 0.84,
  "complication_risk": 0.05,
  "recommendation": "surgery",
  "recommendation_rationale": "…",
  "llm_report": "## Rapport…"
}
```

## Modèles et règle de repli

Le registre `MODELS` (en tête de `app/main.py`) déclare les variantes :

| Variante | Poids attendus | État |
|---|---|---|
| `base` | aucun (embarqués par TotalSegmentator) | disponible |
| `finetuned` | `/data/models/totalseg_chu_nice.pt` | **à produire** |

`/data/models` est monté en lecture seule depuis `$DEEPBRIDGE_DATA_ROOT/models` (hôte).
Déposer le checkpoint sous ce nom suffit à activer la variante — aucun code à changer.

**Repli explicite.** Si les poids demandés sont absents du disque, `resolve_model()` bascule
sur `base`, journalise un avertissement, et le renvoie dans `warnings` avec `model_used`
différent de `model_requested`. Jamais de repli silencieux : sans cela, une comparaison
base / finetuné afficherait deux colonnes identiques sans que personne ne comprenne
pourquoi.

Le paramètre `variant` est déjà dans la signature de `measure_diameters` : brancher les
deux jeux de poids ne demandera aucun changement d'interface.

## Sorties

Les sorties d'une analyse vont dans `/data/outputs/{patient_id}/analyses/{analysis_id}/` —
**seul emplacement où le worker a le droit d'écrire**. `/data/dataset`, `/data/uploads`,
`/data/derived` et `/data/models` lui sont montés en lecture seule.

Le chemin est **dérivé, jamais interprété** : l'identité d'une analyse est son
`analysis_id`, et le `patient_id` se lit en base. La hiérarchie existe pour l'humain — elle
rend `ls` et `rm -rf` utiles sur un patient — pas pour le code
(voir [`../docs/decisions.md`](../docs/decisions.md) §12).

`/data/outputs` est un **bind hôte**, pas un volume Docker : une analyse doit survivre à un
`docker compose down -v`.

## Accès aux DICOM

Le worker et l'API montent **les mêmes chemins** sous `/data` — c'est ce qui rend
`dicom_path` interprétable des deux côtés. L'API écrit dans
`/data/uploads/dicom/{patientId}/{série}/` — un RÉPERTOIRE par dépôt — et transmet ce chemin
dans `dicom_path` ;
le worker le lit en lecture seule et écrit ses masques dans `/data/outputs/{patient_id}/analyses/{analysis_id}/`. Pas de stockage objet — voir [../docs/decisions.md](../docs/decisions.md).

> **Le dépôt regroupe par UPLOAD, pas par en-tête DICOM.** Le backend ne sait pas lire du
> DICOM : un dépôt ouvre un dossier, et les lots suivants le complètent en renvoyant la
> `series_ref` rendue. Si l'utilisateur mélange deux séries, `load_series` le refusera —
> il exige un `SeriesInstanceUID` unique par dossier. Refuser plus tard mais franchement
> vaut mieux que deviner à l'écriture.

## Formules

```
NASCET % = (1 − D_sténose / D_distal) × 100     référence : artère distale saine
ECST   % = (1 − D_sténose / D_bulbe)  × 100     référence : diamètre du bulbe
```

Gradation utilisée : `< 50 %` mild, `50–69 %` moderate, `≥ 70 %` severe.
**À faire valider par le médecin en charge du projet**, de même que le seuil de
recommandation chirurgicale (actuellement NASCET ≥ 50 %).

## Ce qui reste à faire

Le détail, les dépendances entre ces tâches et leurs critères de fin sont dans
[../docs/feuille-de-route.md](../docs/feuille-de-route.md). Résumé côté worker :

- [x] ~~Faire entrer la chaîne de mesure dans l'image.~~ Fait le 30 août : la chaîne est
      passée de `ml/tools/` à `ml/imaging/`, copié par le `Dockerfile`, avec numpy, scipy et
      pydicom. Image du worker : **594 Mo**.
- [ ] **Installer TotalSegmentator dans l'image** pour que la SEGMENTATION tourne, et pas
      seulement la lecture et la mesure. `totalseg.available()` teste
      `import totalsegmentator.python_api` ; le paquet tire torch et nnU-Net, donc plusieurs
      gigaoctets. C'est désormais le seul obstacle à une mesure réelle en conteneur, et
      c'est une décision de coût, plus un problème de structure.
- [x] Le `device` par défaut de `run_cli` est `mps` — Apple Metal, qui n'existe pas dans un
      conteneur Linux. Passé à `cpu` côté worker (`DEEPBRIDGE_TOTALSEG_DEVICE`).
- [ ] Monter `/data/derived` en écriture pour le worker, ou faire écrire le cache de masques
      sous `/data/outputs` : `derived_root` désigne un chemin que le compose ne monte pas.
- [x] Écrire réellement les sorties dans `/data/outputs/{patient_id}/analyses/{analysis_id}/`.
      `analysis_bundle` a rejoint l'image (`ml/analysis_bundle/`), `/analyze` l'appelle via
      un `OutputRequest` optionnel porté par le port de mesure, et `OUTPUT_ROOT` n'est plus
      une constante morte. `POST /analyze` reçoit désormais un `patient_id` : sans lui, la
      hiérarchie de dépôt n'existe pas.
- [ ] Produire le checkpoint finetuné et le déposer dans `$DEEPBRIDGE_DATA_ROOT/models/`
- [ ] Remplacer `success_probability` / `complication_risk` par un vrai modèle
- [ ] Côté .NET : `HttpAnalysisEngine` à la place de `MockAnalysisEngine`. Ce n'est **pas**
      une ligne de `DependencyInjection.cs` : `AnalysisEngineResult`, l'entité `Analysis` et
      `AnalysisDto` n'ont ni `model_requested`, ni `model_used`, ni `warnings`, ni raison
      d'échec — il faut les ajouter, avec la migration qui va avec, pour que le repli sur le
      bouchon soit visible à l'écran.

Fait depuis : la vérification d'existence de `dicom_path` est bloquante (`SeriesUnavailable`
→ 422), et `measure_diameters` passe par le port `DiameterMeasurer`, donc brancher le vrai
moteur est un problème de packaging, plus de réécriture.
