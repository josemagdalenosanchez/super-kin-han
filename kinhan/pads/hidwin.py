"""Lectura de mandos HID genericos con hid.dll de Windows (sin dependencias)."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading

from .model import BUTTON_PAGE, GENERIC_DESKTOP, HAT_USAGE, PadInfo, PadState
from .names import dinput_name

GENERIC_READ = 0x80000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
INFINITE = 0xFFFFFFFF
DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
HIDP_INPUT = 0
# Estados HID: el exito es 0x00110000, no 0.
HIDP_STATUS_SUCCESS = 0x00110000

hid = ctypes.WinDLL("hid")
setupapi = ctypes.WinDLL("setupapi")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

USAGE = ctypes.c_ushort  # wintypes no tiene USAGE en todas las versiones

GUID_DEVINTERFACE_HID = "{4D1E55B2-F16F-11CF-88CB-001111000030}"
PAD_USAGES = {0x04, 0x05, 0x08}  # joystick, gamepad, multi-axis
IS_64 = ctypes.sizeof(ctypes.c_void_p) == 8

# Algunos clones de Switch mandan el informe 0x30, pero su descriptor declara
# otro informe. Windows no sabe leerlos y aqui se leen a mano.
SWITCH_REPORT_ID = 0x30
# (byte, bit) del informe -> numero de boton que ve SDL y RetroArch.
# Comprobado pulsando cada boton en un Wireless Gamepad (2009:057E).
SWITCH_BUTTONS = {
    (3, 3): 0, (3, 2): 1, (3, 1): 2, (3, 0): 3,
    (4, 0): 4, (4, 1): 6, (4, 3): 7, (4, 2): 8,
    (5, 6): 9, (3, 6): 10,
    (5, 1): 11, (5, 0): 12, (5, 3): 13, (5, 2): 14,
}
# Este mando no manda nada al pulsar L3, R3 ni Home: no se pueden leer.
# clave del eje -> (byte donde empieza, si va en el nibble alto)
SWITCH_AXES = {"1:48": (6, False), "1:49": (7, True),
               "1:51": (9, False), "1:52": (10, True)}
SWITCH_CENTER = 2048


def _switch_axis(report: bytes, first: int, high: bool = False) -> int:
    """Eje de 12 bits del informe: dos bytes por eje, empezando en `first`."""
    low_byte = report[first]
    next_byte = report[first + 1]
    if high:
        raw = (low_byte >> 4) | (next_byte << 4)
    else:
        raw = low_byte | ((next_byte & 0x0F) << 8)
    return int((raw - SWITCH_CENTER) * 32767 / 2047)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> GUID:
    g = GUID()
    ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
    return g


class OVERLAPPED(ctypes.Structure):
    """Estructura de Windows para una lectura asincrona."""

    _fields_ = [
        ("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
        ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD),
        ("hEvent", wt.HANDLE),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID),
        ("Flags", wt.DWORD), ("Reserved", ctypes.c_void_p),
    ]


class SP_DEVICE_INTERFACE_DETAIL_DATA_W(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("DevicePath", ctypes.c_wchar * 512)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wt.ULONG), ("VendorID", wt.USHORT),
        ("ProductID", wt.USHORT), ("VersionNumber", wt.USHORT),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wt.USHORT), ("UsagePage", wt.USHORT),
        ("InputReportByteLength", wt.USHORT),
        ("OutputReportByteLength", wt.USHORT),
        ("FeatureReportByteLength", wt.USHORT),
        ("Reserved", wt.USHORT * 17),
        ("NumberLinkCollectionNodes", wt.USHORT),
        ("NumberInputButtonCaps", wt.USHORT),
        ("NumberInputValueCaps", wt.USHORT),
        ("NumberInputDataIndices", wt.USHORT),
        ("NumberOutputButtonCaps", wt.USHORT),
        ("NumberOutputValueCaps", wt.USHORT),
        ("NumberOutputDataIndices", wt.USHORT),
        ("NumberFeatureButtonCaps", wt.USHORT),
        ("NumberFeatureValueCaps", wt.USHORT),
        ("NumberFeatureDataIndices", wt.USHORT),
    ]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", USAGE), ("ReportID", ctypes.c_ubyte),
        ("IsAlias", ctypes.c_ubyte), ("BitField", wt.USHORT),
        ("LinkCollection", wt.USHORT), ("LinkUsage", USAGE),
        ("LinkUsagePage", USAGE), ("IsRange", ctypes.c_ubyte),
        ("IsStringRange", ctypes.c_ubyte), ("IsDesignatorRange", ctypes.c_ubyte),
        ("IsAbsolute", ctypes.c_ubyte), ("HasNull", ctypes.c_ubyte),
        ("Reserved", ctypes.c_ubyte), ("BitSize", wt.USHORT),
        ("ReportCount", wt.USHORT), ("Reserved2", wt.USHORT * 5),
        ("UnitsExp", wt.ULONG), ("Units", wt.ULONG),
        ("LogicalMin", ctypes.c_long), ("LogicalMax", ctypes.c_long),
        ("PhysicalMin", ctypes.c_long), ("PhysicalMax", ctypes.c_long),
        ("RangeTail", ctypes.c_ubyte * 16),
    ]


setupapi.SetupDiGetClassDevsW.restype = wt.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.restype = wt.BOOL
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wt.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W), wt.DWORD,
    ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wt.HANDLE]

kernel32.CreateFileW.restype = wt.HANDLE
kernel32.CreateFileW.argtypes = [
    wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.ReadFile.argtypes = [
    wt.HANDLE, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.c_void_p]
kernel32.CreateEventW.restype = wt.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
kernel32.WaitForSingleObject.restype = wt.DWORD
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.GetOverlappedResult.restype = wt.BOOL
kernel32.GetOverlappedResult.argtypes = [
    wt.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wt.DWORD), wt.BOOL]
kernel32.ResetEvent.argtypes = [wt.HANDLE]
try:
    kernel32.CancelIoEx.argtypes = [wt.HANDLE, ctypes.c_void_p]
    kernel32.CancelIoEx.restype = wt.BOOL
except AttributeError:  # Windows XP no tiene CancelIoEx
    pass
try:
    kernel32.CancelSynchronousIo.argtypes = [wt.HANDLE]
    kernel32.CancelSynchronousIo.restype = wt.BOOL
    kernel32.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    kernel32.OpenThread.restype = wt.HANDLE
except AttributeError:  # Windows XP no tiene CancelSynchronousIo
    kernel32.CancelSynchronousIo = None
    kernel32.OpenThread = None

THREAD_TERMINATE = 0x0001
THREAD_SUSPEND_RESUME = 0x0002

hid.HidD_GetAttributes.argtypes = [wt.HANDLE, ctypes.POINTER(HIDD_ATTRIBUTES)]
hid.HidD_GetPreparsedData.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
hid.HidD_GetProductString.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
hid.HidD_GetSerialNumberString.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.ULONG]
hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidP_GetCaps.restype = ctypes.c_long
hid.HidP_GetValueCaps.argtypes = [
    ctypes.c_int, ctypes.POINTER(HIDP_VALUE_CAPS), ctypes.POINTER(wt.USHORT), ctypes.c_void_p]
hid.HidP_MaxUsageListLength.argtypes = [ctypes.c_int, USAGE, ctypes.c_void_p]
hid.HidP_MaxUsageListLength.restype = wt.ULONG
hid.HidP_GetUsages.argtypes = [
    ctypes.c_int, USAGE, wt.USHORT, ctypes.POINTER(USAGE),
    ctypes.POINTER(wt.ULONG), ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]
hid.HidP_GetUsageValue.argtypes = [
    ctypes.c_int, USAGE, wt.USHORT, USAGE, ctypes.POINTER(wt.ULONG),
    ctypes.c_void_p, ctypes.c_void_p, wt.ULONG]
hid.HidP_GetUsageValue.restype = ctypes.c_long


def _usage_range(cap) -> tuple[int, int]:
    """UsageMin y UsageMax de una capacidad (rango o valor unico)."""
    tail = bytes(cap.RangeTail)
    low = int.from_bytes(tail[0:2], "little")
    if cap.IsRange:
        high = int.from_bytes(tail[2:4], "little")
        if high < low or high - low > 64:
            high = low
        return low, high
    return low, low


def _wide_buffer(text_fn, handle, size: int = 260) -> str:
    buf = ctypes.create_unicode_buffer(size)
    if text_fn(handle, ctypes.cast(buf, ctypes.c_void_p), size * 2):
        return buf.value.strip()
    return ""


def enumerate_hid_paths() -> list[str]:
    """Devuelve la ruta de cada interfaz HID presente."""
    guid = _guid(GUID_DEVINTERFACE_HID)
    info = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if info == wt.HANDLE(-1).value or not info:
        return []
    paths: list[str] = []
    try:
        index = 0
        while True:
            did = SP_DEVICE_INTERFACE_DATA()
            did.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                    info, None, ctypes.byref(guid), index, ctypes.byref(did)):
                break
            index += 1
            detail = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
            detail.cbSize = 8 if IS_64 else 6
            needed = wt.DWORD(0)
            ok = setupapi.SetupDiGetDeviceInterfaceDetailW(
                info, ctypes.byref(did), ctypes.byref(detail),
                ctypes.sizeof(detail), ctypes.byref(needed), None)
            if not ok:
                detail = SP_DEVICE_INTERFACE_DETAIL_DATA_W()
                setupapi.SetupDiGetDeviceInterfaceDetailW(
                    info, ctypes.byref(did), None, 0, ctypes.byref(needed), None)
                buf = (ctypes.c_ubyte * needed.value)()
                detail = ctypes.cast(buf, ctypes.POINTER(SP_DEVICE_INTERFACE_DETAIL_DATA_W)).contents
                detail.cbSize = 8 if IS_64 else 6
                ok = setupapi.SetupDiGetDeviceInterfaceDetailW(
                    info, ctypes.byref(did), ctypes.byref(detail),
                    needed.value, ctypes.byref(needed), None)
                if not ok:
                    continue
            if detail.DevicePath:
                paths.append(detail.DevicePath)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)
    return paths


class HidDevice:
    """Un mando HID abierto, con hilo de lectura."""

    def __init__(self, path: str) -> None:
        self.path = path
        # Lectura asincrona: varios mandos (clones de Switch) no entregan
        # pulsaciones a una lectura bloqueante.
        self.handle = kernel32.CreateFileW(
            path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
            None, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, None)
        if self.handle in (None, wt.HANDLE(-1).value):
            raise OSError(f"no se puede abrir {path}")
        self.vendor_id = 0
        self.product_id = 0
        self.name = ""
        self.serial = ""
        self.caps = HIDP_CAPS()
        self._preparsed = ctypes.c_void_p()
        # (informe, link, usage, lmin, lmax, is_hat)
        self._values: list[tuple[int, int, int, int, int, int]] = []
        self._button_links: list[tuple[int, int]] = []  # (informe, link)
        self._report_ids: set[int] = set()  # numeros de informe distintos de cero
        self._max_usages = 0
        self._state = PadState()
        self._lock = threading.Lock()
        self._running = True
        self._thread: threading.Thread | None = None
        self._read_identity()
        # Solo se lee si es un mando. Leer otros equipos puede bloquear el driver.
        if self.is_pad and self.caps.InputReportByteLength > 0:
            self._thread = threading.Thread(target=self._reader, daemon=True,
                                            name=f"hid-{self.product_id:04x}")
            self._thread.start()

    def _read_identity(self) -> None:
        attr = HIDD_ATTRIBUTES()
        attr.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
        if hid.HidD_GetAttributes(self.handle, ctypes.byref(attr)):
            self.vendor_id = attr.VendorID
            self.product_id = attr.ProductID
        self.name = _wide_buffer(hid.HidD_GetProductString, self.handle)
        self.serial = _wide_buffer(hid.HidD_GetSerialNumberString, self.handle)
        if not hid.HidD_GetPreparsedData(self.handle, ctypes.byref(self._preparsed)):
            raise OSError("HidD_GetPreparsedData fallo")
        hid.HidP_GetCaps(self._preparsed, ctypes.byref(self.caps))
        self._read_caps()
        self.name = dinput_name(self.vendor_id, self.product_id) or self.name

    def _read_caps(self) -> None:
        count = wt.USHORT(self.caps.NumberInputValueCaps)
        if count.value:
            arr = (HIDP_VALUE_CAPS * count.value)()
            status = hid.HidP_GetValueCaps(HIDP_INPUT, arr, ctypes.byref(count), self._preparsed)
            if status == HIDP_STATUS_SUCCESS:
                for cap in arr[: count.value]:
                    low, high = _usage_range(cap)
                    for usage in range(low, high + 1):
                        self._add_value_cap(cap, usage)
        self._max_usages = hid.HidP_MaxUsageListLength(
            HIDP_INPUT, BUTTON_PAGE, self._preparsed) or 64

    def _add_value_cap(self, cap: HIDP_VALUE_CAPS, usage: int) -> None:
        if cap.UsagePage != GENERIC_DESKTOP:
            return
        if cap.ReportID:
            self._report_ids.add(int(cap.ReportID))
        pair = (int(cap.ReportID), int(cap.LinkCollection))
        if pair not in self._button_links:
            self._button_links.append(pair)
        is_hat = usage == HAT_USAGE
        self._values.append(
            (int(cap.ReportID), cap.LinkCollection, usage,
             cap.LogicalMin, cap.LogicalMax, int(is_hat)))

    @property
    def has_hat(self) -> bool:
        return any(is_hat for _rid, _link, _usage, _lo, _hi, is_hat in self._values)

    @property
    def usage_page(self) -> int:
        return self.caps.UsagePage

    @property
    def usage(self) -> int:
        return self.caps.Usage

    @property
    def is_pad(self) -> bool:
        return self.usage_page == GENERIC_DESKTOP and self.usage in PAD_USAGES

    @property
    def button_count(self) -> int:
        return int(self.caps.NumberInputButtonCaps and self._max_usages) or 0

    @property
    def alive(self) -> bool:
        if not self._running:
            return False
        return self._thread is None or self._thread.is_alive()

    def _reader(self) -> None:
        length = max(int(self.caps.InputReportByteLength), 8)
        buf = ctypes.create_string_buffer(length)
        read = wt.DWORD(0)
        event = kernel32.CreateEventW(None, True, False, None)
        overlap = OVERLAPPED()
        overlap.hEvent = event
        try:
            while self._running:
                ctypes.set_last_error(0)
                ok = kernel32.ReadFile(self.handle, buf, length,
                                       ctypes.byref(read), ctypes.byref(overlap))
                if not ok:
                    if ctypes.get_last_error() != ERROR_IO_PENDING:
                        break
                    if kernel32.WaitForSingleObject(event, INFINITE) != WAIT_OBJECT_0:
                        break
                    if not kernel32.GetOverlappedResult(
                            self.handle, ctypes.byref(overlap),
                            ctypes.byref(read), False):
                        break
                kernel32.ResetEvent(event)
                if read.value == 0:
                    continue
                try:
                    self._parse(buf.raw[: read.value])
                except Exception:  # un informe raro no debe parar la lectura
                    continue
        finally:
            self._running = False
            if event:
                kernel32.CloseHandle(event)

    def _report_id(self, report: bytes) -> int | None:
        """Numero de informe del paquete, o None si el paquete no es de este mando.

        Muchos mandos empiezan el paquete con un numero de informe. Si se pide
        el informe 0 a un mando asi, Windows no devuelve ningun boton.
        """
        if not self._report_ids:
            return 0
        if not report or report[0] not in self._report_ids:
            return None
        return report[0]

    def _buttons(self, report: bytes, report_id: int) -> set[int]:
        size = max(int(self._max_usages), 1)
        usages = (USAGE * size)()
        found: set[int] = set()
        links = sorted({link for cap_id, link in self._button_links
                        if cap_id == report_id}) or [0]
        for link in links:
            length = wt.ULONG(size)
            status = hid.HidP_GetUsages(
                HIDP_INPUT, BUTTON_PAGE, link, usages, ctypes.byref(length),
                self._preparsed, ctypes.c_char_p(report), len(report))
            if status != HIDP_STATUS_SUCCESS:
                continue
            for i in range(min(int(length.value), size)):
                usage = int(usages[i])
                if usage > 0:
                    found.add(usage - 1)
        return found

    def _parse_switch(self, report: bytes) -> None:
        """Informe 0x30 de los clones de Switch: botones y palancas a mano."""
        if len(report) < 12:
            return
        buttons = {index for (byte, bit), index in SWITCH_BUTTONS.items()
                   if report[byte] >> bit & 1}
        axes = {key: _switch_axis(report, first, high)
                for key, (first, high) in SWITCH_AXES.items()}
        with self._lock:
            self._state = PadState(buttons=frozenset(buttons), axes=axes,
                                   hats={}, packet=report[1])

    def _parse(self, report: bytes) -> None:
        report_id = self._report_id(report)
        if report_id is None:
            if report and report[0] == SWITCH_REPORT_ID:
                self._parse_switch(report)
            return
        buttons = self._buttons(report, report_id)
        axes: dict = {}
        hats: dict = {}
        for cap_id, link, usage, lmin, lmax, is_hat in self._values:
            if cap_id != report_id:
                continue
            value = wt.ULONG(0)
            status = hid.HidP_GetUsageValue(
                HIDP_INPUT, GENERIC_DESKTOP, link, usage, ctypes.byref(value),
                self._preparsed, ctypes.c_char_p(report), len(report))
            if status != HIDP_STATUS_SUCCESS:
                continue
            key = f"{GENERIC_DESKTOP}:{usage}"
            raw = int(value.value)
            if is_hat:
                hats[key] = -1 if raw > 7 else raw
            else:
                span = (lmax - lmin) or 1
                axes[key] = int((raw - lmin) * 65535 / span) - 32768
        packet = int.from_bytes(report[-2:], "little")
        with self._lock:
            self._state = PadState(
                buttons=frozenset(buttons), axes=axes, hats=hats, packet=packet)

    def state(self) -> PadState:
        with self._lock:
            return self._state

    def _cancel_reader(self) -> None:
        """Corta el ReadFile que espera en el hilo de lectura.

        CancelIoEx solo cancela la entrada del hilo que llama, asi que aqui no
        sirve. Sin cancelar, CloseHandle deja el driver del mando con una
        lectura pendiente y otros programas (el frontend, DirectInput) se
        quedan sin recibir los botones hasta reiniciar el PC.
        """
        thread = self._thread
        if thread is None or not thread.is_alive():
            return
        cancel = getattr(kernel32, "CancelSynchronousIo", None)
        open_thread = getattr(kernel32, "OpenThread", None)
        if cancel is None or open_thread is None:
            return
        try:
            handle = open_thread(THREAD_TERMINATE | THREAD_SUSPEND_RESUME,
                                 False, thread.native_id)
        except Exception:
            return
        if not handle:
            return
        try:
            cancel(handle)
            thread.join(timeout=1.0)
        except Exception:
            pass
        finally:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass

    def close(self) -> None:
        self._running = False
        try:
            # Cancela la lectura asincrona desde este hilo; el hilo lector
            # se despierta y sale sin dejar nada pendiente en el driver.
            kernel32.CancelIoEx(self.handle, None)
        except Exception:
            pass
        self._cancel_reader()
        try:
            kernel32.CloseHandle(self.handle)
        except Exception:
            pass
        try:
            if self._preparsed:
                hid.HidD_FreePreparsedData(self._preparsed)
                self._preparsed = ctypes.c_void_p()
        except Exception:
            pass


def open_device(path: str, timeout: float = 2.0) -> HidDevice:
    """Abre un dispositivo con limite de tiempo.

    Un driver puede bloquear CreateFile. En ese caso se sigue sin el.
    """
    box: dict = {}

    def target() -> None:
        try:
            box["device"] = HidDevice(path)
        except OSError as exc:
            box["error"] = exc
        except Exception as exc:  # noqa: BLE001 - un driver raro no debe parar todo
            box["error"] = OSError(str(exc))

    worker = threading.Thread(target=target, daemon=True, name="hid-open")
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise OSError(f"no responde en {timeout:.0f} s")
    if "device" in box:
        return box["device"]
    raise box.get("error") or OSError("no se pudo abrir")


class HidSource:
    """Todos los mandos HID conectados, con reconexion automatica."""

    def __init__(self) -> None:
        self._devices: dict[str, HidDevice] = {}
        self._blocked: set[str] = set()
        self.errors: list[str] = []

    def scan(self) -> list[PadInfo]:
        self.errors = []
        seen: set[str] = set()
        pads: list[PadInfo] = []
        denied = 0
        for path in enumerate_hid_paths():
            if path in self._blocked:
                continue
            device = self._devices.get(path)
            if device is None:
                try:
                    device = open_device(path)
                except OSError as exc:
                    if "no responde" in str(exc):
                        self._blocked.add(path)
                        self.errors.append("un dispositivo HID no responde; se ignora")
                    else:
                        denied += 1
                    continue
                if not device.is_pad:
                    device.close()
                    continue
                self._devices[path] = device
            if not device.alive:
                device.close()
                self._devices.pop(path, None)
                continue
            seen.add(path)
            pads.append(self._info(path, device))
        for path in list(self._devices):
            if path not in seen:
                self._devices.pop(path).close()
        if denied:
            self.errors.append(
                f"{denied} interfaces HID no accesibles (teclado, raton o touchpad)")
        pads.sort(key=lambda p: (p.name.lower(), p.path))
        for index, pad in enumerate(pads, start=1):
            pads[index - 1] = PadInfo(**{**pad.__dict__, "slot": index})
        return pads

    def _info(self, path: str, device: HidDevice) -> PadInfo:
        return PadInfo(
            uid=f"hid:{path}",
            kind="hid",
            name=device.name or "Mando HID sin nombre",
            vendor_id=device.vendor_id,
            product_id=device.product_id,
            serial=device.serial,
            buttons=int(device._max_usages),
            axes=len(device._values),
            has_hat=device.has_hat,
            driver="dinput",
            path=path,
            model_key=f"hid:{device.vendor_id:04x}:{device.product_id:04x}:{device.name.lower()}",
        )

    def state(self, info: PadInfo) -> PadState | None:
        device = self._devices.get(info.path)
        if device is None or not device.alive:
            return None
        return device.state()

    def close(self) -> None:
        for device in self._devices.values():
            device.close()
        self._devices.clear()
