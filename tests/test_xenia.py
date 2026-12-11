"""Pruebas del adaptador de Xenia."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinhan import sdl
from kinhan.emulators.xenia import XeniaAdapter, mapping_line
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

DB = """\
# Game Controller DB for SDL in 2.0.16 format
03000000300f00000a01000000000000,3 In 1 Conversion Box,a:b2,b:b1,platform:Windows,
"""


class XeniaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.parent = Path(self.tmp.name) / "Emulators"
        self.install = self.parent / "xenia-canary"
        self.install.mkdir(parents=True)
        self.db = self.install / "gamecontrollerdb.txt"
        self.db.write_text(DB, encoding="utf-8")
        self.patch = mock.patch("kinhan.sdl.find_pad", return_value=SWITCH)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_linea_sdl_del_mando(self):
        line = mapping_line(SWITCH)
        self.assertTrue(line.startswith(f"{GUID},Nintendo Switch Pro Controller,"))
        self.assertIn("a:b0", line)
        self.assertIn("b:b1", line)
        self.assertIn("leftx:a0", line)
        self.assertIn("righty:a3", line)
        self.assertIn("lefttrigger:a4", line)
        self.assertTrue(line.endswith("platform:Windows,"))

    def test_escribe_la_linea_y_deja_las_demas(self):
        adapter = XeniaAdapter(self.install)
        adapter.write_pads([PAD1], {})
        text = self.db.read_text(encoding="utf-8")
        self.assertIn("3 In 1 Conversion Box", text)
        self.assertIn(GUID, text)
        self.assertIn("platform:Windows,", text)

    def test_mando_dos_se_anade(self):
        otro = sdl.SdlPad(index=1, name="Mando Dos", vendor=0x1234, product=0x5678,
                          guid="03000000341200000000000000000000",
                          mapping={"a": "b0", "b": "b1"})
        adapter = XeniaAdapter(self.install)
        with mock.patch("kinhan.sdl.find_pad",
                        side_effect=lambda pad, root: SWITCH if pad is PAD1 else otro):
            adapter.write_pads([PAD1, PAD2], {})
        text = self.db.read_text(encoding="utf-8")
        self.assertIn(GUID, text)
        self.assertIn("03000000341200000000000000000000,Mando Dos,", text)

    def test_borra_la_linea_vieja_del_mismo_mando(self):
        adapter = XeniaAdapter(self.install)
        adapter.write_pads([PAD1], {})
        adapter.write_pads([PAD1], {})
        text = self.db.read_text(encoding="utf-8")
        self.assertEqual(text.count(GUID), 1)

    def test_sin_cambios_no_reescribe(self):
        adapter = XeniaAdapter(self.install)
        adapter.write_pads([PAD1], {})
        self.assertEqual(adapter.write_pads([PAD1], {}), [])

    def test_copia_de_respaldo(self):
        adapter = XeniaAdapter(self.install)
        result = adapter.write_pads([PAD1], {})[0]
        self.assertIsNotNone(result.backup)
        self.assertEqual(result.backup.read_text(encoding="utf-8"), DB)


if __name__ == "__main__":
    unittest.main()
