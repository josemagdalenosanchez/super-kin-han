"""Adaptador de Dolphin: escribe las secciones [GCPadN] de GCPadNew.ini."""
from __future__ import annotations

from pathlib import Path

from ..mapping import DIRECTIONS, button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines, replace_sections

HAT_LETTERS = {"up": "N", "down": "S", "left": "W", "right": "E"}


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

    def build_section(self, player: int, pad: PadInfo,
                      bindings: dict[str, Binding]) -> list[str]:
        lines = [f"Device = DInput/0/{pad.name}"]
        for name, key in (("a", "Buttons/A"), ("b", "Buttons/B"),
                          ("x", "Buttons/X"), ("y", "Buttons/Y"),
                          ("start", "Buttons/Start"),
                          ("select", "Buttons/Z")):
            number = button_number(bindings, name)
            if number is not None:
                lines.append(f"{key} = `Button {number}`")
        for name, key in (("l", "Triggers/L"), ("r", "Triggers/R")):
            number = button_number(bindings, name)
            if number is not None:
                lines.append(f"{key} = `Button {number}`")
        for name, key in (("up", "D-Pad/Up"), ("down", "D-Pad/Down"),
                          ("left", "D-Pad/Left"), ("right", "D-Pad/Right")):
            binding = bindings.get(name)
            if binding is None:
                continue
            if binding.kind == "hat":
                lines.append(f"{key} = `Hat 0 {HAT_LETTERS[name]}`")
            elif binding.kind == "btn":
                lines.append(f"{key} = `Button {binding.index}`")
        lines += [
            "Main Stick/Up = `Axis Y-`",
            "Main Stick/Down = `Axis Y+`",
            "Main Stick/Left = `Axis X-`",
            "Main Stick/Right = `Axis X+`",
            "C-Stick/Up = `Axis Yr-`",
            "C-Stick/Down = `Axis Yr+`",
            "C-Stick/Left = `Axis Xr-`",
            "C-Stick/Right = `Axis Xr+`",
        ]
        return lines

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        chunks = []
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            chunks.append(f"[GCPad{player}]  ({pad.name})\n"
                          + "\n".join(self.build_section(player, pad, mapping)))
        return "\n\n".join(chunks)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        sections: dict[str, list[str]] = {}
        self.skipped = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        for player, pad in enumerate(pads[:4], start=1):
            if not self.can_map(pad):
                self.skipped.append(
                    f"{pad.name}: Dolphin solo se configura aqui para mandos DInput")
                continue
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            sections[f"GCPad{player}"] = self.build_section(player, pad, mapping)
        if not sections:
            return []
        path = Path(target_dir) / self.config_path.name if target_dir else self.config_path
        lines = read_lines(self.config_path) if target_dir is None else []
        text = "\n".join(replace_sections(lines, sections)) + "\n"
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de GameCube (Dolphin).")]

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
