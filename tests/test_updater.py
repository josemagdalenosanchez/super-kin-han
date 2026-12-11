"""Pruebas del actualizador: paquete, copia, comprobacion y vuelta atras."""
from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from kinhan.updater import (
    UpdateEntry, UpdateError, apply_update, is_newer, latest_backup,
    list_backups, rollback, safe_extract, sha256_of, version_tuple)


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zipped:
        for name, data in files.items():
            zipped.writestr(name, data)
    return path


class UpdateBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.folder = self.root / "Emulators" / "PPSSPP"
        self.folder.mkdir(parents=True)
        (self.folder / "PPSSPPWindows64.exe").write_bytes(b"viejo")
        (self.folder / "config.ini").write_text("teclado\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def package(self, files=None, name="nuevo.zip") -> Path:
        return make_zip(self.root / name, files or {
            "PPSSPP/PPSSPPWindows64.exe": b"nuevo",
            "PPSSPP/nueva.dll": b"dll",
        })

    def entry(self, package: Path, version="1.18.0") -> UpdateEntry:
        return UpdateEntry(version=version, sha256=sha256_of(package))


class ApplyTests(UpdateBase):
    def test_instala_con_copia(self):
        package = self.package()
        result = apply_update(self.folder, "PPSSPPWindows64.exe",
                              self.entry(package), source=package,
                              installed_version="1.12.3.0")
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"nuevo")
        self.assertTrue((self.folder / "nueva.dll").is_file())
        self.assertEqual((self.folder / "config.ini").read_text(encoding="utf-8"),
                         "teclado\n")
        self.assertEqual(result.copied, 2)
        self.assertIsNotNone(result.backup)
        self.assertTrue(result.backup.is_file())

    def test_huella_mala_no_cambia_nada(self):
        package = self.package()
        bad = UpdateEntry(version="1.18.0", sha256="0" * 64)
        with self.assertRaises(UpdateError):
            apply_update(self.folder, "PPSSPPWindows64.exe", bad, source=package)
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"viejo")
        self.assertFalse(any((self.root / "Emulators").rglob("*.zip")))

    def test_paquete_sin_ejecutable(self):
        package = self.package({"PPSSPP/otra.dll": b"x"})
        with self.assertRaises(UpdateError):
            apply_update(self.folder, "PPSSPPWindows64.exe",
                         self.entry(package), source=package)
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"viejo")

    def test_dry_run_no_toca_nada(self):
        package = self.package()
        result = apply_update(self.folder, "PPSSPPWindows64.exe",
                              self.entry(package), source=package, dry_run=True)
        self.assertTrue(result.dry_run)
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"viejo")

    def test_fallo_al_copiar_repone_la_copia(self):
        package = self.package()

        def copia_a_medias(origen, destino):
            (Path(destino) / "nueva.dll").write_bytes(b"dll")
            raise OSError("disco lleno")

        with mock.patch("kinhan.updater._copy_tree", copia_a_medias):
            with self.assertRaises(UpdateError):
                apply_update(self.folder, "PPSSPPWindows64.exe",
                             self.entry(package), source=package)
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"viejo")
        self.assertFalse((self.folder / "nueva.dll").exists())

    def test_lista_de_copias(self):
        self.assertEqual(list_backups(self.folder), [])
        package = self.package()
        result = apply_update(self.folder, "PPSSPPWindows64.exe",
                              self.entry(package), source=package)
        copies = list_backups(self.folder)
        self.assertEqual(copies, [result.backup])
        self.assertEqual(latest_backup(self.folder), result.backup)

    def test_vuelta_atras_manual(self):
        package = self.package()
        result = apply_update(self.folder, "PPSSPPWindows64.exe",
                              self.entry(package), source=package)
        rollback(self.folder, result.backup)
        self.assertEqual((self.folder / "PPSSPPWindows64.exe").read_bytes(), b"viejo")


class SafetyTests(unittest.TestCase):
    def test_ruta_con_dos_puntos_se_rechaza(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = make_zip(Path(tmp) / "malo.zip",
                               {"../fuera.exe": b"x"})
            with self.assertRaises(UpdateError):
                safe_extract(package, Path(tmp) / "destino")

    def test_version_nueva(self):
        self.assertTrue(is_newer("1.18.0", "1.12.3.0"))
        self.assertFalse(is_newer("1.12.3.0", "1.12.3.0"))
        self.assertTrue(is_newer("1.12.4", "1.12.3.0"))
        self.assertTrue(is_newer("2.0", ""))
        self.assertEqual(version_tuple("1.7.2662.0"), (1, 7, 2662, 0))


if __name__ == "__main__":
    unittest.main()
