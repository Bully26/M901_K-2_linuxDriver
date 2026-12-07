"""Protocol definitions, memory layout, and encoders/decoders for Redragon M901-2 (2858, 04d9:fc5e)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .hid_device import RedragonHidDevice

# Flash/RAM profile base addresses (profiles 0..4)
PROFILE_BASES = (0x0040, 0x0100, 0x01B0, 0x0260, 0x0310)
PROFILE_COUNT = 5

ADDR_SCROLL_SPEED = 0x0020  # 10 bytes (2 bytes per profile)
ADDR_ACTIVE_PROFILE = 0x002C  # 1 byte (0..4)
ADDR_POLLRATE_LO = 0x0032  # profiles 0..2 (6 bytes)
ADDR_POLLRATE_HI = 0x0038  # profiles 3..4 (4 bytes)
ADDR_LED_BASE = 0x0449  # 7 bytes at 0x0449 + profile * 8
ADDR_MACRO_BASE = 0x0478  # 200 bytes (0xC8) per macro slot
MACRO_SLOT_SIZE = 0xC8
MAX_MACRO_EVENTS = 66  # 66 * 3 = 198 <= 200

# PMW3327 (0x0CFF) hardware DPI byte table (61 entries for indices 1..61)
DPI_BYTE_TABLE = (
    4, 6, 9, 11, 13, 15, 18, 20, 22, 24,
    27, 29, 31, 33, 36, 38, 40, 43, 45, 47,
    49, 52, 54, 56, 58, 61, 63, 65, 67, 70,
    72, 74, 77, 79, 81, 83, 86, 88, 90, 92,
    95, 97, 99, 102, 104, 106, 108, 111, 113, 115,
    117, 120, 122, 124, 127, 129, 131, 133, 135, 138,
    140,
)

POLL_RATES = {
    1000: 0x01,
    500: 0x02,
    250: 0x04,
    125: 0x08,
}
POLL_BYTE_TO_HZ = {v: k for k, v in POLL_RATES.items()}

# LED modes for 2858 (UI index -> (name, hw_mode, hw_param))
LED_MODES = {
    0: ("Breathing", 0x01, 0x04),
    1: ("Rainbow", 0x01, 0x08),
    2: ("Full Lighted", 0x01, 0x02),
    3: ("Wave", 0x02, 0x00),
    4: ("Go Without Trace", 0x06, 0x00),
    5: ("Reactive", 0x07, 0x00),
    6: ("Flash", 0x01, 0x10),
    7: ("Off", 0x00, 0x00),
    8: ("7 Color Breathing", 0x02, 0x03),
}

# Active button indices in .prof and their hardware slot indices for 2858
# Top view: 0..6, 40, 41; Side view (12 thumb buttons): 20..31
BUTTON_SLOTS_2858: list[tuple[int, int, str, str]] = [
    # (prof_btn_id, hw_slot, view, label)
    (0, 0, "top", "1 - Left Click"),
    (1, 1, "top", "2 - Right Click"),
    (2, 2, "top", "3 - Middle Click"),
    (3, 3, "top", "4 - Fire Key"),
    (4, 4, "top", "5 - DPI -"),
    (5, 5, "top", "6 - DPI +"),
    (6, 6, "top", "7 - Mode / Top"),
    (40, 22, "top", "Scroll Up"),
    (41, 23, "top", "Scroll Down"),
    (20, 7, "side", "Side 1"),
    (21, 8, "side", "Side 2"),
    (22, 9, "side", "Side 3"),
    (23, 10, "side", "Side 4"),
    (24, 11, "side", "Side 5"),
    (25, 12, "side", "Side 6"),
    (26, 13, "side", "Side 7"),
    (27, 14, "side", "Side 8"),
    (28, 15, "side", "Side 9"),
    (29, 16, "side", "Side 10"),
    (30, 17, "side", "Side 11"),
    (31, 18, "side", "Side 12"),
]

# Simple 4-byte function codes from RDCfg.exe table at 0x4a4860
# fun_id -> (label, 4 bytes)
SIMPLE_FUNCTION_TABLE: dict[int, tuple[str, tuple[int, int, int, int]]] = {
    1: ("Left Click", (0x81, 0x00, 0x00, 0x00)),
    2: ("Right Click", (0x82, 0x00, 0x00, 0x00)),
    3: ("Middle Click", (0x83, 0x00, 0x00, 0x00)),
    4: ("Forward", (0x85, 0x00, 0x00, 0x00)),
    5: ("Backward", (0x84, 0x00, 0x00, 0x00)),
    13: ("Double Click", (0x30, 0x00, 0x00, 0x00)),
    16: ("Disable", (0x00, 0x00, 0x00, 0x00)),
    17: ("Cut (Ctrl+X)", (0x8F, 0x01, 0x1B, 0x00)),
    18: ("Copy (Ctrl+C)", (0x8F, 0x01, 0x06, 0x00)),
    19: ("Paste (Ctrl+V)", (0x8F, 0x01, 0x19, 0x00)),
    20: ("Select All (Ctrl+A)", (0x8F, 0x01, 0x04, 0x00)),
    21: ("Find (Ctrl+F)", (0x8F, 0x01, 0x09, 0x00)),
    22: ("New (Ctrl+N)", (0x8F, 0x01, 0x11, 0x00)),
    23: ("Print (Ctrl+P)", (0x8F, 0x01, 0x13, 0x00)),
    24: ("Save (Ctrl+S)", (0x8F, 0x01, 0x16, 0x00)),
    25: ("Switch Window (Alt+Tab)", (0x8F, 0x04, 0x2B, 0x00)),
    26: ("Close Window (Alt+F4)", (0x8F, 0x04, 0x3D, 0x00)),
    27: ("Explorer (Win+E)", (0x8F, 0x08, 0x08, 0x00)),
    28: ("Run (Win+R)", (0x8F, 0x08, 0x15, 0x00)),
    29: ("Show Desktop (Win+D)", (0x8F, 0x08, 0x07, 0x00)),
    30: ("Lock Screen (Win+L)", (0x8F, 0x08, 0x0F, 0x00)),
    31: ("Switch Profile 1", (0x8E, 0x01, 0xFF, 0x1F)),
    32: ("Switch Profile 2", (0x8E, 0x01, 0xFF, 0x20)),
    33: ("Switch Profile 3", (0x8E, 0x01, 0xFF, 0x21)),
    34: ("Switch Profile 4", (0x8E, 0x01, 0xFF, 0x22)),
    35: ("Switch Profile 5", (0x8E, 0x01, 0xFF, 0x23)),
    36: ("Next Profile", (0x8E, 0x01, 0xFF, 0x24)),
    37: ("Previous Profile", (0x8E, 0x01, 0xFF, 0x25)),
    39: ("Media Next Track", (0x8E, 0x01, 0xB5, 0x00)),
    40: ("Media Previous Track", (0x8E, 0x01, 0xB6, 0x00)),
    41: ("Media Stop", (0x8E, 0x01, 0xB7, 0x00)),
    42: ("Media Play/Pause", (0x8E, 0x01, 0xCD, 0x00)),
    43: ("Volume Up", (0x8E, 0x01, 0xE9, 0x00)),
    44: ("Volume Down", (0x8E, 0x01, 0xEA, 0x00)),
    45: ("Mute", (0x8E, 0x01, 0xE2, 0x00)),
    46: ("Media Player", (0x8E, 0x01, 0x83, 0x01)),
    47: ("Three Click", (0x88, 0x00, 0x00, 0x00)),
    48: ("DPI -", (0x8A, 0x00, 0x00, 0x00)),
    49: ("DPI +", (0x89, 0x00, 0x00, 0x00)),
    50: ("DPI Cycle", (0x97, 0x00, 0x00, 0x00)),
    51: ("DPI On/Off", (0x98, 0x00, 0x00, 0x00)),
    52: ("Scroll Up", (0x8B, 0x00, 0x00, 0x00)),
    53: ("Scroll Down", (0x8C, 0x00, 0x00, 0x00)),
    54: ("Profile Switch", (0x9B, 0x04, 0x00, 0x00)),
    57: ("Polling Rate Switch", (0x94, 0x00, 0x00, 0x00)),
    58: ("LED Mode Switch", (0x95, 0x00, 0x00, 0x00)),
    59: ("Mode Switch", (0x8D, 0x00, 0x00, 0x00)),
}

# App scancode <-> USB HID Usage Page 0x07 (from RDCfg.exe 0x49d3e0..0x49d720)
APP_TO_HID_KEY: dict[int, int] = {
    0x1E: 0x04, 0x30: 0x05, 0x2E: 0x06, 0x20: 0x07, 0x12: 0x08, 0x21: 0x09,
    0x22: 0x0A, 0x23: 0x0B, 0x17: 0x0C, 0x24: 0x0D, 0x25: 0x0E, 0x26: 0x0F,
    0x32: 0x10, 0x31: 0x11, 0x18: 0x12, 0x19: 0x13, 0x10: 0x14, 0x13: 0x15,
    0x1F: 0x16, 0x14: 0x17, 0x16: 0x18, 0x2F: 0x19, 0x11: 0x1A, 0x2D: 0x1B,
    0x15: 0x1C, 0x2C: 0x1D, 0x02: 0x1E, 0x03: 0x1F, 0x04: 0x20, 0x05: 0x21,
    0x06: 0x22, 0x07: 0x23, 0x08: 0x24, 0x09: 0x25, 0x0A: 0x26, 0x0B: 0x27,
    0x1C: 0x28, 0x01: 0x29, 0x0E: 0x2A, 0x0F: 0x2B, 0x39: 0x2C, 0x0C: 0x2D,
    0x0D: 0x2E, 0x1A: 0x2F, 0x1B: 0x30, 0x2B: 0x31, 0x27: 0x33, 0x28: 0x34,
    0x29: 0x35, 0x33: 0x36, 0x34: 0x37, 0x35: 0x38, 0x3A: 0x39, 0x3B: 0x3A,
    0x3C: 0x3B, 0x3D: 0x3C, 0x3E: 0x3D, 0x3F: 0x3E, 0x40: 0x3F, 0x41: 0x40,
    0x42: 0x41, 0x43: 0x42, 0x44: 0x43, 0x57: 0x44, 0x58: 0x45, 0x37: 0x46,
    0x46: 0x47, 0x45: 0x48, 0x52: 0x49, 0x47: 0x4A, 0x49: 0x4B, 0x53: 0x4C,
    0x4F: 0x4D, 0x51: 0x4E, 0x4D: 0x4F, 0x4B: 0x50, 0x50: 0x51, 0x48: 0x52,
    0xE1: 0x53, 0xE2: 0x54, 0xE3: 0x55, 0x4A: 0x56, 0x4E: 0x57, 0xE5: 0x58,
    0xE6: 0x59, 0xE7: 0x5A, 0xE8: 0x5B, 0xE9: 0x5C, 0x4C: 0x5D, 0xEA: 0x5E,
    0xEB: 0x5F, 0xEC: 0x60, 0xE4: 0x61, 0xED: 0x62, 0xE0: 0x63, 0x5D: 0x65,
    0x2A: 0xE1, 0x1D: 0xE0, 0x5B: 0xE3, 0x38: 0xE2, 0x5C: 0xE7, 0x36: 0xE5,
}
HID_TO_APP_KEY: dict[int, int] = {v: k for k, v in APP_TO_HID_KEY.items()}

HID_KEY_NAMES: dict[int, str] = {
    0x04: "A", 0x05: "B", 0x06: "C", 0x07: "D", 0x08: "E", 0x09: "F",
    0x0A: "G", 0x0B: "H", 0x0C: "I", 0x0D: "J", 0x0E: "K", 0x0F: "L",
    0x10: "M", 0x11: "N", 0x12: "O", 0x13: "P", 0x14: "Q", 0x15: "R",
    0x16: "S", 0x17: "T", 0x18: "U", 0x19: "V", 0x1A: "W", 0x1B: "X",
    0x1C: "Y", 0x1D: "Z",
    0x1E: "1", 0x1F: "2", 0x20: "3", 0x21: "4", 0x22: "5",
    0x23: "6", 0x24: "7", 0x25: "8", 0x26: "9", 0x27: "0",
    0x28: "Enter", 0x29: "Esc", 0x2A: "Backspace", 0x2B: "Tab", 0x2C: "Space",
    0x2D: "-", 0x2E: "=", 0x2F: "[", 0x30: "]", 0x31: "\\",
    0x33: ";", 0x34: "'", 0x35: "`", 0x36: ",", 0x37: ".", 0x38: "/",
    0x39: "CapsLock",
    0x3A: "F1", 0x3B: "F2", 0x3C: "F3", 0x3D: "F4", 0x3E: "F5", 0x3F: "F6",
    0x40: "F7", 0x41: "F8", 0x42: "F9", 0x43: "F10", 0x44: "F11", 0x45: "F12",
    0x46: "PrintScreen", 0x47: "ScrollLock", 0x48: "Pause",
    0x49: "Insert", 0x4A: "Home", 0x4B: "PageUp",
    0x4C: "Delete", 0x4D: "End", 0x4E: "PageDown",
    0x4F: "Right", 0x50: "Left", 0x51: "Down", 0x52: "Up",
    0x53: "NumLock", 0x54: "KP /", 0x55: "KP *", 0x56: "KP -", 0x57: "KP +",
    0x58: "KP Enter", 0x59: "KP 1", 0x5A: "KP 2", 0x5B: "KP 3", 0x5C: "KP 4",
    0x5D: "KP 5", 0x5E: "KP 6", 0x5F: "KP 7", 0x60: "KP 8", 0x61: "KP 9",
    0x62: "KP 0", 0x63: "KP .", 0x65: "Menu",
    0xE0: "L-Ctrl", 0xE1: "L-Shift", 0xE2: "L-Alt", 0xE3: "L-Super",
    0xE4: "R-Ctrl", 0xE5: "R-Shift", 0xE6: "R-Alt", 0xE7: "R-Super",
}

MODIFIER_FLAGS = [
    (0x01, "Ctrl"),
    (0x02, "Shift"),
    (0x04, "Alt"),
    (0x08, "Super"),
]


def index_to_dpi(idx: int) -> int:
    """Convert RDCfg.exe internal index (1..92) to DPI (200..12400)."""
    idx = max(1, min(92, int(idx)))
    if idx <= 61:
        return (idx + 1) * 100
    return 6200 + (idx - 61) * 200


def dpi_to_index(dpi: int) -> int:
    """Convert DPI (200..12400) to RDCfg.exe internal index (1..92)."""
    dpi = max(200, min(12400, int(dpi)))
    if dpi <= 6200:
        idx = round(dpi / 100) - 1
        return max(1, min(61, idx))
    idx = 61 + round((dpi - 6200) / 200)
    return max(62, min(92, idx))


def encode_dpi_value(idx: int) -> tuple[int, int]:
    """Encode internal index (1..92) to PMW3327 (byte1, byte2)."""
    idx = max(1, min(92, int(idx)))
    if idx <= 61:
        return (DPI_BYTE_TABLE[idx - 1], 0x00)
    return (DPI_BYTE_TABLE[idx - 32], 0x01)


def decode_dpi_value(byte1: int, byte2: int) -> int:
    """Decode PMW3327 (byte1, byte2) to internal index (1..92)."""
    best_i = min(range(len(DPI_BYTE_TABLE)), key=lambda i: abs(DPI_BYTE_TABLE[i] - byte1))
    idx = best_i + 1
    if byte2 == 1:
        idx += 31
    return max(1, min(92, idx))


def encode_led_mode(mode_idx: int, speed: int) -> tuple[int, int, int]:
    """Return (hw_mode, hw_speed, hw_param) for UI LED mode 0..8 and speed 1..8."""
    _, hw_mode, hw_param = LED_MODES.get(mode_idx, LED_MODES[2])
    if mode_idx == 7:
        return (0x00, 0x00, 0x00)
    hw_speed = max(1, min(8, 9 - int(speed)))
    return (hw_mode, hw_speed, hw_param)


def decode_led_mode(hw_mode: int, hw_speed: int, hw_param: int) -> tuple[int, int]:
    """Return (mode_idx, speed 1..8) from hardware LED bytes."""
    speed = max(1, min(8, 9 - hw_speed)) if 1 <= hw_speed <= 8 else 5
    if hw_mode == 0x00:
        return (7, speed)
    if hw_mode == 0x01:
        if hw_param == 0x04:
            return (0, speed)
        if hw_param == 0x08:
            return (1, speed)
        if hw_param == 0x10:
            return (6, speed)
        return (2, speed)
    if hw_mode == 0x02:
        if hw_param == 0x03:
            return (8, speed)
        return (3, speed)
    if hw_mode == 0x06:
        return (4, speed)
    if hw_mode == 0x07:
        return (5, speed)
    return (2, speed)


@dataclass
class DpiStage:
    enabled: bool = True
    linked: bool = True
    x_dpi: int = 1000
    y_dpi: int = 1000
    color: tuple[int, int, int] = (255, 0, 0)

    def to_dict(self) -> dict:
        return {
            "enabled": self.enabled,
            "linked": self.linked,
            "x_dpi": self.x_dpi,
            "y_dpi": self.y_dpi,
            "color": list(self.color),
        }


@dataclass
class LedSettings:
    mode: int = 2  # 0..8 (2 = Full Lighted)
    color: tuple[int, int, int] = (255, 0, 0)
    brightness: int = 2  # 1..4
    speed: int = 5  # 1..8

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "mode_name": LED_MODES.get(self.mode, ("Unknown", 0, 0))[0],
            "color": list(self.color),
            "brightness": self.brightness,
            "speed": self.speed,
        }


@dataclass
class MacroEvent:
    kind: str  # "key_down", "key_up", "mouse_down", "mouse_up", "delay"
    code: int  # HID usage ID for key, button mask (1,2,4,8,16) for mouse, or ms for delay

    def to_bytes(self) -> bytes:
        if self.kind == "key_down":
            return bytes([0x04, 0x00, self.code & 0xFF])
        if self.kind == "key_up":
            return bytes([0x84, 0x00, self.code & 0xFF])
        if self.kind == "mouse_down":
            return bytes([0x01, 0x00, self.code & 0xFF])
        if self.kind == "mouse_up":
            return bytes([0x81, 0x00, self.code & 0xFF])
        if self.kind == "delay":
            units = max(1, min(65535, round(self.code / 10)))
            return bytes([0x06, (units >> 8) & 0xFF, units & 0xFF])
        raise ValueError(f"Unknown macro event kind: {self.kind}")

    @classmethod
    def from_bytes(cls, b0: int, b1: int, b2: int) -> Optional["MacroEvent"]:
        if b0 == 0x04:
            return cls("key_down", b2)
        if b0 == 0x84:
            return cls("key_up", b2)
        if b0 == 0x01:
            return cls("mouse_down", b2)
        if b0 == 0x81:
            return cls("mouse_up", b2)
        if b0 == 0x06:
            units = (b1 << 8) | b2
            return cls("delay", units * 10)
        return None

    def describe(self) -> str:
        if self.kind in ("key_down", "key_up"):
            arrow = "↓" if self.kind == "key_down" else "↑"
            name = HID_KEY_NAMES.get(self.code, f"Key 0x{self.code:02X}")
            return f"{arrow} {name}"
        if self.kind in ("mouse_down", "mouse_up"):
            arrow = "↓" if self.kind == "mouse_down" else "↑"
            mnames = {1: "Mouse Left", 2: "Mouse Right", 4: "Mouse Middle", 8: "Mouse Back", 16: "Mouse Forward"}
            return f"{arrow} {mnames.get(self.code, f'Mouse {self.code}')}"
        if self.kind == "delay":
            return f"Delay {self.code} ms"
        return f"{self.kind}({self.code})"


@dataclass
class MacroData:
    name: str
    events: list[MacroEvent] = field(default_factory=list)
    loop_type: int = 0  # 0=count, 1=until key released, 2=until any key pressed
    loop_count: int = 1

    def encode_hardware(self) -> bytes:
        """Encode macro to 200-byte hardware payload matching RDCfg.exe 0x44e850."""
        events = self.events[:MAX_MACRO_EVENTS]
        raw = bytearray()
        has_delay = any(e.kind == "delay" for e in events)
        if has_delay:
            for ev in events:
                raw.extend(ev.to_bytes())
        else:
            # RDCfg.exe inserts (0x06, 0x01, 0x00) after every 4 events and at end if no 0x06 present
            for i, ev in enumerate(events):
                raw.extend(ev.to_bytes())
                if (i + 1) % 4 == 0:
                    raw.extend(b"\x06\x01\x00")
            raw.extend(b"\x06\x01\x00")
        out = bytearray(MACRO_SLOT_SIZE)
        n = min(len(raw), MACRO_SLOT_SIZE)
        out[:n] = raw[:n]
        return bytes(out)

    @classmethod
    def decode_hardware(cls, name: str, data: bytes) -> "MacroData":
        events: list[MacroEvent] = []
        for i in range(0, len(data) - 2, 3):
            b0, b1, b2 = data[i], data[i + 1], data[i + 2]
            if b0 == 0 and b1 == 0 and b2 == 0:
                break
            ev = MacroEvent.from_bytes(b0, b1, b2)
            if ev is not None:
                events.append(ev)
        return cls(name=name, events=events)


@dataclass
class ButtonAssignment:
    fun: int = 1  # Function ID matching RDCfg.exe
    mod_mask: int = 0  # Modifier bitmask (1=Ctrl, 2=Shift, 4=Alt, 8=Super) for Fun 6/7
    hid_key: int = 0  # USB HID usage ID for Fun 6/7
    fire_target: int = 0x81  # For Fun 12: 0x81=Left click or HID key
    fire_count: int = 3  # For Fun 12: repeat count
    fire_interval_ms: int = 100  # For Fun 12: interval ms
    sniper_dpi: int = 400  # For Fun 55: sniper DPI
    macro_name: str = ""  # For Fun 200/510
    macro_slot: int = 0
    macro_loop_type: int = 0  # 0=count, 1=until release, 2=until any key
    macro_loop_count: int = 1
    raw_bytes: Optional[tuple[int, int, int, int]] = None

    def encode_hardware(self, macro_slot_override: Optional[int] = None) -> bytes:
        if self.fun in SIMPLE_FUNCTION_TABLE:
            return bytes(SIMPLE_FUNCTION_TABLE[self.fun][1])
        if self.fun in (6, 7):
            return bytes([0x90, self.mod_mask & 0x0F, self.hid_key & 0xFF, 0x00])
        if self.fun == 12:
            interval_units = max(1, min(255, round(self.fire_interval_ms / 10)))
            count = max(1, min(255, int(self.fire_count)))
            return bytes([0x99, self.fire_target & 0xFF, count, interval_units])
        if self.fun == 55:
            b1, b2 = encode_dpi_value(dpi_to_index(self.sniper_dpi))
            return bytes([0x9A, 0x01, b1, b2])
        if self.fun in (200, 510):
            slot = self.macro_slot if macro_slot_override is None else macro_slot_override
            opcode = 0x91 if self.fun == 200 else 0x9D
            if self.macro_loop_type == 1:
                return bytes([opcode, (slot & 0x3F) | 0x80, 0xFF, 0xFF])
            if self.macro_loop_type == 2:
                return bytes([opcode, (slot & 0x3F) | 0x40, 0xFF, 0xFF])
            cnt = max(1, min(65535, int(self.macro_loop_count)))
            return bytes([opcode, slot & 0x3F, cnt & 0xFF, (cnt >> 8) & 0xFF])
        if self.raw_bytes is not None:
            return bytes(self.raw_bytes)
        return b"\x00\x00\x00\x00"

    @classmethod
    def decode_hardware(cls, data: bytes) -> "ButtonAssignment":
        b0, b1, b2, b3 = data[0], data[1], data[2], data[3]
        raw = (b0, b1, b2, b3)

        for fun_id, (_, pat) in SIMPLE_FUNCTION_TABLE.items():
            if raw == pat:
                return cls(fun=fun_id, raw_bytes=raw)

        if b0 == 0x90:
            fun_id = 7 if b1 != 0 else 6
            return cls(fun=fun_id, mod_mask=b1, hid_key=b2, raw_bytes=raw)
        if b0 == 0x99:
            return cls(
                fun=12,
                fire_target=b1,
                fire_count=max(1, b2),
                fire_interval_ms=max(10, b3 * 10),
                raw_bytes=raw,
            )
        if b0 == 0x9A:
            idx = decode_dpi_value(b2, b3)
            return cls(fun=55, sniper_dpi=index_to_dpi(idx), raw_bytes=raw)
        if b0 in (0x91, 0x9D):
            fun_id = 200 if b0 == 0x91 else 510
            if b1 & 0x80:
                ltype, lcnt = 1, 1
            elif b1 & 0x40:
                ltype, lcnt = 2, 1
            else:
                ltype, lcnt = 0, max(1, b2 | (b3 << 8))
            slot = b1 & 0x3F
            return cls(
                fun=fun_id,
                macro_slot=slot,
                macro_name=f"Macro {slot + 1}",
                macro_loop_type=ltype,
                macro_loop_count=lcnt,
                raw_bytes=raw,
            )
        if b0 == 0x9B:
            return cls(fun=54, raw_bytes=raw)
        return cls(fun=16, raw_bytes=raw)

    def label(self) -> str:
        if self.fun in SIMPLE_FUNCTION_TABLE:
            return SIMPLE_FUNCTION_TABLE[self.fun][0]
        if self.fun in (6, 7):
            mods = [name for bit, name in MODIFIER_FLAGS if self.mod_mask & bit]
            key = HID_KEY_NAMES.get(self.hid_key, f"0x{self.hid_key:02X}")
            return "+".join([*mods, key]) if self.hid_key else "Single Key"
        if self.fun == 12:
            return f"Fire ({self.fire_count}x / {self.fire_interval_ms}ms)"
        if self.fun == 55:
            return f"Sniper ({self.sniper_dpi} DPI)"
        if self.fun in (200, 510):
            return f"Macro: {self.macro_name or f'#{self.macro_slot + 1}'}"
        return f"Custom (0x{self.fun:02X})"

    def to_dict(self) -> dict:
        return {
            "fun": self.fun,
            "label": self.label(),
            "mod_mask": self.mod_mask,
            "hid_key": self.hid_key,
            "fire_count": self.fire_count,
            "fire_interval_ms": self.fire_interval_ms,
            "sniper_dpi": self.sniper_dpi,
            "macro_name": self.macro_name,
            "macro_slot": self.macro_slot,
            "macro_loop_type": self.macro_loop_type,
            "macro_loop_count": self.macro_loop_count,
        }


def default_buttons_2858() -> dict[int, ButtonAssignment]:
    """Factory defaults matching RDCfg.exe 0x49db84..0x49db20 for 2858."""
    btns: dict[int, ButtonAssignment] = {
        0: ButtonAssignment(fun=1),
        1: ButtonAssignment(fun=2),
        2: ButtonAssignment(fun=3),
        3: ButtonAssignment(fun=12, fire_target=0x81, fire_count=3, fire_interval_ms=30),
        4: ButtonAssignment(fun=48),
        5: ButtonAssignment(fun=49),
        6: ButtonAssignment(fun=54),
        40: ButtonAssignment(fun=52),
        41: ButtonAssignment(fun=53),
    }
    # Side buttons 20..31 default to 1..=, -, etc. (0x1E..0x27, 0x2D, 0x2E)
    side_default_hid = [0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E]
    for offset, hid_code in enumerate(side_default_hid):
        btns[20 + offset] = ButtonAssignment(fun=6, hid_key=hid_code)
    return btns


def default_dpi_stages() -> list[DpiStage]:
    colors = [
        (255, 0, 0),
        (0, 102, 255),
        (0, 230, 118),
        (255, 0, 204),
        (255, 170, 0),
    ]
    dpis = [500, 1000, 2000, 3000, 6200]
    return [DpiStage(enabled=True, linked=True, x_dpi=d, y_dpi=d, color=c) for d, c in zip(dpis, colors)]


@dataclass
class ProfileData:
    name: str = "Profile 1"
    poll_rate_hz: int = 500
    active_dpi: int = 0
    dpi_stages: list[DpiStage] = field(default_factory=default_dpi_stages)
    led: LedSettings = field(default_factory=LedSettings)
    scroll_speed: int = 1
    scroll_is_page: bool = False
    mouse_speed: int = 10
    double_click_speed: int = 5
    accel_enable: bool = True
    buttons: dict[int, ButtonAssignment] = field(default_factory=default_buttons_2858)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "poll_rate_hz": self.poll_rate_hz,
            "active_dpi": self.active_dpi,
            "dpi_stages": [s.to_dict() for s in self.dpi_stages],
            "led": self.led.to_dict(),
            "scroll_speed": self.scroll_speed,
            "buttons": {str(k): v.to_dict() for k, v in sorted(self.buttons.items())},
        }


@dataclass
class MouseState:
    active_profile: int = 0
    profiles: list[ProfileData] = field(
        default_factory=lambda: [ProfileData(name=f"Profile {i + 1}") for i in range(PROFILE_COUNT)]
    )

    def to_dict(self) -> dict:
        return {
            "active_profile": self.active_profile,
            "profiles": [p.to_dict() for p in self.profiles],
        }


class RedragonProtocol:
    """High-level read/write protocol mirroring RDCfg.exe 0x4525f0 (Query) and 0x4523a0 (Apply)."""

    def __init__(self, dev: RedragonHidDevice) -> None:
        self.dev = dev

    def read_all(self, existing_profiles: Optional[list[ProfileData]] = None) -> MouseState:
        state = MouseState()
        if existing_profiles and len(existing_profiles) == PROFILE_COUNT:
            for i in range(PROFILE_COUNT):
                state.profiles[i].name = existing_profiles[i].name
                state.profiles[i].dpi_stages = [
                    DpiStage(
                        enabled=s.enabled,
                        linked=s.linked,
                        x_dpi=s.x_dpi,
                        y_dpi=s.y_dpi,
                        color=s.color,
                    )
                    for s in existing_profiles[i].dpi_stages
                ]

        self.dev.set_config_lock(False)
        try:
            # 1. Active profile ID (0x002C)
            prof_byte = self.dev.read_memory(ADDR_ACTIVE_PROFILE, 1)[0]
            state.active_profile = prof_byte if prof_byte < PROFILE_COUNT else 0

            # 2. Scroll speed (0x0020, 10 bytes: 2 bytes per profile)
            scroll_raw = self.dev.read_memory(ADDR_SCROLL_SPEED, 10)
            for p in range(PROFILE_COUNT):
                spd = scroll_raw[p * 2]
                if 1 <= spd <= 10:
                    state.profiles[p].scroll_speed = spd

            # 3. Polling rates (0x0032 len 6, 0x0038 len 4)
            poll_lo = self.dev.read_memory(ADDR_POLLRATE_LO, 6)
            poll_hi = self.dev.read_memory(ADDR_POLLRATE_HI, 4)
            poll_bytes = [poll_lo[0], poll_lo[2], poll_lo[4], poll_hi[0], poll_hi[2]]
            for p, pb in enumerate(poll_bytes):
                state.profiles[p].poll_rate_hz = POLL_BYTE_TO_HZ.get(pb, 500)

            # 4. LEDs (0x0449 + p*8, 7 bytes each)
            for p in range(PROFILE_COUNT):
                led_raw = self.dev.read_memory(ADDR_LED_BASE + p * 8, 7)
                r, g, b, hw_mode, hw_speed, hw_param, hw_bright = led_raw
                mode_idx, speed = decode_led_mode(hw_mode, hw_speed, hw_param)
                state.profiles[p].led = LedSettings(
                    mode=mode_idx,
                    color=(r, g, b),
                    brightness=max(1, min(4, hw_bright if 1 <= hw_bright <= 4 else 2)),
                    speed=speed,
                )

            # 5. DPI stages & active DPI stage per profile
            for p, base in enumerate(PROFILE_BASES):
                block = self.dev.read_memory(base + 0x02, 0x20)
                active_stage = block[0]
                state.profiles[p].active_dpi = active_stage if active_stage < 5 else 0
                for j in range(5):
                    off = 2 + j * 6
                    enabled = block[off] != 0
                    xb1, xb2 = block[off + 1], block[off + 2]
                    yb1, yb2 = block[off + 3], block[off + 4]
                    x_dpi = index_to_dpi(decode_dpi_value(xb1, xb2))
                    if yb1 == 0 and yb2 == 0:
                        y_dpi = x_dpi
                        linked = True
                    else:
                        y_dpi = index_to_dpi(decode_dpi_value(yb1, yb2))
                        linked = x_dpi == y_dpi
                    state.profiles[p].dpi_stages[j].enabled = enabled
                    state.profiles[p].dpi_stages[j].linked = linked
                    state.profiles[p].dpi_stages[j].x_dpi = x_dpi
                    state.profiles[p].dpi_stages[j].y_dpi = y_dpi

            # 6. Buttons for all profiles (0..6, 20..31 -> hw 7..18, 40..41 -> hw 22..23)
            for p, base in enumerate(PROFILE_BASES):
                btn_block_a = self.dev.read_memory(base + 0x42, 48)  # hw slots 0..11
                btn_block_b = self.dev.read_memory(base + 0x42 + 48, 48)  # hw slots 12..23
                btn_bytes = btn_block_a + btn_block_b
                buttons: dict[int, ButtonAssignment] = {}
                for prof_btn_id, hw_slot, _, _ in BUTTON_SLOTS_2858:
                    chunk = btn_bytes[hw_slot * 4 : hw_slot * 4 + 4]
                    buttons[prof_btn_id] = ButtonAssignment.decode_hardware(chunk)
                state.profiles[p].buttons = buttons
        finally:
            self.dev.set_config_lock(True)

        return state

    def apply_all(
        self,
        state: MouseState,
        macros: Optional[dict[str, MacroData]] = None,
    ) -> None:
        """Write all 5 profiles, active profile, and referenced macros to device flash."""
        macros = macros or {}

        # Assign sequential hardware macro slots (0..) for referenced macros
        macro_slot_map: dict[str, int] = {}
        ordered_macros: list[MacroData] = []
        for prof in state.profiles:
            for btn in prof.buttons.values():
                if btn.fun in (200, 510) and btn.macro_name in macros:
                    if btn.macro_name not in macro_slot_map:
                        macro_slot_map[btn.macro_name] = len(ordered_macros)
                        ordered_macros.append(macros[btn.macro_name])

        self.dev.set_config_lock(False)
        try:
            # 1. KeyMapMode
            self.dev.send_keymap_mode()

            # 2. LEDs for profiles 0..4
            for p, prof in enumerate(state.profiles):
                hw_mode, hw_speed, hw_param = encode_led_mode(prof.led.mode, prof.led.speed)
                r, g, b = prof.led.color
                bright = max(1, min(4, prof.led.brightness))
                payload = bytes([r & 0xFF, g & 0xFF, b & 0xFF, hw_mode, hw_speed, hw_param, bright])
                self.dev.write_memory(ADDR_LED_BASE + p * 8, payload)

            # 3. Polling rates
            poll_lo = bytearray(6)
            for p in range(3):
                poll_lo[p * 2] = POLL_RATES.get(state.profiles[p].poll_rate_hz, 0x02)
            self.dev.write_memory(ADDR_POLLRATE_LO, bytes(poll_lo), delay_s=0.050)

            poll_hi = bytearray(4)
            for p in range(2):
                poll_hi[p * 2] = POLL_RATES.get(state.profiles[p + 3].poll_rate_hz, 0x02)
            self.dev.write_memory(ADDR_POLLRATE_HI, bytes(poll_hi), delay_s=0.050)

            # 4. Scroll speed
            scroll_buf = bytearray(10)
            for p, prof in enumerate(state.profiles):
                scroll_buf[p * 2] = max(1, min(10, int(prof.scroll_speed)))
            self.dev.write_memory(ADDR_SCROLL_SPEED, bytes(scroll_buf), delay_s=0.050)

            # 5. Active DPI stage per profile + refresh
            for p, base in enumerate(PROFILE_BASES):
                stage = max(0, min(4, int(state.profiles[p].active_dpi)))
                self.dev.write_memory(base + 0x02, bytes([stage]))
            self.dev.send_commit_mask(0x02)
            self.dev.send_commit_mask(0x10)

            # 6. DPI stages per profile
            for p, base in enumerate(PROFILE_BASES):
                for j in range(5):
                    st = state.profiles[p].dpi_stages[j]
                    xb1, xb2 = encode_dpi_value(dpi_to_index(st.x_dpi))
                    if st.linked:
                        yb1, yb2 = 0x00, 0x00
                    else:
                        yb1, yb2 = encode_dpi_value(dpi_to_index(st.y_dpi))
                    pkt = bytes([1 if st.enabled else 0, xb1, xb2, yb1, yb2])
                    self.dev.write_memory(base + 0x04 + j * 6, pkt, delay_s=0.008)

            # 7. Active profile ID
            active = max(0, min(PROFILE_COUNT - 1, int(state.active_profile)))
            self.dev.write_memory(ADDR_ACTIVE_PROFILE, bytes([active, 0x00]))

            # 8. Buttons for all 5 profiles
            for p, base in enumerate(PROFILE_BASES):
                prof = state.profiles[p]
                for prof_btn_id, hw_slot, _, _ in BUTTON_SLOTS_2858:
                    btn = prof.buttons.get(prof_btn_id)
                    if btn is None:
                        continue
                    slot_ovr = macro_slot_map.get(btn.macro_name) if btn.fun in (200, 510) else None
                    data4 = btn.encode_hardware(macro_slot_override=slot_ovr)
                    self.dev.write_memory(base + 0x42 + hw_slot * 4, data4, delay_s=0.008)

            # 9. Hardware commit sequence
            for mask in (0x04, 0x01, 0x02, 0x08, 0x10):
                self.dev.send_commit_mask(mask)

            # 10. Upload referenced macros
            for slot_idx, macro in enumerate(ordered_macros):
                self.dev.write_memory(
                    ADDR_MACRO_BASE + slot_idx * MACRO_SLOT_SIZE,
                    macro.encode_hardware(),
                    delay_s=0.030,
                )
        finally:
            self.dev.set_config_lock(True)

    def switch_active_profile(self, profile_idx: int) -> None:
        """Switch active onboard profile (0..4) without rewriting everything."""
        active = max(0, min(PROFILE_COUNT - 1, int(profile_idx)))
        self.dev.set_config_lock(False)
        try:
            self.dev.write_memory(ADDR_ACTIVE_PROFILE, bytes([active, 0x00]))
            self.dev.send_commit_mask(0x01)
        finally:
            self.dev.set_config_lock(True)
