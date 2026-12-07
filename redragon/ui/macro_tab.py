"""MACRO tab: hardware macro list, key/mouse recorder, event editor, loop modes, .MSMACRO I/O."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

from ..profile_store import ProfileStore, load_macro_file, save_macro_file
from ..protocol import MAX_MACRO_EVENTS, MacroData, MacroEvent
from .key_utils import gdk_keyval_to_hid


class MacroTab(Gtk.Box):
    """Macro editor, live recorder, loop selector, and .MSMACRO importer/exporter."""

    def __init__(
        self,
        store: ProfileStore,
        on_macros_changed: Callable[[], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(14)
        self.set_margin_end(14)

        self.store = store
        self.on_macros_changed = on_macros_changed
        self.macros: dict[str, MacroData] = {}
        self.current_name: Optional[str] = None
        self._updating = False

        self._recording = False
        self._last_event_ts: Optional[float] = None
        self._pressed_hid_keys: set[int] = set()
        self._root_key_ctrl: Optional[Gtk.EventControllerKey] = None
        self._attached_root: Optional[Gtk.Widget] = None

        # ── Column 1: Macro List ──
        left_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left_card.add_css_class("rd-card")
        left_card.set_size_request(230, -1)

        m_title = Gtk.Label(label="MACRO LIST", xalign=0)
        m_title.add_css_class("rd-section-title")
        left_card.append(m_title)

        scroll_list = Gtk.ScrolledWindow()
        scroll_list.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll_list.set_vexpand(True)

        self._macro_listbox = Gtk.ListBox()
        self._macro_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._macro_listbox.connect("row-selected", self._on_macro_selected)
        macro_ph = Gtk.Label(
            label="No macros yet.\nClick New or Import .MSMACRO below.",
            justify=Gtk.Justification.CENTER,
        )
        macro_ph.set_wrap(True)
        macro_ph.add_css_class("rd-empty-hint")
        self._macro_listbox.set_placeholder(macro_ph)
        scroll_list.set_child(self._macro_listbox)
        left_card.append(scroll_list)

        btn_grid1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        new_btn = Gtk.Button(label="New")
        new_btn.add_css_class("rd-secondary-btn")
        new_btn.set_hexpand(True)
        new_btn.connect("clicked", self._on_new_clicked)
        ren_btn = Gtk.Button(label="Rename")
        ren_btn.add_css_class("rd-secondary-btn")
        ren_btn.set_hexpand(True)
        ren_btn.connect("clicked", self._on_rename_clicked)
        del_btn = Gtk.Button(label="Delete")
        del_btn.add_css_class("rd-secondary-btn")
        del_btn.set_hexpand(True)
        del_btn.connect("clicked", self._on_delete_clicked)
        btn_grid1.append(new_btn)
        btn_grid1.append(ren_btn)
        btn_grid1.append(del_btn)
        left_card.append(btn_grid1)

        btn_grid2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        imp_btn = Gtk.Button(label="Import .MSMACRO")
        imp_btn.add_css_class("rd-secondary-btn")
        imp_btn.set_hexpand(True)
        imp_btn.connect("clicked", self._on_import_clicked)
        exp_btn = Gtk.Button(label="Export")
        exp_btn.add_css_class("rd-secondary-btn")
        exp_btn.set_hexpand(True)
        exp_btn.connect("clicked", self._on_export_clicked)
        btn_grid2.append(imp_btn)
        btn_grid2.append(exp_btn)
        left_card.append(btn_grid2)

        self.append(left_card)

        # ── Column 2: Macro Events Timeline ──
        mid_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        mid_card.add_css_class("rd-card")
        mid_card.set_hexpand(True)

        ev_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ev_title = Gtk.Label(label="ACTION SEQUENCE", xalign=0)
        ev_title.add_css_class("rd-section-title")
        ev_title.set_hexpand(True)
        ev_hdr.append(ev_title)

        self._count_lbl = Gtk.Label(label=f"0 / {MAX_MACRO_EVENTS}")
        ev_hdr.append(self._count_lbl)
        mid_card.append(ev_hdr)

        ev_scroll = Gtk.ScrolledWindow()
        ev_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        ev_scroll.set_vexpand(True)

        self._event_listbox = Gtk.ListBox()
        self._event_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        ev_ph = Gtk.Label(
            label="No recorded actions yet.\nSelect/create a macro, then click Start Recording or use + Delay / + Click below.",
            justify=Gtk.Justification.CENTER,
        )
        ev_ph.set_wrap(True)
        ev_ph.add_css_class("rd-empty-hint")
        self._event_listbox.set_placeholder(ev_ph)
        ev_scroll.set_child(self._event_listbox)
        mid_card.append(ev_scroll)

        edit_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for label, cb in (
            ("Up", self._on_move_up),
            ("Down", self._on_move_down),
            ("Edit Delay", self._on_edit_delay),
            ("Delete", self._on_delete_event),
            ("Clear", self._on_clear_events),
        ):
            b = Gtk.Button(label=label)
            b.add_css_class("rd-secondary-btn")
            b.connect("clicked", cb)
            edit_bar.append(b)
        mid_card.append(edit_bar)

        # Quick Manual Insert Bar
        ins_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ins_bar.append(Gtk.Label(label="Insert:"))
        self._manual_delay_spin = Gtk.SpinButton.new_with_range(10, 65000, 10)
        self._manual_delay_spin.set_value(50)
        self._manual_delay_spin.set_width_chars(6)
        ins_bar.append(self._manual_delay_spin)

        add_delay_btn = Gtk.Button(label="+ Delay (ms)")
        add_delay_btn.add_css_class("rd-secondary-btn")
        add_delay_btn.connect("clicked", self._on_insert_delay)
        ins_bar.append(add_delay_btn)

        for label, mask in (("L-Click", 1), ("R-Click", 2), ("M-Click", 4), ("Back", 8), ("Fwd", 16)):
            mb = Gtk.Button(label=f"+ {label}")
            mb.add_css_class("rd-secondary-btn")
            mb.connect("clicked", self._on_insert_mouse_click, mask)
            ins_bar.append(mb)
        mid_card.append(ins_bar)

        self.append(mid_card)

        # ── Column 3: Recorder, Delay Mode, Loop Options ──
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right_col.set_size_request(290, -1)

        rec_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rec_card.add_css_class("rd-card")

        r_title = Gtk.Label(label="RECORD MACRO", xalign=0)
        r_title.add_css_class("rd-section-title")
        rec_card.append(r_title)

        self._record_btn = Gtk.ToggleButton(label="Start Recording")
        self._record_btn.add_css_class("rd-secondary-btn")
        self._record_btn.connect("toggled", self._on_record_toggled)
        rec_card.append(self._record_btn)

        # Dedicated Mouse Click Capture Pad
        self._mouse_pad = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._mouse_pad.add_css_class("rd-btn-row")
        self._mouse_pad.set_size_request(-1, 64)
        self._mouse_pad_lbl = Gtk.Label(
            label="While recording: type any keys\nor click inside this pad for Left/Right/Middle",
            justify=Gtk.Justification.CENTER,
        )
        self._mouse_pad_lbl.set_wrap(True)
        self._mouse_pad_lbl.set_vexpand(True)
        self._mouse_pad.append(self._mouse_pad_lbl)

        pad_gesture = Gtk.GestureClick()
        pad_gesture.set_button(0)  # capture all mouse buttons 1,2,3
        pad_gesture.connect("pressed", self._on_pad_pressed)
        pad_gesture.connect("released", self._on_pad_released)
        self._mouse_pad.add_controller(pad_gesture)
        rec_card.append(self._mouse_pad)

        # Delay Mode
        d_title = Gtk.Label(label="DELAY OPTIONS", xalign=0)
        d_title.add_css_class("rd-section-title")
        d_title.set_margin_top(6)
        rec_card.append(d_title)

        self._delay_real = Gtk.CheckButton(label="Record Real Delays")
        self._delay_real.set_active(True)
        self._delay_fixed = Gtk.CheckButton(label="Fixed Delay (ms)")
        self._delay_fixed.set_group(self._delay_real)
        self._delay_none = Gtk.CheckButton(label="No Delay")
        self._delay_none.set_group(self._delay_real)

        fixed_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        fixed_row.append(self._delay_fixed)
        self._fixed_spin = Gtk.SpinButton.new_with_range(10, 5000, 10)
        self._fixed_spin.set_value(50)
        fixed_row.append(self._fixed_spin)

        rec_card.append(self._delay_real)
        rec_card.append(fixed_row)
        rec_card.append(self._delay_none)
        right_col.append(rec_card)

        # Loop Mode Card
        loop_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        loop_card.add_css_class("rd-card")
        l_title = Gtk.Label(label="PLAYBACK LOOP", xalign=0)
        l_title.add_css_class("rd-section-title")
        loop_card.append(l_title)

        self._loop_count_radio = Gtk.CheckButton(label="Repeat Times:")
        self._loop_count_radio.set_active(True)
        self._loop_hold_radio = Gtk.CheckButton(label="Cycle until key is released")
        self._loop_hold_radio.set_group(self._loop_count_radio)
        self._loop_toggle_radio = Gtk.CheckButton(label="Cycle until any key pressed")
        self._loop_toggle_radio.set_group(self._loop_count_radio)

        for rb, ltype in (
            (self._loop_count_radio, 0),
            (self._loop_hold_radio, 1),
            (self._loop_toggle_radio, 2),
        ):
            rb.connect("toggled", self._on_loop_changed, ltype)

        loop_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        loop_row.append(self._loop_count_radio)
        self._loop_spin = Gtk.SpinButton.new_with_range(1, 255, 1)
        self._loop_spin.set_value(1)
        self._loop_spin.connect("value-changed", self._on_loop_spin_changed)
        loop_row.append(self._loop_spin)

        loop_card.append(loop_row)
        loop_card.append(self._loop_hold_radio)
        loop_card.append(self._loop_toggle_radio)

        save_btn = Gtk.Button(label="Save Macro")
        save_btn.add_css_class("rd-apply-btn")
        save_btn.set_margin_top(6)
        save_btn.connect("clicked", self._on_save_clicked)
        loop_card.append(save_btn)

        right_col.append(loop_card)
        self.append(right_col)

        self.connect("unmap", self._on_unmap)
        self.reload_macros()

    def reload_macros(self, select_name: Optional[str] = None) -> None:
        self.macros = self.store.list_macros()
        self._rebuild_macro_list(select_name=select_name or self.current_name)

    def get_macros(self) -> dict[str, MacroData]:
        return self.macros

    def _current_macro(self) -> Optional[MacroData]:
        if self.current_name and self.current_name in self.macros:
            return self.macros[self.current_name]
        return None

    def _rebuild_macro_list(self, select_name: Optional[str] = None) -> None:
        self._updating = True
        try:
            while child := self._macro_listbox.get_first_child():
                self._macro_listbox.remove(child)

            target_row = None
            for name in sorted(self.macros.keys()):
                row = Gtk.ListBoxRow()
                lbl = Gtk.Label(label=name, xalign=0)
                lbl.set_margin_top(6)
                lbl.set_margin_bottom(6)
                lbl.set_margin_start(8)
                lbl.set_margin_end(8)
                row.set_child(lbl)
                row._macro_name = name  # type: ignore[attr-defined]
                self._macro_listbox.append(row)
                if name == select_name:
                    target_row = row

            if target_row is None:
                target_row = self._macro_listbox.get_row_at_index(0)
            if target_row is not None:
                self._macro_listbox.select_row(target_row)
                self.current_name = target_row._macro_name  # type: ignore[attr-defined]
            else:
                self.current_name = None
        finally:
            self._updating = False
        self._refresh_current_macro_ui()

    def _on_macro_selected(self, _lb: Gtk.ListBox, row: Optional[Gtk.ListBoxRow]) -> None:
        if self._updating:
            return
        if self._recording:
            self._record_btn.set_active(False)
        self.current_name = row._macro_name if row is not None else None  # type: ignore[attr-defined]
        self._refresh_current_macro_ui()

    def _refresh_current_macro_ui(self) -> None:
        self._updating = True
        try:
            while child := self._event_listbox.get_first_child():
                self._event_listbox.remove(child)

            macro = self._current_macro()
            if macro is None:
                self._count_lbl.set_text(f"0 / {MAX_MACRO_EVENTS}")
                return

            for idx, ev in enumerate(macro.events):
                row = Gtk.ListBoxRow()
                lbl = Gtk.Label(label=f"{idx + 1:02d}.  {ev.describe()}", xalign=0)
                lbl.set_margin_top(4)
                lbl.set_margin_bottom(4)
                lbl.set_margin_start(8)
                lbl.set_margin_end(8)
                row.set_child(lbl)
                self._event_listbox.append(row)

            self._count_lbl.set_text(f"{len(macro.events)} / {MAX_MACRO_EVENTS}")
            if macro.loop_type == 1:
                self._loop_hold_radio.set_active(True)
            elif macro.loop_type == 2:
                self._loop_toggle_radio.set_active(True)
            else:
                self._loop_count_radio.set_active(True)
            self._loop_spin.set_value(max(1, min(255, macro.loop_count)))
        finally:
            self._updating = False

    def _save_current(self) -> None:
        macro = self._current_macro()
        if macro is not None:
            self.store.save_macro(macro)
            self.on_macros_changed()

    # ── Macro List CRUD ──

    def _prompt_text(self, title: str, prompt: str, initial: str, on_accept: Callable[[str], None]) -> None:
        win = Gtk.Window(title=title)
        win.set_modal(True)
        root = self.get_root()
        if isinstance(root, Gtk.Window):
            win.set_transient_for(root)
        win.set_default_size(340, 130)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.append(Gtk.Label(label=prompt, xalign=0))

        entry = Gtk.Entry()
        entry.set_text(initial)
        box.append(entry)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)
        cancel_b = Gtk.Button(label="Cancel")
        cancel_b.add_css_class("rd-secondary-btn")
        cancel_b.connect("clicked", lambda *_: win.close())
        ok_b = Gtk.Button(label="OK")
        ok_b.add_css_class("rd-apply-btn")

        def accept(*_args) -> None:
            val = entry.get_text().strip()
            win.close()
            if val:
                on_accept(val)

        ok_b.connect("clicked", accept)
        entry.connect("activate", accept)
        btns.append(cancel_b)
        btns.append(ok_b)
        box.append(btns)

        win.set_child(box)
        win.present()

    def _on_new_clicked(self, _btn: Gtk.Button) -> None:
        idx = 1
        while f"Macro{idx}" in self.macros:
            idx += 1

        def create(name: str) -> None:
            if name in self.macros:
                return
            macro = MacroData(name=name, events=[], loop_type=0, loop_count=1)
            self.store.save_macro(macro)
            self.reload_macros(select_name=name)
            self.on_macros_changed()

        self._prompt_text("New Macro", "Macro Name:", f"Macro{idx}", create)

    def _on_rename_clicked(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        if macro is None:
            return
        old_name = macro.name

        def rename(new_name: str) -> None:
            if new_name == old_name or new_name in self.macros:
                return
            self.store.delete_macro(old_name)
            macro.name = new_name
            self.store.save_macro(macro)
            self.reload_macros(select_name=new_name)
            self.on_macros_changed()

        self._prompt_text("Rename Macro", "New Macro Name:", old_name, rename)

    def _on_delete_clicked(self, _btn: Gtk.Button) -> None:
        if not self.current_name:
            return
        self.store.delete_macro(self.current_name)
        self.current_name = None
        self.reload_macros()
        self.on_macros_changed()

    def _on_import_clicked(self, _btn: Gtk.Button) -> None:
        chooser = Gtk.FileChooserNative.new(
            "Import .MSMACRO File",
            self.get_root() if isinstance(self.get_root(), Gtk.Window) else None,
            Gtk.FileChooserAction.OPEN,
            "Import",
            "Cancel",
        )
        filt = Gtk.FileFilter()
        filt.set_name("Redragon Macro (*.MSMACRO)")
        filt.add_pattern("*.MSMACRO")
        filt.add_pattern("*.msmacro")
        chooser.add_filter(filt)

        def on_resp(dlg: Gtk.FileChooserNative, resp: int) -> None:
            if resp == Gtk.ResponseType.ACCEPT:
                f = dlg.get_file()
                if f is not None and f.get_path():
                    macro = load_macro_file(Path(f.get_path()))
                    self.store.save_macro(macro)
                    self.reload_macros(select_name=macro.name)
                    self.on_macros_changed()
            dlg.destroy()

        chooser.connect("response", on_resp)
        chooser.show()

    def _on_export_clicked(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        if macro is None:
            return
        chooser = Gtk.FileChooserNative.new(
            "Export .MSMACRO File",
            self.get_root() if isinstance(self.get_root(), Gtk.Window) else None,
            Gtk.FileChooserAction.SAVE,
            "Export",
            "Cancel",
        )
        chooser.set_current_name(f"{macro.name}.MSMACRO")

        def on_resp(dlg: Gtk.FileChooserNative, resp: int) -> None:
            if resp == Gtk.ResponseType.ACCEPT:
                f = dlg.get_file()
                if f is not None and f.get_path():
                    save_macro_file(Path(f.get_path()), macro)
            dlg.destroy()

        chooser.connect("response", on_resp)
        chooser.show()

    # ── Event Editing ──

    def _selected_event_index(self) -> int:
        row = self._event_listbox.get_selected_row()
        return row.get_index() if row is not None else -1

    def _select_event_index(self, idx: int) -> None:
        row = self._event_listbox.get_row_at_index(idx)
        if row is not None:
            self._event_listbox.select_row(row)

    def _on_move_up(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        idx = self._selected_event_index()
        if macro is None or idx <= 0:
            return
        macro.events[idx - 1], macro.events[idx] = macro.events[idx], macro.events[idx - 1]
        self._refresh_current_macro_ui()
        self._select_event_index(idx - 1)
        self._save_current()

    def _on_move_down(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        idx = self._selected_event_index()
        if macro is None or idx < 0 or idx >= len(macro.events) - 1:
            return
        macro.events[idx + 1], macro.events[idx] = macro.events[idx], macro.events[idx + 1]
        self._refresh_current_macro_ui()
        self._select_event_index(idx + 1)
        self._save_current()

    def _on_edit_delay(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        idx = self._selected_event_index()
        if macro is None or idx < 0 or macro.events[idx].kind != "delay":
            return

        def update(val: str) -> None:
            try:
                ms = max(10, min(655350, int(val)))
            except ValueError:
                return
            macro.events[idx].code = ms
            self._refresh_current_macro_ui()
            self._select_event_index(idx)
            self._save_current()

        self._prompt_text("Edit Delay", "Delay (ms):", str(macro.events[idx].code), update)

    def _on_delete_event(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        idx = self._selected_event_index()
        if macro is None or idx < 0:
            return
        macro.events.pop(idx)
        self._refresh_current_macro_ui()
        if macro.events:
            self._select_event_index(min(idx, len(macro.events) - 1))
        self._save_current()

    def _on_clear_events(self, _btn: Gtk.Button) -> None:
        macro = self._current_macro()
        if macro is None:
            return
        macro.events.clear()
        self._refresh_current_macro_ui()
        self._save_current()

    def _append_event(self, ev: MacroEvent) -> bool:
        macro = self._current_macro()
        if macro is None or len(macro.events) >= MAX_MACRO_EVENTS:
            return False
        macro.events.append(ev)
        return True

    def _on_insert_delay(self, _btn: Gtk.Button) -> None:
        ms = int(self._manual_delay_spin.get_value())
        if self._append_event(MacroEvent("delay", ms)):
            self._refresh_current_macro_ui()
            self._save_current()

    def _on_insert_mouse_click(self, _btn: Gtk.Button, mask: int) -> None:
        macro = self._current_macro()
        if macro is None:
            return
        self._append_event(MacroEvent("mouse_down", mask))
        self._append_event(MacroEvent("delay", 50))
        self._append_event(MacroEvent("mouse_up", mask))
        self._refresh_current_macro_ui()
        self._save_current()

    # ── Recording Engine ──

    def _attach_root_key_controller(self) -> None:
        root = self.get_root()
        if root is None or self._attached_root is root:
            return
        self._detach_root_key_controller()
        ctrl = Gtk.EventControllerKey()
        ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        ctrl.connect("key-pressed", self._on_root_key_pressed)
        ctrl.connect("key-released", self._on_root_key_released)
        root.add_controller(ctrl)
        self._root_key_ctrl = ctrl
        self._attached_root = root

    def _detach_root_key_controller(self) -> None:
        if self._attached_root is not None and self._root_key_ctrl is not None:
            self._attached_root.remove_controller(self._root_key_ctrl)
        self._root_key_ctrl = None
        self._attached_root = None

    def _on_unmap(self, _widget: Gtk.Widget) -> None:
        if self._recording:
            self._record_btn.set_active(False)
        self._detach_root_key_controller()

    def _on_record_toggled(self, btn: Gtk.ToggleButton) -> None:
        active = btn.get_active()
        if active and self._current_macro() is None:
            # Auto-create a default macro if list is empty
            self._on_new_clicked(btn)
            btn.set_active(False)
            return

        self._recording = active
        self._last_event_ts = None
        self._pressed_hid_keys.clear()

        if active:
            self._attach_root_key_controller()
            btn.set_label("Stop Recording")
            btn.add_css_class("rd-record-active")
            self._mouse_pad.add_css_class("rd-btn-row-selected")
        else:
            self._detach_root_key_controller()
            btn.set_label("Start Recording")
            btn.remove_css_class("rd-record-active")
            self._mouse_pad.remove_css_class("rd-btn-row-selected")
            self._save_current()

    def _record_with_delay(self, ev: MacroEvent) -> None:
        macro = self._current_macro()
        if macro is None or not self._recording:
            return
        now = time.monotonic()
        if self._last_event_ts is not None:
            if self._delay_real.get_active():
                ms = max(10, round((now - self._last_event_ts) * 1000))
                self._append_event(MacroEvent("delay", ms))
            elif self._delay_fixed.get_active():
                ms = int(self._fixed_spin.get_value())
                self._append_event(MacroEvent("delay", ms))
        self._last_event_ts = now
        self._append_event(ev)
        self._refresh_current_macro_ui()
        if len(macro.events) >= MAX_MACRO_EVENTS:
            self._record_btn.set_active(False)

    def _on_root_key_pressed(
        self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, _state: Gdk.ModifierType
    ) -> bool:
        if not self._recording:
            return False
        hid = gdk_keyval_to_hid(keyval)
        if hid == 0 or hid in self._pressed_hid_keys:
            return True
        self._pressed_hid_keys.add(hid)
        self._record_with_delay(MacroEvent("key_down", hid))
        return True

    def _on_root_key_released(
        self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, _state: Gdk.ModifierType
    ) -> None:
        if not self._recording:
            return
        hid = gdk_keyval_to_hid(keyval)
        if hid == 0:
            return
        self._pressed_hid_keys.discard(hid)
        self._record_with_delay(MacroEvent("key_up", hid))

    @staticmethod
    def _gdk_btn_to_mask(button: int) -> int:
        # GDK: 1=left, 2=middle, 3=right, 8=back, 9=forward
        return {1: 1, 2: 4, 3: 2, 8: 8, 9: 16}.get(button, 0)

    def _on_pad_pressed(self, gesture: Gtk.GestureClick, _n_press: int, _x: float, _y: float) -> None:
        if not self._recording:
            return
        mask = self._gdk_btn_to_mask(gesture.get_current_button())
        if mask:
            self._record_with_delay(MacroEvent("mouse_down", mask))

    def _on_pad_released(self, gesture: Gtk.GestureClick, _n_press: int, _x: float, _y: float) -> None:
        if not self._recording:
            return
        mask = self._gdk_btn_to_mask(gesture.get_current_button())
        if mask:
            self._record_with_delay(MacroEvent("mouse_up", mask))

    def _on_loop_changed(self, btn: Gtk.CheckButton, ltype: int) -> None:
        if self._updating or not btn.get_active():
            return
        macro = self._current_macro()
        if macro is not None:
            macro.loop_type = ltype
            self._save_current()

    def _on_loop_spin_changed(self, spin: Gtk.SpinButton) -> None:
        if self._updating:
            return
        macro = self._current_macro()
        if macro is not None:
            macro.loop_count = int(spin.get_value())
            self._save_current()

    def _on_save_clicked(self, _btn: Gtk.Button) -> None:
        self._save_current()
