"""Pruebas del adaptador de PPSSPP."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.ppsspp import PPSSPPAdapter
from kinhan.mapping import pad_bindings
from kinhan.pads.model import Binding, PadInfo

PAD = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
              vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
              axes=5, has_hat=True, driver="dinput", model_key="hid:prueba")

LEARNED = {
    "a": Binding("btn", 1), "b": Binding("btn", 0),
    "x": Binding("btn", 3), "y": Binding("btn", 2),
    "start": Binding("btn", 9), "select": Binding("btn", 8),
    "l": Binding("btn", 4), "r": Binding("btn", 5),
}

XBOX = PadInfo(uid="xinput:0", kind="xinput", name="Mando Xbox", slot=1,
               buttons=15, axes=6, driver="xinput", model_key="xinput:prueba")


class PPSSPPTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "PPSSPP"
        self.cfg = self.install / "memstick" / "PSP" / "SYSTEM" / "controls.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(
            "\ufeff[ControlMapping]\n"
            "Up = 1-19,20-19\n"
            "Circle = 1-52,20-97,10-190\n"
            "Cross = 1-54,20-96\n"
            "An.Up = 1-37,20-4002,10-4003\n"
            "RapidFire = 1-59\n",
            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_boton_generico_se_anade_sin_borrar_teclado(self):
        adapter = PPSSPPAdapter(self.install)
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        # El teclado se queda. El mando generico es 10 y el boton B es 188+0.
        self.assertIn("Cross = 1-54,20-96,10-188", text)
        self.assertIn("Circle = 1-52,20-97,10-189", text)  # a -> boton 1
        self.assertIn("Up = 1-19,20-19,10-19", text)
        self.assertIn("Square = 10-190", text)          # y -> boton 2
        self.assertIn("Triangle = 10-191", text)        # x -> boton 3
        self.assertIn("Start = 10-197", text)
        self.assertIn("RapidFire = 1-59", text)         # linea no tocada
        # Palanca del PSP: arriba 4003, abajo 4002, izquierda 4001, derecha 4000.
        self.assertIn("An.Up = 1-37,20-4002,10-4003", text)
        self.assertIn("An.Down = 10-4002", text)
        self.assertIn("An.Left = 10-4001", text)
        self.assertIn("An.Right = 10-4000", text)

    def test_palanca_no_se_escribe_sin_ejes(self):
        sin_ejes = PadInfo(uid="hid:3", kind="hid", name="Pad Simple", slot=1,
                           buttons=10, axes=0, driver="dinput")
        adapter = PPSSPPAdapter(self.install)
        adapter.write_pads([sin_ejes], {sin_ejes.uid: pad_bindings(sin_ejes)})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertNotIn("An.Down", text)
        self.assertNotIn("An.Right", text)

    def test_xinput_usa_dispositivo_20(self):
        adapter = PPSSPPAdapter(self.install)
        result = adapter.write_pads([XBOX], {XBOX.uid: pad_bindings(XBOX)})[0]
        text = result.path.read_text(encoding="utf-8")
        self.assertIn("Circle = 1-52,10-190,20-97", text)
        self.assertIn("Start = 20-108", text)

    def test_no_duplica_si_ya_esta(self):
        adapter = PPSSPPAdapter(self.install)
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        up = [l for l in text.splitlines() if l.startswith("Up =")][0]
        self.assertEqual(up, "Up = 1-19,20-19,10-19")

    def test_copia_de_respaldo(self):
        adapter = PPSSPPAdapter(self.install)
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        self.assertIsNotNone(result.backup)
        self.assertIn("Up = 1-19,20-19\n",
                      result.backup.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
