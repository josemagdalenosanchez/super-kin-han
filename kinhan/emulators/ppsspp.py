"""Adaptador de PPSSPP: anade el mando a controls.ini sin borrar el teclado."""
from __future__ import annotations

from pathlib import Path

from .. import sdl
from ..mapping import button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

# Codigos NKCODE de PPSSPP.
DPAD = {"up": 19, "down": 20, "left": 21, "right": 22}
# Codigo de XInput por ACCION del PSP (no por nombre del boton).
XINPUT_BTN = {
    "Cross": 96, "Circle": 97, "Square": 99, "Triangle": 100,
    "L": 102, "R": 103, "Start": 108, "Select": 109,
}
# Los mandos genericos usan NKCODE_BUTTON_1 = 188 y siguen por indice.
PAD_BTN_BASE = 188

# Reparto por POSICION, como un DualShock: A (derecha) = circulo,
# B (abajo) = cruz, X (arriba) = triangulo, Y (izquierda) = cuadrado.
ACTION_KEYS = {
    "a": "Circle", "b": "Cross", "x": "Triangle", "y": "Square",
    "start": "Start", "select": "Select", "l": "L", "r": "R",
}

# Palanca del PSP. Codigos de PPSSPP: 4000 = X+, 4001 = X-, 4002 = Y-,
# 4003 = Y+. Ojo: arriba es 4003 y abajo 4002; al reves, el eje sube
# cuando se baja.
ANALOG_KEYS = {
    "An.Up": 4003, "An.Down": 4002, "An.Left": 4001, "An.Right": 4000,
}


class PPSSPPAdapter(EmulatorAdapter):
    slug = "PPSSPP"
    title = "PPSSPP"
    systems = ("PSP",)
    exe_name = "PPSSPPWindows64.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "memstick" / "PSP" / "SYSTEM" / "controls.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    def device_id(self, player: int, pad: PadInfo,
                  taken: set[int] | None = None) -> int:
        """10..19 = mandos genericos; 20..23 = XInput.

        PPSSPP numera los mandos genericos por su indice de SDL, no por el
        sitio en la lista. Se pregunta a SDL; si no responde, se usa el
        sitio en la lista. `taken` evita que dos mandos iguales cojan el
        mismo indice.
        """
        if pad.kind == "xinput":
            return 20 + min(player - 1, 3)
        mapped = sdl.find_pad(pad, self.install_dir.parent, taken)
        if mapped is not None and 0 <= mapped.index < 10:
            return 10 + mapped.index
        return 10 + min(player - 1, 9)

    def codes_for(self, player: int, pad: PadInfo,
                  bindings: dict[str, Binding],
                  device: int | None = None) -> dict[str, str]:
        device = self.device_id(player, pad) if device is None else device
        result: dict[str, str] = {}
        for name, key in ACTION_KEYS.items():
            number = button_number(bindings, name)
            if number is None:
                continue
            if pad.kind == "xinput":
                code = XINPUT_BTN.get(key)
            else:
                code = PAD_BTN_BASE + number
            if code is None:
                continue
            result[key] = f"{device}-{code}"
        for name, code in DPAD.items():
            result[name.capitalize()] = f"{device}-{code}"
        if pad.axes >= 2:
            for key, code in ANALOG_KEYS.items():
                result[key] = f"{device}-{code}"
        return result

    @staticmethod
    def _merge(value: str, token: str) -> str:
        """Cambia el codigo de nuestro dispositivo y deja los otros."""
        device = token.split("-")[0]
        parts = [p.strip() for p in value.split(",") if p.strip()]
        kept = [p for p in parts if not p.startswith(f"{device}-")]
        kept.append(token)
        return ",".join(kept)

    def build_lines(self, pads: list[PadInfo],
                    bindings: dict[str, dict[str, Binding]],
                    original: list[str]) -> list[str]:
        wanted: dict[str, list[str]] = {}
        taken: set[int] = set()
        for player, pad in enumerate(pads[:4], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            device = self.device_id(player, pad, taken)
            if 10 <= device < 20:
                taken.add(device - 10)
            for key, token in self.codes_for(player, pad, mapping, device).items():
                wanted.setdefault(key, []).append(token)
        result: list[str] = []
        seen: set[str] = set()
        for line in original:
            stripped = line.strip()
            if "=" in stripped and not stripped.startswith("["):
                key, _, value = stripped.partition("=")
                key = key.strip()
                if key in wanted:
                    seen.add(key)
                    merged = value.strip()
                    for token in wanted[key]:
                        merged = self._merge(merged, token)
                    result.append(f"{key} = {merged}")
                    continue
            result.append(line)
        missing = [k for k in wanted if k not in seen]
        if missing:
            if not any(l.strip() == "[ControlMapping]" for l in result):
                result.append("")
                result.append("[ControlMapping]")
            for key in missing:
                result.append(f"{key} = {','.join(wanted[key])}")
        return result

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 4)
        if note:
            self.skipped.append(note)
        lines = read_lines(self.config_path)
        if not lines:
            lines = ["[ControlMapping]"]
        text = "\n".join(self.build_lines(pads, bindings, lines)) + "\n"
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, text, note="KINHAN Pad Manager: mandos de PSP (PPSSPP).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        lines = read_lines(self.config_path) or ["[ControlMapping]"]
        return "\n".join(self.build_lines(pads, bindings, lines))

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
