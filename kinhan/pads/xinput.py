"""Lectura de mandos Xbox con XInput (sin dependencias externas)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt

from .model import PadInfo, PadState

ERROR_SUCCESS = 0
ERROR_DEVICE_NOT_CONNECTED = 1167

BUTTON_BITS = {
    "up": 0x0001, "down": 0x0002, "left": 0x0004, "right": 0x0008,
    "start": 0x0010, "select": 0x0020, "l3": 0x0040, "r3": 0x0080,
    "l": 0x0100, "r": 0x0200, "menu": 0x0400,
    "a": 0x1000, "b": 0x2000, "x": 0x4000, "y": 0x8000,
}

# Indice de boton RetroArch xinput -> mascara XInput.
INDEX_TO_MASK = {
    0: 0x1000, 1: 0x2000, 2: 0x4000, 3: 0x8000,
    4: 0x0100, 5: 0x0200, 6: 0x0020, 7: 0x0010,
    8: 0x0040, 9: 0x0080, 10: 0x0400,
    11: 0x0001, 12: 0x0002, 13: 0x0004, 14: 0x0008,
}


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wt.WORD),
        ("bLeftTrigger", wt.BYTE),
        ("bRightTrigger", wt.BYTE),
        ("sThumbLX", ctypes.c_short),
        ("sThumbLY", ctypes.c_short),
        ("sThumbRX", ctypes.c_short),
        ("sThumbRY", ctypes.c_short),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wt.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


def _load() -> ctypes.WinDLL | None:
    for name in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
        try:
            dll = ctypes.WinDLL(name)
        except OSError:
            continue
        dll.XInputGetState.argtypes = [wt.DWORD, ctypes.POINTER(XINPUT_STATE)]
        dll.XInputGetState.restype = wt.DWORD
        return dll
    return None


class XInputSource:
    """Los cuatro puertos XInput de Windows."""

    MAX_SLOTS = 4

    def __init__(self) -> None:
        self._dll = _load()
        self._state = XINPUT_STATE()
        self.available = self._dll is not None

    def scan(self) -> list[PadInfo]:
        if self._dll is None:
            return []
        pads: list[PadInfo] = []
        for slot in range(self.MAX_SLOTS):
            if self._dll.XInputGetState(slot, ctypes.byref(self._state)) != ERROR_SUCCESS:
                continue
            pads.append(
                PadInfo(
                    uid=f"xinput:{slot}",
                    kind="xinput",
                    name=f"Mando Xbox (puerto {slot + 1})",
                    vendor_id=0x045E,
                    product_id=0x028E,
                    slot=slot + 1,
                    buttons=15,
                    axes=6,
                    driver="xinput",
                    model_key="xinput:045e:028e",
                )
            )
        return pads

    def state(self, info: PadInfo) -> PadState | None:
        if self._dll is None:
            return None
        slot = info.slot - 1
        if self._dll.XInputGetState(slot, ctypes.byref(self._state)) != ERROR_SUCCESS:
            return None
        pad = self._state.Gamepad
        pressed = frozenset(i for i, mask in INDEX_TO_MASK.items() if pad.wButtons & mask)
        axes = {
            0: pad.sThumbLX,
            1: pad.sThumbLY,
            2: pad.sThumbRX,
            3: pad.sThumbRY,
            4: pad.bLeftTrigger * 257 - 32768,
            5: pad.bRightTrigger * 257 - 32768,
        }
        return PadState(buttons=pressed, axes=axes, packet=self._state.dwPacketNumber)
