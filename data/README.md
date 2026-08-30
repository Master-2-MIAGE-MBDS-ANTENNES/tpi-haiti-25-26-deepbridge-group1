# Données partagées API / ML

Ce dossier est l'espace de données commun au backend .NET et au worker ML. **Son contenu
n'est jamais versionné** : seuls ce README et les `.gitkeep` partent sur GitHub, pour que
l'arborescence existe au clone.

## Arborescence attendue

```
data/
  dataset/    corpus CHU Nice — lecture seule pour les conteneurs
    BaseCarotideAnonymisee.xlsx     dossiers patients (seeding de la base)
    manifest.csv                    inventaire des 195 séries (généré)
    join_report.csv                 test de jointure clinique (généré)
    scan/<étude>/<série>/*.dcm      séries DICOM extraites
  derived/    cache de masques par étude — produit par ml/tools/, lu par le worker
    <étude>/crop.json               empreinte du recadrage : si elle diverge, le cache est purgé
    <étude>/<tâche>/{right,left}.nii.gz
  models/     poids des modèles — déposés par le service d'approvisionnement, jamais versionnés
    totalsegmentator/               poids nnU-Net des deux tâches (TOTALSEG_HOME_DIR)
    medsam2.pt                      segmentation interactive (à déposer)
    totalseg_chu_nice.pt            checkpoint finetuné (à produire)
  outputs/    sorties d'analyse — bind hôte, plus un volume Docker
    <patient_id>/analyses/<analysis_id>/
                                    masques, aperçus, profil, rapport, analysis.json,
                                    et les révisions du médecin (carotid_seg.revN.dcm)
```

`manifest.csv`, `join_report.csv` et `scan/` sont produits par les outils de
[../ml/tools/](../ml/tools/README.md) — ils ne se récupèrent pas, ils se régénèrent.

> ### ⚠️ Le corpus n'est PAS entièrement anonymisé
>
> Les captures d'écran de station (`SeriesDescription = "AW electronic film"`) portent un
> **nom de patient, une date de naissance et l'établissement gravés dans les pixels**, alors
> que leur en-tête DICOM est propre. Ne pas rediffuser l'archive, ne pas afficher ces
> instances : les filtrer sur classe SOP *Secondary Capture* ou `BurnedInAnnotation = YES`.
> Détail et conduite à tenir : [`docs/decisions.md`](../docs/decisions.md) §10.

> **Le chemin d'une série va jusqu'au niveau série**, pas à l'étude :
> `scan/<étude>/<série>/`. C'est ce que contient `analyses.dicom_path` et ce que le worker
> ML reçoit — un dossier contenant exactement une série, sans ambiguïté.

## Comment c'est monté

`infra/docker-compose.yml` monte cette racine **aux mêmes chemins dans les deux
conteneurs** — c'est la règle à ne pas casser : un chemin stocké en base
(`analyses.dicom_path`) doit désigner le même fichier vu de l'API et vu du worker.

| Chemin conteneur | `api` | `ml` |
|---|---|---|
| `/data/dataset` | lecture | lecture |
| `/data/uploads` | **écriture** | lecture |
| `/data/outputs` | lecture | **écriture** |
| `/data/derived` | — | lecture |
| `/data/models` | — | lecture |

`uploads` est un volume Docker nommé. **`outputs` ne l'est plus** : c'est un dossier d'ici,
monté en bind — une analyse doit survivre à `docker compose down -v` (voir
[`../docs/decisions.md`](../docs/decisions.md) §12).

Le chemin `<patient_id>/analyses/<analysis_id>/` est une **commodité pour l'humain** : il rend
`ls` et `rm -rf` utiles sur un patient. Il n'est jamais interprété par le code — l'identité
d'une analyse est son `analysis_id`, et le chemin se calcule depuis la base.

## Mettre les données ailleurs

Le corpus complet fait ~35 Go. Pour le stocker hors du dépôt (recommandé), renseigner dans
`infra/.env` :

```
DEEPBRIDGE_DATA_ROOT=/chemin/absolu/vers/deepbridge-data
```

**Chemin absolu obligatoire** : les fichiers `.env` de Compose ne développent pas `~`. La
racine désignée doit contenir `dataset/` et `models/`.

## Récupérer le corpus

L'archive `dataset_chu_nice_2020_2021.zip` n'est pas distribuée ici — voir l'encadrant.
Deux points à connaître :

- Elle contient à la fois des `.cab` **et** les arborescences déjà décompressées des mêmes
  études : environ la moitié du volume est redondante, on peut ignorer les `.cab`.
- Le nom de l'Excel utilise un encodage hérité (`é` non-UTF-8) que `unzip` refuse sur macOS.
  Extraire avec Python (`zipfile`) et renommer en `BaseCarotideAnonymisee.xlsx`, qui est le
  nom attendu par `Dataset__ExcelPath`.

⚠️ Données de santé : voir [../docs/decisions.md](../docs/decisions.md) avant toute copie ou
diffusion, notamment au sujet des fichiers `newPatientNameID.txt`.
