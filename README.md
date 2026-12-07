# Redragon M901-K-2 / M901-W-2 Linux Driver & Configurator

Native Linux 1-to-1 replacement for the official Windows **REDRAGON Gaming Mouse** software (`RDCfg.exe`, product ID `2858`, USB `04d9:fc5e`, PixArt PMW3327 sensor), built with Python 3, GTK 4, and direct `/dev/hidraw*` USB HID feature reports.

## Supported Hardware

| Field | Value |
| --- | --- |
| Mouse Models | Redragon M901-K-2 / M901-W-2 (`2858`) |
| USB VID:PID | `04d9:fc5e` (Holtek Semiconductor, Inc.) |
| Optical Sensor | PMW3327 (200–12400 DPI) |
| HID Interface | Vendor Usage Page `0xFFA0` (`/dev/hidraw*`) |

## Features

- **CUSTOMIZE (Button Remapping)**
  - Interactive **Top View (9 inputs)** and **Side View (12-button thumb grid)** matching all 21 assignable inputs on the M901-2.
  - Supports Mouse Functions, Single/Combo Keyboard Keys, **Fire Key** (custom repeat count & interval), **Sniper Key** (temporary DPI), DPI controls, Multimedia keys, Windows/Desktop shortcuts, Profile Switch, Macro assignment, and Disable.
- **DPI & Performance**
  - 5 independent DPI stages (`200–6200` DPI in steps of `100`; `6400–12400` DPI in steps of `200`).
  - Per-stage enable toggle, active DPI selection, X/Y axis link or independent X/Y DPI, and per-stage indicator color.
  - Polling rate (`125`, `250`, `500`, `1000` Hz) and Scroll Speed.
- **LIGHTING**
  - All 9 hardware effects: `Breathing`, `Rainbow`, `Full Lighted`, `Wave`, `Go Without Trace`, `Reactive`, `Flash`, `Off`, and `7 Color Breathing`.
  - RGB color picker, 8 quick preset swatches, Brightness (`1–4`), Speed (`1–8`), and live animated preview.
- **MACRO**
  - Create, rename, delete, and edit hardware macros (up to 66 events per slot).
  - Live keyboard & mouse-pad recorder with **Record Real Delays**, **Fixed Delay (ms)**, or **No Delay**.
  - Playback loop modes: repeat count (`1–255`), cycle until key released, or cycle until any key pressed.
  - Import/export `.MSMACRO` files compatible with the Windows software.
- **5 Onboard Profiles**
  - Read directly from mouse onboard flash (`Read from Mouse`), switch active profiles (`Profile 1–5`), and write all profiles & macros (`APPLY`).
  - Rename, copy between slots, reset to factory defaults, and import/export `.prof` files.
  - Local config stored under `~/.config/redragon-linux/2858/`.

## Requirements

- Linux with **Python 3**, **PyGObject (`gi`)**, and **GTK 4 (`Gtk 4.0`)**.
- Zero external `pip` packages required (uses Python standard library + system GTK 4 bindings).

Install system dependencies if missing:
- **Fedora**: `sudo dnf install python3-gobject gtk4`
- **Ubuntu / Debian**: `sudo apt install python3-gi gir1.2-gtk-4.0`
- **Arch Linux**: `sudo pacman -S python-gobject gtk4`

## Installation & USB Permissions

1. Clone the repository:
   ```bash
   git clone https://github.com/Bully26/M901_K-2_linuxDriver.git
   cd M901_K-2_linuxDriver
   ```

2. Install the `udev` rule so non-root users can read/write `/dev/hidraw*` for `04d9:fc5e`:
   ```bash
   sudo cp 99-redragon-m901.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules
   sudo udevadm trigger
   ```
   *(Unplug and replug the mouse if it was already connected.)*

3. Optional — install the desktop launcher:
   ```bash
   mkdir -p ~/.local/share/applications
   cp redragon-mouse.desktop ~/.local/share/applications/
   ```
   *(Update `Exec=` and `Icon=` paths inside `redragon-mouse.desktop` if you cloned into a different directory.)*

## Usage

Launch the GTK 4 GUI:
```bash
./redragon-mouse
```

Inspect live onboard mouse settings from the CLI (JSON output):
```bash
python3 -m redragon.hid_device --dump
```

Run the protocol & persistence unit tests:
```bash
python3 -m unittest discover -s tests -v
```

## Project Structure

```text
├── redragon-mouse              # Executable GUI launcher
├── redragon_app.py             # Python GTK 4 entrypoint
├── redragon-mouse.desktop      # Desktop application entry
├── 99-redragon-m901.rules      # udev rule for USB 04d9:fc5e hidraw access
├── redragon/
│   ├── hid_device.py           # /dev/hidraw* discovery & HIDIOCSFEATURE/GFEATURE I/O
│   ├── protocol.py             # Memory map, DPI/LED/Button/Macro encoders & decoders
│   ├── profile_store.py        # .prof and .MSMACRO INI reader/writer
│   └── ui/                     # GTK 4 tabs (Customize, DPI, Lighting, Macro) & CSS
├── assets/
│   ├── defaults/2858/          # Factory default .prof profiles & Config.ini
│   └── skin/                   # Mouse diagrams (2858.png, 2858_Side.png) & UI assets
├── docs/
│   └── PROTOCOL.md             # Reverse-engineered USB HID protocol reference
└── tests/
    └── test_protocol.py        # Roundtrip tests for DPI, LED, buttons, macros, .prof
```

## Technical Documentation

See [docs/PROTOCOL.md](docs/PROTOCOL.md) for the reverse-engineered USB HID report format, onboard flash memory map, DPI lookup table, button slot mapping, and macro opcodes.
