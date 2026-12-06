import json

import pytest

from handset import audio

PHONE = "AA:BB:CC:DD:EE:FF"
SPEAKERS = {"index": 65, "name": "alsa_output.speakers", "description": "Speakers"}
HEADSET = {"index": 70, "name": "alsa_output.headset", "description": "Headset"}
MIC = {"index": 64, "name": "alsa_input.mic", "description": "Webcam mic", "monitor_source": ""}
MONITOR = {"index": 66, "name": "alsa_output.speakers.monitor",
           "description": "Monitor of Speakers", "monitor_source": "alsa_output.speakers"}


def stream(index, device_field, device, **props):
    return {"index": index, device_field: device, "properties": props}


@pytest.fixture
def pulse(monkeypatch):
    """A fake pactl. Returns (state, commands): edit state's lists, read the moves."""
    state = {"sinks": [SPEAKERS, HEADSET], "sources": [MIC, MONITOR],
             "sink-inputs": [], "source-outputs": [],
             "default-sink": "alsa_output.speakers", "default-source": "alsa_input.mic"}
    commands = []

    def pactl(*args):
        if args[:3] == ("-f", "json", "list"):
            return json.dumps(state[args[3]])
        if args[0].startswith("get-default-"):
            return state["default-" + args[0].removeprefix("get-default-")] + "\n"
        commands.append(args)
        return ""

    monkeypatch.setattr(audio, "pactl", pactl)
    return state, commands


def test_lists_devices_without_monitors(pulse):
    assert audio.outputs() == [audio.Device("alsa_output.speakers", "Speakers"),
                               audio.Device("alsa_output.headset", "Headset")]
    assert audio.inputs() == [audio.Device("alsa_input.mic", "Webcam mic")]


def test_recognises_the_phones_call_streams():
    assert audio.is_call_stream(stream(1, "sink", 1, **{"api.bluez5.address": PHONE}), PHONE)
    by_name = stream(1, "sink", 1, **{"node.name": "bluez_input.AA_BB_CC_DD_EE_FF.0"})
    assert audio.is_call_stream(by_name, PHONE)
    assert not audio.is_call_stream(stream(1, "sink", 1, **{"node.name": "firefox"}), PHONE)
    other_phone = stream(1, "sink", 1, **{"api.bluez5.address": "11:22:33:44:55:66"})
    assert not audio.is_call_stream(other_phone, PHONE)


def test_moves_call_audio_to_the_chosen_devices(pulse):
    state, commands = pulse
    state["sink-inputs"] = [stream(10, "sink", 65, **{"api.bluez5.address": PHONE}),
                            stream(11, "sink", 65, **{"node.name": "firefox"})]
    state["source-outputs"] = [stream(12, "source", 64, **{"api.bluez5.address": PHONE})]
    assert audio.route(PHONE, "alsa_output.headset", "") == 1
    assert commands == [("move-sink-input", "10", "alsa_output.headset")]


def test_leaves_streams_already_in_place(pulse):
    state, commands = pulse
    state["sink-inputs"] = [stream(10, "sink", 70, **{"api.bluez5.address": PHONE})]
    assert audio.route(PHONE, "alsa_output.headset", "") == 0
    assert commands == []


def test_unplugged_choice_falls_back_to_the_default(pulse):
    state, commands = pulse
    state["sink-inputs"] = [stream(10, "sink", 70, **{"api.bluez5.address": PHONE})]
    audio.route(PHONE, "alsa_output.gone", "")
    assert commands == [("move-sink-input", "10", "alsa_output.speakers")]


def test_nothing_to_do_before_the_call_audio_opens(pulse):
    _, commands = pulse
    assert audio.route(PHONE, "alsa_output.headset", "alsa_input.mic") == 0
    assert commands == []


def test_reads_the_call_codec(pulse):
    state, _ = pulse
    assert audio.codec(PHONE) == ""
    state["sink-inputs"] = [stream(10, "sink", 65, **{"api.bluez5.address": PHONE,
                                                       "api.bluez5.codec": "lc3_swb"})]
    assert audio.codec(PHONE) == "Super-wideband (LC3-SWB)"
