"""Recording calls to .wav files.

Handset doesn't touch call audio itself: PipeWire exposes it as two Bluetooth nodes for each
phone, one carrying the other person's voice (a source) and one carrying what this PC sends to
the phone (a sink). ``pw-dump`` lists the nodes, they are picked by the phone's Bluetooth
address and their media class, and ``pw-record`` is run on each. When the call ends the two
mono files are joined, unchanged, into one stereo file: the other person on the left, you on
the right.

No Qt here, so it's easy to test. Nothing in this module may break a call: callers catch
``RecordingError`` and carry on.
"""
import array
import json
import re
import shutil
import signal
import subprocess
import sys
import wave
from datetime import datetime
from pathlib import Path

RATE = 16000  # wideband hands-free audio; narrowband calls are resampled up by PipeWire
CHUNK = RATE  # frames joined at a time (one second), so memory stays flat on long calls
STOP_TIMEOUT = 5  # seconds to let a recorder finish writing its file
DUMP_TIMEOUT = 5

NODE = "PipeWire:Interface:Node"
SOURCE, SINK = "Audio/Source", "Audio/Sink"


class RecordingError(Exception):
    """Recording couldn't start. The message is short enough to show to the person."""


def run_dump(which=shutil.which):
    """The PipeWire graph as a list of objects, from ``pw-dump``."""
    tool = which("pw-dump")
    if not tool:
        raise RecordingError("Couldn't start recording")
    try:
        out = subprocess.run([tool], capture_output=True, timeout=DUMP_TIMEOUT, check=True).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise RecordingError("Couldn't start recording") from e


def find_nodes(objects, address):
    """The node names for a phone's call audio: (voice from the phone, voice to the phone).

    The names end in a number that depends on the phone and PipeWire's version, so nodes are
    matched on the phone's Bluetooth address, and told apart by whether they are a source
    (what the phone sends us) or a sink (what we send it). Raises RecordingError when
    either is missing."""
    wanted = address.upper()
    found = {SOURCE: [], SINK: []}
    for obj in objects:
        props = (obj.get("info") or {}).get("props") or {}
        if (obj.get("type") != NODE or str(props.get("api.bluez5.address", "")).upper() != wanted
                or props.get("media.class") not in found or not props.get("node.name")):
            continue
        # With media audio connected too there can be more than one: calls come first.
        profile = str(props.get("api.bluez5.profile", "")).lower()
        calls = any(word in profile for word in ("headset", "hfp", "hsp"))
        found[props["media.class"]].append((not calls, props["node.name"]))
    if not found[SOURCE] or not found[SINK]:
        raise RecordingError("Couldn't start recording")
    return min(found[SOURCE])[1], min(found[SINK])[1]


def slug(text):
    """A file name fragment: letters, digits and dashes, with accents and spaces folded."""
    text = re.sub(r"[^\w-]+", "-", text, flags=re.UNICODE).strip("-")
    return text[:40] or "call"


def command(tool, node, is_sink, path):
    """The argument list that records one node to a mono 16 bit .wav file."""
    args = [tool, "--target", node, "--rate", str(RATE), "--channels", "1", "--format", "s16",
            # Never fall back or reconnect: if the node is gone the recording stops, instead
            # of quietly switching to the default mic or the desktop's playback.
            "-P", "node.dont-fallback=true", "-P", "node.dont-reconnect=true"]
    if is_sink:  # a sink has no output to read: listen to what is sent into it
        args += ["-P", "stream.capture.sink=true"]
    return args + [str(path)]


def open_mono(path):
    """A reader for a mono 16 bit file, or None when it's missing or broken (silence)."""
    try:
        reader = wave.open(str(path), "rb")
    except (OSError, EOFError, wave.Error):
        return None
    if reader.getsampwidth() != 2 or reader.getnchannels() != 1:
        reader.close()
        return None
    return reader


def read_chunk(reader):
    samples = array.array("h")
    if reader:
        try:
            samples.frombytes(reader.readframes(CHUNK))
        except (EOFError, wave.Error):
            pass
    if sys.byteorder == "big":
        samples.byteswap()
    return samples


def join(remote, local, out):
    """Write two mono 16 bit files as one stereo file, one chunk at a time. Nothing is
    changed in the audio. A missing or broken side is silence, and a shorter side is padded
    with silence."""
    readers = [open_mono(remote), open_mono(local)]
    try:
        length = max((r.getnframes() for r in readers if r), default=0)
        if not length:
            raise RecordingError("Nothing was recorded")
        with wave.open(str(out), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            for _ in range(0, length, CHUNK):
                sides = [read_chunk(r) for r in readers]
                frames = max(len(s) for s in sides)
                if not frames:
                    break
                stereo = array.array("h", bytes(4 * frames))
                for channel, samples in enumerate(sides):
                    stereo[channel:2 * len(samples):2] = samples
                if sys.byteorder == "big":
                    stereo.byteswap()
                w.writeframes(stereo.tobytes())
    except BaseException:
        Path(out).unlink(missing_ok=True)
        raise
    finally:
        for reader in readers:
            if reader:
                reader.close()


class Recorder:
    """Records one call at a time."""

    def __init__(self, folder, popen=subprocess.Popen, which=shutil.which, now=datetime.now,
                 dump=None):
        self.folder = Path(folder)
        self._popen, self._which, self._now = popen, which, now
        self._dump = dump or (lambda: run_dump(which))
        self._procs = []
        self._parts = []
        self.target = None  # the finished file, once the parts are joined

    @property
    def active(self):
        return bool(self._procs)

    def start(self, address, caller):
        if self.active:
            return
        tool = self._which("pw-record")
        if not tool:
            raise RecordingError("Recording needs pw-record, and it wasn't found")
        voice_in, voice_out = find_nodes(self._dump(), address)
        try:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
            stamp = self._now().strftime("%Y-%m-%d_%H-%M-%S")
            self.target = self.folder / f"{stamp}_{slug(caller)}.wav"
            parts = [self.folder / f".{stamp}-{side}.part.wav" for side in ("remote", "local")]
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
