"""Pruebas de la lista de pasos de \"Aprender botones\"."""
from __future__ import annotations

import unittest

from kinhan.pads.model import RETROPAD
from kinhan.ui.app import WIZARD_LABEL, WIZARD_ORDER


class WizardOrderTests(unittest.TestCase):
    def test_pide_todas_las_funciones(self):
        for name in RETROPAD:
            self.assertIn(name, WIZARD_ORDER, f"falta el paso {name}")

    def test_pide_las_dos_palancas(self):
        for name in ("l_x", "l_y", "r_x", "r_y"):
            self.assertIn(name, WIZARD_ORDER)

    def test_cada_paso_tiene_texto(self):
        for name in WIZARD_ORDER:
            self.assertTrue(WIZARD_LABEL.get(name), f"sin texto el paso {name}")

    def test_no_hay_pasos_repetidos(self):
        self.assertEqual(len(WIZARD_ORDER), len(set(WIZARD_ORDER)))


if __name__ == "__main__":
    unittest.main()
