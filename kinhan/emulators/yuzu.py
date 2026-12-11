"""Adaptador de yuzu (Nintendo Switch): claves player_N de qt-config.ini.

yuzu guarda cada control como texto de SDL:

    player_0_button_a="engine:sdl,port:0,guid:0300...,button:1"
    player_0_button_zl="engine:sdl,port:0,guid:...,axis:2,threshold:0.500000,invert:+"
    player_0_button_dup="engine:sdl,port:0,guid:...,hat:0,direction:up"
    player_0_lstick="axis_x:0,engine:sdl,invert_x:+,port:0,guid:...,axis_y:1,..."

El mando se busca por su GUID, no por su orden. Por eso dos mandos iguales
no se pueden separar: los dos tienen el mismo GUID.
"""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..pads.model import PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter

# Funcion del mando (nombre SDL) -> clave de yuzu. Se asigna por la etiqueta
# del mando: a = boton A, b = boton B, y asi. Igual que en Flycast.
BUTTONS = (
    ("a", "button_a"), ("b", "button_b"), ("x", "button_x"), ("y", "button_y"),
    ("leftshoulder", "button_l"), ("rightshoulder", "button_r"),
    ("lefttrigger", "button_zl"), ("righttrigger", "button_zr"),
    ("leftstick", "button_lstick"), ("rightstick", "button_rstick"),
    ("back", "button_minus"), ("start", "button_plus"),
    ("guide", "button_home"),
    ("dpup", "button_dup"), ("dpdown", "button_ddown"),
    ("dpleft", "button_dleft"), ("dpright", "button_dright"),
)

# Mascaras del hat de SDL -> direccion de yuzu.
HAT_DIRECTION = {
    "1": "up", "2": "right", "4": "down", "8": "left",
    "3": "upright", "6": "downright", "12": "downleft", "9": "upleft",
}

MAX_PLAYERS = 8


def axis_token(token: str) -> tuple[int, str] | None:
    """\"a0\" -> (0, \"+\"). \"-a2\" -> (2, \"-\"). None si no es un eje."""
    sign = "+"
    text = token or ""
    if text[:1] and text[0] in "+-":
        sign = "-" if text[0] == "-" else "+"
        text = text[1:]
    if text[:1] != "a" or not text[1:].isdigit():
        return None
    return int(text[1:]), sign


def button_value(token: str, guid: str) -> str | None:
    """Valor de yuzu para un boton, un eje o un trozo de hat."""
    text = token or ""
    if text[:1] == "b" and text[1:].isdigit():
        return f"engine:sdl,port:0,guid:{guid},button:{text[1:]}"
    axis = axis_token(text)
    if axis is not None:
        index, sign = axis
        return (f"engine:sdl,port:0,guid:{guid},axis:{index},"
                f"threshold:0.500000,invert:{sign}")
    if text[:1] == "h" and "." in text:
        hat, _, mask = text.partition(".")
        direction = HAT_DIRECTION.get(mask)
        if direction:
            return (f"engine:sdl,port:0,guid:{guid},hat:{hat[1:] or '0'},"
                    f"direction:{direction}")
    return None


def stick_value(mapped: sdl.SdlPad, first: str, second: str) -> str | None:
    """Valor de palanca: dos ejes (X e Y)."""
    x = axis_token(mapped.token(first))
    y = axis_token(mapped.token(second))
    if x is None or y is None:
        return None
    return (f"axis_x:{x[0]},engine:sdl,invert_x:{x[1]},port:0,guid:{mapped.guid},"
            f"axis_y:{y[0]},offset_x:0.000000,offset_y:0.000000,"
            f"invert_y:{y[1]},deadzone:0.150000")


def pad_values(mapped: sdl.SdlPad) -> dict[str, str]:
    """Todas las claves de yuzu que se pueden escribir para este mando."""
    guid = mapped.guid
    values: dict[str, str] = {}
    for token_name, key in BUTTONS:
        value = button_value(mapped.token(token_name), guid)
        if value:
            values[key] = value
    left = stick_value(mapped, "leftx", "lefty")
    if left:
        values["lstick"] = left
    right = stick_value(mapped, "rightx", "righty")
    if right:
        values["rstick"] = right
    return values


def player_anchor(lines: list[str]) -> int:
    """Donde empiezan las claves de jugador (dentro de [Controls])."""
    anchor = None
    for index, line in enumerate(lines):
        if line.strip().startswith("player_"):
            anchor = index + 1
    if anchor is not None:
        return anchor
    for index, line in enumerate(lines):
        if line.strip().lower() == "[controls]":
            return index + 1
    return 0


def apply_values(lines: list[str], player: int, values: dict[str, str],
                 anchor: int) -> tuple[list[str], int]:
    """Cambia o anade las claves de un jugador y deja el resto igual."""
    prefix = f"player_{player}_"
    result: list[str] = []
    pending = dict(values)
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(prefix):
            key = stripped[len(prefix):].split("=", 1)[0]
            if key in pending and "\\default" not in key:
                result.append(f'{prefix}{key}="{pending.pop(key)}"')
                continue
        result.append(line)
    if pending:
        block = [f'{prefix}{key}="{value}"' for key, value in pending.items()]
        result[anchor:anchor] = block
        anchor += len(block)
    return result, anchor


class YuzuAdapter(EmulatorAdapter):
    slug = "yuzu"
    title = "yuzu"
    systems = ("Nintendo Switch",)
    exe_name = "yuzu.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    @classmethod
    def locate(cls, arcade_root: Path) -> Path | None:
        base = Path(arcade_root) / "Emulators"
        if not base.is_dir():
            return None
        for child in sorted(base.iterdir()):
            if child.is_dir() and child.name.lower() == "yuzu":
                return child
        return None

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "user" / "config" / "qt-config.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def build_lines(self, pads: list[PadInfo],
                    original: list[str]) -> tuple[list[str], list[str]]:
        """Devuelve las lineas nuevas y los mando que SDL no conoce."""
        result = list(original)
        missing: list[str] = []
        anchor = player_anchor(result)
        root = self.install_dir
        for player, pad in enumerate(pads[:MAX_PLAYERS]):
            mapped = sdl.find_pad(pad, root)
            if mapped is None or not mapped.guid:
                missing.append(f"{pad.name}: SDL no da su nombre y su GUID.")
                continue
            values = pad_values(mapped)
            if not values:
                missing.append(f"{mapped.name}: SDL no da botones para este mando.")
                continue
            result, anchor = apply_values(result, player, values, anchor)
        return result, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, object]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        if not self.config_path.is_file():
            self.skipped.append("No encuentro user/config/qt-config.ini de yuzu.")
            return []
        original = self.config_path.read_text(
            encoding="utf-8", errors="replace").splitlines()
        result, missing = self.build_lines(pads, original)
        self.skipped = missing
        if result == original:
            return []
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, "\n".join(result) + "\n",
            note="KINHAN Pad Manager: mandos de Nintendo Switch (yuzu).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, object]]) -> str:
        if not self.config_path.is_file():
            return ""
        original = self.config_path.read_text(
            encoding="utf-8", errors="replace").splitlines()
        result, missing = self.build_lines(pads, original)
        changed = [line for line in result
                   if line.startswith("player_") and "\\default" not in line]
        text = "\n".join(changed)
        if missing:
            text += "\n\n" + "\n".join(f"AVISO: {m}" for m in missing)
        return text

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
