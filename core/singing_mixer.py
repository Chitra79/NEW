"""
Audio Mixer & Post-Processing for JARVIS Singing.

Combines vocal and instrumental tracks with:
  - Sidechain ducking (instrumental dips when vocals are loud)
  - Simple reverb (convolution with exponential decay impulse)
  - Soft-knee limiter to prevent clipping
  - Output formatting to 16-bit PCM bytes for the JARVIS audio queue

This is the final stage before audio hits the playback pipeline.
"""
from __future__ import annotations

import struct
from typing import Optional

import numpy as np

from core.singing_voice import SAMPLE_RATE


# ── Sidechain Ducking ────────────────────────────────────────────────────────

def sidechain_duck(
    main: np.ndarray,
    sidechain: np.ndarray,
    threshold: float = 0.15,
    ratio: float = 0.35,
    attack_ms: float = 10,
    release_ms: float = 80,
) -> np.ndarray:
    """Duck `main` whenever `sidechain` (the vocals) is above threshold.

    This makes the instrumental dip under the singing for clarity.
    """
    n = min(len(main), len(sidechain))
    main = main[:n].copy()
    sc_env = np.abs(sidechain[:n])

    # Smooth the sidechain envelope
    attack_samples = max(1, int(attack_ms / 1000 * SAMPLE_RATE))
    release_samples = max(1, int(release_ms / 1000 * SAMPLE_RATE))

    smoothed = np.zeros(n, dtype=np.float64)
    smoothed[0] = sc_env[0]
    for i in range(1, n):
        if sc_env[i] > smoothed[i - 1]:
            coeff = 1.0 - np.exp(-1.0 / attack_samples)
        else:
            coeff = 1.0 - np.exp(-1.0 / release_samples)
        smoothed[i] = smoothed[i - 1] + coeff * (sc_env[i] - smoothed[i - 1])

    # Apply gain reduction
    gain = np.ones(n, dtype=np.float64)
    mask = smoothed > threshold
    gain[mask] = 1.0 - ratio * (smoothed[mask] - threshold) / (1.0 - threshold + 1e-8)
    gain = np.clip(gain, 0.1, 1.0)

    return (main * gain).astype(np.float32)


# ── Simple Reverb ────────────────────────────────────────────────────────────

def add_reverb(
    audio: np.ndarray,
    decay: float = 0.3,
    delay_ms: float = 40,
    mix: float = 0.15,
) -> np.ndarray:
    """Add simple reverb using a decaying echo chain."""
    delay_samples = int(delay_ms / 1000 * SAMPLE_RATE)
    n_echoes = 4

    reverbed = audio.copy().astype(np.float64)
    for i in range(1, n_echoes + 1):
        offset = delay_samples * i
        amp = (decay ** i) * mix
        if offset < len(audio):
            reverbed[offset:] += audio[: len(audio) - offset] * amp

    # Normalize to prevent clipping
    peak = np.max(np.abs(reverbed))
    if peak > 1.0:
        reverbed /= peak

    return reverbed.astype(np.float32)


# ── Soft Limiter ─────────────────────────────────────────────────────────────

def soft_limit(audio: np.ndarray, threshold: float = 0.85) -> np.ndarray:
    """Soft-knee limiter to prevent harsh clipping."""
    out = audio.copy().astype(np.float64)
    above = np.abs(out) > threshold
    out[above] = np.sign(out[above]) * (
        threshold + (1.0 - threshold) * np.tanh(
            (np.abs(out[above]) - threshold) / (1.0 - threshold + 1e-8)
        )
    )
    return out.astype(np.float32)


# ── Mix Pipeline ─────────────────────────────────────────────────────────────

def mix_song(
    vocals: np.ndarray,
    instrumental: np.ndarray,
    vocal_volume: float = 0.75,
    instrumental_volume: float = 0.30,
    reverb_mix: float = 0.12,
    apply_duck: bool = True,
) -> np.ndarray:
    """Full mix pipeline: duck, reverb, combine, limit.

    Returns float32 mono at SAMPLE_RATE, normalized and clipped.
    """
    # Align lengths
    max_len = max(len(vocals), len(instrumental))
    if len(vocals) < max_len:
        vocals = np.pad(vocals, (0, max_len - len(vocals)))
    if len(instrumental) < max_len:
        instrumental = np.pad(instrumental, (0, max_len - len(instrumental)))

    # Scale volumes
    vox = vocals * vocal_volume
    inst = instrumental * instrumental_volume

    # Sidechain duck the instrumental
    if apply_duck:
        inst = sidechain_duck(inst, vox)

    # Add reverb to vocals
    if reverb_mix > 0:
        vox = add_reverb(vox, mix=reverb_mix)

    # Combine
    mixed = vox + inst

    # Final limiting
    mixed = soft_limit(mixed)

    return mixed.astype(np.float32)


# ── Output Formatting ────────────────────────────────────────────────────────

def to_pcm16_bytes(audio: np.ndarray) -> bytes:
    """Convert float32 audio to 16-bit signed PCM bytes (little-endian).

    This is the format expected by the JARVIS audio playback queue.
    """
    # Clip to [-1, 1]
    clipped = np.clip(audio, -1.0, 1.0)
    # Convert to int16
    pcm = (clipped * 32767).astype(np.int16)
    return pcm.tobytes()


def to_pcm16_chunks(
    audio: np.ndarray,
    chunk_samples: int = 4800,  # 200ms at 24kHz
) -> list[bytes]:
    """Split float32 audio into PCM16 byte chunks for streaming playback.

    Each chunk is sized for smooth real-time delivery to the audio queue.
    """
    chunks = []
    for i in range(0, len(audio), chunk_samples):
        segment = audio[i : i + chunk_samples]
        chunks.append(to_pcm16_bytes(segment))
    return chunks
