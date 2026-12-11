"""Ventana: lista de mandos, prueba de botones y escritura del mapeo."""
from __future__ import annotations

import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .. import padorder, padreset
from ..discovery import find_arcade_root, scan, write_report
from ..emulators.retroarch import default_bindings
from ..emulators.registry import find_installed
from ..pads.detector import Detector, PadSnapshot
from ..pads.model import HAT_USAGE, RETROPAD_LABEL, Binding, PadInfo
from ..profiles import get_profile, put_profile

# Todas las funciones del mando, una por paso. Las palancas se piden una
# sola direccion por eje: la otra sale sola con el mismo eje y signo opuesto.
WIZARD_ORDER = (
    "up", "down", "left", "right",
    "a", "b", "x", "y",
    "l", "r", "l2", "r2", "l3", "r3",
    "select", "start", "menu",
    "l_x", "l_y", "r_x", "r_y",
)

# Se pide por POSICION, no por letra: asi la distribucion coincide con
# DualShock en cualquier mando (Switch, Xbox, generico).
WIZARD_LABEL = {
    "up": "Arriba de la cruceta", "down": "Abajo de la cruceta",
    "left": "Izquierda de la cruceta", "right": "Derecha de la cruceta",
    "a": "el boton de la DERECHA del grupo de 4",
    "b": "el boton de ABAJO del grupo de 4",
    "x": "el boton de ARRIBA del grupo de 4",
    "y": "el boton de la IZQUIERDA del grupo de 4",
    "start": "Start (a la derecha del centro)",
    "select": "Select (a la izquierda del centro)",
    "l": "L (hombro izquierdo, arriba)", "r": "R (hombro derecho, arriba)",
    "l2": "L2 (gatillo izquierdo, abajo)", "r2": "R2 (gatillo derecho, abajo)",
    "l3": "L3 (pulsa la palanca izquierda)",
    "r3": "R3 (pulsa la palanca derecha)",
    "menu": "Home / Guide (el boton del centro)",
    "l_x": "la palanca IZQUIERDA hacia la DERECHA",
    "l_y": "la palanca IZQUIERDA hacia ARRIBA",
    "r_x": "la palanca DERECHA hacia la DERECHA",
    "r_y": "la palanca DERECHA hacia ARRIBA",
}
AXIS_THRESHOLD = 12000


def axis_order(state) -> dict[str, int]:
    """Indice de eje en el mismo orden que el informe HID (sin el hat)."""
    keys = [k for k in state.axes if not k.endswith(f":{HAT_USAGE}")]
    keys.sort(key=lambda k: int(k.split(":")[1]))
    return {k: i for i, k in enumerate(keys)}


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("KINHAN Pad Manager")
        self.geometry("1000x660")
        self.minsize(900, 600)
        self.detector = Detector()
        self.root_dir: Path | None = None
        self._order: list[str] = padorder.load()
        self._selected_uid: str | None = None
        self._build()
        self.detector.start()
        self.after(300, self._startup_reset)
        self.after(80, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._close)

    # --- construccion --------------------------------------------------
    def _build(self) -> None:
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Disco:").pack(side="left")
        self.path_var = tk.StringVar(value="(sin buscar)")
        ttk.Entry(top, textvariable=self.path_var, width=62).pack(side="left", padx=6)
        ttk.Button(top, text="Buscar disco", command=self._find_disk).pack(side="left")
        ttk.Button(top, text="Escanear (Fase 0)",
                   command=self._scan_disk).pack(side="left", padx=4)
        ttk.Button(top, text="Reiniciar mandos",
                   command=self._hard_reset).pack(side="left", padx=4)

        body = ttk.Frame(self, padding=(8, 0))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, text="Mandos conectados").pack(anchor="w")
        self.pad_list = tk.Listbox(left, height=12, exportselection=False)
        self.pad_list.pack(fill="both", expand=True, pady=4)
        self.pad_list.bind("<<ListboxSelect>>", self._on_select)
        order_row = ttk.Frame(left)
        order_row.pack(fill="x", pady=(0, 4))
        ttk.Button(order_row, text="Subir",
                   command=lambda: self._move(-1)).pack(side="left")
        ttk.Button(order_row, text="Bajar",
                   command=lambda: self._move(1)).pack(side="left", padx=6)
        ttk.Label(order_row,
                  text="El primero es el jugador 1").pack(side="left", padx=6)

        right = ttk.Frame(body, padding=(10, 0))
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="Prueba de mando").pack(anchor="w")
        self.test_var = tk.StringVar(value="Conecta un mando y pulsa un boton.")
        ttk.Label(right, textvariable=self.test_var, justify="left",
                  wraplength=440, font=("Consolas", 10)).pack(anchor="w", pady=4)
        buttons = ttk.Frame(right)
        buttons.pack(anchor="w", pady=8)
        ttk.Button(buttons, text="Mapear en todos los emuladores",
                   command=self._map_all).pack(side="left")
        ttk.Button(buttons, text="Ver perfil",
                   command=self._preview).pack(side="left", padx=6)
        ttk.Button(buttons, text="Aprender botones",
                   command=self._learn).pack(side="left")
        ttk.Button(buttons, text="Copiar del mando 1",
                   command=self._copy_first).pack(side="left", padx=6)
        ttk.Button(buttons, text="Emuladores",
                   command=self._emulators).pack(side="left")

        ttk.Label(self, text="Registro").pack(anchor="w", padx=8)
        self.log_text = tk.Text(self, height=10, wrap="word")
        self.log_text.pack(fill="both", padx=8, pady=(0, 8))
        self._log("Listo. Busca el disco para escribir el mapeo.")

    # --- utilidades ----------------------------------------------------
    def _log(self, text: str) -> None:
        self.log_text.insert("end", text + "\n")
        self.log_text.see("end")

    # --- reinicio de los mandos ----------------------------------------
    def _startup_reset(self) -> None:
        """Cierra y vuelve a abrir los mandos al entrar en la aplicacion.

        Un programa que se cerro mal o un driver a medias deja el mando
        cogido. Cerrar las asas y abrirlas otra vez lo libera sin tocar
        Windows ni pedir permiso.
        """
        threading.Thread(target=self._reset_worker, name="reset",
                         daemon=True).start()

    def _reset_worker(self) -> None:
        self.detector.stop()
        time.sleep(0.6)
        self.detector.start()
        time.sleep(0.8)
        pads = self._pads()
        if pads:
            text = ("Mandos reiniciados al abrir: "
                    + ", ".join(f"{pad.info.name} ({pad.info.slot})" for pad in pads))
        else:
            text = ("Mandos reiniciados, pero no veo ninguno. Pulsa "
                    "Reiniciar mandos para que Windows los apague y encienda.")
        self.after(0, lambda: self._log(text))

    def _hard_reset(self) -> None:
        if not messagebox.askyesno(
                "Reiniciar mandos",
                "Windows pedira permiso y apagara y encendera los mandos "
                "conectados. ¿Seguir?"):
            return
        self._log("Reiniciando los mandos en Windows...")

        def worker() -> None:
            ok, text = padreset.hard_restart()
            if ok:
                self.detector.stop()
                time.sleep(1.5)
                self.detector.start()
                time.sleep(0.8)
                pads = self._pads()
                text += " Ahora veo " + (", ".join(
                    f"{pad.info.name} ({pad.info.slot})" for pad in pads)
                    or "ningun mando")
            self.after(0, lambda: self._log(text))

        threading.Thread(target=worker, name="reset-hard", daemon=True).start()

    def _pads(self) -> list[PadSnapshot]:
        """Mandos en el orden elegido por el usuario (jugador 1 primero)."""
        snaps = self.detector.snapshot()
        by_uid = {snap.info.uid: snap for snap in snaps}
        infos = padorder.arrange([snap.info for snap in snaps], self._order)
        return [PadSnapshot(info=info, state=by_uid[info.uid].state)
                for info in infos]

    def _selected(self):
        pads = self._pads()
        if self._selected_uid:
            for snap in pads:
                if snap.info.uid == self._selected_uid:
                    return snap
        return pads[0] if pads else None

    def _on_select(self, _event=None) -> None:
        pads = self._pads()
        sel = self.pad_list.curselection()
        if sel and sel[0] < len(pads):
            self._selected_uid = pads[sel[0]].info.uid
        self._refresh_test()

    # --- orden de los mandos -------------------------------------------
    def _move(self, delta: int) -> None:
        pads = self._pads()
        if not pads:
            messagebox.showinfo("Sin mandos", "No hay mandos conectados.")
            return
        sel = self.pad_list.curselection()
        index = sel[0] if sel and sel[0] < len(pads) else 0
        keys = [padorder.key(snap.info) for snap in pads]
        new_order = padorder.move(self._order, keys, index, delta)
        if new_order == self._order:
            return
        self._order = new_order
        self._selected_uid = pads[index].info.uid
        padorder.save(self._order)
        self._log("Nuevo orden: " + ", ".join(
            f"{snap.info.slot}. {snap.info.name}" for snap in self._pads()))
        self._refresh_list()

    # --- acciones ------------------------------------------------------
    def _find_disk(self) -> None:
        folder = filedialog.askdirectory(title="Elige la carpeta Arcade del disco")
        if not folder:
            return
        root = find_arcade_root(Path(folder))
        if root is None:
            self._log(f"No veo RocketLauncher ni Emulators en {folder}")
            return
        self.root_dir = root
        self.path_var.set(str(root))
        adapter = find_installed(root)
        for instance, _folder in adapter:
            self._log(instance.describe())

    def _scan_disk(self) -> None:
        report = scan(self.root_dir)
        if report.arcade is None:
            self._log("No encuentro el disco. Usa Buscar disco.")
            return
        out = write_report(report, Path("emuladores.encontrados.md"))
        self._log(f"Informe escrito en {out.resolve()}")
        for emu in report.emulators:
            state = "si" if emu.exe else ("carpeta" if emu.folder else "no")
            self._log(f"  {emu.name}: {state}")

    def _map_all(self) -> None:
        root = self.root_dir or find_arcade_root()
        if root is None:
            messagebox.showwarning("Sin disco", "Primero busca la carpeta Arcade.")
            return
        self.root_dir = root
        self.path_var.set(str(root))
        pads = [snap.info for snap in self._pads()]
        if not pads:
            messagebox.showinfo("Sin mandos", "No hay mandos conectados.")
            return
        for pad in pads:
            self._log(f"Jugador {pad.slot}: {pad.name} {pad.vid_pid}")
            if pad.kind == "hid" and not get_profile(pad.model_key):
                self._log(f"Aviso: {pad.name} no tiene mapeo aprendido. "
                          "Se usa el reparto estandar por posicion (A derecha, "
                          "B abajo, X arriba, Y izquierda). Si algun boton no "
                          "coincide, pulsa 'Aprender botones'.")
        adapters = [a for a, _f in find_installed(root)]
        if not adapters:
            messagebox.showinfo("Sin adaptador",
                                "No hay adaptador disponible en este disco.")
            return
        targets = "\n".join(
            f"- {a.target_dir() if hasattr(a, 'target_dir') else a.install_dir}"
            for a in adapters)
        if not messagebox.askokcancel(
                "Confirmar escritura",
                f"Se va a escribir el mapeo de {len(pads)} mando(s) en:\n{targets}\n\n"
                "Se guarda una copia de respaldo antes. ¿Continuar?"):
            self._log("Escritura cancelada.")
            return
        bindings = {}
        for pad in pads:
            bindings[pad.uid] = default_bindings(pad, get_profile(pad.model_key))
        for adapter in adapters:
            try:
                results = adapter.write_pads(pads, bindings)
            except Exception as exc:
                self._log(f"Error en {adapter.title}: {exc}")
                continue
            for result in results:
                self._log(f"Escrito: {result.path}")
                if result.backup:
                    self._log(f"   copia de respaldo: {result.backup}")
            for note in getattr(adapter, "skipped", []):
                self._log(f"Sin mapeo: {note}")
            for note in getattr(adapter, "notes", []):
                self._log(f"Aviso: {note}")
            if (getattr(adapter, "skipped", [])
                    and hasattr(adapter, "set_joypad_driver")
                    and adapter.joypad_driver != "dinput"):
                if messagebox.askyesno(
                        "Driver de RetroArch",
                        f"RetroArch usa el driver de mandos '{adapter.joypad_driver}' "
                        "y con ese driver no ve este mando.\n\n"
                        "¿Cambiarlo a 'dinput'? Se guarda copia de retroarch.cfg "
                        "antes de cambiarlo."):
                    try:
                        result = adapter.set_joypad_driver("dinput")
                    except OSError as exc:
                        self._log(f"No se pudo cambiar el driver: {exc}")
                    else:
                        self._log(f"Driver cambiado a dinput. Copia: {result.backup}")
                        for written in adapter.write_pads(pads, bindings):
                            self._log(f"Escrito: {written.path}")
                        for note in adapter.skipped:
                            self._log(f"Sin mapeo: {note}")

    def _preview(self) -> None:
        snap = self._selected()
        if snap is None:
            messagebox.showinfo("Sin mando", "Selecciona un mando en la lista.")
            return
        root = self.root_dir or find_arcade_root()
        adapters = [a for a, _f in find_installed(root)] if root else []
        text = "No hay emulador disponible en el disco."
        if adapters:
            chunks = []
            pads = [p.info for p in self._pads()]
            bindings = {pad.uid: default_bindings(pad, get_profile(pad.model_key))
                        for pad in pads}
            for adapter in adapters:
                driver = getattr(adapter, "joypad_driver", "")
                head = f"===== {adapter.title}  ->  {adapter.target_dir()}"
                if driver:
                    head += f"  (driver {driver})"
                if not adapter.can_map(snap.info):
                    chunks.append(head + f"\n{snap.info.name}: este emulador no lo "
                                         "puede configurar con este driver.")
                    continue
                body = adapter.preview_text(pads, bindings)
                if not body and hasattr(adapter, "profile_for"):
                    body = adapter.profile_for(snap.info,
                                               get_profile(snap.info.model_key))
                chunks.append(head + "\n" + body)
            text = "\n\n".join(chunks)
        window = tk.Toplevel(self)
        window.title("Perfil que se va a escribir")
        window.geometry("620x480")
        box = tk.Text(window, wrap="none", font=("Consolas", 9))
        box.insert("1.0", text)
        box.config(state="disabled")
        box.pack(fill="both", expand=True, padx=8, pady=8)

    def _emulators(self) -> None:
        """Lista de emuladores con su version y el boton de actualizar."""
        from ..rocketlauncher import check as rocket_check
        from ..updater import (UpdateError, apply_update, is_newer,
                               list_backups, load_manifest, rollback)

        root = self.root_dir or find_arcade_root()
        if root is None:
            messagebox.showwarning("Sin disco", "Primero busca la carpeta Arcade.")
            return
        adapters = find_installed(root)
        manifest = load_manifest(Path("data") / "updates.json")
        window = tk.Toplevel(self)
        window.title("Emuladores y versiones")
        window.geometry("760x420")
        box = tk.Listbox(window, exportselection=False)
        box.pack(fill="both", expand=True, padx=8, pady=8)
        rows = []
        for adapter, folder in adapters:
            installed = adapter.version or "sin datos"
            entry = manifest.get(adapter.title) or manifest.get(adapter.slug)
            available = entry.version if entry else ""
            mark = "  <- nueva" if entry and is_newer(available, installed) else ""
            systems = len(rocket_check(root, folder).systems)
            box.insert("end", f"{adapter.title}   instalada {installed}"
                                f"   nueva {available or '-'}"
                                f"   sistemas RL {systems}{mark}")
            rows.append((adapter, folder, entry))

        def do_rollback() -> None:
            chosen = box.curselection()
            if not chosen:
                messagebox.showinfo("Sin seleccion", "Elige un emulador.")
                return
            adapter, folder, _entry = rows[chosen[0]]
            copies = list_backups(folder)
            if not copies:
                messagebox.showinfo(
                    "Sin copias",
                    f"No hay copias de {adapter.title} hechas por el programa.")
                return
            picker = tk.Toplevel(window)
            picker.title(f"Copias de {adapter.title}")
            picker.geometry("520x300")
            listing = tk.Listbox(picker, exportselection=False)
            listing.pack(fill="both", expand=True, padx=8, pady=8)
            for copy in copies:
                listing.insert("end", f"{copy.parent.name}   {copy.name}")
            listing.selection_set(0)

            def restore() -> None:
                index = listing.curselection()
                if not index:
                    return
                copy = copies[index[0]]
                if not messagebox.askokcancel(
                        "Restaurar copia",
                        f"Se va a reponer {adapter.title} con la copia del "
                        f"{copy.parent.name}.\n\n"
                        "Los archivos que no estaban en la copia se borran.\n\n"
                        "¿Continuar?"):
                    return
                try:
                    rollback(folder, copy)
                except UpdateError as exc:
                    messagebox.showerror("Sin cambios", str(exc))
                    return
                self._log(f"Restaurada la copia de {adapter.title}: {copy}")
                messagebox.showinfo("Listo", f"{adapter.title} vuelve a la "
                                              "version de la copia.")
                picker.destroy()
                window.destroy()

            ttk.Button(picker, text="Restaurar esta copia",
                       command=restore).pack(side="left", padx=8, pady=(0, 8))
            ttk.Button(picker, text="Cancelar",
                       command=picker.destroy).pack(side="left")

        def do_update() -> None:
            chosen = box.curselection()
            if not chosen:
                messagebox.showinfo("Sin seleccion", "Elige un emulador.")
                return
            adapter, folder, entry = rows[chosen[0]]
            if entry is None:
                messagebox.showinfo(
                    "Sin datos",
                    f"El manifiesto data/updates.json no tiene una version "
                    f"para {adapter.title}.")
                return
            compat = rocket_check(root, folder, entry.version)
            detail = "\n".join(f"- {u.system}" for u in compat.systems[:5])
            if len(compat.systems) > 5:
                detail += f"\n... y {len(compat.systems) - 5} mas"
            if compat.errors:
                messagebox.showerror("No se actualiza", "\n".join(compat.errors))
                return
            warning = ""
            if compat.warnings:
                warning = "\n\nAvisos:\n" + "\n".join(compat.warnings[:3])
            if not messagebox.askokcancel(
                    "Actualizar",
                    f"Se va a actualizar {adapter.title} de "
                    f"{adapter.version or 'sin datos'} a {entry.version}.\n\n"
                    f"Sistemas de Rocket Launcher: {len(compat.systems)}\n{detail}"
                    f"{warning}\n\nAntes se guarda una copia de la carpeta. "
                    "Si falla, se repone sola.\n\n¿Continuar?"):
                return
            status.config(text=f"Descargando e instalando {adapter.title}... "
                               "puede tardar un poco.")
            window.config(cursor="watch")
            window.update_idletasks()
            try:
                result = apply_update(folder, adapter.exe_name, entry,
                                      installed_version=adapter.version)
            except UpdateError as exc:
                status.config(text="")
                window.config(cursor="")
                self._log(f"No se actualizo {adapter.title}: {exc}")
                messagebox.showerror("Sin cambios", str(exc))
                return
            window.config(cursor="")
            status.config(text="")
            self._log(f"Actualizado {adapter.title}: {result.copied} archivo(s). "
                      f"Copia: {result.backup}")
            messagebox.showinfo(
                "Listo", f"{adapter.title} actualizado.\n\n"
                "Abre un juego de prueba. Si falla, repon la copia:\n"
                f"{result.backup}")
            window.destroy()
            if not compat.errors and messagebox.askyesno(
                    "Mapear mandos",
                    "La version nueva puede haber perdido el mapeo.\n\n"
                    "¿Volver a mapear los mandos ahora?"):
                self._map_all()

        status = ttk.Label(window, text="")
        status.pack(anchor="w", padx=8)
        row = ttk.Frame(window)
        row.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(row, text="Actualizar el seleccionado",
                   command=do_update).pack(side="left")
        ttk.Button(row, text="Volver atras (restaurar copia)",
                   command=do_rollback).pack(side="left", padx=6)
        ttk.Button(row, text="Cerrar", command=window.destroy).pack(side="left")
        if not manifest:
            ttk.Label(row, text="Falta data/updates.json").pack(side="left", padx=8)

    def _copy_first(self) -> None:
        pads = self._pads()
        selected = self._selected()
        if not pads or selected is None:
            messagebox.showinfo("Sin mando", "Selecciona un mando en la lista.")
            return
        source = pads[0].info
        if source.model_key == selected.info.model_key:
            messagebox.showinfo("Mismo mando", "Es el mismo modelo de mando.")
            return
        profile = get_profile(source.model_key)
        if not profile:
            messagebox.showinfo("Sin datos",
                                "El mando 1 no tiene mapeo aprendido todavia.")
            return
        put_profile(selected.info.model_key, profile)
        self._log(f"Mapeo copiado de {source.name} a {selected.info.name}")

    def _learn(self) -> None:
        snap = self._selected()
        if snap is None:
            messagebox.showinfo("Sin mando", "Selecciona un mando en la lista.")
            return
        if snap.info.kind == "xinput":
            messagebox.showinfo("Mando Xbox",
                                "Los mandos Xbox se mapean solos. No hace falta.")
            return
        Wizard(self, self.detector, snap.info, self._log)

    # --- refresco ------------------------------------------------------
    def _tick(self) -> None:
        self._refresh_list()
        self._refresh_test()
        self.after(80, self._tick)

    def _refresh_list(self) -> None:
        pads = self._pads()
        current = [f"{snap.info.slot}. {snap.info.name}  {snap.info.vid_pid}"
                   for snap in pads]
        existing = list(self.pad_list.get(0, "end"))
        if current == existing:
            return
        self.pad_list.delete(0, "end")
        for label in current:
            self.pad_list.insert("end", label)
        chosen = 0
        for index, snap in enumerate(pads):
            if snap.info.uid == self._selected_uid:
                chosen = index
                break
        if current:
            self.pad_list.selection_set(chosen)
            self._selected_uid = pads[chosen].info.uid

    def _refresh_test(self) -> None:
        pads = self._pads()
        if not pads:
            self.test_var.set("Sin mandos conectados.")
            return
        snap = self._selected() or pads[0]

        state = snap.state
        pressed = sorted(state.buttons)
        names = [f"boton {i + 1}" for i in pressed]
        lines = ["Botones pulsados: " + (", ".join(names) if names else "ninguno")]
        active_axes = {k: v for k, v in state.axes.items() if abs(v) > 6000}
        if active_axes:
            lines.append("Ejes: " + ", ".join(
                f"{k}={v}" for k, v in sorted(active_axes.items())))
        if state.hats:
            lines.append("D-pad: " + ", ".join(
                f"{k}={v}" for k, v in sorted(state.hats.items())))
        lines.append(f"Mando: {snap.info.name} | jugador {snap.info.slot} "
                     f"| driver {snap.info.driver}")
        self.test_var.set("\n".join(lines))

    def _close(self) -> None:
        self.detector.stop()
        self.destroy()


class Wizard(tk.Toplevel):
    """Pide pulsar todos los botones y guarda el mapeo aprendido.

    No espera a que el mando este quieto: compara con el estado del
    principio de cada paso, asi un gatillo en reposo no bloquea nada.
    """

    STEP_SECONDS = 10.0

    def __init__(self, app: App, detector: Detector, info: PadInfo, log) -> None:
        super().__init__(app)
        self.title("Aprender mando")
        self.geometry("500x290")
        self.detector = detector
        self.info = info
        self.log = log
        self.step = 0
        self.bindings: dict[str, Binding] = {}
        self.rest = None
        self.deadline = 0.0
        self.label = ttk.Label(self, text="", font=("Segoe UI", 13), wraplength=460)
        self.label.pack(pady=(18, 6), padx=12)
        self.hint = ttk.Label(self, text="Preparando el mando...", wraplength=460)
        self.hint.pack()
        row = ttk.Frame(self)
        row.pack(side="bottom", pady=12)
        ttk.Button(row, text="Saltar este", command=self._skip).pack(side="left")
        ttk.Button(row, text="Cancelar", command=self.destroy).pack(side="left", padx=8)
        self._show_step()
        self.after(300, self._start_step)

    def _show_step(self) -> None:
        name = WIZARD_ORDER[self.step]
        self.label.config(
            text=f"Paso {self.step + 1} de {len(WIZARD_ORDER)}: "
                 f"pulsa {WIZARD_LABEL.get(name, RETROPAD_LABEL[name])}")

    def _snap(self):
        snap = self.detector.pad(self.info.uid)
        return snap.state if snap else None

    def _start_step(self) -> None:
        if not self.winfo_exists():
            return
        state = self._snap()
        if state is None:
            self.hint.config(text="El mando no responde. Esperando...")
            self.after(500, self._start_step)
            return
        self.rest = state
        self.deadline = time.monotonic() + self.STEP_SECONDS
        self.hint.config(text="Pulsa ahora.")
        self.after(50, self._poll)

    def _poll(self) -> None:
        if not self.winfo_exists() or self.rest is None:
            return
        state = self._snap()
        if state is None:
            self.hint.config(text="El mando se desconecto.")
            return
        new_buttons = set(state.buttons) - set(self.rest.buttons)
        if new_buttons:
            self._capture(Binding("btn", sorted(new_buttons)[0]))
            return
        name = WIZARD_ORDER[self.step]
        if state.hats != self.rest.hats and name in ("up", "down", "left", "right"):
            self._capture(Binding("hat"), fill_dpad=True)
            return
        moved = {}
        for key, value in state.axes.items():
            if key.endswith(f":{HAT_USAGE}"):
                continue
            delta = value - self.rest.axes.get(key, 0)
            if abs(delta) > AXIS_THRESHOLD:
                moved[key] = delta
        if moved:
            key = max(moved, key=lambda k: abs(moved[k]))
            index = axis_order(self.rest).get(key, 0)
            self._capture(Binding("axis", index, 1 if moved[key] > 0 else -1))
            return
        if time.monotonic() > self.deadline:
            self.rest = state
            self.deadline = time.monotonic() + self.STEP_SECONDS
            self.hint.config(text="No se detecto nada. Pulsa el boton otra vez.")
        self.after(50, self._poll)

    def _capture(self, binding: Binding, fill_dpad: bool = False) -> None:
        if fill_dpad:
            for direction in ("up", "down", "left", "right"):
                self.bindings[direction] = binding
        else:
            self.bindings[WIZARD_ORDER[self.step]] = binding
        self.hint.config(text=f"Anotado: {binding.label()}")
        self._advance()

    def _skip(self) -> None:
        self.hint.config(text="Paso saltado.")
        self._advance()

    def _advance(self) -> None:
        self.step += 1
        self.rest = None
        if self.step >= len(WIZARD_ORDER):
            self._finish()
            return
        self._show_step()
        self.after(400, self._start_step)

    def _finish(self) -> None:
        if not self.bindings:
            messagebox.showinfo(
                "Sin datos",
                "No se aprendio ningun boton. Prueba otra vez.",
                parent=self)
            self.destroy()
            return
        put_profile(self.info.model_key, dict(self.bindings))
        self.log(f"Mapeo aprendido para {self.info.name}: "
                 + ", ".join(f"{k}={v.label()}" for k, v in self.bindings.items()))
        messagebox.showinfo(
            "Listo",
            "Mapeo guardado. Ahora pulsa 'Ver perfil' y 'Mapear en todos los emuladores'.",
            parent=self)
        self.destroy()


def run() -> None:
    App().mainloop()
