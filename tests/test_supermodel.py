"""Pruebas del adaptador de Supermodel (sin tocar el disco real)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.supermodel import SupermodelAdapter
from kinhan.mapping import pad_bindings
from kinhan.pads.model import Binding, PadInfo

FAKE_INI = """\
[ daytona2 ]
InputJoy1XSaturation = 155

[ Global ]

; Common
InputStart1 = "KEY_1"
InputCoin1 = "KEY_3"
InputJoyUp = "JOY1_YAXIS_NEG,JOY1_POV1_UP"
InputPunch = "JOY1_BUTTON3"

; Racing
InputSteering = "JOY1_XAXIS"
"""


def make_pad(kind="hid", name="Wireless Gamepad") -> PadInfo:
    return PadInfo(uid=f"{kind}:1", kind=kind, name=name, vendor_id=0x057E,
                   product_id=0x2009, slot=1, buttons=16, axes=5, has_hat=True,
                   driver="dinput", model_key=f"{kind}:057e:2009")


LEARNED = {
    "a": Binding("btn", 1), "b": Binding("btn", 0),
    "x": Binding("btn", 3), "y": Binding("btn", 2),
    "start": Binding("btn", 9), "select": Binding("btn", 8),
    "up": Binding("hat"), "down": Binding("hat"),
    "left": Binding("hat"), "right": Binding("hat"),
}


class SupermodelAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Sega Model 3"
        (self.install / "Config").mkdir(parents=True)
        self.ini = self.install / "Config" / "Supermodel.ini"
        self.ini.write_text(FAKE_INI, encoding="utf-8")
        self.pad = make_pad()
        self.bindings = {self.pad.uid: pad_bindings(self.pad, LEARNED)}

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_face_buttons(self):
        adapter = SupermodelAdapter(self.install)
        text = adapter.build_lines([self.pad], self.bindings,
                                   self.ini.read_text(encoding="utf-8").splitlines())
        joined = "\n".join(text)
        # Botones por posicion: derecha, abajo, arriba, izquierda.
        self.assertIn('InputGuard = "JOY1_BUTTON2"', joined)
        self.assertIn('InputEscape = "JOY1_BUTTON1"', joined)
        self.assertIn('InputPunch = "JOY1_BUTTON4"', joined)
        self.assertIn('InputKick = "JOY1_BUTTON3"', joined)

    def test_writes_driving_controls(self):
        adapter = SupermodelAdapter(self.install)
        joined = "\n".join(adapter.build_lines(
            [self.pad], self.bindings, self.ini.read_text(encoding="utf-8").splitlines()))
        # Pedal, freno, freno de mano y vista en los cuatro botones.
        self.assertIn('InputAccelerator = "JOY1_BUTTON2"', joined)
        self.assertIn('InputBrake = "JOY1_BUTTON1"', joined)
        self.assertIn('InputHandBrake = "JOY1_BUTTON4"', joined)
        self.assertIn('InputViewChange = "JOY1_BUTTON3"', joined)
        # Cambio en los gatillos.
        self.assertIn('InputGearShiftUp = "JOY1_BUTTON6"', joined)
        self.assertIn('InputGearShiftDown = "JOY1_BUTTON5"', joined)
        # Volante: stick y cruceta.
        self.assertIn('InputSteeringLeft = "JOY1_XAXIS_NEG,JOY1_POV1_LEFT"', joined)
        self.assertIn('InputSteeringRight = "JOY1_XAXIS_POS,JOY1_POV1_RIGHT"', joined)

    def test_keeps_keyboard_and_dpad(self):
        adapter = SupermodelAdapter(self.install)
        joined = "\n".join(adapter.build_lines(
            [self.pad], self.bindings, self.ini.read_text(encoding="utf-8").splitlines()))
        self.assertIn('InputStart1 = "KEY_1,JOY1_BUTTON10"', joined)
        self.assertIn('InputCoin1 = "KEY_3,JOY1_BUTTON9"', joined)
        self.assertIn('InputJoyUp = "JOY1_YAXIS_NEG,JOY1_POV1_UP"', joined)
        self.assertIn('InputJoyLeft = "JOY1_XAXIS_NEG,JOY1_POV1_LEFT"', joined)

    def test_leaves_other_lines_and_sections(self):
        adapter = SupermodelAdapter(self.install)
        joined = "\n".join(adapter.build_lines(
            [self.pad], self.bindings, self.ini.read_text(encoding="utf-8").splitlines()))
        self.assertIn("InputJoy1XSaturation = 155", joined)
        self.assertIn('InputSteering = "JOY1_XAXIS"', joined)
        self.assertIn("; Racing", joined)
        self.assertLess(joined.index("[ daytona2 ]"), joined.index("[ Global ]"))

    def test_write_makes_backup(self):
        adapter = SupermodelAdapter(self.install)
        results = adapter.write_pads([self.pad], self.bindings)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].backup.is_file())
        self.assertIn("JOY1_BUTTON2", results[0].path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
