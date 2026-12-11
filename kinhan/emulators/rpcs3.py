"""Adaptador de RPCS3: escribe los mandos en Default.yml.

RPCS3 guarda los mandos en `config/input_configs/global/Default.yml`, con
un bloque por jugador:

    Player 2 Input:
      Handler: SDL
      Device: Nintendo Switch Pro Controller 2
      Config:
        Cross: South
        ...

El campo `Device` lleva el nombre del mando y, detras, un numero. Ese numero
cuenta los mandos que se llaman igual: el primero es 1, el segundo es 2. No
es un indice fijo de Windows, asi que se pregunta a SDL3, la misma libreria
que usa RPCS3, para que el numero coincida con el suyo (`kinhan/sdl3.py`).

Si el jugador tenia el bloque vacio (`Handler: "Null"`), se le escribe el
reparto estandar de botones. Los demas valores (zonas muertas, LED, palancas
invertidas) se quedan como estaban.
"""
from __future__ import annotations

import re
from pathlib import Path

from .. import sdl3
from ..mapping import pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

# Nombre de los controles en RPCS3 (handler SDL).
# Sirve igual para un mando Xbox y para un Switch: son los nombres de SDL.
CONTROLS = {
    "Left Stick Left": "LS X-", "Left Stick Down": "LS Y-",
    "Left Stick Right": "LS X+", "Left Stick Up": "LS Y+",
    "Right Stick Left": "RS X-", "Right Stick Down": "RS Y-",
    "Right Stick Right": "RS X+", "Right Stick Up": "RS Y+",
    "Start": "Start", "Select": "Back", "PS Button": "Back&Start,Guide",
    "Square": "West", "Cross": "South", "Circle": "East", "Triangle": "North",
    "Left": "Left", "Down": "Down", "Right": "Right", "Up": "Up",
    "R1": "RB", "R2": "RT", "R3": "RS",
    "L1": "LB", "L2": "LT", "L3": "LS",
}

# Nombre que SDL (y por tanto RPCS3) da a mandos conocidos, por fabricante y
# producto. Se usa cuando SDL no ve el mando en ese momento: el de
# DirectInput ("Wireless Gamepad") no le sirve a RPCS3.
SDL_NAMES = {
    (0x057E, 0x2009): "Nintendo Switch Pro Controller",
    (0x0F0D, 0x00C1): "HORIPAD S",
    (0x054C, 0x05C4): "PS4 Controller",
    (0x054C, 0x09CC): "PS4 Controller",
    (0x045E, 0x028E): "Xbox 360 Controller",
    (0x045E, 0x0B13): "Xbox One Controller",
}

PLAYER = re.compile(r"^Player (\d+) Input:\s*$")
INDENT = "  "


def _quote(value: str) -> str:
    """Valor tal y como lo escribe RPCS3."""
    if "," in value:
        return f'"{value}"'
    return value


def _block_bounds(lines: list[str]) -> dict[int, tuple[int, int]]:
    """Lineas de inicio y fin de cada bloque `Player N Input:`."""
    starts: list[tuple[int, int]] = []
    for index, line in enumerate(lines):
        match = PLAYER.match(line)
        if match:
            starts.append((int(match.group(1)), index))
    found: dict[int, tuple[int, int]] = {}
    for position, (player, index) in enumerate(starts):
        end = starts[position + 1][1] if position + 1 < len(starts) else len(lines)
        found[player] = (index, end)
    return found


def _config_bounds(lines: list[str], start: int, end: int) -> tuple[int, int] | None:
    """Lineas de la seccion `  Config:` dentro de un bloque."""
    for index in range(start + 1, end):
        if lines[index].strip() == "Config:":
            stop = end
            for other in range(index + 1, end):
                stripped = lines[other]
                if not stripped.strip():
                    continue
                if len(stripped) - len(stripped.lstrip()) <= 2:
                    stop = other
                    break
            return index, stop
    return None


def _set_top(lines: list[str], start: int, end: int, key: str,
             value: str) -> None:
    """Cambia una clave de dos espacios de sangria (`Handler`, `Device`)."""
    for index in range(start + 1, end):
        line = lines[index]
        if line.startswith(INDENT) and not line.startswith(INDENT + " "):
            if line.strip().split(":", 1)[0].strip() == key:
                lines[index] = f"{INDENT}{key}: {_quote(value)}"
                return
    position = start + 1
    while position < end and lines[position].strip() in ("Config:", "Buddy Device: \"\""):
        position += 1
    lines.insert(position, f"{INDENT}{key}: {_quote(value)}")


def set_controls(lines: list[str], start: int, end: int) -> None:
    """Pone los botones estandar en la seccion Config del jugador."""
    bounds = _config_bounds(lines, start, end)
    if bounds is None:
        lines.insert(start + 1, f"{INDENT}Config:")
        bounds = (start + 1, start + 2)
    first, stop = bounds
    for key, value in CONTROLS.items():
        found = None
        for index in range(first + 1, stop):
            line = lines[index]
            if not line.startswith(INDENT + "  "):
                continue
            name = line.strip().split(":", 1)[0].strip()
            if name == key:
                found = index
                break
        if found is not None:
            lines[found] = f"{INDENT}  {key}: {_quote(value)}"
        else:
            lines.insert(stop, f"{INDENT}  {key}: {_quote(value)}")
            stop += 1


def empty_block(player: int) -> list[str]:
    """Bloque completo de un jugador, por si el archivo no lo tiene."""
    lines = [f"Player {player} Input:", f"{INDENT}Handler: \"Null\"",
             f"{INDENT}Device: \"Null\"", f"{INDENT}Config:"]
    lines += [f"{INDENT}  {key}: \"\"" for key in CONTROLS]
    lines += [f"{INDENT}  Left Stick Deadzone: 8000",
              f"{INDENT}  Right Stick Deadzone: 8000"]
    lines.append(f"{INDENT}Buddy Device: \"Null\"")
    return lines


class RPCS3Adapter(EmulatorAdapter):
    slug = "Sony PlayStation 3"
    title = "RPCS3"
    systems = ("PlayStation 3",)
    exe_name = "rpcs3.exe"

    def __init__(self, install_dir: Path, sdl_pads: list | None = None) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []
        self.notes: list[str] = []
        # None = preguntar a SDL3 (lo normal). Una lista = pruebas.
        self._sdl_pads = sdl_pads

    @property
    def config_path(self) -> Path:
        return (self.install_dir / "config" / "input_configs" / "global"
                / "Default.yml")

    def config_files(self) -> list[Path]:
        return [self.config_path]

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def device_names(self, pads: list[PadInfo]) -> dict[str, str]:
        """Nombre que RPCS3 usa para cada mando: `Nombre 1`, `Nombre 2`...

        El numero se cuenta por el orden de los jugadores, no por el indice
        de SDL: SDL no siempre ve los dos mandos a la vez, y RPCS3 solo
        necesita que el primero sea 1 y el segundo 2.
        """
        sdl_pads = (sdl3.list_pads() if self._sdl_pads is None
                    else list(self._sdl_pads))
        names: dict[str, str] = {}
        counts: dict[str, int] = {}
        for pad in pads:
            label = ""
            if sdl_pads:
                # Solo el nombre: el numero lo pone el orden de los jugadores.
                mapped = sdl3.find_pad(pad, sdl_pads, set())
                if mapped is not None:
                    label = mapped.name
            label = label or SDL_NAMES.get((pad.vendor_id, pad.product_id), "")
            if not label:
                label = pad.name
                self.notes.append(
                    f"{pad.name}: no se conoce el nombre que le da SDL; se "
                    "escribe su nombre de DirectInput")
            counts[label] = counts.get(label, 0) + 1
            names[pad.uid] = f"{label} {counts[label]}"
        return names

    def build_lines(self, pads: list[PadInfo],
                    bindings: dict[str, dict[str, Binding]],
                    original: list[str]) -> tuple[list[str], list[str]]:
        lines = list(original)
        missing: list[str] = []
        names = self.device_names(pads)
        for player, pad in enumerate(pads, start=1):
            if player > 7:
                missing.append(f"{pad.name}: RPCS3 solo tiene 7 jugadores")
                continue
            bounds = _block_bounds(lines).get(player)
            if bounds is None:
                lines += empty_block(player)
                bounds = _block_bounds(lines)[player]
            start, end = bounds
            name = names.get(pad.uid, pad.name)
            if not name.strip():
                missing.append(f"{pad.name}: sin nombre para RPCS3")
                continue
            _set_top(lines, start, end, "Handler", "SDL")
            _set_top(lines, start, end, "Device", name)
            set_controls(lines, start, end)
            # El jugador 1 usa el aparato de verdad; un "buddy" lo sustituiria.
            for index in range(start + 1, end):
                if lines[index].strip().startswith("Buddy Device:"):
                    lines[index] = f'{INDENT}Buddy Device: ""'
                    break
        return lines, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        self.notes = []
        busy = self.busy_note()
        if busy:
            self.skipped.append(busy)
            return []
        note = self.capacity_note(pads, 7)
        if note:
            self.skipped.append(note)
        lines = read_lines(self.config_path)
        if not lines:
            self.skipped.append("No encuentro el archivo Default.yml de RPCS3.")
            return []
        result, missing = self.build_lines(pads, bindings, lines)
        self.skipped = missing
        if result == lines:
            return []
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, "\n".join(result) + "\n",
            note="KINHAN Pad Manager: mandos de PlayStation 3 (RPCS3).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        names = self.device_names(pads)
        rows = [f"jugador {player}: {pad.name} -> {names.get(pad.uid, '?')}"
                for player, pad in enumerate(pads, start=1)]
        text = "\n".join(rows) or "(sin cambios)"
        text += ("\n\nLos botones se escriben con el reparto estandar de SDL; "
                 "zonas muertas y LED no se tocan.")
        return text

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
