"""CUSTOMIZE tab: Top/Side mouse diagram + all 21 button assignments."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

from ..protocol import (
    BUTTON_SLOTS_2858,
    HID_KEY_NAMES,
    MODIFIER_FLAGS,
    ButtonAssignment,
    MacroData,
    ProfileData,
)
from .key_utils import gdk_keyval_to_hid, gdk_state_to_mod_mask

SKIN_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "skin"

# Pin positions normalized (0..1) on 2858.png (Top 3/4 view) and 2858_Side.png (Side view)
TOP_PIN_COORDS: dict[int, tuple[float, float, str]] = {
    0: (0.29, 0.65, "1"),   # Left Click
    1: (0.13, 0.43, "2"),   # Right Click
    2: (0.25, 0.47, "3"),   # Middle Click (scroll wheel)
    3: (0.40, 0.72, "4"),   # Fire Key (front-left thumb corner)
    4: (0.39, 0.29, "5"),   # DPI - (front spine button)
    5: (0.48, 0.21, "6"),   # DPI + (middle spine button)
    6: (0.57, 0.14, "7"),   # Mode / Top (rear spine button)
    40: (0.30, 0.38, "↑"),  # Scroll Up
    41: (0.19, 0.57, "↓"),  # Scroll Down
}

# 12 thumb buttons on 2858_Side.png (4 columns x 3 rows, bottom-to-top)
SIDE_PIN_COORDS: dict[int, tuple[float, float, str]] = {
    20: (0.430, 0.707, "1"),
    21: (0.425, 0.576, "2"),
    22: (0.422, 0.457, "3"),
    23: (0.501, 0.695, "4"),
    24: (0.492, 0.568, "5"),
    25: (0.489, 0.441, "6"),
    26: (0.580, 0.687, "7"),
    27: (0.578, 0.555, "8"),
    28: (0.570, 0.428, "9"),
    29: (0.652, 0.672, "10"),
    30: (0.646, 0.544, "11"),
    31: (0.641, 0.422, "12"),
}

FUNCTION_CATEGORIES: list[tuple[str, list[tuple[str, int]]]] = [
    (
        "Mouse Function",
        [
            ("Left Click", 1),
            ("Right Click", 2),
            ("Middle Click", 3),
            ("Forward", 4),
            ("Backward", 5),
            ("Double Click", 13),
            ("Three Click", 47),
            ("Scroll Up", 52),
            ("Scroll Down", 53),
        ],
    ),
    (
        "DPI & Sensor",
        [
            ("DPI +", 49),
            ("DPI -", 48),
            ("DPI Cycle", 50),
            ("DPI On/Off", 51),
            ("Polling Rate Switch", 57),
        ],
    ),
    (
        "Multimedia",
        [
            ("Play / Pause", 42),
            ("Stop", 41),
            ("Next Track", 39),
            ("Previous Track", 40),
            ("Volume Up", 43),
            ("Volume Down", 44),
            ("Mute", 45),
            ("Media Player", 46),
        ],
    ),
    (
        "Windows Shortcuts",
        [
            ("Cut (Ctrl+X)", 17),
            ("Copy (Ctrl+C)", 18),
            ("Paste (Ctrl+V)", 19),
            ("Select All (Ctrl+A)", 20),
            ("Find (Ctrl+F)", 21),
            ("New (Ctrl+N)", 22),
            ("Print (Ctrl+P)", 23),
            ("Save (Ctrl+S)", 24),
            ("Switch Window (Alt+Tab)", 25),
            ("Close Window (Alt+F4)", 26),
            ("Explorer (Win+E)", 27),
            ("Run (Win+R)", 28),
            ("Show Desktop (Win+D)", 29),
            ("Lock Screen (Win+L)", 30),
        ],
    ),
    (
        "Profile & Lighting",
        [
            ("Profile Switch", 54),
            ("Mode Switch", 59),
            ("LED Mode Switch", 58),
            ("Switch Profile 1", 31),
            ("Switch Profile 2", 32),
            ("Switch Profile 3", 33),
            ("Switch Profile 4", 34),
            ("Switch Profile 5", 35),
            ("Next Profile", 36),
            ("Previous Profile", 37),
        ],
    ),
]


class ButtonAssignDialog(Gtk.Window):
    """Modal editor matching RDCfg.exe button function categories + custom Fire/Sniper/Key/Macro."""

    def __init__(
        self,
        parent: Gtk.Window,
        btn_label: str,
        current: ButtonAssignment,
        macros: dict[str, MacroData],
        on_save: Callable[[ButtonAssignment], None],
    ) -> None:
        super().__init__(transient_for=parent, modal=True, title=f"Assign Button: {btn_label}")
        self.set_default_size(520, 440)
        self.on_save = on_save
        self.macros = macros
        self._result = ButtonAssignment(
            fun=current.fun,
            mod_mask=current.mod_mask,
            hid_key=current.hid_key,
            fire_target=current.fire_target,
            fire_count=current.fire_count,
            fire_interval_ms=current.fire_interval_ms,
            sniper_dpi=current.sniper_dpi,
            macro_name=current.macro_name,
            macro_slot=current.macro_slot,
            macro_loop_type=current.macro_loop_type,
            macro_loop_count=current.macro_loop_count,
        )

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(14)
        root.set_margin_bottom(14)
        root.set_margin_start(14)
        root.set_margin_end(14)
        self.set_child(root)

        hdr = Gtk.Label(label=f"Configuring {btn_label}")
        hdr.add_css_class("rd-section-title")
        hdr.set_halign(Gtk.Align.START)
        root.append(hdr)

        self.notebook = Gtk.Notebook()
        self.notebook.set_vexpand(True)
        root.append(self.notebook)

        # Tab 1: Standard Functions (Mouse, DPI, Media, Shortcuts, Profile, Disable)
        std_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        std_box.set_margin_top(10)
        std_box.set_margin_start(10)
        std_box.set_margin_end(10)
        std_box.set_margin_bottom(10)

        self.cat_combo = Gtk.ComboBoxText()
        for cat_name, _ in FUNCTION_CATEGORIES:
            self.cat_combo.append_text(cat_name)
        self.cat_combo.append_text("Disable")
        self.cat_combo.connect("changed", self._on_cat_changed)
        std_box.append(Gtk.Label(label="Category:", xalign=0))
        std_box.append(self.cat_combo)

        self.fn_combo = Gtk.ComboBoxText()
        std_box.append(Gtk.Label(label="Function:", xalign=0))
        std_box.append(self.fn_combo)
        self.notebook.append_page(std_box, Gtk.Label(label="Preset Function"))

        # Tab 2: Keyboard Key / Combo
        key_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        key_box.set_margin_top(12)
        key_box.set_margin_start(12)
        key_box.set_margin_end(12)

        key_box.append(Gtk.Label(label="Modifiers:", xalign=0))
        mod_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.mod_checks: dict[int, Gtk.CheckButton] = {}
        for bit, name in MODIFIER_FLAGS:
            chk = Gtk.CheckButton(label=name)
            chk.set_active(bool(current.mod_mask & bit))
            self.mod_checks[bit] = chk
            mod_row.append(chk)
        key_box.append(mod_row)

        key_box.append(Gtk.Label(label="Key (click Capture and press any key, or choose below):", xalign=0))
        cap_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.capture_btn = Gtk.ToggleButton(label="Click Here & Press Key")
        self.capture_btn.add_css_class("rd-secondary-btn")
        cap_row.append(self.capture_btn)

        self.key_combo = Gtk.ComboBoxText()
        self._sorted_keys = sorted(HID_KEY_NAMES.items(), key=lambda kv: kv[0])
        for code, name in self._sorted_keys:
            self.key_combo.append(str(code), f"{name} (0x{code:02X})")
        if current.hid_key:
            self.key_combo.set_active_id(str(current.hid_key))
        else:
            self.key_combo.set_active_id(str(0x04))
        self.key_combo.set_hexpand(True)
        cap_row.append(self.key_combo)
        key_box.append(cap_row)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_capture_key)
        self.add_controller(key_ctrl)

        self.notebook.append_page(key_box, Gtk.Label(label="Keyboard Key"))

        # Tab 3: Fire Key
        fire_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        fire_box.set_margin_top(12)
        fire_box.set_margin_start(12)
        fire_box.set_margin_end(12)

        fire_box.append(Gtk.Label(label="Fire Key Repeat Count (1–255):", xalign=0))
        self.fire_count_spin = Gtk.SpinButton.new_with_range(1, 255, 1)
        self.fire_count_spin.set_value(current.fire_count)
        fire_box.append(self.fire_count_spin)

        fire_box.append(Gtk.Label(label="Interval Delay (10–2550 ms, step 10 ms):", xalign=0))
        self.fire_interval_spin = Gtk.SpinButton.new_with_range(10, 2550, 10)
        self.fire_interval_spin.set_value(current.fire_interval_ms)
        fire_box.append(self.fire_interval_spin)

        fire_box.append(Gtk.Label(label="Fire Target (default Left Click):", xalign=0))
        self.fire_target_combo = Gtk.ComboBoxText()
        self.fire_target_combo.append("129", "Left Click (0x81)")
        self.fire_target_combo.append("130", "Right Click (0x82)")
        self.fire_target_combo.append("131", "Middle Click (0x83)")
        for code, name in self._sorted_keys:
            if code < 0xE0:
                self.fire_target_combo.append(str(code), f"Key: {name}")
        self.fire_target_combo.set_active_id(str(current.fire_target or 0x81))
        fire_box.append(self.fire_target_combo)

        self.notebook.append_page(fire_box, Gtk.Label(label="Fire Key"))

        # Tab 4: Sniper Key
        sniper_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        sniper_box.set_margin_top(12)
        sniper_box.set_margin_start(12)
        sniper_box.set_margin_end(12)
        sniper_box.append(Gtk.Label(label="Temporary Sniper DPI while button is held (200–12400):", xalign=0))
        self.sniper_spin = Gtk.SpinButton.new_with_range(200, 12400, 100)
        self.sniper_spin.set_value(current.sniper_dpi)
        sniper_box.append(self.sniper_spin)
        self.notebook.append_page(sniper_box, Gtk.Label(label="Sniper Key"))

        # Tab 5: Macro
        macro_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        macro_box.set_margin_top(12)
        macro_box.set_margin_start(12)
        macro_box.set_margin_end(12)
        macro_box.append(Gtk.Label(label="Select Macro:", xalign=0))
        self.macro_combo = Gtk.ComboBoxText()
        for mname in sorted(macros.keys()):
            self.macro_combo.append(mname, mname)
        if current.macro_name and current.macro_name in macros:
            self.macro_combo.set_active_id(current.macro_name)
        elif macros:
            self.macro_combo.set_active(0)
        macro_box.append(self.macro_combo)

        macro_box.append(Gtk.Label(label="Loop Mode:", xalign=0))
        self.macro_loop_combo = Gtk.ComboBoxText()
        self.macro_loop_combo.append("0", "Repeat N times")
        self.macro_loop_combo.append("1", "Repeat while key held")
        self.macro_loop_combo.append("2", "Repeat until any key pressed")
        self.macro_loop_combo.set_active_id(str(current.macro_loop_type))
        macro_box.append(self.macro_loop_combo)

        macro_box.append(Gtk.Label(label="Loop Count (1–65535):", xalign=0))
        self.macro_count_spin = Gtk.SpinButton.new_with_range(1, 65535, 1)
        self.macro_count_spin.set_value(current.macro_loop_count)
        macro_box.append(self.macro_count_spin)

        self.notebook.append_page(macro_box, Gtk.Label(label="Macro"))

        # Pre-select appropriate tab and category
        self._init_selection(current)

        # Bottom buttons
        btn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_bar.set_halign(Gtk.Align.END)
        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.add_css_class("rd-secondary-btn")
        cancel_btn.connect("clicked", lambda *_: self.close())
        ok_btn = Gtk.Button(label="OK")
        ok_btn.add_css_class("rd-apply-btn")
        ok_btn.connect("clicked", self._on_ok)
        btn_bar.append(cancel_btn)
        btn_bar.append(ok_btn)
        root.append(btn_bar)

    def _init_selection(self, cur: ButtonAssignment) -> None:
        if cur.fun in (6, 7):
            self.cat_combo.set_active(0)
            self.notebook.set_current_page(1)
            return
        if cur.fun == 12:
            self.cat_combo.set_active(0)
            self.notebook.set_current_page(2)
            return
        if cur.fun == 55:
            self.cat_combo.set_active(0)
            self.notebook.set_current_page(3)
            return
        if cur.fun in (200, 510):
            self.cat_combo.set_active(0)
            self.notebook.set_current_page(4)
            return
        if cur.fun == 16:
            self.cat_combo.set_active(len(FUNCTION_CATEGORIES))
            self.notebook.set_current_page(0)
            return
        for c_idx, (_, items) in enumerate(FUNCTION_CATEGORIES):
            for f_idx, (_, fid) in enumerate(items):
                if fid == cur.fun:
                    self.cat_combo.set_active(c_idx)
                    self.fn_combo.set_active(f_idx)
                    self.notebook.set_current_page(0)
                    return
        self.cat_combo.set_active(0)

    def _on_cat_changed(self, combo: Gtk.ComboBoxText) -> None:
        self.fn_combo.remove_all()
        idx = combo.get_active()
        if idx < 0:
            return
        if idx == len(FUNCTION_CATEGORIES):
            self.fn_combo.append("16", "Disable")
            self.fn_combo.set_active(0)
            return
        _, items = FUNCTION_CATEGORIES[idx]
        for label, fid in items:
            self.fn_combo.append(str(fid), label)
        self.fn_combo.set_active(0)

    def _on_capture_key(self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if not self.capture_btn.get_active():
            return False
        hid = gdk_keyval_to_hid(keyval)
        if hid == 0:
            return True
        if 0xE0 <= hid <= 0xE7:
            # Modifier only pressed; let user pick non-modifier key or finish
            return True
        mods = gdk_state_to_mod_mask(state)
        for bit, chk in self.mod_checks.items():
            chk.set_active(bool(mods & bit))
        self.key_combo.set_active_id(str(hid))
        self.capture_btn.set_active(False)
        return True

    def _on_ok(self, _btn: Gtk.Button) -> None:
        page = self.notebook.get_current_page()
        if page == 0:
            fid_str = self.fn_combo.get_active_id()
            fid = int(fid_str) if fid_str else 16
            res = ButtonAssignment(fun=fid)
        elif page == 1:
            mod_mask = 0
            for bit, chk in self.mod_checks.items():
                if chk.get_active():
                    mod_mask |= bit
            hid = int(self.key_combo.get_active_id() or "4")
            res = ButtonAssignment(fun=7 if mod_mask else 6, mod_mask=mod_mask, hid_key=hid)
        elif page == 2:
            target = int(self.fire_target_combo.get_active_id() or "129")
            res = ButtonAssignment(
                fun=12,
                fire_target=target,
                fire_count=int(self.fire_count_spin.get_value()),
                fire_interval_ms=int(self.fire_interval_spin.get_value()),
            )
        elif page == 3:
            res = ButtonAssignment(fun=55, sniper_dpi=int(self.sniper_spin.get_value()))
        else:
            mname = self.macro_combo.get_active_id() or ""
            if not mname:
                res = ButtonAssignment(fun=16)
            else:
                res = ButtonAssignment(
                    fun=200,
                    macro_name=mname,
                    macro_loop_type=int(self.macro_loop_combo.get_active_id() or "0"),
                    macro_loop_count=int(self.macro_count_spin.get_value()),
                )
        self.on_save(res)
        self.close()


class CustomizeTab(Gtk.Box):
    """Button assignment view with Top/Side 2858 mouse images and interactive callout pins."""

    def __init__(
        self,
        get_macros: Callable[[], dict[str, MacroData]],
        on_modified: Callable[[], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(14)
        self.set_margin_end(14)

        self.get_macros = get_macros
        self.on_modified = on_modified
        self.profile: Optional[ProfileData] = None
        self.selected_btn_id: int = 0
        self.current_view: str = "top"

        self._assign_buttons: dict[int, Gtk.Button] = {}
        self._row_boxes: dict[int, Gtk.Box] = {}
        self._pin_buttons: dict[int, Gtk.Button] = {}

        # Left Panel: Scrollable list of all 21 buttons
        left_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left_card.add_css_class("rd-card")
        left_card.set_size_request(365, -1)

        left_title = Gtk.Label(label="BUTTON ASSIGNMENT")
        left_title.add_css_class("rd-section-title")
        left_title.set_halign(Gtk.Align.START)
        left_card.append(left_title)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        scroll.set_child(list_box)
        left_card.append(scroll)

        top_hdr = Gtk.Label(label="TOP BUTTONS", xalign=0)
        top_hdr.add_css_class("rd-brand-sub")
        list_box.append(top_hdr)

        for btn_id, _hw, view, label in BUTTON_SLOTS_2858:
            if btn_id == 20:
                side_hdr = Gtk.Label(label="SIDE GRID (12 BUTTONS)", xalign=0)
                side_hdr.add_css_class("rd-brand-sub")
                side_hdr.set_margin_top(6)
                list_box.append(side_hdr)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.add_css_class("rd-btn-row")
            lbl = Gtk.Label(label=label, xalign=0)
            lbl.set_size_request(130, -1)
            row.append(lbl)

            assign_btn = Gtk.Button(label="...")
            assign_btn.add_css_class("rd-assign-btn")
            assign_btn.set_hexpand(True)
            assign_btn.connect("clicked", lambda _b, bid=btn_id, v=view: self._edit_button(bid, v))
            row.append(assign_btn)

            self._assign_buttons[btn_id] = assign_btn
            self._row_boxes[btn_id] = row
            list_box.append(row)

        self.append(left_card)

        # Right Panel: Mouse Diagram + Top/Side Switch + Selected Button Quick Info
        right_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right_card.add_css_class("rd-card")
        right_card.set_hexpand(True)
        right_card.set_vexpand(True)

        view_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title_lbl = Gtk.Label(label="REDRAGON M901-2 HARDWARE LAYOUT")
        title_lbl.add_css_class("rd-section-title")
        title_lbl.set_hexpand(True)
        title_lbl.set_halign(Gtk.Align.START)
        view_bar.append(title_lbl)

        self.top_view_btn = Gtk.ToggleButton(label="Top View (9)")
        self.side_view_btn = Gtk.ToggleButton(label="Side View (12)")
        self.top_view_btn.add_css_class("rd-nav-btn")
        self.side_view_btn.add_css_class("rd-nav-btn")
        self.top_view_btn.set_active(True)
        self.top_view_btn.connect("toggled", self._on_view_toggled, "top")
        self.side_view_btn.connect("toggled", self._on_view_toggled, "side")
        view_bar.append(self.top_view_btn)
        view_bar.append(self.side_view_btn)
        right_card.append(view_bar)

        self.view_stack = Gtk.Stack()
        self.view_stack.set_vexpand(True)
        self.view_stack.set_hexpand(True)
        self.view_stack.set_halign(Gtk.Align.CENTER)
        self.view_stack.set_valign(Gtk.Align.CENTER)

        self.view_stack.add_named(
            self._build_mouse_diagram(SKIN_DIR / "mouse" / "2858.png", 460, 318, TOP_PIN_COORDS, "top"),
            "top",
        )
        self.view_stack.add_named(
            self._build_mouse_diagram(SKIN_DIR / "mouse" / "2858_Side.png", 480, 258, SIDE_PIN_COORDS, "side"),
            "side",
        )
        right_card.append(self.view_stack)

        hint = Gtk.Label(
            label="Click any numbered pin on the mouse or any row on the left to remap its function."
        )
        hint.set_opacity(0.75)
        right_card.append(hint)

        self.append(right_card)

    def _build_mouse_diagram(
        self,
        img_path: Path,
        width: int,
        height: int,
        coords: dict[int, tuple[float, float, str]],
        view_name: str,
    ) -> Gtk.Widget:
        fixed = Gtk.Fixed()
        fixed.set_size_request(width, height)

        pic = Gtk.Picture.new_for_filename(str(img_path))
        pic.set_size_request(width, height)
        pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        fixed.put(pic, 0, 0)

        for btn_id, (nx, ny, text) in coords.items():
            pin = Gtk.Button(label=text)
            pin.add_css_class("rd-pin")
            pin.connect("clicked", lambda _b, bid=btn_id, v=view_name: self._edit_button(bid, v))
            self._pin_buttons[btn_id] = pin
            half = 14 if len(text) > 1 else 13
            fixed.put(pin, int(nx * width) - half, int(ny * height) - 13)

        return fixed

    def _on_view_toggled(self, btn: Gtk.ToggleButton, view: str) -> None:
        if not btn.get_active():
            return
        self.current_view = view
        if view == "top":
            self.side_view_btn.set_active(False)
        else:
            self.top_view_btn.set_active(False)
        self.view_stack.set_visible_child_name(view)

    def set_profile(self, profile: ProfileData) -> None:
        self.profile = profile
        self.refresh_labels()

    def refresh_labels(self) -> None:
        if self.profile is None:
            return
        for btn_id, _hw, _view, _lbl in BUTTON_SLOTS_2858:
            assign = self.profile.buttons.get(btn_id)
            text = assign.label() if assign else "Disable"
            if btn_id in self._assign_buttons:
                self._assign_buttons[btn_id].set_label(text)
            row = self._row_boxes.get(btn_id)
            pin = self._pin_buttons.get(btn_id)
            if row is not None:
                if btn_id == self.selected_btn_id:
                    row.remove_css_class("rd-btn-row")
                    row.add_css_class("rd-btn-row-selected")
                else:
                    row.remove_css_class("rd-btn-row-selected")
                    row.add_css_class("rd-btn-row")
            if pin is not None:
                if btn_id == self.selected_btn_id:
                    pin.add_css_class("rd-pin-active")
                else:
                    pin.remove_css_class("rd-pin-active")

    def _edit_button(self, btn_id: int, view: str) -> None:
        if self.profile is None:
            return
        self.selected_btn_id = btn_id
        if view != self.current_view:
            if view == "top":
                self.top_view_btn.set_active(True)
            else:
                self.side_view_btn.set_active(True)
        self.refresh_labels()

        btn_label = next((lbl for bid, _, _, lbl in BUTTON_SLOTS_2858 if bid == btn_id), f"Button {btn_id}")
        current = self.profile.buttons.get(btn_id, ButtonAssignment(fun=16))
        root_win = self.get_root()
        if not isinstance(root_win, Gtk.Window):
            return

        def on_save(new_assign: ButtonAssignment) -> None:
            if self.profile is not None:
                self.profile.buttons[btn_id] = new_assign
                self.refresh_labels()
                self.on_modified()

        dlg = ButtonAssignDialog(root_win, btn_label, current, self.get_macros(), on_save)
        dlg.present()
