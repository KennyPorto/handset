from types import SimpleNamespace

import pytest
from jeepney.wrappers import DBusErrorResponse

from handset import app
from handset.telephony import Call

PHONE = "/org/pipewire/Telephony/ag1"
ANA = {"name": "Ana", "numbers": [{"number": "+1 202 555 0123", "label": "Mobile"}]}


@pytest.fixture
def setup(monkeypatch, tmp_path):
    """A Backend with fake D-Bus services. Returns (backend, phones, pulled):
    add to ``phones`` and call refresh() to connect; ``pulled`` lists the downloads."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    stored = {}  # settings, kept out of the user's real config
    monkeypatch.setattr(app.QSettings, "value", lambda self, key, default, type: stored.get(key, default))
    monkeypatch.setattr(app.QSettings, "setValue", lambda self, key, value: stored.update({key: value}))
    phones = []

    class FakeTelephony:
        def __init__(self, conn):
            pass

        def state(self):
            return list(phones), []

        def address(self, phone):
            return "AA:BB:CC:DD:EE:FF"

    monkeypatch.setattr(app, "open_dbus_connection", lambda bus: None)
    monkeypatch.setattr(app, "Telephony", FakeTelephony)
    monkeypatch.setattr(app, "Notifier", lambda conn: None)
    monkeypatch.setattr(app, "Bluetooth", lambda: None)
    monkeypatch.setattr(app.Backend, "_lookup_name", lambda self, phones: "Phone")
    # Run the download right away instead of on a thread.
    monkeypatch.setattr(app.threading, "Thread", lambda target, daemon: SimpleNamespace(start=target))
    pulled = []
    monkeypatch.setattr(app, "download",
                        lambda address, cache_dir: pulled.append(address) or {"contacts": [ANA]})
    return app.Backend(), phones, pulled


def test_contacts_sync_when_the_phone_connects(setup):
    backend, phones, pulled = setup
    assert pulled == []
    phones.append(PHONE)
    backend.refresh()
    assert pulled == ["AA:BB:CC:DD:EE:FF"]
    assert backend.contacts == [ANA]


def test_turning_contacts_off_deletes_them_and_stops_syncing(setup):
    backend, phones, pulled = setup
    phones.append(PHONE)
    backend.refresh()
    backend.setUseContacts(False)
    assert backend.contacts == []
    assert not backend.phonebook.file.exists()
    backend.syncContacts(True)
    assert pulled == ["AA:BB:CC:DD:EE:FF"]  # no second download

    # A download that finishes after contacts were turned off is dropped.
    backend._on_contacts_finished({"contacts": [ANA]}, False)
    assert backend.contacts == []

    backend.setUseContacts(True)
    assert len(pulled) == 2 and backend.contacts == [ANA]


def test_a_muted_call_unmutes_when_it_ends(setup):
    backend, phones, _ = setup
    phones.append(PHONE)
    call = Call(PHONE + "/call1", "123", "Ana", "active")
    unmuted = []
    backend.telephony.state = lambda: (list(phones), [call])
    backend.telephony.muted = lambda phone: True
    backend.telephony.volume = lambda phone: 5
    backend.telephony.set_muted = lambda phone, muted: unmuted.append(muted)
    backend.refresh()
    backend.telephony.state = lambda: (list(phones), [])
    backend.refresh()
    assert unmuted == [False]


def test_answering_shows_until_the_phone_responds(setup, monkeypatch):
    backend, phones, _ = setup
    phones.append(PHONE)
    call = Call(PHONE + "/call1", "123", "", "incoming")
    timers, messages = [], []
    monkeypatch.setattr(app.QTimer, "singleShot", lambda ms, fn: timers.append(fn))
    backend.message.connect(messages.append)
    backend.telephony.state = lambda: (list(phones), [call])
    backend.telephony.answer = lambda c: None
    backend.notifier = SimpleNamespace(incoming_call=lambda caller: 1, close=lambda n: None)
    backend.telephony.muted = lambda phone: False
    backend.telephony.volume = lambda phone: 5
    backend.refresh()
    backend.answer(call.path)
    assert backend.calls[0]["answering"]

    timers[0]()  # the phone never answered
    assert not backend.calls[0]["answering"]
    assert messages == ["The phone didn't respond. Answer on the phone."]

    backend.answer(call.path)
    backend.telephony.state = lambda: (list(phones), [Call(call.path, "123", "", "active")])
    backend.refresh()
    timers[1]()  # answered in time: no message
    assert not backend.calls[0]["answering"] and len(messages) == 1


def test_dialing_sends_only_the_characters_phones_accept(setup):
    backend, phones, _ = setup
    phones.append(PHONE)
    backend.refresh()
    dialed = []
    backend.telephony.dial = lambda phone, number: dialed.append(number)
    backend.dial("+1 (202) 555-0123")
    backend.dial("*#06#")
    backend.dial(" - ")
    assert dialed == ["+12025550123", "*#06#"]


def test_start_at_login_follows_the_desktops_answer(setup, monkeypatch):
    backend, _, _ = setup
    messages = []
    backend.message.connect(messages.append)

    monkeypatch.setattr(app, "request_autostart", lambda enable: enable)
    backend.setAutostart(True)
    assert backend.autostart and messages == []

    monkeypatch.setattr(app, "request_autostart", lambda enable: False)  # the user said no
    backend.setAutostart(False)
    backend.setAutostart(True)
    assert not backend.autostart and len(messages) == 1


@pytest.fixture
def on_calls(setup):
    """Put the backend on calls in the given states; returns what it asked the phone to do."""
    backend, phones, _ = setup
    phones.append(PHONE)

    def start(*states, volume=5, muted=False):
        calls = [Call(f"{PHONE}/call{i}", str(i), "", state) for i, state in enumerate(states)]
        done, said = [], []
        tel = backend.telephony
        tel.state = lambda: (list(phones), calls)
        tel.muted = lambda phone: muted
        tel.volume = lambda phone: volume
        for name in ("answer", "end_and_answer", "hang_up"):
            setattr(tel, name, lambda c, name=name: done.append((name, c.state)))
        for name in ("swap", "merge"):
            setattr(tel, name, lambda phone, name=name: done.append((name,)))
        tel.set_volume = lambda phone, v: done.append(("volume", v))
        tel.set_muted = lambda phone, m: done.append(("mute", m))
        backend.notifier = SimpleNamespace(incoming_call=lambda caller: 1, close=lambda n: None,
                                           feedback=said.append)
        backend.refresh()
        return backend, done, said
    return start


@pytest.mark.parametrize("states, action, expected", [
    (["incoming"], "answer", ("answer", "incoming")),
    (["incoming"], "decline", ("hang_up", "incoming")),
    (["incoming"], "end-and-answer", ("answer", "incoming")),  # nothing to end
    (["active", "waiting"], "answer", ("answer", "waiting")),
    (["active", "waiting"], "end-and-answer", ("end_and_answer", "waiting")),
    (["active", "waiting"], "decline", ("hang_up", "waiting")),
    (["active", "waiting"], "hang-up", ("hang_up", "active")),
    (["held", "active"], "hang-up", ("hang_up", "active")),
    (["held"], "hang-up", ("hang_up", "held")),
    (["incoming"], "hang-up", ("hang_up", "incoming")),
    (["held", "active"], "swap", ("swap",)),
    (["held"], "swap", ("swap",)),
    (["held", "active"], "merge", ("merge",)),
    (["active"], "mute", ("mute", True)),
    (["active"], "volume-up", ("volume", 6)),
    (["active"], "volume-down", ("volume", 4)),
])
def test_actions_pick_the_right_call(on_calls, states, action, expected):
    backend, done, _ = on_calls(*states)
    backend.act(action)
    assert done == [expected]


@pytest.mark.parametrize("states, action, says", [
    ([], "answer", "No call"),
    (["active"], "answer", "No call is ringing"),
    (["active"], "decline", "No call is ringing"),
    (["active"], "swap", "No call is on hold"),
    (["held"], "merge", "Merging needs a call in progress and one on hold"),
])
def test_actions_that_make_no_sense_say_so(on_calls, states, action, says):
    backend, done, said = on_calls(*states)
    backend.command(action)
    assert done == [] and said == [says]


def test_commands_notify_and_window_shortcuts_do_not(on_calls):
    backend, _, said = on_calls("active")
    backend.act("mute")
    assert said == []
    backend.command("mute")
    assert said == ["Microphone muted"]


def test_volume_stops_at_the_top_and_can_be_missing(on_calls):
    backend, done, _ = on_calls("active", volume=15)
    backend.act("volume-up")
    assert done == []

    error = DBusErrorResponse.__new__(DBusErrorResponse)

    def unavailable(phone):
        raise error
    backend.telephony.volume = unavailable
    backend.refresh()
    assert backend.volume == -1


def test_the_window_can_stay_back_when_the_phone_rings(setup, on_calls):
    backend, _, _ = setup
    assert backend.showForCalls
    backend.setShowForCalls(False)
    assert not backend.showForCalls
    ringing, _, _ = on_calls("incoming")
    shown = []
    ringing.showWindow.connect(lambda: shown.append(True))
    ringing._notifications.clear()
    ringing.refresh()
    assert shown == []
    ringing.onNotificationAction(1, "answer")  # answering there still brings it up
    assert shown == [True]


def test_a_command_the_phone_never_answers_says_so_later(on_calls, monkeypatch):
    backend, _, said = on_calls("incoming")
    timers = []
    monkeypatch.setattr(app.QTimer, "singleShot", lambda ms, callback: timers.append(callback))
    backend.act("answer")
    timers.pop()()
    assert said == []  # the window shows it
    backend.command("answer")
    timers.pop()()
    assert said == ["The phone didn't respond. Answer on the phone."]
