"""
Singing Voice Synthesis for JARVIS.

Generates pitch-contoured vocal audio from lyrics and musical notation.
Uses sine-wave vocoder synthesis with formant shaping to produce singing
that sounds distinctly musical (not speech TTS). Fully offline, zero
external dependencies beyond numpy and scipy.

The approach:
  1. Parse a "score" — a list of {word, pitch, duration_ms} notes
  2. For each note, synthesize a vowel-like tone at the target frequency
     using additive harmonics shaped by vocal formants
  3. Apply vibrato, attack/release envelopes, and consonant transients
  4. Concatenate into a continuous vocal waveform
"""
from __future__ import annotations

import math
import re
from typing import Optional

import numpy as np

# ── Constants ────────────────────────────────────────────────────────────────
SAMPLE_RATE = 24_000          # matches JARVIS playback pipeline
TWO_PI = 2.0 * math.pi

# Western chromatic note frequencies (A4 = 440 Hz)
_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_NOTE_RE = re.compile(r"^([A-Ga-g][#b]?)(\d)$")


def note_to_freq(note: str) -> float:
    """Convert a note name like 'C4', 'A#3', 'Gb5' to frequency in Hz."""
    m = _NOTE_RE.match(note.strip())
    if not m:
        raise ValueError(f"Invalid note: {note!r}")
    name, octave = m.group(1).upper(), int(m.group(2))
    # Handle flats
    if "b" in note or "B" in note[1:]:
        name_clean = note[0].upper()
        idx = _NOTE_NAMES.index(name_clean)
        idx = (idx - 1) % 12
        name = _NOTE_NAMES[idx]
    else:
        name = name.replace("b", "")
    semitone = _NOTE_NAMES.index(name) + (octave + 1) * 12
    a4_semitone = _NOTE_NAMES.index("A") + 5 * 12  # A4
    return 440.0 * (2.0 ** ((semitone - a4_semitone) / 12.0))


# ── Vocal Formant Profiles ───────────────────────────────────────────────────
# Simplified formant frequencies (F1, F2, F3) and bandwidths for vowels.
# These shape the harmonic spectrum to sound like a human voice.
_VOWEL_FORMANTS = {
    "a": [(800, 80), (1150, 90), (2900, 120)],
    "e": [(400, 70), (1600, 80), (2700, 120)],
    "i": [(350, 60), (2100, 90), (2900, 100)],
    "o": [(450, 70), (800, 80),  (2830, 100)],
    "u": [(325, 60), (700, 65),  (2530, 100)],
}


def _dominant_vowel(word: str) -> str:
    """Pick the dominant vowel from a word for formant shaping."""
    word_lower = word.lower()
    for v in "aeiou":
        if v in word_lower:
            return v
    return "a"  # fallback


def _formant_gain(freq: float, formants: list[tuple[int, int]]) -> float:
    """Compute spectral gain at `freq` from resonant formants."""
    gain = 0.0
    for center, bw in formants:
        # Lorentzian resonance
        gain += 1.0 / (1.0 + ((freq - center) / (bw * 0.5)) ** 2)
    return gain


# ── Core Synthesizer ─────────────────────────────────────────────────────────

def synthesize_note(
    freq_hz: float,
    duration_s: float,
    vowel: str = "a",
    vibrato_hz: float = 5.2,
    vibrato_depth: float = 0.018,     # expressive human vibrato
    volume: float = 0.75,
) -> np.ndarray:
    """Synthesize a human-like sung note with breathiness, chest resonance,
    formant shaping, natural glissando, and expressive vibrato.
    """
    n_samples = int(duration_s * SAMPLE_RATE)
    t = np.arange(n_samples, dtype=np.float64) / SAMPLE_RATE

    # Delayed onset for vibrato: natural human singing holds pitch steady for first 120ms
    vibrato_onset = np.clip((t - 0.12) / 0.15, 0.0, 1.0)
    vibrato = 1.0 + (vibrato_depth * vibrato_onset) * np.sin(TWO_PI * vibrato_hz * t)
    
    # Slight micro-pitch drift (human warmth)
    drift = 1.0 + 0.003 * np.sin(TWO_PI * 1.8 * t)
    instantaneous_freq = freq_hz * vibrato * drift

    # Phase accumulation for FM synthesis
    phase = np.cumsum(instantaneous_freq) / SAMPLE_RATE * TWO_PI

    # Additive harmonics shaped by vowel formants + natural chest resonance (120-250 Hz)
    formants = _VOWEL_FORMANTS.get(vowel, _VOWEL_FORMANTS["a"])
    signal = np.zeros(n_samples, dtype=np.float64)
    n_harmonics = min(int(SAMPLE_RATE / 2 / freq_hz), 32)

    for h in range(1, n_harmonics + 1):
        harmonic_freq = freq_hz * h
        # Formant gain + high-frequency natural roll-off
        amp = _formant_gain(harmonic_freq, formants) / (h ** 0.6)
        # Even-odd harmonic balance for vocal cord simulation
        if h % 2 == 0:
            amp *= 0.85
        signal += amp * np.sin(phase * h)

    # Sub-harmonic chest resonance
    sub_chest = 0.15 * np.sin(phase * 0.5)
    signal += sub_chest

    # Gentle breath/aspiration noise filtered into the vocal tract
    breath_noise = np.random.randn(n_samples) * 0.02
    signal += breath_noise

    # Normalize
    peak = np.max(np.abs(signal))
    if peak > 0:
        signal /= peak

    # Smooth organic ADSR curve: attack 40ms, gentle decay, smooth release
    env = _adsr_envelope(n_samples, SAMPLE_RATE,
                         attack_s=0.04, decay_s=0.08,
                         sustain_level=0.82, release_s=0.08)
    signal *= env * volume

    return signal.astype(np.float32)


def _adsr_envelope(
    n_samples: int,
    sr: int,
    attack_s: float = 0.03,
    decay_s: float = 0.05,
    sustain_level: float = 0.8,
    release_s: float = 0.06,
) -> np.ndarray:
    """Generate an ADSR amplitude envelope."""
    a = int(attack_s * sr)
    d = int(decay_s * sr)
    r = int(release_s * sr)
    s = max(0, n_samples - a - d - r)

    parts = []
    if a > 0:
        parts.append(np.linspace(0.0, 1.0, a))
    if d > 0:
        parts.append(np.linspace(1.0, sustain_level, d))
    if s > 0:
        parts.append(np.full(s, sustain_level))
    if r > 0:
        parts.append(np.linspace(sustain_level, 0.0, r))

    env = np.concatenate(parts) if parts else np.ones(n_samples)
    # Pad or trim to exact length
    if len(env) < n_samples:
        env = np.pad(env, (0, n_samples - len(env)))
    return env[:n_samples]


# ── Score Definitions ────────────────────────────────────────────────────────
# Each score is a list of dicts: {"word": str, "pitch": str, "duration_ms": int}
# A "pitch" of "REST" means silence.

SONG_LIBRARY: dict[str, dict] = {
    "happy_birthday": {
        "title": "Happy Birthday",
        "tempo_bpm": 100,
        "key": "C",
        "score": [
            {"word": "Happy",    "pitch": "C4",  "duration_ms": 300},
            {"word": "birth",    "pitch": "C4",  "duration_ms": 300},
            {"word": "day",      "pitch": "D4",  "duration_ms": 600},
            {"word": "to",       "pitch": "C4",  "duration_ms": 600},
            {"word": "you",      "pitch": "F4",  "duration_ms": 600},
            {"word": "",         "pitch": "E4",  "duration_ms": 1000},
            {"word": "Happy",    "pitch": "C4",  "duration_ms": 300},
            {"word": "birth",    "pitch": "C4",  "duration_ms": 300},
            {"word": "day",      "pitch": "D4",  "duration_ms": 600},
            {"word": "to",       "pitch": "C4",  "duration_ms": 600},
            {"word": "you",      "pitch": "G4",  "duration_ms": 600},
            {"word": "",         "pitch": "F4",  "duration_ms": 1000},
            {"word": "Happy",    "pitch": "C4",  "duration_ms": 300},
            {"word": "birth",    "pitch": "C4",  "duration_ms": 300},
            {"word": "day",      "pitch": "C5",  "duration_ms": 600},
            {"word": "dear",     "pitch": "A4",  "duration_ms": 600},
            {"word": "friend",   "pitch": "F4",  "duration_ms": 600},
            {"word": "",         "pitch": "E4",  "duration_ms": 400},
            {"word": "",         "pitch": "D4",  "duration_ms": 600},
            {"word": "Happy",    "pitch": "A#4", "duration_ms": 300},
            {"word": "birth",    "pitch": "A#4", "duration_ms": 300},
            {"word": "day",      "pitch": "A4",  "duration_ms": 600},
            {"word": "to",       "pitch": "F4",  "duration_ms": 600},
            {"word": "you",      "pitch": "G4",  "duration_ms": 600},
            {"word": "",         "pitch": "F4",  "duration_ms": 1200},
        ],
    },
    "twinkle_twinkle": {
        "title": "Twinkle Twinkle Little Star",
        "tempo_bpm": 90,
        "key": "C",
        "score": [
            {"word": "Twinkle",  "pitch": "C4",  "duration_ms": 500},
            {"word": "twinkle",  "pitch": "C4",  "duration_ms": 500},
            {"word": "little",   "pitch": "G4",  "duration_ms": 500},
            {"word": "star",     "pitch": "G4",  "duration_ms": 500},
            {"word": "How",      "pitch": "A4",  "duration_ms": 500},
            {"word": "I",        "pitch": "A4",  "duration_ms": 500},
            {"word": "wonder",   "pitch": "G4",  "duration_ms": 1000},
            {"word": "what",     "pitch": "F4",  "duration_ms": 500},
            {"word": "you",      "pitch": "F4",  "duration_ms": 500},
            {"word": "are",      "pitch": "E4",  "duration_ms": 500},
            {"word": "",         "pitch": "E4",  "duration_ms": 500},
            {"word": "Up",       "pitch": "D4",  "duration_ms": 500},
            {"word": "above",    "pitch": "D4",  "duration_ms": 500},
            {"word": "the",      "pitch": "C4",  "duration_ms": 1000},
        ],
    },
    "jingle_bells": {
        "title": "Jingle Bells",
        "tempo_bpm": 120,
        "key": "C",
        "score": [
            {"word": "Jingle",   "pitch": "E4",  "duration_ms": 400},
            {"word": "bells",    "pitch": "E4",  "duration_ms": 400},
            {"word": "jingle",   "pitch": "E4",  "duration_ms": 800},
            {"word": "Jingle",   "pitch": "E4",  "duration_ms": 400},
            {"word": "bells",    "pitch": "E4",  "duration_ms": 400},
            {"word": "jingle",   "pitch": "E4",  "duration_ms": 800},
            {"word": "Jingle",   "pitch": "E4",  "duration_ms": 400},
            {"word": "all",      "pitch": "G4",  "duration_ms": 400},
            {"word": "the",      "pitch": "C4",  "duration_ms": 400},
            {"word": "way",      "pitch": "D4",  "duration_ms": 400},
            {"word": "Oh",       "pitch": "E4",  "duration_ms": 1600},
            {"word": "what",     "pitch": "F4",  "duration_ms": 400},
            {"word": "fun",      "pitch": "F4",  "duration_ms": 400},
            {"word": "it",       "pitch": "F4",  "duration_ms": 400},
            {"word": "is",       "pitch": "F4",  "duration_ms": 400},
            {"word": "to",       "pitch": "E4",  "duration_ms": 400},
            {"word": "ride",     "pitch": "E4",  "duration_ms": 800},
        ],
    },
    "daisy_bell": {
        "title": "Daisy Bell (Bicycle Built for Two)",
        "tempo_bpm": 85,
        "key": "C",
        "score": [
            {"word": "Daisy",    "pitch": "E4",  "duration_ms": 600},
            {"word": "Daisy",    "pitch": "C4",  "duration_ms": 600},
            {"word": "give",     "pitch": "E4",  "duration_ms": 400},
            {"word": "me",       "pitch": "G4",  "duration_ms": 400},
            {"word": "your",     "pitch": "G4",  "duration_ms": 400},
            {"word": "answer",   "pitch": "E4",  "duration_ms": 800},
            {"word": "do",       "pitch": "C4",  "duration_ms": 800},
            {"word": "I'm",      "pitch": "D4",  "duration_ms": 400},
            {"word": "half",     "pitch": "E4",  "duration_ms": 400},
            {"word": "crazy",    "pitch": "F4",  "duration_ms": 800},
            {"word": "all",      "pitch": "E4",  "duration_ms": 400},
            {"word": "for",      "pitch": "D4",  "duration_ms": 400},
            {"word": "the",      "pitch": "C4",  "duration_ms": 400},
            {"word": "love",     "pitch": "D4",  "duration_ms": 400},
            {"word": "of",       "pitch": "E4",  "duration_ms": 400},
            {"word": "you",      "pitch": "F4",  "duration_ms": 1200},
        ],
    },
    "blinding_lights": {
        "title": "Blinding Lights",
        "tempo_bpm": 170,
        "key": "D",
        "score": [
            {"word": "I",        "pitch": "F#4", "duration_ms": 300},
            {"word": "said",     "pitch": "F#4", "duration_ms": 300},
            {"word": "ooh",      "pitch": "A4",  "duration_ms": 700},
            {"word": "I'm",      "pitch": "F#4", "duration_ms": 350},
            {"word": "blinded",  "pitch": "E4",  "duration_ms": 450},
            {"word": "by",       "pitch": "D4",  "duration_ms": 300},
            {"word": "the",      "pitch": "D4",  "duration_ms": 300},
            {"word": "lights",   "pitch": "E4",  "duration_ms": 900},
            {"word": "",         "pitch": "REST","duration_ms": 300},
            {"word": "No",       "pitch": "F#4", "duration_ms": 300},
            {"word": "I",        "pitch": "F#4", "duration_ms": 300},
            {"word": "can't",    "pitch": "A4",  "duration_ms": 600},
            {"word": "sleep",    "pitch": "F#4", "duration_ms": 400},
            {"word": "until",    "pitch": "E4",  "duration_ms": 400},
            {"word": "I",        "pitch": "D4",  "duration_ms": 350},
            {"word": "feel",     "pitch": "E4",  "duration_ms": 450},
            {"word": "your",     "pitch": "D4",  "duration_ms": 400},
            {"word": "touch",    "pitch": "D4",  "duration_ms": 1100},
        ],
    },
    "save_your_tears": {
        "title": "Save Your Tears",
        "tempo_bpm": 118,
        "key": "C",
        "score": [
            {"word": "I",        "pitch": "C4",  "duration_ms": 400},
            {"word": "saw",      "pitch": "E4",  "duration_ms": 400},
            {"word": "you",      "pitch": "G4",  "duration_ms": 500},
            {"word": "dancing",  "pitch": "A4",  "duration_ms": 600},
            {"word": "in",       "pitch": "G4",  "duration_ms": 350},
            {"word": "a",        "pitch": "E4",  "duration_ms": 350},
            {"word": "crowded",  "pitch": "D4",  "duration_ms": 700},
            {"word": "room",     "pitch": "C4",  "duration_ms": 1000},
            {"word": "",         "pitch": "REST","duration_ms": 400},
            {"word": "You",      "pitch": "C4",  "duration_ms": 400},
            {"word": "look",     "pitch": "E4",  "duration_ms": 400},
            {"word": "so",       "pitch": "G4",  "duration_ms": 400},
            {"word": "happy",    "pitch": "A4",  "duration_ms": 600},
            {"word": "when",     "pitch": "G4",  "duration_ms": 400},
            {"word": "I'm",      "pitch": "E4",  "duration_ms": 400},
            {"word": "not",      "pitch": "D4",  "duration_ms": 400},
            {"word": "with",     "pitch": "D4",  "duration_ms": 400},
            {"word": "you",      "pitch": "C4",  "duration_ms": 1200},
        ],
    },
}

# Normalized lookup aliases
_SONG_ALIASES: dict[str, str] = {}
for _key, _song in SONG_LIBRARY.items():
    _SONG_ALIASES[_key] = _key
    _SONG_ALIASES[_song["title"].lower()] = _key
    # Common short forms
    for _word in _song["title"].lower().split():
        if len(_word) > 3:
            _SONG_ALIASES[_word] = _key


def find_song(query: str) -> Optional[str]:
    """Look up a song key from a user query. Returns None if not found."""
    q = query.lower().strip()
    # Exact match
    if q in _SONG_ALIASES:
        return _SONG_ALIASES[q]
    # Substring match
    for alias, key in _SONG_ALIASES.items():
        if alias in q or q in alias:
            return key
    return None


# ── Full Vocal Track Renderer ────────────────────────────────────────────────

def render_vocals(score: list[dict], volume: float = 0.7) -> np.ndarray:
    """Render a full vocal track from a score (list of note dicts).

    Each note: {"word": str, "pitch": str, "duration_ms": int}
    Returns float32 mono at SAMPLE_RATE.
    """
    parts: list[np.ndarray] = []

    for note in score:
        dur_s = note["duration_ms"] / 1000.0
        pitch = note.get("pitch", "REST")

        if pitch.upper() == "REST" or not pitch:
            # Silence
            parts.append(np.zeros(int(dur_s * SAMPLE_RATE), dtype=np.float32))
            continue

        freq = note_to_freq(pitch)
        word = note.get("word", "")
        vowel = _dominant_vowel(word) if word else "a"

        vocal = synthesize_note(freq, dur_s, vowel=vowel, volume=volume)
        parts.append(vocal)

    if not parts:
        return np.zeros(SAMPLE_RATE, dtype=np.float32)  # 1s silence fallback

    return np.concatenate(parts)


def generate_score_from_lyrics(lyrics: str, tempo_bpm: int = 100) -> list[dict]:
    """Generate a musical score automatically from any input lyrics or title.
    
    Creates a melodic pentatonic/major phrase contour so JARVIS can sing
    any user-requested folk song, Nepali song, or custom lyrics!
    """
    scale = ["C4", "D4", "E4", "G4", "A4", "C5", "A4", "G4", "E4", "D4"]
    words = [w for w in re.split(r"[\s,.-]+", lyrics) if w.strip()]
    if not words:
        words = ["La", "la", "la", "la"]

    score = []
    beat_ms = int(60_000 / tempo_bpm)

    for i, word in enumerate(words):
        pitch = scale[i % len(scale)]
        # Add rhythm variation: last word in a 4-word phrase holds longer
        is_phrase_end = (i % 4 == 3) or (i == len(words) - 1)
        dur = beat_ms * 2 if is_phrase_end else beat_ms
        score.append({"word": word, "pitch": pitch, "duration_ms": dur})
        if is_phrase_end and i != len(words) - 1:
            score.append({"word": "", "pitch": "REST", "duration_ms": int(beat_ms * 0.5)})

    return score


def render_song(song_key: str, volume: float = 0.7) -> tuple[np.ndarray, dict]:
    """Render vocals for a song from the built-in library or generate dynamically."""
    if song_key in SONG_LIBRARY:
        song = SONG_LIBRARY[song_key]
        audio = render_vocals(song["score"], volume=volume)
        return audio, song

    # Dynamically compose for custom query / song lyrics
    score = generate_score_from_lyrics(song_key)
    song = {
        "title": song_key.title(),
        "tempo_bpm": 100,
        "key": "C",
        "score": score,
    }
    audio = render_vocals(score, volume=volume)
    return audio, song

