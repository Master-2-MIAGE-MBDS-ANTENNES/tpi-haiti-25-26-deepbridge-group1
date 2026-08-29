# Brancher le frontend sur une analyse, sans backend ni worker

Ce document s'adresse à qui écrit `frontend/`. Il répond à une seule question : **comment
afficher une analyse complète — chiffres, images, masque — alors que le backend .NET ne sert
pas encore les sorties et que le worker ML est encore un bouchon ?**

Réponse : des fixtures réelles, produites à partir d'une vraie série du corpus, et un serveur
de développement qui les expose exactement comme le fera l'API.

> Ce que le frontend fait ensuite de ces données — corrections de l'écran d'analyse,
> visionneuse Cornerstone3D, overlay de segmentation — est décrit dans
> [`frontend-viewer.md`](frontend-viewer.md).

| Brique | État | Ce document |
|---|---|---|
| Worker ML | bouchon (valeurs en dur) | remplacé par les fixtures |
| Backend .NET | routes `outputs` **non écrites** ([plan §5.4](plan-implementation-segmentation.md)) | remplacé par `fixture_server.py` |
| Frontend | `/viewer — à build_dataset`, aucune dépendance d'imagerie | **c'est ce qu'on branche** |

---

## 1. Produire les fixtures

```bash
ml/tools/.venv/bin/pip install -r ml/tools/requirements.txt
ml/tools/.venv/bin/jupyter lab ml/notebooks/     # exécuter 03-sorties-et-contrat.ipynb
```

Le notebook écrit un lot sous `$DEEPBRIDGE_DATA_ROOT/outputs/<analysis_id>/`. Il n'y a rien
d'inventé dans les images : la série est `20120611_TSA`, l'une des quatre déjà listées dans
`DICOM_SERIES` (`frontend/src/app/analysis/page.tsx`). **Seule l'identité du patient est
fictive** — aucune jointure image ↔ dossier clinique n'existe dans les données du CHU.

| Fichier | Ce que le frontend en fait |
|---|---|
| `analysis.json` | source des chiffres (traduit par le serveur, voir §3) |
| `preview_points.png` | les trois diamètres, montrés là où ils sont pris — **l'écran principal** |
| `preview_profile.png` | courbe de diamètre le long de l'artère |
| `preview_coronal.png` | vue d'ensemble de la segmentation |
| `report.md` / `report.html` | compte-rendu médecin (le HTML est autonome, images incluses) |
| `carotid_seg.dcm` | masque pour cornerstone3d (§5) |
| `diameter_profile.json` | de quoi tracer la courbe côté client plutôt que d'afficher le PNG |
| `mask_*.nii.gz` | **pas pour le frontend** — format de travail du ML |

## 2. Lancer le serveur de fixtures

```bash
ml/tools/.venv/bin/python ml/tools/fixture_server.py            # http://localhost:8000
```

puis, dans `frontend/` :

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

`api.ts` lit déjà `NEXT_PUBLIC_API_URL` : **aucune modification du code n'est nécessaire pour
que les écrans existants s'affichent.** Vérifié dans un navigateur : recherche patient →
« Martine DUPONT (fictive) », sélection de la série, `Lancer l'analyse`, et l'écran de
résultat affiche « Carotide droite 12 % — Mild », mesure réellement calculée sur la série
`20120611_TSA`. Le serveur est un outil de développement — CORS ouvert, aucune
authentification, aucune écriture. Il ne doit jamais tourner ailleurs.

> Keycloak n'a pas besoin de tourner : `KeycloakProvider` attrape l'échec d'init et rend
> quand même l'application. En revanche `npm install` est nécessaire — `keycloak-js`
> manquait dans `node_modules`, et sans lui la page renvoie une 500. Pour travailler *avec*
> l'authentification, les identifiants sont dans [`comptes-de-test.md`](comptes-de-test.md).
>
> **Si Keycloak tourne quand même** (par exemple parce que la pile Docker est démarrée),
> il faut le rendre injoignable pour le frontend de développement, sinon toute page part
> sur son écran de connexion :
>
> ```bash
> NEXT_PUBLIC_API_URL=http://127.0.0.1:8010 \
> NEXT_PUBLIC_KEYCLOAK_URL=http://keycloak.invalid \
>   npm run dev
> ```
>
> Un port autre que 8000 est utile quand la pile Docker occupe déjà celui-ci : `localhost`
> se résout d'abord en IPv6, où Docker écoute, et les requêtes n'atteindraient jamais le
> serveur de fixtures — d'où `--port 8010` et `127.0.0.1` plutôt que `localhost`.

| Route | Rend |
|---|---|
| `GET /patients/`, `/patients/{id}` | le patient fictif |
| `GET /analysis/{id}`, `/analysis/patient/{id}` | `AnalysisResponse` |
| `GET /analysis/{id}/outputs` | la liste des fichiers |
| `GET /analysis/{id}/outputs/{fichier}` | le fichier (gzip si demandé) |
| `GET /dataset/series` | les séries TSA extraites, avec leur `series_instance_uid` |
| `GET /dataset/series/{id}/files` | l'index des coupes : nom, SOP UID, position `z` |
| `GET /dataset/files/<étude>/<série>/<coupe>.dcm` | une coupe, pour `wadouri:` |

L'index des coupes existe parce que le navigateur ne peut déduire **ni** l'ordre
d'empilement — les fichiers s'appellent `<préfixe>.<n>.dcm`, dont le tri lexicographique
donne `.1, .10, .100` — **ni** le `SeriesInstanceUID`, car le nom du répertoire de série
en porte un autre (`1.2.840.113619…` contre `2.16.840.1.113669…`). Sans lui, aucun DICOM
SEG ne pourrait être rattaché à ses coupes source. `AnalysisResponse` porte pour la même
raison un champ `source_series_uid` : le viewer ouvre alors la série que l'analyse a
réellement traitée, et non la première du catalogue.

## 3. Le piège : deux formes de données, pas une

`analysis.json` est le payload **du worker**. Ce n'est *pas* ce que reçoit le frontend.

```
worker  --AnalysisResult-->  backend  --AnalysisDto dans {success,data}-->  frontend
```

`fetchAPI` (dans `api.ts`) déballe `json.data` et **lève une erreur si `success` est absent**.
Un `fetch` direct sur `analysis.json` casserait donc, alors même que le fichier est correct.
`fixture_server.py` fait la traduction : il ajoute `id`, `patient_id`, `status`, `created_at`,
les champs du dossier chirurgical (tous nuls, faute de jointure) et l'enveloppe.

## 4. Étape 1 — les écrans, sans bibliothèque d'imagerie

Deux ajouts à `frontend/src/services/api.ts` :

```ts
export interface AnalysisArtifact {
  name: string;                                   // "preview_points.png"
  kind: "dicom_seg" | "mask" | "preview" | "profile" | "report";
  bytes: number;
  url: string;                                    // "/analysis/{id}/outputs/{name}"
}

// à ajouter à AnalysisResponse :
//   warnings: string[];
//   artifacts: AnalysisArtifact[];

getAnalysisOutputs(id: string): Promise<AnalysisArtifact[]> {
  return fetchAPI<AnalysisArtifact[]>(`/analysis/${id}/outputs`);
},
```

Les images se servent alors directement — ce sont des URL, pas du JSON :

```tsx
const base = process.env.NEXT_PUBLIC_API_URL;
{artifacts.filter(a => a.kind === "preview").map(a => (
  <img key={a.name} src={`${base}${a.url}`} alt={a.name} className="rounded-xl border" />
))}
```

### Trois défauts observés sur l'écran actuel

Ce ne sont pas des hypothèses : voici ce qu'affiche `analysis/page.tsx` **aujourd'hui**,
branché sur ces fixtures.

| Observé | Pourquoi c'est grave | À faire |
|---|---|---|
| La carotide **gauche disparaît** de l'écran. `left_carotid` vaut `null`, la carte n'est pas rendue, et rien ne dit qu'un côté a été refusé. | Le médecin lit « analyse terminée » avec un seul côté et n'a aucune raison de soupçonner qu'il manque quelque chose. Un côté non mesuré ressemble à un côté sain. | Donner un état vide à `StenosisGauge` : « mesure non recevable » + la raison. Jamais `0 %`, jamais une carte absente. |
| Les **2 `warnings` ne sont affichés nulle part.** Leur seule trace est la fin de la phrase de recommandation : « sur un seul côté mesurable ». | C'est précisément là que la machine dit ce qu'elle refuse d'affirmer — masque interrompu à la bifurcation, diamètre au plancher de résolution. | Un bloc d'avertissements visible sans dérouler, au-dessus des chiffres. |
| « **84 % Probabilité de succès opératoire** » s'affiche comme un pronostic. | Aucun modèle de risque n'est entraîné : c'est une valeur de remplissage du bouchon. Affichée telle quelle, c'est un faux pronostic sur un écran clinique. | La marquer comme provisoire, ou ne pas l'afficher tant qu'aucun modèle ne la produit. |

Et deux absences, simplement parce que l'écran ne connaît pas encore les sorties : **aucune
image** (les trois `preview_*.png` existent), et le compte-rendu affiche `"Voir report.md"`
au lieu du rapport. C'est ce que débloque `getAnalysisOutputs`.

## 5. Étape 2 — la visionneuse cornerstone3d

```bash
npm i @cornerstonejs/core @cornerstonejs/dicom-image-loader @cornerstonejs/adapters dcmjs
```

```ts
import { adaptersSEG } from "@cornerstonejs/adapters";

// 1. la série source : une imageId par coupe, servie par /dataset/files/...
const serie = await fetch(`${base}/dataset/series`).then(r => r.json())
                    .then(j => j.data.find((s: any) => s.id === "20120611_TSA"));
const imageIds = coupes.map(f => `wadouri:${base}${serie.files_url}/${f}`);

// 2. le masque, aligné par le fichier lui-même
const seg = await fetch(`${base}/analysis/${id}/outputs/carotid_seg.dcm`)
                  .then(r => r.arrayBuffer());
const { labelmapBufferArray } = await adaptersSEG.Cornerstone3D.Segmentation
        .generateToolState(imageIds, seg, cornerstone.metaData);
// segment 1 = carotide DROITE du patient, segment 2 = gauche
```

**Pourquoi un DICOM SEG et pas les `.nii.gz`.** Le masque ne couvre que le **cou recadré**,
pas la série entière : en NIfTI, il faudrait transporter l'origine z, l'espacement et
l'orientation à côté, puis refaire le calage en TypeScript — une occasion d'inverser la
gauche et la droite du patient. Le SEG référence le `SOPInstanceUID` de chaque coupe source :
l'alignement voyage **dans le fichier**, y compris pour un masque partiel.

Quatre points à ne pas découvrir en route :

- **Demander gzip.** 34 Mo bruts, ~0,08 Mo compressés. `fetch` envoie `Accept-Encoding` tout
  seul, mais la route backend devra le servir — c'est écrit au plan §5.4.
- **Le masque ne couvre pas toute la série.** Les coupes hors du cou n'ont simplement pas de
  frame : c'est normal, pas un chargement incomplet.
- **Côté = côté du patient, pas côté de l'écran.** Sur ces séries, la gauche du patient est à
  droite de l'image. Le nom du segment fait foi.
- **Le vrai but du labelmap n'est pas l'affichage** : c'est de pouvoir **corriger le contour à
  la bifurcation**, là où le modèle décroche (notebook 02 §4.1), et d'exporter la correction.
  Ce sont les pseudo-labels dont dépend le finetuning ([plan §5.5](plan-implementation-segmentation.md)).

## 6. Passer du serveur de fixtures au vrai backend

Rien à changer côté frontend : mêmes routes, mêmes formes. Côté backend il reste à écrire
`GET /analysis/{id}/outputs` et `GET /analysis/{id}/outputs/{fichier}` avec
`RequireAuthorization()`, une liste blanche d'extensions (`Path.GetFileName` + extension) et
la compression. Côté worker, deux évolutions du contrat sont attendues et documentées au
[notebook 03 §4](../ml/notebooks/README.md) : carotides en `Optional`, et le bloc `artifacts`.

Tant que ce n'est pas fait, le serveur de fixtures **est** la spécification exécutable.
