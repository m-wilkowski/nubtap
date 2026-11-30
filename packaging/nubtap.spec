Name:           nubtap
Version:        0.1.1
Release:        1%{?dist}
Summary:        Left click on a pointing stick tap
License:        MIT
URL:            https://github.com/m-wilkowski/nubtap
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros
Requires:       python3-evdev
%{?systemd_requires}

%description
nubtap turns a short tap on a ThinkPad pointing stick into a left mouse
click, for sticks whose firmware ignores the kernel press_to_select switch.

%prep
%autosetup

%install
install -Dm755 nubtap.py %{buildroot}%{_bindir}/nubtap
install -Dm644 packaging/nubtap.service %{buildroot}%{_unitdir}/nubtap.service
install -Dm644 packaging/nubtap.conf %{buildroot}%{_sysconfdir}/nubtap.conf

%check
python3 -m unittest discover -s tests

%post
%systemd_post nubtap.service

%preun
%systemd_preun nubtap.service

%postun
%systemd_postun_with_restart nubtap.service

%files
%license LICENSE
%doc README.md
%{_bindir}/nubtap
%{_unitdir}/nubtap.service
%config(noreplace) %{_sysconfdir}/nubtap.conf

%changelog
* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.1.1-1
- Ignore stick motion while a button is held (middle-button scrolling)
- Log each tap to the journal at debug level
- Restrict the service to input devices

* Mon Nov 30 2026 Michał Wilkowski <86675144+m-wilkowski@users.noreply.github.com> - 0.1.0-1
- First release
