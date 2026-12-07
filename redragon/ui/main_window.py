"""Main application window, navigation bar, profile switcher, and hardware Apply."""

from __future__ import annotations

import copy
import threading
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from ..hid_device import HidDeviceError, RedragonHidDevice
from ..profile_store import ProfileStore, load_prof, save_prof
from ..protocol import PROFILE_COUNT, MouseState, ProfileData, RedragonProtocol
from .customize_tab import CustomizeTab
from .dpi_tab import DpiTab
from .lighting_tab import LightingTab
from .macro_tab import MacroTab

UI_DIR = Path(__file__).resolve().parent
STYLE_CSS = UI_DIR / "style.css"


class MainWindow(Gtk.ApplicationWindow):
    """Primary Redragon M901-2 Linux configuration window."""

    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title="REDRAGON Gaming Mouse — M901-2 (Linux)")
        self.set_default_size(1060, 740)
        self.add_css_class("main-bg")

        self.store = ProfileStore()
        self.state: MouseState = self.store.load_state()
        self.connected = False
        self.device_path: Optional[str] = None
        self.connection_detail = "Checking USB mouse..."
        self._dirty = False
        self._busy = False
        self._updating_profiles = False

        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_child(root_box)

        # ── Top Branding & Connection Header ──
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header.add_css_class("rd-header")

        brand_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        brand_title = Gtk.Label(label="REDRAGON GAMING MOUSE", xalign=0)
        brand_title.add_css_class("rd-brand-title")
        brand_sub = Gtk.Label(label="M901-K-2 / M901-W-2  •  PMW3327  •  USB 04d9:fc5e", xalign=0)
        brand_sub.add_css_class("rd-brand-sub")
        brand_box.append(brand_title)
        brand_box.append(brand_sub)
        header.append(brand_box)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        header.append(spacer)

        self._status_badge = Gtk.Label(label="Offline")
        self._status_badge.add_css_class("rd-status-offline")
        header.append(self._status_badge)

        self._read_btn = Gtk.Button(label="Read from Mouse")
        self._read_btn.add_css_class("rd-secondary-btn")
        self._read_btn.connect("clicked", self._on_read_mouse_clicked)
        header.append(self._read_btn)

        root_box.append(header)

        # ── 4-Tab Navigation Bar ──
        nav_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        nav_bar.add_css_class("rd-nav-bar")

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(120)
        self._stack.set_vexpand(True)

        self._macro_tab = MacroTab(self.store, self._on_macros_changed)
        self._customize_tab = CustomizeTab(self._macro_tab.get_macros, self._on_modified)
        self._dpi_tab = DpiTab(self._on_modified)
        self._lighting_tab = LightingTab(self._on_modified)

        tabs: list[tuple[str, str, Gtk.Widget]] = [
            ("customize", "CUSTOMIZE", self._customize_tab),
            ("dpi", "DPI", self._dpi_tab),
            ("lighting", "LIGHTING", self._lighting_tab),
            ("macro", "MACRO", self._macro_tab),
        ]

        self._nav_buttons: dict[str, Gtk.ToggleButton] = {}
        for tab_id, label, widget in tabs:
            self._stack.add_named(widget, tab_id)
            btn = Gtk.ToggleButton(label=label)
            btn.add_css_class("rd-nav-btn")
            btn.connect("toggled", self._on_nav_toggled, tab_id)
            nav_bar.append(btn)
            self._nav_buttons[tab_id] = btn

        self._nav_buttons["customize"].set_active(True)
        self._stack.set_visible_child_name("customize")

        root_box.append(nav_bar)
        root_box.append(self._stack)

        # ── Bottom Profile Switcher & APPLY Bar ──
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.add_css_class("rd-footer")

        prof_lbl = Gtk.Label(label="PROFILES:")
        prof_lbl.add_css_class("rd-section-title")
        prof_lbl.set_margin_bottom(0)
        footer.append(prof_lbl)

        self._profile_btns: list[Gtk.ToggleButton] = []
        for idx in range(PROFILE_COUNT):
            pb = Gtk.ToggleButton(label=f"Profile {idx + 1}")
            pb.add_css_class("rd-profile-btn")
            pb.connect("toggled", self._on_profile_toggled, idx)
            footer.append(pb)
            self._profile_btns.append(pb)

        manage_btn = Gtk.MenuButton(label="Manage Profiles")
        manage_btn.add_css_class("rd-secondary-btn")
        manage_btn.set_popover(self._build_profile_popover())
        footer.append(manage_btn)

        self._msg_lbl = Gtk.Label(label="Ready", xalign=1.0)
        self._msg_lbl.set_hexpand(True)
        footer.append(self._msg_lbl)

        self._apply_btn = Gtk.Button(label="APPLY")
        self._apply_btn.add_css_class("rd-apply-btn")
        self._apply_btn.connect("clicked", self._on_apply_clicked)
        footer.append(self._apply_btn)

        root_box.append(footer)

        # Sync initial local state, then probe live hardware cleanly
        self._sync_ui_to_state()
        self.refresh_from_hardware(initial=True)

    def _build_profile_popover(self) -> Gtk.Popover:
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)

        actions: list[tuple[str, Callable[[], None]]] = [
            ("Rename Current Profile...", self._action_rename_profile),
            ("Copy Current Profile To...", self._action_copy_profile),
            ("Import .prof Into Current...", self._action_import_prof),
            ("Export Current to .prof...", self._action_export_prof),
            ("Reset Current Profile", self._action_reset_current),
            ("Reset All 5 Profiles", self._action_reset_all),
        ]
        for label, fn in actions:
            b = Gtk.Button(label=label)
            b.add_css_class("rd-secondary-btn")
            b.connect("clicked", lambda _btn, p=pop, cb=fn: (p.popdown(), cb()))
            box.append(b)
        pop.set_child(box)
        return pop

    # ── Navigation & State Sync ──

    def _on_nav_toggled(self, btn: Gtk.ToggleButton, tab_id: str) -> None:
        if not btn.get_active():
            # Prevent unchecking the currently active tab
            if self._stack.get_visible_child_name() == tab_id:
                btn.set_active(True)
            return
        for tid, other in self._nav_buttons.items():
            if tid != tab_id and other.get_active():
                other.set_active(False)
        self._stack.set_visible_child_name(tab_id)

    def select_tab(self, tab_id: str) -> None:
        if tab_id in self._nav_buttons:
            self._nav_buttons[tab_id].set_active(True)

    def _on_profile_toggled(self, btn: Gtk.ToggleButton, idx: int) -> None:
        if self._updating_profiles:
            return
        if not btn.get_active():
            if self.state.active_profile == idx:
                btn.set_active(True)
            return
        self.select_profile(idx)

    def select_profile(self, idx: int) -> None:
        idx = max(0, min(PROFILE_COUNT - 1, idx))
        self.state.active_profile = idx
        self._sync_ui_to_state()
        if self.connected and not self._busy:
            threading.Thread(
                target=self._bg_switch_profile, args=(idx,), daemon=True
            ).start()

    def _sync_ui_to_state(self) -> None:
        self._updating_profiles = True
        try:
            active_idx = max(0, min(PROFILE_COUNT - 1, self.state.active_profile))
            for idx, pb in enumerate(self._profile_btns):
                prof_name = self.state.profiles[idx].name or f"Profile {idx + 1}"
                pb.set_label(prof_name)
                pb.set_active(idx == active_idx)
        finally:
            self._updating_profiles = False

        prof = self.state.profiles[self.state.active_profile]
        self._customize_tab.set_profile(prof)
        self._dpi_tab.set_profile(prof)
        self._lighting_tab.set_profile(prof)

    def _on_modified(self) -> None:
        self._dirty = True
        self._msg_lbl.set_text("Unsaved changes — click APPLY to write to mouse")

    def _on_macros_changed(self) -> None:
        # Refresh Customize tab summary labels in case a referenced macro changed
        if self.state.profiles:
            self._customize_tab.set_profile(self.state.profiles[self.state.active_profile])

    def _update_connection_badge(self, connected: bool, detail: str) -> None:
        self.connected = connected
        self.connection_detail = detail
        if connected:
            self._status_badge.remove_css_class("rd-status-offline")
            self._status_badge.add_css_class("rd-status-ok")
            self._status_badge.set_text(f"Connected ({detail})")
            self._status_badge.set_tooltip_text(f"Redragon M901-2 active on {detail}")
        else:
            self._status_badge.remove_css_class("rd-status-ok")
            self._status_badge.add_css_class("rd-status-offline")
            self._status_badge.set_text("Offline / Demo Mode")
            self._status_badge.set_tooltip_text(
                f"{detail}\nInstall 99-redragon-m901.rules if permission is denied."
            )

    # ── Hardware I/O ──

    def _on_read_mouse_clicked(self, _btn: Gtk.Button) -> None:
        self.refresh_from_hardware(initial=False)

    def refresh_from_hardware(self, initial: bool = False) -> None:
        if self._busy:
            return
        dev = RedragonHidDevice()
        if not dev.open():
            err = dev.last_error or "Mouse not detected"
            self._update_connection_badge(False, err)
            self._msg_lbl.set_text(
                f"Offline mode ({err})" if initial else f"Read skipped: {err}"
            )
            return

        path = dev.device_path or "/dev/hidraw*"
        try:
            proto = RedragonProtocol(dev)
            hw_state = proto.read_all(existing_profiles=self.state.profiles)
            self.state = hw_state
            self.store.save_state(self.state)
            self._dirty = False
            self._update_connection_badge(True, path)
            self._sync_ui_to_state()
            self._msg_lbl.set_text(
                f"Synced from mouse ({path}) • Profile {self.state.active_profile + 1} active"
            )
        except Exception as exc:
            self._update_connection_badge(False, str(exc))
            self._msg_lbl.set_text(f"Hardware read failed: {exc}")
        finally:
            dev.close()

    def _bg_switch_profile(self, idx: int) -> None:
        dev = RedragonHidDevice()
        if not dev.open():
            return
        try:
            RedragonProtocol(dev).switch_active_profile(idx)
            self.store.save_state(self.state)
            GLib.idle_add(
                self._msg_lbl.set_text,
                f"Switched active mouse profile to {self.state.profiles[idx].name}",
            )
        except Exception as exc:
            GLib.idle_add(self._msg_lbl.set_text, f"Profile switch failed: {exc}")
        finally:
            dev.close()

    def _on_apply_clicked(self, _btn: Gtk.Button) -> None:
        if self._busy:
            return
        self._busy = True
        self._apply_btn.set_sensitive(False)
        self._read_btn.set_sensitive(False)
        self._msg_lbl.set_text("Saving and writing to mouse flash...")

        state_copy = copy.deepcopy(self.state)
        macros_copy = copy.deepcopy(self._macro_tab.get_macros())

        def worker() -> None:
            self.store.save_state(state_copy)
            dev = RedragonHidDevice()
            if not dev.open():
                err = dev.last_error or "Mouse not connected"
                GLib.idle_add(self._finish_apply, False, False, f"Saved locally (Offline: {err})", "")
                return
            path = dev.device_path or "/dev/hidraw*"
            try:
                proto = RedragonProtocol(dev)
                proto.apply_all(state_copy, macros=macros_copy)
                GLib.idle_add(
                    self._finish_apply,
                    True,
                    True,
                    f"Applied all 5 profiles & macros to mouse ({path})",
                    path,
                )
            except (HidDeviceError, OSError, ValueError) as exc:
                GLib.idle_add(self._finish_apply, False, True, f"Hardware write error: {exc}", path)
            finally:
                dev.close()

        threading.Thread(target=worker, daemon=True).start()

    def _finish_apply(self, hw_ok: bool, device_found: bool, msg: str, path: str) -> bool:
        self._busy = False
        self._apply_btn.set_sensitive(True)
        self._read_btn.set_sensitive(True)
        if hw_ok:
            self._dirty = False
            self._update_connection_badge(True, path)
        elif not device_found:
            self._update_connection_badge(False, msg)
        self._msg_lbl.set_text(msg)
        return False

    # ── Profile Management Actions ──

    def _prompt_text(self, title: str, label: str, initial: str, on_ok: Callable[[str], None]) -> None:
        win = Gtk.Window(title=title)
        win.set_modal(True)
        win.set_transient_for(self)
        win.set_default_size(340, 125)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.append(Gtk.Label(label=label, xalign=0))

        entry = Gtk.Entry()
        entry.set_text(initial)
        box.append(entry)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)
        c_btn = Gtk.Button(label="Cancel")
        c_btn.add_css_class("rd-secondary-btn")
        c_btn.connect("clicked", lambda *_: win.close())
        ok_btn = Gtk.Button(label="OK")
        ok_btn.add_css_class("rd-apply-btn")

        def accept(*_args) -> None:
            txt = entry.get_text().strip()
            win.close()
            if txt:
                on_ok(txt)

        ok_btn.connect("clicked", accept)
        entry.connect("activate", accept)
        btns.append(c_btn)
        btns.append(ok_btn)
        box.append(btns)
        win.set_child(box)
        win.present()

    def _action_rename_profile(self) -> None:
        idx = self.state.active_profile
        cur = self.state.profiles[idx]

        def apply_name(name: str) -> None:
            cur.name = name
            self.store.save_state(self.state)
            self._sync_ui_to_state()
            self._msg_lbl.set_text(f"Renamed Profile {idx + 1} to '{name}'")

        self._prompt_text("Rename Profile", "Profile Name:", cur.name or f"Profile {idx + 1}", apply_name)

    def _action_copy_profile(self) -> None:
        src_idx = self.state.active_profile
        win = Gtk.Window(title="Copy Profile")
        win.set_modal(True)
        win.set_transient_for(self)
        win.set_default_size(320, 160)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(14)
        box.set_margin_bottom(14)
        box.set_margin_start(14)
        box.set_margin_end(14)
        box.append(Gtk.Label(label=f"Copy Profile {src_idx + 1} settings to:", xalign=0))

        combo = Gtk.DropDown.new_from_strings([f"Profile {i + 1}" for i in range(PROFILE_COUNT)])
        combo.set_selected((src_idx + 1) % PROFILE_COUNT)
        box.append(combo)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)
        c_btn = Gtk.Button(label="Cancel")
        c_btn.add_css_class("rd-secondary-btn")
        c_btn.connect("clicked", lambda *_: win.close())
        ok_btn = Gtk.Button(label="Copy")
        ok_btn.add_css_class("rd-apply-btn")

        def do_copy(*_args) -> None:
            dst_idx = combo.get_selected()
            win.close()
            if dst_idx != src_idx and 0 <= dst_idx < PROFILE_COUNT:
                dst_name = self.state.profiles[dst_idx].name
                copied = copy.deepcopy(self.state.profiles[src_idx])
                copied.name = dst_name
                self.state.profiles[dst_idx] = copied
                self._sync_ui_to_state()
                self._on_modified()
                self._msg_lbl.set_text(
                    f"Copied Profile {src_idx + 1} -> Profile {dst_idx + 1}. Click APPLY to write."
                )

        ok_btn.connect("clicked", do_copy)
        btns.append(c_btn)
        btns.append(ok_btn)
        box.append(btns)
        win.set_child(box)
        win.present()

    def _action_import_prof(self) -> None:
        chooser = Gtk.FileChooserNative.new(
            "Import Windows .prof Profile",
            self,
            Gtk.FileChooserAction.OPEN,
            "Import",
            "Cancel",
        )
        filt = Gtk.FileFilter()
        filt.set_name("Redragon Profile (*.prof)")
        filt.add_pattern("*.prof")
        chooser.add_filter(filt)

        def on_resp(dlg: Gtk.FileChooserNative, resp: int) -> None:
            if resp == Gtk.ResponseType.ACCEPT:
                f = dlg.get_file()
                if f is not None and f.get_path():
                    idx = self.state.active_profile
                    prof = load_prof(Path(f.get_path()), profile_name=self.state.profiles[idx].name)
                    self.state.profiles[idx] = prof
                    self._sync_ui_to_state()
                    self._on_modified()
                    self._msg_lbl.set_text(f"Imported .prof into Profile {idx + 1}. Click APPLY to write.")
            dlg.destroy()

        chooser.connect("response", on_resp)
        chooser.show()

    def _action_export_prof(self) -> None:
        idx = self.state.active_profile
        prof = self.state.profiles[idx]
        chooser = Gtk.FileChooserNative.new(
            "Export Profile to .prof",
            self,
            Gtk.FileChooserAction.SAVE,
            "Export",
            "Cancel",
        )
        chooser.set_current_name(f"profile {idx + 1}.prof")

        def on_resp(dlg: Gtk.FileChooserNative, resp: int) -> None:
            if resp == Gtk.ResponseType.ACCEPT:
                f = dlg.get_file()
                if f is not None and f.get_path():
                    save_prof(Path(f.get_path()), prof)
                    self._msg_lbl.set_text(f"Exported Profile {idx + 1} to {f.get_path()}")
            dlg.destroy()

        chooser.connect("response", on_resp)
        chooser.show()

    def _action_reset_current(self) -> None:
        idx = self.state.active_profile
        self.state.profiles[idx] = self.store.load_default_profile(idx)
        self._sync_ui_to_state()
        self._on_modified()
        self._msg_lbl.set_text(f"Reset Profile {idx + 1} to factory defaults. Click APPLY to write.")

    def _action_reset_all(self) -> None:
        self.state = MouseState(
            active_profile=0,
            profiles=[self.store.load_default_profile(i) for i in range(PROFILE_COUNT)],
        )
        self._sync_ui_to_state()
        self._on_modified()
        self._msg_lbl.set_text("Reset all 5 profiles to factory defaults. Click APPLY to write.")


class RedragonApplication(Gtk.Application):
    """GTK 4 Application wrapper loading global dark-carbon Redragon stylesheet."""

    def __init__(self) -> None:
        super().__init__(application_id="com.redragon.M901Linux")
        self.window: Optional[MainWindow] = None

    def do_activate(self) -> None:
        if STYLE_CSS.exists():
            display = Gdk.Display.get_default()
            if display is not None:
                provider = Gtk.CssProvider()
                provider.load_from_path(str(STYLE_CSS))
                Gtk.StyleContext.add_provider_for_display(
                    display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
                )
        if self.window is None:
            self.window = MainWindow(self)
        self.window.present()
