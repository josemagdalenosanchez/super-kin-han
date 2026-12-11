"""Adaptador de Flycast: archivo mappings\\SDL_<nombre del mando>.cfg.

Flycast usa los numeros de SDL. Por eso el mapa se arma con lo que responde
SDL para ese mando, no con los indices de DirectInput.
"""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter

# Boton de Dreamcast -> funcion del mapa SDL.
# Se reparte por posicion: A abajo, B derecha, X izquierda, Y arriba.
DREAMCAST = (
    ("btn_a", "b"), ("btn_b", "a"), ("btn_x", "x"), ("btn_y", "y"),
    ("btn_z", "leftshoulder"), ("btn_c", "rightshoulder"),
    ("btn_start", "start"), ("btn_menu", "back"),
    ("btn_dpad1_up", "dpup"), ("btn_dpad1_down", "dpdown"),
    ("btn_dpad1_left", "dpleft"), ("btn_dpad1_right", "dpright"),
)

# Control de Dreamcast -> eje del mapa SDL y su signo.
ANALOG = (
    ("btn_analog_left", "leftx", "-"),
    ("btn_analog_right", "leftx", "+"),
    ("btn_analog_up", "lefty", "-"),
    ("btn_analog_down", "lefty", "+"),
    ("axis2_left", "rightx", "-"),
    ("axis2_right", "rightx", "+"),
    ("axis2_up", "righty", "-"),
    ("axis2_down", "righty", "+"),
    ("btn_trigger_left", "lefttrigger", "+"),
    ("btn_trigger_right", "righttrigger", "+"),
)


def _button(value: str) -> str | None:
    """\"b3\" -> \"3\". None si no es un boton."""
    if value[:1] == "b":
        number = value[1:]
        return number if number.isdigit() else None
    return None


def _axis(value: str) -> str | None:
    """\"a0\" -> \"0\". None si no es un eje."""
    if value[:1] == "a":
        number = value[1:]
        return number if number.isdigit() else None
    return None


class FlycastAdapter(EmulatorAdapter):
    slug = "Flycast"
    title = "Flycast"
    systems = ("Sega Naomi", "Sega Naomi 2")
    exe_name = "flycast.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    def config_files(self) -> list[Path]:
        return sorted(self.mappings_dir.glob("SDL_*.cfg"))

    @property
    def mappings_dir(self) -> Path:
        return self.install_dir / "mappings"

    @property
    def emu_cfg(self) -> Path:
        return self.install_dir / "emu.cfg"

    def mapping_path(self, name: str) -> Path:
        return self.mappings_dir / f"SDL_{sdl.safe_filename(name)}.cfg"

    def build_text(self, mapped: sdl.SdlPad) -> str:
        """Archivo de mapeo completo para un mando de SDL."""
        analog: list[str] = []
        for slot, (target, token, sign) in enumerate(ANALOG):
            value = mapped.token(token)
            if "trigger" in target:
                number = _button(value)
                if number is not None:
                    analog.append(f"bind{slot} = {number}:{target}")
                    continue
            axis = _axis(value)
            if axis is not None:
                analog.append(f"bind{slot} = {axis}{sign}:{target}")
        digital: list[str] = []
        for slot, (target, token) in enumerate(DREAMCAST):
            number = _button(mapped.token(token))
            if number is not None:
                digital.append(f"bind{slot} = {number}:{target}")
        lines = ["[analog]"] + analog + ["", "[digital]"] + digital
        lines += ["", "[emulator]", "dead_zone = 10",
                  f"mapping_name = {mapped.name}", "rumble_power = 100",
                  "version = 3"]
        return "\n".join(lines) + "\n"

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        chunks = []
        for pad in pads:
            mapped = sdl.find_pad(pad, self.install_dir.parent)
            if mapped is None:
                chunks.append(f"{pad.summary()}: SDL no conoce este mando")
                continue
            chunks.append(f"{self.mapping_path(mapped.name)}  ({mapped.name})\n"
                          + self.build_text(mapped))
        return "\n".join(chunks)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        results: list[WriteResult] = []
        root = self.install_dir.parent
        for pad in pads:
            mapped = sdl.find_pad(pad, root)
            if mapped is None:
                self.skipped.append(f"{pad.summary()}: SDL no da su nombre")
                continue
            path = self.mapping_path(mapped.name)
            if target_dir:
                path = Path(target_dir) / "mappings" / path.name
            results.append(write_with_backup(
                path, self.build_text(mapped),
                note="KINHAN Pad Manager: mandos de Sega Naomi (Flycast)."))
        return results

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.mappings_dir}"
