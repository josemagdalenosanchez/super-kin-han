"""Diagnostico: abre cada interfaz HID con limite de tiempo."""
from __future__ import annotations

import concurrent.futures as cf
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kinhan.pads.hidwin import HidDevice, enumerate_hid_paths  # noqa: E402


def open_device(path: str):
    start = time.time()
    device = HidDevice(path)
    return device, time.time() - start


def main() -> int:
    paths = enumerate_hid_paths()
    print(f"interfaces HID: {len(paths)}")
    for index, path in enumerate(paths, start=1):
        print(f"\n--- {index}/{len(paths)} {path}")
        with cf.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(open_device, path)
            try:
                device, seconds = future.result(timeout=3)
            except cf.TimeoutError:
                print("    NO RESPONDE en 3 s: se salta")
                pool.shutdown(wait=False)
                continue
            except OSError as exc:
                print(f"    no se pudo abrir: {exc}")
                continue
        print(f"    abierto en {seconds:.2f}s | {device.name!r} "
              f"| {device.vendor_id:04X}:{device.product_id:04X}")
        print(f"    uso {device.usage_page:02X}:{device.usage:02X} | "
              f"es mando: {device.is_pad} | botones: {device._max_usages} | "
              f"ejes: {device._values} | informe: {device.caps.InputReportByteLength} B")
        time.sleep(0.2)
        print(f"    estado: {device.state()}")
        device.close()
    print("\nfin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
