"""Pruebas del GUID de SDL."""
from __future__ import annotations

import unittest

from kinhan.sdl import guid_from_ids


class GuidTests(unittest.TestCase):
    def test_mando_de_switch(self):
        # GUID que SDL da para el mando 057E:2009.
        self.assertEqual(guid_from_ids(0x057E, 0x2009),
                         "030000007e0500000920000000006800")

    def test_sin_datos(self):
        self.assertEqual(guid_from_ids(0, 0), "")


if __name__ == "__main__":
    unittest.main()
