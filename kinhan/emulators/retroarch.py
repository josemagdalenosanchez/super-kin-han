"""Adaptador de RetroArch: escribe perfiles en autoconfig/."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from ..mapping import pad_bindings
from ..pads import dinput
from ..pads.model import RETROPAD, Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

# Mapeo estandar de un mando Xbox en el driver xinput de RetroArch.
XBOX_BINDINGS = {
    "a": Binding("btn", 0),
    "b": Binding("btn", 1),
    "x": Binding("btn", 2),
    "y": Binding("btn", 3),
    "l": Binding("btn", 4),
    "r": Binding("btn", 5),
    "select": Binding("btn", 6),
    "start": Binding("btn", 7),
    "l3": Binding("btn", 8),
    "r3": Binding("btn", 9),
    "menu": Binding("btn", 10),
    "l2": Binding("axis", 4, 1),
    "r2": Binding("axis", 5, 1),
    "up": Binding("hat"),
    "down": Binding("hat"),
    "left": Binding("hat"),
    "right": Binding("hat"),
}

STICK_BINDINGS = {
    "l_x": Binding("axis", 0, 1),
    "l_y": Binding("axis", 1, -1),
    "r_x": Binding("axis", 2, 1),
    "r_y": Binding("axis", 3, -1),
}

MAX_PLAYERS = 8


def player_binding_keys(player: int, bindings: dict[str, Binding]) -> dict[str, str]:
    """Claves input_playerN_* de un jugador.

    RetroArch usa estas claves antes que el perfil de autoconfig. Si el
    archivo ya tenia un mapeo viejo, el perfil nuevo no se usa; por eso el
    programa las escribe con el mapeo del mando que va en ese jugador.
    """
    values: dict[str, str] = {}
    for name in RETROPAD:
        binding = bindings.get(name)
        if binding is None:
            continue
        button_key = f"input_player{player}_{name}_btn"
        axis_key = f"input_player{player}_{name}_axis"
        if binding.kind == "btn":
            values[button_key] = str(binding.index)
            values[axis_key] = "nul"
        elif binding.kind == "axis" and name in ("l2", "r2"):
            sign = "+" if binding.sign >= 0 else "-"
            values[axis_key] = f"{sign}{binding.index}"
            values[button_key] = "nul"
        elif binding.kind == "hat" and name in ("up", "down", "left", "right"):
            values[button_key] = f"h0{name}"
            values[axis_key] = "nul"
    return values


def update_player_block(lines: list[str], values: dict[str, str]) -> list[str]:
    """Pone estas claves al final del archivo y quita las viejas.

    Al final mandan: RetroArch lee el archivo en orden y la ultima linea
    con la misma clave es la que vale.
    """
    if not values:
        return lines
    old = {key.lower() for key in values}
    kept = [line for line in lines
            if line.split("=", 1)[0].strip().lower() not in old]
    while kept and not kept[-1].strip():
        kept.pop()
    kept += ["", "# --- KINHAN Pad Manager: jugadores en el orden de la lista ---"]
    kept += [f'{key} = "{value}"' for key, value in values.items()]
    kept.append("")
    return kept

HEADER = """\
# Perfil de mando generado por KINHAN Pad Manager
# Creado: {date}
# Mando: {name} ({vid}:{pid})
# No editar a mano: el programa lo vuelve a escribir.
"""


def default_bindings(pad: PadInfo, learned: dict[str, Binding] | None = None
                     ) -> dict[str, Binding]:
    """Mapeo para un mando: Xbox conocido, aprendido, o D-pad por hat."""
    return pad_bindings(pad, learned)


def render_profile(pad: PadInfo, bindings: dict[str, Binding],
                   driver: str | None = None) -> str:
    lines = [
        HEADER.format(date=datetime.now().strftime("%Y-%m-%d %H:%M"),
                      name=pad.name, vid=pad.vendor_id, pid=pad.product_id),
        f'input_driver = "{driver or pad.driver or "dinput"}"',
        f'input_device = "{pad.name}"',
        f'input_device_display_name = "{pad.name}"',
        f'input_vendor_id = "{pad.vendor_id}"',
        f'input_product_id = "{pad.product_id}"',
        "",
    ]
    for name in ("up", "down", "left", "right", "a", "b", "x", "y", "l", "r",
                 "l2", "r2", "l3", "r3", "select", "start", "menu"):
        binding = bindings.get(name)
        if binding is None:
            continue
        if binding.kind == "btn":
            lines.append(f'input_{name}_btn = "{binding.index}"')
        elif binding.kind == "axis":
            if name in ("l2", "r2"):
                sign = "+" if binding.sign >= 0 else "-"
                lines.append(f'input_{name}_axis = "{sign}{binding.index}"')
    for name, binding in STICK_BINDINGS.items():
        if name in bindings:
            binding = bindings[name]
            plus = "+" if binding.sign > 0 else "-"
            minus = "-" if binding.sign > 0 else "+"
            index = binding.index
            lines.append(f'input_{name}_plus_axis = "{plus}{index}"')
            lines.append(f'input_{name}_minus_axis = "{minus}{index}"')
    for name in ("up", "down", "left", "right"):
        binding = bindings.get(name)
        if binding is not None and binding.kind == "hat":
            lines.append(f'input_{name}_btn = "h0{name}"')
    lines.append("")
    return "\n".join(lines)


def profile_filename(pad: PadInfo) -> str:
    safe = re.sub(r'[<>:"/\\|?*]', "_", pad.name).strip() or "mando"
    serial = f"_{pad.serial}" if pad.serial else ""
    return f"{safe}{serial}_{pad.vendor_id:04X}_{pad.product_id:04X}.cfg"


class RetroArchAdapter(EmulatorAdapter):
    slug = "RetroArch"
    title = "RetroArch"
    systems = ("Multiples sistemas (SNES, NES, Dreamcast, N64 y mas)",)
    exe_name = "retroarch.exe"

    def __init__(self, install_dir: Path) -> None:
        super().__init__(install_dir)
        self._settings = self._read_settings()
        self.skipped: list[str] = []
        self.notes: list[str] = []

    # --- localizacion -------------------------------------------------
    @classmethod
    def locate(cls, arcade_root: Path) -> Path | None:
        base = Path(arcade_root) / "Emulators"
        if not base.is_dir():
            return None
        for child in base.iterdir():
            if child.is_dir() and child.name.lower() == "retroarch":
                return child
        return None

    def _read_settings(self) -> dict:
        cfg = self.install_dir / "retroarch.cfg"
        values: dict[str, str] = {}
        if not cfg.is_file():
            return values
        try:
            for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                values[key.strip()] = value.strip().strip('"')
        except OSError:
            pass
        return values

    @property
    def input_driver(self) -> str:
        return self._settings.get("input_driver", "dinput").lower()

    @property
    def joypad_driver(self) -> str:
        """Driver de mandos: manda sobre la carpeta autoconfig que usa RetroArch."""
        value = self._settings.get("input_joypad_driver", "") or self.input_driver
        return value.lower()

    @property
    def autoconfig_dir(self) -> Path:
        configured = self._settings.get("joypad_autoconfig_dir", "")
        if configured and ":" in configured:
            candidate = Path(configured)
            if candidate.is_absolute() and candidate.is_dir():
                sub = candidate / self.joypad_driver
                return sub if sub.is_dir() else candidate
        base = self.install_dir / "autoconfig"
        driver_dir = base / self.joypad_driver
        return driver_dir if driver_dir.is_dir() else base

    def can_map(self, pad: PadInfo) -> bool:
        """El driver de RetroArch solo ve un tipo de mando."""
        if self.joypad_driver == "xinput":
            return pad.kind == "xinput"
        return pad.kind == "hid"

    def set_joypad_driver(self, driver: str) -> WriteResult:
        """Cambia input_joypad_driver en retroarch.cfg, con copia previa."""
        cfg = self.install_dir / "retroarch.cfg"
        text = cfg.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        replaced = False
        for index, line in enumerate(lines):
            if line.strip().startswith("input_joypad_driver"):
                lines[index] = f'input_joypad_driver = "{driver}"'
                replaced = True
                break
        if not replaced:
            lines.insert(0, f'input_joypad_driver = "{driver}"')
        result = write_with_backup(
            cfg, "\n".join(lines) + "\n",
            note=f"KINHAN Pad Manager: driver de mandos cambiado a {driver}.")
        self._settings = self._read_settings()
        return result

    def config_files(self) -> list[Path]:
        return [self.install_dir / "retroarch.cfg"]

    # --- escritura ----------------------------------------------------
    def target_dir(self, override: Path | None = None) -> Path:
        return Path(override) if override else self.autoconfig_dir

    def profile_for(self, pad: PadInfo, learned: dict[str, Binding] | None = None) -> str:
        return render_profile(pad, default_bindings(pad, learned),
                              driver=self.joypad_driver)

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        folder = self.target_dir(target_dir)
        folder.mkdir(parents=True, exist_ok=True)
        results: list[WriteResult] = []
        self.skipped = []
        self.notes = []
        note = self.capacity_note(pads, MAX_PLAYERS)
        if note:
            self.skipped.append(note)
        players: list[tuple[int, PadInfo, dict[str, Binding]]] = []
        for position, pad in enumerate(pads[:MAX_PLAYERS], start=1):
            if not self.can_map(pad):
                self.skipped.append(
                    f"{pad.name}: el driver {self.joypad_driver} de RetroArch no ve este mando")
                continue
            mapping = bindings.get(pad.uid) or default_bindings(pad)
            text = render_profile(pad, mapping, driver=self.joypad_driver)
            target = folder / profile_filename(pad)
            results.append(write_with_backup(
                target, text,
                note=f"Mapeo de {pad.summary()} escrito por KINHAN Pad Manager."))
            players.append((pad.slot or position, pad, mapping))
        results.extend(self.write_players(players, target_dir))
        return results

    def write_players(self, players: list[tuple[int, PadInfo, dict[str, Binding]]],
                      target_dir: Path | None = None) -> list[WriteResult]:
        """Fija en retroarch.cfg que mando es cada jugador y su mapeo."""
        if not players:
            return []
        source = self.install_dir / "retroarch.cfg"
        lines = read_lines(source)
        devices = dinput.list_devices()
        values: dict[str, str] = {}
        taken: set[int] = set()
        for player, pad, mapping in players:
            values.update(player_binding_keys(player, mapping))
            index = dinput.device_index(pad, devices, taken)
            if index is None:
                self.notes.append(
                    f"{pad.name}: no encuentro el mando en la lista de DirectInput "
                    f"de Windows. Se queda el indice de jugador que ya tenia "
                    f"retroarch.cfg; conecta el mando y vuelve a mapear.")
                continue
            taken.add(index)
            values[f"input_player{player}_joypad_index"] = str(index)
        new_lines = update_player_block(lines, values)
        if not new_lines or new_lines == lines:
            return []
        path = (Path(target_dir) / source.name) if target_dir else source
        return [write_with_backup(
            path, "\n".join(new_lines) + "\n",
            note="KINHAN Pad Manager: jugadores y mapeo en retroarch.cfg.")]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        devices = dinput.list_devices()
        chunks: list[str] = []
        taken: set[int] = set()
        for position, pad in enumerate(pads[:MAX_PLAYERS], start=1):
            if not self.can_map(pad):
                continue
            player = pad.slot or position
            mapping = bindings.get(pad.uid) or default_bindings(pad)
            index = dinput.device_index(pad, devices, taken)
            if index is not None:
                taken.add(index)
            head = f"Jugador {player}: {pad.name}"
            head += (f"  ->  indice DirectInput {index}" if index is not None
                     else "  ->  indice DirectInput: no encontrado")
            keys = player_binding_keys(player, mapping)
            buttons = "/".join(keys.get(f"input_player{player}_{name}_btn", "-")
                               for name in ("a", "b", "x", "y"))
            chunks.append(f"{head}\n  A/B/X/Y = {buttons}  ({len(keys)} claves)")
        if not chunks:
            return ""
        return ("\n\n".join(chunks)
                + "\n\nPerfil del mando en autoconfig y claves input_playerN en "
                  "retroarch.cfg, para que el orden de la lista mande.")

    def describe(self) -> str:
        return (f"{self.title}: {self.install_dir} | driver de mandos "
                f"{self.joypad_driver} | autoconfig {self.autoconfig_dir}")
