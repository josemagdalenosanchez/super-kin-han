"""Datos de un ejecutable de Windows (version del archivo)."""
from __future__ import annotations

import ctypes
from pathlib import Path

version = ctypes.WinDLL("version")


def file_version(path: Path) -> str:
    """Version del archivo .exe, por ejemplo '1.7.2662.0'."""
    path = Path(path)
    if not path.is_file():
        return ""
    size = version.GetFileVersionInfoSizeW(str(path), None)
    if not size:
        return ""
    buffer = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(str(path), 0, size, buffer):
        return ""
    pointer = ctypes.c_void_p()
    length = ctypes.c_uint()
    if not version.VerQueryValueW(buffer, "\\", ctypes.byref(pointer), ctypes.byref(length)):
        return ""
    if not pointer or not length.value:
        return ""

    class FIXED(ctypes.Structure):
        _fields_ = [
            ("dwSignature", ctypes.c_uint32),
            ("dwStrucVersion", ctypes.c_uint32),
            ("dwFileVersionMS", ctypes.c_uint32),
            ("dwFileVersionLS", ctypes.c_uint32),
        ]

    info = ctypes.cast(pointer, ctypes.POINTER(FIXED)).contents
    major = info.dwFileVersionMS >> 16
    minor = info.dwFileVersionMS & 0xFFFF
    build = info.dwFileVersionLS >> 16
    revision = info.dwFileVersionLS & 0xFFFF
    return f"{major}.{minor}.{build}.{revision}"
