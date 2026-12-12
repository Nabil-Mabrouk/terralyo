"""Deterministic procedural ambience loops (16-bit mono PCM WAV), pure Python.

No sample library, no external tool: the sound is synthesised from the seed,
so its licence is the project's own and the bytes are reproducible. Loops are
built so that the end joins the start (periodic envelopes, crossfaded tail).
"""

import io
import math
import random
import struct
import wave

GENERATOR_ID = "terralyo.ambience"
GENERATOR_VERSION = "1.0.0"
RATE = 22050
SECONDS = 4.0

KINDS = {
    "fountain": "Fontaine",
    "bell": "Cloche",
    "waves": "Vagues",
}


def _fountain(rng: random.Random, n: int) -> list[float]:
    out, low, high_prev, prev = [], 0.0, 0.0, 0.0
    for i in range(n):
        white = rng.uniform(-1.0, 1.0)
        low += 0.35 * (white - low)            # soften the hiss
        high = 0.92 * (high_prev + low - prev)  # remove rumble
        high_prev, prev = high, low
        flutter = 0.75 + 0.25 * math.sin(2 * math.pi * 3.0 * i / RATE + rng.random() * 0.02)
        out.append(high * flutter * 1.6)
    return out


def _bell(rng: random.Random, n: int) -> list[float]:
    base = rng.uniform(420.0, 520.0)
    partials = [(1.0, 1.0), (2.76, 0.5), (5.4, 0.25), (8.93, 0.12)]
    out = []
    for i in range(n):
        t = i / RATE
        value = sum(a * math.sin(2 * math.pi * base * r * t) * math.exp(-t * (1.2 + r * 0.6))
                    for r, a in partials)
        out.append(value * 0.45)
    return out


def _waves(rng: random.Random, n: int) -> list[float]:
    out, low = [], 0.0
    for i in range(n):
        low += 0.04 * (rng.uniform(-1.0, 1.0) - low)
        swell = 0.25 + 0.75 * (0.5 - 0.5 * math.cos(2 * math.pi * i / n))  # one swell per loop
        out.append(low * swell * 6.0)
    return out


SYNTHS = {"fountain": _fountain, "bell": _bell, "waves": _waves}


def synthesise(kind: str, seed: int) -> bytes:
    if kind not in SYNTHS:
        raise ValueError(f"unknown ambience {kind}")
    rng = random.Random(f"{GENERATOR_ID}:{kind}:{seed}")
    n = int(RATE * SECONDS)
    samples = SYNTHS[kind](rng, n)
    fade = int(RATE * 0.05)
    for i in range(fade):  # loop seam: fade in and out
        gain = i / fade
        samples[i] *= gain
        samples[n - 1 - i] *= gain
    peak = max(1e-9, max(abs(s) for s in samples))
    scale = 0.8 * 32767 / peak
    frames = struct.pack(f"<{n}h", *(int(max(-32767, min(32767, s * scale))) for s in samples))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(RATE)
        handle.writeframes(frames)
    return buffer.getvalue()


def validate_wav(data: bytes) -> None:
    with wave.open(io.BytesIO(data), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != 2 or handle.getnframes() == 0:
            raise ValueError("unexpected WAV format")
