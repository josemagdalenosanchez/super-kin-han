"""Perfiles de mapeo aprendidos (todos los botones), guardados por modelo."""
from __future__ import annotations

from pathlib import Path

from .pads.model import Binding
from .safeio import read_json, write_json

DEFAULT_PATH = Path("data") / "pad_profiles.json"


def load(path: Path = DEFAULT_PATH) -> dict:
    data = read_json(path, {})
    return data if isinstance(data, dict) else {}


def save(data: dict, path: Path = DEFAULT_PATH) -> None:
    write_json(path, data, note="Perfiles de mandos generados por KINHAN Pad Manager.")


def to_bindings(raw: dict) -> dict[str, Binding]:
    result: dict[str, Binding] = {}
    for name, value in (raw or {}).items():
        try:
            result[name] = Binding(kind=value[0], index=int(value[1]), sign=int(value[2]))
        except (TypeError, ValueError, IndexError):
            continue
    return result


def from_bindings(bindings: dict[str, Binding]) -> dict[str, list]:
    return {name: [b.kind, b.index, b.sign] for name, b in bindings.items()}


def get_profile(model_key: str, path: Path = DEFAULT_PATH) -> dict[str, Binding]:
    return to_bindings(load(path).get(model_key, {}))


def put_profile(model_key: str, bindings: dict[str, Binding],
                path: Path = DEFAULT_PATH) -> None:
    data = load(path)
    data[model_key] = from_bindings(bindings)
    save(data, path)
