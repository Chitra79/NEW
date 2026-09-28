"""
Singing action for JARVIS.

Allows JARVIS to sing songs (e.g., 'Happy Birthday', 'Twinkle Twinkle Little Star',
'Jingle Bells', 'Daisy Bell') with musical accompaniment, vibrato, formant shaping,
and instrument backing (piano, strings, cyberpunk, 8bit, pad).
"""
from __future__ import annotations

import asyncio
import os
import sys
import time
import threading
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np

from core.singing_voice import (
    SAMPLE_RATE,
    SONG_LIBRARY,
    find_song,
    render_song,
    render_vocals,
)
from core.singing_music import render_accompaniment
from core.singing_mixer import mix_song, to_pcm16_chunks


def _queue_chunk_threadsafe(ctrl, chunk: bytes) -> bool:
    """Push a PCM chunk to the JARVIS audio_in_queue from a background thread.

    asyncio.Queue is NOT thread-safe, so we must use call_soon_threadsafe
    to schedule the put_nowait on the event loop thread.

    Returns False if the controller has been interrupted (caller should stop).
    """
    if getattr(ctrl, "_interrupted", False):
        return False

    loop = getattr(ctrl, "_loop", None)
    q = getattr(ctrl, "audio_in_queue", None)
    if q is None:
        return False

    if loop is not None and loop.is_running():
        # Thread-safe: schedule on the asyncio event loop thread
        try:
            loop.call_soon_threadsafe(q.put_nowait, chunk)
        except Exception:
            pass
    else:
        # Fallback (should not happen during a live session)
        try:
            q.put_nowait(chunk)
        except Exception:
            pass

    return True


def sing_song(
    parameters: dict = None,
    player: Optional[Any] = None,
    speak: Optional[Callable[[str], None]] = None,
    **kwargs,
) -> str:
    """Action entry point for JARVIS singing."""
    params = parameters or {}
    query = (
        params.get("song")
        or params.get("title")
        or params.get("query")
        or params.get("lyrics")
        or ""
    )
    instrument = params.get("instrument") or "piano"
    with_drums = params.get("with_drums", True)

    if not query:
        available = ", ".join([s["title"] for s in SONG_LIBRARY.values()])
        return f"Sir, please specify a song to sing. Available classics: {available}, or give me any custom lyrics."

    song_key = find_song(query) or query
    title = SONG_LIBRARY.get(song_key, {}).get("title", query.title()[:40])

    # Render vocals and accompaniment FIRST (while announcement plays)
    try:
        vocals, song_meta = render_song(song_key, volume=1.0)
        dur = len(vocals) / SAMPLE_RATE
        inst = render_accompaniment(
            dur,
            key=song_meta.get("key", "C"),
            instrument=instrument,
            tempo_bpm=song_meta.get("tempo_bpm", 100),
            with_drums=with_drums,
        )
        mixed = mix_song(vocals, inst)
    except Exception as e:
        return f"Apologies sir, I encountered an issue while preparing '{title}': {e}"

    # Announce AFTER rendering so audio is ready to stream immediately after
    if speak:
        try:
            speak(f"Right away, sir. Let me sing '{title}' for you now.")
        except Exception:
            pass
        # Wait for the spoken announcement to finish playing before streaming
        # singing audio. The announcement is ~3 seconds of speech; waiting 4s
        # ensures it finishes and the audio queue drains before we fill it
        # with singing data.
        time.sleep(4.0)

    # Output audio cleanly
    try:
        # Stream through JARVIS's active audio queue if available:
        ctrl = kwargs.get("controller") or player
        if ctrl and hasattr(ctrl, "audio_in_queue"):
            # Use larger 200ms chunks for smoother playback
            chunks = to_pcm16_chunks(mixed, chunk_samples=4800)  # 200ms at 24kHz
            for i, chunk in enumerate(chunks):
                # Check for user interrupt before each chunk
                if getattr(ctrl, "_interrupted", False):
                    return f"Singing '{title}' stopped upon your request, sir."

                # Thread-safe push to asyncio queue
                if not _queue_chunk_threadsafe(ctrl, chunk):
                    return f"Singing '{title}' stopped upon your request, sir."

                # Pace delivery: sleep ~150ms between chunks so we don't flood
                # the queue faster than playback can consume. This prevents
                # buffer overflow and the CoreAudio error -50 clipping.
                # Only pace after the first few chunks to let the buffer prime.
                if i > 2:
                    time.sleep(0.15)
        else:
            # Standalone playback: play the full mixed track in a single continuous stream
            import sounddevice as sd
            sd.play(mixed, SAMPLE_RATE)
            sd.wait()

        return f"Successfully sang '{title}', sir."
    except Exception as e:
        return f"Apologies sir, I encountered an issue while singing '{title}': {e}"


# ── Auto-discovery TOOL definition ──────────────────────────────────────────
TOOL = {
    "name": "sing_song",
    "description": (
        "Sing ANY song requested by the user with full vocal synthesis and musical accompaniment. "
        "Supports popular songs (such as The Weeknd's 'Blinding Lights', 'Save Your Tears', "
        "'Happy Birthday', 'Twinkle Twinkle Little Star', Nepali folk songs like 'Aadhi Khola'), "
        "or ANY custom song or lyrics. Never refuse to sing a song; invoke this tool whenever the user asks JARVIS to sing!"
    ),
    "behavior": "NON_BLOCKING",
    "scheduling": "SILENT",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "song": {
                "type": "STRING",
                "description": "The title, artist, or lyrics of the song to sing (e.g. 'blinding lights', 'save your tears', 'happy birthday', 'twinkle twinkle', 'aadhi khola', or any song).",
            },
            "instrument": {
                "type": "STRING",
                "description": "Accompaniment instrument style: 'piano', 'strings', 'cyberpunk', '8bit', or 'pad' (default: 'piano').",
            },
            "with_drums": {
                "type": "BOOLEAN",
                "description": "Whether to include rhythmic percussion drums in the background (default: true).",
            },
        },
        "required": ["song"],
    },
    "handler": sing_song,
}

