"""Pruebas del adaptador de Flycast (sin tocar el disco real)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinhan import sdl
from kinhan.emulators.flycast import FlycastAdapter
from kinhan.pads.model import PadInfo

# Lo que responde SDL para un mando tipo Switch.
MAPPING = ("030000007e0500000920000000006800,*,a:b0,b:b1,back:b4,"
           "dpdown:b12,dpleft:b13,dpright:b14,dpup:b11,guide:b5,"
           "leftshoulder:b9,leftstick:b7,lefttrigger:a4,leftx:a0,lefty:a1,"
           "rightshoulder:b10,rightstick:b8,righttrigger:a5,rightx:a2,"
           "righty:a3,start:b6,x:b2,y:b3,misc1:b15,")


def make_pad() -> PadInfo:
    return PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
                   vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
                   axes=5, has_hat=True, driver="dinput",
                   model_key="hid:057e:2009:wireless gamepad")


def make_sdl_pad() -> sdl.SdlPad:
    return sdl.SdlPad(index=0, name="Nintendo Switch Pro Controller",
                      vendor=0x057E, product=0x2009,
                      mapping=sdl._parse_mapping(MAPPING))


class FlycastAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Flycast"
        (self.install / "mappings").mkdir(parents=True)
        self.adapter = FlycastAdapter(self.install)
        self.pad = make_pad()
        self.mapped = make_sdl_pad()

    def tearDown(self):
        self.tmp.cleanup()

    def test_face_buttons_by_position(self):
        text = self.adapter.build_text(self.mapped)
        # A abajo, B derecha, X izquierda, Y arriba.
        self.assertIn("bind0 = 1:btn_a", text)
        self.assertIn("bind1 = 0:btn_b", text)
        self.assertIn("bind2 = 2:btn_x", text)
        self.assertIn("bind3 = 3:btn_y", text)

    def test_triggers_start_and_dpad(self):
        text = self.adapter.build_text(self.mapped)
        self.assertIn("bind4 = 9:btn_z", text)
        self.assertIn("bind5 = 10:btn_c", text)
        self.assertIn("bind6 = 6:btn_start", text)
        self.assertIn("bind7 = 4:btn_menu", text)
        self.assertIn("bind8 = 11:btn_dpad1_up", text)
        self.assertIn("bind11 = 14:btn_dpad1_right", text)

    def test_analog_sticks_and_triggers(self):
        text = self.adapter.build_text(self.mapped)
        self.assertIn("bind0 = 0-:btn_analog_left", text)
        self.assertIn("bind3 = 1+:btn_analog_down", text)
        self.assertIn("bind4 = 2-:axis2_left", text)
        self.assertIn("bind8 = 4+:btn_trigger_left", text)
        self.assertIn("bind9 = 5+:btn_trigger_right", text)
        self.assertIn("mapping_name = Nintendo Switch Pro Controller", text)

    def test_write_uses_sdl_name_and_makes_backup(self):
        with mock.patch.object(sdl, "find_pad", return_value=self.mapped):
            first = self.adapter.write_pads([self.pad], {})
            second = self.adapter.write_pads([self.pad], {})
        path = self.install / "mappings" / "SDL_Nintendo Switch Pro Controller.cfg"
        self.assertEqual(first[0].path, path)
        self.assertTrue(path.is_file())
        self.assertIsNone(first[0].backup)
        self.assertTrue(second[0].backup.is_file())

    def test_pad_without_sdl_is_skipped(self):
        with mock.patch.object(sdl, "find_pad", return_value=None):
            results = self.adapter.write_pads([self.pad], {})
        self.assertEqual(results, [])
        self.assertEqual(len(self.adapter.skipped), 1)


if __name__ == "__main__":
    unittest.main()
