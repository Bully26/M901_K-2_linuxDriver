"""Low-level Linux hidraw transport for Holtek 04d9:fc5e (Redragon M901-2 / 2858)."""

from __future__ import annotations

import errno
import fcntl
import glob
import os
import time
from dataclasses import dataclass
from typing import Optional

VID = 0x04D9
PID = 0xFC5E

# Report ID -> exact HID Feature report length from the device's report descriptor
REPORT_LENGTHS = {
    0x02: 16,
    0x03: 64,
    0x04: 256,
    0x05: 1024,
    0x06: 2048,
}


def _ioc(direction: int, type_char: str, nr: int, size: int) -> int:
    return (direction << 30) | (size << 16) | (ord(type_char) << 8) | nr


def _hidiocsfeature(length: int) -> int:
    return _ioc(3, "H", 0x06, length)


def _hidiocgfeature(length: int) -> int:
    return _ioc(3, "H", 0x07, length)


class HidDeviceError(RuntimeError):
    """Raised on HID transport or permission errors."""


@dataclass
class HidrawDeviceInfo:
    path: str
    hid_name: str
    hid_phys: str
    is_vendor_interface: bool
    writable: bool
    error: str = ""


def _parse_uevent(uevent_path: str) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        with open(uevent_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    info[k] = v
    except OSError:
        pass
    return info


def _has_vendor_usage_page(report_desc_path: str) -> bool:
    """Return True if descriptor contains Usage Page 0xFFA0 (0x06 0xA0 0xFF)."""
    try:
        with open(report_desc_path, "rb") as f:
            desc = f.read()
        return b"\x06\xa0\xff" in desc
    except OSError:
        return False


def discover_devices(vid: int = VID, pid: int = PID) -> list[HidrawDeviceInfo]:
    """Enumerate matching /dev/hidraw* nodes, vendor interface first."""
    target_id = f":{vid:08X}:{pid:08X}".upper()
    results: list[HidrawDeviceInfo] = []

    for sys_dir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        node = os.path.basename(sys_dir)
        dev_path = f"/dev/{node}"
        uevent = _parse_uevent(os.path.join(sys_dir, "device", "uevent"))
        hid_id = uevent.get("HID_ID", "").upper()
        if not hid_id.endswith(target_id):
            continue
        is_vendor = _has_vendor_usage_page(os.path.join(sys_dir, "device", "report_descriptor"))
        writable = os.access(dev_path, os.R_OK | os.W_OK)
        err = "" if writable else f"Permission denied on {dev_path} (install 99-redragon-m901.rules)"
        results.append(
            HidrawDeviceInfo(
                path=dev_path,
                hid_name=uevent.get("HID_NAME", "USB Gaming Mouse"),
                hid_phys=uevent.get("HID_PHYS", ""),
                is_vendor_interface=is_vendor,
                writable=writable,
                error=err,
            )
        )

    results.sort(key=lambda d: (not d.is_vendor_interface, d.path))
    return results


def find_vendor_device_path() -> Optional[HidrawDeviceInfo]:
    for dev in discover_devices():
        if dev.is_vendor_interface:
            return dev
    return None


class RedragonHidDevice:
    """Direct Linux hidraw feature-report transport for Redragon M901-2 (04d9:fc5e)."""

    def __init__(self, device_path: Optional[str] = None) -> None:
        self.device_path = device_path
        self._fd: Optional[int] = None
        self.last_error: str = ""

    @property
    def is_open(self) -> bool:
        return self._fd is not None

    def open(self) -> bool:
        self.close()
        self.last_error = ""
        path = self.device_path
        if path is None:
            info = find_vendor_device_path()
            if info is None:
                self.last_error = "Redragon M901-2 (04d9:fc5e) not detected."
                return False
            path = info.path
            self.device_path = path

        try:
            self._fd = os.open(path, os.O_RDWR)
            return True
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                self.last_error = (
                    f"Permission denied opening {path}. "
                    "Install 99-redragon-m901.rules into /etc/udev/rules.d/ and replug mouse."
                )
            else:
                self.last_error = f"Failed to open {path}: {exc}"
            self._fd = None
            return False

    def close(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

    def __enter__(self) -> "RedragonHidDevice":
        if not self.open():
            raise HidDeviceError(self.last_error)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def send_feature(self, report_id: int, payload: bytes) -> None:
        if self._fd is None:
            raise HidDeviceError("Device is not open")
        length = REPORT_LENGTHS.get(report_id)
        if length is None:
            raise ValueError(f"Unsupported report_id 0x{report_id:02x}")
        if len(payload) > length:
            raise ValueError(f"Payload too large for report 0x{report_id:02x}: {len(payload)} > {length}")
        buf = bytearray(length)
        buf[: len(payload)] = payload
        buf[0] = report_id
        try:
            fcntl.ioctl(self._fd, _hidiocsfeature(length), buf)
        except OSError as exc:
            raise HidDeviceError(f"HIDIOCSFEATURE(0x{report_id:02x}) failed: {exc}") from exc

    def get_feature(self, report_id: int) -> bytes:
        if self._fd is None:
            raise HidDeviceError("Device is not open")
        length = REPORT_LENGTHS.get(report_id)
        if length is None:
            raise ValueError(f"Unsupported report_id 0x{report_id:02x}")
        buf = bytearray(length)
        buf[0] = report_id
        try:
            fcntl.ioctl(self._fd, _hidiocgfeature(length), buf)
        except OSError as exc:
            raise HidDeviceError(f"HIDIOCGFEATURE(0x{report_id:02x}) failed: {exc}") from exc
        return bytes(buf)

    @staticmethod
    def _pick_report_id(data_len: int) -> int:
        if data_len <= 8:
            return 0x02
        if data_len <= 56:
            return 0x03
        if data_len <= 248:
            return 0x04
        raise ValueError(f"Transfer length {data_len} exceeds max single report (248 bytes)")

    def read_memory(self, addr: int, length: int, delay_s: float = 0.012) -> bytes:
        """Read `length` bytes starting at flash/RAM `addr` using 0xF2."""
        report_id = self._pick_report_id(length)
        pkt = bytes([report_id, 0xF2, addr & 0xFF, (addr >> 8) & 0xFF, length])
        self.send_feature(report_id, pkt)
        time.sleep(delay_s)
        resp = self.get_feature(report_id)
        return resp[8 : 8 + length]

    def write_memory(self, addr: int, data: bytes, delay_s: float = 0.012) -> None:
        """Write `data` bytes starting at `addr` using 0xF3."""
        report_id = self._pick_report_id(len(data))
        pkt = bytearray(8 + len(data))
        pkt[0] = report_id
        pkt[1] = 0xF3
        pkt[2] = addr & 0xFF
        pkt[3] = (addr >> 8) & 0xFF
        pkt[4] = len(data)
        pkt[8:] = data
        self.send_feature(report_id, bytes(pkt))
        if delay_s > 0:
            time.sleep(delay_s)

    def set_config_lock(self, locked: bool) -> None:
        """0xF5 0x00 begins config transaction; 0xF5 0x01 ends/commits."""
        self.send_feature(0x02, bytes([0x02, 0xF5, 0x01 if locked else 0x00]))
        time.sleep(0.010)

    def send_commit_mask(self, mask: int) -> None:
        """0xF1 0x02 <mask> refreshes subsystem state on mouse."""
        self.send_feature(0x02, bytes([0x02, 0xF1, 0x02, mask & 0xFF]))
        time.sleep(0.012)

    def send_keymap_mode(self) -> None:
        """RDCfg.exe SendKeyMapMode: 02 F3 3E 00 02."""
        self.send_feature(0x02, bytes([0x02, 0xF3, 0x3E, 0x00, 0x02]))
        time.sleep(0.010)


def _cli() -> int:
    import argparse
    import json
    from .protocol import RedragonProtocol

    parser = argparse.ArgumentParser(description="Redragon M901-2 HID diagnostic CLI")
    parser.add_argument("--dump", action="store_true", help="Read and print current mouse state")
    parser.add_argument("--scan", action="store_true", help="List detected hidraw devices")
    args = parser.parse_args()

    if args.scan or not args.dump:
        devs = discover_devices()
        if not devs:
            print("No Redragon 04d9:fc5e devices found.")
        for d in devs:
            print(f"{d.path}: name={d.hid_name!r} vendor={d.is_vendor_interface} writable={d.writable} {d.error}")
        if not args.dump:
            return 0

    with RedragonHidDevice() as dev:
        proto = RedragonProtocol(dev)
        state = proto.read_all()
        print(json.dumps(state.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
