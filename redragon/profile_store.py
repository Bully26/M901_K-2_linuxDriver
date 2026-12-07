"""Profile (.prof) and Macro (.MSMACRO) persistence compatible with Windows RDCfg.exe."""

from __future__ import annotations

import configparser
import os
import re
import shutil
from pathlib import Path
from typing import Optional

from .protocol import (
    APP_TO_HID_KEY,
    BUTTON_SLOTS_2858,
    HID_TO_APP_KEY,
    MODIFIER_FLAGS,
    POLL_BYTE_TO_HZ,
    POLL_RATES,
    PROFILE_COUNT,
    ButtonAssignment,
    DpiStage,
    LedSettings,
    MacroData,
    MacroEvent,
    MouseState,
    ProfileData,
    default_buttons_2858,
    default_dpi_stages,
    dpi_to_index,
    index_to_dpi,
)

APP_ROOT = Path(__file__).resolve().parent.parent
DEFAULTS_DIR = APP_ROOT / "assets" / "defaults" / "2858"
USER_CONFIG_DIR = Path.home() / ".config" / "redragon-linux" / "2858"


def _parse_qt_ini(path: Path) -> dict[str, str]:
    """Parse Qt QSettings INI file (preserving raw values without interpolation)."""
    cp = configparser.RawConfigParser()
    cp.optionxform = str  # preserve case
    text = path.read_text(encoding="utf-8", errors="replace")
    cp.read_string(text)
    section = "PROFILE" if cp.has_section("PROFILE") else (cp.sections()[0] if cp.sections() else "")
    if not section:
        return {}
    return dict(cp.items(section))


def _decode_qcolor_variant(val: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    """Decode Qt QSettings @Variant(\\0\\0\\0\\x43\\x01\\xff\\xff RR GG BB ...) color."""
    if not val.startswith("@Variant("):
        return fallback
    inner = val[len("@Variant(") : -1]
    raw = bytearray()
    i = 0
    while i < len(inner):
        if inner[i] == "\\":
            if inner[i : i + 2] == "\\0":
                raw.append(0)
                i += 2
                continue
            if inner[i : i + 2] == "\\x" and i + 4 <= len(inner):
                try:
                    raw.append(int(inner[i + 2 : i + 4], 16))
                    i += 4
                    continue
                except ValueError:
                    pass
        raw.append(ord(inner[i]) & 0xFF)
        i += 1
    # Standard QColor QVariant layout: 4B type (0x43='C'), 1B spec (1=RGB), 2B alpha, 2B R, 2B G, 2B B, 2B pad
    if len(raw) >= 13 and raw[3] == 0x43:
        r = raw[7]
        g = raw[9]
        b = raw[11]
        return (r, g, b)
    return fallback


def _encode_qcolor_variant(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(c))) for c in rgb)
    raw = bytes([0, 0, 0, 0x43, 0x01, 0xFF, 0xFF, r, r, g, g, b, b, 0, 0])
    parts = []
    for byte in raw:
        if byte == 0:
            parts.append("\\0")
        elif 32 <= byte <= 126 and chr(byte) not in ("\\", ")"):
            parts.append(chr(byte))
        else:
            parts.append(f"\\x{byte:02x}")
    return f"@Variant({''.join(parts)})"


def _int(kv: dict[str, str], key: str, default: int = 0) -> int:
    try:
        return int(kv.get(key, default))
    except (TypeError, ValueError):
        return default


def load_prof(path: Path, profile_name: Optional[str] = None) -> ProfileData:
    kv = _parse_qt_ini(path)
    prof = ProfileData(name=profile_name or kv.get("ProfileName") or path.stem)

    pr_raw = _int(kv, "pollrate", 2)
    if pr_raw in POLL_BYTE_TO_HZ:
        prof.poll_rate_hz = POLL_BYTE_TO_HZ[pr_raw]
    elif pr_raw in (0, 1, 2, 3):
        prof.poll_rate_hz = [125, 250, 500, 1000][pr_raw]
    else:
        prof.poll_rate_hz = 500

    prof.active_dpi = max(0, min(4, _int(kv, "dpi", 0)))
    prof.mouse_speed = _int(kv, "mousespeed", 10)
    prof.double_click_speed = _int(kv, "dbclickspeed", 5)
    prof.scroll_speed = max(1, min(10, _int(kv, "scrollspeed", 1)))
    prof.scroll_is_page = _int(kv, "scrollispage", 0) != 0
    prof.accel_enable = _int(kv, "accelenable", 1) != 0

    default_colors = [s.color for s in default_dpi_stages()]
    stages: list[DpiStage] = []
    for j in range(5):
        used = _int(kv, f"DPI_INFO_{j}_used", 1) != 0
        linked = _int(kv, f"DPI_INFO_{j}_link", 1) != 0
        x_idx = _int(kv, f"DPI_INFO_{j}_x", _int(kv, f"DPI_INFO_{j}_xy", 4))
        y_idx = _int(kv, f"DPI_INFO_{j}_y", x_idx)
        stages.append(
            DpiStage(
                enabled=used,
                linked=linked,
                x_dpi=index_to_dpi(x_idx),
                y_dpi=index_to_dpi(x_idx if linked else y_idx),
                color=default_colors[j],
            )
        )
    prof.dpi_stages = stages

    led_mode = max(0, min(8, _int(kv, "LedMode", 2)))
    rgb = _decode_qcolor_variant(kv.get(f"LedMode\\LED_MODE_{led_mode}_RGB", ""), (255, 0, 0))
    bright = max(1, min(4, _int(kv, f"LedMode\\LED_MODE_{led_mode}_bright", 2)))
    speed = max(1, min(8, _int(kv, f"LedMode\\LED_MODE_{led_mode}_breath", 5)))
    prof.led = LedSettings(mode=led_mode, color=rgb, brightness=bright, speed=speed)

    buttons: dict[int, ButtonAssignment] = {}
    defaults = default_buttons_2858()
    for btn_id, _, _, _ in BUTTON_SLOTS_2858:
        prefix = f"BUTTON_INFO_{btn_id}_"
        if f"{prefix}Fun" not in kv:
            buttons[btn_id] = defaults[btn_id]
            continue
        fun = _int(kv, f"{prefix}Fun", 16)
        btn = ButtonAssignment(fun=fun)
        if fun in (6, 7):
            # Decode KeyInfo_0..n
            mod_mask = 0
            hid_key = 0
            for k in range(6):
                app_code = _int(kv, f"{prefix}KeyInfo_{k}_map", 0)
                if app_code == 0:
                    continue
                hid = APP_TO_HID_KEY.get(app_code, 0)
                if hid in (0xE0, 0xE4):
                    mod_mask |= 0x01
                elif hid in (0xE1, 0xE5):
                    mod_mask |= 0x02
                elif hid in (0xE2, 0xE6):
                    mod_mask |= 0x04
                elif hid in (0xE3, 0xE7):
                    mod_mask |= 0x08
                elif hid != 0:
                    hid_key = hid
            if hid_key == 0 and f"{prefix}KeyInfo_0_map" in kv:
                app0 = _int(kv, f"{prefix}KeyInfo_0_map", 0)
                hid_key = APP_TO_HID_KEY.get(app0, app0 & 0xFF)
            btn.mod_mask = mod_mask
            btn.hid_key = hid_key
        elif fun == 12:
            btn.fire_count = max(1, _int(kv, f"{prefix}LoopNumber", 3))
            btn.fire_interval_ms = max(10, _int(kv, f"{prefix}Res2", 30))
            btn.fire_target = _int(kv, f"{prefix}Res1", 0x81) or 0x81
        elif fun == 55:
            sniper_idx = _int(kv, f"{prefix}Res1", 4)
            btn.sniper_dpi = index_to_dpi(sniper_idx)
        elif fun in (200, 510):
            btn.macro_name = kv.get(f"{prefix}macroname", "")
            btn.macro_loop_type = _int(kv, f"{prefix}Res3", 0)
            btn.macro_loop_count = max(1, _int(kv, f"{prefix}LoopNumber", 1))
        buttons[btn_id] = btn

    prof.buttons = buttons
    return prof


def save_prof(path: Path, prof: ProfileData) -> None:
    lines = ["[PROFILE]"]
    lines.append(f"pollrate={POLL_RATES.get(prof.poll_rate_hz, 0x02)}")
    lines.append(f"dpi={prof.active_dpi}")
    for j, st in enumerate(prof.dpi_stages[:5]):
        x_idx = dpi_to_index(st.x_dpi)
        y_idx = dpi_to_index(st.y_dpi)
        lines.append(f"DPI_INFO_{j}_used={1 if st.enabled else 0}")
        lines.append(f"DPI_INFO_{j}_link={1 if st.linked else 0}")
        lines.append(f"DPI_INFO_{j}_xy={x_idx}")
        lines.append(f"DPI_INFO_{j}_x={x_idx}")
        lines.append(f"DPI_INFO_{j}_y={x_idx if st.linked else y_idx}")

    lines.append(f"mousespeed={prof.mouse_speed}")
    lines.append(f"dbclickspeed={prof.double_click_speed}")
    lines.append(f"scrollispage={1 if prof.scroll_is_page else 0}")
    lines.append(f"scrollspeed={prof.scroll_speed}")
    lines.append(f"accelenable={1 if prof.accel_enable else 0}")
    lines.append("aceel=1")
    lines.append(f"ProfileName={prof.name}")
    lines.append("ProfilePath=")

    for btn_id, _, _, _ in BUTTON_SLOTS_2858:
        btn = prof.buttons.get(btn_id, ButtonAssignment(fun=16))
        p = f"BUTTON_INFO_{btn_id}_"
        lines.append(f"{p}ID=0")
        lines.append(f"{p}Fun={btn.fun}")
        lines.append(f"{p}LoopNumber={btn.fire_count if btn.fun == 12 else btn.macro_loop_count}")
        lines.append(f"{p}KeyNumber=0")
        res1 = btn.fire_target if btn.fun == 12 else (dpi_to_index(btn.sniper_dpi) if btn.fun == 55 else 0)
        res2 = btn.fire_interval_ms if btn.fun == 12 else 0
        res3 = btn.macro_loop_type if btn.fun in (200, 510) else 0
        lines.append(f"{p}Res1={res1}")
        lines.append(f"{p}Res2={res2}")
        lines.append(f"{p}Res3={res3}")
        lines.append(f"{p}Res4={1 if btn.fun == 12 else 0}")
        lines.append(f"{p}macroname={btn.macro_name if btn.fun in (200, 510) else ''}")
        if btn.fun in (6, 7):
            k_list: list[int] = []
            for bit, _ in MODIFIER_FLAGS:
                if btn.mod_mask & bit:
                    mod_hid = {0x01: 0xE0, 0x02: 0xE1, 0x04: 0xE2, 0x08: 0xE3}[bit]
                    k_list.append(HID_TO_APP_KEY.get(mod_hid, 0))
            if btn.hid_key:
                k_list.append(HID_TO_APP_KEY.get(btn.hid_key, btn.hid_key))
            for k_idx, code in enumerate(k_list):
                lines.append(f"{p}KeyInfo_{k_idx}_map={code}")
                lines.append(f"{p}KeyInfo_{k_idx}_L=0")
                lines.append(f"{p}KeyInfo_{k_idx}_H=0")

    lines.append(f"LedMode={prof.led.mode}")
    qcolor = _encode_qcolor_variant(prof.led.color)
    for m in range(9):
        if m == prof.led.mode:
            lines.append(f"LedMode\\LED_MODE_{m}_RGB={qcolor}")
            lines.append(f"LedMode\\LED_MODE_{m}_bright={prof.led.brightness}")
            lines.append(f"LedMode\\LED_MODE_{m}_breath={prof.led.speed}")
        else:
            lines.append(f"LedMode\\LED_MODE_{m}_RGB={qcolor}")
            lines.append(f"LedMode\\LED_MODE_{m}_bright=2")
            lines.append(f"LedMode\\LED_MODE_{m}_breath=5")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_macro_file(path: Path) -> MacroData:
    cp = configparser.RawConfigParser()
    cp.optionxform = str
    cp.read_string(path.read_text(encoding="utf-8", errors="replace"))
    sec = "Setting" if cp.has_section("Setting") else (cp.sections()[0] if cp.sections() else "")
    kv = dict(cp.items(sec)) if sec else {}
    count = _int(kv, "Count", 0)
    loop_type = _int(kv, "LoopType", 0)
    loop_count = max(1, _int(kv, "LoopTime", 1))
    events: list[MacroEvent] = []
    for i in range(count):
        b0 = _int(kv, f"Map_{i}", 0)
        b1 = _int(kv, f"DataH_{i}", 0)
        b2 = _int(kv, f"DataL_{i}", 0)
        ev = MacroEvent.from_bytes(b0, b1, b2)
        if ev is not None:
            events.append(ev)
    return MacroData(name=path.stem, events=events, loop_type=loop_type, loop_count=loop_count)


def save_macro_file(path: Path, macro: MacroData) -> None:
    lines = [
        "[Setting]",
        f"Count={len(macro.events)}",
        f"LoopType={macro.loop_type}",
        f"LoopTime={macro.loop_count}",
    ]
    for i, ev in enumerate(macro.events):
        b0, b1, b2 = ev.to_bytes()
        lines.append(f"Map_{i}={b0}")
        lines.append(f"DataH_{i}={b1}")
        lines.append(f"DataL_{i}={b2}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class ProfileStore:
    """Manages local user profiles and macros in ~/.config/redragon-linux/2858/."""

    def __init__(self, base_dir: Path = USER_CONFIG_DIR) -> None:
        self.base_dir = base_dir
        self.profile_dir = base_dir / "Profile"
        self.macro_dir = base_dir / "MacroDB"
        self.config_ini = base_dir / "Config.ini"
        self.ensure_initialized()

    def ensure_initialized(self) -> None:
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self.macro_dir.mkdir(parents=True, exist_ok=True)
        if not self.config_ini.exists() and (DEFAULTS_DIR / "Config.ini").exists():
            shutil.copy2(DEFAULTS_DIR / "Config.ini", self.config_ini)
        default_prof_src = DEFAULTS_DIR / "Profile"
        if default_prof_src.exists():
            for fname in ["DefaultProfile.prof", "profile 1.prof", "profile 2.prof", "profile 3.prof", "profile 4.prof", "profile 5.prof"]:
                dst = self.profile_dir / fname
                src = default_prof_src / fname
                if not dst.exists() and src.exists():
                    shutil.copy2(src, dst)

    def _profile_path(self, index: int) -> Path:
        return self.profile_dir / f"profile {index + 1}.prof"

    def load_state(self) -> MouseState:
        state = MouseState()
        cp = configparser.RawConfigParser()
        cp.optionxform = str
        names = [f"Profile {i + 1}" for i in range(PROFILE_COUNT)]
        active_id = 0
        if self.config_ini.exists():
            cp.read_string(self.config_ini.read_text(encoding="utf-8", errors="replace"))
            if cp.has_section("Config"):
                active_id = max(0, min(PROFILE_COUNT - 1, _int(dict(cp.items("Config")), "ProfileID", 1) - 1))
                for i in range(PROFILE_COUNT):
                    n = cp.get("Config", f"Profile{i + 1}", fallback=names[i]).strip()
                    if n:
                        names[i] = n
        state.active_profile = active_id
        for i in range(PROFILE_COUNT):
            pfile = self._profile_path(i)
            if pfile.exists():
                state.profiles[i] = load_prof(pfile, profile_name=names[i])
            else:
                state.profiles[i].name = names[i]
        return state

    def save_state(self, state: MouseState) -> None:
        for i, prof in enumerate(state.profiles[:PROFILE_COUNT]):
            save_prof(self._profile_path(i), prof)

        cp = configparser.RawConfigParser()
        cp.optionxform = str
        if self.config_ini.exists():
            cp.read_string(self.config_ini.read_text(encoding="utf-8", errors="replace"))
        if not cp.has_section("Config"):
            cp.add_section("Config")
        cp.set("Config", "ProfileID", str(state.active_profile + 1))
        for i, prof in enumerate(state.profiles[:PROFILE_COUNT]):
            cp.set("Config", f"Profile{i + 1}", prof.name)
        with open(self.config_ini, "w", encoding="utf-8") as f:
            cp.write(f, space_around_delimiters=False)

    def load_default_profile(self, index: int) -> ProfileData:
        pfile = DEFAULTS_DIR / "Profile" / "DefaultProfile.prof"
        if pfile.exists():
            return load_prof(pfile, profile_name=f"Profile {index + 1}")
        return ProfileData(name=f"Profile {index + 1}")

    def list_macros(self) -> dict[str, MacroData]:
        macros: dict[str, MacroData] = {}
        for p in sorted(self.macro_dir.glob("*.MSMACRO")):
            try:
                m = load_macro_file(p)
                macros[m.name] = m
            except Exception:
                continue
        return macros

    def save_macro(self, macro: MacroData) -> Path:
        safe = re.sub(r"[/\\:*?\"<>|]", "_", macro.name).strip() or "Macro"
        macro.name = safe
        path = self.macro_dir / f"{safe}.MSMACRO"
        save_macro_file(path, macro)
        return path

    def delete_macro(self, name: str) -> None:
        path = self.macro_dir / f"{name}.MSMACRO"
        if path.exists():
            path.unlink()
