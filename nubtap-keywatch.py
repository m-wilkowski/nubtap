#!/usr/bin/python3
"""Tell nubtap when the keyboard is in use, so taps can wait while you type.

Runs as root, because reading a keyboard means reading everything typed on it.
nubtap learns only the time of a recent key press, rounded to a quarter second,
from a directory that only the user of the active seat can enter.
"""

import grp
import os
import pwd
import select
import sys
import time

MARK = "/run/nubtap/typing"
SEAT = "/run/systemd/seats/seat0"
THROTTLE = 0.25  # seconds between two updates of the mark
RESCAN = 5       # seconds between looks for new keyboards
EV_KEY, KEY_ESC, KEY_A, KEY_KPDOT = 1, 1, 30, 83
MODIFIERS = {29, 42, 54, 56, 97, 100, 125, 126}  # Ctrl, Shift, Alt and Super, left and right
TYPING = set(range(KEY_ESC, KEY_KPDOT + 1)) - MODIFIERS
warned = set()  # users already told about a shared group


class Throttle:
    def __init__(self):
        self.last = float("-inf")

    def press(self, t, code):
        """Return whether a key press at time t should update the mark."""
        if code not in TYPING or t - self.last < THROTTLE:
            return False
        self.last = t
        return True


def seat_uid():
    """Return the uid of the user on the active seat, or None at the login screen."""
    try:
        with open(SEAT) as seat:
            for line in seat:
                if line.startswith("ACTIVE_UID="):
                    return int(line.split("=", 1)[1])
    except FileNotFoundError:
        pass
    return None


def private_gid(uid):
    """Return the user's own group, or None if the primary group is shared with others."""
    user = pwd.getpwuid(uid)
    group = grp.getgrgid(user.pw_gid)
    if group.gr_name == user.pw_name and set(group.gr_mem) <= {user.pw_name}:
        return user.pw_gid
    return None


def mark(t):
    uid = seat_uid()
    if uid is None:
        return
    gid = private_gid(uid)
    if gid is None:
        if uid not in warned:
            print(f"nubtap-keywatch: uid {uid} has no private group, not marking", flush=True)
            warned.add(uid)
        return
    os.chown(os.path.dirname(MARK), -1, gid)
    t -= t % THROTTLE
    new = MARK + ".new"
    if os.path.lexists(new):
        os.unlink(new)
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.utime(fd, (t, t))
        os.fchown(fd, uid, -1)
    finally:
        os.close(fd)
    os.rename(new, MARK)


def main():
    import evdev
    throttle = Throttle()
    keyboards = {}
    while True:
        present = set(evdev.list_devices())
        for path in present - keyboards.keys():
            dev = evdev.InputDevice(path)
            if KEY_A in dev.capabilities().get(EV_KEY, []):
                keyboards[path] = dev
            else:
                dev.close()
                keyboards[path] = None
        for path in keyboards.keys() - present:
            if keyboards[path] is not None:
                keyboards[path].close()
            del keyboards[path]
        end = time.monotonic() + RESCAN
        while (left := end - time.monotonic()) > 0:
            ready, _, _ = select.select([d for d in keyboards.values() if d], [], [], left)
            for dev in ready:
                try:
                    events = list(dev.read())
                except OSError:
                    del keyboards[dev.path]
                    dev.close()
                    continue
                for ev in events:
                    if ev.type == EV_KEY and ev.value == 1 and throttle.press(ev.timestamp(), ev.code):
                        mark(ev.timestamp())


if __name__ == "__main__":
    sys.exit(main())
