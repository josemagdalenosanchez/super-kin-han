"""Adaptador de Dolphin: escribe las secciones [GCPadN] de GCPadNew.ini.

Dolphin nombra el mando por su nombre, y dos mandos del mismo modelo se
llaman igual: con `DInput/0/<nombre>` los dos jugadores leen el mismo mando.
Por eso se usa el backend SDL, que si distingue dos mandos iguales por su
indice: `SDL/<indice>/<nombre>`.
"""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..mapping import DIRECTIONS, button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines, replace_sections

HAT_LETTERS = {"up": "N", "down": "S", "left": "W", "right": "E"}

BUTTONS = (("a", "Buttons/A"), ("b", "Buttons/B"), ("x", "Buttons/X"),
           ("y", "Buttons/Y"), ("start", "Buttons/Start"),
           ("select", "Buttons/Z"))

# Ejes con nombre de SDL: valen para cualquier mando con mapeo de SDL.
STICKS_SDL = {
    "Main Stick/Up": "Left Y-", "Main Stick/Down": "Left Y+",
    "Main Stick/Left": "Left X-", "Main Stick/Right": "Left X+",
    "C-Stick/Up": "Right Y-", "C-Stick/Down": "Right Y+",
    "C-Stick/Left": "Right X-", "C-Stick/Right": "Right X+",
}

# Nombres del backend DirectInput, para cuando SDL no ve el mando.
STICKS_DINPUT = {
    "Main Stick/Up": "Axis Y-", "Main Stick/Down": "Axis Y+",
    "Main Stick/Left": "Axis X-", "Main Stick/Right": "Axis X+",
    "C-Stick/Up": "Axis Yr-", "C-Stick/Down": "Axis Yr+",
    "C-Stick/Left": "Axis Xr-", "C-Stick/Right": "Axis Xr+",
}


class DolphinAdapter(EmulatorAdapter):
    slug = "Nintendo GameCube & Wii"
    title = "Dolphin"
    systems = ("GameCube", "Wii")
    exe_name = "Dolphin.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "User" / "Config" / "GCPadNew.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return pad.kind == "hid"

    def device_string(self, pad: PadInfo,
                      taken: set[int]) -> tuple[str, int | None]:
        """Nombre del mando para Dolphin, y su indice de SDL si lo hay."""
        mapped = sdl.find_pad(pad, self.install_dir.parent, taken)
        if mapped is not None:
            return f"SDL/{mapped.index}/{mapped.name}", mapped.index
        self.skipped.append(
            f"{pad.name}: SDL no ve este mando; se usa el backend DirectInput "
            f"(dos mandos iguales no se pueden separar asi)")
        return f"DInput/0/{pad.name}", None

    def build_section(self, player: int, pad: PadInfo,
                      bindings: dict[str, Binding], device: str = "",
                      sdl_backend: bool = True) -> list[str]:
        device = device or f"DInput/0/{pad.name}"
        lines = [f"Device = {device}"]
        for name, key in BUTTONS:
            number = button_number(bindings, name)
            if number is not None:
                lines.append(f"{key} = `Button {number}`")
        for name, key in (("l", "Triggers/L"), ("r", "Triggers/R")):
            number = button_number(bindings, name)
            if number is not None:
                lines.append(f"{key} = `Button {number}`")
        for name in DIRECTIONS:
            binding = bindings.get(name)
            if binding is None:
                continue
            key = f"D-Pad/{name.capitalize()}"
            if binding.kind == "hat":
                letter = HAT_LETTERS[name]
                lines.append(f"{key} = `{'Pad' if sdl_backend else 'Hat 0'} {letter}`")
            elif binding.kind == "btn":
                lines.append(f"{key} = `Button {binding.index}`")
        sticks = STICKS_SDL if sdl_backend else STICKS_DINPUT
        lines += [f"{key} = `{value}`" for key, value in sticks.items()]
        return lines

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        chunks = []
        taken: set[int] = set()
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            device, index = self.device_string(pad, taken)
            if index is not None:
                taken.add(index)
            chunks.append(f"[GCPad{player}]  ({pad.name})\n"
                          + "\n".join(self.build_section(
                              player, pad, mapping, device, index is not None)))
        return "\n\n".join(chunks)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        sections: dict[str, list[str]] = {}
        self.skipped = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        taken: set[int] = set()
        for player, pad in enumerate(pads[:4], start=1):
            if not self.can_map(pad):
                self.skipped.append(
                    f"{pad.name}: Dolphin solo se configura aqui para mandos DInput")
                continue
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            device, index = self.device_string(pad, taken)
            if index is not None:
                taken.add(index)
            sections[f"GCPad{player}"] = self.build_section(
                player, pad, mapping, device, index is not None)
        if not sections:
            return []
        path = Path(target_dir) / self.config_path.name if target_dir else self.config_path
        lines = read_lines(self.config_path) if target_dir is None else []
        text = "\n".join(replace_sections(lines, sections)) + "\n"
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de GameCube (Dolphin).")]

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
