"""Helpers partagés par les outils de préparation du corpus.

Ces outils tournent sur l'HÔTE, pas dans le conteneur ml : /data/dataset y est monté en
lecture seule (cf. docs/decisions.md §5 — le worker lit le corpus, il ne le fabrique pas).
"""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_ARCHIVE = pathlib.Path.home() / "Downloads" / "dataset_chu_nice_2020_2021.zip"


def data_root() -> pathlib.Path:
    """Racine des données, lue dans infra/.env (DEEPBRIDGE_DATA_ROOT)."""
    env = REPO / "infra" / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("DEEPBRIDGE_DATA_ROOT="):
                val = line.split("=", 1)[1].strip()
                if val:
                    return pathlib.Path(val).expanduser()
    return REPO / "data"


def dataset_dir() -> pathlib.Path:
    return data_root() / "dataset"


def open_archive(path: pathlib.Path | None = None) -> zipfile.ZipFile:
    path = path or DEFAULT_ARCHIVE
    if not path.exists():
        raise SystemExit(f"Archive introuvable: {path}\nUtiliser --archive pour la situer.")
    return zipfile.ZipFile(path)


def list_cabs(z: zipfile.ZipFile) -> list[str]:
    return sorted(n for n in z.namelist() if n.lower().endswith(".cab"))


def study_name(cab_member: str) -> str:
    return pathlib.PurePosixPath(cab_member).stem


def cab_members(data: bytes) -> list[str]:
    """Liste les fichiers d'un .cab en lisant les structures CFFILE — sans décompresser.

    Format CAB: CFHEADER(36o) contient coffFiles(offset 16) et cFiles(offset 28).
    Chaque CFFILE fait 16 octets fixes puis un nom terminé par NUL.
    """
    import struct

    if data[:4] != b"MSCF":
        return []
    (count,) = struct.unpack_from("<H", data, 28)
    (off,) = struct.unpack_from("<I", data, 16)
    names = []
    for _ in range(count):
        if off + 16 >= len(data):
            break
        try:
            end = data.index(b"\x00", off + 16)
        except ValueError:
            break
        names.append(data[off + 16 : end].decode("latin-1"))
        off = end + 1
    return names


def extract_from_cab(cab_bytes: bytes, dest: pathlib.Path, pattern: str | None = None) -> None:
    """Décompresse un .cab (tout, ou les membres correspondant à `pattern`) vers `dest`."""
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".cab", delete=True) as tmp:
        tmp.write(cab_bytes)
        tmp.flush()
        cmd = ["cabextract", "-q", "-d", str(dest)]
        if pattern:
            cmd += ["-F", pattern]
        cmd.append(tmp.name)
        subprocess.run(cmd, check=True, capture_output=True)


def series_of(member: str) -> str:
    """Le dossier de série est l'avant-dernier segment du chemin dans le cab."""
    parts = re.split(r"[\\/]", member)
    return parts[-2] if len(parts) >= 2 else ""


def is_tsa(description: str | None) -> bool:
    """TSA = Troncs Supra-Aortiques, l'angioscanner carotidien.

    Écarte les topogrammes ('Scouts') et les acquisitions crâniennes.
    """
    return bool(description) and "TSA" in description.upper()


def human(n: int) -> str:
    for unit in ("o", "Ko", "Mo", "Go"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} To"


def free_bytes(path: pathlib.Path | None = None) -> int:
    st = os.statvfs(path or pathlib.Path.home())
    return st.f_bavail * st.f_frsize
