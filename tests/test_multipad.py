"""Pruebas del mapeo de varios mandos: jugador correcto y avisos."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kinhan.emulators.dolphin import DolphinAdapter
from kinhan.emulators.duckstation import DuckStationAdapter
from kinhan.emulators.retroarch import (
    RetroArchAdapter, default_bindings, player_binding_keys, update_player_block)
from kinhan.emulators.registry import mame_copies
from kinhan.mapping import fits_pad, pad_bindings
from kinhan.pads.dinput import DInputDevice, device_index
from kinhan.pads.model import Binding, PadInfo
from kinhan import sdl
from kinhan.sdl import SdlPad

WIRELESS = PadInfo(uid="hid:wireless", kind="hid", name="Wireless Gamepad",
                   vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
                   axes=5, has_hat=True, driver="dinput", model_key="hid:w")
HORIPAD = PadInfo(uid="hid:hori", kind="hid", name="HORIPAD S",
                  vendor_id=0x0F0D, product_id=0x00C1, slot=2, buttons=13,
                  axes=4, has_hat=True, driver="dinput", model_key="hid:h")


def fake_devices() -> list[DInputDevice]:
    return [
        DInputDevice(index=0, name="HORIPAD S", vendor_id=0x0F0D, product_id=0x00C1),
        DInputDevice(index=1, name="Wireless Gamepad", vendor_id=0x057E, product_id=0x2009),
    ]


class DInputOrderTests(unittest.TestCase):
    def test_match_by_vid_pid(self):
        self.assertEqual(device_index(WIRELESS, fake_devices()), 1)
        self.assertEqual(device_index(HORIPAD, fake_devices()), 0)

    def test_match_by_name(self):
        pad = PadInfo(uid="x", kind="hid", name="wireless gamepad", slot=1)
        self.assertEqual(device_index(pad, fake_devices()), 1)

    def test_unknown_pad(self):
        pad = PadInfo(uid="x", kind="hid", name="Mando raro", slot=1)
        self.assertIsNone(device_index(pad, fake_devices()))

    def test_two_equal_pads_take_two_indices(self):
        devices = [
            DInputDevice(index=0, name="Wireless Gamepad",
                         vendor_id=0x057E, product_id=0x2009),
            DInputDevice(index=1, name="Wireless Gamepad",
                         vendor_id=0x057E, product_id=0x2009),
        ]
        first = device_index(WIRELESS, devices)
        second = device_index(WIRELESS, devices, {first})
        third = device_index(WIRELESS, devices, {first, second})
        self.assertEqual((first, second), (0, 1))
        self.assertIsNone(third)


class PlayerConfigTests(unittest.TestCase):
    def test_player_keys_use_pad_buttons(self):
        mapping = {"a": Binding("btn", 1), "b": Binding("btn", 0),
                   "l2": Binding("axis", 4, 1), "up": Binding("hat")}
        keys = player_binding_keys(2, mapping)
        self.assertEqual(keys["input_player2_a_btn"], "1")
        self.assertEqual(keys["input_player2_b_btn"], "0")
        self.assertEqual(keys["input_player2_l2_axis"], "+4")
        self.assertEqual(keys["input_player2_l2_btn"], "nul")
        self.assertEqual(keys["input_player2_up_btn"], "h0up")

    def test_old_keys_go_and_new_ones_stay_last(self):
        lines = ['input_driver = "dinput"',
                 'input_player1_a_btn = "0"',
                 'input_player1_joypad_index = "0"',
                 'input_player1_joypad_index = "3"']
        result = update_player_block(
            lines, {"input_player1_a_btn": "1",
                    "input_player1_joypad_index": "2"})
        text = "\n".join(result)
        self.assertEqual(text.count("input_player1_joypad_index"), 1)
        self.assertIn('input_player1_joypad_index = "2"', text)
        self.assertIn('input_player1_a_btn = "1"', text)
        self.assertIn('input_driver = "dinput"', text)
        self.assertLess(text.index('input_driver'), text.index("input_player1_a_btn"))


class RetroArchMultiPadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "RetroArch"
        (self.install / "autoconfig" / "dinput").mkdir(parents=True)
        self.cfg = self.install / "retroarch.cfg"
        self.cfg.write_text(
            'input_driver = "dinput"\n'
            'input_joypad_driver = "dinput"\n'
            'input_player1_joypad_index = "0"\n'
            'input_player1_a_btn = "0"\n'
            'input_player1_b_btn = "1"\n'
            'input_player2_joypad_index = "1"\n',
            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        adapter = RetroArchAdapter(self.install)
        bindings = {WIRELESS.uid: default_bindings(WIRELESS),
                    HORIPAD.uid: default_bindings(HORIPAD)}
        with mock.patch("kinhan.emulators.retroarch.dinput.list_devices",
                        return_value=fake_devices()):
            results = adapter.write_pads([WIRELESS, HORIPAD], bindings)
        return adapter, results

    def test_each_player_gets_its_device_index(self):
        _adapter, results = self.write()
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn('input_player1_joypad_index = "1"', text)
        self.assertIn('input_player2_joypad_index = "0"', text)
        self.assertTrue(any(r.path == self.cfg for r in results))

    def test_old_player_one_binds_are_replaced(self):
        self.write()
        text = self.cfg.read_text(encoding="utf-8")
        self.assertNotIn('input_player1_a_btn = "0"', text)
        self.assertIn('input_player1_a_btn = "1"', text)
        self.assertIn('input_player1_b_btn = "0"', text)

    def test_without_dinput_list_only_binds_and_warns(self):
        adapter = RetroArchAdapter(self.install)
        bindings = {WIRELESS.uid: default_bindings(WIRELESS)}
        with mock.patch("kinhan.emulators.retroarch.dinput.list_devices",
                        return_value=[]):
            adapter.write_pads([WIRELESS], bindings)
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn('input_player1_joypad_index = "0"', text)
        self.assertTrue(any("DirectInput" in note for note in adapter.notes))


class SdlEqualPadsTests(unittest.TestCase):
    def test_two_equal_pads_take_two_sdl_indices(self):
        pads = [
            SdlPad(index=0, name="Wireless Gamepad", vendor=0x057E, product=0x2009),
            SdlPad(index=2, name="Wireless Gamepad", vendor=0x057E, product=0x2009),
        ]
        with mock.patch("kinhan.sdl.list_pads", return_value=pads):
            first = sdl.find_pad(WIRELESS, Path("."))
            second = sdl.find_pad(WIRELESS, Path("."), {first.index})
            third = sdl.find_pad(WIRELESS, Path("."), {first.index, second.index})
        self.assertEqual((first.index, second.index), (0, 2))
        self.assertIsNone(third)


class DuckStationIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Duckstation"
        self.install.mkdir(parents=True)
        (self.install / "settings.ini").write_text(
            "[Pad1]\nType = AnalogController\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_uses_sdl_index_not_list_position(self):
        adapter = DuckStationAdapter(self.install)
        bindings = {WIRELESS.uid: default_bindings(WIRELESS)}
        mapped = SdlPad(index=3, name="Wireless Gamepad")
        with mock.patch("kinhan.emulators.duckstation.sdl.find_pad",
                        return_value=mapped):
            result = adapter.write_pads([WIRELESS], bindings)[0]
        text = result.path.read_text(encoding="utf-8")
        self.assertIn("Circle = SDL-3/Button1", text)
        self.assertIn("Cross = SDL-3/Button0", text)
        self.assertIn("LUp = SDL-3/-LeftY", text)


class LearnedProfileTests(unittest.TestCase):
    def test_button_out_of_range_is_dropped(self):
        self.assertFalse(fits_pad(Binding("btn", 13), HORIPAD))
        self.assertTrue(fits_pad(Binding("btn", 12), HORIPAD))
        self.assertTrue(fits_pad(Binding("btn", 0), HORIPAD))

    def test_axis_out_of_range_is_dropped(self):
        self.assertFalse(fits_pad(Binding("axis", 4, 1), HORIPAD))
        self.assertTrue(fits_pad(Binding("axis", 3, 1), HORIPAD))

    def test_bad_learned_value_falls_back_to_standard(self):
        learned = {"a": Binding("btn", 99), "b": Binding("btn", 0)}
        bindings = pad_bindings(HORIPAD, learned)
        self.assertEqual(bindings["a"].index, 1)  # reparto estandar
        self.assertEqual(bindings["b"].index, 0)  # lo aprendido si vale


class MameCopiesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        emus = self.root / "Emulators"
        for name, with_ini in (("MAME", True), ("MAME - Fullscreen", True),
                               ("MAME Original Emulator", False)):
            folder = emus / name
            (folder / "ctrlr").mkdir(parents=True)
            if with_ini:
                (folder / "mame.ini").write_text("ctrlr  \n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_copies_with_ini(self):
        names = [folder.name for folder in mame_copies(self.root)]
        self.assertEqual(names, ["MAME", "MAME - Fullscreen"])


class CapacityTests(unittest.TestCase):
    def test_extra_pads_are_reported(self):
        adapter = DolphinAdapter(Path("."))
        pads = [WIRELESS, HORIPAD] + [
            PadInfo(uid=f"p{i}", kind="hid", name=f"Mando {i}", slot=i + 1)
            for i in range(3, 6)]
        note = adapter.capacity_note(pads, 4)
        self.assertIsNotNone(note)
        self.assertIn("Mando 5", note)
        self.assertIsNone(adapter.capacity_note(pads[:4], 4))


if __name__ == "__main__":
    unittest.main()
