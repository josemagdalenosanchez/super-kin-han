"""Modelo de datos de mandos y nombres estandar RetroPad."""
from __future__ import annotations

from dataclasses import dataclass, field

# Funciones RetroPad, en el orden en que se piden en la prueba de 8 botones.
RETROPAD = (
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "l", "r", "l2", "r2", "l3", "r3",
    "select", "start", "menu",
)

# Nombres que se muestran al usuario.
RETROPAD_LABEL = {
    "up": "Arriba", "down": "Abajo", "left": "Izquierda", "right": "Derecha",
    "a": "A", "b": "B", "x": "X", "y": "Y",
    "l": "L1", "r": "R1", "l2": "L2", "r2": "R2", "l3": "L3", "r3": "R3",
    "select": "Select", "start": "Start", "menu": "Guide/Home",
}

# Indices de boton del driver "xinput" de RetroArch.
XINPUT_BTN = {
    "a": 0, "b": 1, "x": 2, "y": 3,
    "l": 4, "r": 5, "select": 6, "start": 7,
    "l3": 8, "r3": 9, "menu": 10,
    "up": 11, "down": 12, "left": 13, "right": 14,
}

# Ejes del driver "xinput" de RetroArch: (indice, signo de "plus").
XINPUT_AXIS = {
    "l_x": (0, 1), "l_y": (1, -1),
    "r_x": (2, 1), "r_y": (3, -1),
    "l2": (4, 1), "r2": (5, 1),
}

# Uso HID del "hat switch" (D-pad digital como eje de 8 posiciones).
HAT_USAGE = 0x39
GENERIC_DESKTOP = 0x01
BUTTON_PAGE = 0x09

# Orden de los botones XInput, para mostrar "boton 3" con nombre claro.
XINPUT_TAG = {
    0: "A", 1: "B", 2: "X", 3: "Y", 4: "LB", 5: "RB",
    6: "Back", 7: "Start", 8: "L3", 9: "R3", 10: "Guide",
    11: "D-Pad Arriba", 12: "D-Pad Abajo", 13: "D-Pad Izquierda", 14: "D-Pad Derecha",
}


@dataclass(frozen=True)
class PadInfo:
    """Un mando detectado. Los datos no cambian mientras esta conectado."""

    uid: str                 # identificador estable dentro de la sesion
    kind: str                # "xinput" o "hid"
    name: str
    vendor_id: int = 0
    product_id: int = 0
    serial: str = ""
    slot: int = 0            # numero de orden (1..n) del mando
    buttons: int = 0         # cuantos botones tiene
    axes: int = 0            # cuantos ejes tiene
    has_hat: bool = False    # el D-pad llega como eje de 8 posiciones
    driver: str = ""         # driver de RetroArch que le corresponde
    path: str = ""           # ruta del dispositivo (solo HID)
    model_key: str = ""      # clave para recordar el mapeo aprendido

    @property
    def vid_pid(self) -> str:
        return f"{self.vendor_id:04X}:{self.product_id:04X}"

    def summary(self) -> str:
        return f"{self.name} [{self.kind} {self.vid_pid}]"


@dataclass(frozen=True)
class PadState:
    """Estado instantaneo de un mando."""

    buttons: frozenset = frozenset()
    axes: dict = field(default_factory=dict)     # "page:usage" -> -32768..32767
    hats: dict = field(default_factory=dict)     # "page:usage" -> 0..7 (0.5 = suelto)
    packet: int = 0

    def is_idle(self) -> bool:
        if self.buttons:
            return False
        for value in self.axes.values():
            if abs(value) > 8000:
                return False
        for value in self.hats.values():
            if value not in (0, 5, -1, 8):
                return False
        return True


@dataclass(frozen=True)
class Binding:
    """Origen fisico de una funcion RetroPad."""

    kind: str        # "btn", "axis" o "hat"
    index: int = 0
    sign: int = 0    # +1 / -1 para ejes; 0 para botones

    def label(self) -> str:
        if self.kind == "btn":
            return f"boton {self.index + 1}"
        if self.kind == "axis":
            return f"eje {self.index} {'+' if self.sign > 0 else '-'}"
        return "D-pad (hat)"
