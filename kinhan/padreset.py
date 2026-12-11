"""Reinicio de los mandos.

Dos niveles, porque no son lo mismo:

- `soft_reset`: cierra las asas del programa y las vuelve a abrir. No pide
  permiso y se hace solo al abrir la aplicacion. Sirve cuando un programa
  se quedo con el mando o el driver se quedo a medias.
- `hard_restart`: pide permiso a Windows y apaga y enciende los dispositivos
  del mando. Hace falta cuando el driver sigue en error y el mando no aparece
  ni en el Panel de control.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

# Fabricantes de los mandos del mueble: Nintendo (Switch Pro) y Hori.
# Windows escribe el identificador de dos formas: por cable es `VID_057E`
# y por Bluetooth `VID&0002057e`, asi que se buscan las dos.
PAD_IDS = (r"VID[&_].*057E", r"VID[&_].*0F0D")


def pnp_ids(timeout: int = 20) -> list[str]:
    """Identificadores de los mandos que Windows ve ahora mismo."""
    filter_text = "|".join(PAD_IDS)
    # Solo los nodos de mando: los servicios de Bluetooth se quedan fuera,
    # que apagarlos desengancharia los mandos inalambricos.
    script = (
        "Get-PnpDevice -PresentOnly | Where-Object { "
        "$_.Class -eq 'HIDClass' -and "
        f"$_.InstanceId -match '(?i){filter_text}' "
        "} | ForEach-Object { $_.InstanceId }"
    )
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", script],
            capture_output=True, text=True, timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def _script(ids: list[str]) -> str:
    lines = ["$ErrorActionPreference = 'SilentlyContinue'"]
    for instance_id in ids:
        lines.append(f"Disable-PnpDevice -InstanceId '{instance_id}' -Confirm:$false")
    lines.append("Start-Sleep -Seconds 2")
    for instance_id in ids:
        lines.append(f"Enable-PnpDevice -InstanceId '{instance_id}' -Confirm:$false")
    return "\n".join(lines) + "\n"


def hard_restart(wait: int = 30) -> tuple[bool, str]:
    """Apaga y enciende los mandos en Windows. Pide permiso (UAC)."""
    ids = pnp_ids()
    if not ids:
        return False, "Windows no ve ningun mando, asi que no hay nada que reiniciar."
    path = Path(tempfile.gettempdir()) / "kinhan_reset_mandos.ps1"
    path.write_text(_script(ids), encoding="utf-8-sig")
    command = (
        "Start-Process powershell -Verb RunAs -Wait -ArgumentList "
        f"'-NoProfile','-ExecutionPolicy','Bypass','-File','{path}'"
    )
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", command],
            capture_output=True, text=True, timeout=wait,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return True, "El reinicio tarda mas de la cuenta; mira si el mando ya responde."
    except OSError as exc:
        return False, f"No se pudo pedir permiso a Windows: {exc}"
    if done.returncode != 0:
        return False, "Windows no hizo el reinicio (permiso denegado)."
    return True, f"Reiniciados {len(ids)} dispositivo(s) del mando en Windows."
