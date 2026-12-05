Name:           nubtap
Version:        0.5.0
Release:        1%{?dist}
Summary:        Left click on a pointing stick tap
License:        MIT
URL:            https://github.com/m-wilkowski/nubtap
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  gettext
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros
Requires:       python3-evdev
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
%{?systemd_requires}

%description
nubtap turns a short tap on a ThinkPad pointing stick into a left mouse
click, for sticks whose firmware ignores the kernel press_to_select switch.
It runs in the user session and comes with a settings window and a
GNOME Shell quick settings toggle.

%prep
%autosetup

%build
msgfmt -c -o pl.mo po/pl.po

%install
install -Dm755 nubtap.py %{buildroot}%{_bindir}/nubtap
install -Dm755 nubtap-settings.py %{buildroot}%{_bindir}/nubtap-settings
install -Dm644 data/nubtap.service %{buildroot}%{_userunitdir}/nubtap.service
install -Dm755 nubtap-keywatch.py %{buildroot}%{_libexecdir}/nubtap-keywatch
install -Dm644 data/nubtap-keywatch.service %{buildroot}%{_unitdir}/nubtap-keywatch.service
install -Dm644 data/70-nubtap.rules %{buildroot}%{_udevrulesdir}/70-nubtap.rules
install -Dm644 data/io.github.m_wilkowski.Nubtap.gschema.xml %{buildroot}%{_datadir}/glib-2.0/schemas/io.github.m_wilkowski.Nubtap.gschema.xml
install -Dm644 data/io.github.m_wilkowski.Nubtap.desktop %{buildroot}%{_datadir}/applications/io.github.m_wilkowski.Nubtap.desktop
install -Dm644 data/io.github.m_wilkowski.Nubtap.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/io.github.m_wilkowski.Nubtap.svg
install -Dm644 -t %{buildroot}%{_datadir}/gnome-shell/extensions/nubtap@m-wilkowski.github.io shell-extension/extension.js shell-extension/metadata.json
install -Dm644 pl.mo %{buildroot}%{_datadir}/locale/pl/LC_MESSAGES/nubtap.mo
%find_lang %{name}

%check
python3 -m unittest discover -s tests

%post
%systemd_user_post nubtap.service
%systemd_post nubtap-keywatch.service
if [ $1 -eq 1 ]; then
    systemctl enable --now nubtap-keywatch.service || :
fi
udevadm trigger --subsystem-match=input --property-match=ID_INPUT_POINTINGSTICK=1 || :
if [ $1 -eq 1 ]; then
    systemctl --global enable nubtap.service || :
fi

%preun
%systemd_user_preun nubtap.service
%systemd_preun nubtap-keywatch.service

%postun
%systemd_user_postun nubtap.service
%systemd_postun_with_restart nubtap-keywatch.service

# nubtap-keywatch is new in 0.4.0; turn it on for upgrades too.
%triggerun -- nubtap < 0.4.0
systemctl enable --now nubtap-keywatch.service || :

# 0.1.x ran as a system service; stop it and enable the user service instead.
%posttrans
if [ -L %{_sysconfdir}/systemd/system/multi-user.target.wants/nubtap.service ]; then
    rm -f %{_sysconfdir}/systemd/system/multi-user.target.wants/nubtap.service
    systemctl daemon-reload || :
    systemctl stop nubtap.service || :
    systemctl --global enable nubtap.service || :
fi

%files -f %{name}.lang
%license LICENSE
%doc README.md
%{_bindir}/nubtap
%{_bindir}/nubtap-settings
%{_userunitdir}/nubtap.service
%{_libexecdir}/nubtap-keywatch
%{_unitdir}/nubtap-keywatch.service
%{_udevrulesdir}/70-nubtap.rules
%{_datadir}/glib-2.0/schemas/io.github.m_wilkowski.Nubtap.gschema.xml
%{_datadir}/applications/io.github.m_wilkowski.Nubtap.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.m_wilkowski.Nubtap.svg
%{_datadir}/gnome-shell/extensions/nubtap@m-wilkowski.github.io/

%changelog
* Sat Dec 05 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.5.0-1
- Block the stick buttons for half a second after a key press

* Sat Dec 05 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.4.0-1
- Optional filter for the drift after middle button scrolling
- Pause taps while typing, with the nubtap-keywatch system service
- Accept a tap 0.2 s after aiming at sensitivity 3-5; keep the longer guard after a resting finger or button scrolling

* Thu Dec 03 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.3.0-2
- Application icon

* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.3.0-1
- GNOME Shell quick settings toggle with sensitivity menu

* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.2.0-1
- Run in the user session instead of as a system service
- Settings in GSettings: on/off and five sensitivity levels, applied at once
- Settings window with a test field
- Drop /etc/nubtap.conf

* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.1.1-1
- Ignore stick motion while a button is held (middle-button scrolling)
- Log each tap to the journal at debug level
- Restrict the service to input devices

* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.1.0-1
- First release
