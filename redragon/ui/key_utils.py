"""Shared GTK4 Gdk.keyval to USB HID Usage Page 0x07 conversion utilities."""

from __future__ import annotations

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk

_SPECIAL_KEYVALS: dict[int, int] = {
    Gdk.KEY_Return: 0x28,
    Gdk.KEY_KP_Enter: 0x58,
    Gdk.KEY_Escape: 0x29,
    Gdk.KEY_BackSpace: 0x2A,
    Gdk.KEY_Tab: 0x2B,
    Gdk.KEY_ISO_Left_Tab: 0x2B,
    Gdk.KEY_space: 0x2C,
    Gdk.KEY_minus: 0x2D,
    Gdk.KEY_underscore: 0x2D,
    Gdk.KEY_equal: 0x2E,
    Gdk.KEY_plus: 0x2E,
    Gdk.KEY_bracketleft: 0x2F,
    Gdk.KEY_braceleft: 0x2F,
    Gdk.KEY_bracketright: 0x30,
    Gdk.KEY_braceright: 0x30,
    Gdk.KEY_backslash: 0x31,
    Gdk.KEY_bar: 0x31,
    Gdk.KEY_semicolon: 0x33,
    Gdk.KEY_colon: 0x33,
    Gdk.KEY_apostrophe: 0x34,
    Gdk.KEY_quotedbl: 0x34,
    Gdk.KEY_grave: 0x35,
    Gdk.KEY_asciitilde: 0x35,
    Gdk.KEY_comma: 0x36,
    Gdk.KEY_less: 0x36,
    Gdk.KEY_period: 0x37,
    Gdk.KEY_greater: 0x37,
    Gdk.KEY_slash: 0x38,
    Gdk.KEY_question: 0x38,
    Gdk.KEY_Caps_Lock: 0x39,
    Gdk.KEY_Print: 0x46,
    Gdk.KEY_Scroll_Lock: 0x47,
    Gdk.KEY_Pause: 0x48,
    Gdk.KEY_Insert: 0x49,
    Gdk.KEY_Home: 0x4A,
    Gdk.KEY_Page_Up: 0x4B,
    Gdk.KEY_Delete: 0x4C,
    Gdk.KEY_End: 0x4D,
    Gdk.KEY_Page_Down: 0x4E,
    Gdk.KEY_Right: 0x4F,
    Gdk.KEY_Left: 0x50,
    Gdk.KEY_Down: 0x51,
    Gdk.KEY_Up: 0x52,
    Gdk.KEY_Num_Lock: 0x53,
    Gdk.KEY_KP_Divide: 0x54,
    Gdk.KEY_KP_Multiply: 0x55,
    Gdk.KEY_KP_Subtract: 0x56,
    Gdk.KEY_KP_Add: 0x57,
    Gdk.KEY_KP_1: 0x59,
    Gdk.KEY_KP_End: 0x59,
    Gdk.KEY_KP_2: 0x5A,
    Gdk.KEY_KP_Down: 0x5A,
    Gdk.KEY_KP_3: 0x5B,
    Gdk.KEY_KP_Page_Down: 0x5B,
    Gdk.KEY_KP_4: 0x5C,
    Gdk.KEY_KP_Left: 0x5C,
    Gdk.KEY_KP_5: 0x5D,
    Gdk.KEY_KP_Begin: 0x5D,
    Gdk.KEY_KP_6: 0x5E,
    Gdk.KEY_KP_Right: 0x5E,
    Gdk.KEY_KP_7: 0x5F,
    Gdk.KEY_KP_Home: 0x5F,
    Gdk.KEY_KP_8: 0x60,
    Gdk.KEY_KP_Up: 0x60,
    Gdk.KEY_KP_9: 0x61,
    Gdk.KEY_KP_Page_Up: 0x61,
    Gdk.KEY_KP_0: 0x62,
    Gdk.KEY_KP_Insert: 0x62,
    Gdk.KEY_KP_Decimal: 0x63,
    Gdk.KEY_KP_Delete: 0x63,
    Gdk.KEY_Menu: 0x65,
    Gdk.KEY_Control_L: 0xE0,
    Gdk.KEY_Shift_L: 0xE1,
    Gdk.KEY_Alt_L: 0xE2,
    Gdk.KEY_Super_L: 0xE3,
    Gdk.KEY_Control_R: 0xE4,
    Gdk.KEY_Shift_R: 0xE5,
    Gdk.KEY_Alt_R: 0xE6,
    Gdk.KEY_ISO_Level3_Shift: 0xE6,
    Gdk.KEY_Super_R: 0xE7,
}

# Shifted number row symbols on US layout
_SHIFTED_DIGITS: dict[int, int] = {
    Gdk.KEY_exclam: 0x1E,
    Gdk.KEY_at: 0x1F,
    Gdk.KEY_numbersign: 0x20,
    Gdk.KEY_dollar: 0x21,
    Gdk.KEY_percent: 0x22,
    Gdk.KEY_asciicircum: 0x23,
    Gdk.KEY_ampersand: 0x24,
    Gdk.KEY_asterisk: 0x25,
    Gdk.KEY_parenleft: 0x26,
    Gdk.KEY_parenright: 0x27,
}


def gdk_keyval_to_hid(keyval: int) -> int:
    """Map a Gdk keyval to USB HID Usage Page 0x07 code, or 0 if unmapped."""
    if keyval in _SPECIAL_KEYVALS:
        return _SPECIAL_KEYVALS[keyval]
    if keyval in _SHIFTED_DIGITS:
        return _SHIFTED_DIGITS[keyval]
    if Gdk.KEY_a <= keyval <= Gdk.KEY_z:
        return 0x04 + (keyval - Gdk.KEY_a)
    if Gdk.KEY_A <= keyval <= Gdk.KEY_Z:
        return 0x04 + (keyval - Gdk.KEY_A)
    if Gdk.KEY_1 <= keyval <= Gdk.KEY_9:
        return 0x1E + (keyval - Gdk.KEY_1)
    if keyval == Gdk.KEY_0:
        return 0x27
    if Gdk.KEY_F1 <= keyval <= Gdk.KEY_F12:
        return 0x3A + (keyval - Gdk.KEY_F1)
    return 0


def gdk_state_to_mod_mask(state: Gdk.ModifierType) -> int:
    mask = 0
    if state & Gdk.ModifierType.CONTROL_MASK:
        mask |= 0x01
    if state & Gdk.ModifierType.SHIFT_MASK:
        mask |= 0x02
    if state & Gdk.ModifierType.ALT_MASK:
        mask |= 0x04
    if state & Gdk.ModifierType.SUPER_MASK:
        mask |= 0x08
    return mask
