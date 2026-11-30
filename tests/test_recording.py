import array
import signal
import wave
from datetime import datetime

import pytest

from handset import recording
from handset.recording import Recorder, RecordingError

MAC = "F4:A3:10:72:6D:75"


def write_wav(path, samples, channels=1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(recording.RATE)
        w.writeframes(array.array("h", samples).tobytes())


def read_wav(path):
    with wave.open(str(path)) as w:
        return w.getnchannels(), list(array.array("h", w.readframes(w.getnframes())))


def node(name, media_class, address=MAC, profile="headset-head-unit", serial=1):
    props = {"node.name": name, "media.class": media_class, "api.bluez5.address": address,
             "api.bluez5.profile": profile}
    return {"id": serial, "type": "PipeWire:Interface:Node", "info": {"props": props}}


# What pw-dump shows with an iPhone: the names end in .0 and .1.
IPHONE = [
    node("alsa_output.pci-0000_00_1f.3.analog-stereo", "Audio/Sink", address="", profile=""),
    {"id": 3, "type": "PipeWire:Interface:Device", "info": {"props": {"api.bluez5.address": MAC}}},
    node("bluez_input.F4_A3_10_72_6D_75.0", "Audio/Source"),
    node("bluez_output.F4_A3_10_72_6D_75.1", "Audio/Sink"),
]
# Another phone and PipeWire version: other suffixes, and an unrelated phone's nodes.
OTHER = [
    node("bluez_input.AA_BB_CC_DD_EE_FF.2", "Audio/Source", address="AA:BB:CC:DD:EE:FF"),
    node("bluez_output.AA_BB_CC_DD_EE_FF.2", "Audio/Sink", address="AA:BB:CC:DD:EE:FF"),
    node("bluez_input.F4_A3_10_72_6D_75.3", "Audio/Source", address=MAC.lower()),
    node("bluez_output.F4_A3_10_72_6D_75.4", "Audio/Sink"),
]


def test_nodes_are_found_by_the_phones_address_and_direction():
    assert recording.find_nodes(IPHONE, MAC) == ("bluez_input.F4_A3_10_72_6D_75.0",
                                                 "bluez_output.F4_A3_10_72_6D_75.1")
    assert recording.find_nodes(OTHER, MAC) == ("bluez_input.F4_A3_10_72_6D_75.3",
                                                "bluez_output.F4_A3_10_72_6D_75.4")
    assert recording.find_nodes(OTHER, "aa:bb:cc:dd:ee:ff")[0] == "bluez_input.AA_BB_CC_DD_EE_FF.2"


def test_a_call_node_wins_over_a_media_node_of_the_same_phone():
    media = node("bluez_output.F4_A3_10_72_6D_75.9", "Audio/Sink", profile="a2dp-sink")
    nodes = [media] + IPHONE
    assert recording.find_nodes(nodes, MAC)[1] == "bluez_output.F4_A3_10_72_6D_75.1"


def test_a_missing_node_is_a_short_error():
    for objects in ([], IPHONE[:3], IPHONE[:2] + IPHONE[3:], OTHER[:2]):
        with pytest.raises(RecordingError, match="Couldn't start recording"):
            recording.find_nodes(objects, MAC)


class FakeProc:
    """Stands in for pw-record: writes a short file when told to stop, as the real one does."""
    def __init__(self, args, samples):
        self.args, self.samples, self.signals, self.killed = args, samples, [], False

    def send_signal(self, sig):
        self.signals.append(sig)
        write_wav(self.args[-1], self.samples)

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True


@pytest.fixture
def recorder(tmp_path):
    procs = []

    def popen(args, **kwargs):
        # The remote side records 1, 2, 3 and the local side 10, 20.
        proc = FakeProc(args, [1, 2, 3] if "input" in " ".join(args) else [10, 20])
        procs.append(proc)
        return proc

    rec = Recorder(tmp_path / "rec", popen=popen, which=lambda name: "/usr/bin/" + name,
                   now=lambda: datetime(2026, 11, 29, 12, 30, 5), dump=lambda: IPHONE)
    rec.procs = procs
    return rec


def test_recording_both_sides_gives_one_stereo_file(recorder):
    recorder.start(MAC, "Ana Silva")
    assert recorder.active
    voice_in, voice_out = recorder.procs
    assert voice_in.args[:3] == ["/usr/bin/pw-record", "--target",
                                 "bluez_input.F4_A3_10_72_6D_75.0"]
    assert "stream.capture.sink=true" in voice_out.args  # the sink is read through its monitor
    assert "bluez_output.F4_A3_10_72_6D_75.1" in voice_out.args
    path = recorder.stop()
    assert path.name == "2026-11-29_12-30-05_Ana-Silva.wav"
    assert not recorder.active
    # remote left, local right, padded with silence, nothing else changed
    assert read_wav(path) == (2, [1, 10, 2, 20, 3, 0])
    assert [p.name for p in path.parent.iterdir()] == [path.name]  # parts are cleaned up
    assert voice_in.signals == [signal.SIGINT]


def test_recording_never_falls_back_to_another_node(recorder):
    recorder.start(MAC, "Ana Silva")
    for proc in recorder.procs:
        assert "node.dont-fallback=true" in proc.args
        assert "node.dont-reconnect=true" in proc.args
    recorder.stop()


def test_recording_uses_the_nodes_of_the_phone_that_is_on_the_call(recorder):
    recorder._dump = lambda: OTHER
    recorder.start("AA:BB:CC:DD:EE:FF", "Ana")
    assert "bluez_input.AA_BB_CC_DD_EE_FF.2" in recorder.procs[0].args


def test_no_matching_node_records_nothing(recorder):
    recorder._dump = lambda: OTHER
    with pytest.raises(RecordingError, match="Couldn't start recording"):
        recorder.start("11:22:33:44:55:66", "Ana")
    assert not recorder.active and recorder.procs == []


def test_no_pw_record_is_a_short_error(recorder):
    recorder._which = lambda name: None
    with pytest.raises(RecordingError, match="pw-record"):
        recorder.start(MAC, "Ana")
    assert not recorder.active


def test_a_recorder_that_cant_run_leaves_nothing_active(recorder):
    def broken(args, **kwargs):
        raise FileNotFoundError(args[0])

    recorder._popen = broken
    with pytest.raises(RecordingError):
        recorder.start(MAC, "Ana")
    assert not recorder.active


def test_the_audio_is_joined_unchanged_in_chunks(tmp_path, monkeypatch):
    monkeypatch.setattr(recording, "CHUNK", 4)  # several chunks, the last one short
    remote, local, out = tmp_path / "r.wav", tmp_path / "l.wav", tmp_path / "out.wav"
    left = [100 * n for n in range(1, 11)]
    right = [-n for n in range(1, 8)]  # shorter: padded with silence at the end
    write_wav(remote, left)
    write_wav(local, right)
    recording.join(remote, local, out)
    expected = []
    for n in range(10):
        expected += [left[n], right[n] if n < 7 else 0]
    assert read_wav(out) == (2, expected)


def test_a_broken_part_becomes_silence(tmp_path):
    good, out = tmp_path / "good.wav", tmp_path / "out.wav"
    write_wav(good, [5, 6])
    (tmp_path / "bad.wav").write_bytes(b"not a wav")
    recording.join(good, tmp_path / "bad.wav", out)
    assert read_wav(out) == (2, [5, 0, 6, 0])
    nothing = tmp_path / "nothing.wav"
    with pytest.raises(RecordingError):
        recording.join(tmp_path / "bad.wav", tmp_path / "missing.wav", nothing)
    assert not nothing.exists()


def test_a_new_recording_can_start_while_the_last_one_is_finishing(recorder):
    recorder.start(MAC, "Ana")
    finish = recorder.detach()
    assert not recorder.active
    recorder._now = lambda: datetime(2026, 11, 29, 12, 40, 0)
    recorder.start(MAC, "Bruno")
    assert finish().name.endswith("_Ana.wav")
    assert recorder.active


def test_listing_shows_finished_recordings_newest_first(recorder):
    recorder.start(MAC, "Ana Silva")
    recorder.stop()
    write_wav(recorder.folder / "something-else.wav", [0])
    (recorder.folder / "2026-11-29_13-00-00_Broken.wav").write_bytes(b"x")
    found = recording.listing(recorder.folder)
    shown = [(r["caller"], r["when"], r["seconds"]) for r in found]
    assert shown == [("Ana Silva", "2026-11-29 12:30", 0)]
