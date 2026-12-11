"""Lee Rocket Launcher para saber que depende de cada emulador (solo lectura).

Regla del documento de diseno: no se toca `RocketLauncher`. Aqui solo se lee:

- `Settings\\<Sistema>\\Emulators.ini`: que modulo usa cada sistema y que
  ejecutable abre.
- `Modules\\<Modulo>\\<Modulo>.ahk`: con que version del emulador se probo
  (`MEmuV`).

Con eso, antes de actualizar se sabe que sistemas dependen de ese emulador y
si el modulo se probo con la version nueva. Despues de actualizar, un cambio
de version mayor pide probar un juego; si algo falla, se repone la copia.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .emulators.inifile import read_lines

EMU_VERSION = re.compile(r'^\s*MEmuV\s*:?=\s*"([^"]+)"', re.IGNORECASE)
# "MAME 0.212 onwards only" quiere decir: de esa version en adelante.
MINIMUM = re.compile(r"\b(onwards|or later|and later|o superior)\b", re.IGNORECASE)


@dataclass
class Use:
    """Un sistema de Rocket Launcher que abre este emulador."""

    system: str
    module: str
    module_path: Path | None = None
    module_version: str = ""


@dataclass
class Compatibility:
    systems: list[Use] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def settings_dir(arcade_root: Path) -> Path:
    return Path(arcade_root) / "RocketLauncher" / "Settings"


def modules_dir(arcade_root: Path) -> Path:
    return Path(arcade_root) / "RocketLauncher" / "Modules"


def _ini_sections(lines: list[str]) -> dict[str, dict[str, str]]:
    sections: dict[str, dict[str, str]] = {}
    current = None
    for line in lines:
        text = line.strip()
        if text.startswith("[") and text.endswith("]"):
            current = text[1:-1].strip()
            sections.setdefault(current, {})
            continue
        if current and "=" in text and not text.startswith(";"):
            key, _, value = text.partition("=")
            sections[current][key.strip().lower()] = value.strip()
    return sections


def _module_file(arcade_root: Path, name: str) -> Path | None:
    """El archivo .ahk del modulo, en su carpeta o suelto."""
    if not name:
        return None
    base = modules_dir(arcade_root)
    candidate = base / name
    if candidate.is_file():
        return candidate
    stem = Path(name).stem
    for folder in (base / stem, base / stem.lower()):
        candidate = folder / name
        if candidate.is_file():
            return candidate
    try:
        for folder in base.iterdir():
            candidate = folder / name
            if folder.is_dir() and candidate.is_file():
                return candidate
    except OSError:
        pass
    return None


def module_version(path: Path | None) -> str:
    if path is None or not path.is_file():
        return ""
    for line in read_lines(path)[:40]:
        match = EMU_VERSION.match(line)
        if match:
            return match.group(1).strip()
    return ""


def systems_using(arcade_root: Path, install_dir: Path) -> list[Use]:
    """Sistemas cuyo ejecutable esta en esta carpeta del emulador."""
    arcade_root = Path(arcade_root).resolve()
    wanted = Path(install_dir).resolve()
    found: list[Use] = []
    settings = settings_dir(arcade_root)
    if not settings.is_dir():
        return found
    for folder in sorted(settings.iterdir()):
        ini = folder / "Emulators.ini"
        if not ini.is_file():
            continue
        sections = _ini_sections(read_lines(ini))
        for name, values in sections.items():
            path = values.get("emu_path", "")
            if not path:
                continue
            full = (arcade_root / "RocketLauncher" / path)
            try:
                target = full.resolve()
            except OSError:
                continue
            if target.parent != wanted:
                continue
            module = values.get("module", "")
            module_path = _module_file(arcade_root, module)
            found.append(Use(system=folder.name if name else folder.name,
                             module=module, module_path=module_path,
                             module_version=module_version(module_path)))
            break
    return found


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(number) for number in re.findall(r"\d+", str(version or "")))


def _major_minor(version: str) -> tuple[int, int] | None:
    numbers = _numbers(version)
    if len(numbers) < 2:
        return None
    return numbers[0], numbers[1]


def _version_warning(system: str, module_version_text: str,
                     new_version: str) -> str | None:
    """Aviso si la version nueva no encaja con la que probo el modulo."""
    if not module_version_text or not new_version:
        return None
    new = _numbers(new_version)
    if MINIMUM.search(module_version_text):
        minimum = _numbers(module_version_text)
        if minimum and new and new < minimum:
            return (f"{system}: el modulo pide {module_version_text} y la "
                    f"version nueva es {new_version}. Prueba un juego.")
        return None
    old = _major_minor(module_version_text)
    new_pair = _major_minor(new_version)
    if old and new_pair and old != new_pair:
        return (f"{system}: el modulo se probo con la version "
                f"{module_version_text} y la nueva es {new_version}. "
                f"Prueba un juego de este sistema despues de actualizar.")
    return None


def check(arcade_root: Path, install_dir: Path,
          new_version: str = "") -> Compatibility:
    """Que sistemas usan el emulador y si el modulo encaja con la version nueva."""
    result = Compatibility(systems=systems_using(arcade_root, install_dir))
    if not result.systems:
        result.warnings.append(
            "Rocket Launcher no abre este emulador desde esta carpeta. "
            "La actualizacion no cambia ningun sistema, pero tampoco es "
            "necesaria para el disco.")
        return result
    for use in result.systems:
        if use.module and use.module_path is None:
            result.errors.append(
                f"{use.system}: Rocket Launcher usa el modulo "
                f"'{use.module}' y no encuentro ese archivo. Sin modulo el "
                f"sistema no arranca.")
            continue
        note = _version_warning(use.system, use.module_version, new_version)
        if note:
            result.warnings.append(note)
    return result
