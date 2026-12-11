"""Adaptador de MAME: escribe un controlador (ctrlr) en XML."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from ..mapping import DIRECTIONS, button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter

CTRLR_NAME = "kinhan"

# Orden de los puertos de boton de MAME.
BUTTON_PORTS = (
    ("a", "P%d_BUTTON1"), ("b", "P%d_BUTTON2"),
    ("x", "P%d_BUTTON3"), ("y", "P%d_BUTTON4"),
    ("l", "P%d_BUTTON5"), ("r", "P%d_BUTTON6"),
)

HEADER = """; Controlador generado por KINHAN Pad Manager
; Creado: {date}
; Mando {player}: {name}
; No editar a mano.
"""


def hat_or_button(player: int, bindings: dict[str, Binding], name: str) -> str | None:
    binding = bindings.get(name)
    if binding is None:
        return None
    if binding.kind == "hat":
        return f"JOYCODE_{player}_HAT1{name.upper()}"
    if binding.kind == "btn":
        return f"JOYCODE_{player}_BUTTON{binding.index + 1}"
    return None


class MAMEAdapter(EmulatorAdapter):
    slug = "MAME"
    title = "MAME"
    systems = ("Arcade",)
    exe_name = "mame64.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []
        # Hay varias copias de MAME en el disco y cada sistema usa la suya.
        name = self.install_dir.name
        if name.lower() != "mame":
            self.title = f"MAME ({name})"

    def config_files(self) -> list[Path]:
        return [self.install_dir / "mame.ini", self.ctrlr_path]

    @property
    def ctrlr_path(self) -> Path:
        return self.install_dir / "ctrlr" / f"{CTRLR_NAME}.cfg"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def build_xml(self, pads: list[PadInfo],
                  bindings: dict[str, dict[str, Binding]]) -> str:
        today = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = ['<mameconfig version="10">', '\t<system name="default">', "\t\t<input>"]
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            lines.append(f"\t\t\t<!-- P{player}: {pad.name} -->")
            for name in DIRECTIONS:
                code = hat_or_button(player, mapping, name)
                if not code:
                    continue
                lines.append(f'\t\t\t<port type="P{player}_JOYSTICK_{name.upper()}">')
                lines.append(f'\t\t\t\t<newseq type="standard">{code}</newseq>')
                lines.append("\t\t\t</port>")
            for name, port in BUTTON_PORTS:
                number = button_number(mapping, name)
                if number is None:
                    continue
                lines.append(f'\t\t\t<port type="{port % player}">')
                lines.append(f'\t\t\t\t<newseq type="standard">'
                             f'JOYCODE_{player}_BUTTON{number + 1}</newseq>')
                lines.append("\t\t\t</port>")
            for name, port in (("start", "P%d_START"), ("select", "P%d_COIN")):
                number = button_number(mapping, name)
                if number is None:
                    continue
                lines.append(f'\t\t\t<port type="{port % player}">')
                lines.append(f'\t\t\t\t<newseq type="standard">'
                             f'JOYCODE_{player}_BUTTON{number + 1}</newseq>')
                lines.append("\t\t\t</port>")
        lines += ["\t\t</input>", "\t</system>", "</mameconfig>", ""]
        header = HEADER.format(
            date=today, player=1,
            name=", ".join(p.name for p in pads[:4]) or "-")
        return header + "\n".join(lines)

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        return self.build_xml(pads, bindings)

    def _enable_ctrlr(self) -> WriteResult | None:
        ini = self.install_dir / "mame.ini"
        if not ini.is_file():
            return None
        text = ini.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        changed = False
        for index, line in enumerate(lines):
            if line.strip().startswith("ctrlr") and not line.strip().startswith("ctrlrpath"):
                if line.split()[-1:] != [CTRLR_NAME]:
                    lines[index] = f"ctrlr                     {CTRLR_NAME}"
                    changed = True
                break
        else:
            lines.append(f"ctrlr                     {CTRLR_NAME}")
            changed = True
        if not changed:
            return None
        return write_with_backup(
            ini, "\n".join(lines) + "\n",
            note=f"KINHAN Pad Manager: ctrlr activado ({CTRLR_NAME}).")

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        if target_dir is not None:
            target = Path(target_dir) / f"{CTRLR_NAME}.cfg"
        else:
            target = self.ctrlr_path
            target.parent.mkdir(parents=True, exist_ok=True)
        xml = self.build_xml(pads, bindings)
        results = [write_with_backup(
            target, xml, note="KINHAN Pad Manager: controlador de mandos (MAME).")]
        if target_dir is None:
            ini_result = self._enable_ctrlr()
            if ini_result is not None:
                results.append(ini_result)
        return results

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | ctrlr {self.ctrlr_path}"
