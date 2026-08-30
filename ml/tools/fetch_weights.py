#!/usr/bin/env python
"""Ligne de commande pour obtenir les poids des modèles optionnels.

    ml/tools/.venv/bin/python ml/tools/fetch_weights.py --list
    ml/tools/.venv/bin/python ml/tools/fetch_weights.py medsam2
    ml/tools/.venv/bin/python ml/tools/fetch_weights.py medsam2 --dry-run

Ce fichier ne contient **aucune connaissance des modèles** : elle vit dans
`ml/models/registry.py`, et le téléchargement dans `ml/models/store.py`. Ici, seulement
l'interface en ligne de commande — arguments, affichage, codes de sortie.

C'est ce qui permet d'ajouter un modèle sans toucher à ce fichier.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import common

sys.path.insert(0, str(common.REPO / "ml"))
from models import registry  # noqa: E402
from models.store import FileWeightStore, RepositoryPath  # noqa: E402


def build_store() -> FileWeightStore:
    """Le magasin de poids, refusant tout chemin situé dans le dépôt."""
    try:
        return FileWeightStore(common.data_root() / "models", repo=common.REPO)
    except RepositoryPath as exc:
        raise SystemExit(str(exc)) from exc


def show(store: FileWeightStore) -> None:
    print(f"Destination : {store.root}\n")
    for name, spec in registry.REGISTRY.items():
        if spec.filename is None:
            state = "poids gérés par la bibliothèque"
        elif store.present(name):
            state = f"présent ({store.path_for(name).stat().st_size / 1e6:.0f} Mo)"
        else:
            state = "ABSENT"
        size = f"{spec.download.size / 1e6:.0f} Mo, {spec.download.license}" \
            if spec.download else "non téléchargeable"
        print(f"  {name:20} {state}")
        print(f"  {'':20} {spec.role}")
        print(f"  {'':20} {size}")
        print(f"  {'':20} consommé : {spec.consumer}")
        print(f"  {'':20} {spec.note}\n")
    print(registry.UNAVAILABLE)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", nargs="?", choices=sorted(registry.downloadable()),
                    help="modèle à télécharger")
    ap.add_argument("--list", action="store_true",
                    help="état de chaque modèle du registre, sans rien télécharger")
    ap.add_argument("--dry-run", action="store_true", help="annoncer sans télécharger")
    ap.add_argument("--force", action="store_true", help="retélécharger même si présent")
    args = ap.parse_args()

    store = build_store()
    if args.list or not args.model:
        show(store)
        return 0

    spec = registry.REGISTRY[args.model]
    target = store.path_for(args.model)
    print(f"{args.model} — {spec.download.size / 1e6:.0f} Mo, licence {spec.download.license}")
    print(f"  source      : {spec.download.source}")
    print(f"  destination : {target}")
    print(f"  consommé par: {spec.consumer}")

    if store.present(args.model) and not args.force:
        print(f"\nDéjà présent ({target.stat().st_size / 1e6:.0f} Mo). --force pour refaire.")
        print(f"  sha256 : {store.digest(args.model)}")
        return 0
    if args.dry_run:
        print("\n--dry-run : rien n'a été téléchargé.")
        return 0

    print()
    written: pathlib.Path = store.fetch(args.model, force=args.force)
    print(f"\nÉcrit : {written}")
    print(f"  sha256 : {store.digest(args.model)}")
    print("\nLe worker le verra sous /data/models/ au prochain démarrage du conteneur.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
