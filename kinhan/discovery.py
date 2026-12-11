"""Fase 0: reconocimiento del disco (solo lectura)."""
from __future__ import annotations

import os
import string
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# Los 12 emuladores del plan, con su carpeta y su archivo de configuracion.
TARGETS = [
    ("RetroArch", "RetroArch", "retroarch.exe", ["autoconfig/<driver>/*.cfg", "retroarch.cfg"]),
    ("MAME", "MAME", "mame64.exe", ["mame.ini", "ctrlr/*.cfg", "cfg/default.cfg"]),
    ("Dolphin", "Nintendo GameCube & Wii", "Dolphin.exe",
     ["User/Config/GCPadNew.ini", "User/Config/Dolphin.ini"]),
    ("PCSX2", "Sony PlayStation 2", "pcsx2.exe",
     ["inis/PCSX2.ini", "inis/PAD.ini", "inis/PCSX2_ui.ini"]),
    ("DuckStation", "Duckstation", "duckstation-qt-x64-ReleaseLTCG.exe",
     ["settings.ini", "inputprofiles/*.ini"]),
    ("PPSSPP", "PPSSPP", "PPSSPPWindows64.exe", ["memstick/PSP/SYSTEM/controls.ini",
                                                "memstick/PSP/SYSTEM/ppsspp.ini"]),
    ("Snes9x", "", "snes9x.exe", ["snes9x.conf"]),
    ("Mesen", "", "Mesen.exe", ["settings.cfg"]),
    ("Project64", "Project64", "Project64.exe", ["Config/Project64.cfg"]),
    ("Flycast", "Flycast", "flycast.exe", ["emu.cfg", "mappings/*.cfg"]),
    ("Kega Fusion", "", "Fusion.exe", ["Fusion.ini"]),
    ("Supermodel", "Sega Model 3", "Supermodel.exe", ["Config/Supermodel.ini"]),
]


@dataclass
class EmulatorReport:
    name: str
    folder: Path | None
    exe: Path | None
    configs: list[tuple[str, Path, int]] = field(default_factory=list)


@dataclass
class DiskReport:
    root: Path
    arcade: Path | None
    rocketlauncher: Path | None
    emulators: list[EmulatorReport] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    rocketlauncher_modules: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def candidate_roots() -> list[Path]:
    roots: list[Path] = []
    for letter in string.ascii_uppercase:
        base = Path(f"{letter}:/")
        if not base.exists():
            continue
        for name in ("Arcade", "HyperSpin Attraction", "HyperSpinAttraction"):
            candidate = base / name
            if candidate.is_dir():
                roots.append(candidate)
    return roots


def find_arcade_root(given: Path | None = None) -> Path | None:
    """Carpeta que contiene RocketLauncher y HyperSpin."""
    if given:
        given = Path(given)
        for path in (given, given / "Arcade", given / "HyperSpin Attraction"):
            if (path / "RocketLauncher").is_dir() or (path / "Emulators").is_dir():
                return path
        return None
    for root in candidate_roots():
        if (root / "RocketLauncher").is_dir() and (root / "Emulators").is_dir():
            return root
    return None


def _read_ini(path: Path) -> dict[str, dict[str, str]]:
    data: dict[str, dict[str, str]] = {}
    section = ""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return data
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            data.setdefault(section, {})
            continue
        if "=" in line and section:
            key, _, value = line.partition("=")
            data[section].setdefault(key.strip(), value.strip())
    return data


def global_emulators(rocketlauncher: Path) -> dict[str, str]:
    ini = rocketlauncher / "Settings" / "Global Emulators.ini"
    result: dict[str, str] = {}
    for section, values in _read_ini(ini).items():
        path = values.get("Emu_Path", "")
        if path:
            result[section] = path
    return result


def system_usage(rocketlauncher: Path) -> dict[str, int]:
    """Cuantos sistemas usan cada emulador por defecto (solo lectura)."""
    usage: dict[str, int] = {}
    settings = rocketlauncher / "Settings"
    if not settings.is_dir():
        return usage
    for system_dir in settings.iterdir():
        if not system_dir.is_dir():
            continue
        ini = system_dir / "Emulators.ini"
        if not ini.is_file():
            continue
        roms = _read_ini(ini).get("ROMS", {})
        default = roms.get("Default_Emulator", "").strip()
        if default:
            usage[default] = usage.get(default, 0) + 1
    return usage


def _resolve_emulators_dir(root: Path) -> Path | None:
    for name in ("Emulators", "emulators"):
        path = root / name
        if path.is_dir():
            return path
        for child in root.iterdir():
            if child.is_dir() and child.name.lower() == "emulators":
                return child
    return None


def _find_child(base: Path | None, name: str) -> Path | None:
    if base is None or not name:
        return None
    direct = base / name
    if direct.is_dir():
        return direct
    for child in base.iterdir():
        if child.is_dir() and child.name.lower() == name.lower():
            return child
    return None


def scan(given_root: Path | None = None) -> DiskReport:
    root = find_arcade_root(given_root)
    report = DiskReport(root=root or Path("."), arcade=root, rocketlauncher=None)
    if root is None:
        report.notes.append("No encuentro la carpeta Arcade del disco.")
        return report
    rl = root / "RocketLauncher"
    report.rocketlauncher = rl if rl.is_dir() else None
    emu_dir = _resolve_emulators_dir(root)
    if emu_dir is None:
        report.notes.append("No encuentro la carpeta Emulators.")
    if report.rocketlauncher:
        report.usage = system_usage(report.rocketlauncher)
        modules = report.rocketlauncher / "Modules"
        if modules.is_dir():
            report.rocketlauncher_modules = sorted(
                p.name for p in modules.iterdir() if ".ahk" in p.name.lower())
    for name, folder_name, exe_name, configs in TARGETS:
        folder = _find_child(emu_dir, folder_name) if folder_name else None
        exe = None
        if folder is not None:
            for child in folder.rglob(exe_name):
                exe = child
                break
        entry = EmulatorReport(name=name, folder=folder, exe=exe)
        if folder is not None:
            for rel in configs:
                if "*" in rel:
                    for path in sorted(folder.glob(rel))[:50]:
                        entry.configs.append((rel, path, path.stat().st_size))
                else:
                    path = folder / rel
                    if path.is_file():
                        entry.configs.append((rel, path, path.stat().st_size))
        report.emulators.append(entry)
    return report


def render_markdown(report: DiskReport) -> str:
    lines = [
        "# Emuladores encontrados en el disco",
        "",
        f"Fecha: {datetime.now():%Y-%m-%d %H:%M}",
        f"Raiz: `{report.root}`",
        f"RocketLauncher: `{report.rocketlauncher}`" if report.rocketlauncher
        else "RocketLauncher: no encontrado",
        "",
        "Generado por `python -m kinhan discover`. Solo lectura.",
        "",
        "| Emulador | Instalado | Ejecutable | Archivos de configuracion |",
        "| --- | --- | --- | --- |",
    ]
    for emu in report.emulators:
        inst = "si" if emu.folder and emu.exe else ("carpeta si, exe no" if emu.folder else "no")
        exe = str(emu.exe) if emu.exe else "-"
        files = "<br>".join(f"`{rel}` ({size} B)" for rel, _p, size in emu.configs) or "-"
        lines.append(f"| {emu.name} | {inst} | `{exe}` | {files} |")
    lines += ["", "## Sistemas que usa cada emulador (RocketLauncher)", ""]
    for name, count in sorted(report.usage.items(), key=lambda kv: -kv[1]):
        lines.append(f"- {name}: {count} sistemas")
    if report.notes:
        lines += ["", "## Notas", ""] + [f"- {n}" for n in report.notes]
    return "\n".join(lines) + "\n"


def write_report(report: DiskReport, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(report), encoding="utf-8")
    return path
