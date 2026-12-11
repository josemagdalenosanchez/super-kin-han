"""Pruebas del adaptador de RPCS3 (Default.yml)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.rpcs3 import RPCS3Adapter
from kinhan.sdl3 import Sdl3Pad
from kinhan.pads.model import PadInfo

SWITCH = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
                 vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
                 axes=5, has_hat=True, driver="dinput", model_key="switch")

YML = """\
Player 1 Input:
  Handler: SDL
  Device: Nintendo Switch Pro Controller 1
  Config:
    Left Stick Left: LS X-
    Left Stick Down: LS Y-
    Left Stick Right: LS X+
    Left Stick Up: LS Y+
    Right Stick Left: RS X-
    Right Stick Down: RS Y-
    Right Stick Right: RS X+
    Right Stick Up: RS Y+
    Start: Start
    Select: Back
    PS Button: "Back&Start,Guide"
    Square: West
    Cross: South
    Circle: East
    Triangle: North
    Left: Left
    Down: Down
    Right: Right
    Up: Up
    R1: RB
    R2: RT
    R3: RS
    L1: LB
    L2: LT
    L3: LS
    Motion Sensor X:
      Axis: ""
      Mirrored: false
    Left Stick Deadzone: 8000
  Buddy Device: ""
Player 2 Input:
  Handler: SDL
  Device: PS4 Controller 1
  Config:
    Start: Start
    Left Stick Deadzone: 8000
  Buddy Device: "Null"
Player 3 Input:
  Handler: "Null"
  Device: "Null"
  Config:
    Start: ""
  Buddy Device: "Null"
"""

PADS3 = [Sdl3Pad(index=0, name="Nintendo Switch Pro Controller", vendor=0x057E,
                 product=0x2009, serial="e4-17-d8-dc-d7-25"),
         Sdl3Pad(index=2, name="Nintendo Switch Pro Controller", vendor=0x057E,
                 product=0x2009, serial="dc-68-eb-3b-04-a2")]


class RPCS3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Sony PlayStation 3"
        self.cfg = (self.install / "config" / "input_configs" / "global"
                    / "Default.yml")
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(YML, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def second(self) -> PadInfo:
        return PadInfo(uid="hid:2", kind="hid", name="Wireless Gamepad",
                       vendor_id=0x057E, product_id=0x2009, slot=2,
                       buttons=16, axes=5, has_hat=True, driver="dinput",
                       model_key="switch")

    def test_jugador_dos_usa_el_segundo_mando(self):
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        result = adapter.write_pads([SWITCH, self.second()], {})[0]
        text = result.path.read_text(encoding="utf-8")
        # Player 2 apuntaba a un mando PS4 que no existe.
        self.assertNotIn("PS4 Controller 1", text)
        self.assertIn("  Device: Nintendo Switch Pro Controller 2", text)
        bloque = text.split("Player 2 Input:")[1].split("Player 3 Input:")[0]
        self.assertIn("  Handler: SDL", bloque)
        self.assertIn("    Cross: South", bloque)
        self.assertIn("    Triangle: North", bloque)
        self.assertIn("    Square: West", bloque)

    def test_conserva_zonas_muertas_y_motion(self):
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        adapter.write_pads([SWITCH], {})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("    Left Stick Deadzone: 8000", text)
        self.assertIn("    Motion Sensor X:", text)
        self.assertIn("  Buddy Device: \"\"", text)

    def test_jugador_1_queda_igual(self):
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        adapter.write_pads([SWITCH], {})
        self.assertEqual(self.cfg.read_text(encoding="utf-8").splitlines(
        )[0], "Player 1 Input:")
        self.assertIn("  Device: Nintendo Switch Pro Controller 1",
                      self.cfg.read_text(encoding="utf-8"))

    def test_rellena_un_jugador_vacio(self):
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        adapter.write_pads([SWITCH, self.second()], {})
        texto = self.cfg.read_text(encoding="utf-8")
        tercero = texto.split("Player 3 Input:")[1]
        self.assertIn('  Handler: "Null"', tercero)

    def test_nombra_bien_sin_sdl(self):
        """Sin SDL3 se usa el nombre que SDL da al modelo, no el de Windows."""
        adapter = RPCS3Adapter(self.install, sdl_pads=[])
        adapter.write_pads([SWITCH, self.second()], {})
        texto = self.cfg.read_text(encoding="utf-8")
        self.assertIn("  Device: Nintendo Switch Pro Controller 1", texto)
        self.assertIn("  Device: Nintendo Switch Pro Controller 2", texto)
        self.assertNotIn("Wireless Gamepad", texto)

    def test_nombra_bien_si_sdl_solo_ve_un_mando(self):
        """SDL3 a veces ve un mando y DirectInput los dos."""
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3[:1])
        adapter.write_pads([SWITCH, self.second()], {})
        texto = self.cfg.read_text(encoding="utf-8")
        self.assertIn("  Device: Nintendo Switch Pro Controller 2", texto)
        self.assertNotIn("Wireless Gamepad 2", texto)

    def test_crea_el_bloque_si_el_archivo_no_lo_tiene(self):
        self.cfg.write_text(
            "Player 1 Input:\n  Handler: \"Null\"\n  Device: \"Null\"\n"
            "  Config:\n    Start: \"\"\n  Buddy Device: \"\"\n",
            encoding="utf-8")
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        adapter.write_pads([SWITCH, self.second()], {})
        texto = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Player 2 Input:", texto)
        self.assertIn("  Device: Nintendo Switch Pro Controller 2", texto)

    def test_no_escribe_si_rpcs3_esta_abierto(self):
        from unittest.mock import patch

        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        with patch("kinhan.emulators.base.process_running", return_value=True):
            self.assertEqual(adapter.write_pads([SWITCH], {}), [])
        self.assertIn("abierto", adapter.skipped[0])
        self.assertIn("PS4 Controller 1", self.cfg.read_text(encoding="utf-8"))

    def test_copia_de_respaldo(self):
        adapter = RPCS3Adapter(self.install, sdl_pads=PADS3)
        result = adapter.write_pads([SWITCH, self.second()], {})[0]
        self.assertIsNotNone(result.backup)
        self.assertIn("PS4 Controller 1", result.backup.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
