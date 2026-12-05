#!/usr/bin/python3
"""Settings window for nubtap."""

import gettext
import subprocess
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

APP_ID = "io.github.m_wilkowski.Nubtap"
_ = gettext.translation("nubtap", fallback=True).gettext


def service_running():
    result = subprocess.run(["systemctl", "--user", "is-active", "--quiet", "nubtap.service"])
    return result.returncode == 0


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=_("Pointing Stick Tap"),
                         default_width=560, default_height=440)
        settings = Gio.Settings.new(APP_ID)
        page = Adw.PreferencesPage()

        tap = Adw.PreferencesGroup(
            description=_("A short tap on the pointing stick works as a left click."))
        enabled = Adw.SwitchRow(title=_("Tap to click"))
        settings.bind("enabled", enabled, "active", Gio.SettingsBindFlags.DEFAULT)
        tap.add(enabled)
        tap.add(self.sensitivity_row(settings))
        page.add(tap)

        drift = Adw.PreferencesGroup()
        settle = Adw.SwitchRow(
            title=_("Stop drift after scrolling"),
            subtitle=_("Holds the cursor still while the stick settles after middle button scrolling"))
        settings.bind("filter-drift", settle, "active", Gio.SettingsBindFlags.DEFAULT)
        drift.add(settle)
        typing = Adw.SwitchRow(title=_("Pause while typing"),
                               subtitle=_("Ignores taps for half a second after a key press"))
        settings.bind("pause-while-typing", typing, "active", Gio.SettingsBindFlags.DEFAULT)
        drift.add(typing)
        buttons = Adw.SwitchRow(title=_("Block buttons while typing"),
                                subtitle=_("Ignores the stick buttons for half a second after a key press"))
        settings.bind("block-buttons-while-typing", buttons, "active", Gio.SettingsBindFlags.DEFAULT)
        drift.add(buttons)
        page.add(drift)

        test = Adw.PreferencesGroup(title=_("Try it"))
        self.count = 0
        self.counter = Gtk.Label(label="0", css_classes=["numeric", "title-4"])
        field = Adw.ActionRow(title=_("Test field"),
                              subtitle=_("Point here and tap the stick"))
        field.add_suffix(self.counter)
        click = Gtk.GestureClick(button=1)
        click.connect("released", self.on_click)
        field.add_controller(click)
        test.add(field)
        page.add(test)

        self.banner = Adw.Banner(title=_("The background service is not running"),
                                 button_label=_("Start"))
        self.banner.connect("button-clicked", self.on_start)
        self.banner.set_revealed(not service_running())

        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        view.add_top_bar(self.banner)
        self.set_content(view)

    @staticmethod
    def sensitivity_row(settings):
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 5, 1)
        scale.set_draw_value(False)
        scale.set_round_digits(0)
        scale.set_hexpand(True)
        for level in range(1, 6):
            scale.add_mark(level, Gtk.PositionType.BOTTOM, None)
        scale.set_value(settings.get_int("sensitivity"))
        scale.connect("value-changed",
                      lambda s: settings.set_int("sensitivity", round(s.get_value())))
        settings.connect("changed::sensitivity",
                         lambda st, key: scale.set_value(st.get_int(key)))
        scale.update_property([Gtk.AccessibleProperty.LABEL], [_("Sensitivity")])

        low = Gtk.Label(label=_("Low"), xalign=0, css_classes=["dim-label", "caption"])
        high = Gtk.Label(label=_("High"), xalign=1, css_classes=["dim-label", "caption"])
        same_width = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        same_width.add_widget(low)
        same_width.add_widget(high)
        slider = Gtk.Box(spacing=12)
        slider.append(low)
        slider.append(scale)
        slider.append(high)

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        text.append(Gtk.Label(label=_("Sensitivity"), xalign=0, css_classes=["title"]))
        text.append(Gtk.Label(
            label=_("Higher catches lighter taps, lower gives fewer accidental clicks"),
            xalign=0, wrap=True, css_classes=["subtitle"]))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      margin_top=12, margin_bottom=6, margin_start=12, margin_end=12)
        box.append(text)
        box.append(slider)
        row = Adw.PreferencesRow(activatable=False, child=box)
        settings.bind("enabled", row, "sensitive", Gio.SettingsBindFlags.GET)
        return row

    def on_click(self, *_args):
        self.count += 1
        self.counter.set_label(str(self.count))

    def on_start(self, banner):
        subprocess.run(["systemctl", "--user", "enable", "--now", "nubtap.service"])
        banner.set_revealed(not service_running())


def main():
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda a: (a.props.active_window or Window(a)).present())
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
