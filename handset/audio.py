"""Choosing which speaker and microphone carry calls.

During a call PipeWire plays the phone's side as a stream and records your side as another,
both linked to the system default devices. Moving them is the same as moving any app's
sound in the sound settings. This goes through ``pactl`` (PipeWire's PulseAudio server)
rather than PipeWire's own metadata, because WirePlumber gives Flatpak apps read-only access
to the PipeWire graph, while the PulseAudio socket lets them move streams.
"""
import json
import subprocess
from dataclasses import dataclass

@dataclass(frozen=True)
class Device:
    name: str
    description: str


def pactl(*args):
    return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5,
                          check=True).stdout


def _list(kind):
    return json.loads(pactl("-f", "json", "list", kind) or "[]")


def _description(item):
    return (item.get("description") or item.get("properties", {}).get("node.description")
            or item["name"])


def outputs():
    """Speakers and headsets calls can play through."""
    return [Device(s["name"], _description(s)) for s in _list("sinks")]


def inputs():
    """Microphones calls can record from. Monitors of outputs aren't microphones."""
    return [Device(s["name"], _description(s)) for s in _list("sources")
            if not s.get("monitor_source")]


def is_call_stream(stream, address):
    """The phone's call audio is the stream PipeWire made for its Bluetooth link."""
    props = stream.get("properties", {})
    if props.get("api.bluez5.address", "").upper() == address.upper():
        return True
    name = props.get("node.name", "").upper()
    return name.startswith("BLUEZ_") and address.replace(":", "_").upper() in name.replace(":", "_")


# The phone picks the call codec from the ones PipeWire offers it; the PC can't choose.
CODECS = {
    "cvsd": "Narrowband (CVSD)",
    "msbc": "Wideband (mSBC)",
    "lc3_swb": "Super-wideband (LC3-SWB)",
}


def codec(address):
    """The air codec of the call in progress, as a label, or "" before the audio opens."""
    for kind in ("sink-inputs", "source-outputs"):
        for stream in _list(kind):
            if is_call_stream(stream, address):
                name = stream.get("properties", {}).get("api.bluez5.codec", "")
                if name:
                    return CODECS.get(name, name.upper())
    return ""


def route(address, output, microphone):
    """Move the phone's call streams to the chosen devices.

    An empty choice, or a device that isn't plugged in, means the system default. Streams
    already on the right device are left alone, so this is cheap to repeat while a call
    lasts. Returns how many streams moved."""
    return (_move(address, "sink", "sink-inputs", output)
            + _move(address, "source", "source-outputs", microphone))


def _move(address, device_kind, stream_kind, chosen):
    streams = [s for s in _list(stream_kind) if is_call_stream(s, address)]
    if not streams:  # no call audio yet: the phone opens it a moment after the call starts
        return 0
    index = {d["name"]: d["index"] for d in _list(device_kind + "s")}
    target = chosen if chosen in index else pactl(f"get-default-{device_kind}").strip()
    moved = 0
    for stream in streams:
        if stream.get(device_kind) != index.get(target):
            pactl(f"move-{stream_kind[:-1]}", str(stream["index"]), target)
            moved += 1
    return moved
