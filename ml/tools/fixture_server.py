#!/usr/bin/env python3
"""Sert les fixtures d'analyse au frontend, sans backend .NET ni worker ML.

    ml/tools/.venv/bin/python ml/tools/fixture_server.py          # http://localhost:8000
    NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev         # dans frontend/

Le lot produit par le notebook 03 contient le payload **du worker**. Le frontend, lui,
attend la forme **du backend** : `AnalysisDto` en snake_case, enveloppé dans
`{success, status, message, data}` (cf. `fetchAPI` dans `frontend/src/services/api.ts`).
Ce serveur fait exactement cette traduction — et rien d'autre.

Routes servies :

| Route | Rend |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `GET /patients/` , `/patients/{id}` | le patient **fictif** du lot |
| `GET /analysis/patient/{id}` , `/analysis/{id}` | `AnalysisResponse` |
| `GET /analysis/{id}/outputs` | la liste `artifacts` |
| `GET /analysis/{id}/outputs/{fichier}` | le fichier (gzip si le client l'accepte) |
| `GET /segment/status` | relais vers le worker ML : MedSAM2 est-il installé ? |
| `GET /dataset/series` | les séries TSA extraites, pour la visionneuse |
| `GET /dataset/series/{id}/files` | l'index des coupes : nom, SOP UID, position z |
| `GET /dataset/files/<étude>/<série>/<fichier>.dcm` | une coupe, pour `wadouri:` |

**C'est un outil de développement.** Aucune authentification, CORS ouvert, aucune écriture :
il ne doit jamais tourner ailleurs que sur un poste de développement.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import mimetypes
import os
import pathlib
import re
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import common

# Index des coupes, par identifiant de série. Lire 1355 en-têtes DICOM prend quelques
# secondes : sans ce cache, chaque ouverture du viewer les relirait.
_INDEX: dict[str, dict] = {}
_UID: dict[str, str | None] = {}      # répertoire de série -> SeriesInstanceUID
_SEG_UID: dict[str, str | None] = {}  # analyse -> SeriesInstanceUID référencé par son SEG
_OUTPUTS: pathlib.Path | None = None  # renseigné par main()


def source_series(analysis_id: str) -> str | None:
    """SeriesInstanceUID de la série sur laquelle l'analyse a porté.

    Lu dans le `ReferencedSeriesSequence` du DICOM SEG produit par le lot. Le vrai
    backend n'a pas à faire cette lecture : il reçoit `dicom_path` dans la demande.
    """
    if analysis_id in _SEG_UID:
        return _SEG_UID[analysis_id]
    uid = None
    if _OUTPUTS is not None:
        seg = _OUTPUTS / analysis_id / "carotid_seg.dcm"
        if seg.exists():
            try:
                import pydicom
                d = pydicom.dcmread(seg, stop_before_pixels=True)
                uid = str(d.ReferencedSeriesSequence[0].SeriesInstanceUID)
            except Exception:
                uid = None
    _SEG_UID[analysis_id] = uid
    return uid

# Liste blanche d'extensions — même règle que celle exigée du vrai backend (plan §5.4).
EXTENSIONS = {".dcm", ".gz", ".png", ".json", ".md", ".html"}
TYPES = {".dcm": "application/dicom", ".nii.gz": "application/gzip"}

HTTP_STATUS = {200: "OK", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}


def enveloppe(data, status=200, message="OK") -> bytes:
    """La forme qu'attend `fetchAPI` : sans elle, le frontend lève « Erreur API »."""
    return json.dumps({"success": status < 400, "status": status, "message": message,
                       "data": data}, ensure_ascii=False).encode()


def analysis_response(payload: dict, patient_id: str) -> dict:
    """Traduit le payload du worker en `AnalysisResponse` (forme backend).

    Les champs du dossier chirurgical sont nuls : ils viennent de l'Excel, et aucune
    jointure image ↔ clinique n'existe (notebook 01).
    """
    empty = {c: None for c in (
        "intervention_date", "surgical_technique", "shunt_used", "arteriography",
        "re_intervention", "anomaly", "anomaly_note", "neurological_complication",
        "ait_avc", "cardiac_complication", "complication_at30_days", "surgery_start_time",
        "surgery_end_time", "clamping_duration_minutes", "hematoma", "procedure_codes",
        "surgery_comments")}
    return {
        "id": payload["analysis_id"],
        "patient_id": patient_id,
        "status": "completed",
        "model_variant": payload["model_used"],
        "right_carotid": payload["right_carotid"],
        "left_carotid": payload["left_carotid"],
        "success_probability": payload["success_probability"],
        "complication_risk": payload["complication_risk"],
        "recommendation": payload["recommendation"],
        "recommendation_rationale": payload["recommendation_rationale"],
        "llm_report": payload["llm_report"],
        "created_at": "2026-08-20T09:00:00.0000000Z",
        "completed_at": "2026-08-20T09:04:12.0000000Z",
        # Proposition d'extension (notebook 03 §4) : sans elle le frontend devrait deviner
        # les noms de fichiers produits par l'analyse.
        "warnings": payload["warnings"],
        "artifacts": payload["artifacts"],
        # Le lot du worker ne nomme pas sa série source ; le DICOM SEG, lui, la
        # référence par SeriesInstanceUID. Sans ce champ le frontend ouvrirait le
        # viewer sur une série au hasard. Le vrai backend, qui reçoit `dicom_path`
        # dans la demande d'analyse, le connaît sans avoir à le déduire.
        "source_series_uid": source_series(payload["analysis_id"]),
        **empty,
    }


class Handler(BaseHTTPRequestHandler):
    outputs_root: pathlib.Path
    dataset_root: pathlib.Path
    patient: dict

    def log_message(self, fmt, *args):
        print(f"  {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")

    # ── réponses ─────────────────────────────────────────────────────────────
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")

    def _json(self, data, status=200, message="OK"):
        body = enveloppe(data, status, message)
        self.send_response(status, HTTP_STATUS.get(status, "OK"))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: pathlib.Path):
        body = path.read_bytes()
        suffixe = "".join(path.suffixes[-2:]) if path.name.endswith(".nii.gz") else path.suffix
        mime_type = TYPES.get(suffixe) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        headers = [("Content-Type", mime_type)]
        # Le DICOM SEG fait 34 Mo bruts et ~0,08 Mo gzippé : sans cette ligne, chaque
        # ouverture de la visionneuse transfère 34 Mo.
        if "gzip" in self.headers.get("Accept-Encoding", "") and suffixe not in (".gz", ".png"):
            body = gzip.compress(body, 6)
            headers.append(("Content-Encoding", "gzip"))
        self.send_response(200, "OK")
        for key, value in headers:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_POST(self):
        """`POST /analysis/` — le frontend lance une analyse ; on rend la fixture.

        Elle revient directement en `completed` : rejouer une vraie inférence prendrait des
        minutes et ce serveur ne calcule rien. Pour éprouver l'écran de progression, il faut
        le vrai worker.
        """
        path = self.path.split("?")[0].rstrip("/") or "/"
        taille = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(taille) if taille else b"{}"
        m = re.fullmatch(r"/analysis/([^/]+)/outputs/revision", path)
        if m:
            return self._revision(m.group(1), body)
        if path != "/analysis":
            return self._json(None, 404, f"Route inconnue : {path}")
        payloads = self._payloads()
        if not payloads:
            return self._json(None, 404, "Aucune fixture — exécuter le notebook 03")
        try:
            request = json.loads(body)
        except json.JSONDecodeError:
            request = {}
        response = analysis_response(payloads[0], request.get("patient_id", self.patient["id"]))
        # La variante demandée est répercutée telle quelle : le lot n'existe qu'en 'base',
        # et prétendre servir un modèle finetuné qui n'existe pas serait le mensonge que
        # `resolve_model` évite déjà côté worker.
        if request.get("model_variant") not in (None, "base"):
            response["warnings"] = ([f"Fixture 'base' servie pour la variante "
                                    f"'{request['model_variant']}' — aucun lot finetuné."]
                                   + response["warnings"])
        self._json(response)

    # ── routage ──────────────────────────────────────────────────────────────
    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/") or "/"

        if path in ("/health", "/"):
            return self._json({"status": "ok", "fixtures": True})

        # Relais vers le worker ML. Le frontend ne parle qu'à une seule origine : le
        # worker tourne sur un autre port et n'a pas de CORS. C'est aussi ce que fera
        # le backend .NET en production, qui relaie déjà /analyze de la même façon.
        if path == "/segment/status":
            return self._json(self._worker("/segment/status"))

        if path == "/patients":
            return self._json([self.patient])
        if path.startswith("/patients/"):
            return self._json(self.patient)

        if path == "/dataset/series":
            return self._json(self._series())
        m = re.fullmatch(r"/dataset/series/([^/]+)/files", path)
        if m:
            return self._series_index(m.group(1))
        if path.startswith("/dataset/files/"):
            return self._slice(path[len("/dataset/files/"):])

        m = re.fullmatch(r"/analysis/patient/([^/]+)", path)
        if m:
            return self._json([analysis_response(c, self.patient["id"])
                               for c in self._payloads()])

        m = re.fullmatch(r"/analysis/([^/]+)(?:/outputs(?:/(.+))?)?", path)
        if m:
            analysis_id, file = m.group(1), m.group(2)
            folder = self.outputs_root / analysis_id
            payload_json = folder / "analysis.json"
            if not payload_json.exists():
                return self._json(None, 404, f"Analyse {analysis_id} absente des fixtures")
            payload = json.loads(payload_json.read_text())

            if "/outputs" not in path:
                return self._json(analysis_response(payload, self.patient["id"]))
            if file is None:
                return self._json(payload["artifacts"])

            name = pathlib.PurePath(file).name          # jamais le chemin du client
            cible = folder / name
            if pathlib.PurePath(name).suffix not in EXTENSIONS or not cible.is_file():
                return self._json(None, 404, f"Fichier refusé ou absent : {name}")
            return self._file(cible)

        self._json(None, 404, f"Route inconnue : {path}")

    # ── données ──────────────────────────────────────────────────────────────
    def _payloads(self) -> list[dict]:
        return [json.loads(f.read_text())
                for f in sorted(self.outputs_root.glob("*/analysis.json"))]

    def _series(self) -> list[dict]:
        import csv
        manifeste = self.dataset_root / "manifest.csv"
        if not manifeste.exists():
            return []
        out = []
        with manifeste.open() as fh:
            for row in csv.DictReader(fh):
                if row["is_tsa"] != "True":
                    continue
                rel = f"{row['study_folder']}/{row['series_uid']}"
                if not (self.dataset_root / "scan" / rel).is_dir():
                    continue          # au manifeste mais pas extraite
                out.append({
                    "id": f"{row['study_date']}_{row['series_description'].replace(' ', '')}",
                    "series_instance_uid": self._series_uid(rel),
                    "label": f"CHU Nice — {row['series_description']}, "
                             f"examen du {row['study_date'][6:]}/{row['study_date'][4:6]}/"
                             f"{row['study_date'][:4]}",
                    "path": f"/data/dataset/scan/{rel}",
                    "files_url": f"/dataset/files/{rel}",
                    "n_slices": int(row["n_slices"]),
                })
        return out

    def _worker(self, path: str) -> dict:
        """Interroge le worker ML, ou explique pourquoi il ne répond pas. On ne renvoie
        jamais un `available: true` par défaut : mieux vaut un bouton éteint qu'un
        bouton qui promet MedSAM2 et rend une erreur au premier clic."""
        import urllib.error
        import urllib.request
        base = os.environ.get("DEEPBRIDGE_ML_URL", "http://127.0.0.1:8001")
        try:
            with urllib.request.urlopen(base + path, timeout=2) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            return {"available": False, "reason": f"worker ML : HTTP {e.code}"}
        except Exception as e:
            return {"available": False,
                    "reason": f"worker ML injoignable sur {base} ({type(e).__name__})"}

    def _series_uid(self, rel: str) -> str | None:
        """SeriesInstanceUID lu dans la première coupe. Le nom du répertoire porte un
        AUTRE identifiant (`1.2.840.113619…` contre `2.16.840.1.113669…`) : sans cette
        lecture, rien ne relierait un DICOM SEG à sa série source."""
        if rel in _UID:
            return _UID[rel]
        try:
            import pydicom
        except ImportError:
            return None
        folder = self.dataset_root / "scan" / rel
        f = next(iter(sorted(folder.glob("*.dcm"))), None)
        uid = None
        if f is not None:
            try:
                uid = str(pydicom.dcmread(f, stop_before_pixels=True,
                                          specific_tags=["SeriesInstanceUID"]).SeriesInstanceUID)
            except Exception:
                uid = None
        _UID[rel] = uid
        return uid

    def _revision(self, analysis_id: str, body: bytes):
        """Relaie une révision de masque au worker, comme le fait l'API .NET.

        Ce serveur existe pour que le frontend s'éprouve sans la pile .NET. Le volet
        navigateur de B2 — dessiner puis exporter — n'a pas d'autre banc d'essai : c'est
        d'ici que viennent les coupes de la visionneuse.

        La série n'est PAS devinée : elle est lue dans le SEG lui-même, qui référence son
        `SeriesInstanceUID`. Choisir « la série la plus probable » mesurerait le masque
        d'un examen sur les coupes d'un autre, et rendrait un NASCET plausible.
        """
        import email.parser
        import email.policy

        entete = f'Content-Type: {self.headers.get("Content-Type", "")}\r\n\r\n'.encode()
        message = email.parser.BytesParser(policy=email.policy.default).parsebytes(entete + body)
        seg_bytes = next((part.get_payload(decode=True) for part in message.iter_parts()
                          if part.get_param("name", header="content-disposition") == "seg"), None)
        if not seg_bytes:
            return self._json(None, 422, "Aucun masque dans la requête (champ `seg`).")

        try:
            import pydicom
            entetes = pydicom.dcmread(io.BytesIO(seg_bytes), stop_before_pixels=True)
            uid = str(entetes.ReferencedSeriesSequence[0].SeriesInstanceUID)
        except Exception as exc:
            return self._json(None, 422, f"Révision illisible : {type(exc).__name__} — {exc}")

        serie = next((s for s in self._series() if s["series_instance_uid"] == uid), None)
        if serie is None:
            return self._json(None, 422, f"Aucune série extraite ne porte l'UID {uid}.")

        boundary = "----fixture" + uuid.uuid4().hex
        champs = {"analysis_id": analysis_id, "patient_id": self.patient["id"],
                  "dicom_path": serie["path"], "author": "fixture-server"}
        corps = b""
        for nom, valeur in champs.items():
            corps += (f"--{boundary}\r\nContent-Disposition: form-data; "
                      f'name="{nom}"\r\n\r\n{valeur}\r\n').encode()
        corps += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"seg\"; "
                  f'filename="carotid_seg.revision.dcm"\r\n'
                  f"Content-Type: application/dicom\r\n\r\n").encode()
        corps += seg_bytes + b"\r\n" + f"--{boundary}--\r\n".encode()

        base = os.environ.get("DEEPBRIDGE_ML_URL", "http://127.0.0.1:8001")
        requete = urllib.request.Request(
            base + "/segment/revision", data=corps, method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(requete, timeout=180) as r:
                return self._json(json.loads(r.read()))
        except urllib.error.HTTPError as e:
            detail = json.loads(e.read() or b"{}").get("detail", f"HTTP {e.code}")
            return self._json(None, e.code, detail)
        except Exception as e:
            return self._json(None, 502, f"worker ML injoignable sur {base} ({type(e).__name__})")

    def _series_index(self, series_id: str):
        """Index des coupes d'une série : nom de fichier, SOP UID, position z.

        Le frontend en a besoin pour DEUX choses qu'il ne peut pas déduire seul :

        1. **L'ordre d'empilement.** Les fichiers s'appellent `<préfixe>.<n>.dcm` et le
           tri lexicographique donne `.1, .10, .100` — les coupes seraient mélangées.
           On trie sur ImagePositionPatient[2], la position réelle, et non sur un
           numéro d'instance auquel il faudrait faire confiance.
        2. **Le rattachement d'un DICOM SEG.** Le SEG référence ses coupes par
           SOPInstanceUID ; le nom du répertoire de série n'est PAS le
           SeriesInstanceUID (ici `1.2.840.113619…` contre `2.16.840.1.113669…`),
           donc aucune correspondance n'est devinable côté navigateur.
        """
        if series_id in _INDEX:
            return self._json(_INDEX[series_id])

        series_ = next((s for s in self._series() if s["id"] == series_id), None)
        if series_ is None:
            return self._json(None, 404, f"Série inconnue : {series_id}")

        rel = series_["files_url"][len("/dataset/files/"):]
        folder = (self.dataset_root / "scan" / rel).resolve()
        racine = (self.dataset_root / "scan").resolve()
        if racine not in folder.parents or not folder.is_dir():
            return self._json(None, 404, f"Série absente du disque : {series_id}")

        try:
            import pydicom
        except ImportError:
            return self._json(None, 500, "pydicom absent — pip install -r ml/tools/requirements.txt")

        slices = []
        uid_of_series = None
        # Le répertoire contient aussi `newPatientNameID.txt` et des `.tmp` : filtrer.
        for f in folder.glob("*.dcm"):
            try:
                d = pydicom.dcmread(f, stop_before_pixels=True, specific_tags=[
                    "SOPInstanceUID", "SeriesInstanceUID", "InstanceNumber",
                    "ImagePositionPatient",
                ])
            except Exception:
                continue
            uid_of_series = uid_of_series or getattr(d, "SeriesInstanceUID", None)
            pos = getattr(d, "ImagePositionPatient", None)
            slices.append({
                "name": f.name,
                "sop_instance_uid": getattr(d, "SOPInstanceUID", None),
                "instance_number": int(getattr(d, "InstanceNumber", 0) or 0),
                "z": float(pos[2]) if pos is not None else None,
            })

        # Tri sur la position réelle quand elle existe, sinon sur le numéro d'instance.
        avec_z = all(c["z"] is not None for c in slices)
        slices.sort(key=(lambda c: c["z"]) if avec_z else (lambda c: c["instance_number"]))

        _INDEX[series_id] = {
            "series_instance_uid": uid_of_series,
            "files_url": series_["files_url"],
            "sorted_by": "z" if avec_z else "instance_number",
            "slices": slices,
        }
        self._json(_INDEX[series_id])

    def _slice(self, rel: str):
        cible = (self.dataset_root / "scan" / rel).resolve()
        racine = (self.dataset_root / "scan").resolve()
        if racine not in cible.parents or cible.suffix != ".dcm" or not cible.is_file():
            return self._json(None, 404, "Coupe refusée ou absente")
        self._file(cible)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--outputs", type=pathlib.Path, default=common.data_root() / "outputs")
    args = ap.parse_args()

    global _OUTPUTS
    _OUTPUTS = args.outputs
    Handler.outputs_root = args.outputs
    Handler.dataset_root = common.dataset_dir()
    Handler.patient = {
        "id": "11111111-1111-4111-8111-111111111111",
        "first_name": "Martine", "last_name": "DUPONT (fictive)",
        "date_of_birth": "1951-04-12", "sex": "F",
        "medical_record_number": "FICTIF-0001", "symptomatic": True,
        "risk_factors": ["hypertension", "tabagisme"],
        "notes": "Patient FICTIF — aucune jointure image / clinique n'existe (notebook 01).",
        "created_at": "2026-08-20T09:00:00.0000000Z",
        "updated_at": "2026-08-20T09:00:00.0000000Z",
    }

    analyses = sorted(p.parent.name for p in args.outputs.glob("*/analysis.json"))
    print(f"fixtures : {args.outputs}")
    print(f"  {len(analyses)} analyse(s) : {', '.join(analyses) or 'AUCUNE — lancer le notebook 03'}")
    print(f"corpus   : {Handler.dataset_root}")
    print(f"\nhttp://localhost:{args.port}   (CORS ouvert, aucune authentification)")
    print(f"  NEXT_PUBLIC_API_URL=http://localhost:{args.port} npm run dev\n")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
