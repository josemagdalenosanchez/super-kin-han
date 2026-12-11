"""Pruebas de escritura segura."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.safeio import backup_file, restore, write_with_backup


class SafeWriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_backup_has_timestamp_folder(self):
        target = self.root / "retroarch.cfg"
        target.write_text("original\n", encoding="utf-8")
        backup = backup_file(target)
        self.assertIsNotNone(backup)
        self.assertTrue(backup.is_file())
        self.assertIn("_kinhan_backup", str(backup))
        self.assertEqual(backup.read_text(encoding="utf-8"), "original\n")

    def test_write_keeps_original_in_backup(self):
        target = self.root / "x.cfg"
        target.write_text("uno\n", encoding="utf-8")
        result = write_with_backup(target, "dos\n")
        self.assertTrue(result.created is False)
        self.assertEqual(target.read_text(encoding="utf-8"), "dos\n")
        self.assertEqual(result.backup.read_text(encoding="utf-8"), "uno\n")
        restore(result.backup, target)
        self.assertEqual(target.read_text(encoding="utf-8"), "uno\n")

    def test_new_file_has_no_backup(self):
        target = self.root / "nuevo.cfg"
        result = write_with_backup(target, "contenido\n")
        self.assertTrue(result.created)
        self.assertIsNone(result.backup)
        self.assertEqual(target.read_text(encoding="utf-8"), "contenido\n")

    def test_bad_write_restores_backup(self):
        target = self.root / "z.cfg"
        target.write_text("bueno\n", encoding="utf-8")
        from unittest import mock

        def escribemal(path, text, encoding="utf-8"):
            Path(path).write_text("mal\n", encoding="utf-8")

        with mock.patch("kinhan.safeio.atomic_write_text", escribemal):
            with self.assertRaises(OSError):
                write_with_backup(target, "nuevo\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "bueno\n")

    def test_bad_write_removes_new_file(self):
        target = self.root / "nuevo-mal.cfg"
        from unittest import mock

        def escribemal(path, text, encoding="utf-8"):
            Path(path).write_text("mal\n", encoding="utf-8")

        with mock.patch("kinhan.safeio.atomic_write_text", escribemal):
            with self.assertRaises(OSError):
                write_with_backup(target, "nuevo\n")
        self.assertFalse(target.exists())

    def test_two_backups_do_not_collide(self):
        target = self.root / "y.cfg"
        target.write_text("a\n", encoding="utf-8")
        first = backup_file(target)
        second = backup_file(target)
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file())


if __name__ == "__main__":
    unittest.main()
