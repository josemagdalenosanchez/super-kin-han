"""Adaptador de DuckStation: secciones [PadN] de settings.ini."""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..mapping import button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines, replace_sections

# Reparto por POSICION, igual que PCSX2 y PPSSPP: A (derecha) = circulo,
# B (abajo) = cruz, X (arriba) = triangulo, Y (izquierda) = cuadrado.
BUTTON_KEYS = (
    ("start", "Start"), ("select", "Select"),
    ("a", "Circle"), ("b", "Cross"), ("x", "Triangle"), ("y", "Square"),
    ("l", "L1"), ("r", "R1"), ("l3", "L3"), ("r3", "R3"),
)


class DuckStationAdapter(EmulatorAdapter):
    slug = "Duckstation"
    title = "DuckStation"
    systems = ("PlayStation 1",)
    exe_name = "duckstation-qt-x64-ReleaseLTCG.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []
        self.notes: list[str] = []

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "settings.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    @staticmethod
    def _device(bindings: dict[str, Binding], name: str, index: int) -> str | None:
        binding = bindings.get(name)
        if binding is None:
            return None
        if binding.kind == "btn":
            return f"SDL-{index}/Button{binding.index}"
        if binding.kind == "axis":
            sign = "+" if binding.sign > 0 else "-"
            return f"SDL-{index}/{sign}Axis{binding.index}"
        return None

    def build_section(self, player: int, bindings: dict[str, Binding],
                      index: int | None = None) -> list[str]:
        index = player - 1 if index is None else index
        lines = ["Type = AnalogController"]
        for name, key in BUTTON_KEYS:
            value = self._device(bindings, name, index)
            if value:
                lines.append(f"{key} = {value}")
        for name, key in (("up", "Up"), ("down", "Down"),
                          ("left", "Left"), ("right", "Right")):
            binding = bindings.get(name)
            if binding is None:
                continue
            if binding.kind == "hat":
                lines.append(f"{key} = SDL-{index}/DPad{name.capitalize()}")
            else:
                value = self._device(bindings, name, index)
                if value:
                    lines.append(f"{key} = {value}")
        for name, key in (("l2", "L2"), ("r2", "R2")):
            value = self._device(bindings, name, index)
            if not value:
                number = button_number(bindings, name)
                value = f"SDL-{index}/Button{number}" if number is not None else None
            if value:
                lines.append(f"{key} = {value}")
        lines += [
            f"LLeft = SDL-{index}/-LeftX",
            f"LRight = SDL-{index}/+LeftX",
            f"LUp = SDL-{index}/-LeftY",
            f"LDown = SDL-{index}/+LeftY",
            f"RLeft = SDL-{index}/-RightX",
            f"RRight = SDL-{index}/+RightX",
            f"RUp = SDL-{index}/-RightY",
            f"RDown = SDL-{index}/+RightY",
        ]
        return lines

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        chunks = []
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            chunks.append(f"[Pad{player}]  ({pad.name})\n"
                          + "\n".join(self.build_section(player, mapping)))
        return "\n\n".join(chunks)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        sections: dict[str, list[str]] = {}
        self.skipped = []
        self.notes = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        taken: set[int] = set()
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            # DuckStation nombra el mando con su indice de SDL. Se pregunta
            # a SDL: el sitio en la lista del programa no siempre coincide.
            mapped = sdl.find_pad(pad, self.install_dir.parent, taken)
            index = mapped.index if mapped is not None else None
            if index is not None:
                taken.add(index)
            if index is None:
                self.notes.append(
                    f"{pad.name}: SDL no da su indice; se usa el sitio en la lista.")
            sections[f"Pad{player}"] = self.build_section(player, mapping, index)
        if not sections:
            return []
        path = Path(target_dir) / self.config_path.name if target_dir else self.config_path
        lines = read_lines(self.config_path) if target_dir is None else []
        text = "\n".join(replace_sections(lines, sections)) + "\n"
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de PlayStation 1 (DuckStation).")]

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
