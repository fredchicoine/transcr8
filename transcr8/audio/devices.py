"""Liste des cartes de son (Core Audio via PortAudio)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Device:
    index: int
    name: str
    inputs: int
    outputs: int
    default_sr: float


def _sd():
    try:
        import sounddevice as sd
        return sd
    except Exception:  # PortAudio absent (tests, CI)
        return None


def list_devices() -> list[Device]:
    sd = _sd()
    if sd is None:
        return []
    out = []
    for i, d in enumerate(sd.query_devices()):
        out.append(Device(i, d["name"], d["max_input_channels"], d["max_output_channels"],
                          d["default_samplerate"]))
    return out


def input_devices() -> list[Device]:
    return [d for d in list_devices() if d.inputs > 0]


def output_devices() -> list[Device]:
    return [d for d in list_devices() if d.outputs > 0]


def find(name: str, want_input: bool = True) -> Device | None:
    devs = input_devices() if want_input else output_devices()
    for d in devs:
        if d.name == name:
            return d
    return devs[0] if devs else None
