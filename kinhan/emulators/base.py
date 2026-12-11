"""Contrato comun de los adaptadores de emulador."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult
from ..wininfo import file_version, process_running


class EmulatorAdapter(ABC):
    """Un adaptador por emulador. No toca el codigo de los demas."""

    slug = ""
    title = ""
    systems: tuple[str, ...] = ()
    exe_name = ""

    def __init__(self, install_dir: Path) -> None:
        self.install_dir = Path(install_dir)

    # --- localizacion -------------------------------------------------
    @classmethod
    def locate(cls, arcade_root: Path) -> Path | None:
        """Busca la carpeta del emulador dentro del disco."""
        emulators = Path(arcade_root) / "Emulators"
        if not emulators.is_dir():
            return None
        for child in emulators.iterdir():
            if child.is_dir() and child.name.lower() == cls.slug.lower():
                return child
        return None

    @property
    def version(self) -> str:
        """Version del ejecutable instalado (leida del archivo, sin abrirlo)."""
        exe = self.exe_path
        return file_version(exe) if exe is not None else ""

    @property
    def exe_path(self) -> Path | None:
        if not self.exe_name:
            return None
        candidate = self.install_dir / self.exe_name
        if candidate.is_file():
            return candidate
        for child in self.install_dir.glob("*.exe"):
            if child.name.lower() == self.exe_name.lower():
                return child
        return None

    # --- configuracion ------------------------------------------------
    @abstractmethod
    def config_files(self) -> list[Path]:
        """Archivos de configuracion de mandos que usa este emulador."""

    @abstractmethod
    def write_pads(self, pads: list[PadInfo], bindings: dict[str, dict[str, Binding]]
                   ) -> list[WriteResult]:
        """Escribe el mapeo de los mandos. Devuelve lo que se escribio."""

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir}"

    def target_dir(self, override: Path | None = None) -> Path:
        if override:
            return Path(override)
        files = self.config_files()
        return files[0].parent if files else self.install_dir

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def busy_note(self) -> str | None:
        """Aviso si el emulador esta abierto.

        Guarda su configuracion al cerrar, asi que un mapeo escrito ahora se
        pierde. Es mejor no escribir y decirlo.
        """
        if not self.exe_name or not process_running(self.exe_name):
            return None
        return (f"{self.title} esta abierto. Cierralo y repite: al cerrar, "
                f"{self.title} guarda su configuracion y pierde el mapeo nuevo.")

    def capacity_note(self, pads: list[PadInfo], limit: int) -> str | None:
        """Aviso si hay mas mandos que jugadores. Asi ninguno se pierde en silencio."""
        if limit <= 0 or len(pads) <= limit:
            return None
        extra = ", ".join(pad.name for pad in pads[limit:])
        return (f"{self.title} acepta {limit} mando(s): sin mapeo el jugador "
                f"{limit + 1} en adelante ({extra})")

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        return ""
