"""Pruebas del adaptador de PCSX2 (LilyPad)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from kinhan.emulators.pcsx2 import PCSX2Adapter
from kinhan.mapping import pad_bindings
from kinhan.pads.dinput import DInputDevice
from kinhan.pads.model import Binding, PadInfo

PAD = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad",
              vendor_id=0x057E, product_id=0x2009, slot=1, buttons=16,
              axes=5, has_hat=False, driver="dinput", model_key="hid:prueba")

LEARNED = {
    "a": Binding("btn", 1), "b": Binding("btn", 0),
    "x": Binding("btn", 3), "y": Binding("btn", 2),
    "start": Binding("btn", 9), "select": Binding("btn", 8),
    "l": Binding("btn", 4), "r": Binding("btn", 5),
    "up": Binding("btn", 13), "down": Binding("btn", 14),
    "left": Binding("btn", 15), "right": Binding("btn", 12),
}

INI = """\
[General Settings]
XInput=1

[Pad 0 0]
Mode=1

[Device 14]
Display Name=DX Wireless Gamepad
Instance ID=DX Wireless Gamepad
API=1
Type=3
Binding 0=0x00040004, 0, 26, 65536, 0, 0, 0, 0, 1
Binding 1=0x00040000, 0, 20, 65536, 0, 0, 0, 0, 2
FF Binding 0=Constant 0, 0, 0, 1, 0, 65536, 1, 0

[Device 15]
Display Name=DX HORIPAD S
API=1
Type=3
Binding 0=0x00040000, 0, 31, 65536, 0, 0, 0, 0, 1
"""

GUID_INI = """\
[General Settings]
XInput=1

[Device 14]
Display Name=DX Wireless Gamepad
Instance ID={gui}
Product ID={pid}
API=1
Type=3
Binding 0=0x00040004, 0, 26, 65536, 0, 0, 0, 0, 1
"""

PAD2 = PadInfo(uid="hid:2", kind="hid", name="HORIPAD S",
               vendor_id=0x0F0D, product_id=0x00C1, slot=2, buttons=12,
               axes=4, driver="dinput", model_key="hid:horipad")


class PCSX2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.install = Path(self.tmp.name) / "Sony PlayStation 2"
        self.cfg = self.install / "inis" / "PAD.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text(INI, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_escribe_bindings_del_mando_correcto(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        # DirectInput usa el prefijo 0x0004 (igual que LilyPad).
        # Cross = comando 0x1F, uid = 0x00040001 (boton 1)
        self.assertIn("0x00040000, 0, 31, 65536, 0, 0, 0, 0, 1", text)
        # Circle = 0x1D con el boton A (1)
        self.assertIn("0x00040001, 0, 29, 65536, 0, 0, 0, 0, 1", text)
        # Triangle = 0x1C con X (3), Square = 0x1E con Y (2)
        self.assertIn("0x00040003, 0, 28, 65536, 0, 0, 0, 0, 1", text)
        self.assertIn("0x00040002, 0, 30, 65536, 0, 0, 0, 0, 1", text)
        # Start = 0x13 con el boton 9
        self.assertIn("0x00040009, 0, 19, 65536, 0, 0, 0, 0, 1", text)
        # D-pad por botones: arriba 0x14
        self.assertIn("0x0004000D, 0, 20, 65536, 0, 0, 0, 0, 1", text)
        # El mando viejo no se toca
        self.assertIn("0x00040000, 0, 31, 65536, 0, 0, 0, 0, 1", text)
        # El mapeo viejo se cambia, no se suma: L1 sale una sola vez
        self.assertEqual(text.count("0x00040004, 0, 26"), 1)
        self.assertIn("[General Settings]", text)

    def test_conserva_otros_tipos_y_force_feedback(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        # padtype 2 (guitarra) y force feedback no se tocan
        self.assertIn("0x00040000, 0, 20, 65536, 0, 0, 0, 0, 2", text)
        self.assertIn("FF Binding 0=Constant 0, 0, 0, 1, 0, 65536, 1, 0", text)

    def test_numera_las_lineas_sin_huecos(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        seccion = text.split("[Device 14]")[1].split("[Device 15]")[0]
        numeros = [int(line.split("=", 1)[0].split()[1])
                   for line in seccion.splitlines() if line.startswith("Binding ")]
        self.assertEqual(numeros, list(range(len(numeros))))

    def test_puerto_segun_el_orden_de_mandos(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        pads = [PAD2, PAD]
        bindings = {PAD2.uid: pad_bindings(PAD2), PAD.uid: pad_bindings(PAD, LEARNED)}
        result = adapter.write_pads(pads, bindings)[0]
        text = result.path.read_text(encoding="utf-8")
        horipad = text.split("[Device 15]")[1]
        wireless = text.split("[Device 14]")[1].split("[Device 15]")[0]
        # HORIPAD es el jugador 1
        self.assertIn("0x01020000, 0, 33", horipad)
        # El segundo mando de la lista va al puerto 1
        self.assertIn("0x00040001, 1, 29, 65536, 0, 0, 0, 0, 1", wireless)
        self.assertNotIn("0x00040001, 0, 29", wireless)

    def test_mando_desconocido_no_se_escribe(self):
        otro = PadInfo(uid="hid:2", kind="hid", name="Mando Nuevo", slot=2,
                       buttons=12, driver="dinput")
        adapter = PCSX2Adapter(self.install, devices=[])
        results = adapter.write_pads([otro], {otro.uid: pad_bindings(otro)})
        self.assertEqual(results, [])
        self.assertEqual(len(adapter.skipped), 1)
        self.assertIn("abre PCSX2 una vez", adapter.skipped[0])

    def test_dpad_por_hat_usa_uid_pov(self):
        pad = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad", slot=1,
                      buttons=16, has_hat=True, driver="dinput")
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([pad], {pad.uid: pad_bindings(pad)})[0]
        text = result.path.read_text(encoding="utf-8")
        # D-pad: direccion | POV | 0, comandos 20/22/23/21
        self.assertIn("0x03100000, 0, 20", text)   # arriba
        self.assertIn("0x05100000, 0, 22", text)   # abajo
        self.assertIn("0x06100000, 0, 23", text)   # izquierda
        self.assertIn("0x04100000, 0, 21", text)   # derecha
        self.assertEqual(adapter.skipped, [])

    def test_segunda_escritura_conserva_el_prefijo_de_boton(self):
        pad = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad", slot=1,
                      buttons=16, has_hat=True, driver="dinput")
        adapter = PCSX2Adapter(self.install, devices=[])
        adapter.write_pads([pad], {pad.uid: pad_bindings(pad, LEARNED)})
        text = self.cfg.read_text(encoding="utf-8")
        # El D-pad ya escrito (0x031...) no debe cambiar el prefijo del boton.
        self.assertIn("0x00040000, 0, 31", text)
        self.assertNotIn("0x03100001", text)
        # Segunda pasada: no cambia nada y no reescribe el archivo.
        self.assertEqual(
            adapter.write_pads([pad], {pad.uid: pad_bindings(pad, LEARNED)}), [])

    def test_start_y_select_salen_del_orden_directinput(self):
        pad = PadInfo(uid="hid:1", kind="hid", name="Wireless Gamepad", slot=1,
                      buttons=16, has_hat=True, driver="dinput")
        aprendido = {"a": Binding("btn", 1), "b": Binding("btn", 0),
                     "x": Binding("btn", 3), "y": Binding("btn", 2)}
        adapter = PCSX2Adapter(self.install, devices=[])
        adapter.write_pads([pad], {pad.uid: pad_bindings(pad, aprendido)})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("0x00040009, 0, 19", text)   # Start
        self.assertIn("0x00040008, 0, 16", text)   # Select
        self.assertIn("0x00040004, 0, 26", text)   # L1
        self.assertIn("0x00040005, 0, 27", text)   # R1

    def test_palanca_izquierda(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        # Eje 0 = X: derecha 33, izquierda 35. Eje 1 = Y: abajo 34, arriba 32.
        self.assertIn("0x01020000, 0, 33, 87183", text)
        self.assertIn("0x02020000, 0, 35, 87183", text)
        self.assertIn("0x01020001, 0, 34, 87183", text)
        self.assertIn("0x02020001, 0, 32, 87183", text)

    def test_palanca_derecha(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        text = result.path.read_text(encoding="utf-8")
        # Eje 2 = X derecha: derecha 37, izquierda 39. Eje 3 = Y: abajo 36, arriba 38.
        self.assertIn("0x01020002, 0, 37, 87183", text)
        self.assertIn("0x02020002, 0, 39, 87183", text)
        self.assertIn("0x01020003, 0, 36, 87183", text)
        self.assertIn("0x02020003, 0, 38, 87183", text)

    def test_crea_apartado_para_el_segundo_mando_igual(self):
        """El jugador 2 tiene que ir a su propio aparato, no al del jugador 1."""
        gui_a = "EAC70420-9DFE-11EF-8002-444553540000"
        gui_b = "279056B0-E347-11F1-8004-444553540000"
        modelo = "2009057E-0000-0000-0000-504944564944"
        self.cfg.write_text(GUID_INI.format(gui=gui_a, pid=modelo), encoding="cp1252")
        uno = PAD
        dos = PadInfo(uid="hid:2", kind="hid", name="Wireless Gamepad",
                      vendor_id=0x057E, product_id=0x2009, slot=2, buttons=16,
                      axes=5, driver="dinput", model_key="hid:prueba")
        devices = [
            DInputDevice(0, "Wireless Gamepad", "Wireless Gamepad", 0x057E,
                         0x2009, gui_a, modelo),
            DInputDevice(1, "Wireless Gamepad", "Wireless Gamepad", 0x057E,
                         0x2009, gui_b, modelo),
        ]
        adapter = PCSX2Adapter(self.install, devices=devices)
        adapter.write_pads(
            [uno, dos],
            {uno.uid: pad_bindings(uno, LEARNED), dos.uid: pad_bindings(dos, LEARNED)})
        text = self.cfg.read_text(encoding="cp1252")
        # El jugador 1 sigue en su aparato, y el jugador 2 gana uno nuevo.
        self.assertIn(f"Instance ID={gui_a}", text)
        self.assertIn(f"Instance ID={gui_b}", text)
        segunda = text.split(f"Instance ID={gui_b}")[1]
        self.assertIn("0x00040001, 1, 29", segunda)
        self.assertEqual(text.count("Display Name=DX Wireless Gamepad"), 2)
        self.assertTrue(any("creado" in n for n in adapter.notes))

    def test_permite_botones_repetidos_entre_dos_mandos_iguales(self):
        """Con Multiple Bindings=0, LilyPad borra el boton del otro puerto."""
        adapter = PCSX2Adapter(self.install, devices=[])
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("Multiple Bindings=1", text)
        self.assertTrue(any("Multiple Bindings" in n for n in adapter.notes))
        # La segunda pasada no cambia nada.
        self.assertEqual(
            adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)}), [])

    def test_no_deja_linea_en_blanco_antes_del_apartado_nuevo(self):
        """LilyPad deja de leer el archivo en una linea vacia.

        Con una linea en blanco delante, el apartado del segundo mando no se
        leia y el jugador 2 se quedaba sin mando.
        """
        gui = "EAC70420-9DFE-11EF-8002-444553540000"
        modelo = "2009057E-0000-0000-0000-504944564944"
        self.cfg.write_text(GUID_INI.format(gui=gui, pid=modelo),
                            encoding="cp1252")
        devices = [DInputDevice(0, "Wireless Gamepad", "Wireless Gamepad",
                                0x057E, 0x2009, gui, modelo)]
        adapter = PCSX2Adapter(self.install, devices=devices)
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        text = self.cfg.read_text(encoding="cp1252")
        self.assertNotIn("\n\n", text)
        self.assertIn("Type=3\nBinding 0=", text)

    def test_reutiliza_el_apartado_si_el_guid_cambia(self):
        """Al reconectar cambia el GUID: se corrige el apartado, no se duplica."""
        gui_viejo = "EAC70420-9DFE-11EF-8002-444553540000"
        gui_nuevo = "279056B0-E347-11F1-8004-444553540000"
        modelo = "2009057E-0000-0000-0000-504944564944"
        self.cfg.write_text(GUID_INI.format(gui=gui_viejo, pid=modelo),
                            encoding="cp1252")
        devices = [DInputDevice(0, "Wireless Gamepad", "Wireless Gamepad",
                                0x057E, 0x2009, gui_nuevo, modelo)]
        adapter = PCSX2Adapter(self.install, devices=devices)
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        text = self.cfg.read_text(encoding="cp1252")
        self.assertIn(f"Instance ID={gui_nuevo}", text)
        self.assertNotIn(gui_viejo, text)
        self.assertEqual(text.count("Display Name=DX Wireless Gamepad"), 1)

    def test_lee_y_escribe_en_ansi(self):
        """Los acentos de los nombres de otros mandos no se pueden perder."""
        self.cfg.write_text(INI.replace("DX HORIPAD S", "DX Dispositivo portátil"),
                            encoding="cp1252")
        adapter = PCSX2Adapter(self.install, devices=[])
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        text = self.cfg.read_text(encoding="cp1252")
        self.assertIn("DX Dispositivo portátil", text)
        self.assertEqual(self.cfg.read_bytes().count(b"\xe1"), 1)

    def test_quita_el_mapeo_de_un_tercer_mando(self):
        """Un mando que no juega no puede mover un puerto a la vez."""
        adapter = PCSX2Adapter(self.install, devices=[])
        adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        text = self.cfg.read_text(encoding="utf-8")
        horipad = text.split("[Device 15]")[1]
        self.assertNotIn("Binding", horipad)
        self.assertTrue(any("Quitado el mapeo" in n for n in adapter.notes))

    def test_no_escribe_si_pcsx2_esta_abierto(self):
        """Al cerrar, PCSX2 guarda su PAD.ini y perderia el mapeo nuevo."""
        from unittest.mock import patch

        adapter = PCSX2Adapter(self.install, devices=[])
        with patch("kinhan.emulators.base.process_running", return_value=True):
            results = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})
        self.assertEqual(results, [])
        self.assertIn("abierto", adapter.skipped[0])
        self.assertIn("[Device 14]", self.cfg.read_text(encoding="utf-8"))

    def test_copia_de_respaldo(self):
        adapter = PCSX2Adapter(self.install, devices=[])
        result = adapter.write_pads([PAD], {PAD.uid: pad_bindings(PAD, LEARNED)})[0]
        self.assertIsNotNone(result.backup)
        self.assertIn("[Device 14]", result.backup.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
