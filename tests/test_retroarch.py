"""Pruebas del adaptador de RetroArch (sin tocar el disco real)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.retroarch import (
    RetroArchAdapter, default_bindings, profile_filename, render_profile)
from kinhan.pads.model import Binding, PadInfo

FAKE_CFG = """\
# config
config_save_on_exit = "false"
input_driver = "dinput"
joypad_autoconfig_dir = ":\\\\autoconfig"
"""


def make_pad(kind="xinput", vid=0x045E, pid=0x028E,
             name="Mando Xbox (puerto 1)", has_hat=False) -> PadInfo:
    return PadInfo(uid=f"{kind}:1", kind=kind, name=name, vendor_id=vid,
                   product_id=pid, slot=1, buttons=15, axes=6, has_hat=has_hat,
                   driver="xinput" if kind == "xinput" else "dinput",
                   model_key=f"{kind}:{vid:04x}:{pid:04x}")


class RetroArchProfileTests(unittest.TestCase):
    def test_xbox_profile_has_standard_keys(self):
        pad = make_pad()
        text = render_profile(pad, default_bindings(pad))
        self.assertIn('input_device = "Mando Xbox (puerto 1)"', text)
        self.assertIn('input_vendor_id = "1118"', text)
        self.assertIn('input_product_id = "654"', text)
        self.assertIn('input_driver = "xinput"', text)
        self.assertIn('input_a_btn = "0"', text)
        self.assertIn('input_b_btn = "1"', text)
        self.assertIn('input_l2_axis = "+4"', text)
        self.assertIn('input_up_btn = "h0up"', text)
        self.assertIn('input_l_y_plus_axis = "-1"', text)
        self.assertIn('input_r_y_minus_axis = "+3"', text)

    def test_generic_pad_uses_learned_bindings(self):
        pad = make_pad(kind="hid", vid=0x0079, pid=0x0006,
                       name="Generic USB Joystick", has_hat=True)
        learned = {
            "a": Binding("btn", 1), "b": Binding("btn", 2),
            "x": Binding("btn", 0), "y": Binding("btn", 3),
            "up": Binding("hat"), "down": Binding("hat"),
            "left": Binding("hat"), "right": Binding("hat"),
        }
        text = render_profile(pad, default_bindings(pad, learned))
        self.assertIn('input_driver = "dinput"', text)
        self.assertIn('input_a_btn = "1"', text)
        self.assertIn('input_vendor_id = "121"', text)
        self.assertIn('input_down_btn = "h0down"', text)
        self.assertIn('input_l_x_plus_axis = "+0"', text)
        # Con un perfil aprendido se rellenan L, R, Select y Start
        # (orden DirectInput de los mandos tipo Switch).
        self.assertIn('input_start_btn = "9"', text)
        self.assertIn('input_select_btn = "8"', text)

    def test_filename_is_safe(self):
        pad = make_pad(name='Mando <USB> "raro"/2')
        name = profile_filename(pad)
        for bad in '<>:"/\\|?*':
            self.assertNotIn(bad, name)
        self.assertTrue(name.endswith(".cfg"))


class JoypadDriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "RetroArch"
        (self.install / "autoconfig" / "dinput").mkdir(parents=True)
        (self.install / "autoconfig" / "xinput").mkdir(parents=True)
        self.cfg = self.install / "retroarch.cfg"
        self.cfg.write_text(
            'input_driver = "dinput"\ninput_joypad_driver = "xinput"\n',
            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_folder_follows_joypad_driver(self):
        adapter = RetroArchAdapter(self.install)
        self.assertEqual(adapter.joypad_driver, "xinput")
        self.assertEqual(adapter.autoconfig_dir,
                         self.install / "autoconfig" / "xinput")

    def test_xinput_driver_cannot_map_hid_pad(self):
        adapter = RetroArchAdapter(self.install)
        hid = make_pad(kind="hid", vid=0x057E, pid=0x2009, name="Wireless Gamepad")
        xbox = make_pad()
        self.assertFalse(adapter.can_map(hid))
        self.assertTrue(adapter.can_map(xbox))
        results = adapter.write_pads([hid], {})
        self.assertEqual(results, [])
        self.assertEqual(len(adapter.skipped), 1)

    def test_set_joypad_driver_keeps_backup(self):
        adapter = RetroArchAdapter(self.install)
        result = adapter.set_joypad_driver("dinput")
        self.assertIn('input_joypad_driver = "dinput"',
                      self.cfg.read_text(encoding="utf-8"))
        self.assertIsNotNone(result.backup)
        self.assertIn('input_joypad_driver = "xinput"',
                      result.backup.read_text(encoding="utf-8"))
        self.assertEqual(adapter.joypad_driver, "dinput")


class RetroArchWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.install = self.root / "Emulators" / "RetroArch"
        (self.install / "autoconfig" / "dinput").mkdir(parents=True)
        (self.install / "autoconfig" / "xinput").mkdir(parents=True)
        (self.install / "retroarch.cfg").write_text(FAKE_CFG, encoding="utf-8")
        (self.install / "retroarch.exe").write_bytes(b"")

    def tearDown(self):
        self.tmp.cleanup()

    def test_autoconfig_dir_ignores_broken_path(self):
        adapter = RetroArchAdapter(self.install)
        self.assertEqual(adapter.input_driver, "dinput")
        self.assertEqual(adapter.autoconfig_dir,
                         self.install / "autoconfig" / "dinput")

    def test_write_creates_profile_and_backup(self):
        adapter = RetroArchAdapter(self.install)
        pad = make_pad(kind="hid", vid=0x0079, pid=0x0006,
                       name="Generic USB Joystick", has_hat=True)
        target = adapter.autoconfig_dir / profile_filename(pad)
        target.write_text('input_device = "viejo"\n', encoding="utf-8")

        results = adapter.write_pads([pad], {pad.uid: default_bindings(pad)})
        # 1) el perfil del mando  2) las claves de jugador en retroarch.cfg
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0].path.parent, adapter.autoconfig_dir)
        self.assertEqual(results[1].path.name, "retroarch.cfg")
        self.assertIsNotNone(results[0].backup)
        self.assertTrue(results[0].backup.is_file())
        text = results[0].path.read_text(encoding="utf-8")
        self.assertIn("Generic USB Joystick", text)
        self.assertNotIn("viejo", text)

    def test_target_dir_override_writes_elsewhere(self):
        adapter = RetroArchAdapter(self.install)
        pad = make_pad(kind="hid", vid=0x0079, pid=0x0006,
                       name="Generic USB Joystick")
        other = self.root / "salida"
        results = adapter.write_pads([pad], {pad.uid: default_bindings(pad)},
                                     target_dir=other)
        self.assertTrue(results[0].path.parent == other)
        self.assertTrue(results[0].path.is_file())
        self.assertEqual(list((self.install / "autoconfig" / "xinput").iterdir()), [])

    def test_profile_uses_retroarch_driver_not_pad_kind(self):
        adapter = RetroArchAdapter(self.install)
        pad = make_pad()  # mando Xbox, pero el disco usa dinput
        text = adapter.profile_for(pad)
        self.assertIn('input_driver = "dinput"', text)

    def test_write_leaves_no_temp_files(self):
        adapter = RetroArchAdapter(self.install)
        pad = make_pad(kind="hid", vid=0x0079, pid=0x0006,
                       name="Generic USB Joystick")
        adapter.write_pads([pad], {pad.uid: default_bindings(pad)})
        leftovers = [p.name for p in adapter.autoconfig_dir.iterdir()
                     if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
