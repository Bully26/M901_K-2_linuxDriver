"""DPI & Performance tab: 5 DPI stages (200-12400 DPI), Polling Rate, Scroll Speed."""

from __future__ import annotations

from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

from ..protocol import ProfileData, dpi_to_index, index_to_dpi


class DpiTab(Gtk.Box):
    """5-stage PMW3327 DPI editor, Polling Rate, and Scroll Speed panel."""

    def __init__(self, on_modified: Callable[[], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(14)
        self.set_margin_end(14)

        self.on_modified = on_modified
        self.profile: Optional[ProfileData] = None
        self._updating = False

        # Left: 5 DPI Stages
        stages_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        stages_card.add_css_class("rd-card")
        stages_card.set_hexpand(True)

        title = Gtk.Label(label="DPI STAGES (200 – 12400 DPI)", xalign=0)
        title.add_css_class("rd-section-title")
        stages_card.append(title)

        self._stage_widgets: list[dict] = []
        active_group_root: Optional[Gtk.CheckButton] = None

        for j in range(5):
            row_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            row_card.add_css_class("rd-btn-row")

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            enable_chk = Gtk.CheckButton(label=f"Stage {j + 1}")
            enable_chk.connect("toggled", self._on_stage_changed, j)
            top_row.append(enable_chk)

            active_radio = Gtk.CheckButton(label="Active")
            if active_group_root is None:
                active_group_root = active_radio
            else:
                active_radio.set_group(active_group_root)
            active_radio.connect("toggled", self._on_active_toggled, j)
            top_row.append(active_radio)

            link_chk = Gtk.CheckButton(label="X/Y Link")
            link_chk.set_active(True)
            link_chk.connect("toggled", self._on_stage_changed, j)
            top_row.append(link_chk)

            spacer = Gtk.Box()
            spacer.set_hexpand(True)
            top_row.append(spacer)

            color_btn = Gtk.ColorButton()
            color_btn.set_tooltip_text("DPI Stage Indicator Color")
            color_btn.connect("color-set", self._on_color_set, j)
            top_row.append(color_btn)

            dpi_val_lbl = Gtk.Label(label="1000 DPI")
            dpi_val_lbl.set_size_request(110, -1)
            dpi_val_lbl.set_xalign(1.0)
            top_row.append(dpi_val_lbl)

            row_card.append(top_row)

            # X Slider (index 1..92)
            x_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            x_lbl = Gtk.Label(label="X/Y:")
            x_lbl.set_size_request(32, -1)
            x_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 92, 1)
            x_scale.set_hexpand(True)
            x_scale.set_draw_value(False)
            x_scale.connect("value-changed", self._on_scale_changed, j, "x")
            x_box.append(x_lbl)
            x_box.append(x_scale)
            row_card.append(x_box)

            # Y Slider (visible only when unlinked)
            y_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            y_lbl = Gtk.Label(label="Y:")
            y_lbl.set_size_request(32, -1)
            y_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 92, 1)
            y_scale.set_hexpand(True)
            y_scale.set_draw_value(False)
            y_scale.connect("value-changed", self._on_scale_changed, j, "y")
            y_box.append(y_lbl)
            y_box.append(y_scale)
            y_box.set_visible(False)
            row_card.append(y_box)

            stages_card.append(row_card)
            self._stage_widgets.append(
                {
                    "enable": enable_chk,
                    "active": active_radio,
                    "link": link_chk,
                    "color": color_btn,
                    "val_lbl": dpi_val_lbl,
                    "x_lbl": x_lbl,
                    "x_scale": x_scale,
                    "y_box": y_box,
                    "y_scale": y_scale,
                }
            )

        self.append(stages_card)

        # Right: Polling Rate & Scroll Speed
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        right_col.set_size_request(280, -1)

        poll_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        poll_card.add_css_class("rd-card")
        poll_title = Gtk.Label(label="USB POLLING RATE", xalign=0)
        poll_title.add_css_class("rd-section-title")
        poll_card.append(poll_title)

        self._poll_buttons: dict[int, Gtk.ToggleButton] = {}
        poll_grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        for idx, hz in enumerate((125, 250, 500, 1000)):
            b = Gtk.ToggleButton(label=f"{hz} Hz")
            b.add_css_class("rd-nav-btn")
            b.set_hexpand(True)
            b.connect("toggled", self._on_poll_toggled, hz)
            self._poll_buttons[hz] = b
            poll_grid.attach(b, idx % 2, idx // 2, 1, 1)
        poll_card.append(poll_grid)
        right_col.append(poll_card)

        scroll_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroll_card.add_css_class("rd-card")
        scroll_title = Gtk.Label(label="SCROLL & POINTER", xalign=0)
        scroll_title.add_css_class("rd-section-title")
        scroll_card.append(scroll_title)

        spd_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        spd_row.append(Gtk.Label(label="Scroll Speed (1–10):", xalign=0))
        self.scroll_val_lbl = Gtk.Label(label="1")
        self.scroll_val_lbl.set_hexpand(True)
        self.scroll_val_lbl.set_xalign(1.0)
        spd_row.append(self.scroll_val_lbl)
        scroll_card.append(spd_row)

        self.scroll_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 10, 1)
        self.scroll_scale.set_draw_value(False)
        self.scroll_scale.connect("value-changed", self._on_scroll_changed)
        scroll_card.append(self.scroll_scale)

        note = Gtk.Label(
            label="Sensor: PixArt PMW3327 (0x0CFF)\n"
            "• 200–6200 DPI in 100 DPI steps\n"
            "• 6400–12400 DPI in 200 DPI steps",
            xalign=0,
        )
        note.set_opacity(0.75)
        note.set_margin_top(6)
        scroll_card.append(note)
        right_col.append(scroll_card)

        self.append(right_col)

    def set_profile(self, profile: ProfileData) -> None:
        self.profile = profile
        self._updating = True
        try:
            for j, st in enumerate(profile.dpi_stages[:5]):
                w = self._stage_widgets[j]
                w["enable"].set_active(st.enabled)
                w["active"].set_active(j == profile.active_dpi)
                w["link"].set_active(st.linked)
                w["x_scale"].set_value(dpi_to_index(st.x_dpi))
                w["y_scale"].set_value(dpi_to_index(st.y_dpi))
                w["y_box"].set_visible(not st.linked)
                w["x_lbl"].set_text("X/Y:" if st.linked else "X:")
                rgba = Gdk.RGBA()
                rgba.red, rgba.green, rgba.blue, rgba.alpha = (
                    st.color[0] / 255.0,
                    st.color[1] / 255.0,
                    st.color[2] / 255.0,
                    1.0,
                )
                w["color"].set_rgba(rgba)
                self._update_stage_label(j)

            for hz, btn in self._poll_buttons.items():
                btn.set_active(hz == profile.poll_rate_hz)

            self.scroll_scale.set_value(profile.scroll_speed)
            self.scroll_val_lbl.set_text(str(profile.scroll_speed))
        finally:
            self._updating = False

    def _update_stage_label(self, j: int) -> None:
        if self.profile is None:
            return
        st = self.profile.dpi_stages[j]
        w = self._stage_widgets[j]
        if st.linked:
            w["val_lbl"].set_text(f"{st.x_dpi} DPI")
        else:
            w["val_lbl"].set_text(f"{st.x_dpi} / {st.y_dpi}")

    def _on_stage_changed(self, _chk: Gtk.CheckButton, j: int) -> None:
        if self._updating or self.profile is None:
            return
        w = self._stage_widgets[j]
        st = self.profile.dpi_stages[j]
        st.enabled = w["enable"].get_active()
        st.linked = w["link"].get_active()
        w["y_box"].set_visible(not st.linked)
        w["x_lbl"].set_text("X/Y:" if st.linked else "X:")
        if st.linked:
            st.y_dpi = st.x_dpi
            self._updating = True
            w["y_scale"].set_value(w["x_scale"].get_value())
            self._updating = False
        self._update_stage_label(j)
        self.on_modified()

    def _on_active_toggled(self, chk: Gtk.CheckButton, j: int) -> None:
        if self._updating or self.profile is None or not chk.get_active():
            return
        self.profile.active_dpi = j
        self.on_modified()

    def _on_scale_changed(self, scale: Gtk.Scale, j: int, axis: str) -> None:
        if self._updating or self.profile is None:
            return
        dpi = index_to_dpi(round(scale.get_value()))
        st = self.profile.dpi_stages[j]
        if axis == "x":
            st.x_dpi = dpi
            if st.linked:
                st.y_dpi = dpi
                self._updating = True
                self._stage_widgets[j]["y_scale"].set_value(scale.get_value())
                self._updating = False
        else:
            st.y_dpi = dpi
        self._update_stage_label(j)
        self.on_modified()

    def _on_color_set(self, btn: Gtk.ColorButton, j: int) -> None:
        if self._updating or self.profile is None:
            return
        rgba = btn.get_rgba()
        self.profile.dpi_stages[j].color = (
            round(rgba.red * 255),
            round(rgba.green * 255),
            round(rgba.blue * 255),
        )
        self.on_modified()

    def _on_poll_toggled(self, btn: Gtk.ToggleButton, hz: int) -> None:
        if self._updating or self.profile is None:
            return
        if not btn.get_active():
            return
        self._updating = True
        for h, other in self._poll_buttons.items():
            if h != hz:
                other.set_active(False)
        self._updating = False
        self.profile.poll_rate_hz = hz
        self.on_modified()

    def _on_scroll_changed(self, scale: Gtk.Scale) -> None:
        if self._updating or self.profile is None:
            return
        val = round(scale.get_value())
        self.profile.scroll_speed = val
        self.scroll_val_lbl.set_text(str(val))
        self.on_modified()
