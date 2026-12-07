# Redragon M901-2 (`2858` / `04d9:fc5e`) USB HID Protocol Reference

This document summarizes the reverse-engineered USB HID protocol used by `RDCfg.exe` for the Redragon M901-K-2 / M901-W-2 (`2858`, Holtek `04d9:fc5e`, PMW3327 sensor) and implemented in [`redragon/hid_device.py`](../redragon/hid_device.py) and [`redragon/protocol.py`](../redragon/protocol.py).

## 1. USB HID Interface & Feature Reports

- **VID / PID**: `0x04D9` / `0xFC5E`
- **Vendor Control Interface**: HID Usage Page `0xFFA0` (`06 a0 ff` in the HID report descriptor)
- **Transport**: USB HID `HIDIOCSFEATURE` / `HIDIOCGFEATURE` ioctls on `/dev/hidraw*`
- **Report IDs & Payload Sizes**:

| Report ID | Total Report Length | Data Capacity |
| --- | --- | --- |
| `0x02` | 16 bytes | Command / ACK |
| `0x03` | 64 bytes | Small read/write |
| `0x04` | 256 bytes | Profile / Macro chunk |
| `0x05` | 1024 bytes | Large chunk |
| `0x06` | 2048 bytes | Full block |

## 2. Protocol Commands

- **Unlock / Lock (`0xF5`)**: Unlocks onboard flash writes before programming and locks after commit.
- **Read (`0xF2`)**: Reads `length` bytes from a 16-bit onboard memory `address`.
- **Write (`0xF3`)**: Writes payload bytes to a 16-bit onboard memory `address`.
- **Commit (`0xF1`)**: Applies staged memory writes using bitmask flags (e.g., `0x01` for profile/poll-rate/button/DPI changes, LED/macro commit masks).

## 3. Onboard Memory Map

| Address | Size | Purpose |
| --- | --- | --- |
| `0x0020` | 10 B | Scroll speed (2 bytes per profile, profiles `0..4`) |
| `0x002C` | 1 B | Active profile index (`0..4`) |
| `0x0032` | 6 B | Polling rate for profiles `0..2` (2 bytes per profile) |
| `0x0038` | 4 B | Polling rate for profiles `3..4` (2 bytes per profile) |
| `0x0040`, `0x0100`, `0x01B0`, `0x0260`, `0x0310` | — | Profile `0..4` base addresses (DPI stages + button mappings) |
| `0x0449 + profile * 8` | 7 B | LED mode, RGB color, brightness (`1..4`), and speed (`1..8`) |
| `0x0478 + slot * 0xC8` | 200 B | Hardware macro slot payload (up to 66 × 3-byte events) |

## 4. Encodings

### Polling Rate (`POLL_RATES`)
| Rate | Hardware Byte |
| --- | --- |
| `1000 Hz` | `0x01` |
| `500 Hz` | `0x02` |
| `250 Hz` | `0x04` |
| `125 Hz` | `0x08` |

### PMW3327 DPI (`200–12400`)
- Internal UI index `1..92`:
  - `1..61` -> `200..6200` DPI (`(idx + 1) * 100`)
  - `62..92` -> `6400..12400` DPI (`6200 + (idx - 61) * 200`)
- Encoded to 2 sensor bytes `(byte1, byte2)` using the 61-entry `DPI_BYTE_TABLE` (`byte2 = 0x00` for `<= 6200`, `0x01` for `>= 6400`).

### LED Modes (`LED_MODES`)
| UI Index | Mode Name | `(hw_mode, hw_param)` |
| --- | --- | --- |
| `0` | Breathing | `(0x01, 0x04)` |
| `1` | Rainbow | `(0x01, 0x08)` |
| `2` | Full Lighted | `(0x01, 0x02)` |
| `3` | Wave | `(0x02, 0x00)` |
| `4` | Go Without Trace | `(0x06, 0x00)` |
| `5` | Reactive | `(0x07, 0x00)` |
| `6` | Flash | `(0x01, 0x10)` |
| `7` | Off | `(0x00, 0x00)` |
| `8` | 7 Color Breathing | `(0x02, 0x03)` |

Speed `1..8` maps inversely to hardware speed `9 - speed` (`8..1`).

### Button Slot Mapping (`2858`)
- **Top View (`.prof` ID -> hardware slot)**:
  - `0 -> 0` (Left Click), `1 -> 1` (Right Click), `2 -> 2` (Middle Click), `3 -> 3` (Fire Key), `4 -> 4` (DPI -), `5 -> 5` (DPI +), `6 -> 6` (Mode / Top), `40 -> 22` (Scroll Up), `41 -> 23` (Scroll Down).
- **Side Grid (12 buttons)**:
  - `.prof` IDs `20..31` -> hardware slots `7..18`.

### Macro Event Opcodes (3 bytes each, max 66 events = 198 bytes)
| Event Kind | Byte 0 | Bytes 1–2 |
| --- | --- | --- |
| `key_down` | `0x04` | `0x00`, HID usage ID |
| `key_up` | `0x84` | `0x00`, HID usage ID |
| `mouse_down` | `0x01` | `0x00`, button mask (`1, 2, 4, 8, 16`) |
| `mouse_up` | `0x81` | `0x00`, button mask (`1, 2, 4, 8, 16`) |
| `delay` | `0x06` | big-endian `round(ms / 10)` (`1..65535`) |

## 5. Windows File Compatibility

- **`.prof` files**: Qt `QSettings` INI format (`[PROFILE]`), compatible with Windows `RDCfg.exe` exports and [`assets/defaults/2858/Profile/`](../assets/defaults/2858/Profile).
- **`.MSMACRO` files**: INI macro event lists parsed and written by [`redragon/profile_store.py`](../redragon/profile_store.py).
