# Automatic echo cancellation for Bluetooth calls

This optional example watches PipeWire's telephony service for calls and routes the
phone's Bluetooth audio streams through the echo-cancelled microphone and speakers.
It does not change the default devices, so other applications keep their own routes.
It works independently of Handset, including for calls started on the phone while it
is connected over Bluetooth HFP.

First complete the [echo cancellation setup](../echo-cancellation.md). Both virtual
devices must exist; verify that their underlying microphone and speakers are correct.
The system needs Python 3, PyGObject (`gi`), `pactl`, and systemd user services;
distribution package names vary. The helper uses the host audio service, not the
Handset Flatpak. It watches for dialing, alerting, active and held calls, and waits
until both phone streams appear before routing them.

From a checkout of this repository, install and start it:

```sh
install -Dm755 docs/examples/handset-call-echo ~/.local/libexec/handset-call-echo
install -Dm644 docs/examples/handset-call-echo.service ~/.config/systemd/user/handset-call-echo.service
systemctl --user daemon-reload
systemctl --user enable --now handset-call-echo.service
```

Make a test call and check the sound in both directions. The helper has been tested
with PipeWire 1.6.0 and one Bluetooth phone; behavior on other configurations may
vary. Routing is restored when the helper stops if the call streams still exist and
are still using the echo-cancelled devices. If you change a call's route manually,
the helper stops automatic routing for that call. Applications with their own echo
cancellation may behave differently.

To inspect the service or disable automatic routing:

```sh
systemctl --user status handset-call-echo.service
journalctl --user -u handset-call-echo.service -b
systemctl --user disable --now handset-call-echo.service
```

Disabling the service leaves the echo-cancelled devices available for manual use.
To remove the example files too, delete `~/.local/libexec/handset-call-echo` and
`~/.config/systemd/user/handset-call-echo.service`, then run
`systemctl --user daemon-reload`.

## Testing the example

`test_handset_call_echo.py` is an optional developer test for the routing helper.
It simulates call streams to check routing, restoration and manual device changes;
it does not place calls or change your audio settings. It is not needed to run the
service. From a repository checkout with PyGObject installed, run:

```sh
/usr/bin/python3 docs/examples/test_handset_call_echo.py
```
