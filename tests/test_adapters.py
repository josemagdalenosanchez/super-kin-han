"""Pruebas de los adaptadores MAME, Dolphin y DuckStation."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinhan.emulators.dolphin import DolphinAdapter
from kinhan.emulators.duckstation import DuckStationAdapter
from kinhan.emulators.mame import MAMEAdapter
from kinhan.mapping import pad_bindings
from kinhan.pads.model import Binding, PadInfo
from kinhan.sdl import SdlPad
from kinhan.sdl3 import Sdl3Pad

PAD = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
              vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
              axes=5, has_hat=True, driver="dinput", model_key="hid:prueba")

LEARNED = {
    "a": Binding("btn", 1), "b": Binding("btn", 0),
    "x": Binding("btn", 3), "y": Binding("btn", 2),
    "start": Binding("btn", 9), "select": Binding("btn", 8),
    "l": Binding("btn", 4), "r": Binding("btn", 5),
    "l2": Binding("btn", 6), "r2": Binding("btn", 7),
}


def bindings_for(pad=PAD):
    return {pad.uid: pad_bindings(pad, LEARNED)}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()


class MAMETests(Base):
    def setUp(self):
        super().setUp()
        self.install = self.root / "MAME"
        (self.install / "ctrlr").mkdir(parents=True)
        self.ini = self.install / "mame.ini"
        self.ini.write_text(
            "#\n# MAME\n#\nctrlrpath                 ctrlr\n"
            "ctrlr                     \njoystick                  1\n",
            encoding="utf-8")

    def test_xml_has_ports_and_hat(self):
        adapter = MAMEAdapter(self.install)
        results = adapter.write_pads([PAD], bindings_for())
        xml = results[0].path.read_text(encoding="utf-8")
        self.assertIn('<port type="P1_JOYSTICK_UP">', xml)
        self.assertIn("JOYCODE_1_HAT1UP", xml)
        self.assertIn('<port type="P1_BUTTON1">', xml)
        self.assertIn("JOYCODE_1_BUTTON2", xml)  # a -> boton 1 (0-based)
        self.assertIn('<port type="P1_START">', xml)
        self.assertIn("</mameconfig>", xml)

    def test_ctrlr_activado_con_copia(self):
        adapter = MAMEAdapter(self.install)
        results = adapter.write_pads([PAD], bindings_for())
        self.assertEqual(len(results), 2)
        ini_text = self.ini.read_text(encoding="utf-8")
        self.assertIn("ctrlr                     kinhan", ini_text)
        self.assertRegex(ini_text, r"ctrlrpath\s+ctrlr")
        backups = list((self.install / "_kinhan_backup").rglob("mame.ini"))
        self.assertEqual(len(backups), 1)

    def test_segunda_pasada_no_cambia_ini(self):
        adapter = MAMEAdapter(self.install)
        adapter.write_pads([PAD], bindings_for())
        adapter2 = MAMEAdapter(self.install)
        results = adapter2.write_pads([PAD], bindings_for())
        self.assertEqual(len(results), 1)  # solo el ctrlr


class DolphinTests(Base):
    def setUp(self):
        super().setUp()
        self.install = self.root / "Dolphin"
        self.cfg = self.install / "User" / "Config" / "GCPadNew.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(
            "[GCPad1]\nDevice = DInput/0/Viejo\nButtons/A = `Button 0`\n\n"
            "[GCPad2]\nDevice = DInput/0/Viejo2\n\n[Other]\nKeep = 1\n",
            encoding="utf-8")

    def test_section_replaced_and_rest_kept(self):
        adapter = DolphinAdapter(self.install)
        result = adapter.write_pads([PAD], bindings_for())[0]
        text = result.path.read_text(encoding="utf-8")
        self.assertIn("Device = DInput/0/Wireless Gamepad", text)
        self.assertIn("Buttons/A = `Button 1`", text)
        self.assertIn("Buttons/B = `Button 0`", text)
        self.assertIn("D-Pad/Up = `Hat 0 N`", text)
        self.assertIn("Main Stick/Up = `Axis Y-`", text)
        self.assertIn("[Other]", text)
        self.assertIn("Keep = 1", text)
        # GCPad1 cambia; GCPad2 (sin mando) se queda como estaba.
        self.assertNotIn("Device = DInput/0/Viejo\n", text)
        self.assertIn("Device = DInput/0/Viejo2", text)

    def test_dos_mandos_iguales_usan_indices_de_sdl(self):
        second = PadInfo(uid="hid:2", kind="hid", name="Wireless Gamepad",
                         vendor_id=0x057E, product_id=0x2009, slot=2,
                         buttons=16, axes=5, has_hat=True, driver="dinput",
                         model_key="hid:prueba")
        pads = [PAD, second]
        bindings = {pad.uid: pad_bindings(pad, LEARNED) for pad in pads}
        (self.install / "Qt6Core.dll").write_bytes(b"")
        adapter = DolphinAdapter(self.install)
        seen = [Sdl3Pad(index=0, name="Wireless Gamepad",
                        vendor=0x057E, product=0x2009),
                Sdl3Pad(index=2, name="Wireless Gamepad",
                        vendor=0x057E, product=0x2009)]
        with mock.patch("kinhan.emulators.dolphin.sdl3.list_pads",
                        return_value=seen):
            adapter.write_pads(pads, bindings)
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Device = SDL/0/Wireless Gamepad", text)
        self.assertIn("Device = SDL/1/Wireless Gamepad", text)
        self.assertIn("Main Stick/Up = `Left Y+`", text)
        self.assertIn("D-Pad/Up = `Pad N`", text)
        self.assertIn("Buttons/A = `Button E`", text)
        self.assertIn("Buttons/Start = `Start`", text)
        self.assertIn("Triggers/L = `Shoulder L`", text)
        self.assertIn("Triggers/L-Analog = `Trigger L`", text)

    def test_dolphin_5_usa_dinput_y_avisa(self):
        adapter = DolphinAdapter(self.install)
        with mock.patch("kinhan.emulators.dolphin.sdl.find_pad",
                        return_value=SdlPad(index=0, name="Wireless Gamepad")):
            adapter.write_pads([PAD], bindings_for())
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Device = DInput/0/Wireless Gamepad", text)
        self.assertIn("Main Stick/Up = `Axis Y-`", text)
        self.assertTrue(any("5.0 no separa" in note for note in adapter.skipped))

    def test_dolphin_nuevo_usa_otros_nombres(self):
        (self.install / "Qt6Core.dll").write_bytes(b"")
        adapter = DolphinAdapter(self.install)
        seen = [Sdl3Pad(index=0, name="Wireless Gamepad",
                        vendor=0x057E, product=0x2009)]
        with mock.patch("kinhan.emulators.dolphin.sdl3.list_pads",
                        return_value=seen):
            adapter.write_pads([PAD], bindings_for())
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Device = SDL/0/Wireless Gamepad", text)
        self.assertIn("Main Stick/Up = `Left Y+`", text)
        self.assertIn("D-Pad/Up = `Pad N`", text)

    def test_xinput_pad_se_salta(self):
        xbox = PadInfo(uid="xinput:0", kind="xinput", name="Xbox", slot=1,
                       buttons=15, axes=6, driver="xinput")
        adapter = DolphinAdapter(self.install)
        results = adapter.write_pads([xbox], {xbox.uid: pad_bindings(xbox)})
        self.assertEqual(results, [])
        self.assertEqual(len(adapter.skipped), 1)


class DuckStationTests(Base):
    def setUp(self):
        super().setUp()
        self.install = self.root / "Duckstation"
        self.install.mkdir(parents=True)
        self.cfg = self.install / "settings.ini"
        self.cfg.write_text(
            "[Pad1]\nType = AnalogController\nUp = SDL-0/DPadUp\n\n"
            "[Folders]\nCache = cache\n",
            encoding="utf-8")

    def test_pad_section_written(self):
        adapter = DuckStationAdapter(self.install)
        result = adapter.write_pads([PAD], bindings_for())[0]
        text = result.path.read_text(encoding="utf-8")
        self.assertIn("Type = AnalogController", text)
        self.assertIn("Circle = SDL-0/Button1", text)
        self.assertIn("Cross = SDL-0/Button0", text)
        self.assertIn("Up = SDL-0/DPadUp", text)
        self.assertIn("LUp = SDL-0/-LeftY", text)
        self.assertIn("L2 = SDL-0/Button6", text)
        self.assertIn("[Folders]", text)
        self.assertIn("Cache = cache", text)

    def test_backup_creado(self):
        adapter = DuckStationAdapter(self.install)
        result = adapter.write_pads([PAD], bindings_for())[0]
        self.assertIsNotNone(result.backup)
        self.assertIn("Type = AnalogController", result.backup.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
