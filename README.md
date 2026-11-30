# nubtap

Tap the pointing stick of a ThinkPad to left-click, like "Press to Select" on Windows.

Newer Elan pointing sticks (for example in the ThinkPad T14 Gen 5) accept the
kernel `press_to_select` switch but never report a click, and they send no
pressure data. nubtap watches the raw motion of the stick and recognises a tap
by its shape: a burst of at most a few reports, under 60 ms, with almost no
travel, that does not follow real pointer movement. It then sends a left click
through a virtual `uinput` device. The pointer keeps working as before, because
nubtap does not grab the stick.

## Install

```
rpmbuild -ba packaging/nubtap.spec   # after placing the source tarball in ~/rpmbuild/SOURCES
sudo dnf install ~/rpmbuild/RPMS/noarch/nubtap-*.rpm
sudo systemctl enable --now nubtap
```

Turn it off with `sudo systemctl disable --now nubtap`.

## Tuning

Thresholds live in `/etc/nubtap.conf`. To check new values against a recording
without clicking anything:

```
sudo libinput debug-events --device /dev/input/eventN > taps.log
nubtap --config my.conf --replay taps.log
```

## Tests

```
python3 -m unittest discover -s tests
```

The recordings in `tests/data` come from a ThinkPad T14 Gen 5: normal movement,
deliberate taps, and a resting finger followed by fine aiming.
