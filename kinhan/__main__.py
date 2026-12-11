"""Linea de comandos: discover, pads, map y gui."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from . import __version__, padorder
from .discovery import find_arcade_root, scan, write_report
from .emulators.retroarch import default_bindings, profile_filename
from .emulators.registry import find_installed
from .pads.detector import Detector
from .pads.model import PadInfo, XINPUT_TAG
from .profiles import get_profile


VIRTUAL_PAD = PadInfo(
    uid="virtual:0", kind="xinput", name="Mando de prueba (Xbox)",
    vendor_id=0x045E, product_id=0x028E, slot=1, buttons=15, axes=6,
    driver="xinput", model_key="xinput:045e:028e")


def cmd_discover(args) -> int:
    report = scan(Path(args.root) if args.root else None)
    out = write_report(report, Path(args.out))
    print(f"Informe escrito en {out}")
    for emu in report.emulators:
        state = "SI" if emu.exe else ("carpeta" if emu.folder else "no")
        print(f"  {emu.name:<12} {state:<8} {emu.exe or emu.folder or '-'}")
    return 0


def _button_names(info, state) -> list[str]:
    if info.kind == "xinput":
        return [XINPUT_TAG.get(i, f"boton {i + 1}") for i in sorted(state.buttons)]
    return [f"boton {i + 1}" for i in sorted(state.buttons)]


def cmd_pads(_args) -> int:
    detector = Detector()
    detector.start()
    print("Leyendo mandos. Pulsa botones. Ctrl+C para salir.\n")
    try:
        while True:
            lines = []
            for snap in detector.snapshot():
                names = _button_names(snap.info, snap.state)
                axes = {k: v for k, v in snap.state.axes.items() if abs(v) > 6000}
                lines.append(
                    f"[{snap.info.slot}] {snap.info.name} {snap.info.vid_pid} "
                    f"| pulsado: {', '.join(names) or '-'} | ejes: {axes or '-'}")
            print("\r\033[K", end="")
            print("  ||  ".join(lines) if lines else "Sin mandos conectados", end="", flush=True)
            time.sleep(0.25)
    except KeyboardInterrupt:
        print("\nFin.")
    finally:
        detector.stop()
    return 0


def cmd_map(args) -> int:
    root = find_arcade_root(Path(args.root) if args.root else None)
    if root is None:
        print("No encuentro la carpeta Arcade del disco. Usa --root.")
        return 1
    if getattr(args, "virtual", False):
        if not getattr(args, "output", None) and not args.dry_run:
            print("Con --virtual hace falta --output: no se escribe en el disco "
                  "sin un mando real.")
            return 2
        pads = [VIRTUAL_PAD]
        print("Usando un mando de prueba (no hay mando real conectado).")
    else:
        detector = Detector()
        detector.start()
        time.sleep(1.5)
        pads = [snap.info for snap in detector.snapshot()]
        detector.stop()
    if not pads:
        print("No hay mandos conectados.")
        return 1
    pads = padorder.arrange(pads, padorder.load())
    for pad in pads:
        print(f"Jugador {pad.slot}: {pad.name} {pad.vid_pid}")
        if pad.kind == "hid" and not get_profile(pad.model_key):
            print(f"  Aviso: {pad.name} no tiene mapeo aprendido; se usa el "
                  "reparto estandar por posicion.")
    adapters = [a for a, _folder in find_installed(root)]
    if not adapters:
        print("No hay adaptadores disponibles para este disco.")
        return 1
    bindings = {}
    for pad in pads:
        learned = get_profile(pad.model_key)
        bindings[pad.uid] = default_bindings(pad, learned)
    output = Path(args.output) if getattr(args, "output", None) else None
    if getattr(args, "joypad_driver", None):
        for adapter in adapters:
            if not hasattr(adapter, "set_joypad_driver"):
                continue
            result = adapter.set_joypad_driver(args.joypad_driver)
            print(f"Driver de {adapter.title} cambiado a {args.joypad_driver}")
            print(f"  copia de retroarch.cfg: {result.backup}")
    for adapter in adapters:
        if args.dry_run:
            folder = adapter.target_dir(output)
            print(f"\n===== {adapter.title}: {folder}")
            if hasattr(adapter, "joypad_driver"):
                print(f"driver de mandos: {adapter.joypad_driver}")
            for pad in pads:
                if not adapter.can_map(pad):
                    print(f"--- {pad.summary()}: SIN MAPEO para este emulador")
            try:
                body = adapter.preview_text(
                    pads, {p.uid: default_bindings(p, get_profile(p.model_key))
                           for p in pads})
            except Exception as exc:
                print(f"Error en {adapter.title}: {exc}")
                continue
            if body:
                print(body)
            elif hasattr(adapter, "profile_for"):
                for pad in pads:
                    if adapter.can_map(pad):
                        print(adapter.profile_for(pad, get_profile(pad.model_key)))
            continue
        try:
            results = adapter.write_pads(pads, bindings, target_dir=output)
        except Exception as exc:
            print(f"Error en {adapter.title}: {exc}")
            continue
        for result in results:
            print(f"Escrito: {result.path}")
            if result.backup:
                print(f"  copia: {result.backup}")
        for note in getattr(adapter, "skipped", []):
            print(f"Sin mapeo: {note}")
        for note in getattr(adapter, "notes", []):
            print(f"Aviso: {note}")
    return 0


def cmd_emulators(args) -> int:
    """Lista los emuladores instalados, su version y sus archivos de mandos."""
    root = find_arcade_root(Path(args.root) if args.root else None)
    if root is None:
        print("No encuentro la carpeta Arcade del disco. Usa --root.")
        return 1
    for adapter, folder in find_installed(root):
        files = adapter.config_files()
        found = sum(1 for path in files if path.is_file())
        print(f"{adapter.title:<28} {adapter.version or 'sin datos':<14}"
              f" archivos {found}/{len(files)}  {folder}")
    return 0


def _find_adapter(adapters, name: str):
    wanted = name.strip().lower()
    for adapter, folder in adapters:
        if wanted in (adapter.title.lower(), adapter.slug.lower(),
                      folder.name.lower()):
            return adapter, folder
    return None, None


def cmd_update(args) -> int:
    from .updater import (UpdateEntry, UpdateError, apply_update, is_newer,
                          load_manifest, rollback)

    root = find_arcade_root(Path(args.root) if args.root else None)
    if root is None:
        print("No encuentro la carpeta Arcade del disco. Usa --root.")
        return 1
    manifest = load_manifest(Path(args.manifest))
    adapters = find_installed(root)

    if args.list or not args.emulator:
        if not args.list and not args.emulator:
            print("Usa --list para ver los emuladores o --emulator NOMBRE.\n")
        for adapter, folder in adapters:
            installed = adapter.version or "sin datos"
            entry = manifest.get(adapter.title) or manifest.get(adapter.slug)
            available = entry.version if entry else ""
            mark = "  <- nueva" if entry and is_newer(available, installed) else ""
            print(f"{adapter.title:<30} instalada {installed:<14}"
                  f" disponible {available or '-':<12}{mark}")
        if not manifest:
            print("\nNo hay manifiesto. Copia data/updates.example.json a "
                  "data/updates.json y pon la version, la direccion y la huella.")
        if not args.emulator:
            return 0

    adapter, folder = _find_adapter(adapters, args.emulator)
    if adapter is None:
        print(f"No encuentro el emulador {args.emulator}. Usa --list.")
        return 2

    if args.rollback:
        try:
            rollback(folder, Path(args.rollback))
        except UpdateError as exc:
            print(f"No se pudo volver atras: {exc}")
            return 1
        print(f"Repuesta la copia en {folder}")
        return 0

    entry = manifest.get(adapter.title) or manifest.get(adapter.slug)
    if entry is None and args.file:
        entry = UpdateEntry(version=args.version or "", note="paquete local")
    if entry is None:
        print(f"El manifiesto no tiene una version para {adapter.title}.")
        return 2

    from .rocketlauncher import check as rocket_check

    installed = adapter.version
    print(f"Emulador: {adapter.title}  ({folder})")
    print(f"Instalada: {installed or 'sin datos'}   Nueva: {entry.version or '?'}")
    if entry.note:
        print(f"Nota: {entry.note}")
    compat = rocket_check(root, folder, entry.version)
    print(f"Rocket Launcher usa este emulador en {len(compat.systems)} sistema(s).")
    for use in compat.systems[:6]:
        print(f"  - {use.system}  (modulo {use.module or '-'})")
    if len(compat.systems) > 6:
        print(f"  ... y {len(compat.systems) - 6} mas")
    for message in compat.errors:
        print(f"ERROR: {message}")
    for message in compat.warnings:
        print(f"Aviso: {message}")
    if compat.errors and not args.force:
        print("No se actualiza: Rocket Launcher se quedaria sin modulo. "
              "Usa --force solo si sabes lo que haces.")
        return 1
    if args.dry_run:
        print("Solo comprobacion: no se cambia nada.")
    elif not args.yes:
        answer = input("Se hara copia y se cambiaran archivos. ¿Continuar? [s/N] ")
        if answer.strip().lower() not in ("s", "si", "sí", "y"):
            print("Cancelado.")
            return 0

    try:
        result = apply_update(
            folder, adapter.exe_name, entry,
            source=Path(args.file) if args.file else None,
            dry_run=args.dry_run, installed_version=installed)
    except UpdateError as exc:
        print(f"No se actualizo: {exc}")
        return 1
    if result.dry_run:
        print("El paquete es correcto y trae el ejecutable. No se cambio nada.")
        return 0
    print(f"Actualizado: {result.copied} archivo(s).")
    if result.backup:
        print(f"Copia de seguridad: {result.backup}")
        print("Para volver atras: py -3 -m kinhan update --emulator "
              f"\"{adapter.title}\" --rollback \"{result.backup}\"")
    missing = [str(path) for path in adapter.config_files() if not path.is_file()]
    for path in missing:
        print(f"Aviso: la version nueva no tiene {path}. Revisa el mapeo.")
    if not args.no_map_pads:
        _map_after_update(adapter)
    print("Prueba un juego de cada sistema antes de dar la actualizacion por buena.")
    return 0


def _map_after_update(adapter) -> None:
    """Deja los mandos como estaban: la version nueva suele perder el mapeo."""
    detector = Detector()
    detector.start()
    time.sleep(1.5)
    pads = padorder.arrange([snap.info for snap in detector.snapshot()],
                            padorder.load())
    detector.stop()
    if not pads:
        print("No hay mandos conectados: vuelve a mapear cuando conectes uno.")
        return
    bindings = {pad.uid: default_bindings(pad, get_profile(pad.model_key))
                for pad in pads}
    try:
        results = adapter.write_pads(pads, bindings)
    except Exception as exc:
        print(f"No se pudo volver a mapear: {exc}")
        return
    for result in results:
        print(f"Mapeo escrito: {result.path}")
    for note in getattr(adapter, "notes", []):
        print(f"Aviso: {note}")


def cmd_gui(_args) -> int:
    from .ui.app import run
    run()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kinhan", description="Controlador de mandos para disco HyperSpin.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("discover", help="Fase 0: escanear el disco (solo lectura)")
    p.add_argument("--root", help="Carpeta Arcade o letra del disco")
    p.add_argument("--out", default="emuladores.encontrados.md")
    p.set_defaults(func=cmd_discover)

    p = sub.add_parser("pads", help="Ver mandos conectados en la consola")
    p.set_defaults(func=cmd_pads)

    p = sub.add_parser("map", help="Escribir el mapeo en los adaptadores disponibles")
    p.add_argument("--root", help="Carpeta Arcade o letra del disco")
    p.add_argument("--dry-run", action="store_true",
                   help="Ensenar el perfil sin escribir nada")
    p.add_argument("--output", help="Escribir en otra carpeta (para probar)")
    p.add_argument("--virtual", action="store_true",
                   help="Usar un mando de prueba (solo con --output)")
    p.add_argument("--joypad-driver",
                   help="Cambiar el driver de mandos de RetroArch (dinput o xinput)")
    p.set_defaults(func=cmd_map)

    p = sub.add_parser("emulators", help="Ver emuladores, version y archivos")
    p.add_argument("--root", help="Carpeta Arcade o letra del disco")
    p.set_defaults(func=cmd_emulators)

    p = sub.add_parser("update", help="Actualizar un emulador con vuelta atras")
    p.add_argument("--root", help="Carpeta Arcade o letra del disco")
    p.add_argument("--manifest", default=str(Path("data") / "updates.json"),
                   help="Manifiesto con version, direccion y huella")
    p.add_argument("--list", action="store_true", help="Ver versiones")
    p.add_argument("--emulator", help="Nombre del emulador (ver --list)")
    p.add_argument("--file", help="Paquete zip local en vez de descargar")
    p.add_argument("--version", help="Version del paquete local")
    p.add_argument("--rollback", help="Copia de seguridad que se repone")
    p.add_argument("--dry-run", action="store_true",
                   help="Comprobar el paquete sin cambiar nada")
    p.add_argument("--yes", action="store_true", help="No pedir confirmacion")
    p.add_argument("--force", action="store_true",
                   help="Actualizar aunque Rocket Launcher pierda el modulo")
    p.add_argument("--no-map-pads", action="store_true",
                   help="No volver a escribir el mapeo de los mandos")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("gui", help="Abrir la ventana de la aplicacion")
    p.set_defaults(func=cmd_gui)

    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
