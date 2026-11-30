#!/usr/bin/python3
"""Turn a short tap on a ThinkPad pointing stick into a left click."""

import argparse
import configparser
import dataclasses
import re
import select
import sys
import time

CONFIG_PATH = "/etc/nubtap.conf"


@dataclasses.dataclass
class Config:
    device_name: str = "TrackPoint"
    gap: float = 0.10          # seconds of silence that end a burst
    max_duration: float = 0.06  # longest burst that still counts as a tap
    max_events: int = 5
    max_travel: int = 12        # sum of |dx| + |dy| in raw device units
    guard: float = 0.70         # ignore taps this soon after real movement

    @classmethod
    def load(cls, path):
        parser = configparser.ConfigParser()
        if not parser.read(path):
            return cls()
        section = parser["nubtap"]
        return cls(**{f.name: f.type(section[f.name])
                      for f in dataclasses.fields(cls) if f.name in section})


class Detector:
    def __init__(self, cfg):
        self.cfg = cfg
        self.burst = []
        self.last_move_end = float("-inf")
        self.prev_tap = False
        self.held = 0             # buttons held down right now
        self.burst_held = False   # a button was held during the current burst

    def button(self, down):
        """Track physical buttons: stick motion with a button held is scrolling, not a tap."""
        self.held = max(0, self.held + (1 if down else -1))

    def motion(self, t, dx, dy):
        """Add one motion report; return the start time of a tap it ended, or None."""
        tap = None
        if self.burst and t - self.burst[-1][0] >= self.cfg.gap:
            tap = self.close()
        self.burst.append((t, dx, dy))
        self.burst_held |= self.held > 0
        return tap

    def close(self):
        """End the current burst; return its start time if it was a tap, else None."""
        if not self.burst:
            return None
        start, end = self.burst[0][0], self.burst[-1][0]
        travel = sum(abs(dx) + abs(dy) for _, dx, dy in self.burst)
        small = (end - start <= self.cfg.max_duration
                 and len(self.burst) <= self.cfg.max_events
                 and travel <= self.cfg.max_travel
                 and not self.burst_held)
        self.burst = []
        self.burst_held = False
        if not small:
            self.last_move_end = end
            self.prev_tap = False
            return None
        if self.prev_tap or start - self.last_move_end >= self.cfg.guard:
            self.prev_tap = True
            return start
        return None


MOTION = re.compile(r"POINTER_MOTION\s+\d+\s+\+(\d+\.\d+)s.*\(\s*([-+]?\d+\.\d+)/\s*([-+]?\d+\.\d+)\)")


def replay(path, cfg):
    """Run the detector on a `libinput debug-events` log; return tap times."""
    det = Detector(cfg)
    taps = []
    with open(path) as log:
        for line in log:
            m = MOTION.search(line)
            if not m:
                continue
            taps.append(det.motion(float(m[1]), float(m[2]), float(m[3])))
    taps.append(det.close())
    return [t for t in taps if t is not None]


def find_device(evdev, name):
    for path in evdev.list_devices():
        dev = evdev.InputDevice(path)
        if name in dev.name:
            return dev
        dev.close()
    return None


def click(ui, ecodes, t):
    print(f"<7>nubtap: tap at {t:.3f}", flush=True)
    for value in (1, 0):
        ui.write(ecodes.EV_KEY, ecodes.BTN_LEFT, value)
        ui.syn()


def run(cfg):
    import evdev
    from evdev import ecodes

    ui = evdev.UInput({ecodes.EV_KEY: [ecodes.BTN_LEFT],
                       ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y]},
                      name="nubtap virtual button")
    waiting = False
    while True:
        dev = find_device(evdev, cfg.device_name)
        if dev is None:
            if not waiting:
                print(f"nubtap: no input device named *{cfg.device_name}*, waiting", flush=True)
                waiting = True
            time.sleep(2)
            continue
        waiting = False
        print(f"nubtap: listening on {dev.path} ({dev.name})", flush=True)
        det = Detector(cfg)
        dx = dy = 0
        try:
            while True:
                ready, _, _ = select.select([dev.fd], [], [], cfg.gap if det.burst else None)
                if not ready:
                    tap = det.close()
                    if tap is not None:
                        click(ui, ecodes, tap)
                    continue
                for ev in dev.read():
                    if ev.type == ecodes.EV_KEY and ev.value in (0, 1):
                        det.button(ev.value == 1)
                    elif ev.type == ecodes.EV_REL:
                        if ev.code == ecodes.REL_X:
                            dx += ev.value
                        elif ev.code == ecodes.REL_Y:
                            dy += ev.value
                    elif ev.type == ecodes.EV_SYN and (dx or dy):
                        tap = det.motion(ev.timestamp(), dx, dy)
                        if tap is not None:
                            click(ui, ecodes, tap)
                        dx = dy = 0
        except OSError as err:
            print(f"nubtap: lost {dev.path}: {err}", flush=True)
            dev.close()
            time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=CONFIG_PATH)
    parser.add_argument("--replay", metavar="LOG",
                        help="report taps found in a `libinput debug-events` log instead of clicking")
    args = parser.parse_args()
    cfg = Config.load(args.config)
    if args.replay:
        taps = replay(args.replay, cfg)
        for t in taps:
            print(f"tap at {t:.2f}s")
        print(f"{len(taps)} taps")
        return
    run(cfg)


if __name__ == "__main__":
    sys.exit(main())
