"""Pruebas del adaptador de PCSX2 2.x (mandos por SDL)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.pcsx2qt import PCSX2QtAdapter, is_qt_install
from kinhan.pads.model import PadInfo

PAD = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
              vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
              axes=5, has_hat=False, driver="dinput", model_key="hid:prueba")

PAD2 = PadInfo(uid="hid:2", kind="hid", name="Wireless Gamepad",
               vendor_id=0x057E, product_id=0x2009, slot=2, buttons=16,
               axes=5, has_hat=False, driver="dinput", model_key="hid:prueba")

INI = """\
[UI]
SettingsVersion = 1

[Folders]
Bios = D:\\Arcade\\Emulators\\Sony PlayStation 2\\bios

[Pad1]
Type = DualShock2
Deadzone = 0.250000
Cross = Keyboard/X
"""


class PCSX2QtTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Sony PlayStation 2"
        self.cfg = self.install / "inis" / "PCSX2.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(INI, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_detecta_instalacion_nueva(self):
        self.assertTrue(is_qt_install(self.install))

    def test_escribe_los_dos_jugadores_por_sdl(self):
        adapter = PCSX2QtAdapter(self.install)
        adapter.write_pads([PAD, PAD2], {})
        text = self.cfg.read_text(encoding="utf-8")
        uno = text.split("[Pad1]")[1].split("[Pad2]")[0]
        dos = text.split("[Pad2]")[1]
        self.assertIn("Cross = SDL-0/FaceSouth", uno)
        self.assertIn("LUp = SDL-0/-LeftY", uno)
        self.assertIn("Cross = SDL-1/FaceSouth", dos)
        self.assertIn("RRight = SDL-1/+RightX", dos)
        self.assertEqual(adapter.skipped, [])

    def test_conserva_ajustes_de_la_seccion(self):
        adapter = PCSX2QtAdapter(self.install)
        adapter.write_pads([PAD], {})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Deadzone = 0.250000", text)
        self.assertIn("Type = DualShock2", text)
        # El mapeo viejo de teclado se cambia, no se suma.
        self.assertNotIn("Keyboard/X", text)

    def test_no_toca_otras_secciones(self):
        adapter = PCSX2QtAdapter(self.install)
        adapter.write_pads([PAD], {})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("[Folders]", text)
        self.assertIn("Bios = D:\\Arcade\\Emulators\\Sony PlayStation 2\\bios",
                      text)

    def test_segunda_pasada_no_reescribe(self):
        adapter = PCSX2QtAdapter(self.install)
        adapter.write_pads([PAD, PAD2], {})
        self.assertEqual(adapter.write_pads([PAD, PAD2], {}), [])

    def test_avisa_del_tercer_mando(self):
        tercero = PadInfo(uid="hid:3", kind="hid", name="Otro mando",
                          slot=3, buttons=12, driver="dinput")
        adapter = PCSX2QtAdapter(self.install)
        adapter.write_pads([PAD, PAD2, tercero], {})
        self.assertTrue(any("jugador 3" in n for n in adapter.skipped))

    def test_sin_config_no_escribe_y_lo_dice(self):
        self.cfg.unlink()
        adapter = PCSX2QtAdapter(self.install)
        self.assertEqual(adapter.write_pads([PAD], {}), [])
        self.assertIn("PCSX2.ini", adapter.skipped[0])


if __name__ == "__main__":
    unittest.main()
