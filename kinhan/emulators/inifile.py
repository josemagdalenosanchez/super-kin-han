"""Utilidades para editar archivos ini sin perder el resto del contenido."""
from __future__ import annotations

import re
from pathlib import Path


def read_lines(path: Path, encoding: str = "utf-8-sig") -> list[str]:
    """Lineas del archivo. Algunos emuladores lo guardan en ANSI (cp1252)."""
    try:
        return path.read_text(encoding=encoding, errors="replace").splitlines()
    except OSError:
        return []


def replace_sections(lines: list[str], sections: dict[str, list[str]]) -> list[str]:
    """Cambia el contenido de unas secciones y deja las demas iguales."""
    result: list[str] = []
    pending = dict(sections)
    index = 0
    while index < len(lines):
        line = lines[index]
        match = re.match(r"^\[(.+?)\]\s*$", line.strip())
        if match and match.group(1) in pending:
            name = match.group(1)
            result.append(f"[{name}]")
            result.extend(pending.pop(name))
            index += 1
            while index < len(lines) and not re.match(r"^\[.+?\]\s*$", lines[index].strip()):
                index += 1
            continue
        result.append(line)
        index += 1
    for name, body in pending.items():
        result.append(f"[{name}]")
        result.extend(body)
        result.append("")
    return result
