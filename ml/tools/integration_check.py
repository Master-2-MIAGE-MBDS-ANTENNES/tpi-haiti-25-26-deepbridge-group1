#!/usr/bin/env python3
"""Contrôle d'intégration : les services de la stack se parlent-ils vraiment ?

Ce script ne mesure rien de médical. Il répond à une question que les tests unitaires ne
posent pas : **une fois les conteneurs debout, le contrat tient-il de bout en bout ?**
`ml/tests/` exerce le code sans réseau ni disque, ce qui est bien ; mais un chemin monté
au mauvais endroit, une route absente ou un adaptateur jamais branché passent tous les
tests unitaires du monde.

Chaque contrôle énonce **ce qu'il attend**, pour qu'un échec se lise sans ouvrir le code.
Un échec n'est donc pas forcément une panne : c'est souvent une ligne encore ouverte de
[`docs/feuille-de-route.md`](../../docs/feuille-de-route.md). Quand les contrôles passent
tous, l'item 1 du sujet est fait.

Deux partis pris :

* **Bibliothèque standard seulement.** Aucune dépendance, donc il tourne avec n'importe
  quel `python3` — sans le venv de `tools/`, et depuis une CI qui n'installerait rien.
* **Il pilote les conteneurs par `docker exec`.** Le worker ML n'est pas publié sur
  l'hôte (`expose`, pas `ports`) : le joindre depuis le réseau Compose est la seule façon
  de le tester tel qu'il est déployé, plutôt que de percer un port pour la circonstance.

Le contrôle de bout en bout crée une analyse en base et **la supprime ensuite** : le
script doit pouvoir se rejouer sans laisser de traces.

    python3 ml/tools/integration_check.py
    python3 ml/tools/integration_check.py --api http://localhost:8010
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

DEFAULT_API = "http://localhost:8000"
DEFAULT_KEYCLOAK = "http://localhost:9090"
# Noms fixés par `name: backend` en tête de infra/docker-compose.yml.
ML_CONTAINER = "backend-ml-1"
API_CONTAINER = "backend-api-1"
DB_CONTAINER = "backend-postgres-1"
# Compte de développement créé par l'import du realm — voir docs/comptes-de-test.md.
TEST_USER, TEST_PASSWORD = "doctor", "Doctor@1234"


class Report:
    """Le compte rendu. Il retient les échecs pour les redire à la fin, groupés."""

    def __init__(self) -> None:
        self.failures: list[str] = []
        self.total = 0

    def check(self, passed: bool, title: str, detail: str = "") -> bool:
        self.total += 1
        if not passed:
            self.failures.append(title)
        print(f"  {'OK   ' if passed else 'ÉCHEC'} {title}" + (f" — {detail}" if detail else ""))
        return passed

    def section(self, title: str) -> None:
        print(f"\n{title}")


# ── Accès aux services ───────────────────────────────────────────────────────

def http(api: str, path: str, token: str | None = None,
         body: dict | None = None) -> tuple[int, str]:
    """(code, corps). Un service injoignable rend 0 plutôt que de lever : l'absence de
    réponse est un résultat de contrôle, pas une panne du script."""
    request = urllib.request.Request(
        api + path,
        method="POST" if body else "GET",
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json",
                 **({"Authorization": "Bearer " + token} if token else {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()
    except OSError as exc:
        return 0, str(exc)


def in_container(container: str, command: str) -> str:
    """Une commande shell dans un conteneur. Rend la sortie, vide si elle échoue."""
    done = subprocess.run(["docker", "exec", container, "sh", "-c", command],
                          capture_output=True, text=True)
    return done.stdout.strip()


def python_in_worker(script: str) -> str:
    """Un script Python dans le conteneur ml — le worker n'écoute que sur son réseau."""
    done = subprocess.run(["docker", "exec", "-i", ML_CONTAINER, "python", "-"],
                          input=script, capture_output=True, text=True)
    return (done.stdout or done.stderr).strip()


def worker_analyze(dicom_path: str, variant: str = "base") -> tuple[int, dict]:
    """POST /analyze depuis l'intérieur du conteneur. (code, réponse décodée)."""
    output = python_in_worker(f"""
import json, urllib.request, urllib.error
body = json.dumps({json.dumps({"analysis_id": "integration-check",
                               "dicom_path": dicom_path,
                               "model_variant": variant})}).encode()
request = urllib.request.Request("http://localhost:8000/analyze", data=body,
                                 headers={{"Content-Type": "application/json"}})
try:
    print(200, urllib.request.urlopen(request).read().decode())
except urllib.error.HTTPError as exc:
    print(exc.code, exc.read().decode())
""")
    code, _, raw = output.partition(" ")
    try:
        return int(code), json.loads(raw)
    except ValueError:
        return 0, {"sortie": output[:200]}


def get_token(keycloak: str) -> str | None:
    data = (f"client_id=deepbridge-frontend&username={TEST_USER}"
            f"&password={TEST_PASSWORD}&grant_type=password").encode()
    request = urllib.request.Request(
        f"{keycloak}/realms/deepbridge/protocol/openid-connect/token", data=data)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response).get("access_token")
    except OSError:
        return None


def delete_analysis(analysis_id: str) -> bool:
    """Retire la ligne créée par le contrôle. Il n'existe pas de `DELETE /analysis`, et
    en ajouter un pour les besoins d'un script serait le pire des raisons d'ouvrir une
    route : on passe donc par la base, sur cet identifiant et lui seul."""
    done = subprocess.run(
        ["docker", "exec", DB_CONTAINER, "psql", "-U", "deepbridge", "-d", "deepbridge",
         "-c", f"DELETE FROM analyses WHERE id = '{analysis_id}';"],
        capture_output=True, text=True)
    return done.returncode == 0


# ── Les contrôles ────────────────────────────────────────────────────────────

def check_services(report: Report, api: str) -> None:
    report.section("1. Services debout")
    code, body = http(api, "/health")
    report.check(code == 200 and "connected" in body,
                 "API /health répond et la base est jointe", f"HTTP {code}")
    health = python_in_worker(
        "import urllib.request;"
        "print(urllib.request.urlopen('http://localhost:8000/health').read().decode())")
    report.check(health.startswith('{"status":"ok"'), "worker ML /health", health[:80])


def check_auth(report: Report, api: str, token: str | None) -> None:
    report.section("2. Authentification")
    report.check(token is not None, f"Keycloak délivre un jeton pour `{TEST_USER}`")
    report.check(http(api, "/patients/")[0] == 401, "route protégée sans jeton -> 401")
    if not token:
        return
    report.check(http(api, "/patients/?skip=0&limit=1", token)[0] == 200,
                 "route protégée avec jeton -> 200")
    # `skip` et `limit` sont déclarés `int` non-nullables SANS valeur par défaut : les
    # omettre fait rejeter la requête avant d'entrer dans la route, où `if (limit <= 0)
    # limit = 20;` est donc du code mort. Le frontend passe toujours les deux, ce qui
    # masque le défaut — d'où ce contrôle.
    code = http(api, "/patients/", token)[0]
    report.check(code == 200, "/patients/ SANS paramètres -> 200 (défauts skip/limit)",
                 f"HTTP {code}")


def check_mounts(report: Report) -> str:
    """Rend le chemin d'une série réelle, vide s'il n'y en a pas."""
    report.section("3. Montages /data — les mêmes chemins des deux côtés")
    # La série la plus fournie, et non la première venue : `scan/` contient aussi des
    # comptes rendus et des topogrammes à quelques instances. Le jour où la chaîne réelle
    # sera branchée, mesurer un topogramme ferait échouer le contrôle pour une raison qui
    # n'a rien à voir avec l'intégration.
    find = ("for d in /data/dataset/scan/*/*/; do echo \"$(ls -1 \"$d\" | wc -l) $d\"; done "
            "| sort -rn | head -1 | cut -d' ' -f2- | sed 's:/*$::'")
    from_ml, from_api = in_container(ML_CONTAINER, find), in_container(API_CONTAINER, find)
    # C'est LE pari d'architecture : `analyses.dicom_path` est écrit par l'API et relu par
    # le worker. S'ils ne désignent pas le même fichier, tout le reste est du hasard.
    report.check(bool(from_ml) and from_ml == from_api,
                 "une série porte le MÊME chemin dans api et dans ml",
                 from_ml or "aucune série extraite sous /data/dataset/scan")
    report.check(
        in_container(ML_CONTAINER,
                     "touch /data/outputs/.probe && rm /data/outputs/.probe && echo ok") == "ok",
        "le worker peut écrire dans /data/outputs")
    report.check(in_container(ML_CONTAINER, "ls -d /data/derived 2>/dev/null && echo ok").endswith("ok"),
                 "/data/derived est monté (cache de masques de l'adaptateur réel)")
    return from_ml


def check_worker_contract(report: Report, series_path: str) -> None:
    report.section("4. Contrat du worker")
    if series_path:
        code, result = worker_analyze(series_path, variant="finetuned")
        warnings = result.get("warnings", [])
        report.check(code == 200 and bool(result.get("right_carotid")),
                     "POST /analyze rend deux carotides", f"HTTP {code}")
        # Un repli silencieux afficherait deux colonnes identiques dans la vue comparée
        # sans que personne ne comprenne pourquoi. Il doit être dit.
        report.check(result.get("model_requested") == "finetuned"
                     and result.get("model_used") == "base"
                     and any("finetun" in w for w in warnings),
                     "repli de modèle ANNONCÉ (finetuned -> base, avec avertissement)")
        stub = [w for w in warnings if "BOUCHON" in w]
        report.check(not stub, "les diamètres viennent du DICOM, pas du bouchon",
                     stub[0][:110] if stub else "")
    code, _ = worker_analyze("/data/dataset/scan/CE_CHEMIN_N_EXISTE_PAS")
    report.check(code == 422, "le worker REFUSE un chemin inexistant (422)", f"a rendu {code}")


def check_frontend_routes(report: Report, api: str, token: str | None) -> None:
    report.section("5. Routes attendues par le frontend")
    for route in ("/dataset/series", "/segment/status"):
        code, _ = http(api, route, token)
        report.check(code != 404, f"GET {route} existe", f"HTTP {code}")


def check_end_to_end(report: Report, api: str, token: str | None, series_path: str) -> None:
    report.section("6. Bout en bout : l'API appelle-t-elle le worker ?")
    if not (token and series_path):
        report.check(False, "contrôle de bout en bout exécutable",
                     "il manque un jeton ou une série extraite")
        return

    patient_id = json.loads(http(api, "/patients/?skip=0&limit=1", token)[1])["data"][0]["id"]
    code, body = http(api, "/analysis/", token,
                      {"patient_id": patient_id, "dicom_path": series_path,
                       "model_variant": "base"})
    analysis_id = json.loads(body).get("data", {}).get("id") if code == 201 else None
    if not report.check(analysis_id is not None, "POST /analysis accepté", f"HTTP {code}"):
        return

    # Une analyse réelle tient environ trois minutes : segmentation TotalSegmentator sur
    # les deux carotides. Attendre 60 s sortait de la boucle sur `running`, et le contrôle
    # ci-dessous passait alors À VIDE — un rapport encore vide ne contient pas « simulés ».
    # La marge reste sous le `client.Timeout` de 10 min du MlWorkerAnalysisEngine.
    analysis: dict = {}
    limite = time.monotonic() + 400
    while time.monotonic() < limite:
        analysis = json.loads(http(api, f"/analysis/{analysis_id}", token)[1])["data"]
        if analysis["status"] in ("completed", "failed"):
            break
        time.sleep(5)

    # `MockAnalysisEngine` signe son rapport ; c'est le seul discriminant fiable, les
    # valeurs du bouchon .NET et celles du bouchon Python étant volontairement proches.
    report.check(analysis.get("status") == "completed"
                 and "simulés" not in (analysis.get("llm_report") or ""),
                 "le résultat vient du worker ML, pas de MockAnalysisEngine",
                 f"statut {analysis.get('status')}")
    report.check("warnings" in analysis,
                 "la réponse de l'API porte le champ `warnings`",
                 "sans lui, un repli sur le bouchon est invisible à l'écran")
    # Testée ici et non plus haut : sur un identifiant inconnu, un 404 ne distingue pas
    # « route absente » de « analyse inconnue ».
    code, corps = http(api, f"/analysis/{analysis_id}/outputs", token)
    report.check(code == 200, "GET /analysis/{id}/outputs rend le lot de sorties", f"HTTP {code}")

    # La liste blanche `KindOf` compare des noms EXACTS. Un fichier que le lot produit mais
    # qu'elle ne connaît pas existe sur le disque et reste INVISIBLE — la même règle sert à
    # lister et à télécharger. C'est arrivé à `carotid_seg.rev1.dcm`. On compare donc ce que
    # le worker a écrit à ce que l'API veut bien montrer, plutôt que de relire la liste.
    ecrits = set(in_container(
        ML_CONTAINER,
        f"ls -1 /data/outputs/{analysis['patient_id']}/analyses/{analysis_id}/ 2>/dev/null").split())
    servis = {a["name"] for a in json.loads(corps).get("data", [])} if code == 200 else set()
    # `analysis.json` est volontairement retenu : c'est le payload rendu au backend, pas un
    # artefact destiné au client (voir AnalysisOutputEndpoints).
    manquants = ecrits - servis - {"analysis.json"}
    detail = (f"invisibles : {sorted(manquants)}" if manquants
              else f"{len(ecrits)} fichier(s) écrit(s), tous listés" if ecrits
              else "aucun lot écrit sur le disque pour cette analyse")
    report.check(bool(ecrits) and not manquants,
                 "tout fichier écrit par le lot est LISTÉ par /outputs", detail)

    if not delete_analysis(analysis_id):
        print(f"     (analyse {analysis_id} NON supprimée — à retirer à la main)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--keycloak", default=DEFAULT_KEYCLOAK)
    args = parser.parse_args()

    report = Report()
    check_services(report, args.api)
    token = get_token(args.keycloak)
    check_auth(report, args.api, token)
    series_path = check_mounts(report)
    check_worker_contract(report, series_path)
    check_frontend_routes(report, args.api, token)
    check_end_to_end(report, args.api, token, series_path)

    passed = report.total - len(report.failures)
    print(f"\n{passed}/{report.total} contrôles passent")
    for title in report.failures:
        print("  reste à faire :", title)
    return 1 if report.failures else 0


if __name__ == "__main__":
    sys.exit(main())
