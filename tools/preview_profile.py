"""Muestra los perfiles de ejemplo sin tocar el disco ni el registro de mandos."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kinhan.emulators.retroarch import (  # noqa: E402
    default_bindings, profile_filename, render_profile)
from kinhan.pads.model import Binding, PadInfo  # noqa: E402

PADS = [
    PadInfo(uid="xinput:0", kind="xinput", name="Mando Xbox (puerto 1)",
            vendor_id=0x045E, product_id=0x028E, slot=1, buttons=15, axes=6,
            driver="xinput", model_key="xinput:045e:028e"),
    PadInfo(uid="hid:1", kind="hid", name="Generic USB Joystick",
            vendor_id=0x0079, product_id=0x0006, slot=2, buttons=12, axes=5,
            driver="dinput", model_key="hid:0079:0006:generic usb joystick"),
]

APRENDIDO = {
    "a": Binding("btn", 1), "b": Binding("btn", 2),
    "x": Binding("btn", 0), "y": Binding("btn", 3),
    "up": Binding("hat"), "down": Binding("hat"),
    "left": Binding("hat"), "right": Binding("hat"),
    "start": Binding("btn", 9), "select": Binding("btn", 8),
    "l": Binding("btn", 4), "r": Binding("btn", 5),
}


def main() -> int:
    out = Path("ejemplos")
    out.mkdir(exist_ok=True)
    for pad in PADS:
        learned = APRENDIDO if pad.kind == "hid" else None
        text = render_profile(pad, default_bindings(pad, learned))
        path = out / profile_filename(pad)
        path.write_text(text, encoding="utf-8")
        print(f"{path}  ({len(text.splitlines())} lineas)")
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
