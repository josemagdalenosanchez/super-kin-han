"""Lista los mandos en el orden de DirectInput (el que usa RetroArch "dinput").

Solo lectura: no abre ningun emulador. Sirve para comprobar el indice que
RetroArch asigna a cada mando (jugador 1 = indice 0).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kinhan.pads.dinput import list_devices  # noqa: E402


if __name__ == "__main__":
    devices = list_devices()
    if not devices:
        print("DirectInput no ve ningun mando. Conecta un mando y repite.")
    for device in devices:
        print(f"[{device.index}] {device.name}  ({device.product})  "
              f"{device.vendor_id:04X}:{device.product_id:04X}")
