"""Adaptador de PCSX2 (LilyPad): escribe los Binding de un mando en PAD.ini.

Formato de una linea de LilyPad:
    Binding N=uid, puerto, comando, sensibilidad, rapidFire, slot, deadZone, skipDeadZone, padtype

- uid = 0x00200000 + indice del boton del mando
- comando = boton de PlayStation (la tabla de abajo)
- padtype 1 = Dualshock 2
"""
from __future__ import annotations

import re
from pathlib import Path

from ..mapping import button_number, pad_bindings
from ..pads import dinput
from ..pads.model import Binding, PadInfo
from ..safeio import WriteResult, write_with_backup
from .base import EmulatorAdapter
from .inifile import read_lines

SENSITIVITY = 65536
PADTYPE_DS2 = 1
# LilyPad: sensibilidad de eje y zona muerta por defecto (201/1000).
ANALOG_SENSITIVITY = 87183
DEADZONE = 13172

# Prefijo del uid segun la API del dispositivo. LilyPad lo escribe asi:
# 0x0004xxxx = DirectInput, 0x0020xxxx = XInput, 0x0003xxxx = raw.
UID_BY_API = {1: 0x0004, 2: 0x0002, 3: 0x0003, 4: 0x0020}

# API de las secciones que son mandos de verdad: DirectInput y XInput.
# Las de teclado y raton (2 y 3) no se tocan nunca.
PAD_APIS = (1, 4)

# D-pad como hat (POV), segun InputManager.h de LilyPad:
#   uid = UID_POV_<dir> | (POV << 16) | id del hat
# (UID_POV, bit 30, solo va en el control base del POV, no en las
#  direcciones que se enlazan; ponerlo rompe el mapeo del D-pad.)
POV_TYPE = 16
POV_DIRECTION = {"up": 0x03, "right": 0x04, "down": 0x05, "left": 0x06}

# Codigo de boton de PlayStation en LilyPad.
COMMANDS = {
    "select": 0x10, "l3": 0x11, "r3": 0x12, "start": 0x13,
    "up": 0x14, "right": 0x15, "down": 0x16, "left": 0x17,
    "l2": 0x18, "r2": 0x19, "l": 0x1A, "r": 0x1B,
    # Correspondencia pedida: X=triangulo, Y=cuadrado, B=cruz, A=circulo.
    "x": 0x1C, "a": 0x1D, "y": 0x1E, "b": 0x1F,
}

# Eje del mando -> comandos LilyPad (positivo, negativo).
# 0/1 = palanca izquierda; 2/3 = palanca derecha (DualShock 2).
STICK_COMMANDS = (
    (0, (33, 35)), (1, (34, 32)),
    (2, (37, 39)), (3, (36, 38)),
)

SECTION = re.compile(r"^\[(.+?)\]\s*$")
BINDING_LINE = re.compile(r"^Binding\s+(\d+)\s*=\s*(.+)$", re.IGNORECASE)
DEVICE_NAME = re.compile(r"^Device\s+(\d+)$", re.IGNORECASE)
GUID_TEXT = re.compile(
    r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
    r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")
# PCSX2 escribe estos archivos en ANSI (cp1252), no en UTF-8.
CONFIG_ENCODING = "cp1252"
# Prefijo que LilyPad pone delante del nombre en los mandos DirectInput.
DINPUT_PREFIX = "DX "


def _section_bounds(lines: list[str], name: str) -> tuple[int, int] | None:
    start = None
    for index, line in enumerate(lines):
        match = SECTION.match(line.strip())
        if match and match.group(1) == name:
            start = index
        elif match and start is not None:
            return start, index
    if start is not None:
        return start, len(lines)
    return None


def find_device_sections(lines: list[str], pad: PadInfo) -> list[str]:
    """Todas las secciones [Device N] cuyo Display Name es este mando.

    Dos mandos iguales tienen dos secciones con el mismo nombre.
    """
    wanted = pad.name.strip().lower()
    found: list[str] = []
    if not wanted:
        return found
    current = None
    for line in lines:
        match = SECTION.match(line.strip())
        if match:
            current = match.group(1)
            continue
        if current and current.startswith("Device") and line.strip().lower().startswith("display name"):
            value = line.split("=", 1)[1].strip()
            if value and (wanted in value.lower() or value.lower() in wanted):
                if current not in found:
                    found.append(current)
    return found


def find_device_section(lines: list[str], pad: PadInfo) -> str | None:
    """La primera seccion [Device N] de este mando."""
    found = find_device_sections(lines, pad)
    return found[0] if found else None


def fit_cp1252(text: str) -> str:
    """Deja el texto en lo que admite el archivo ANSI de PCSX2."""
    return text.encode(CONFIG_ENCODING, errors="replace").decode(CONFIG_ENCODING)


def device_sections(lines: list[str]) -> list[tuple[str, dict[str, str], int, int]]:
    """Las secciones [Device N]: (nombre, claves, linea inicial, linea final)."""
    found: list[tuple[str, dict[str, str], int, int]] = []
    name = ""
    keys: dict[str, str] = {}
    start = 0
    for index, line in enumerate(lines):
        match = SECTION.match(line.strip())
        if match:
            if name:
                found.append((name, keys, start, index))
            name = match.group(1) if DEVICE_NAME.match(match.group(1)) else ""
            keys = {}
            start = index
            continue
        if name and "=" in line:
            key, _, value = line.partition("=")
            keys[key.strip().lower()] = value.strip()
    if name:
        found.append((name, keys, start, len(lines)))
    return found


def is_guid(text: str) -> bool:
    return bool(GUID_TEXT.match(text or ""))


def gui_display_name(keys: dict[str, str]) -> str:
    return keys.get("display name", "")


def same_name(display: str, pad: PadInfo) -> bool:
    """El nombre de la seccion es el de este mando (con o sin prefijo DX)."""
    value = display.strip().lower()
    if value.startswith(DINPUT_PREFIX.lower()):
        value = value[len(DINPUT_PREFIX):]
    wanted = pad.name.strip().lower()
    if not value or not wanted:
        return False
    return value == wanted or wanted in value or value in wanted


def set_key(lines: list[str], section: str, key: str, value: str) -> list[str]:
    """Pone una clave dentro de una seccion, sin tocar lo demas."""
    bounds = _section_bounds(lines, section)
    if bounds is None:
        return lines
    start, end = bounds
    for index in range(start + 1, end):
        line = lines[index]
        if "=" in line and line.split("=", 1)[0].strip().lower() == key.lower():
            out = list(lines)
            out[index] = f"{key}={value}"
            return out
    out = list(lines)
    # Antes de las primeras lineas Binding, como hace LilyPad.
    insert = end
    for index in range(start + 1, end):
        if lines[index].strip().lower().startswith(("binding", "ff binding")):
            insert = index
            break
    out.insert(insert, f"{key}={value}")
    return out


def add_device_section(lines: list[str], device: dinput.DInputDevice
                       ) -> tuple[list[str], str]:
    """Crea la seccion [Device N] de un mando que PCSX2 todavia no tiene.

    PCSX2 solo apunta un mando cuando lo ve al abrirse. Si el segundo mando
    de un par igual se conecta despues, no aparece nunca y el jugador 2 se
    queda sin mando. La seccion se puede escribir desde aqui: LilyPad la lee
    al arrancar.
    """
    numbers = []
    for name, _keys, _start, _end in device_sections(lines):
        match = DEVICE_NAME.match(name)
        if match:
            numbers.append(int(match.group(1)))
    section = f"Device {max(numbers, default=-1) + 1}"
    out = list(lines)
    while out and not out[-1].strip():
        out.pop()
    # Sin linea en blanco: LilyPad deja de leer el archivo en una linea vacia
    # y el apartado nuevo se quedaba fuera (el jugador 2 sin mando).
    out.extend([
        f"[{section}]",
        f"Display Name={DINPUT_PREFIX}{device.name}",
        f"Instance ID={device.instance_guid}",
        f"Product ID={device.product_guid}",
        "API=1",
        "Type=3",
    ])
    return out, section


def allow_multiple_bindings(lines: list[str]) -> tuple[list[str], bool]:
    """Pone Multiple Bindings=1 en LilyPad.

    Dos mandos iguales usan los mismos botones (mismo uid) en puertos
    distintos. Con Multiple Bindings=0, si se mapea un boton en la ventana de
    PCSX2, LilyPad borra ese mismo boton del otro puerto y el jugador 2 se
    queda sin mando.
    """
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip().lower() == "multiple bindings" and value.strip() == "1":
            return lines, False
    return set_key(lines, "General Settings", "Multiple Bindings", "1"), True


def strip_blank_lines(lines: list[str]) -> list[str]:
    """Quita las lineas vacias.

    LilyPad escribe el archivo sin lineas vacias y su lectura se para en una.
    Con una linea en blanco delante, el apartado de abajo no se leia.
    """
    return [line for line in lines if line.strip()]


def parse_binding(line: str) -> list[str] | None:
    """Campos de una linea Binding, o None si la linea no lo es."""
    match = BINDING_LINE.match(line.strip())
    if not match:
        return None
    return [field.strip() for field in match.group(2).split(",")]


def binding_padtype(line: str) -> int:
    fields = parse_binding(line)
    if fields is None:
        return 0
    if len(fields) < 9:
        return PADTYPE_DS2
    try:
        return int(fields[8])
    except ValueError:
        return PADTYPE_DS2


def renumber_bindings(body: list[str]) -> list[str]:
    """Numera otra vez las lineas Binding de una seccion, sin huecos."""
    out: list[str] = []
    count = 0
    for line in body:
        match = BINDING_LINE.match(line.strip())
        if match:
            out.append(f"Binding {count}={match.group(2).strip()}")
            count += 1
        else:
            out.append(line)
    return out


def replace_ds2(lines: list[str], section: str, new_lines: list[str]) -> list[str]:
    """Cambia solo el mapeo DualShock 2 (padtype 1) de una seccion.

    El resto (teclado, raton, otros tipos de mando, force feedback) se
    queda igual. Asi no se pierde lo que el usuario ya tenia.
    """
    bounds = _section_bounds(lines, section)
    if bounds is None:
        return lines
    start, end = bounds
    body = [line for line in lines[start + 1:end]
            if binding_padtype(line) != PADTYPE_DS2]
    while body and not body[-1].strip():
        body.pop()
    body += [line for line in new_lines if line.strip()]
    return lines[:start + 1] + renumber_bindings(body) + lines[end:]


def strip_unused_pads(lines: list[str], keep: set[str]) -> tuple[list[str], list[str]]:
    """Quita el mapeo de PlayStation de los mandos que no juegan.

    PCSX2 tiene dos puertos. Si un tercer mando (o uno viejo que ya no se
    usa) conserva su mapeo en un puerto, mueve al jugador de ese puerto a la
    vez que el mando bueno. Por eso se limpia.
    """
    removed: list[str] = []
    for name, keys, start, end in reversed(device_sections(lines)):
        if name in keep:
            continue
        try:
            api = int(keys.get("api", "0"))
        except ValueError:
            api = 0
        if api not in PAD_APIS:
            continue
        body = lines[start + 1:end]
        kept = [line for line in body if binding_padtype(line) != PADTYPE_DS2]
        if len(kept) == len(body):
            continue
        lines = (lines[:start + 1] + renumber_bindings(kept) + lines[end:])
        removed.append(f"{name} ({keys.get('display name', '')})")
    return lines, removed


def uid_prefix(lines: list[str], section: str) -> int:
    """Prefijo del uid: se copia de una linea Binding del propio mando.

    Si el mando aun no tiene ninguna, se usa la API de su seccion.
    """
    bounds = _section_bounds(lines, section)
    api = 0
    if bounds:
        start, end = bounds
        for line in lines[start:end]:
            stripped = line.strip()
            if stripped.lower().startswith("binding") and "=" in stripped:
                value = stripped.split("=", 1)[1].split(",")[0].strip()
                try:
                    uid = int(value, 16)
                except ValueError:
                    continue
                # Solo un boton (0x0004, 0x0020...). No un eje (0x01..) ni
                # un hat (0x43..), que el programa tambien escribe.
                if 0 < (uid >> 16) <= 0x0040:
                    return uid >> 16
            if stripped.lower().startswith("api="):
                try:
                    api = int(stripped.split("=", 1)[1])
                except ValueError:
                    api = 0
    return UID_BY_API.get(api, 0x0004)


class PCSX2Adapter(EmulatorAdapter):
    slug = "Sony PlayStation 2"
    title = "PCSX2"
    systems = ("PlayStation 2",)
    exe_name = "pcsx2.exe"

    def __init__(self, install_dir: Path, devices: list | None = None) -> None:
        super().__init__(install_dir)
        self.skipped: list[str] = []
        self.notes: list[str] = []
        # None = preguntar a DirectInput (lo normal). Una lista = pruebas.
        self._devices = devices

    @property
    def devices(self) -> list:
        if self._devices is not None:
            return list(self._devices)
        return dinput.list_devices()

    def config_files(self) -> list[Path]:
        return [self.config_path]

    @property
    def config_path(self) -> Path:
        return self.install_dir / "inis" / "PAD.ini"

    def can_map(self, pad: PadInfo) -> bool:
        return True

    @staticmethod
    def pov_uid(direction: str, hat: int = 0) -> int:
        return ((POV_DIRECTION[direction] << 24)
                | (POV_TYPE << 16) | hat)

    def binding_lines(self, port: int, pad: PadInfo,
                      bindings: dict[str, Binding], prefix: int = 0x0004) -> list[str]:
        lines: list[str] = []
        count = 0
        for name, command in COMMANDS.items():
            binding = bindings.get(name)
            if binding is None:
                continue
            if binding.kind == "btn":
                uid = (prefix << 16) | binding.index
            elif binding.kind == "hat" and name in POV_DIRECTION:
                uid = self.pov_uid(name, binding.index)
            else:
                continue
            lines.append(
                f"Binding {count}=0x{uid:08X}, {port}, {command}, {SENSITIVITY}, "
                f"0, 0, 0, 0, {PADTYPE_DS2}")
            count += 1
        for line in self.stick_lines(port, pad):
            lines.append(line.replace("Binding X=", f"Binding {count}="))
            count += 1
        return lines

    @staticmethod
    def stick_lines(port: int, pad: PadInfo) -> list[str]:
        """Palancas: ejes 0/1 (izquierda) y 2/3 (derecha).

        Comandos de LilyPad: 33/35 y 32/34 (izquierda), 37/39 y 36/38 (derecha).
        uid de eje: UID_AXIS | UID_AXIS_POS/NEG | (ABSAXIS << 16) | eje
        """
        out = []
        for axis, (pos_cmd, neg_cmd) in STICK_COMMANDS:
            if pad.axes <= axis:
                continue
            for flag, command in ((0x01000000, pos_cmd), (0x02000000, neg_cmd)):
                uid = flag | (2 << 16) | axis
                out.append(
                    f"Binding X=0x{uid:08X}, {port}, {command}, {ANALOG_SENSITIVITY}, "
                    f"0, 0, {DEADZONE}, 1, {PADTYPE_DS2}")
        return out

    def locate_section(self, lines: list[str], pad: PadInfo,
                       device, used: list[str]) -> tuple[list[str], str | None, str]:
        """Seccion [Device N] de este mando. La crea si no existe.

        Orden de busqueda:
        1. Por Instance ID (el GUID del aparato): es el unico dato que distingue
           dos mandos iguales.
        2. Por nombre y Product ID, si el GUID cambia al reconectar; se
           actualiza el Instance ID en vez de crear otro apartado.
        3. Si no hay ninguno, se crea el apartado con los datos del mando.
        """
        sections = device_sections(lines)
        guid = getattr(device, "instance_guid", "") if device else ""
        model = getattr(device, "product_guid", "") if device else ""
        if is_guid(guid):
            for name, keys, _start, _end in sections:
                if name in used:
                    continue
                if keys.get("instance id", "").upper() == guid.upper():
                    return lines, name, ""
        for name, keys, _start, _end in sections:
            if name in used:
                continue
            if not same_name(gui_display_name(keys), pad):
                continue
            stored_model = keys.get("product id", "")
            if model and is_guid(stored_model) and stored_model.upper() != model.upper():
                continue
            if is_guid(guid):
                lines = set_key(lines, name, "Instance ID", guid)
                if model:
                    lines = set_key(lines, name, "Product ID", model)
            return lines, name, ""
        if device is None or not is_guid(guid):
            return lines, None, ""
        lines, section = add_device_section(lines, device)
        return lines, section, (
            f"PCSX2 no tenia apartado para {device.name}; lo he creado "
            f"({section}).")

    def build_lines(self, pads: list[PadInfo],
                    bindings: dict[str, dict[str, Binding]],
                    original: list[str],
                    devices: list | None = None) -> tuple[list[str], list[str]]:
        """Devuelve las lineas nuevas y la lista de mapeos no posibles."""
        result = list(original)
        missing: list[str] = []
        used: list[str] = []
        taken: set[int] = set()
        available = self.devices if devices is None else list(devices)
        for player, pad in enumerate(pads[:2], start=1):
            device = dinput.device_for(pad, available, taken) if available else None
            if device is not None:
                taken.add(device.index)
            result, section, note = self.locate_section(result, pad, device, used)
            if note:
                self.notes.append(note)
            if section is None:
                missing.append(
                    f"{pad.name}: DirectInput no da un mando para el jugador "
                    f"{player} (o PCSX2 no tiene otro apartado libre para un "
                    "segundo mando igual). Conecta el mando y repite; si "
                    "sigue, abre PCSX2 una vez con los mandos conectados.")
                continue
            used.append(section)
            mapping = bindings.get(pad.uid) or pad_bindings(pad)
            prefix = uid_prefix(result, section)
            # El puerto de LilyPad es el jugador: el primero de la lista
            # es el jugador 1 (puerto 0).
            new_bindings = self.binding_lines(player - 1, pad, mapping, prefix)
            result = replace_ds2(result, section, new_bindings)
        # Solo se limpia si de verdad se mapeo algun mando: si no se
        # reconocio ninguno, es un fallo de deteccion y no se toca nada.
        removed: list[str] = []
        if used:
            result, changed = allow_multiple_bindings(result)
            if changed:
                self.notes.append(
                    "Puesto Multiple Bindings=1 en LilyPad: con dos mandos "
                    "iguales, mapear un boton en la ventana de PCSX2 le "
                    "quitaba el boton al otro jugador.")
            result, removed = strip_unused_pads(result, set(used))
            result = strip_blank_lines(result)
        for item in removed:
            self.notes.append(
                f"Quitado el mapeo de PlayStation de {item}: no es jugador 1 "
                "ni 2 y movia un puerto a la vez que su mando.")
        return result, missing

    def write_pads(self, pads: list[PadInfo],
                   bindings: dict[str, dict[str, Binding]],
                   target_dir: Path | None = None) -> list[WriteResult]:
        self.skipped = []
        self.notes = []
        busy = self.busy_note()
        if busy:
            self.skipped.append(busy)
            return []
        note = self.capacity_note(pads, 2)
        if note:
            self.skipped.append(note)
        lines = read_lines(self.config_path, encoding=CONFIG_ENCODING)
        if not lines:
            self.skipped.append("No encuentro el archivo PAD.ini de PCSX2.")
            return []
        result, missing = self.build_lines(pads, bindings, lines)
        self.skipped = missing
        if result == lines:
            return []
        path = (Path(target_dir) / self.config_path.name
                if target_dir else self.config_path)
        return [write_with_backup(
            path, fit_cp1252("\n".join(result) + "\n"),
            note="KINHAN Pad Manager: mandos de PlayStation 2 (PCSX2/LilyPad).",
            encoding=CONFIG_ENCODING)]

    def preview_text(self, pads: list[PadInfo],
                     bindings: dict[str, dict[str, Binding]]) -> str:
        lines = read_lines(self.config_path, encoding=CONFIG_ENCODING)
        if not lines:
            return ""
        chunks = []
        _edits, missing = self.build_lines(pads, bindings, lines)
        available = self.devices
        taken: set[int] = set()
        for player, pad in enumerate(pads[:2], start=1):
            device = dinput.device_for(pad, available, taken) if available else None
            if device is not None:
                taken.add(device.index)
            found = (f"{device.name} ({device.instance_guid})" if device
                     else "sin dispositivo DirectInput")
            chunks.append(f"jugador {player} (puerto {player - 1}): {pad.name} "
                          f"-> {found}")
        text = "\n".join(chunks) or "(sin cambios)"
        text += ("\n\nLos demas tipos de mando y el force feedback de la "
                 "seccion no se tocan.")
        if missing:
            text += "\n\n" + "\n".join(f"AVISO: {m}" for m in missing)
        return text

    def describe(self) -> str:
        return f"{self.title}: {self.install_dir} | {self.config_path}"
