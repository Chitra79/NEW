"""
Musical Accompaniment Generator for JARVIS Singing.

Generates chord-based instrumental backing tracks using additive synthesis.
Supports multiple instrument timbres (piano, strings, cyberpunk, 8-bit)
and simple drum patterns. Fully offline, numpy-only.

Architecture:
  1. Parse a chord progression (key-aware or explicit)
  2. For each chord, generate tones with the selected instrument timbre
  3. Layer a rhythmic percussion track on top
  4. Return the mixed accompaniment as float32 mono
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from core.singing_voice import SAMPLE_RATE, TWO_PI, note_to_freq

# ── Chord & Scale Definitions ───────────────────────────────────────────────

# Semitone intervals for common chord types
CHORD_INTERVALS = {
    "major":   [0, 4, 7],
    "minor":   [0, 3, 7],
    "7":       [0, 4, 7, 10],
    "maj7":    [0, 4, 7, 11],
    "min7":    [0, 3, 7, 10],
    "dim":     [0, 3, 6],
    "aug":     [0, 4, 8],
    "sus4":    [0, 5, 7],
    "sus2":    [0, 2, 7],
}

# Common progressions per key (I-IV-V-I, I-V-vi-IV, etc.)
KEY_PROGRESSIONS = {
    "C": [
        ("C3", "major"), ("F3", "major"), ("G3", "major"), ("C3", "major"),
    ],
    "G": [
        ("G3", "major"), ("C3", "major"), ("D3", "major"), ("G3", "major"),
    ],
    "D": [
        ("D3", "major"), ("G3", "major"), ("A3", "major"), ("D3", "major"),
    ],
    "A": [
        ("A3", "major"), ("D3", "major"), ("E3", "major"), ("A3", "major"),
    ],
}

# Fallback: use C progression for unknown keys
_DEFAULT_KEY = "C"


def _get_chord_freqs(root_note: str, chord_type: str = "major") -> list[float]:
    """Get frequencies for all notes in a chord."""
    root_freq = note_to_freq(root_note)
    intervals = CHORD_INTERVALS.get(chord_type, CHORD_INTERVALS["major"])
    return [root_freq * (2.0 ** (s / 12.0)) for s in intervals]


# ── Instrument Timbres ───────────────────────────────────────────────────────

def _sine_tone(freq: float, n_samples: int, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Pure sine wave."""
    t = np.arange(n_samples, dtype=np.float64) / sr
    return np.sin(TWO_PI * freq * t)


def _saw_tone(freq: float, n_samples: int, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Sawtooth wave via additive harmonics (band-limited)."""
    t = np.arange(n_samples, dtype=np.float64) / sr
    signal = np.zeros(n_samples, dtype=np.float64)
    n_harmonics = min(int(sr / 2 / freq), 16)
    for h in range(1, n_harmonics + 1):
        signal += ((-1) ** (h + 1)) * np.sin(TWO_PI * freq * h * t) / h
    return signal * (2.0 / math.pi)


def _square_tone(freq: float, n_samples: int, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Square wave via odd harmonics."""
    t = np.arange(n_samples, dtype=np.float64) / sr
    signal = np.zeros(n_samples, dtype=np.float64)
    n_harmonics = min(int(sr / 2 / freq), 16)
    for h in range(1, n_harmonics + 1, 2):  # odd only
        signal += np.sin(TWO_PI * freq * h * t) / h
    return signal * (4.0 / math.pi)


def _pad_tone(freq: float, n_samples: int, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Warm pad: sine + soft detuned overtone."""
    t = np.arange(n_samples, dtype=np.float64) / sr
    return (
        0.6 * np.sin(TWO_PI * freq * t)
        + 0.3 * np.sin(TWO_PI * freq * 2.01 * t)  # slightly detuned 2nd
        + 0.1 * np.sin(TWO_PI * freq * 3.0 * t)
    )


# Instrument registry: name -> (tone_function, attack_s, release_s, sustain_level)
INSTRUMENTS = {
    "piano":    (_sine_tone, 0.01, 0.3,  0.4),
    "strings":  (_pad_tone,  0.15, 0.25, 0.7),
    "cyberpunk": (_saw_tone, 0.02, 0.1,  0.5),
    "8bit":     (_square_tone, 0.005, 0.05, 0.6),
    "pad":      (_pad_tone,  0.2,  0.3,  0.75),
}


def _instrument_envelope(
    n_samples: int,
    sr: int,
    attack_s: float,
    release_s: float,
    sustain_level: float,
) -> np.ndarray:
    """Simple AR envelope for instruments."""
    a = min(int(attack_s * sr), n_samples)
    r = min(int(release_s * sr), n_samples - a)
    s = max(0, n_samples - a - r)

    parts = []
    if a > 0:
        parts.append(np.linspace(0.0, 1.0, a))
    if s > 0:
        parts.append(np.full(s, sustain_level))
    if r > 0:
        parts.append(np.linspace(sustain_level, 0.0, r))

    env = np.concatenate(parts) if parts else np.ones(n_samples)
    if len(env) < n_samples:
        env = np.pad(env, (0, n_samples - len(env)))
    return env[:n_samples]


def synthesize_chord(
    root_note: str,
    chord_type: str,
    duration_s: float,
    instrument: str = "piano",
    volume: float = 0.3,
) -> np.ndarray:
    """Synthesize a full chord with the given instrument timbre."""
    n_samples = int(duration_s * SAMPLE_RATE)
    freqs = _get_chord_freqs(root_note, chord_type)

    tone_fn, attack, release, sustain = INSTRUMENTS.get(
        instrument, INSTRUMENTS["piano"]
    )

    signal = np.zeros(n_samples, dtype=np.float64)
    for freq in freqs:
        signal += tone_fn(freq, n_samples)

    # Normalize chord mix
    peak = np.max(np.abs(signal))
    if peak > 0:
        signal /= peak

    # Apply envelope
    env = _instrument_envelope(n_samples, SAMPLE_RATE, attack, release, sustain)
    signal *= env * volume

    return signal.astype(np.float32)


# ── Percussion ───────────────────────────────────────────────────────────────

def _kick(sr: int = SAMPLE_RATE) -> np.ndarray:
    """Short punchy kick drum."""
    n = int(0.15 * sr)
    t = np.arange(n, dtype=np.float64) / sr
    freq_sweep = 150.0 * np.exp(-25.0 * t)
    signal = np.sin(TWO_PI * np.cumsum(freq_sweep) / sr)
    env = np.exp(-12.0 * t)
    return (signal * env * 0.6).astype(np.float32)


def _hihat(sr: int = SAMPLE_RATE) -> np.ndarray:
    """Short noise burst for hi-hat."""
    n = int(0.05 * sr)
    noise = np.random.randn(n).astype(np.float64)
    env = np.exp(-40.0 * np.arange(n, dtype=np.float64) / sr)
    return (noise * env * 0.25).astype(np.float32)


def _snare(sr: int = SAMPLE_RATE) -> np.ndarray:
    """Snare = short sine burst + noise."""
    n = int(0.1 * sr)
    t = np.arange(n, dtype=np.float64) / sr
    tone = np.sin(TWO_PI * 200 * t) * np.exp(-20.0 * t)
    noise = np.random.randn(n) * np.exp(-15.0 * t)
    return ((tone * 0.4 + noise * 0.3) * 0.5).astype(np.float32)


def generate_drum_pattern(
    total_samples: int,
    tempo_bpm: float = 100,
    pattern: str = "basic",
) -> np.ndarray:
    """Generate a looping drum pattern that spans `total_samples`."""
    beat_samples = int(60.0 / tempo_bpm * SAMPLE_RATE)
    kick_sound = _kick()
    hihat_sound = _hihat()
    snare_sound = _snare()

    output = np.zeros(total_samples, dtype=np.float32)

    beat = 0
    pos = 0
    while pos < total_samples:
        beat_in_bar = beat % 4  # 4/4 time

        # Kick on 1 and 3
        if beat_in_bar in (0, 2):
            end = min(pos + len(kick_sound), total_samples)
            output[pos:end] += kick_sound[: end - pos]

        # Snare on 2 and 4
        if beat_in_bar in (1, 3):
            end = min(pos + len(snare_sound), total_samples)
            output[pos:end] += snare_sound[: end - pos]

        # Hi-hat on every beat
        end = min(pos + len(hihat_sound), total_samples)
        output[pos:end] += hihat_sound[: end - pos]

        # Hi-hat on off-beats too
        half = pos + beat_samples // 2
        if half < total_samples:
            end = min(half + len(hihat_sound), total_samples)
            output[half:end] += hihat_sound[: end - half]

        pos += beat_samples
        beat += 1

    return output


# ── Full Accompaniment Renderer ──────────────────────────────────────────────

def render_accompaniment(
    total_duration_s: float,
    key: str = "C",
    instrument: str = "piano",
    tempo_bpm: float = 100,
    with_drums: bool = True,
    volume: float = 0.3,
) -> np.ndarray:
    """Render a full instrumental backing track.

    Automatically loops the chord progression to fill total_duration_s.
    Returns float32 mono at SAMPLE_RATE.
    """
    total_samples = int(total_duration_s * SAMPLE_RATE)
    progression = KEY_PROGRESSIONS.get(key, KEY_PROGRESSIONS[_DEFAULT_KEY])

    # Each chord gets equal share of the duration per loop
    n_chords = len(progression)
    chord_dur = total_duration_s / n_chords

    # But loop if the song is longer than one progression cycle
    # We'll tile chords to fill the whole duration
    chords_needed = max(1, int(math.ceil(total_duration_s / chord_dur)))
    extended = []
    for i in range(chords_needed):
        extended.append(progression[i % n_chords])

    # Render chord by chord
    parts: list[np.ndarray] = []
    remaining = total_samples
    for root, ctype in extended:
        if remaining <= 0:
            break
        n = min(int(chord_dur * SAMPLE_RATE), remaining)
        chord_audio = synthesize_chord(root, ctype, n / SAMPLE_RATE,
                                       instrument=instrument, volume=volume)
        parts.append(chord_audio[:n])
        remaining -= n

    accomp = np.concatenate(parts) if parts else np.zeros(total_samples, dtype=np.float32)

    # Trim or pad
    if len(accomp) > total_samples:
        accomp = accomp[:total_samples]
    elif len(accomp) < total_samples:
        accomp = np.pad(accomp, (0, total_samples - len(accomp)))

    # Add drums
    if with_drums:
        drums = generate_drum_pattern(total_samples, tempo_bpm)
        accomp = accomp + drums * 0.4

    return accomp.astype(np.float32)
