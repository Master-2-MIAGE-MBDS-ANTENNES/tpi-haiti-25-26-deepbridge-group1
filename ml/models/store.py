"""Obtenir et localiser les poids — implémentation du port `WeightStore`.

Télécharge un fichier et le pose au bon endroit ; ne sait rien de ce qu'il contient.

Les poids ne sont jamais versionnés : plusieurs centaines de mégaoctets, et un dépôt n'est
pas un espace de distribution. Ils vivent sous `$DEEPBRIDGE_DATA_ROOT/models/`, monté en
lecture seule sur `/data/models` (docs/decisions.md §5).
"""

from __future__ import annotations

import hashlib
import pathlib
import urllib.error
import urllib.request

from . import registry

CHUNK = 1 << 20


class RepositoryPath(Exception):
    """La destination tombe dans le dépôt Git. On refuse d'y écrire 156 Mo."""


class FileWeightStore:
    """Poids sur disque, sous un répertoire `models/` situé hors du dépôt."""

    def __init__(self, root: pathlib.Path, repo: pathlib.Path | None = None) -> None:
        root = pathlib.Path(root).expanduser().resolve()
        if repo is not None:
            repo = pathlib.Path(repo).resolve()
            if root == repo or repo in root.parents:
                raise RepositoryPath(
                    f"REFUS : {root} est dans le dépôt ({repo}).\n"
                    f"Régler DEEPBRIDGE_DATA_ROOT (infra/.env) sur un emplacement extérieur."
                )
        self.root = root

    # ── port WeightStore ──
    def path_for(self, name: str) -> pathlib.Path:
        return registry.local_path(name, self.root)

    def present(self, name: str) -> bool:
        try:
            return self.path_for(name).exists()
        except ValueError:
            return False

    def fetch(self, name: str, force: bool = False) -> pathlib.Path:
        spec = registry.REGISTRY[name]
        if spec.download is None:
            raise ValueError(
                f"{name} n'est pas téléchargeable : {spec.note.splitlines()[0]}")
        target = self.path_for(name)
        if target.exists() and not force:
            return target
        self.root.mkdir(parents=True, exist_ok=True)
        _download(spec.download.url, target, spec.download.size)
        return target

    # ── au-delà du port ──
    def digest(self, name: str) -> str:
        return sha256(self.path_for(name))


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            h.update(block)
    return h.hexdigest()


def _download(url: str, target: pathlib.Path, expected: int) -> None:
    """Télécharge vers un fichier temporaire, puis renomme.

    Jamais de fichier partiel portant le nom final : le worker le prendrait pour des
    poids valides et échouerait au chargement, loin d'ici.
    """
    tmp = target.with_suffix(target.suffix + ".partial")
    try:
        with urllib.request.urlopen(url) as response:
            announced = int(response.headers.get("Content-Length", 0))
            if announced and expected and announced != expected:
                raise SystemExit(
                    f"REFUS : la source annonce {announced} octets, le registre en attend "
                    f"{expected}. Les poids ont changé — vérifier avant de mettre à jour.")
            done = 0
            with tmp.open("wb") as f:
                while block := response.read(CHUNK):
                    f.write(block)
                    done += len(block)
                    if announced:
                        print(f"\r  {done / 1e6:7.1f} / {announced / 1e6:.1f} Mo "
                              f"({100 * done / announced:5.1f} %)", end="", flush=True)
            print()
    except urllib.error.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"Téléchargement impossible ({exc.code} {exc.reason}) : {url}") from exc
    except urllib.error.URLError as exc:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"Réseau indisponible : {exc.reason}") from exc

    if expected and tmp.stat().st_size != expected:
        tmp.unlink(missing_ok=True)
        raise SystemExit("REFUS : taille inattendue après téléchargement, fichier écarté.")
    tmp.replace(target)
