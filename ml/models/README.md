# `ml/models/` — les modèles, et comment en ajouter un

Trois choses vivent ici :

| Fichier | Rôle |
|---|---|
| `registry.py` | **ce qu'est** chaque modèle : un `ModelSpec` par modèle, source unique |
| `store.py` | **comment obtenir** ses poids — implémente le port `WeightStore` |
| `ports.py` | les quatre ports : `Segmenter`, `Detector`, `Trainer`, `WeightStore` |
| `totalsegmentator.py`, `medsam2.py`, `yolo.py` | un adaptateur par famille |

Avant ce dossier, le même modèle était décrit à **trois endroits** : `MODELS` dans
`ml/app/main.py`, `WEIGHTS` dans `ml/tools/fetch_weights.py`, et les classes dans
`ml/tools/totalseg.py`. Un ajout demandait de retrouver les trois, et un oubli ne se
voyait qu'à l'exécution.

## Quatre ports, pas une interface

Aucun modèle du projet ne sait tout faire :

| Modèle | `Segmenter` | `Detector` | `Trainer` | poids téléchargeables |
|---|---|---|---|---|
| TotalSegmentator | oui | non | non (nnU-Net, hors périmètre) | non — la lib les récupère |
| MedSAM2 | non — il segmente **une coupe**, pas un volume | non | non | oui |
| YOLO11 | non — une boîte n'est pas un masque | oui (`YoloDetector`) | oui (`YoloTrainer`) | non — poids COCO via ultralytics |

`Detector` rend des `Detection(label, confidence)` et des `ValidationScores`, sans boîtes :
ce qu'on demande à un détecteur ici est de **nommer** — laquelle des deux branches est
l'interne — et les coordonnées d'une boîte n'ont pas la résolution du millimètre. Les
exposer inviterait à s'en servir pour mesurer.

Une interface unique obligerait chacun à déclarer des méthodes qu'il ne peut pas honorer.
Un modèle implémente les ports qu'il tient, et pas les autres : c'est vérifiable avec
`isinstance(obj, Segmenter)`, les ports étant des `Protocol` exécutables.

## Ajouter un modèle

**1. Une entrée dans `registry.REGISTRY`.**

```python
"mon-modele": ModelSpec(
    name="mon-modele",
    family="ma-famille",
    role="ce qu'il fait, en une ligne",
    weights="/data/models/mon_modele.pt",   # None si la lib les gère
    filename="mon_modele.pt",
    download=Download(url="…", size=123456789, license="…", source="…"),  # None si indisponible
    consumer="qui le lit — pour savoir ce qu'on casse en le retirant",
    note="ce qu'il ne fait pas, et les pièges connus",
    variant=None,                           # "base"/"finetuned" si exposé au backend
),
```

**2. Un adaptateur à côté**, qui implémente les ports qu'il sait tenir. Le minimum est
`available()`, qui doit **nommer ce qui manque** plutôt que dire non :

```python
class MonModele:
    name = "mon-modele"

    def available(self) -> tuple[bool, str]:
        if not pathlib.Path(SPEC.weights).exists():
            return False, f"Poids absents : {SPEC.weights}"
        return True, "prêt"

    def segment(self, volume, spacing, z0, cache_dir, **options):
        ...
```

**3. C'est tout.** `fetch_weights.py --list` le montre, le téléchargement fonctionne si
`download` est renseigné, et le worker peut le résoudre si `variant` l'est. Aucun autre
fichier à modifier.

Deux règles que le reste du dépôt applique et qu'un nouveau modèle doit tenir : les poids
ne sont **jamais** versionnés, et une indisponibilité est **annoncée**, jamais contournée
en silence.

## Ce qui n'est pas disponible

`registry.UNAVAILABLE` documente dans le code les modèles qu'on aimerait avoir et qui ne
sont pas publiés — aujourd'hui MFSD-UNet, seul modèle publié possédant la classe carotide
**externe**, dont l'absence dans TotalSegmentator cause le trou à la bifurcation.
