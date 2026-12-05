# nubtap

Tap the pointing stick of a ThinkPad to left-click, like "Press to Select" on Windows.

Newer Elan pointing sticks (for example in the ThinkPad T14 Gen 5) accept the
kernel `press_to_select` switch but never report a click, and they send no
pressure data. nubtap watches the raw motion of the stick and recognises a tap
by its shape: a burst of at most a few reports, under 60 ms, with almost no
travel, that does not follow real pointer movement. It then sends a left click
through a virtual `uinput` device. The pointer keeps working as before, because
nubtap does not grab the stick.

nubtap runs in your desktop session, not as root: a udev rule gives the user of
the active seat access to the pointing stick, the same way Fedora already
grants access to `/dev/uinput`.

## Install

On Fedora 43 and newer:

```
sudo dnf copr enable m-wilkowski/nubtap
sudo dnf install nubtap
```

Log out and back in, or start it right away with
`systemctl --user enable --now nubtap`.

To build the package yourself, put `git archive --prefix=nubtap-VERSION/` output
in `~/rpmbuild/SOURCES` and run `rpmbuild -ba packaging/nubtap.spec`.



## Settings

Turn on the **Pointing Stick Tap** extension (in the Extensions app, or with
`gnome-extensions enable nubtap@m-wilkowski.github.io` after logging in again)
to get a **Tapping** toggle in quick settings, next to Wi-Fi and Bluetooth. Its
menu picks the sensitivity and opens the settings window.

![Pointing Stick Tap window](docs/settings.png)

Open **Pointing Stick Tap** from the app grid to turn tapping on or off, pick a
sensitivity from 1 (fewest accidental clicks) to 5 (catches the lightest taps)
and try it on a test field. Changes apply at once. The same settings are in
GSettings:

```
gsettings set io.github.m_wilkowski.Nubtap enabled false
gsettings set io.github.m_wilkowski.Nubtap sensitivity 4
```

Some sticks keep moving the cursor for a second or two after scrolling with the
middle button. **Stop drift after scrolling** (`filter-drift`) makes nubtap take
over the stick and pass its events on through a copy named
`nubtap pointing stick`, without that drift. If nubtap stops, the kernel hands
the stick back to the desktop.

**Pause while typing** (`pause-while-typing`, on by default) ignores taps for
half a second after a key press. Reading the keyboard means reading everything
typed on it, so a separate system service, `nubtap-keywatch`, does it as root
and tells nubtap only the time of a recent key press, rounded to a quarter second,
in `/run/nubtap/typing`. Only the user of the active seat can enter
`/run/nubtap`, through a POSIX ACL.

**Block buttons while typing** (`block-buttons-while-typing`, on by default)
drops presses of the three stick buttons for half a second after a key press,
so a palm resting on them does not click or paste while you type. It uses the
same typing mark and, like the drift filter, takes over the stick.

Each click nubtap sends is logged at debug level: `journalctl --user -u nubtap -p debug`.

To check a sensitivity level against a recording without clicking anything:

```
sudo libinput debug-events --device /dev/input/eventN > taps.log
nubtap --replay taps.log --sensitivity 4
```

## Tests

```
python3 -m unittest discover -s tests
```

The recordings in `tests/data` come from a ThinkPad T14 Gen 5: normal movement,
deliberate taps, and a resting finger followed by fine aiming.
