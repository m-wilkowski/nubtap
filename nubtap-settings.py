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
                         default_width=480, default_height=560)
        settings = Gio.Settings.new(APP_ID)
        page = Adw.PreferencesPage()

        tap = Adw.PreferencesGroup(
            description=_("A short tap on the red pointing stick works as a left click."))
        enabled = Adw.SwitchRow(title=_("Tap to click"))
        settings.bind("enabled", enabled, "active", Gio.SettingsBindFlags.DEFAULT)
        tap.add(enabled)

        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 5, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_valign(Gtk.Align.CENTER)
        scale.add_mark(1, Gtk.PositionType.BOTTOM, _("Fewer accidental clicks"))
        scale.add_mark(3, Gtk.PositionType.BOTTOM, None)
        scale.add_mark(5, Gtk.PositionType.BOTTOM, _("Lightest taps"))
        for level in (2, 4):
            scale.add_mark(level, Gtk.PositionType.BOTTOM, None)
        scale.set_value(settings.get_int("sensitivity"))
        scale.connect("value-changed",
                      lambda s: settings.set_int("sensitivity", round(s.get_value())))
        settings.connect("changed::sensitivity",
                         lambda st, key: scale.set_value(st.get_int(key)))
        settings.bind("enabled", scale, "sensitive", Gio.SettingsBindFlags.GET)
        sensitivity = Adw.PreferencesRow(activatable=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                      margin_top=12, margin_bottom=12, margin_start=12, margin_end=12)
        box.append(Gtk.Label(label=_("Sensitivity"), xalign=0))
        box.append(scale)
        sensitivity.set_child(box)
        tap.add(sensitivity)
        page.add(tap)

        test = Adw.PreferencesGroup(
            title=_("Try it"),
            description=_("Move the pointer over the field below and tap the stick."))
        self.count = 0
        self.counter = Gtk.Label(label=_("Clicks: %d") % 0, css_classes=["title-2"],
                                 margin_top=36, margin_bottom=36)
        field = Gtk.Frame(child=self.counter)
        click = Gtk.GestureClick(button=1)
        click.connect("released", self.on_click)
        field.add_controller(click)
        test.add(field)
        page.add(test)

        status = Adw.PreferencesGroup()
        running = service_running()
        row = Adw.ActionRow(
            title=_("Background service"),
            subtitle=_("Running") if running else
            _("Not running. Start it with: systemctl --user enable --now nubtap"))
        row.add_prefix(Gtk.Image(icon_name="emblem-ok-symbolic" if running
                                 else "dialog-warning-symbolic"))
        status.add(row)
        page.add(status)

        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.set_content(view)

    def on_click(self, *_args):
        self.count += 1
        self.counter.set_label(_("Clicks: %d") % self.count)


def main():
    app = Adw.Application(application_id=APP_ID)
    app.connect("activate", lambda a: (a.props.active_window or Window(a)).present())
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
