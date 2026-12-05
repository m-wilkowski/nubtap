import importlib.util
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nubtap

DATA = os.path.join(os.path.dirname(__file__), "data")
spec = importlib.util.spec_from_file_location(
    "keywatch", os.path.join(os.path.dirname(__file__), "..", "nubtap-keywatch.py"))
keywatch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(keywatch)


def count_taps(name, cfg=None):
    return len(nubtap.replay(os.path.join(DATA, name), cfg or nubtap.Config()))


class RecordingTest(unittest.TestCase):
    def test_movement_gives_no_clicks(self):
        self.assertEqual(count_taps("move.log"), 0)

    def test_taps_are_detected(self):
        self.assertEqual(count_taps("taps.log"), 40)

    def test_resting_finger_and_aiming_give_no_clicks(self):
        self.assertEqual(count_taps("rest-and-aim.log"), 0)

    def test_taps_right_after_aiming_are_detected(self):
        self.assertEqual(count_taps("tap-after-move.log"), 11)

    def test_stopping_without_tap_gives_at_most_one_click(self):
        self.assertLessEqual(count_taps("stop-without-tap.log"), 1)


class SensitivityTest(unittest.TestCase):
    def test_level_3_matches_defaults(self):
        self.assertEqual(nubtap.Config.for_level(3), nubtap.Config())

    def test_no_level_clicks_while_moving_or_resting(self):
        for level in range(1, 6):
            cfg = nubtap.Config.for_level(level)
            self.assertEqual(count_taps("move.log", cfg), 0, level)
            self.assertEqual(count_taps("rest-and-aim.log", cfg), 0, level)

    def test_low_levels_ignore_taps_right_after_aiming(self):
        for level in (1, 2):
            cfg = nubtap.Config.for_level(level)
            self.assertEqual(count_taps("tap-after-move.log", cfg), 0, level)
            self.assertEqual(count_taps("stop-without-tap.log", cfg), 0, level)

    def test_higher_level_catches_at_least_as_many_taps(self):
        counts = [count_taps("taps.log", nubtap.Config.for_level(n)) for n in range(1, 6)]
        self.assertEqual(counts, sorted(counts))

    def test_level_out_of_range_is_rejected(self):
        for level in (0, 6):
            with self.assertRaises(ValueError):
                nubtap.Config.for_level(level)


class DetectorTest(unittest.TestCase):
    def feed(self, events):
        det = nubtap.Detector(nubtap.Config())
        found = [det.motion(t, dx, dy) for t, dx, dy in events] + [det.close()]
        return sum(t is not None for t in found)

    def test_single_tap_after_idle(self):
        self.assertEqual(self.feed([(5.0, 1, 0), (5.01, 0, 1)]), 1)

    def test_tap_right_after_movement_is_ignored(self):
        move = [(1.0 + i * 0.01, 4, 0) for i in range(30)]
        self.assertEqual(self.feed(move + [(1.44, 1, 0)]), 0)

    def test_tap_soon_after_movement_is_detected(self):
        move = [(1.0 + i * 0.01, 4, 0) for i in range(30)]
        self.assertEqual(self.feed(move + [(1.6, 1, 0)]), 1)

    def test_tap_soon_after_slow_drift_is_ignored(self):
        drift = [(1.0 + i * 0.03, 1, 0) for i in range(10)]
        self.assertEqual(self.feed(drift + [(1.6, 1, 0)]), 0)

    def test_nudge_while_button_held_is_not_a_tap(self):
        det = nubtap.Detector(nubtap.Config())
        det.button(True)
        found = [det.motion(5.0, 1, 0), det.motion(5.01, 0, 1)]
        det.button(False)
        found.append(det.close())
        self.assertEqual([t for t in found if t is not None], [])

    def test_tap_right_after_button_scroll_is_ignored(self):
        det = nubtap.Detector(nubtap.Config())
        det.button(True)
        found = [det.motion(5.0 + i * 0.01, 3, 0) for i in range(20)]
        det.button(False)
        found += [det.motion(5.5, 1, 0), det.close()]
        self.assertEqual([t for t in found if t is not None], [])

    def test_tap_series_keeps_clicking(self):
        self.assertEqual(self.feed([(5.0, 1, 0), (5.2, 1, 0), (5.4, 0, 1)]), 3)


class SettlerTest(unittest.TestCase):
    def replay(self, name):
        """Feed a recording of raw stick events; return (time, kept) for each motion report."""
        settler = nubtap.Settler()
        result = []
        with open(os.path.join(DATA, name)) as log:
            for line in log:
                t, kind, a, b = line.split()
                if kind == "KEY":
                    settler.button(float(t), nubtap.BTN_MIDDLE if a == "BTN_MIDDLE" else 0, b == "1")
                else:
                    result.append((float(t), settler.keep(float(t), int(a), int(b))))
        return result

    def test_drift_after_button_scrolling_is_dropped(self):
        reports = self.replay("scroll-drift.events")
        dropped = [t for t, kept in reports if not kept]
        drift = [t for t, _ in reports if 11.2147 <= t < 13.7]
        self.assertEqual(dropped, drift)

    def test_push_after_drift_moves_the_cursor(self):
        reports = dict(self.replay("scroll-drift.events"))
        self.assertTrue(reports[15.5578])

    def test_strong_push_ends_the_drift_filter(self):
        settler = nubtap.Settler()
        settler.button(1.0, nubtap.BTN_MIDDLE, True)
        settler.keep(1.1, 5, 0)
        settler.button(1.5, nubtap.BTN_MIDDLE, False)
        self.assertEqual([settler.keep(1.52, 1, 1), settler.keep(1.54, 4, 0), settler.keep(1.56, 1, 0)],
                         [False, True, True])

    def test_middle_click_without_scrolling_keeps_motion(self):
        settler = nubtap.Settler()
        settler.button(1.0, nubtap.BTN_MIDDLE, True)
        settler.button(1.1, nubtap.BTN_MIDDLE, False)
        self.assertTrue(settler.keep(1.2, 1, 0))


class TypingTest(unittest.TestCase):
    KEY_A, KEY_LEFTCTRL = 30, 29

    def test_letter_marks_typing(self):
        self.assertTrue(keywatch.Throttle().press(1.0, self.KEY_A))

    def test_modifier_alone_is_not_typing(self):
        self.assertFalse(keywatch.Throttle().press(1.0, self.KEY_LEFTCTRL))

    def test_fast_typing_is_marked_at_most_every_quarter_second(self):
        throttle = keywatch.Throttle()
        marks = [throttle.press(1.0 + i * 0.1, self.KEY_A) for i in range(6)]
        self.assertEqual(marks, [True, False, False, True, False, False])

    def test_tap_soon_after_typing_is_held_back(self):
        with tempfile.NamedTemporaryFile() as mark:
            os.utime(mark.name, (100.0, 100.0))
            self.assertTrue(nubtap.typed_recently(mark.name, 100.4))
            self.assertFalse(nubtap.typed_recently(mark.name, 100.8))

    def test_closed_mark_directory_means_no_typing(self):
        with tempfile.TemporaryDirectory() as closed:
            open(os.path.join(closed, "typing"), "w").close()
            os.chmod(closed, 0)
            try:
                self.assertFalse(nubtap.typed_recently(os.path.join(closed, "typing"), 1e10))
            finally:
                os.chmod(closed, 0o700)

    def test_missing_mark_means_no_typing(self):
        self.assertFalse(nubtap.typed_recently("/nonexistent/nubtap-typing", 100.0))



class ButtonGateTest(unittest.TestCase):
    BTN_LEFT, BTN_RIGHT = 0x110, 0x111

    def test_press_right_after_typing_is_dropped_with_its_release(self):
        gate = nubtap.ButtonGate()
        self.assertFalse(gate.keep(self.BTN_LEFT, 1, typing=True))
        self.assertFalse(gate.keep(self.BTN_LEFT, 0, typing=False))

    def test_press_away_from_typing_passes(self):
        gate = nubtap.ButtonGate()
        self.assertTrue(gate.keep(self.BTN_LEFT, 1, typing=False))
        self.assertTrue(gate.keep(self.BTN_LEFT, 0, typing=True))

    def test_held_button_is_released_even_if_typing_starts(self):
        gate = nubtap.ButtonGate()
        self.assertTrue(gate.keep(self.BTN_RIGHT, 1, typing=False))
        self.assertFalse(gate.keep(self.BTN_LEFT, 1, typing=True))
        self.assertTrue(gate.keep(self.BTN_RIGHT, 0, typing=True))
        self.assertFalse(gate.keep(self.BTN_LEFT, 0, typing=True))


if __name__ == "__main__":
    unittest.main()
