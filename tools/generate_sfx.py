"""Generate lightweight offline WAV sound effects using only Python stdlib."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Callable

BASE_DIR = Path(__file__).resolve().parent.parent
SFX_DIR = BASE_DIR / "assets" / "sfx"

SAMPLE_RATE = 22050


def _write_wav(path: Path, duration: float, sample_fn: Callable[[float], float]) -> None:
    num_samples = int(SAMPLE_RATE * duration)
    frames = bytearray()
    for i in range(num_samples):
        t = i / SAMPLE_RATE
        val = max(-1.0, min(1.0, sample_fn(t)))
        frames.extend(struct.pack("<h", int(val * 32767)))

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(frames))


def _env(t: float, duration: float, attack: float = 0.01) -> float:
    if t < attack:
        return t / max(attack, 1e-6)
    rem = max(0.0, duration - t)
    return min(1.0, rem / max(duration - attack, 1e-6))


def generate_all() -> None:
    SFX_DIR.mkdir(parents=True, exist_ok=True)

    # Superhero landing: soft low thump + tiny heroic fifth chime
    def landing(t: float) -> float:
        thump = math.sin(math.tau * (140 - 90 * min(t / 0.12, 1.0)) * t) * math.exp(-t * 24) * 0.45
        chime = 0.0
        if t > 0.06:
            ct = t - 0.06
            chime = (
                (math.sin(math.tau * 523.25 * ct) + 0.5 * math.sin(math.tau * 783.99 * ct))
                * math.exp(-ct * 14)
                * 0.22
            )
        return thump + chime

    # Cute hop: gentle upward pitch glide
    def hop(t: float) -> float:
        freq = 320 + 460 * (t / 0.16)
        return math.sin(math.tau * freq * t) * _env(t, 0.16, 0.01) * 0.28

    # Happy chibi chirp: playful two-note upward pip
    def chirp(t: float) -> float:
        if t < 0.09:
            return math.sin(math.tau * 660 * t) * _env(t, 0.09, 0.008) * 0.26
        ct = t - 0.09
        return math.sin(math.tau * 880 * ct) * _env(ct, 0.13, 0.008) * 0.28

    # Batarang toss: soft oscillating whir-whoosh
    def batarang(t: float) -> float:
        mod = 0.5 + 0.5 * math.sin(math.tau * 14 * t)
        carrier = math.sin(math.tau * (420 + 180 * math.sin(math.tau * 3 * t)) * t)
        return carrier * mod * _env(t, 0.34, 0.03) * 0.24

    # Sleepy yawn: soft descending lullaby sigh
    def yawn(t: float) -> float:
        freq = 440 * (0.55 ** (t / 0.32))
        return math.sin(math.tau * freq * t) * _env(t, 0.32, 0.04) * 0.20

    _write_wav(SFX_DIR / "landing.wav", 0.28, landing)
    _write_wav(SFX_DIR / "hop.wav", 0.16, hop)
    _write_wav(SFX_DIR / "chirp.wav", 0.22, chirp)
    _write_wav(SFX_DIR / "batarang.wav", 0.34, batarang)
    _write_wav(SFX_DIR / "yawn.wav", 0.32, yawn)
    print(f"Generated offline WAV sound effects in {SFX_DIR}")


if __name__ == "__main__":
    generate_all()
