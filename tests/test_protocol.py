"""Unit tests for Redragon M901-2 (2858) protocol encoders, decoders, and profile store."""

from pathlib import Path
import tempfile
import unittest

from redragon.profile_store import DEFAULTS_DIR, load_macro_file, load_prof, save_macro_file, save_prof
from redragon.protocol import (
    ButtonAssignment,
    MacroData,
    MacroEvent,
    decode_dpi_value,
    decode_led_mode,
    dpi_to_index,
    encode_dpi_value,
    encode_led_mode,
    index_to_dpi,
)


class ProtocolTests(unittest.TestCase):
    def test_dpi_math_roundtrip(self) -> None:
        # 200..6200 step 100, 6400..12400 step 200
        self.assertEqual(index_to_dpi(1), 200)
        self.assertEqual(index_to_dpi(4), 500)
        self.assertEqual(index_to_dpi(9), 1000)
        self.assertEqual(index_to_dpi(19), 2000)
        self.assertEqual(index_to_dpi(29), 3000)
        self.assertEqual(index_to_dpi(61), 6200)
        self.assertEqual(index_to_dpi(62), 6400)
        self.assertEqual(index_to_dpi(92), 12400)

        for idx in range(1, 93):
            dpi = index_to_dpi(idx)
            self.assertEqual(dpi_to_index(dpi), idx)
            b1, b2 = encode_dpi_value(idx)
            self.assertEqual(decode_dpi_value(b1, b2), idx)

    def test_led_mode_roundtrip(self) -> None:
        for mode_idx in range(9):
            for speed in (1, 5, 8):
                hw_mode, hw_speed, hw_param = encode_led_mode(mode_idx, speed)
                dec_mode, dec_speed = decode_led_mode(hw_mode, hw_speed, hw_param)
                self.assertEqual(dec_mode, mode_idx)
                if mode_idx != 7:
                    self.assertEqual(dec_speed, speed)

    def test_button_roundtrip(self) -> None:
        cases = [
            ButtonAssignment(fun=1),
            ButtonAssignment(fun=2),
            ButtonAssignment(fun=6, hid_key=0x04),
            ButtonAssignment(fun=7, mod_mask=0x05, hid_key=0x2B),
            ButtonAssignment(fun=12, fire_target=0x81, fire_count=5, fire_interval_ms=80),
            ButtonAssignment(fun=42),
            ButtonAssignment(fun=48),
            ButtonAssignment(fun=55, sniper_dpi=400),
            ButtonAssignment(fun=55, sniper_dpi=8000),
            ButtonAssignment(fun=200, macro_slot=2, macro_loop_type=0, macro_loop_count=3),
            ButtonAssignment(fun=200, macro_slot=1, macro_loop_type=1),
            ButtonAssignment(fun=200, macro_slot=4, macro_loop_type=2),
        ]
        for btn in cases:
            encoded = btn.encode_hardware()
            self.assertEqual(len(encoded), 4)
            decoded = ButtonAssignment.decode_hardware(encoded)
            self.assertEqual(decoded.encode_hardware(), encoded)

    def test_macro_hardware_and_file_roundtrip(self) -> None:
        macro = MacroData(
            name="TestCombo",
            events=[
                MacroEvent("key_down", 0x04),
                MacroEvent("delay", 50),
                MacroEvent("key_up", 0x04),
                MacroEvent("mouse_down", 1),
                MacroEvent("delay", 30),
                MacroEvent("mouse_up", 1),
            ],
            loop_type=1,
            loop_count=2,
        )
        hw = macro.encode_hardware()
        self.assertEqual(len(hw), 200)
        dec = MacroData.decode_hardware("TestCombo", hw)
        self.assertEqual(len(dec.events), len(macro.events))
        self.assertEqual([e.to_bytes() for e in dec.events], [e.to_bytes() for e in macro.events])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "TestCombo.MSMACRO"
            save_macro_file(p, macro)
            loaded = load_macro_file(p)
            self.assertEqual(loaded.loop_type, 1)
            self.assertEqual(loaded.loop_count, 2)
            self.assertEqual(len(loaded.events), len(macro.events))

    def test_prof_default_load_and_roundtrip(self) -> None:
        prof1 = DEFAULTS_DIR / "Profile" / "profile 1.prof"
        self.assertTrue(prof1.exists())
        loaded = load_prof(prof1, "Profile 1")
        self.assertEqual(loaded.poll_rate_hz, 500)
        self.assertEqual([s.x_dpi for s in loaded.dpi_stages], [500, 1000, 2000, 3000, 6200])
        self.assertEqual(loaded.led.mode, 3)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "saved.prof"
            save_prof(out, loaded)
            reloaded = load_prof(out, "Profile 1")
            self.assertEqual(reloaded.poll_rate_hz, loaded.poll_rate_hz)
            self.assertEqual(reloaded.led.mode, loaded.led.mode)
            self.assertEqual([s.x_dpi for s in reloaded.dpi_stages], [s.x_dpi for s in loaded.dpi_stages])


if __name__ == "__main__":
    unittest.main()
