"""Consulta a SDL: nombre real de cada mando y numero de sus botones.

Flycast nombra sus archivos de mapeo `mappings\\SDL_<nombre>.cfg` y usa los
numeros de SDL, no los de DirectInput. Aqui se pregunta a la misma libreria
que usa el emulador (SDL2.dll del disco) para no adivinar.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass, field
from pathlib import Path

from .pads.model import PadInfo

SDL_INIT_JOYSTICK = 0x00000200
SDL_INIT_GAMECONTROLLER = 0x00002000


@dataclass(frozen=True)
class SdlPad:
    """Un mando visto por SDL."""

    index: int
    name: str
    vendor: int = 0
    product: int = 0
    # GUID de SDL en texto (32 caracteres), como lo escriben yuzu y Xenia.
    guid: str = ""
    # Nombre de funcion SDL -> valor del mapa: "b3" (boton) o "a0" (eje).
    mapping: dict = field(default_factory=dict)

    def token(self, name: str) -> str:
        return self.mapping.get(name, "")


def sdl_dlls(search_root: Path) -> list[Path]:
    """Las SDL2.dll de un nivel de carpetas. Primero las mas conocidas."""
    root = Path(search_root)
    if not root.is_dir():
        return []
    found: list[Path] = []
    try:
        folders = sorted(root.iterdir())
    except OSError:
        return []
    for folder in folders:
        try:
            if not folder.is_dir():
                continue
        except OSError:
            continue
        candidate = folder / "SDL2.dll"
        if candidate.is_file():
            found.append(candidate)

    def rank(path: Path) -> tuple:
        name = str(path).lower()
        for order, hint in enumerate(("retroarch", "duckstation", "sega model 3")):
            if hint in name:
                return (order, name)
        return (len(name), name)

    found.sort(key=rank)
    return found


class _SdlGuid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]


def _le16(value: int) -> str:
    """Dos bytes en hexadecimal, el bajo primero (como lo escribe SDL)."""
    return f"{value & 0xFF:02x}{(value >> 8) & 0xFF:02x}"


def guid_from_ids(vendor: int, product: int) -> str:
    """GUID de SDL armado con el VID y el PID (mando USB corriente)."""
    if not vendor and not product:
        return ""
    return ("03000000" + _le16(vendor) + "0000" + _le16(product)
            + "000000006800")


def _device_guid(sdl, index: int, vendor: int, product: int) -> str:
    """Pide el GUID a SDL; si no puede, lo arma con el VID y el PID."""
    if hasattr(sdl, "SDL_JoystickGetDeviceGUID"):
        try:
            sdl.SDL_JoystickGetDeviceGUID.restype = _SdlGuid
            sdl.SDL_JoystickGetDeviceGUID.argtypes = [ctypes.c_int]
            sdl.SDL_JoystickGetGUIDString.restype = None
            sdl.SDL_JoystickGetGUIDString.argtypes = [
                _SdlGuid, ctypes.c_char_p, ctypes.c_int]
            guid = sdl.SDL_JoystickGetDeviceGUID(index)
            buffer = ctypes.create_string_buffer(33)
            sdl.SDL_JoystickGetGUIDString(guid, buffer, 33)
            text = buffer.value.decode("ascii", "replace").lower()
            if len(text) == 32:
                return text
        except (AttributeError, ValueError, OSError):
            pass
    return guid_from_ids(vendor, product)


def _parse_mapping(text: str) -> dict:
    parts = text.split(",")
    result: dict[str, str] = {}
    for part in parts[2:]:
        key, _, value = part.partition(":")
        if key and value:
            result[key.strip()] = value.strip()
    return result


def list_pads(search_root: Path) -> list[SdlPad]:
    """Pide a SDL la lista de mandos. Devuelve [] si no puede."""
    for dll in sdl_dlls(search_root):
        try:
            sdl = ctypes.CDLL(str(dll))
        except OSError:
            continue
        try:
            pads = _query(sdl)
        except (AttributeError, OSError):
            continue
        if pads is not None:
            return pads
    return []


def _query(sdl) -> list[SdlPad] | None:
    if sdl.SDL_Init(SDL_INIT_JOYSTICK | SDL_INIT_GAMECONTROLLER) != 0:
        return None
    pads: list[SdlPad] = []
    try:
        sdl.SDL_NumJoysticks.restype = ctypes.c_int
        sdl.SDL_JoystickNameForIndex.restype = ctypes.c_char_p
        sdl.SDL_JoystickNameForIndex.argtypes = [ctypes.c_int]
        sdl.SDL_GameControllerMappingForDeviceIndex.restype = ctypes.c_void_p
        sdl.SDL_GameControllerMappingForDeviceIndex.argtypes = [ctypes.c_int]
        sdl.SDL_free.argtypes = [ctypes.c_void_p]
        has_ids = hasattr(sdl, "SDL_JoystickGetDeviceVendor")
        if has_ids:
            sdl.SDL_JoystickGetDeviceVendor.restype = ctypes.c_int
            sdl.SDL_JoystickGetDeviceVendor.argtypes = [ctypes.c_int]
            sdl.SDL_JoystickGetDeviceProduct.restype = ctypes.c_int
            sdl.SDL_JoystickGetDeviceProduct.argtypes = [ctypes.c_int]
        for index in range(sdl.SDL_NumJoysticks()):
            raw = sdl.SDL_JoystickNameForIndex(index)
            name = raw.decode("utf-8", "replace") if raw else f"mando {index}"
            mapping: dict[str, str] = {}
            pointer = sdl.SDL_GameControllerMappingForDeviceIndex(index)
            if pointer:
                try:
                    mapping = _parse_mapping(ctypes.string_at(pointer).decode(
                        "utf-8", "replace"))
                finally:
                    sdl.SDL_free(pointer)
            vendor = sdl.SDL_JoystickGetDeviceVendor(index) if has_ids else 0
            product = sdl.SDL_JoystickGetDeviceProduct(index) if has_ids else 0
            pads.append(SdlPad(
                index=index, name=name, vendor=vendor, product=product,
                guid=_device_guid(sdl, index, vendor, product),
                mapping=mapping))
    finally:
        sdl.SDL_Quit()
    return pads


def find_pad(pad: PadInfo, search_root: Path,
             taken: set[int] | None = None,
             pads: list[SdlPad] | None = None) -> SdlPad | None:
    """El mando de SDL que corresponde a un mando detectado por HID.

    `taken` son los indices de SDL que ya usa otro mando. Dos mandos iguales
    tienen el mismo VID/PID y el mismo nombre: sin esto los dos cogian el
    primer indice y un mando movia a dos jugadores. `pads` evita volver a
    preguntar a SDL cuando la lista ya se tiene.
    """
    pads = list_pads(search_root) if pads is None else pads
    for candidate in pads:
        if taken and candidate.index in taken:
            continue
        if (pad.vendor_id and candidate.vendor == pad.vendor_id
                and candidate.product == pad.product_id):
            return candidate
    for candidate in pads:
        if taken and candidate.index in taken:
            continue
        if candidate.name.strip().lower() == pad.name.strip().lower():
            return candidate
    return None


def safe_filename(name: str) -> str:
    """Quita del nombre los caracteres que Windows no admite en un archivo."""
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if ch in bad else ch for ch in name).strip(" .")
    return cleaned or "mando"
