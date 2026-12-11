"""Pruebas del lector HID: numero de informe y colecciones de botones."""
from __future__ import annotations

import ctypes
import threading
import unittest
from unittest import mock

from kinhan.pads import hidwin


class FakeHid:
    """Sustituye a hid.dll: devuelve lo que se le pide segun (informe, link)."""

    def __init__(self, usages=None, values=None, uses_ids: bool = False) -> None:
        self.usages = usages or {}   # (informe, link) -> usages pulsados
        self.values = values or {}   # (informe, link, usage) -> valor crudo
        self.uses_ids = uses_ids
        self.asked: list[tuple[int, int]] = []

    def HidP_GetUsages(self, report_type, usage_page, link, usages_out, length,
                       preparsed, report, report_len):
        raw = ctypes.string_at(report, report_len)
        report_id = raw[0] if self.uses_ids else 0
        self.asked.append((report_id, link))
        found = self.usages.get((report_id, link), [])
        size = len(usages_out)
        for index, usage in enumerate(found[:size]):
            usages_out[index] = usage
        length._obj.value = min(len(found), size)
        return hidwin.HIDP_STATUS_SUCCESS

    def HidP_GetUsageValue(self, report_type, usage_page, link, usage, value,
                           preparsed, report, report_len):
        raw = ctypes.string_at(report, report_len)
        report_id = raw[0] if self.uses_ids else 0
        key = (report_id, link, usage)
        if key not in self.values:
            return 0
        value._obj.value = self.values[key]
        return hidwin.HIDP_STATUS_SUCCESS


def make_device(fake, report_ids=(), button_links=(), values=(), max_usages=14):
    device = object.__new__(hidwin.HidDevice)
    device._preparsed = ctypes.c_void_p(1)
    device._values = list(values)
    device._button_links = list(button_links)
    device._report_ids = set(report_ids)
    device._max_usages = max_usages
    device._lock = threading.Lock()
    device._state = hidwin.PadState()
    return device


class SinNumeroDeInforme(unittest.TestCase):
    def test_lee_los_botones(self) -> None:
        fake = FakeHid(usages={(0, 0): [1, 3]})
        device = make_device(fake, button_links=[(0, 0)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x0f\x00\x80\x80")
        self.assertEqual(device.state().buttons, frozenset({0, 2}))

    def test_sin_botones_pulsados(self) -> None:
        fake = FakeHid()
        device = make_device(fake, button_links=[(0, 0)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x0f\x00\x80\x80")
        self.assertEqual(device.state().buttons, frozenset())


class ConNumeroDeInforme(unittest.TestCase):
    def test_usa_el_informe_del_paquete(self) -> None:
        fake = FakeHid(usages={(3, 0): [2]}, uses_ids=True)
        device = make_device(fake, report_ids=[3], button_links=[(3, 0)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x03\x01\x00")
        self.assertEqual(device.state().buttons, frozenset({1}))
        self.assertEqual(fake.asked, [(3, 0)])

    def test_ignora_informes_ajenos(self) -> None:
        fake = FakeHid(usages={(3, 0): [2], (1, 0): [9]}, uses_ids=True)
        device = make_device(fake, report_ids=[3], button_links=[(3, 0)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x03\x01\x00")
            device._parse(b"\x01\xff\x00")
        self.assertEqual(device.state().buttons, frozenset({1}))

    def test_lee_el_informe_en_su_link(self) -> None:
        fake = FakeHid(usages={(1, 1): [4]}, uses_ids=True)
        device = make_device(fake, report_ids=[1],
                             button_links=[(1, 0), (1, 1)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x01\x00\x00")
        self.assertEqual(device.state().buttons, frozenset({3}))
        self.assertIn((1, 1), fake.asked)

    def test_ejes_y_hat_del_mismo_informe(self) -> None:
        fake = FakeHid(values={(1, 0, 0x30): 255, (1, 0, 0x39): 0},
                       uses_ids=True)
        device = make_device(fake, report_ids=[1],
                             values=[(1, 0, 0x30, 0, 255, 0),
                                     (1, 0, 0x39, 0, 7, 1)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x01\x00\x00")
        state = device.state()
        self.assertEqual(state.axes, {"1:48": 32767})
        self.assertEqual(state.hats, {"1:57": 0})

    def test_ejes_de_otro_informe_no_se_mezclan(self) -> None:
        fake = FakeHid(values={(1, 0, 0x30): 0}, uses_ids=True)
        device = make_device(fake, report_ids=[1],
                             values=[(1, 0, 0x30, 0, 255, 0),
                                     (2, 0, 0x30, 0, 255, 0)])
        with mock.patch.object(hidwin, "hid", fake):
            device._parse(b"\x01\x80")
        self.assertEqual(device.state().axes, {"1:48": -32768})


class InformeDeClonDeSwitch(unittest.TestCase):
    """Informe 0x30 de un Wireless Gamepad (2009:057E), leido a mano."""

    def frame(self, byte3=0x00, byte4=0x00, byte5=0x00) -> bytes:
        return bytes([0x30, 0xC0, 0x40, byte3, byte4, byte5,
                      0x00, 0xF8, 0x7F, 0x00, 0x08, 0x80]) + bytes(350)

    def parse(self, frame: bytes):
        device = make_device(FakeHid(), report_ids=[63], button_links=[(63, 0)])
        device._parse(frame)
        return device.state()

    def test_reposo_sin_botones(self) -> None:
        state = self.parse(self.frame())
        self.assertEqual(state.buttons, frozenset())
        for value in state.axes.values():
            self.assertLess(abs(value), 100)

    def test_boton_a(self) -> None:
        self.assertEqual(self.parse(self.frame(byte3=0x08)).buttons,
                         frozenset({0}))

    def test_botones_xyba(self) -> None:
        for value, index in ((0x01, 3), (0x02, 2), (0x04, 1), (0x08, 0)):
            state = self.parse(self.frame(byte3=value))
            self.assertEqual(state.buttons, frozenset({index}))

    def test_cruceta(self) -> None:
        for value, index in ((0x01, 12), (0x02, 11), (0x04, 14), (0x08, 13)):
            state = self.parse(self.frame(byte5=value))
            self.assertEqual(state.buttons, frozenset({index}))

    def test_gatillos_y_start(self) -> None:
        for value, index in ((0x01, 4), (0x02, 6), (0x04, 8), (0x08, 7)):
            state = self.parse(self.frame(byte4=value))
            self.assertEqual(state.buttons, frozenset({index}))

    def test_hombros(self) -> None:
        self.assertEqual(self.parse(self.frame(byte5=0x40)).buttons,
                         frozenset({9}))
        self.assertEqual(self.parse(self.frame(byte3=0x40)).buttons,
                         frozenset({10}))

    def test_palanca_derecha_mueve_su_eje(self) -> None:
        frame = bytearray(self.frame())
        frame[9] = 0x00
        frame[10] = 0x00
        frame[11] = 0xFF
        state = self.parse(bytes(frame))
        self.assertLess(state.axes["1:51"], -1000)
        self.assertGreater(state.axes["1:52"], 8000)

    def test_informe_ajeno_se_ignora(self) -> None:
        state = self.parse(self.frame(byte3=0x08)[:11])
        self.assertEqual(state.buttons, frozenset())


if __name__ == "__main__":
    unittest.main()
