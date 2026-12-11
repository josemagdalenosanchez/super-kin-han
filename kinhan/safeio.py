"""Escritura segura: copia de respaldo, archivo temporal y renombrado."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

BACKUP_DIR_NAME = "_kinhan_backup"


@dataclass
class WriteResult:
    path: Path
    backup: Path | None
    created: bool


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def backup_file(path: Path, note: str = "") -> Path | None:
    """Copia el archivo a <carpeta>/_kinhan_backup/<fecha>/ y devuelve la copia."""
    path = Path(path)
    if not path.exists():
        return None
    target_dir = path.parent / BACKUP_DIR_NAME / f"{timestamp()}-{os.getpid() % 1000:03d}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / path.name
    counter = 1
    while target.exists():
        target = target_dir / f"{path.stem}-{counter}{path.suffix}"
        counter += 1
    shutil.copy2(path, target)
    if note:
        (target_dir / "LEEME.txt").write_text(note + "\n", encoding="utf-8")
    return target


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    """Escribe en un temporal de la misma carpeta y luego renombra."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def write_with_backup(path: Path, text: str, note: str = "",
                      encoding: str = "utf-8") -> WriteResult:
    """Respalda (si existe), escribe de forma atomica y comprueba el resultado.

    Si lo que quedo en el disco no es lo que se quiso escribir, repone la
    copia y lo dice. Asi un fallo no deja el archivo a medias ni cambiado.
    """
    path = Path(path)
    existed = path.exists()
    backup = backup_file(path, note) if existed else None
    atomic_write_text(path, text, encoding=encoding)
    if not path.exists():
        raise OSError(f"el archivo no se creo: {path}")
    try:
        written = path.read_bytes()
    except OSError as exc:
        written = None
        if backup is not None:
            restore(backup, path)
        raise OSError(f"no se pudo leer lo escrito en {path}: {exc}") from exc
    if written != text.encode(encoding):
        if backup is not None:
            restore(backup, path)
        elif path.exists():
            path.unlink()
        raise OSError(f"la escritura no coincide; se repuso la copia: {path}")
    return WriteResult(path=path, backup=backup, created=not existed)


def restore(backup: Path, target: Path) -> None:
    """Devuelve el archivo original desde la copia."""
    shutil.copy2(backup, target)


def write_json(path: Path, data, note: str = "") -> WriteResult:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return write_with_backup(path, text, note=note)


def read_json(path: Path, default):
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default
