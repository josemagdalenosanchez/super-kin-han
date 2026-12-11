"""Lista de adaptadores disponibles."""
from __future__ import annotations

from pathlib import Path

from .base import EmulatorAdapter
from .dolphin import DolphinAdapter
from .duckstation import DuckStationAdapter
from .flycast import FlycastAdapter
from .mame import MAMEAdapter
from .pcsx2 import PCSX2Adapter
from .pcsx2qt import PCSX2QtAdapter, is_qt_install
from .ppsspp import PPSSPPAdapter
from .retroarch import RetroArchAdapter
from .rpcs3 import RPCS3Adapter
from .supermodel import SupermodelAdapter
from .xenia import XeniaAdapter
from .yuzu import YuzuAdapter

ADAPTERS: tuple[type[EmulatorAdapter], ...] = (
    RetroArchAdapter, MAMEAdapter, DolphinAdapter, DuckStationAdapter,
    PPSSPPAdapter, RPCS3Adapter, SupermodelAdapter,
    FlycastAdapter, YuzuAdapter, XeniaAdapter,
)


def pcsx2_adapter(arcade_root: Path) -> EmulatorAdapter | None:
    """PCSX2 2.x (SDL) o PCSX2 1.x (LilyPad), segun su configuracion."""
    folder = PCSX2Adapter.locate(arcade_root)
    if folder is None:
        return None
    return PCSX2QtAdapter(folder) if is_qt_install(folder) else PCSX2Adapter(folder)

def mame_copies(arcade_root: Path) -> list[Path]:
    """Todas las copias de MAME que pueden cargar un ctrlr.

    El disco tiene "MAME", "MAME - Fullscreen", "Mame 0.184"... y cada
    sistema usa una. Sin esto, esa copia se queda con el teclado.
    """
    base = Path(arcade_root) / "Emulators"
    if not base.is_dir():
        return []
    copies: list[Path] = []
    for child in sorted(base.iterdir()):
        if not child.is_dir() or not child.name.lower().startswith("mame"):
            continue
        if (child / "mame.ini").is_file() and (child / "ctrlr").is_dir():
            copies.append(child)
    return copies


def find_installed(arcade_root: Path) -> list[tuple[EmulatorAdapter, Path]]:
    found: list[tuple[EmulatorAdapter, Path]] = []
    for adapter in ADAPTERS:
        if adapter is MAMEAdapter:
            continue
        folder = adapter.locate(arcade_root)
        if folder is not None:
            found.append((adapter(folder), folder))
    for folder in mame_copies(arcade_root):
        found.append((MAMEAdapter(folder), folder))
    pcsx2 = pcsx2_adapter(arcade_root)
    if pcsx2 is not None:
        found.append((pcsx2, pcsx2.install_dir))
    return found
