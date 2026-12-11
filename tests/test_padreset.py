"""Pruebas del reinicio de mandos."""
from __future__ import annotations

import unittest
from unittest import mock

from kinhan import padreset


class PadResetTests(unittest.TestCase):
    def test_script_apaga_y_enciende_los_mandos(self):
        text = padreset._script([r"HID\VID_057E&PID_2009\A", r"HID\VID_0F0D&PID_00C1\B"])
        self.assertIn(r"Disable-PnpDevice -InstanceId 'HID\VID_057E&PID_2009\A'", text)
        self.assertIn(r"Enable-PnpDevice -InstanceId 'HID\VID_0F0D&PID_00C1\B'", text)
        # El orden importa: primero todos se apagan, luego se encienden.
        self.assertLess(text.index("Disable-PnpDevice"), text.index("Start-Sleep"))
        self.assertLess(text.index("Start-Sleep"), text.index("Enable-PnpDevice"))

    def test_sin_mandos_no_pide_permiso(self):
        with mock.patch("kinhan.padreset.pnp_ids", return_value=[]):
            ok, text = padreset.hard_restart()
        self.assertFalse(ok)
        self.assertIn("no ve ningun mando", text)

    def test_pnp_ids_lee_la_salida(self):
        done = mock.Mock(stdout="HID\\VID_057E&PID_2009\\A\n\n", returncode=0)
        with mock.patch("kinhan.padreset.subprocess.run", return_value=done):
            self.assertEqual(padreset.pnp_ids(), [r"HID\VID_057E&PID_2009\A"])

    def test_pnp_ids_sin_powershell_no_rompe(self):
        with mock.patch("kinhan.padreset.subprocess.run", side_effect=OSError):
            self.assertEqual(padreset.pnp_ids(), [])


if __name__ == "__main__":
    unittest.main()
