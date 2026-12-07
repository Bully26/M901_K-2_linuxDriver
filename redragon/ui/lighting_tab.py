"""LIGHTING tab: 9 LED modes, RGB color + presets, brightness, speed, and live preview."""

from __future__ import annotations

import colorsys
import math
import time
from pathlib import Path
from typing import Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from ..protocol import LED_MODES, LedSettings, ProfileData

SKIN_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "skin"

PRESET_COLORS: list[tuple[str, tuple[int, int, int]]] = [
    ("Redragon Red", (255, 0, 0)),
    ("Crimson Orange", (255, 80, 0)),
    ("Amber Gold", (255, 200, 0)),
    ("Neon Green", (0, 255, 64)),
    ("Ice Cyan", (0, 235, 255)),
    ("Electric Blue", (0, 90, 255)),
    ("Violet Purple", (170, 0, 255)),
    ("Pure White", (255, 255, 255)),
]

MODE_DESCRIPTIONS: dict[int, str] = {
    0: "Smoothly pulses the selected RGB color in and out.",
    1: "Continuously cycles spectrum colors across the mouse.",
    2: "Steady illumination using the selected RGB color.",
    3: "Flowing multicolor wave effect.",
    4: "Fades in on movement/clicks and trails off.",
    5: "Flashes in response to button clicks.",
    6: "Rapidly blinks the selected RGB color.",
    7: "Turns all mouse LEDs off.",
    8: "Cycles breathing pulses through 7 preset colors.",
}


class LightingTab(Gtk.Box):
    """RGB lighting mode, color, brightness, speed controls, and live preview."""

    def __init__(self, on_modified: Callable[[], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(14)
        self.set_margin_end(14)

        self.on_modified = on_modified
        self.profile: Optional[ProfileData] = None
        self._updating = False
        self._anim_timer_id: Optional[int] = None
        self._swatch_providers: list[Gtk.CssProvider] = []

        # Left Card: Lighting Effects (Modes 0..8)
        modes_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        modes_card.add_css_class("rd-card")
        modes_card.set_size_request(300, -1)

        m_title = Gtk.Label(label="LIGHTING EFFECTS", xalign=0)
        m_title.add_css_class("rd-section-title")
        modes_card.append(m_title)

        self._mode_radios: dict[int, Gtk.CheckButton] = {}
        root_radio: Optional[Gtk.CheckButton] = None
        for mode_idx in sorted(LED_MODES.keys()):
            mode_name = LED_MODES[mode_idx][0]
            btn = Gtk.CheckButton(label=mode_name)
            btn.add_css_class("rd-btn-row")
            if root_radio is None:
                root_radio = btn
            else:
                btn.set_group(root_radio)
            btn.connect("toggled", self._on_mode_toggled, mode_idx)
            modes_card.append(btn)
            self._mode_radios[mode_idx] = btn

        self._mode_desc_lbl = Gtk.Label(label="", xalign=0)
        self._mode_desc_lbl.set_wrap(True)
        self._mode_desc_lbl.set_margin_top(6)
        modes_card.append(self._mode_desc_lbl)

        self.append(modes_card)

        # Right column: Color + Sliders + Live Preview
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        right_col.set_hexpand(True)

        # Color Card
        color_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        color_card.add_css_class("rd-card")

        c_title = Gtk.Label(label="COLOR & PARAMETERS", xalign=0)
        c_title.add_css_class("rd-section-title")
        color_card.append(c_title)

        picker_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        picker_row.append(Gtk.Label(label="Selected Color:", xalign=0))

        self._color_btn = Gtk.ColorButton()
        self._color_btn.set_title("Choose Mouse LED Color")
        self._color_btn.connect("color-set", self._on_color_set)
        picker_row.append(self._color_btn)

        self._rgb_lbl = Gtk.Label(label="RGB(255, 0, 0)", xalign=0)
        self._rgb_lbl.set_hexpand(True)
        picker_row.append(self._rgb_lbl)
        color_card.append(picker_row)

        # 8 preset swatches
        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        preset_row.append(Gtk.Label(label="Presets:"))
        for name, rgb in PRESET_COLORS:
            sw = Gtk.Button()
            sw.set_size_request(28, 28)
            sw.set_tooltip_text(f"{name} ({rgb[0]}, {rgb[1]}, {rgb[2]})")
            prov = Gtk.CssProvider()
            prov.load_from_data(
                (
                    f"button {{ background: rgb({rgb[0]}, {rgb[1]}, {rgb[2]}); "
                    "border: 1px solid #444959; border-radius: 5px; min-width: 28px; min-height: 28px; padding: 0; }"
                    "button:hover { border-color: #ffffff; }"
                ).encode("utf-8")
            )
            sw.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self._swatch_providers.append(prov)
            sw.connect("clicked", self._on_preset_clicked, rgb)
            preset_row.append(sw)
        color_card.append(preset_row)

        # Brightness Slider (1..4)
        b_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        b_lbl = Gtk.Label(label="Brightness:", xalign=0)
        b_lbl.set_size_request(95, -1)
        self._bright_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 4, 1)
        self._bright_scale.set_hexpand(True)
        self._bright_scale.set_draw_value(False)
        for v in (1, 2, 3, 4):
            self._bright_scale.add_mark(v, Gtk.PositionType.BOTTOM, None)
        self._bright_scale.connect("value-changed", self._on_slider_changed)
        self._bright_val_lbl = Gtk.Label(label="2 / 4")
        self._bright_val_lbl.set_size_request(56, -1)
        self._bright_val_lbl.set_xalign(1.0)
        b_row.append(b_lbl)
        b_row.append(self._bright_scale)
        b_row.append(self._bright_val_lbl)
        color_card.append(b_row)

        # Speed Slider (1..8)
        s_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        s_lbl = Gtk.Label(label="Speed:", xalign=0)
        s_lbl.set_size_request(95, -1)
        self._speed_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 8, 1)
        self._speed_scale.set_hexpand(True)
        self._speed_scale.set_draw_value(False)
        for v in range(1, 9):
            self._speed_scale.add_mark(v, Gtk.PositionType.BOTTOM, None)
        self._speed_scale.connect("value-changed", self._on_slider_changed)
        self._speed_val_lbl = Gtk.Label(label="5 / 8")
        self._speed_val_lbl.set_size_request(56, -1)
        self._speed_val_lbl.set_xalign(1.0)
        s_row.append(s_lbl)
        s_row.append(self._speed_scale)
        s_row.append(self._speed_val_lbl)
        color_card.append(s_row)

        right_col.append(color_card)

        # Live LED Preview Card
        preview_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        preview_card.add_css_class("rd-card")
        preview_card.set_vexpand(True)

        p_title = Gtk.Label(label="LIVE LIGHTING PREVIEW", xalign=0)
        p_title.add_css_class("rd-section-title")
        preview_card.append(p_title)

        self._preview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._preview_box.add_css_class("rd-led-preview")
        self._preview_box.set_vexpand(True)
        self._preview_box.set_valign(Gtk.Align.FILL)

        self._preview_provider = Gtk.CssProvider()
        self._preview_box.get_style_context().add_provider(
            self._preview_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        img_path = SKIN_DIR / "mouse" / "2858.png"
        if img_path.exists():
            pic = Gtk.Picture.new_for_filename(str(img_path))
            pic.set_can_shrink(True)
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            pic.set_vexpand(True)
            pic.set_size_request(-1, 200)
            self._preview_box.append(pic)

        self._preview_caption = Gtk.Label(label="Full Lighted — RGB(255, 0, 0)")
        self._preview_box.append(self._preview_caption)

        preview_card.append(self._preview_box)
        right_col.append(preview_card)

        self.append(right_col)

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)

    def set_profile(self, profile: ProfileData) -> None:
        self.profile = profile
        self._updating = True
        try:
            led = profile.led
            mode = led.mode if led.mode in self._mode_radios else 2
            self._mode_radios[mode].set_active(True)
            self._mode_desc_lbl.set_text(MODE_DESCRIPTIONS.get(mode, ""))

            rgba = Gdk.RGBA()
            rgba.red = led.color[0] / 255.0
            rgba.green = led.color[1] / 255.0
            rgba.blue = led.color[2] / 255.0
            rgba.alpha = 1.0
            self._color_btn.set_rgba(rgba)
            self._rgb_lbl.set_text(f"RGB({led.color[0]}, {led.color[1]}, {led.color[2]})")

            self._bright_scale.set_value(max(1, min(4, led.brightness)))
            self._bright_val_lbl.set_text(f"{int(self._bright_scale.get_value())} / 4")

            self._speed_scale.set_value(max(1, min(8, led.speed)))
            self._speed_val_lbl.set_text(f"{int(self._speed_scale.get_value())} / 8")
        finally:
            self._updating = False
        self._update_preview_frame()

    def _on_mode_toggled(self, btn: Gtk.CheckButton, mode_idx: int) -> None:
        if self._updating or self.profile is None or not btn.get_active():
            return
        self.profile.led.mode = mode_idx
        self._mode_desc_lbl.set_text(MODE_DESCRIPTIONS.get(mode_idx, ""))
        self._update_preview_frame()
        self.on_modified()

    def _on_color_set(self, btn: Gtk.ColorButton) -> None:
        if self._updating or self.profile is None:
            return
        rgba = btn.get_rgba()
        rgb = (
            max(0, min(255, round(rgba.red * 255))),
            max(0, min(255, round(rgba.green * 255))),
            max(0, min(255, round(rgba.blue * 255))),
        )
        self.profile.led.color = rgb
        self._rgb_lbl.set_text(f"RGB({rgb[0]}, {rgb[1]}, {rgb[2]})")
        self._update_preview_frame()
        self.on_modified()

    def _on_preset_clicked(self, _btn: Gtk.Button, rgb: tuple[int, int, int]) -> None:
        if self.profile is None:
            return
        self.profile.led.color = rgb
        self._updating = True
        try:
            rgba = Gdk.RGBA()
            rgba.red, rgba.green, rgba.blue, rgba.alpha = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0, 1.0
            self._color_btn.set_rgba(rgba)
            self._rgb_lbl.set_text(f"RGB({rgb[0]}, {rgb[1]}, {rgb[2]})")
        finally:
            self._updating = False
        self._update_preview_frame()
        self.on_modified()

    def _on_slider_changed(self, _scale: Gtk.Scale) -> None:
        b = int(round(self._bright_scale.get_value()))
        s = int(round(self._speed_scale.get_value()))
        self._bright_val_lbl.set_text(f"{b} / 4")
        self._speed_val_lbl.set_text(f"{s} / 8")
        if self._updating or self.profile is None:
            return
        self.profile.led.brightness = b
        self.profile.led.speed = s
        self._update_preview_frame()
        self.on_modified()

    def _on_map(self, _widget: Gtk.Widget) -> None:
        if self._anim_timer_id is None:
            self._anim_timer_id = GLib.timeout_add(75, self._on_anim_tick)

    def _on_unmap(self, _widget: Gtk.Widget) -> None:
        if self._anim_timer_id is not None:
            GLib.source_remove(self._anim_timer_id)
            self._anim_timer_id = None

    def _on_anim_tick(self) -> bool:
        if not self.get_mapped():
            self._anim_timer_id = None
            return False
        self._update_preview_frame()
        return True

    def _update_preview_frame(self) -> None:
        led = self.profile.led if self.profile is not None else LedSettings()
        mode_name = LED_MODES.get(led.mode, LED_MODES[2])[0]
        r, g, b = led.color
        bright_factor = max(0.25, min(1.0, led.brightness / 4.0))
        freq = 0.4 + (led.speed * 0.25)
        t = time.monotonic()

        if led.mode == 7:  # Off
            glow_r, glow_g, glow_b, alpha = 30, 32, 38, 0.15
        elif led.mode in (1, 3):  # Rainbow / Wave
            hue = (t * freq * 0.25) % 1.0
            rf, gf, bf = colorsys.hsv_to_rgb(hue, 0.95, 1.0)
            glow_r, glow_g, glow_b = int(rf * 255), int(gf * 255), int(bf * 255)
            alpha = 0.45 * bright_factor
        elif led.mode == 8:  # 7 Color Breathing
            cycle = t * freq * 0.4
            idx = int(cycle) % 7
            palette = [
                (255, 0, 0), (255, 140, 0), (255, 255, 0),
                (0, 255, 0), (0, 255, 255), (0, 80, 255), (180, 0, 255),
            ]
            glow_r, glow_g, glow_b = palette[idx]
            pulse = 0.5 - 0.5 * math.cos(cycle * 2 * math.pi)
            alpha = (0.12 + 0.5 * pulse) * bright_factor
        elif led.mode == 0:  # Breathing
            pulse = 0.5 + 0.5 * math.sin(t * freq * math.pi)
            glow_r, glow_g, glow_b = r, g, b
            alpha = (0.12 + 0.5 * pulse) * bright_factor
        elif led.mode == 6:  # Flash
            on = int(t * freq * 2.5) % 2 == 0
            glow_r, glow_g, glow_b = r, g, b
            alpha = (0.55 if on else 0.08) * bright_factor
        else:  # Full Lighted (2), Go Without Trace (4), Reactive (5)
            glow_r, glow_g, glow_b = r, g, b
            alpha = 0.45 * bright_factor

        css = (
            f".rd-led-preview {{ "
            f"background: radial-gradient(circle at 50% 48%, rgba({glow_r}, {glow_g}, {glow_b}, {alpha:.2f}) 0%, #121318 72%); "
            f"border-color: rgba({glow_r}, {glow_g}, {glow_b}, {min(1.0, alpha + 0.35):.2f}); "
            f"}}"
        )
        self._preview_provider.load_from_data(css.encode("utf-8"))
        self._preview_caption.set_text(
            f"{mode_name}  •  Brightness {led.brightness}/4  •  Speed {led.speed}/8"
        )
