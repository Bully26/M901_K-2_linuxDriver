# Redragon M901-K-2 / M901-W-2 Gaming Mouse Software (Linux)

Native Linux 1-to-1 implementation of the official Windows `REDRAGON Gaming Mouse` (`RDCfg.exe`, product `2858`, USB `04d9:fc5e`, PMW3327 sensor) software using Python 3, GTK 4, and direct `/dev/hidraw*` USB HID feature reports.

## Features
- **Customize (Button Remapping)**: All 21 assignable inputs on the M901-2 (Top View: Left, Right, Middle, Fire, DPI+, DPI-, Mode/Profile, Scroll Up, Scroll Down; Side View: 12 thumb grid buttons). Supports Mouse Functions, Single/Combo Keyboard Keys, Fire Key (custom repeat count & interval), Sniper Key (custom DPI), DPI Controls, Multimedia Controls, Profile Switch, Macro Assignment, and Disable.
- **DPI & Performance**: 5 independent DPI stages (200–12400 DPI), per-stage enable toggle, active stage selection, Polling Rate (125 / 250 / 500 / 1000 Hz), and Scroll Speed.
- **Lighting**: All 9 hardware lighting modes (`Breathing`, `Rainbow`, `Full Lighted`, `Wave`, `Go Without Trace`, `Reactive`, `Flash`, `Off`, `7 Color Breathing`), RGB color picker + presets, Brightness, and Speed.
- **Macro Manager**: Create, rename, delete, record (with Real Delay, Fixed Delay, or No Delay), edit events, configure loop modes (Count, Until Key Released, Until Any Key Pressed), and import/export `.MSMACRO` files.
- **5 Onboard Profiles**: Switch, read from mouse flash, apply to mouse flash, copy, rename, reset, and import/export `.prof` files compatible with the Windows software.

## Requirements
- Linux with Python 3, PyGObject (`gi`), and GTK 4 (`Gtk 4.0`). (Pre-installed on Fedora/GNOME and most modern distributions.)
- No external `pip` packages required.

## USB Permissions (udev rule)
If `/dev/hidraw*` for `04d9:fc5e` is not writable as your user, install the udev rule:

```bash
sudo cp 99-redragon-m901.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
```

## Running
```bash
./redragon-mouse
```
Or inspect live hardware state from the CLI:
```bash
python3 -m redragon.hid_device --dump
```
