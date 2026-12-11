"""Adaptador de Dolphin: escribe las secciones [GCPadN] de GCPadNew.ini.

Dolphin nombra el mando por su nombre, y dos mandos del mismo modelo se
llaman igual: con `DInput/0/<nombre>` los dos jugadores leen el mismo mando.
El backend SDL si los separa, con un numero por cada nombre repetido:
`SDL/<numero>/<nombre>`.

Ese numero no es el indice del mando: es el orden en que Dolphin cuenta los
mandos que se llaman igual. Para que coincida, se pregunta a SDL3, la misma
libreria que usa el Dolphin nuevo (`kinhan/sdl3.py`).

Los nombres de los controles cambian entre versiones. La 5.0 usa
`Button N`, `Axis N` y `Hat 0 N`; la nueva usa `Button E`, `Pad N` y
`Left Y`. La 5.0 se reconoce porque no tiene `Qt6Core.dll`.
"""
from __future__ import annotations

from pathlib import Path

from .. import sdl, sdl3
from ..mapping import DIRECTIONS, button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines, replace_sections

HAT_LETTERS = {"up": "N", "down": "S", "left": "W", "right": "E"}

BUTTONS = (("a", "Buttons/A"), ("b", "Buttons/B"), ("x", "Buttons/X"),
           ("y", "Buttons/Y"), ("start", "Buttons/Start"),
           ("select", "Buttons/Z"))

# Dolphin nuevo: botones por su nombre de SDL. El nombre va por posicion:
# A derecha, B abajo, X arriba, Y izquierda.
BUTTON_NAMES = {
    "a": "Button E", "b": "Button S", "x": "Button N", "y": "Button W",
    "start": "Start", "select": "Back", "l": "Shoulder L",
    "r": "Shoulder R",
}

# Ejes con los nombres de Dolphin 5.0: numero de eje de SDL y su signo.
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

# Nombres del backend DirectInput, para la 5.0.
STICKS_DINPUT = {
    "Main Stick/Up": "Axis Y-", "Main Stick/Down": "Axis Y+",
    "Main Stick/Left": "Axis X-", "Main Stick/Right": "Axis X+",
    "C-Stick/Up": "Axis Yr-", "C-Stick/Down": "Axis Yr+",
    "C-Stick/Left": "Axis Xr-", "C-Stick/Right": "Axis Xr+",
}


def device_numbers(pads: list[sdl.SdlPad]) -> dict[int, int]:
    """Numero de cada mando de SDL2 dentro de los que se llaman igual."""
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
        """Dolphin nuevo (Qt 6): otros nombres y SDL3."""
        return (self.install_dir / "Qt6Core.dll").is_file()

    def can_map(self, pad: PadInfo) -> bool:
        return pad.kind == "hid"

    def device_string(self, pad: PadInfo, pads3: list, numbers3: dict,
                      taken: set[int]) -> tuple[str, int | None]:
        """Nombre del mando para Dolphin, y su indice si lo hay."""
        if not self.modern:
            self.skipped.append(
                f"{pad.name}: Dolphin 5.0 no separa dos mandos que se llaman "
                f"igual; los dos jugadores usan el mismo")
            return f"DInput/0/{pad.name}", None
        if pads3:
            mapped = sdl3.find_pad(pad, pads3, taken)
            if mapped is not None:
                number = numbers3.get(mapped.index, 0)
                return f"SDL/{number}/{mapped.name}", mapped.index
            self.skipped.append(
                f"{pad.name}: SDL3 no ve este mando; se escribe su nombre de "
                f"DirectInput")
            return f"DInput/0/{pad.name}", None
        # Sin SDL3 se usan los numeros de SDL2, que pueden no coincidir.
        pads2 = sdl.list_pads(self.install_dir.parent)
        mapped2 = sdl.find_pad(pad, self.install_dir.parent, taken, pads=pads2)
        if mapped2 is None:
            self.skipped.append(
                f"{pad.name}: SDL no ve este mando; se usa el backend "
                f"DirectInput")
            return f"DInput/0/{pad.name}", None
        numbers2 = device_numbers(pads2)
        number = numbers2.get(mapped2.index, 0)
        self.skipped.append(
            f"{pad.name}: falta tools/sdl3/SDL3.dll; el numero del mando puede "
            f"no coincidir con el de Dolphin")
        return f"SDL/{number}/{mapped2.name}", mapped2.index

    def build_section(self, player: int, pad: PadInfo,
                      bindings: dict[str, Binding], device: str = "",
                      sdl_backend: bool = True) -> list[str]:
        device = device or f"DInput/0/{pad.name}"
        by_name = sdl_backend and self.modern
        lines = [f"Device = {device}"]
        for name, key in BUTTONS:
            number = button_number(bindings, name)
            if number is None:
                continue
            if by_name and name in BUTTON_NAMES:
                lines.append(f"{key} = `{BUTTON_NAMES[name]}`")
            else:
                lines.append(f"{key} = `Button {number}`")
        for name, key in (("l", "Triggers/L"), ("r", "Triggers/R")):
            number = button_number(bindings, name)
            if number is None:
                continue
            if by_name:
                lines.append(f"{key} = `{BUTTON_NAMES[name]}`")
            else:
                lines.append(f"{key} = `Button {number}`")
        if by_name:
            for name, key in (("l2", "Triggers/L-Analog"),
                              ("r2", "Triggers/R-Analog")):
                if bindings.get(name) is not None:
                    trigger = "Trigger L" if name == "l2" else "Trigger R"
                    lines.append(f"{key} = `{trigger}`")
        for name in DIRECTIONS:
            binding = bindings.get(name)
            if binding is None:
                continue
            key = f"D-Pad/{name.capitalize()}"
            letter = HAT_LETTERS[name]
            if binding.kind == "hat":
                lines.append(f"{key} = `{'Pad' if by_name else 'Hat 0'} {letter}`")
            elif binding.kind == "btn":
                lines.append(f"{key} = `Button {binding.index}`")
        if by_name:
            sticks = STICKS_NEW
        elif sdl_backend:
            sticks = STICKS_OLD
        else:
            sticks = STICKS_DINPUT
        lines += [f"{key} = `{value}`" for key, value in sticks.items()]
        return lines

    def sections(self, pads: list[PadInfo],
                 bindings: dict[str, dict[str, Binding]]
                 ) -> dict[str, list[str]]:
        pads3: list = []
        numbers3: dict = {}
        if self.modern:
            pads3 = sdl3.list_pads()
            if pads3:
                numbers3 = sdl3.device_numbers(pads3)
        taken: set[int] = set()
        result: dict[str, list[str]] = {}
        for player, pad in enumerate(pads[:4], start=1):
            if not self.can_map(pad):
                self.skipped.append(
                    f"{pad.name}: Dolphin solo se configura aqui para mandos DInput")
                continue
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            device, index = self.device_string(pad, pads3, numbers3, taken)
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
        busy = self.busy_note()
        if busy:
            self.skipped.append(busy)
            return []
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
