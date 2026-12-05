#!/usr/bin/python3
"""Turn a short tap on a ThinkPad pointing stick into a left click."""

import argparse
import dataclasses
import os
import re
import sys
import time

SCHEMA = "io.github.m_wilkowski.Nubtap"
DEVICE_NAME = "TrackPoint"
GAP = 0.10  # seconds of silence that end a burst of motion; also the click delay
AIM_SPEED = 3  # |dx| + |dy| of one report that marks deliberate aiming, not a resting finger
BTN_MIDDLE = 0x112
TYPING_MARK = "/run/nubtap/typing"  # written by nubtap-keywatch on key presses
TYPING_PAUSE = 0.5  # seconds after a key press when taps do not click
DRIFT_STEP = 2      # largest |dx| or |dy| of a drift report
DRIFT_QUIET = 0.4   # silence that ends the drift
DRIFT_MAX = 3.0     # longest drift after button scrolling


@dataclasses.dataclass
class Config:
    max_duration: float = 0.06  # longest burst that still counts as a tap
    max_events: int = 5
    max_travel: int = 12        # sum of |dx| + |dy| in raw device units
    guard: float = 0.70         # ignore taps this soon after a resting finger drifts the stick
    aim_guard: float = 0.20     # ignore taps this soon after deliberate aiming

    # Sensitivity 1 (fewest accidental clicks) to 5 (catches the lightest taps).
    LEVELS = {
        1: (0.04, 3, 6, 1.00, 1.00),
        2: (0.05, 4, 9, 0.85, 0.85),
        3: (0.06, 5, 12, 0.70, 0.20),
        4: (0.08, 6, 16, 0.70, 0.20),
        5: (0.10, 7, 20, 0.70, 0.20),
    }

    @classmethod
    def for_level(cls, level):
        if level not in cls.LEVELS:
            raise ValueError(f"sensitivity must be 1-5, got {level}")
        return cls(*cls.LEVELS[level])


class Detector:
    def __init__(self, cfg):
        self.cfg = cfg
        self.burst = []
        self.last_move_end = float("-inf")
        self.last_guard = 0.0
        self.prev_tap = False
        self.held = 0             # buttons held down right now
        self.burst_held = False   # a button was held during the current burst

    def button(self, down):
        """Track physical buttons: stick motion with a button held is scrolling, not a tap."""
        self.held = max(0, self.held + (1 if down else -1))

    def motion(self, t, dx, dy):
        """Add one motion report; return the start time of a tap it ended, or None."""
        tap = None
        if self.burst and t - self.burst[-1][0] >= GAP:
            tap = self.close()
        self.burst.append((t, dx, dy))
        self.burst_held |= self.held > 0
        return tap

    def close(self):
        """End the current burst; return its start time if it was a tap, else None."""
        if not self.burst:
            return None
        start, end = self.burst[0][0], self.burst[-1][0]
        steps = [abs(dx) + abs(dy) for _, dx, dy in self.burst]
        travel = sum(steps)
        small = (end - start <= self.cfg.max_duration
                 and len(self.burst) <= self.cfg.max_events
                 and travel <= self.cfg.max_travel
                 and not self.burst_held)
        aimed = max(steps) >= AIM_SPEED and not self.burst_held
        self.burst = []
        self.burst_held = False
        if not small:
            self.last_move_end = end
            self.last_guard = self.cfg.aim_guard if aimed else self.cfg.guard
            self.prev_tap = False
            return None
        if self.prev_tap or start - self.last_move_end >= self.last_guard:
            self.prev_tap = True
            return start
        return None


def typed_recently(path, now):
    try:
        return now - os.stat(path).st_mtime < TYPING_PAUSE
    except (FileNotFoundError, PermissionError):  # no key pressed since nubtap-keywatch started
        return False


class Settler:
    """Drop the slow drift an Elan stick sends after the pressure of button scrolling."""

    def __init__(self):
        self.scrolling = None  # None: middle button up; False: down, no motion yet
        self.until = self.last = None

    def button(self, t, code, down):
        if code != BTN_MIDDLE:
            return
        if not down and self.scrolling:
            self.until, self.last = t + DRIFT_MAX, t
        self.scrolling = False if down else None

    def keep(self, t, dx, dy):
        """Return whether a motion report should move the cursor."""
        if self.scrolling is not None:
            self.scrolling = True
            return True
        if self.until is None:
            return True
        if t > self.until or t - self.last >= DRIFT_QUIET or max(abs(dx), abs(dy)) > DRIFT_STEP:
            self.until = None
            return True
        self.last = t
        return False


class ButtonGate:
    """Drop stick button presses that come right after a key press, with their releases."""

    def __init__(self):
        self.dropped = set()

    def keep(self, code, value, typing):
        if value == 1 and typing:
            self.dropped.add(code)
            return False
        if value == 0 and code in self.dropped:
            self.dropped.discard(code)
            return False
        return True


MOTION = re.compile(r"POINTER_MOTION\s+\d+\s+\+(\d+\.\d+)s.*\(\s*([-+]?\d+\.\d+)/\s*([-+]?\d+\.\d+)\)")


def replay(path, cfg):
    """Run the detector on a `libinput debug-events` log; return tap times."""
    det = Detector(cfg)
    taps = []
    with open(path) as log:
        for line in log:
            m = MOTION.search(line)
            if m:
                taps.append(det.motion(float(m[1]), float(m[2]), float(m[3])))
    taps.append(det.close())
    return [t for t in taps if t is not None]


class Service:
    """Listen on the pointing stick and click through uinput, following GSettings."""

    def __init__(self):
        import evdev
        from gi.repository import Gio, GLib
        self.evdev, self.ecodes, self.GLib = evdev, evdev.ecodes, GLib
        self.settings = Gio.Settings.new(SCHEMA)
        self.settings.connect("changed", lambda *_: self.apply_settings())
        self.ui = evdev.UInput({self.ecodes.EV_KEY: [self.ecodes.BTN_LEFT],
                                self.ecodes.EV_REL: [self.ecodes.REL_X, self.ecodes.REL_Y]},
                               name="nubtap virtual button")
        self.det = Detector(Config())
        self.settler = Settler()
        self.gate = ButtonGate()
        self.filter_drift = self.block_buttons = False
        self.clone = None
        self.frame = []
        self.dev = None
        self.watch = None
        self.close_timer = None
        self.waiting = False
        self.dx = self.dy = 0
        self.apply_settings()

    def apply_settings(self):
        self.det.cfg = Config.for_level(self.settings.get_int("sensitivity"))
        enabled = self.settings.get_boolean("enabled")
        filter_drift = self.settings.get_boolean("filter-drift")
        block_buttons = self.settings.get_boolean("block-buttons-while-typing")
        print(f"nubtap: {'enabled' if enabled else 'disabled'}, "
              f"sensitivity {self.settings.get_int('sensitivity')}, "
              f"drift filter {'on' if filter_drift else 'off'}, "
              f"button block {'on' if block_buttons else 'off'}", flush=True)
        if (filter_drift or block_buttons) != (self.filter_drift or self.block_buttons) and self.dev is not None:
            self.disconnect()
        self.filter_drift, self.block_buttons = filter_drift, block_buttons
        if enabled and self.dev is None:
            self.connect()
        elif not enabled and self.dev is not None:
            self.disconnect()

    def connect(self):
        for path in self.evdev.list_devices():
            dev = self.evdev.InputDevice(path)
            if DEVICE_NAME in dev.name:
                self.dev = dev
                self.det = Detector(self.det.cfg)
                self.settler = Settler()
                self.gate = ButtonGate()
                if self.filter_drift or self.block_buttons:
                    self.take_over(dev)
                self.watch = self.GLib.io_add_watch(
                    dev.fd, self.GLib.IO_IN | self.GLib.IO_ERR | self.GLib.IO_HUP, self.on_input)
                print(f"nubtap: listening on {dev.path} ({dev.name})", flush=True)
                self.waiting = False
                return False
            dev.close()
        if not self.waiting:
            print(f"nubtap: no input device named *{DEVICE_NAME}*, waiting", flush=True)
            self.waiting = True
        self.GLib.timeout_add_seconds(2, self.retry)
        return False

    def take_over(self, dev):
        """Grab the stick and pass its events on through a copy, so drift and stray presses can be dropped."""
        try:
            dev.grab()
        except OSError as err:
            print(f"nubtap: cannot grab {dev.path}, drift filter and button block off: {err}", flush=True)
            return
        self.clone = self.evdev.UInput.from_device(
            dev, name="nubtap pointing stick", input_props=dev.input_props(),
            bustype=dev.info.bustype, vendor=dev.info.vendor, product=dev.info.product)
        self.frame = []

    def retry(self):
        if self.dev is None and self.settings.get_boolean("enabled"):
            self.connect()
        return False

    def disconnect(self):
        if self.close_timer:
            self.GLib.source_remove(self.close_timer)
            self.close_timer = None
        if self.watch:
            self.GLib.source_remove(self.watch)
            self.watch = None
        if self.clone is not None:
            self.clone.close()
            self.clone = None
        dev, self.dev = self.dev, None
        if dev is not None:
            dev.close()

    def click(self, t):
        if self.settings.get_boolean("pause-while-typing") and typed_recently(TYPING_MARK, time.time()):
            print(f"<7>nubtap: tap at {t:.3f} ignored while typing", flush=True)
            return
        print(f"<7>nubtap: tap at {t:.3f}", flush=True)
        for value in (1, 0):
            self.ui.write(self.ecodes.EV_KEY, self.ecodes.BTN_LEFT, value)
            self.ui.syn()

    def on_burst_end(self):
        self.close_timer = None
        tap = self.det.close()
        if tap is not None:
            self.click(tap)
        return False

    def on_input(self, fd, condition):
        try:
            events = list(self.dev.read())
        except OSError as err:
            print(f"nubtap: lost {self.dev.path}: {err}", flush=True)
            self.watch = None  # returning False removes it
            self.disconnect()
            self.GLib.timeout_add_seconds(1, self.retry)
            return False
        ec = self.ecodes
        for ev in events:
            if self.clone is not None:
                self.frame.append(ev)
            if ev.type == ec.EV_KEY and ev.value in (0, 1):
                self.det.button(ev.value == 1)
                self.settler.button(ev.timestamp(), ev.code, ev.value == 1)
            elif ev.type == ec.EV_REL:
                if ev.code == ec.REL_X:
                    self.dx += ev.value
                elif ev.code == ec.REL_Y:
                    self.dy += ev.value
            elif ev.type == ec.EV_SYN and self.clone is not None:
                self.forward()
            if ev.type == ec.EV_SYN and (self.dx or self.dy):
                tap = self.det.motion(ev.timestamp(), self.dx, self.dy)
                if tap is not None:
                    self.click(tap)
                self.dx = self.dy = 0
                if self.close_timer:
                    self.GLib.source_remove(self.close_timer)
                self.close_timer = self.GLib.timeout_add(int(GAP * 1000), self.on_burst_end)
        return True

    def forward(self):
        """Pass one report to the copy, without drift and without presses made while typing."""
        frame, self.frame = self.frame, []
        ec = self.ecodes
        moved = self.dx or self.dy
        keep = not (self.filter_drift and moved) or self.settler.keep(frame[-1].timestamp(), self.dx, self.dy)
        typing = None
        for ev in frame:
            if ev.type == ec.EV_REL and not keep:
                continue
            if ev.type == ec.EV_KEY and self.block_buttons:
                if typing is None:
                    typing = typed_recently(TYPING_MARK, time.time())
                if not self.gate.keep(ev.code, ev.value, typing):
                    print(f"<7>nubtap: button {ev.code:#x} {'press' if ev.value else 'release'} dropped while typing", flush=True)
                    continue
            self.clone.write_event(ev)

    def run(self):
        self.GLib.MainLoop().run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", metavar="LOG",
                        help="report taps found in a `libinput debug-events` log instead of clicking")
    parser.add_argument("--sensitivity", type=int, default=3, choices=range(1, 6),
                        help="sensitivity level for --replay (default 3)")
    args = parser.parse_args()
    if args.replay:
        taps = replay(args.replay, Config.for_level(args.sensitivity))
        for t in taps:
            print(f"tap at {t:.2f}s")
        print(f"{len(taps)} taps")
        return
    Service().run()


if __name__ == "__main__":
    sys.exit(main())
