"""Mapeo comun: que boton fisico hace cada funcion RetroPad."""
from __future__ import annotations

from .pads.model import Binding, PadInfo

# Mando Xbox con el driver xinput: indices fijos.
XBOX_BINDINGS = {
    "a": Binding("btn", 0), "b": Binding("btn", 1),
    "x": Binding("btn", 2), "y": Binding("btn", 3),
    "l": Binding("btn", 4), "r": Binding("btn", 5),
    "select": Binding("btn", 6), "start": Binding("btn", 7),
    "l3": Binding("btn", 8), "r3": Binding("btn", 9),
    "menu": Binding("btn", 10),
    "l2": Binding("axis", 4, 1), "r2": Binding("axis", 5, 1),
    "up": Binding("hat"), "down": Binding("hat"),
    "left": Binding("hat"), "right": Binding("hat"),
}

STICK_BINDINGS = {
    "l_x": Binding("axis", 0, 1), "l_y": Binding("axis", 1, -1),
    "r_x": Binding("axis", 2, 1), "r_y": Binding("axis", 3, -1),
}

DIRECTIONS = ("up", "down", "left", "right")


# Mando tipo Switch por DirectInput: 0 = B, 1 = A, 2 = Y, 3 = X.
# Se reparte por posicion, como un DualShock: a = derecha, b = abajo,
# x = arriba, y = izquierda. Un perfil aprendido manda sobre esto.
HID_ABXY = {"a": 1, "b": 0, "x": 3, "y": 2}

HID_EXTRA = {"l": 4, "r": 5, "select": 8, "start": 9}


def fits_pad(binding: Binding, pad: PadInfo) -> bool:
    """El boton o el eje existe en este mando.

    Un perfil aprendido con otro mando puede pedir un boton 12 en un mando
    de 8. Se descarta para no escribir un mapeo que no funciona.
    """
    if binding.kind == "btn":
        return pad.buttons <= 0 or 0 <= binding.index < pad.buttons
    if binding.kind == "axis":
        return pad.axes <= 0 or 0 <= binding.index < pad.axes
    return True


def pad_bindings(pad: PadInfo, learned: dict[str, Binding] | None = None
                 ) -> dict[str, Binding]:
    """Mapeo de un mando: Xbox conocido, aprendido, o D-pad por hat."""
    if pad.kind == "xinput":
        bindings = dict(XBOX_BINDINGS)
        bindings.update(STICK_BINDINGS)
        return bindings
    bindings = dict(STICK_BINDINGS)
    for name, binding in (learned or {}).items():
        if fits_pad(binding, pad):
            bindings[name] = binding
    if pad.buttons >= 10:
        # Mandos tipo Switch por DirectInput: el boton 0 es B, 1 es A,
        # 2 es Y, 3 es X, 4 es L, 5 es R, 8 es Select y 9 es Start.
        # Asi un mando sin perfil aprendido no queda sin A/B/X/Y.
        for name, number in HID_EXTRA.items():
            bindings.setdefault(name, Binding("btn", number))
        for name, number in HID_ABXY.items():
            bindings.setdefault(name, Binding("btn", number))
    if pad.has_hat and not any(b.kind == "hat" for b in bindings.values()):
        for name in DIRECTIONS:
            bindings.setdefault(name, Binding("hat"))
    return bindings


def button_number(bindings: dict[str, Binding], name: str) -> int | None:
    """Numero de boton (0-based) de una funcion, si es un boton."""
    binding = bindings.get(name)
    if binding is not None and binding.kind == "btn":
        return binding.index
    return None
