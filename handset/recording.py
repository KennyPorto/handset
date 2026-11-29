"""Recording calls to .wav files.

Handset doesn't touch call audio itself: PipeWire exposes it as two Bluetooth nodes, one
carrying the other person's voice (a source) and one carrying what this PC sends to the phone
(a sink). A small command line recorder (``pw-record``, or ``parecord`` as a fallback) is run
for each of them, and the two mono files are joined into one stereo file when the call ends:
the other person on the left, you on the right.

No Qt here, so it's easy to test. Nothing in this module may break a call: callers catch
``RecordingError`` and carry on.
"""
import array
import re
import shutil
import signal
import subprocess
import sys
import wave
from datetime import datetime
from pathlib import Path

RATE = 16000  # wideband hands-free audio; narrowband calls are resampled up by PipeWire
MAX_GAIN = 16.0  # +24 dB: enough to lift a quiet side, not enough to turn hiss into speech
LOCAL_BOOST = 1.4  # +3 dB: your side is measured quieter than it sounds, so aim a bit above
GATE = 100  # samples quieter than this (out of 32767) are pauses, not speech
STOP_TIMEOUT = 5  # seconds to let a recorder finish writing its file


class RecordingError(Exception):
    """Recording couldn't start. The message is short enough to show to the person."""


def node_names(address):
    """PipeWire's node names for a phone's call audio: (voice from phone, voice to phone)."""
    mac = address.upper().replace(":", "_")
    return f"bluez_input.{mac}.0", f"bluez_output.{mac}.1"


def slug(text):
    """A file name fragment: letters, digits and dashes, with accents and spaces folded."""
    text = re.sub(r"[^\w-]+", "-", text, flags=re.UNICODE).strip("-")
    return text[:40] or "call"


def command(tool, node, is_sink, path):
    """The argument list that records one node to a mono 16 bit .wav file."""
    if tool.endswith("pw-record"):
        args = [tool, "--target", node, "--rate", str(RATE), "--channels", "1", "--format", "s16"]
        if is_sink:  # a sink has no output to read: listen to what is sent into it
            args += ["-P", "stream.capture.sink=true"]
        return args + [str(path)]
    device = node + (".monitor" if is_sink else "")
    return [tool, f"--device={device}", f"--rate={RATE}", "--channels=1", "--format=s16le",
            "--file-format=wav", str(path)]


def find_tool(which=shutil.which):
    for name in ("pw-record", "parecord"):
        if found := which(name):
            return found
    raise RecordingError("Recording needs pw-record or parecord, and neither was found")


def loudness(samples):
    """RMS of the speech in a mono 16 bit track, ignoring pauses. 0 when there is none."""
    voiced = [x for x in samples[::8] if abs(x) >= GATE]
    return (sum(x * x for x in voiced) / len(voiced)) ** 0.5 if voiced else 0


def match(quiet, loud, boost=1.0):
    """Raise the quieter track to the loudness of the other, times boost. Never turns anything down,
    and never clips: the gain stops where the peak would reach the top."""
    reference, level = loudness(loud) * boost, loudness(quiet)
    if not level or level >= reference:
        return quiet
    peak = max(max(quiet), -min(quiet))
    gain = min(reference / level, MAX_GAIN, 32000 / peak)
    if gain <= 1.05:
        return quiet
    return array.array("h", [int(x * gain) for x in quiet])


def join(remote, local, out):
    """Write two mono 16 bit files as one stereo file. A missing or broken side is silence."""
    sides = []
    for path in (remote, local):
        samples = array.array("h")
        try:
            with wave.open(str(path), "rb") as w:
                if w.getsampwidth() == 2 and w.getnchannels() == 1:
                    samples.frombytes(w.readframes(w.getnframes()))
        except (OSError, EOFError, wave.Error):
            pass
        sides.append(samples)
    # What the phone sends to this PC is usually much louder than what the PC sends back.
    if loudness(sides[0]) >= loudness(sides[1]):
        sides[1] = match(sides[1], sides[0], LOCAL_BOOST)
    else:
        sides[0] = match(sides[0], sides[1])
    length = max(len(s) for s in sides)
    if not length:
        raise RecordingError("Nothing was recorded")
    stereo = array.array("h", bytes(4 * length))
    for channel, samples in enumerate(sides):
        stereo[channel::2] = samples + array.array("h", bytes(2 * (length - len(samples))))
    if sys.byteorder == "big":
        stereo.byteswap()
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(stereo.tobytes())


class Recorder:
    """Records one call at a time."""

    def __init__(self, folder, popen=subprocess.Popen, which=shutil.which, now=datetime.now):
        self.folder = Path(folder)
        self._popen, self._which, self._now = popen, which, now
        self._procs = []
        self._parts = []
        self.target = None  # the finished file, once stop() has joined the parts

    @property
    def active(self):
        return bool(self._procs)

    def start(self, address, caller):
        if self.active:
            return
        tool = find_tool(self._which)
        try:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            stamp = self._now().strftime("%Y-%m-%d_%H-%M-%S")
            self.target = self.folder / f"{stamp}_{slug(caller)}.wav"
            parts = [self.folder / f".{stamp}-{side}.part.wav" for side in ("remote", "local")]
            voice_in, voice_out = node_names(address)
            procs = []
            try:
                for node, is_sink, part in ((voice_in, False, parts[0]),
                                            (voice_out, True, parts[1])):
                    procs.append(self._popen(command(tool, node, is_sink, part),
                                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL))
            except BaseException:
                self._finish(procs)
                raise
        except OSError as e:
            raise RecordingError("Couldn't start recording") from e
        self._procs, self._parts = procs, parts

    @staticmethod
    def _finish(procs):
        for proc in procs:  # SIGINT lets the recorder write the .wav header properly
            try:
                proc.send_signal(signal.SIGINT)
            except OSError:
                pass
        for proc in procs:
            try:
                proc.wait(STOP_TIMEOUT)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def detach(self):
        """Take the recording in progress out of the recorder, so a new one can start while
        this one is finished. Returns a function that stops it and writes the finished file
        (its path, or None); it can take a while on a long call: run it off the UI thread."""
        procs, parts, target = self._procs, self._parts, self.target
        self._procs, self._parts = [], []

        def finish():
            if not procs:
                return None
            self._finish(procs)
            try:
                join(parts[0], parts[1], target)
            except (RecordingError, OSError):
                return None
            finally:
                for part in parts:
                    part.unlink(missing_ok=True)
            return target

        return finish

    def stop(self):
        return self.detach()()


def listing(folder):
    """Finished recordings, newest first, as dicts ready for QML."""
    items = []
    for path in sorted(Path(folder).glob("*.wav"), reverse=True):
        try:
            with wave.open(str(path), "rb") as w:
                seconds = w.getnframes() // w.getframerate()
            when = datetime.strptime(path.name[:19], "%Y-%m-%d_%H-%M-%S")
        except (OSError, EOFError, ValueError, ZeroDivisionError, wave.Error):
            continue  # not one of ours, or still being written
        items.append({"path": str(path), "caller": path.stem[20:].replace("-", " "),
                      "when": when.strftime("%Y-%m-%d %H:%M"), "seconds": seconds})
    return items
