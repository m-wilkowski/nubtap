import Gio from 'gi://Gio';
import GObject from 'gi://GObject';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {Extension, gettext as _} from 'resource:///org/gnome/shell/extensions/extension.js';

const SCHEMA = 'io.github.m_wilkowski.Nubtap';
const APP_ID = 'io.github.m_wilkowski.Nubtap.desktop';

const TapToggle = GObject.registerClass(
class TapToggle extends QuickMenuToggle {
    _init() {
        super._init({
            title: _('Tapping'),
            iconName: 'input-mouse-symbolic',
            toggleMode: true,
        });
        this._settings = new Gio.Settings({schema_id: SCHEMA});
        this._settings.bind('enabled', this, 'checked', Gio.SettingsBindFlags.DEFAULT);

        this.menu.setHeader('input-mouse-symbolic', _('Pointing Stick Tap'),
            _('Tap the stick to click'));

        this._levels = [];
        for (let level = 1; level <= 5; level++) {
            const item = new PopupMenu.PopupMenuItem(this._levelName(level));
            item.connect('activate', () => this._settings.set_int('sensitivity', level));
            this.menu.addMenuItem(item);
            this._levels.push(item);
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.menu.addAction(_('Tap Settings'), () => {
            Main.panel.closeQuickSettings();
            Gio.DesktopAppInfo.new(APP_ID)?.launch([], null);
        });

        this._settings.connectObject('changed::sensitivity', () => this._sync(), this);
        this._sync();
    }

    _levelName(level) {
        if (level === 1)
            return _('Sensitivity 1 (low)');
        if (level === 5)
            return _('Sensitivity 5 (high)');
        return _('Sensitivity %d').format(level);
    }

    _sync() {
        const current = this._settings.get_int('sensitivity');
        this.subtitle = _('Sensitivity %d').format(current);
        this._levels.forEach((item, i) => item.setOrnament(i + 1 === current
            ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE));
    }

    destroy() {
        Gio.Settings.unbind(this, 'checked');
        super.destroy();
    }
});

const Indicator = GObject.registerClass(
class Indicator extends SystemIndicator {
    _init() {
        super._init();
        this.quickSettingsItems.push(new TapToggle());
    }
});

export default class NubtapExtension extends Extension {
    enable() {
        this._indicator = new Indicator();
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
    }

    disable() {
        this._indicator.quickSettingsItems.forEach(item => item.destroy());
        this._indicator.destroy();
        this._indicator = null;
    }
}
