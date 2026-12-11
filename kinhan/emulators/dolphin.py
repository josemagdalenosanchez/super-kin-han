"""Adaptador de Dolphin: escribe las secciones [GCPadN] de GCPadNew.ini.

Dolphin nombra el mando por su nombre, y dos mandos del mismo modelo se
llaman igual: con `DInput/0/<nombre>` los dos jugadores leen el mismo mando.
El backend SDL si los separa, con un numero por cada nombre repetido:
`SDL/<numero>/<nombre>`. Ese numero no es el indice de SDL: es el orden en
que Dolphin cuenta los mandos que se llaman igual.

Los nombres de los controles dependen de la version de Dolphin. La 5.0 usa
`Button N`, `Axis N` y `Hat 0 N`; la nueva usa `Pad N` y `Left Y`.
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

# Ejes, con los nombres de Dolphin 5.0: numero de eje de SDL y su signo.
STICKS_OLD = {
    "Main Stick/Up": "Axis 1-", "Main Stick/Down": "Axis 1+",
    "Main Stick/Left": "Axis 0-", "Main Stick/Right": "Axis 0+",
    "C-Stick/Up": "Axis 3-", "C-Stick/Down": "Axis 3+",
    "C-Stick/Left": "Axis 2-", "C-Stick/Right": "Axis 2+",
}

# Ejes con nombre, como los lee la version nueva de Dolphin.
STICKS_NEW = {
    "Main Stick/Up": "Left Y+", "Main Stick/Down": "Left Y-",
    "Main Stick/Left": "Left X-", "Main Stick/Right": "Left X+",
    "C-Stick/Up": "Right Y+", "C-Stick/Down": "Right Y-",
    "C-Stick/Left": "Right X-", "C-Stick/Right": "Right X+",
}


def device_numbers(pads: list[sdl.SdlPad]) -> dict[int, int]:
    """Numero de cada mando dentro de los que se llaman igual.

    Dolphin 5.0 numera los mandos asi: dos mandos con el mismo nombre toman
    los numeros 0 y 1, en el orden en que SDL los da.
    """
    counts: dict[str, int] = {}
    numbers: dict[int, int] = {}
    for pad in sorted(pads, key=lambda item: item.index):
        numbers[pad.index] = counts.get(pad.name, 0)
        counts[pad.name] = numbers[pad.index] + 1
    return numbers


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

    @property
    def modern(self) -> bool:
        """Dolphin nuevo (Qt 6): otros nombres de eje y de cruceta."""
        return (self.install_dir / "Qt6Core.dll").is_file()

    def can_map(self, pad: PadInfo) -> bool:
        return pad.kind == "hid"

    def devices(self) -> list[sdl.SdlPad]:
        return sdl.list_pads(self.install_dir.parent)

    def device_string(self, pad: PadInfo, devices: list[sdl.SdlPad],
                      numbers: dict[int, int],
                      taken: set[int]) -> tuple[str, int | None]:
        """Nombre del mando para Dolphin, y su indice de SDL si lo hay.

        Dolphin 5.0 lleva una SDL vieja que no ve los mandos de Switch, asi
        que solo la version nueva usa SDL. Con la 5.0 se escribe el nombre
        de DirectInput, que es el unico que le llega.
        """
        if not self.modern:
            self.skipped.append(
                f"{pad.name}: Dolphin 5.0 no separa dos mandos que se llaman "
                f"igual; los dos jugadores usan el mismo")
            return f"DInput/0/{pad.name}", None
        mapped = sdl.find_pad(pad, self.install_dir.parent,
                              taken, pads=devices)
        if mapped is None:
            self.skipped.append(
                f"{pad.name}: SDL no ve este mando; se usa el backend "
                f"DirectInput (dos mandos iguales no se pueden separar asi)")
            return f"DInput/0/{pad.name}", None
        number = numbers.get(mapped.index, 0)
        return f"SDL/{number}/{mapped.name}", mapped.index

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
            letter = HAT_LETTERS[name]
            if binding.kind == "hat":
                if sdl_backend and self.modern:
                    lines.append(f"{key} = `Pad {letter}`")
                else:
                    lines.append(f"{key} = `Hat 0 {letter}`")
            elif binding.kind == "btn":
                lines.append(f"{key} = `Button {binding.index}`")
        if sdl_backend and self.modern:
            sticks = STICKS_NEW
        elif sdl_backend:
            sticks = STICKS_OLD
        else:
            sticks = {
                "Main Stick/Up": "Axis Y-", "Main Stick/Down": "Axis Y+",
                "Main Stick/Left": "Axis X-", "Main Stick/Right": "Axis X+",
                "C-Stick/Up": "Axis Yr-", "C-Stick/Down": "Axis Yr+",
                "C-Stick/Left": "Axis Xr-", "C-Stick/Right": "Axis Xr+",
            }
        lines += [f"{key} = `{value}`" for key, value in sticks.items()]
        return lines

    def sections(self, pads: list[PadInfo],
                 bindings: dict[str, dict[str, Binding]]
                 ) -> dict[str, list[str]]:
        devices = self.devices()
        numbers = device_numbers(devices)
        taken: set[int] = set()
        result: dict[str, list[str]] = {}
        for player, pad in enumerate(pads[:4], start=1):
            if not self.can_map(pad):
                self.skipped.append(
                    f"{pad.name}: Dolphin solo se configura aqui para mandos DInput")
                continue
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            device, index = self.device_string(pad, devices, numbers, taken)
            if index is not None:
                taken.add(index)
            result[f"GCPad{player}"] = self.build_section(
                player, pad, mapping, device, index is not None)
        return result

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        chunks = []
        for name, lines in self.sections(pads, bindings).items():
            chunks.append(f"[{name}]\n" + "\n".join(lines))
        return "\n\n".join(chunks)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        sections = self.sections(pads, bindings)
        if not sections:
            return []
        path = Path(target_dir) / self.config_path.name if target_dir else self.config_path
        lines = read_lines(self.config_path) if target_dir is None else []
        text = "\n".join(replace_sections(lines, sections)) + "\n"
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de GameCube (Dolphin).")]

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
