"""Orden de los mandos: el primero de la lista es el jugador 1.

El orden se guarda por modelo de mando (no por indice de Windows), asi
sigue igual cuando se desconecta y se vuelve a conectar un mando.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .pads.model import PadInfo
from .safeio import read_json, write_json

DEFAULT_PATH = Path("data") / "pad_order.json"


def key(pad: PadInfo) -> str:
    """Clave estable de un mando para recordar su sitio."""
    if pad.model_key:
        return pad.model_key
    return f"{pad.kind}:{pad.vendor_id:04x}:{pad.product_id:04x}:{pad.name.lower()}"


def load(path: Path = DEFAULT_PATH) -> list[str]:
    data = read_json(path, [])
    if not isinstance(data, list):
        return []
    return [str(item) for item in data]


def save(order: list[str], path: Path = DEFAULT_PATH) -> None:
    write_json(path, list(order), note="Orden de mandos de KINHAN Pad Manager.")


def arrange(pads: list[PadInfo], order: list[str]) -> list[PadInfo]:
    """Pone los mandos en el orden guardado y numera los jugadores."""
    rank = {item: index for index, item in enumerate(order)}

    def sort_key(item: tuple[int, PadInfo]):
        position, pad = item
        return rank.get(key(pad), len(rank)), position

    ordered = [pad for _pos, pad in sorted(enumerate(pads), key=sort_key)]
    return [replace(pad, slot=index + 1) for index, pad in enumerate(ordered)]


def move(order: list[str], keys: list[str], index: int, delta: int) -> list[str]:
    """Mueve un mando arriba (-1) o abajo (+1) dentro del orden."""
    target = index + delta
    if not 0 <= index < len(keys) or not 0 <= target < len(keys):
        return order
    moved = list(keys)
    moved[index], moved[target] = moved[target], moved[index]
    # Los mandos que no estan conectados ahora no pierden su sitio: van
    # detras, en el orden que ya tenian.
    rest = [item for item in order if item not in moved]
    return moved + rest
