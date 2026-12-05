import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import nubtap

DATA = os.path.join(os.path.dirname(__file__), "data")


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


if __name__ == "__main__":
    unittest.main()
