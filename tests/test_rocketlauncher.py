"""Pruebas de la lectura de Rocket Launcher (modulos y sistemas)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.rocketlauncher import check, module_version, systems_using


class RocketLauncherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.emu = self.root / "Emulators" / "PPSSPP"
        self.emu.mkdir(parents=True)
        (self.emu / "PPSSPPWindows64.exe").write_bytes(b"exe")
        settings = self.root / "RocketLauncher" / "Settings" / "Sony PSP"
        settings.mkdir(parents=True)
        (settings / "Emulators.ini").write_text(
            "[ROMS]\r\nDefault_Emulator=PPSSPP\r\n"
            "[PPSSPP]\r\nEmu_Path=..\\emulators\\PPSSPP\\PPSSPPWindows64.exe\r\n"
            "Module=PPSSPP.ahk\r\n", encoding="utf-8")
        module_dir = self.root / "RocketLauncher" / "Modules" / "PPSSPP"
        module_dir.mkdir(parents=True)
        self.module = module_dir / "PPSSPP.ahk"
        self.module.write_text(
            'MEmu := "PPSSPP"\nMEmuV := "v1.0.1-781"\nMVersion := "2.0.4"\n',
            encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_system_and_module(self):
        uses = systems_using(self.root, self.emu)
        self.assertEqual(len(uses), 1)
        self.assertEqual(uses[0].system, "Sony PSP")
        self.assertEqual(uses[0].module, "PPSSPP.ahk")
        self.assertEqual(uses[0].module_version, "v1.0.1-781")

    def test_version_mayor_distinta_avisa(self):
        result = check(self.root, self.emu, "2.0.0")
        self.assertTrue(result.ok)
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("se probo con la version", result.warnings[0])

    def test_version_misma_rama_no_avisa(self):
        result = check(self.root, self.emu, "1.0.2")
        self.assertTrue(result.ok)
        self.assertEqual(result.warnings, [])

    def test_version_minima_no_avisa(self):
        self.module.write_text('MEmuV := "MAME 0.212 onwards only"\n',
                               encoding="utf-8")
        result = check(self.root, self.emu, "0.228.0.0")
        self.assertTrue(result.ok)
        self.assertEqual(result.warnings, [])

    def test_modulo_que_falta_es_error(self):
        self.module.unlink()
        result = check(self.root, self.emu, "1.17.1")
        self.assertFalse(result.ok)
        self.assertIn("no encuentro ese archivo", result.errors[0])

    def test_carpeta_sin_sistemas(self):
        otra = self.root / "Emulators" / "Otro"
        otra.mkdir()
        result = check(self.root, otra, "1.0")
        self.assertTrue(result.ok)
        self.assertTrue(result.warnings)

    def test_module_version(self):
        self.assertEqual(module_version(self.module), "v1.0.1-781")
        self.assertEqual(module_version(None), "")


if __name__ == "__main__":
    unittest.main()
