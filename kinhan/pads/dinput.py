"""Mandos en el orden de DirectInput, el mismo que ve RetroArch "dinput".

RetroArch y Supermodel eligen el mando por su sitio en la lista de
DirectInput (`input_playerN_joypad_index`, `JOY1`, `JOY2`), no por su nombre.
El orden de Windows no tiene por que coincidir con la lista del programa:
por eso el jugador 1 salia con otro mando.

Aqui se pregunta a la misma API (dinput8.dll, clase de mando de juego) que
usa el emulador. La consulta es de solo lectura y no abre ningun emulador.
"""
from __future__ import annotations

import ctypes
from ctypes import c_void_p, wintypes
from dataclasses import dataclass

from .model import PadInfo

DI8DEVCLASS_GAMECTRL = 4
DIEDFL_ATTACHEDONLY = 0x00000001
DIRECTINPUT_VERSION = 0x0800
IID_IDirectInput8W = "{BF798031-483A-4DA2-AA99-5D64ED369700}"

GUID = ctypes.c_ubyte * 16


class DIDEVICEINSTANCEW(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("guidInstance", GUID),
        ("guidProduct", GUID),
        ("dwDevType", wintypes.DWORD),
        ("tszInstanceName", wintypes.WCHAR * 260),
        ("tszProductName", wintypes.WCHAR * 260),
        ("guidFFDriver", GUID),
        ("wUsagePage", wintypes.WORD),
        ("wUsage", wintypes.WORD),
    ]


@dataclass(frozen=True)
class DInputDevice:
    """Un mando en la lista de DirectInput."""

    index: int
    name: str
    product: str = ""
    vendor_id: int = 0
    product_id: int = 0

    def matches(self, pad: PadInfo) -> bool:
        if (pad.vendor_id and self.vendor_id and self.product_id
                and pad.product_id == self.product_id
                and pad.vendor_id == self.vendor_id):
            return True
        mine = self.name.strip().lower()
        wanted = pad.name.strip().lower()
        return bool(mine and wanted) and (mine == wanted
                                          or wanted in mine
                                          or mine in wanted)


def parse_ids(raw: bytes) -> tuple[int, int]:
    """VID y PID del GUID de producto de DirectInput (USB)."""
    if len(raw) < 4:
        return 0, 0
    product = raw[0] | (raw[1] << 8)
    vendor = raw[2] | (raw[3] << 8)
    return vendor, product


def list_devices() -> list[DInputDevice]:
    """Mandos conectados, en el orden de DirectInput. [] si no puede."""
    try:
        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)
        ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(GUID)]
        ole32.CLSIDFromString.restype = ctypes.c_long
        iid = GUID()
        if ole32.CLSIDFromString(IID_IDirectInput8W, ctypes.byref(iid)) != 0:
            return []

        kernel32 = ctypes.windll.kernel32
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE

        dinput8 = ctypes.WinDLL("dinput8.dll")
        dinput8.DirectInput8Create.argtypes = [
            wintypes.HMODULE, wintypes.DWORD, ctypes.POINTER(GUID),
            ctypes.POINTER(c_void_p), c_void_p]
        dinput8.DirectInput8Create.restype = ctypes.c_long
        api = c_void_p()
        if dinput8.DirectInput8Create(
                kernel32.GetModuleHandleW(None), DIRECTINPUT_VERSION,
                ctypes.byref(iid), ctypes.byref(api), None) != 0:
            return []
    except (AttributeError, OSError):
        return []

    devices: list[dict] = []
    try:
        vtable = ctypes.cast(api, ctypes.POINTER(ctypes.POINTER(c_void_p)))[0]
        callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, ctypes.POINTER(DIDEVICEINSTANCEW), c_void_p)
        enum_devices = ctypes.WINFUNCTYPE(
            ctypes.c_long, c_void_p, wintypes.DWORD, callback_type,
            c_void_p, wintypes.DWORD)(vtable[4])

        def callback(instance, _ref):
            info = instance.contents
            vendor, product = parse_ids(bytes(info.guidProduct))
            devices.append({
                "name": info.tszInstanceName or info.tszProductName,
                "product": info.tszProductName,
                "vendor": vendor,
                "product_id": product,
            })
            return True

        enum_devices(api, DI8DEVCLASS_GAMECTRL, callback_type(callback),
                     None, DIEDFL_ATTACHEDONLY)
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(vtable[2])
        release(api)
    except (ValueError, OSError):
        return []

    return [DInputDevice(index=index, name=item["name"],
                         product=item["product"],
                         vendor_id=item["vendor"],
                         product_id=item["product_id"])
            for index, item in enumerate(devices)]


def device_index(pad: PadInfo, devices: list[DInputDevice],
                 taken: set[int] | None = None) -> int | None:
    """Sitio del mando en la lista de DirectInput, o None si no esta.

    `taken` son los indices que ya usa otro mando. Dos mandos iguales tienen
    el mismo VID/PID y el mismo nombre, asi que sin esto los dos cogian el
    primer indice: el jugador 2 movia el mando del jugador 1.
    """
    for device in devices:
        if taken and device.index in taken:
            continue
        if device.matches(pad):
            return device.index
    return None
