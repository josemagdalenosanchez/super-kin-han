"""Consulta a SDL3: los mandos en el mismo orden y con el mismo nombre que
los ve el Dolphin nuevo.

Dolphin numera los mandos por nombre: los que se llaman igual toman 0, 1, 2
en el orden en que SDL se los da. Ese orden no tiene por que coincidir con el
de SDL2, asi que aqui se pregunta a SDL3, la misma libreria que usa Dolphin.

La DLL no viene con el programa: se busca en `tools/sdl3/SDL3.dll` o en la
variable de entorno KINHAN_SDL3. Si no esta, se sigue sin ella.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from pathlib import Path

SDL_INIT_JOYSTICK = 0x00000200
SDL_INIT_GAMEPAD = 0x00002000

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Sdl3Pad:
    """Un mando visto por SDL3, en el orden en que lo ve Dolphin."""

    index: int
    name: str
    vendor: int = 0
    product: int = 0
    serial: str = ""


def search_paths(root: Path | None = None) -> list[Path]:
    """Sitios donde puede estar SDL3.dll, en orden de preferencia."""
    paths: list[Path] = []
    env = os.environ.get("KINHAN_SDL3", "")
    if env:
        paths.append(Path(env))
    base = Path(root) if root else ROOT
    paths.append(base / "tools" / "sdl3" / "SDL3.dll")
    paths.append(base / "SDL3.dll")
    return paths


def _load(root: Path | None = None):
    for path in search_paths(root):
        if path.is_file():
            try:
                return ctypes.CDLL(str(path))
            except OSError:
                continue
    return None


def available(root: Path | None = None) -> bool:
    return _load(root) is not None


def _text(value) -> str:
    return value.decode("utf-8", "replace") if value else ""


def list_pads(root: Path | None = None) -> list[Sdl3Pad]:
    """Mandos conectados, en el orden de SDL3. [] si no hay DLL."""
    lib = _load(root)
    if lib is None:
        return []
    lib.SDL_Init.argtypes = [ctypes.c_uint32]
    lib.SDL_Init.restype = ctypes.c_bool
    lib.SDL_GetJoysticks.argtypes = [ctypes.POINTER(ctypes.c_int)]
    lib.SDL_GetJoysticks.restype = ctypes.POINTER(ctypes.c_uint32)
    lib.SDL_GetGamepadNameForID.argtypes = [ctypes.c_uint32]
    lib.SDL_GetGamepadNameForID.restype = ctypes.c_char_p
    lib.SDL_GetJoystickNameForID.argtypes = [ctypes.c_uint32]
    lib.SDL_GetJoystickNameForID.restype = ctypes.c_char_p
    lib.SDL_GetJoystickVendorForID.argtypes = [ctypes.c_uint32]
    lib.SDL_GetJoystickVendorForID.restype = ctypes.c_uint16
    lib.SDL_GetJoystickProductForID.argtypes = [ctypes.c_uint32]
    lib.SDL_GetJoystickProductForID.restype = ctypes.c_uint16
    lib.SDL_OpenJoystick.argtypes = [ctypes.c_uint32]
    lib.SDL_OpenJoystick.restype = ctypes.c_void_p
    lib.SDL_GetJoystickSerial.argtypes = [ctypes.c_void_p]
    lib.SDL_GetJoystickSerial.restype = ctypes.c_char_p
    lib.SDL_CloseJoystick.argtypes = [ctypes.c_void_p]
    lib.SDL_Quit.argtypes = []

    if not lib.SDL_Init(SDL_INIT_JOYSTICK | SDL_INIT_GAMEPAD):
        return []
    pads: list[Sdl3Pad] = []
    try:
        count = ctypes.c_int(0)
        ids = lib.SDL_GetJoysticks(ctypes.byref(count))
        if not ids:
            return []
        for index in range(count.value):
            joystick_id = ids[index]
            name = (_text(lib.SDL_GetGamepadNameForID(joystick_id))
                    or _text(lib.SDL_GetJoystickNameForID(joystick_id))
                    or f"mando {index}")
            serial = ""
            handle = lib.SDL_OpenJoystick(joystick_id)
            if handle:
                try:
                    serial = _text(lib.SDL_GetJoystickSerial(handle))
                finally:
                    lib.SDL_CloseJoystick(handle)
            pads.append(Sdl3Pad(
                index=index, name=name,
                vendor=lib.SDL_GetJoystickVendorForID(joystick_id),
                product=lib.SDL_GetJoystickProductForID(joystick_id),
                serial=serial))
    finally:
        if ids:
            try:
                lib.SDL_free(ids)
            except AttributeError:
                pass
        lib.SDL_Quit()
    return pads


def device_numbers(pads: list[Sdl3Pad]) -> dict[int, int]:
    """Numero de cada mando dentro de los que se llaman igual."""
    counts: dict[str, int] = {}
    numbers: dict[int, int] = {}
    for pad in pads:
        numbers[pad.index] = counts.get(pad.name, 0)
        counts[pad.name] = numbers[pad.index] + 1
    return numbers


def find_pad(pad, pads: list[Sdl3Pad], taken: set[int]) -> Sdl3Pad | None:
    """El mando de SDL3 que corresponde a un mando detectado.

    Primero por numero de serie (dos mandos iguales se distinguen asi) y
    despues por fabricante y producto.
    """
    serial = (getattr(pad, "serial", "") or "").strip().lower()
    if serial:
        for candidate in pads:
            if candidate.index in taken:
                continue
            if candidate.serial.strip().lower() == serial:
                return candidate
    for candidate in pads:
        if candidate.index in taken:
            continue
        if (pad.vendor_id and candidate.vendor == pad.vendor_id
                and candidate.product == pad.product_id):
            return candidate
    return None
