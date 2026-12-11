"""Fase 6: actualizar un emulador con copia de seguridad y vuelta atras.

Reglas del documento de diseno:

- Una actualizacion a la vez.
- No cambiar la ruta ni el nombre del ejecutable.
- Copia con fecha antes de tocar nada.
- Si el emulador nuevo no arranca o no es el esperado, se repone la copia.
- Nunca se escribe en RocketLauncher.

El programa no adivina direcciones de descarga. Lee un manifiesto con la
version, la direccion (o un archivo local) y la huella SHA-256 del paquete.
Asi una descarga cambiada o rota no se instala.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from .safeio import backup_file, read_json

MAX_BACKUP_BYTES = 4 * 1024 * 1024 * 1024  # 4 GB
BACKUP_DIR = "_kinhan_backup"
CHUNK = 1024 * 1024


class UpdateError(Exception):
    """No se pudo actualizar. Si se empezo, ya se repuso la copia."""


@dataclass(frozen=True)
class UpdateEntry:
    version: str
    url: str = ""
    file: str = ""
    sha256: str = ""
    note: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "UpdateEntry":
        return cls(version=str(data.get("version", "")).strip(),
                   url=str(data.get("url", "")).strip(),
                   file=str(data.get("file", "")).strip(),
                   sha256=str(data.get("sha256", "")).strip().lower(),
                   note=str(data.get("note", "")).strip())


@dataclass
class UpdateResult:
    folder: Path
    old_version: str
    new_version: str
    backup: Path | None
    copied: int
    dry_run: bool = False
    note: str = ""


def load_manifest(path: Path) -> dict[str, UpdateEntry]:
    """Manifiesto: nombre de emulador -> datos de la version nueva."""
    data = read_json(path, {})
    if not isinstance(data, dict):
        return {}
    entries: dict[str, UpdateEntry] = {}
    for name, raw in data.items():
        if isinstance(raw, dict):
            entries[str(name)] = UpdateEntry.from_dict(raw)
    return entries


def version_tuple(text: str) -> tuple:
    """'1.7.2662.0' -> (1, 7, 2662, 0). Sirve para comparar."""
    parts = []
    for piece in str(text or "").replace("-", ".").split("."):
        digits = "".join(ch for ch in piece if ch.isdigit())
        if digits:
            parts.append(int(digits))
    return tuple(parts)


def is_newer(available: str, installed: str) -> bool:
    if not available:
        return False
    if not installed:
        return True
    return version_tuple(available) > version_tuple(installed)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def download(entry: UpdateEntry, target_dir: Path) -> Path:
    """Descarga el paquete del manifiesto. Solo https."""
    if not entry.url:
        raise UpdateError("el manifiesto no tiene direccion de descarga")
    if not entry.url.lower().startswith("https://"):
        raise UpdateError("solo se descarga por https")
    name = PurePosixPath(entry.url.split("?")[0]).name or "paquete.zip"
    target = Path(target_dir) / name
    try:
        with urllib.request.urlopen(entry.url, timeout=60) as response, \
                target.open("wb") as out:
            shutil.copyfileobj(response, out, CHUNK)
    except OSError as exc:
        raise UpdateError(f"no se pudo descargar: {exc}") from exc
    return target


def check_sha256(path: Path, expected: str) -> None:
    if not expected:
        return
    actual = sha256_of(path)
    if actual != expected.lower():
        raise UpdateError(
            f"la huella del paquete no coincide (esperada {expected[:12]}..., "
            f"leida {actual[:12]}...). No se instala nada.")


def safe_extract(package: Path, target_dir: Path) -> None:
    """Descomprime sin permitir rutas fuera de la carpeta."""
    try:
        with zipfile.ZipFile(package) as zipped:
            for member in zipped.infolist():
                name = member.filename.replace("\\", "/")
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts:
                    raise UpdateError(f"el paquete tiene una ruta no segura: {name}")
            zipped.extractall(target_dir)
    except zipfile.BadZipFile as exc:
        raise UpdateError(f"el paquete no es un zip valido: {exc}") from exc


def find_exe(root: Path, exe_name: str) -> Path | None:
    """El ejecutable dentro del paquete (puede estar en una subcarpeta)."""
    candidates = [root / exe_name] if exe_name else []
    candidates += list(root.rglob(exe_name)) if exe_name else []
    for candidate in candidates:
        if candidate.is_file() and not candidate.is_symlink():
            return candidate
    return None


def folder_size(root: Path) -> int:
    total = 0
    for path in Path(root).rglob("*"):
        try:
            if path.is_file() and BACKUP_DIR not in path.parts:
                total += path.stat().st_size
        except OSError:
            continue
    return total


def backup_folder(folder: Path, note: str = "") -> Path:
    """Copia la carpeta del emulador a _kinhan_backup/<fecha>/<carpeta>.zip."""
    folder = Path(folder)
    size = folder_size(folder)
    if size > MAX_BACKUP_BYTES:
        raise UpdateError(
            f"la carpeta pesa {size // (1024 * 1024)} MB y la copia maxima es "
            f"{MAX_BACKUP_BYTES // (1024 * 1024)} MB. No se actualiza.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target_dir = folder.parent / BACKUP_DIR / stamp
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{folder.name}.zip"
    root = target_dir / folder.name
    shutil.copytree(folder, root, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(BACKUP_DIR))
    if note:
        (target_dir / "LEEME.txt").write_text(note + "\n", encoding="utf-8")
    shutil.make_archive(str(target.with_suffix("")), "zip", target_dir, folder.name)
    shutil.rmtree(root, ignore_errors=True)
    if not target.is_file():
        raise UpdateError("no se pudo crear la copia de seguridad")
    return target


def list_backups(folder: Path) -> list[Path]:
    """Copias hechas por el programa para esta carpeta, la mas nueva primero."""
    folder = Path(folder)
    base = folder.parent / BACKUP_DIR
    if not base.is_dir():
        return []
    found = [path for path in base.glob(f"*/{folder.name}.zip")
             if path.is_file()]
    return sorted(found, key=lambda path: path.parent.name, reverse=True)


def latest_backup(folder: Path) -> Path | None:
    copies = list_backups(folder)
    return copies[0] if copies else None


def _copy_tree(source: Path, target: Path) -> tuple[list[Path], int]:
    """Copia el paquete encima del emulador. Devuelve lo nuevo y cuantos."""
    created: list[Path] = []
    copied = 0
    for path in source.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        destination = Path(target) / relative
        if not destination.exists():
            created.append(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)
        copied += 1
    return created, copied


def restore_backup(backup: Path, folder: Path) -> None:
    """Vuelve a la version anterior: repone la copia y quita lo que sobra.

    Se comparan los archivos de la copia con los que hay ahora. Todo lo que
    no estaba antes se borra, aunque el fallo ocurriera a mitad de la copia.
    """
    folder = Path(folder)
    with zipfile.ZipFile(backup) as zipped:
        names = {name.replace("\\", "/") for name in zipped.namelist()}
        zipped.extractall(folder.parent)
    prefix = f"{folder.name}/"
    for path in folder.rglob("*"):
        if not path.is_file() or (path.parent.name == BACKUP_DIR
                                  or BACKUP_DIR in path.parts):
            continue
        relative = f"{prefix}{path.relative_to(folder).as_posix()}"
        if relative not in names:
            try:
                path.unlink()
            except OSError:
                continue


def apply_update(folder: Path, exe_name: str, entry: UpdateEntry,
                 source: Path | None = None, dry_run: bool = False,
                 installed_version: str = "") -> UpdateResult:
    """Instala el paquete del manifiesto, con copia y vuelta atras."""
    folder = Path(folder)
    if not folder.is_dir():
        raise UpdateError(f"no encuentro la carpeta {folder}")
    if not exe_name:
        raise UpdateError("no se sabe el nombre del ejecutable")

    work = Path(tempfile.mkdtemp(prefix="kinhan-update-"))
    try:
        if entry.url and not entry.sha256:
            raise UpdateError(
                "el manifiesto no tiene huella SHA-256. Sin huella no se "
                "instala una descarga.")
        package = Path(source) if source else download(entry, work)
        if not package.is_file():
            raise UpdateError(f"no encuentro el paquete {package}")
        check_sha256(package, entry.sha256)
        unpacked = work / "paquete"
        unpacked.mkdir()
        safe_extract(package, unpacked)
        new_exe = find_exe(unpacked, exe_name)
        if new_exe is None:
            raise UpdateError(
                f"el paquete no trae {exe_name}. No se instala nada.")
        origin = new_exe.parent
        if dry_run:
            return UpdateResult(folder=folder, old_version=installed_version,
                                new_version=entry.version, backup=None,
                                copied=0, dry_run=True, note=entry.note)

        backup = backup_folder(
            folder, note=(f"KINHAN Pad Manager: copia antes de actualizar "
                          f"{folder.name} de {installed_version or '?'} "
                          f"a {entry.version or '?'}."))
        try:
            _created, copied = _copy_tree(origin, folder)
            if not (folder / exe_name).is_file():
                raise UpdateError(
                    f"{exe_name} no quedo en su sitio. Se repone la copia.")
        except Exception as exc:
            restore_backup(backup, folder)
            if isinstance(exc, UpdateError):
                raise
            raise UpdateError(f"fallo al copiar: {exc}. Se repuso la copia.") from exc

        return UpdateResult(folder=folder, old_version=installed_version,
                            new_version=entry.version, backup=backup,
                            copied=copied, note=entry.note)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def rollback(folder: Path, backup: Path) -> None:
    """Vuelve a mano a una copia hecha por el programa."""
    folder = Path(folder)
    backup = Path(backup)
    if not backup.is_file():
        raise UpdateError(f"no encuentro la copia {backup}")
    restore_backup(backup, folder)
    if not folder.is_dir():
        raise UpdateError("la copia no repuso la carpeta del emulador")
