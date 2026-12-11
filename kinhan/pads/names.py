"""Nombre del mando que usa DirectInput (y por tanto RetroArch)."""
from __future__ import annotations

import winreg

OEM_KEY = (r"System\CurrentControlSet\Control\MediaProperties"
           r"\PrivateProperties\Joystick\OEM")


def dinput_name(vendor_id: int, product_id: int) -> str:
    """Lee el nombre que guarda Windows para este mando (OEMName)."""
    subkey = f"{OEM_KEY}\\VID_{vendor_id:04X}&PID_{product_id:04X}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, subkey) as key:
                value, _kind = winreg.QueryValueEx(key, "OemName")
                if isinstance(value, str) and value.strip():
                    return value.strip()
        except OSError:
            continue
    return ""
