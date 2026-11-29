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
        proc = FakeProc(args, [1, 2, 3] if "bluez_input" in " ".join(args) else [10, 20])
        procs.append(proc)
        return proc

    rec = Recorder(tmp_path / "rec", popen=popen, which=lambda name: "/usr/bin/" + name,
                   now=lambda: datetime(2026, 11, 29, 12, 30, 5))
    rec.procs = procs
    return rec


def test_node_names_follow_the_phone_address():
    assert recording.node_names(MAC.lower()) == ("bluez_input.F4_A3_10_72_6D_75.0",
                                                 "bluez_output.F4_A3_10_72_6D_75.1")


def test_recording_both_sides_gives_one_stereo_file(recorder):
    recorder.start(MAC, "Ana Silva")
    assert recorder.active
    voice_in, voice_out = recorder.procs
    assert "--target" in voice_in.args and "bluez_input.F4_A3_10_72_6D_75.0" in voice_in.args
    assert "stream.capture.sink=true" in voice_out.args  # the sink is read through its monitor
    path = recorder.stop()
    assert path.name == "2026-11-29_12-30-05_Ana-Silva.wav"
    assert not recorder.active
    with wave.open(str(path)) as w:
        assert w.getnchannels() == 2
        samples = array.array("h", w.readframes(w.getnframes()))
    assert list(samples) == [1, 10, 2, 20, 3, 0]  # remote left, local right, padded with silence
    assert [p.name for p in path.parent.iterdir()] == [path.name]  # parts are cleaned up
    assert voice_in.signals == [signal.SIGINT]


def test_parecord_is_used_when_there_is_no_pw_record(recorder):
    recorder._which = lambda name: "/usr/bin/parecord" if name == "parecord" else None
    recorder.start(MAC, "Ana")
    assert "--device=bluez_output.F4_A3_10_72_6D_75.1.monitor" in recorder.procs[1].args


def test_no_recorder_installed_is_a_short_error(recorder):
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


def test_a_broken_part_becomes_silence(tmp_path):
    good, out = tmp_path / "good.wav", tmp_path / "out.wav"
    write_wav(good, [5, 6])
    (tmp_path / "bad.wav").write_bytes(b"not a wav")
    recording.join(good, tmp_path / "bad.wav", out)
    with wave.open(str(out)) as w:
        assert list(array.array("h", w.readframes(2))) == [5, 0, 6, 0]
    with pytest.raises(RecordingError):
        recording.join(tmp_path / "bad.wav", tmp_path / "missing.wav", out)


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


def test_the_quieter_side_is_raised_a_little_above_the_louder(tmp_path):
    loud, quiet, out = tmp_path / "loud.wav", tmp_path / "quiet.wav", tmp_path / "out.wav"
    write_wav(loud, [8000, -8000] * 400)
    write_wav(quiet, [1000, -1000] * 400)  # 18 dB down
    recording.join(loud, quiet, out)
    with wave.open(str(out)) as w:
        samples = array.array("h", w.readframes(w.getnframes()))
    assert samples[0] == 8000  # the remote side is left alone
    assert 11100 <= samples[1] <= 11200  # yours lands +3 dB above it (8000 * 1.4)


def test_a_louder_local_side_is_not_touched_and_the_remote_side_matches_it(tmp_path):
    remote, local, out = tmp_path / "r.wav", tmp_path / "l.wav", tmp_path / "out.wav"
    write_wav(remote, [2000, -2000] * 400)
    write_wav(local, [8000, -8000] * 400)
    recording.join(remote, local, out)
    with wave.open(str(out)) as w:
        samples = array.array("h", w.readframes(w.getnframes()))
    assert samples[1] == 8000 and 7900 <= samples[0] <= 8000


def test_gain_is_capped_and_never_clips():
    loud = array.array("h", [20000, -20000] * 400)
    out = recording.match(array.array("h", [100, -100] * 400), loud)
    assert max(out) == int(100 * recording.MAX_GAIN)  # 16x  # the cap, not the match, decides here
    peaky = recording.match(array.array("h", [3000] + [300, -300] * 400), loud)
    assert max(peaky) <= 32000


def test_silence_is_not_amplified():
    silent = array.array("h", [3, -2] * 400)
    assert recording.match(silent, array.array("h", [9000, -9000] * 400)) is silent
