"""Detector de mandos: une XInput e HID y avisa de entradas y salidas."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from .hidwin import HidSource
from .model import PadInfo, PadState
from .xinput import XInputSource

RESCAN_SECONDS = 1.0
POLL_SECONDS = 0.016


@dataclass(frozen=True)
class PadSnapshot:
    info: PadInfo
    state: PadState


class Detector:
    """Hilo que lee los mandos y mantiene una foto del estado actual."""

    def __init__(self, on_change=None) -> None:
        self._xinput = XInputSource()
        self._hid = HidSource()
        self._on_change = on_change
        self._pads: dict[str, PadSnapshot] = {}
        self._lock = threading.Lock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._next_scan = 0.0
        self._last_hid_note = ""
        self.events: list[str] = []

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="detector")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)
        self._hid.close()

    def snapshot(self) -> list[PadSnapshot]:
        with self._lock:
            return list(self._pads.values())

    def pad(self, uid: str) -> PadSnapshot | None:
        with self._lock:
            return self._pads.get(uid)

    def rescan(self) -> None:
        xinput_pads = self._xinput.scan()
        hid_pads = self._hid.scan()
        # Windows muestra el mismo mando por XInput y por HID.
        # Se usa la entrada HID: tiene el nombre real y los indices que ve RetroArch.
        hid_models = {(p.vendor_id, p.product_id) for p in hid_pads}
        infos = [p for p in xinput_pads
                 if (p.vendor_id, p.product_id) not in hid_models] + hid_pads
        with self._lock:
            known = set(self._pads)
            current = {info.uid for info in infos}
            for uid in sorted(known - current):
                self._pads.pop(uid, None)
                self._note(f"Mando desconectado: {uid}")
            for info in infos:
                old = self._pads.get(info.uid)
                state = old.state if old else PadState()
                if old is None:
                    self._note(f"Mando conectado: {info.summary()}")
                self._pads[info.uid] = PadSnapshot(info=info, state=state)
        for error in self._hid.errors:
            text = f"HID: {error}"
            if text != self._last_hid_note:
                self._last_hid_note = text
                self._note(text)

    def _note(self, text: str) -> None:
        self.events.append(text)
        if self._on_change:
            try:
                self._on_change(text)
            except Exception:
                pass

    def _loop(self) -> None:
        while self._running:
            now = time.monotonic()
            if now >= self._next_scan:
                self._next_scan = now + RESCAN_SECONDS
                try:
                    self.rescan()
                except Exception as exc:  # un fallo de lectura no debe parar el detector
                    self._note(f"Error al buscar mandos: {exc}")
            with self._lock:
                current = list(self._pads.values())
            for snap in current:
                if snap.info.kind == "xinput":
                    state = self._xinput.state(snap.info)
                else:
                    state = self._hid.state(snap.info)
                if state is None:
                    continue
                with self._lock:
                    if snap.info.uid in self._pads:
                        self._pads[snap.info.uid] = PadSnapshot(info=snap.info, state=state)
            time.sleep(POLL_SECONDS)
