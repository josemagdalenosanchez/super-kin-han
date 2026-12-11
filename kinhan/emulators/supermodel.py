"""Adaptador de Supermodel: escribe las claves Input... de la seccion [ Global ]."""
from __future__ import annotations

from pathlib import Path

from ..mapping import button_number, pad_bindings
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

SECTION = "Global"

# Accion de Supermodel -> funcion del mando.
# Los cuatro botones de la derecha son Guard, Escape, Punch y Kick,
# igual que el reparto por defecto del emulador.
FACE = (
    ("Guard", "a"), ("Escape", "b"), ("Punch", "x"), ("Kick", "y"),
    ("Shift", "a"), ("Beat", "x"), ("Charge", "y"), ("Jump", "b"),
    ("ShortPass", "a"), ("LongPass", "b"), ("Shoot", "x"),
)

# Coche: pedal, freno, freno de mano, vista y cambio.
# Son claves globales de Supermodel, no llevan numero de jugador.
DRIVE = (
    ("InputAccelerator", "a"),
    ("InputBrake", "b"),
    ("InputHandBrake", "x"),
    ("InputViewChange", "y"),
    ("InputGearShiftUp", "r"),
    ("InputGearShiftDown", "l"),
)

# Volante digital: stick izquierdo y cruceta.
STEERING = (
    ("InputSteeringLeft", "XAXIS_NEG", "POV1_LEFT"),
    ("InputSteeringRight", "XAXIS_POS", "POV1_RIGHT"),
)

# Direccion -> ejes y POV. El stick izquierdo y la cruceta mueven lo mismo.
DIRECTIONS = (
    ("JoyUp", "YAXIS_NEG", "POV1_UP"),
    ("JoyDown", "YAXIS_POS", "POV1_DOWN"),
    ("JoyLeft", "XAXIS_NEG", "POV1_LEFT"),
    ("JoyRight", "XAXIS_POS", "POV1_RIGHT"),
)


def _section_of(line: str) -> str | None:
    text = line.strip()
    if len(text) > 2 and text.startswith("[") and text.endswith("]"):
        return text[1:-1].strip()
    return None


def _join(original: str, tokens: list[str], joy: str) -> str:
    """Pone nuestros controles y deja los del teclado y los de otros mandos."""
    text = original.strip()
    comment = ""
    if ";" in text:
        text, _, tail = text.partition(";")
        comment = "  ;" + tail
    text = text.strip()
    inner = text[1:-1] if len(text) >= 2 and text[0] == '"' and text[-1] == '"' else text
    kept = [p.strip() for p in inner.split(",") if p.strip()]
    kept = [p for p in kept if p.upper() != "NONE"
            and not p.upper().startswith(joy + "_")]
    kept.extend(tokens)
    return '"' + ",".join(kept) + '"' + comment


def set_keys(lines: list[str], section: str,
             wanted: dict[str, list[str]]) -> list[str]:
    """Cambia solo estas claves, dentro de esta seccion."""
    out: list[str] = []
    pending = dict(wanted)
    inside = False
    end_at: int | None = None
    for line in lines:
        name = _section_of(line)
        if name is not None:
            if inside and end_at is None:
                end_at = len(out)
            inside = name.lower() == section.lower()
            out.append(line)
            continue
        if inside:
            stripped = line.strip()
            if "=" in stripped and not stripped.startswith(";"):
                key, _, value = stripped.partition("=")
                key = key.strip()
                if key in pending:
                    tokens = pending.pop(key)
                    joy = tokens[0].split("_")[0]
                    out.append(f"{key} = {_join(value, tokens, joy)}")
                    continue
        out.append(line)
    if inside and end_at is None:
        end_at = len(out)
    if pending:
        block = [f"{key} = {_join('', tokens, tokens[0].split('_')[0])}"
                 for key, tokens in pending.items()]
        if end_at is None:
            out.append("")
            out.append(f"[ {section} ]")
            out.extend(block)
        else:
            out[end_at:end_at] = [""] + block
    return out


class SupermodelAdapter(EmulatorAdapter):
    slug = "Sega Model 3"
    title = "Supermodel"
    systems = ("Sega Model 3",)
    exe_name = "Supermodel.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "Config" / "Supermodel.ini"

    def wanted_keys(self, player: int, pad: PadInfo,
                    bindings: dict[str, Binding]) -> dict[str, list[str]]:
        joy = f"JOY{player}"
        # Start y Coin llevan siempre el numero; el resto solo en el jugador 2.
        suffix = "" if player == 1 else str(player)
        result: dict[str, list[str]] = {}
        start = button_number(bindings, "start")
        if start is not None:
            result[f"InputStart{player}"] = [f"{joy}_BUTTON{start + 1}"]
        select = button_number(bindings, "select")
        if select is not None:
            result[f"InputCoin{player}"] = [f"{joy}_BUTTON{select + 1}"]
        for name, axis, pov in DIRECTIONS:
            tokens = [f"{joy}_{axis}"]
            if pad.has_hat:
                tokens.append(f"{joy}_{pov}")
            result[f"Input{name}{suffix}"] = tokens
        for action, name in FACE:
            number = button_number(bindings, name)
            if number is not None:
                result[f"Input{action}{suffix}"] = [f"{joy}_BUTTON{number + 1}"]
        if player == 1:
            # Los coches usan un solo volante y un solo juego de pedales.
            result["InputSteering"] = [f"{joy}_XAXIS"]
            for key, name in DRIVE:
                number = button_number(bindings, name)
                if number is not None:
                    result[key] = [f"{joy}_BUTTON{number + 1}"]
            for key, axis, pov in STEERING:
                tokens = [f"{joy}_{axis}"]
                if pad.has_hat:
                    tokens.append(f"{joy}_{pov}")
                result[key] = tokens
        return result

    def build_lines(self, pads: list[PadInfo],
                    bindings: dict[str, dict[str, Binding]],
                    original: list[str]) -> list[str]:
        wanted: dict[str, list[str]] = {}
        for player, pad in enumerate(pads[:2], start=1):
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            wanted.update(self.wanted_keys(player, pad, mapping))
        # El sistema de entrada lo elige Rocket Launcher con la linea de
        # comandos (-input-system). Aqui no se toca.
        return set_keys(original or [f"[ {SECTION} ]"], SECTION, wanted)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        note = self.capacity_note(pads, 2)
        if note:
            self.skipped.append(note)
        text = "\n".join(self.build_lines(pads, bindings, read_lines(self.config_path)))
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, text + "\n",
            note="KINHAN Pad Manager: mandos de Sega Model 3 (Supermodel).")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        return "\n".join(self.build_lines(pads, bindings,
                                          read_lines(self.config_path)))

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
