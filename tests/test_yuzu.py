"""Pruebas del adaptador de yuzu."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinhan import sdl
from kinhan.emulators.yuzu import YuzuAdapter, axis_token, button_value
from kinhan.pads.model import PadInfo

PAD1 = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad", slot=1,
               vendor_id=0x057E, product_id=0x2009, buttons=16, axes=6)
PAD2 = PadInfo(uid="hid:2", kind="hid", name="Wireless Gamepad", slot=2,
               vendor_id=0x057E, product_id=0x2009, buttons=16, axes=6)

GUID = "030000007e0500000920000000006800"
SWITCH = sdl.SdlPad(
    index=0, name="Nintendo Switch Pro Controller", vendor=0x057E, product=0x2009,
    guid=GUID,
    mapping={"a": "b0", "b": "b1", "x": "b2", "y": "b3",
             "leftshoulder": "b4", "rightshoulder": "b5",
             "lefttrigger": "a4", "righttrigger": "a5",
             "back": "b8", "start": "b9", "guide": "b15",
             "leftstick": "b10", "rightstick": "b12",
             "dpup": "b11", "dpdown": "b13", "dpleft": "b14", "dpright": "b12",
             "leftx": "a0", "lefty": "a1", "rightx": "a2", "righty": "a3"})

INI = """\
[Controls]
player_0_type\\default=true
player_0_type=0
player_0_button_a\\default=false
player_0_button_a="engine:sdl,port:0,guid:030000005e040000130b000009057801,button:1"
player_0_button_b="engine:sdl,port:0,guid:030000005e040000130b000009057801,button:0"
player_0_lstick="axis_x:0,engine:sdl,invert_x:+,port:0,guid:030000005e040000130b000009057801,axis_y:1,offset_x:-0.000000,offset_y:0.000000,invert_y:+,deadzone:0.150000"
[Data%20Storage]
reloc = 0
"""


class YuzuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "yuzu"
        self.cfg = self.install / "user" / "config" / "qt-config.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(INI, encoding="utf-8")
        self.patch = mock.patch("kinhan.sdl.find_pad", return_value=SWITCH)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_boton_y_eje_a_texto_yuzu(self):
        self.assertEqual(button_value("b3", GUID),
                         f"engine:sdl,port:0,guid:{GUID},button:3")
        self.assertEqual(
            button_value("a4", GUID),
            f"engine:sdl,port:0,guid:{GUID},axis:4,threshold:0.500000,invert:+")
        self.assertEqual(button_value("h0.1", GUID),
                         f"engine:sdl,port:0,guid:{GUID},hat:0,direction:up")
        self.assertEqual(axis_token("-a2"), (2, "-"))
        self.assertIsNone(axis_token("b2"))

    def test_escribe_todos_los_botones_del_mando(self):
        adapter = YuzuAdapter(self.install)
        adapter.write_pads([PAD1], {})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn(f'player_0_button_a="engine:sdl,port:0,guid:{GUID},button:0"', text)
        self.assertIn(f'player_0_button_b="engine:sdl,port:0,guid:{GUID},button:1"', text)
        self.assertIn('player_0_button_zl="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_zr="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_lstick="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_rstick="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_dup="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_ddown="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_plus="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_minus="engine:sdl,port:0,', text)
        self.assertIn('player_0_button_home="engine:sdl,port:0,', text)
        self.assertIn(f"axis_x:0,engine:sdl,invert_x:+,port:0,guid:{GUID}", text)
        # El resto del archivo no se toca.
        self.assertIn("[Data%20Storage]", text)
        self.assertIn("player_0_type=0", text)

    def test_mando_dos_va_al_jugador_dos(self):
        adapter = YuzuAdapter(self.install)
        adapter.write_pads([PAD1, PAD2], {})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn('player_1_button_a="engine:sdl,', text)
        self.assertIn('player_1_lstick="axis_x:0,', text)
        # El jugador 1 sigue con sus valores.
        self.assertIn('player_0_button_a="engine:sdl,', text)

    def test_copia_de_respaldo(self):
        adapter = YuzuAdapter(self.install)
        result = adapter.write_pads([PAD1], {})[0]
        self.assertIsNotNone(result.backup)
        self.assertEqual(result.backup.read_text(encoding="utf-8"), INI)

    def test_sin_cambios_no_reescribe(self):
        adapter = YuzuAdapter(self.install)
        adapter.write_pads([PAD1], {})
        self.assertEqual(adapter.write_pads([PAD1], {}), [])


if __name__ == "__main__":
    unittest.main()
