"""Pruebas del orden de los mandos (jugador 1, jugador 2...)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan import padorder
from kinhan.pads.model import PadInfo

A = PadInfo(uid="hid:a", kind="hid", name="Wireless Gamepad", slot=1,
            buttons=16, driver="dinput", model_key="hid:057e:2009")
B = PadInfo(uid="hid:b", kind="hid", name="Wireless Controller", slot=2,
            buttons=14, driver="dinput", model_key="hid:054c:05c4")


class OrderTests(unittest.TestCase):
    def test_el_orden_guardado_manda(self):
        pads = padorder.arrange([A, B], [B.model_key, A.model_key])
        self.assertEqual([p.uid for p in pads], ["hid:b", "hid:a"])
        self.assertEqual([p.slot for p in pads], [1, 2])

    def test_mando_desconocido_va_detras(self):
        pads = padorder.arrange([A, B], [B.model_key])
        self.assertEqual([p.uid for p in pads], ["hid:b", "hid:a"])
        self.assertEqual([p.slot for p in pads], [1, 2])

    def test_sin_orden_guardado_no_cambia_nada(self):
        pads = padorder.arrange([A, B], [])
        self.assertEqual([p.uid for p in pads], ["hid:a", "hid:b"])

    def test_mover_arriba_y_abajo(self):
        keys = ["k1", "k2", "k3"]
        self.assertEqual(padorder.move(keys, keys, 1, -1), ["k2", "k1", "k3"])
        self.assertEqual(padorder.move(keys, keys, 0, 1), ["k2", "k1", "k3"])
        # Fuera de la lista: no cambia
        self.assertEqual(padorder.move(keys, keys, 0, -1), keys)
        self.assertEqual(padorder.move(keys, keys, 2, 1), keys)

    def test_mover_conserva_los_mandos_desconectados(self):
        order = ["k3", "k1", "k2"]
        keys = ["k1", "k2"]
        self.assertEqual(padorder.move(order, keys, 0, 1), ["k2", "k1", "k3"])

    def test_guardar_y_leer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "pad_order.json"
            padorder.save([B.model_key, A.model_key], path)
            self.assertEqual(padorder.load(path),
                             [B.model_key, A.model_key])


if __name__ == "__main__":
    unittest.main()
