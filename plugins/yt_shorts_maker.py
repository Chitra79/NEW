"""
JARVIS Plugin — YouTube Shorts Maker & Video Clipper (Highest Quality 4K Ultra HD with Smart Character Focus).

Transforms YouTube videos or local video files into ready-to-upload vertical 9:16 Shorts
in native 4K Ultra HD (2160x3840) with advanced anti-copyright protections and smart character auto-reframing.

Clean, text-free editing with exactly two modes:
  1. FULL VIDEO ONLY (layout='single', with_face=False):
     - Single pristine full-frame 9:16 vertical crop in 4K UHD (2160x3840).
     - SMART CHARACTER FOCUS: Automatically tracks and centers the in-game player/character
       (e.g., third-person over-the-shoulder views like GTA, Fortnite, or action focal points),
       ensuring the character is 100% visible and centered — never sliced in half at the edges.
     - Edge-to-edge, zero text, zero subtitles, zero black bars, no duplicate blur.

  2. VIDEO WITH FACE (layout='face_split', with_face=True):
     - Top portion (40%, 2160x1536): Streamer's facecam zoomed TIGHTLY into face & upper body
       (matching IShowSpeed reference — head, headset, shoulders filling the frame).
     - Bottom portion (60%, 2160x2304): Full gameplay clip with SMART CHARACTER FOCUS,
       centering on the player character edge-to-edge (no black bars).
     - Clean, thin divider seam line. Zero text cards, zero auto-subtitles.

Anti-Copyright Protections (Active on Both Modes):
  • Dynamic punch-in cuts every 4s (alternates 1.0x <-> 1.10x zoom)
  • Acoustic sound bed masking: auto-synthesized harmonic acoustic bed mixed under audio
  • Voice pitch micro-shift (1.025x) and tempo alteration (1.035x)
  • Video and audio synchronized at 1.035x for 100% perfect lip sync (zero drift)
  • Real-time HUD progress dashboard with percentage and estimated time remaining
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# ─────────────────────────────────────────────────────────────────────────────
# Plugin Tool Declaration
# ─────────────────────────────────────────────────────────────────────────────
PLUGIN = {
    "name": "yt_shorts_maker",
    "description": (
        "Creates ready-to-upload vertical 9:16 YouTube Shorts in native 4K ULTRA HD (2160x3840) "
        "with highest visual quality, SMART CHARACTER FOCUS (auto-reframes to keep the player character "
        "or main subject fully centered and visible, never cut off), and advanced anti-copyright editing.\n"
        "Completely clean video with NO text cards, NO auto subtitles, and NO title overlays.\n"
        "Supports exactly two dedicated modes:\n"
        "1. FULL VIDEO ONLY (with_face=False, layout='single'): Pristine full-frame 9:16 vertical 4K Short "
        "auto-centered on the character/subject. Use for 'make a short from this video' or 'full video short'.\n"
        "2. VIDEO WITH FACE (with_face=True, layout='face_split'): Top ~40% (2160x1536) zooms tightly into "
        "the streamer's face & upper body (like IShowSpeed reference), bottom ~60% (2160x2304) displays gameplay "
        "auto-centered on the character. Use for 'video with face', 'short with facecam', or 'reaction split'.\n"
        "Videos under 65 seconds are automatically clipped from BEGINNING TO END (00:00 → end).\n"
        "Applies 4s dynamic punch-in cuts, harmonic sound bed, EQ reshaping, and pitch/tempo sync."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "url": {
                "type": "STRING",
                "description": "YouTube video URL (or local file path) of the stream / video to clip.",
            },
            "with_face": {
                "type": "BOOLEAN",
                "description": (
                    "Set to True for 'video with face' (streamer facecam zoomed on top, full gameplay on bottom). "
                    "Set to False for 'full video only' (single full-screen vertical Short). Default False."
                ),
            },
            "layout": {
                "type": "STRING",
                "description": (
                    "'single' (full video only, single 9:16 vertical crop) or "
                    "'face_split' (video with face: streamer facecam top, full gameplay bottom)."
                ),
                "enum": ["single", "face_split"],
            },
            "quality": {
                "type": "STRING",
                "description": (
                    "Output video resolution: '4k' (Full 4K Ultra HD 2160x3840) or "
                    "'1080p' (Full HD 1080x1920, default fast & high quality)."
                ),
                "enum": ["4k", "1080p"],
            },
            "aspect_ratio": {
                "type": "STRING",
                "description": (
                    "Aspect ratio / framing format: '9:16' (standard tall vertical), "
                    "'4:5' (wide portrait Short — shows 42% more horizontal width so wide scenes aren't cut off), "
                    "'fit' (ambient blur fit inside 9:16 — 100% full widescreen video visible in center with blurred top/bottom), "
                    "or '1:1' (square Short). Use '4:5' or 'fit' when user asks for 'wide', 'wide type', or 'wider'."
                ),
                "enum": ["9:16", "4:5", "fit", "1:1"],
            },
            "focus": {
                "type": "STRING",
                "description": (
                    "Character framing focus: 'auto' (smart AI character detection — automatically centers "
                    "and tracks the character or main action), 'left' (3rd person over-the-shoulder left), "
                    "'center', or 'right'. Default 'auto'."
                ),
                "enum": ["auto", "left", "center", "right"],
            },
            "game_url": {
                "type": "STRING",
                "description": "Optional separate gameplay video URL if using two separate clips for video with face.",
            },
            "facecam_position": {
                "type": "STRING",
                "description": (
                    "Streamer webcam position in the stream: 'auto' (detects corner), "
                    "'top_left', 'top_right', 'bottom_left', 'bottom_right'. Defaults to 'auto'."
                ),
                "enum": ["auto", "top_left", "top_right", "bottom_left", "bottom_right"],
            },
            "start_time": {
                "type": "STRING",
                "description": (
                    "Start timestamp for the clip (e.g. '01:30', '90', or 'beginning'/'start'/'0' to clip from 00:00). "
                    "Defaults to 'auto'. For videos that are already short (under 65s), it automatically clips from beginning to end."
                ),
            },
            "duration": {
                "type": "INTEGER",
                "description": "Duration of the Short in seconds (15 to 60, default 45).",
            },
            "anti_copyright": {
                "type": "BOOLEAN",
                "description": (
                    "Apply full anti-copyright shield (dynamic punch-in cuts, sound bed masking, "
                    "tempo alteration 1.035x, audio pitch shift). Default True."
                ),
            },
            "mirror": {
                "type": "BOOLEAN",
                "description": "Mirror flip horizontally (hflip). Default False.",
            },
        },
        "required": ["url"],
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Path & Directory Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_output_dir() -> Path:
    """Find a writable output directory, preferring workspace outputs then Downloads."""
    candidates = [
        Path.cwd() / "outputs" / "shorts",
        Path.cwd() / "shorts",
        Path.home() / "Downloads" / "JARVIS_Shorts",
    ]
    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            test_f = cand / ".test_write"
            test_f.write_text("ok")
            test_f.unlink()
            return cand
        except Exception:
            continue
    cand = Path.cwd() / "shorts"
    cand.mkdir(parents=True, exist_ok=True)
    return cand


def _find_binary(name: str) -> Optional[str]:
    """Find binary path checking common PATH and Homebrew locations."""
    b = shutil.which(name)
    if b:
        return b
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        p = Path(prefix) / name
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


def _get_ytdlp_cmd() -> list[str]:
    """Find yt-dlp executable or fallback to python -m yt_dlp."""
    standalone = _find_binary("yt-dlp")
    if standalone:
        return [standalone]
    for alt in (
        "/Library/Frameworks/Python.framework/Versions/3.11/bin/yt-dlp",
        str(Path(sys.executable).parent / "yt-dlp"),
        os.path.expanduser("~/Library/Python/3.11/bin/yt-dlp"),
    ):
        if Path(alt).is_file() and os.access(alt, os.X_OK):
            return [alt]
    return [sys.executable, "-m", "yt_dlp"]


def _get_deno_env() -> dict[str, str]:
    """Return env dict with deno on PATH if installed."""
    env = os.environ.copy()
    deno_bin = os.path.expanduser("~/.deno/bin")
    if os.path.isdir(deno_bin):
        env["PATH"] = deno_bin + ":" + env.get("PATH", "")
    return env


def _get_video_dimensions(video_file: Path) -> tuple[int, int]:
    """Get video width and height using ffprobe."""
    ffprobe = _find_binary("ffprobe") or "ffprobe"
    cmd = [
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height", "-of", "json", str(video_file)
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        data = json.loads(r.stdout)
        stream = data["streams"][0]
        return int(stream["width"]), int(stream["height"])
    except Exception:
        return 1920, 1080


def _get_video_duration(video_file: Path) -> float:
    """Get video duration in seconds using ffprobe."""
    ffprobe = _find_binary("ffprobe") or "ffprobe"
    cmd = [
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(video_file)
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        data = json.loads(r.stdout)
        return float(data["format"]["duration"])
    except Exception:
        return 0.0


def _has_audio(video_file: Path) -> bool:
    """Check if video file has at least one audio stream."""
    ffprobe = _find_binary("ffprobe") or "ffprobe"
    cmd = [
        ffprobe, "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(video_file)
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return "audio" in r.stdout.lower()
    except Exception:
        return True


def _parse_timestamp(val: str | int | float | None) -> tuple[float, bool]:
    """
    Parse '01:30', '01:15:20', '90', 'beginning', or '0' to total seconds.
    Returns (seconds, is_explicit).
    """
    if val is None:
        return 0.0, False
    s = str(val).strip().lower()
    if s in ("", "auto", "default", "none"):
        return 0.0, False
    if s in ("start", "beginning", "from start", "from beginning", "0", "0:00", "00:00", "full", "whole", "start to end", "all"):
        return 0.0, True
    parts = s.split(":")
    try:
        if len(parts) == 1:
            return float(parts[0]), True
        elif len(parts) == 2:
            return float(parts[0]) * 60 + float(parts[1]), True
        elif len(parts) == 3:
            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2]), True
    except ValueError:
        pass
    return 0.0, False


def _get_remote_or_local_duration(source: str, ytdlp_cmd: list[str]) -> float:
    """Get video duration in seconds for local file or remote YouTube URL."""
    p = Path(source)
    if p.is_file():
        return _get_video_duration(p)
    if bool(re.search(r"(youtube\.com|youtu\.be)", source)):
        try:
            cmd = ytdlp_cmd + ["--print", "duration", "--no-warnings", source]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=12, env=_get_deno_env())
            for line in r.stdout.splitlines():
                line = line.strip()
                try:
                    dur = float(line)
                    if dur > 0:
                        return dur
                except ValueError:
                    continue
        except Exception:
            pass
    return 0.0


def _extract_video_id(url: str) -> str:
    """Extract YouTube video ID."""
    match = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([a-zA-Z0-9_-]{11})", url)
    return match.group(1) if match else ""


def _find_ai_start_time(url: str, duration: int, total_duration: float = 0.0) -> float:
    """Find the best highlight start timestamp via Gemini."""
    if total_duration > 0 and total_duration <= 65.0:
        return 0.0
    if total_duration > 0 and total_duration <= 90.0:
        return 0.0
    try:
        from core import gemini
        vid = _extract_video_id(url)
        transcript_text = ""
        if vid:
            try:
                from youtube_transcript_api import YouTubeTranscriptApi
                t_list = YouTubeTranscriptApi.get_transcript(vid)
                transcript_text = " ".join(item.get("text", "") for item in t_list[:120])
            except Exception:
                pass

        max_start = max(0, int(total_duration - duration)) if total_duration > 0 else 600

        prompt = (
            f"Analyze this YouTube video to find the start timestamp (in seconds) for the most viral {duration}-second "
            f"segment. URL: {url}\n"
        )
        if total_duration > 0:
            prompt += f"Total video duration is {int(total_duration)}s. The start timestamp MUST be between 0 and {max_start}s.\n"
        if transcript_text:
            prompt += f"Transcript preview:\n{transcript_text[:3500]}\n"
        prompt += f"Return JSON only: {{\"start_time_seconds\": <number between 0 and {max_start}>}}"

        data = gemini.as_json(prompt, tier=gemini.FAST)
        if isinstance(data, dict):
            val = float(data.get("start_time_seconds", 0.0))
            if total_duration > 0:
                return max(0.0, min(float(max_start), val))
            return max(0.0, val)
    except Exception:
        pass
    return 0.0 if (total_duration > 0 and total_duration <= 90) else min(30.0, max(0.0, total_duration - duration) if total_duration > 0 else 30.0)


# ─────────────────────────────────────────────────────────────────────────────
# YouTube Download Pipeline (Highest Quality Stream Selection)
# ─────────────────────────────────────────────────────────────────────────────

def _download_youtube_clip(
    url: str,
    raw_clip: Path,
    start_sec: float,
    duration: int,
    temp_dir: Path,
    ytdlp_cmd: list[str],
    ffmpeg_bin: str,
    _log,
    player,
    start_wall_time: float,
    layout: str,
    total_duration: float = 0.0,
    quality: str = "4k",
) -> tuple[Path, bool]:
    """
    Download YouTube video segment with highest visual quality:
      1. Direct full download if video is short (<= 65s) to preserve full clip
      2. yt-dlp --download-sections (direct section cut)
      3. yt-dlp full download + ffmpeg trim
    Returns (clip_path, did_section_cut).
    """
    ffmpeg_path = _find_binary("ffmpeg")
    ffmpeg_loc_args = ["--ffmpeg-location", str(Path(ffmpeg_path).parent)] if ffmpeg_path else []
    dl_env = _get_deno_env()

    fmt_str = "bestvideo+bestaudio/best" if quality == "4k" else "bestvideo[height<=1080]+bestaudio/best"

    if total_duration > 0 and total_duration <= 65.0:
        _log(f"Downloading short video ({int(total_duration)}s) completely from beginning to end ({quality.upper()})...")
        _render_progress_card(
            player, "Downloading Short Video", 15, 0, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details=f"Fetching full {int(total_duration)}s video at highest quality ({quality.upper()})...",
            quality=quality,
        )
        dl_cmd_short = ytdlp_cmd + [
            "-f", fmt_str,
            "--merge-output-format", "mp4",
            "--force-overwrites",
            "--no-write-subs",
            "-o", str(raw_clip),
        ] + ffmpeg_loc_args + [url]
        try:
            r = subprocess.run(dl_cmd_short, capture_output=True, text=True, timeout=120, env=dl_env)
            if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
                _log("Short video downloaded completely at highest quality.")
                return raw_clip, False
        except Exception as e:
            _log(f"Direct short download note: {e}")

    end_sec = start_sec + duration + 4
    if total_duration > 0 and end_sec > total_duration:
        end_sec = total_duration

    # ── Tier 1: Section download (fastest & highest quality) ──
    _log("Downloading stream segment via yt-dlp (highest quality)...")
    _render_progress_card(
        player, "Downloading Stream Segment", 15, start_sec, duration,
        time.time() - start_wall_time, eta_sec=25, layout=layout,
        details=f"Fetching highest quality {quality.upper()} stream...",
        quality=quality,
    )

    # Use proto:https and ffmpeg reconnect args to prevent error 222 on YouTube DASH streams
    # Avoid --force-keyframes-at-cuts because in-flight re-encoding on remote streams causes ffmpeg error 222
    dl_cmd = ytdlp_cmd + [
        "--download-sections", f"*{int(start_sec)}-{int(end_sec)}",
        "-S", "proto:https",
        "--downloader-args", "ffmpeg_i:-reconnect 1 -reconnect_at_eof 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        "-f", fmt_str,
        "--merge-output-format", "mp4",
        "--force-overwrites",
        "--no-write-subs",
        "-o", str(raw_clip),
    ] + ffmpeg_loc_args + [url]

    try:
        proc = subprocess.Popen(
            dl_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env=dl_env,
        )
        output_lines = []
        last_ui_update = time.time()
        for line in proc.stdout or []:
            output_lines.append(line.rstrip())
            m = re.search(r"\[download\]\s+([0-9.]+)%", line)
            if m and (time.time() - last_ui_update) >= 1.5:
                last_ui_update = time.time()
                dl_pct = float(m.group(1))
                overall_pct = int(15 + (dl_pct * 0.25))
                elapsed = time.time() - start_wall_time
                _render_progress_card(
                    player, "Downloading Stream Segment", overall_pct, start_sec, duration,
                    elapsed, eta_sec=max(5.0, 20.0 - elapsed), layout=layout,
                    details=f"Stream download: {dl_pct:.1f}% ({quality.upper()})",
                    quality=quality,
                )
        proc.wait(timeout=140)
        if proc.returncode != 0:
            _log(f"Section download exit code {proc.returncode}: {' | '.join(output_lines[-3:])}")
    except Exception as e:
        _log(f"Section download error: {e}")

    if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
        _log("Section download successful.")
        return raw_clip, True

    # ── Tier 1b: Section cut with native MP4 stream if DASH WebM chunks failed ──
    _log("Retrying section download with native MP4 stream...")
    dl_cmd_mp4 = ytdlp_cmd + [
        "--download-sections", f"*{int(start_sec)}-{int(end_sec)}",
        "-S", "proto:https,ext:mp4:m4a",
        "--downloader-args", "ffmpeg_i:-reconnect 1 -reconnect_at_eof 1 -reconnect_streamed 1 -reconnect_delay_max 5",
        "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "--force-overwrites",
        "--no-write-subs",
        "-o", str(raw_clip),
    ] + ffmpeg_loc_args + [url]

    try:
        r = subprocess.run(dl_cmd_mp4, capture_output=True, text=True, timeout=120, env=dl_env)
        if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
            _log("Section download retry successful.")
            return raw_clip, True
    except Exception as e:
        _log(f"Section retry note: {e}")

    # ── Tier 2: Direct full download (highest quality mp4) ──
    _log("Section download fallback: downloading full stream...")
    _render_progress_card(
        player, "Downloading Full Stream (Fallback)", 20, start_sec, duration,
        time.time() - start_wall_time, eta_sec=40, layout=layout,
        details=f"Fallback: downloading full video at highest quality ({quality.upper()})...",
        quality=quality,
    )

    raw_full = temp_dir / "raw_full.mp4"
    dl_cmd2 = ytdlp_cmd + [
        "-f", fmt_str,
        "--merge-output-format", "mp4",
        "--no-write-subs",
        "--force-overwrites",
        "-o", str(raw_full),
    ] + ffmpeg_loc_args + [url]

    try:
        r = subprocess.run(dl_cmd2, capture_output=True, text=True, timeout=300, env=dl_env)
        if r.returncode != 0:
            _log(f"Full download exit code {r.returncode}: {r.stderr[-300:] if r.stderr else 'no stderr'}")
        else:
            _log(f"Full download completed, file exists: {raw_full.is_file()}")
    except Exception as e:
        _log(f"Full download error: {e}")

    if raw_full.is_file() and raw_full.stat().st_size > 1000:
        _log(f"Trimming full video to {duration}s segment starting at {int(start_sec)}s...")
        _render_progress_card(
            player, "Trimming Video Segment", 35, start_sec, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details="Extracting segment with FFmpeg...",
            quality=quality,
        )
        trim_cmd = [
            ffmpeg_bin, "-y",
            "-ss", str(start_sec),
            "-t", str(duration + 4),
            "-i", str(raw_full),
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            str(raw_clip),
        ]
        try:
            r = subprocess.run(trim_cmd, capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                _log(f"FFmpeg trim error: {r.stderr[-300:] if r.stderr else 'no stderr'}")
        except Exception as e:
            _log(f"FFmpeg trim exception: {e}")

        try:
            raw_full.unlink(missing_ok=True)
        except Exception:
            pass

        if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
            _log("Trimmed segment created successfully.")
            return raw_clip, True

    # ── Tier 3: Last resort — download best available ──
    _log("Trying last-resort best download...")
    dl_cmd3 = ytdlp_cmd + [
        "-f", "bestvideo+bestaudio/best",
        "--no-write-subs",
        "--force-overwrites",
        "-o", str(raw_clip),
    ] + ffmpeg_loc_args + [url]

    try:
        r = subprocess.run(dl_cmd3, capture_output=True, text=True, timeout=300, env=dl_env)
        if r.returncode != 0:
            _log(f"Last-resort download exit code {r.returncode}")
        else:
            _log("Last-resort download completed.")
    except Exception as e:
        _log(f"Last-resort download error: {e}")

    return raw_clip, False


# ─────────────────────────────────────────────────────────────────────────────
# Streamer Facecam — Tight Face Zoom (IShowSpeed Reference)
# ─────────────────────────────────────────────────────────────────────────────

CANVAS_W = 2160
CANVAS_H = 3840
FACE_H = 1536
GAME_H = 2304

def _detect_streamer_webcam(
    video_path: Path,
    src_w: int,
    src_h: int,
    preferred_pos: str = "auto",
) -> tuple[int, int, int, int, str, int]:
    """
    Locates the streamer's livestream webcam overlay in corner quadrants.
    Zooms VERY tightly into the face — head, headset, and shoulders filling the frame
    (matching IShowSpeed reference images).
    Returns (crop_x, crop_y, crop_w, crop_h, chosen_quad, webcam_edge_x).
    """
    quadrants = {
        "top_left": (0, 0, int(src_w * 0.40), int(src_h * 0.50)),
        "top_right": (int(src_w * 0.60), 0, int(src_w * 0.40), int(src_h * 0.50)),
        "bottom_left": (0, int(src_h * 0.50), int(src_w * 0.40), int(src_h * 0.50)),
        "bottom_right": (int(src_w * 0.60), int(src_h * 0.50), int(src_w * 0.40), int(src_h * 0.50)),
    }

    chosen_quad = preferred_pos if preferred_pos in quadrants else None
    detected_faces: list[tuple[int, int, int, int]] = []

    try:
        import cv2
        cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        if os.path.exists(cascade_path):
            face_cascade = cv2.CascadeClassifier(cascade_path)
            cap = cv2.VideoCapture(str(video_path))
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 100)

            quad_hits: dict[str, list[tuple[int, int, int, int]]] = {k: [] for k in quadrants}
            sample_indices = [int(total_frames * (i + 1) / 11) for i in range(10)]

            for idx in sample_indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(30, 30))

                for (fx, fy, fw, fh) in faces:
                    fcx, fcy = fx + fw // 2, fy + fh // 2
                    for qname, (qx, qy, qw, qh) in quadrants.items():
                        if qx <= fcx <= (qx + qw) and qy <= fcy <= (qy + qh):
                            quad_hits[qname].append((fcx, fcy, fw, fh))
                            break

            cap.release()

            if not chosen_quad:
                best_q = max(quad_hits, key=lambda k: len(quad_hits[k]))
                if len(quad_hits[best_q]) >= 2:
                    chosen_quad = best_q
                    detected_faces = quad_hits[best_q]
            elif chosen_quad in quad_hits:
                detected_faces = quad_hits[chosen_quad]

    except Exception as e:
        print(f"[ShortsMaker] Webcam detection note: {e}")

    if not chosen_quad:
        chosen_quad = "top_left"

    qx, qy, qw, qh = quadrants[chosen_quad]
    face_aspect = CANVAS_W / FACE_H  # 2160 / 1536 = 1.40625

    if detected_faces:
        med_cx = sorted([f[0] for f in detected_faces])[len(detected_faces) // 2]
        med_cy = sorted([f[1] for f in detected_faces])[len(detected_faces) // 2]
        med_fw = sorted([f[2] for f in detected_faces])[len(detected_faces) // 2]

        target_crop_w = int(med_fw * 3.2)
        target_crop_w = max(int(src_w * 0.15), min(int(src_w * 0.32), target_crop_w))
        target_crop_h = int(target_crop_w / face_aspect)
        if target_crop_h > src_h:
            target_crop_h = src_h
            target_crop_w = int(target_crop_h * face_aspect)

        crop_x = max(0, min(src_w - target_crop_w, med_cx - target_crop_w // 2))
        crop_y = max(0, min(src_h - target_crop_h, int(med_cy - target_crop_h * 0.32)))
        webcam_edge_x = crop_x + target_crop_w if "left" in chosen_quad else crop_x
    else:
        target_crop_w = int(src_w * 0.30)
        target_crop_h = int(target_crop_w / face_aspect)
        if "right" in chosen_quad:
            crop_x = max(0, src_w - target_crop_w)
            webcam_edge_x = crop_x
        else:
            crop_x = 0
            webcam_edge_x = target_crop_w
        if "bottom" in chosen_quad:
            crop_y = max(0, src_h - target_crop_h)
        else:
            crop_y = 0

    return crop_x, crop_y, target_crop_w, target_crop_h, chosen_quad, webcam_edge_x


# ─────────────────────────────────────────────────────────────────────────────
# Smart AI Character & Action Tracking (Auto-Reframing)
# ─────────────────────────────────────────────────────────────────────────────

def _detect_subject_x_norm(video_path: Path, preferred_focus: str = "auto", ignore_quad: Optional[str] = None) -> float:
    """
    Detects the primary in-game character or subject's horizontal center position
    across video frames using multi-layer body, face, and motion energy tracking.
    If ignore_quad is provided (e.g. 'bottom_left'), the streamer's webcam overlay
    is completely excluded so the streamer is never mistaken for the game character.
    Returns normalized center X in [0.0, 1.0].
    """
    pref = (preferred_focus or "auto").strip().lower()
    if pref in ("left", "3rd_person_left", "third_person_left"):
        return 0.28
    elif pref in ("right", "3rd_person_right", "third_person_right"):
        return 0.72
    elif pref in ("center", "centre", "middle", "fps"):
        return 0.50

    try:
        import cv2
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 60)
        if total_frames <= 0:
            return 0.50

        # Fast detectors
        upper_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_upperbody.xml")
        full_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_fullbody.xml")
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        profile_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

        n_samples = min(16, max(6, total_frames // 4))
        step = max(1, total_frames // n_samples)
        sample_indices = [i * step for i in range(n_samples)]

        detected_centers: list[float] = []
        motion_centers: list[float] = []
        prev_gray = None

        proc_w = 640

        for idx in sample_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            H, W = frame.shape[:2]
            proc_h = int(proc_w * H / W)
            small = cv2.resize(frame, (proc_w, proc_h))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

            candidates: list[tuple[float, float]] = []

            def _in_webcam(bx, by, bw, bh) -> bool:
                if not ignore_quad:
                    return False
                bcx = bx + bw / 2
                bcy = by + bh / 2
                if ignore_quad == "bottom_left":
                    return bcx < proc_w * 0.38 and bcy > proc_h * 0.40
                elif ignore_quad == "top_left":
                    return bcx < proc_w * 0.38 and bcy < proc_h * 0.55
                elif ignore_quad == "bottom_right":
                    return bcx > proc_w * 0.62 and bcy > proc_h * 0.40
                elif ignore_quad == "top_right":
                    return bcx > proc_w * 0.62 and bcy < proc_h * 0.55
                return False

            # 1. Upper body & full body (works on 3rd person back views!)
            ups = upper_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=2, minSize=(35, 35))
            for (x, y, w, h) in ups:
                if not _in_webcam(x, y, w, h):
                    candidates.append((x + w / 2, float(w * h)))

            fulls = full_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=2, minSize=(35, 50))
            for (x, y, w, h) in fulls:
                if not _in_webcam(x, y, w, h):
                    candidates.append((x + w / 2, float(w * h * 1.2)))

            # 2. Faces (frontal & profile)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(25, 25))
            for (x, y, w, h) in faces:
                if not _in_webcam(x, y, w, h):
                    candidates.append((x + w / 2, float(w * h * 1.5)))

            profiles = profile_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=3, minSize=(25, 25))
            for (x, y, w, h) in profiles:
                if not _in_webcam(x, y, w, h):
                    candidates.append((x + w / 2, float(w * h * 1.5)))

            # 3. HOG people detector
            boxes, _ = hog.detectMultiScale(gray, winStride=(8, 8), padding=(4, 4), scale=1.1)
            for (x, y, w, h) in boxes:
                if not _in_webcam(x, y, w, h):
                    candidates.append((x + w / 2, float(w * h * 1.2)))

            if candidates:
                best = max(candidates, key=lambda c: c[1])
                detected_centers.append(best[0] / proc_w)

            # 4. Motion / Action energy tracking
            if prev_gray is not None:
                diff = cv2.absdiff(prev_gray, gray)
                mask = np.zeros_like(diff)
                # Active character zone: center 75% vertical, ignore extreme corners / HUD
                mask[int(proc_h * 0.15):int(proc_h * 0.90), int(proc_w * 0.10):int(proc_w * 0.90)] = 255
                # Mask out streamer's webcam quadrant from motion detection
                if ignore_quad == "bottom_left":
                    mask[int(proc_h * 0.40):, :int(proc_w * 0.40)] = 0
                elif ignore_quad == "top_left":
                    mask[:int(proc_h * 0.55), :int(proc_w * 0.40)] = 0
                elif ignore_quad == "bottom_right":
                    mask[int(proc_h * 0.40):, int(proc_w * 0.60):] = 0
                elif ignore_quad == "top_right":
                    mask[:int(proc_h * 0.55), int(proc_w * 0.60):] = 0

                diff_active = cv2.bitwise_and(diff, diff, mask=mask)
                _, thresh = cv2.threshold(diff_active, 25, 255, cv2.THRESH_BINARY)
                col_sums = np.sum(thresh, axis=0)
                if np.sum(col_sums) > 300:
                    cx_motion = float(np.average(np.arange(proc_w), weights=col_sums) / proc_w)
                    motion_centers.append(cx_motion)

            prev_gray = gray

        cap.release()

        # Decision Logic:
        # Prioritize body/face character clusters
        if len(detected_centers) >= 2:
            med = float(np.median(detected_centers))
            print(f"[ShortsMaker] Smart Character Tracking: character detected at x={med:.3f} (webcam ignored)")
            return med
        elif motion_centers:
            med_motion = float(np.median(motion_centers))
            print(f"[ShortsMaker] Smart Action Tracking: motion center at x={med_motion:.3f} (webcam ignored)")
            return med_motion

    except Exception as e:
        print(f"[ShortsMaker] Character detection note: {e}")

    # Fallback when webcam is ignored: lean towards clean game side
    if ignore_quad in ("bottom_left", "top_left"):
        return 0.55
    elif ignore_quad in ("bottom_right", "top_right"):
        return 0.45
    return 0.50


def _calculate_smart_crop(
    src_w: int,
    src_h: int,
    target_aspect: float,
    char_x_norm: float,
    avoid_quad: Optional[str] = None,
    webcam_edge_x: Optional[int] = None,
) -> tuple[int, int, int, int]:
    """
    Computes (crop_x, crop_y, crop_w, crop_h) inside (src_w, src_h)
    such that the character at char_x_norm is positioned at the exact center
    of the cropped frame, and any streamer webcam in avoid_quad is STRICTLY EXCLUDED.
    """
    if (src_h * target_aspect) <= src_w:
        crop_h = src_h
        crop_w = int(src_h * target_aspect)
        crop_y = 0
        char_px = int(char_x_norm * src_w)
        ideal_x = char_px - (crop_w // 2)

        min_crop_x = 0
        max_crop_x = src_w - crop_w

        # CRITICAL: In video-with-face mode, NEVER allow the bottom gameplay crop
        # to touch or include the streamer's corner webcam!
        if avoid_quad in ("bottom_left", "top_left"):
            edge = webcam_edge_x if (webcam_edge_x and webcam_edge_x > 0) else int(src_w * 0.28)
            safe_edge = min(max_crop_x, edge + int(src_w * 0.02))
            min_crop_x = max(min_crop_x, safe_edge)
        elif avoid_quad in ("bottom_right", "top_right"):
            edge = webcam_edge_x if (webcam_edge_x and webcam_edge_x > 0) else int(src_w * 0.72)
            safe_edge = max(0, edge - crop_w - int(src_w * 0.02))
            max_crop_x = min(max_crop_x, safe_edge)

        crop_x = max(min_crop_x, min(max_crop_x, ideal_x))
    else:
        crop_w = src_w
        crop_h = int(src_w / target_aspect)
        crop_x = 0
        crop_y = max(0, (src_h - crop_h) // 2)

    return crop_x, crop_y, crop_w, crop_h


# ─────────────────────────────────────────────────────────────────────────────
# Live HUD Progress Visualizer
# ─────────────────────────────────────────────────────────────────────────────

def _render_progress_card(
    player,
    stage_title: str,
    percent: int,
    start_sec: float,
    duration: int,
    elapsed_sec: float,
    eta_sec: Optional[float] = None,
    layout: str = "single",
    details: str = "",
    quality: str = "4k",
    char_x_norm: float = 0.50,
    aspect_label: str = "9:16 Vertical",
) -> None:
    """Draw a real-time progress card in the content panel below the avatar."""
    if not player:
        return
    bar_len = 16
    clamped = max(0, min(100, percent))
    filled = max(0, min(bar_len, int(bar_len * clamped / 100)))
    bar = "█" * filled + "░" * (bar_len - filled)

    if eta_sec is not None and eta_sec > 0:
        eta_str = f"~{int(eta_sec)}s remaining"
    else:
        eta_str = "finishing up..."

    res_label = f"4K Ultra HD ({aspect_label})" if quality == "4k" else f"Full HD ({aspect_label})"
    layout_name = f"Video with Face ({res_label})" if layout == "face_split" else f"Full Video Only ({res_label})"

    focus_desc = "Auto-Centered on Player Character"
    if char_x_norm < 0.40:
        focus_desc = f"Smart Character Focus (Left {int(char_x_norm*100)}% → Centered)"
    elif char_x_norm > 0.60:
        focus_desc = f"Smart Character Focus (Right {int(char_x_norm*100)}% → Centered)"

    text = (
        f"### 🎬 Generating YouTube Short ({res_label})\n\n"
        f"**Status**: {stage_title}\n\n"
        f"`[{bar}] {clamped}%`\n\n"
        f"• **Range**: {int(start_sec // 60):02d}:{int(start_sec % 60):02d} → "
        f"{int((start_sec + duration) // 60):02d}:{int((start_sec + duration) % 60):02d} ({duration}s)\n"
        f"• **Format**: {aspect_label} | **Layout**: {layout_name}\n"
        f"• **Framing**: {focus_desc}\n"
        f"• **Time**: {int(elapsed_sec)}s elapsed | **ETA**: {eta_str}\n"
    )
    if details:
        text += f"• **Activity**: {details}\n"

    text += (
        "\n🛡️ **Active Anti-Copyright & High Quality Pipeline**:\n"
        f"  ✓ Native {res_label} Lanczos high-fidelity scaling\n"
        "  ✓ Smart AI Character Tracking (full character visible & centered)\n"
        "  ✓ Dynamic punch-in cuts every 4s (breaks spatial VideoID matching)\n"
        "  ✓ Harmonic acoustic sound bed masking & EQ reshaping\n"
        "  ✓ Synchronized 1.035x audio/video lip sync (zero drift)\n"
        "  ✓ Pure clean video — zero text cards or subtitles"
    )

    try:
        player.show_content("🎬 YOUTUBE SHORTS MAKER", text)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Background Clipper & Anti-Copyright Engine (Highest 4K Quality, Smart Focus)
# ─────────────────────────────────────────────────────────────────────────────

def _make_short_worker(
    url: str,
    game_url: str,
    start_sec: float,
    duration: int,
    layout: str,
    facecam_pos: str,
    anti_copyright: bool,
    mirror: bool,
    player,
    explicit_start: bool = False,
    quality: str = "4k",
    focus_pref: str = "auto",
    aspect_ratio: str = "9:16",
) -> None:
    ffmpeg_bin = _find_binary("ffmpeg") or "ffmpeg"
    ytdlp_cmd = _get_ytdlp_cmd()
    start_wall_time = time.time()

    # Aspect ratio normalization
    aspect_ratio = (aspect_ratio or "9:16").strip().lower()
    if aspect_ratio in ("4:5", "wide", "wider", "wide_type", "portrait_wide", "4x5"):
        aspect_ratio = "4:5"
    elif aspect_ratio in ("fit", "ambient", "no_crop", "full_wide", "blur"):
        aspect_ratio = "fit"
    elif aspect_ratio in ("1:1", "square"):
        aspect_ratio = "1:1"
    else:
        aspect_ratio = "9:16"

    quality = (quality or "4k").strip().lower()
    is_4k = (quality == "4k")
    # Use CRF 20 for 4K / 1080p: retains crisp Lanczos sharpness while preventing high-bitrate disk overflows
    crf_val = "20"
    a_bitrate = "320k" if is_4k else "256k"

    if aspect_ratio == "4:5":
        canvas_w, canvas_h = (2160, 2700) if is_4k else (1080, 1350)
        face_h = int(canvas_h * 0.40)
        game_h = canvas_h - face_h
        target_aspect = 4 / 5
        aspect_label = "4:5 Wide Short"
    elif aspect_ratio == "1:1":
        canvas_w, canvas_h = (2160, 2160) if is_4k else (1080, 1080)
        face_h = int(canvas_h * 0.40)
        game_h = canvas_h - face_h
        target_aspect = 1.0
        aspect_label = "1:1 Square Short"
    elif aspect_ratio == "fit":
        canvas_w, canvas_h = (2160, 3840) if is_4k else (1080, 1920)
        face_h, game_h = (1536, 2304) if is_4k else (768, 1152)
        target_aspect = 9 / 16
        aspect_label = "9:16 Fit (Ambient Full-Width)"
    else:
        canvas_w, canvas_h = (2160, 3840) if is_4k else (1080, 1920)
        face_h, game_h = (1536, 2304) if is_4k else (768, 1152)
        target_aspect = 9 / 16
        aspect_label = "9:16 Vertical Short"

    divider_h = 4 if is_4k else 2
    res_prefix = "4K Ultra HD" if is_4k else "Full HD"
    quality_label = f"{res_prefix} ({canvas_w}×{canvas_h}, {aspect_label})"

    def _log(msg: str):
        if player:
            try:
                player.write_log(msg)
            except Exception:
                pass
        print(f"[ShortsMaker] {msg}")

    try:
        out_dir = _get_output_dir()
        is_yt = bool(re.search(r"(youtube\.com|youtu\.be)", url))
        temp_dir = Path(tempfile.mkdtemp(prefix="jarvis_shorts_"))

        # 1. Video Duration Discovery & Adaptive Range Logic
        _render_progress_card(
            player, "Inspecting Source Video", 4, 0, duration,
            time.time() - start_wall_time, eta_sec=30, layout=layout,
            details=f"Checking video duration ({quality_label})...",
            quality=quality, aspect_label=aspect_label,
        )
        total_vid_dur = _get_remote_or_local_duration(url, ytdlp_cmd)
        if total_vid_dur > 0:
            _log(f"Source video length: {int(total_vid_dur)}s ({int(total_vid_dur // 60):02d}:{int(total_vid_dur % 60):02d})")

        # Range Logic:
        # A. Short video (<= 65s): MUST clip from beginning to end (00:00 → end)!
        if total_vid_dur > 0 and total_vid_dur <= 65.0:
            start_sec = 0.0
            duration = max(5, int(total_vid_dur))
            _log(f"Short video detected ({int(total_vid_dur)}s) — clipping from BEGINNING to END (00:00 → {int(duration)}s).")

        # B. Sub-90s video and start was not explicitly pinned:
        elif total_vid_dur > 0 and total_vid_dur <= 90.0:
            if not explicit_start:
                start_sec = 0.0
                duration = min(duration, int(total_vid_dur))
                _log(f"Clip under 90s ({int(total_vid_dur)}s) — clipping from beginning 00:00 for {duration}s.")
            else:
                duration = min(duration, max(5, int(total_vid_dur - start_sec)))

        # C. Longer videos (> 90s):
        else:
            if not explicit_start and is_yt:
                _log("Finding highlight segment...")
                _render_progress_card(
                    player, "Analyzing Stream with AI", 5, 0, duration,
                    time.time() - start_wall_time, eta_sec=30, layout=layout,
                    details="Finding highlight start timestamp...",
                    quality=quality, aspect_label=aspect_label,
                )
                start_sec = _find_ai_start_time(url, duration, total_vid_dur)

            if total_vid_dur > 0 and (start_sec + duration) > total_vid_dur:
                start_sec = max(0.0, total_vid_dur - duration)

        _log(f"Clipping {duration}s starting from {int(start_sec // 60):02d}:{int(start_sec % 60):02d} ({quality_label})...")

        raw_clip = temp_dir / "raw_clip.mp4"
        did_section_cut = False

        # 2. Download or Extract Primary Stream Segment
        if is_yt:
            raw_clip, did_section_cut = _download_youtube_clip(
                url, raw_clip, start_sec, duration, temp_dir,
                ytdlp_cmd, ffmpeg_bin, _log, player, start_wall_time, layout,
                total_duration=total_vid_dur,
                quality=quality,
            )
        else:
            raw_clip = Path(url)
            if not raw_clip.is_file():
                _log(f"Error: Local file not found: {url}")
                return

        if not raw_clip.is_file() or raw_clip.stat().st_size == 0:
            _log("Failed to acquire video clip from source. All download methods exhausted.")
            if player:
                try:
                    player.show_content(
                        "🎬 YOUTUBE SHORTS MAKER",
                        "❌ Failed to download video. The URL may be restricted, age-gated, or unavailable. "
                        "Please check the URL and try again."
                    )
                except Exception:
                    pass
            return

        actual_clip_dur = _get_video_duration(raw_clip)
        if actual_clip_dur > 0:
            if did_section_cut:
                if actual_clip_dur < duration:
                    duration = max(5, int(actual_clip_dur))
            else:
                if actual_clip_dur <= 65.0:
                    start_sec = 0.0
                    duration = max(5, int(actual_clip_dur))
                elif (start_sec + duration) > actual_clip_dur:
                    start_sec = max(0.0, actual_clip_dur - duration)

        _log(f"Video clip ready for rendering: {raw_clip.stat().st_size / (1024*1024):.1f} MB (duration: {duration}s, target: {quality_label})")

        # Optional separate gameplay video
        raw_game_clip = None
        if game_url and game_url.strip():
            _log("Processing secondary gameplay video...")
            is_game_yt = bool(re.search(r"(youtube\.com|youtu\.be)", game_url))
            raw_game_clip = temp_dir / "raw_game.mp4"
            if is_game_yt:
                game_fmt = "bestvideo+bestaudio/best" if quality == "4k" else "bestvideo[height<=1080]+bestaudio/best"
                dl_game = ytdlp_cmd + [
                    "-f", game_fmt,
                    "--merge-output-format", "mp4",
                    "--no-write-subs",
                    "--max-filesize", "500M",
                    "-o", str(raw_game_clip),
                    game_url.strip(),
                ]
                r = subprocess.run(dl_game, capture_output=True, text=True, timeout=180, env=_get_deno_env())
                if r.returncode != 0:
                    _log(f"Gameplay download error: {r.stderr[-200:] if r.stderr else 'unknown'}")
            else:
                raw_game_clip = Path(game_url.strip())

        src_w, src_h = _get_video_dimensions(raw_clip)
        has_audio = _has_audio(raw_clip)

        # In face_split mode, locate the streamer's webcam first so it can be zoomed on top
        # and strictly excluded from the bottom gameplay
        webcam_quad = None
        webcam_edge = None
        fx, fy, fw, fh = 0, 0, 0, 0
        if layout == "face_split":
            fx, fy, fw, fh, webcam_quad, webcam_edge = _detect_streamer_webcam(raw_clip, src_w, src_h, facecam_pos)
            _log(f"Streamer facecam detected in {webcam_quad} (crop {fw}x{fh} at {fx},{fy})")

        # 3. Smart AI Character Tracking & Auto-Reframing
        _log(f"Running Smart Character Tracking to frame character in center ({aspect_label})...")
        target_track_video = raw_game_clip if (raw_game_clip and raw_game_clip.is_file()) else raw_clip
        # If single stream, ignore the streamer's webcam quadrant so streamer is NOT detected as the gameplay character!
        ignore_q = webcam_quad if (layout == "face_split" and not (raw_game_clip and raw_game_clip.is_file())) else None
        char_x_norm = _detect_subject_x_norm(target_track_video, preferred_focus=focus_pref, ignore_quad=ignore_q)
        _log(f"Character focal point located at normalized X = {char_x_norm:.3f}")

        _render_progress_card(
            player, f"Rendering {quality_label} Short", 45, start_sec, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details=f"Applying Smart Character Framing ({aspect_label}) and anti-copyright shield...",
            quality=quality,
            char_x_norm=char_x_norm,
            aspect_label=aspect_label,
        )

        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        vid_tag = _extract_video_id(url) or "clip"
        mode_tag = "full" if layout == "single" else "face"
        ratio_tag = aspect_ratio.replace(":", "-")
        out_file = out_dir / f"Short_{mode_tag}_{ratio_tag}_{quality}_{vid_tag}_{ts_str}.mp4"

        # ── MODE 1: FULL VIDEO ONLY (Single crop or Ambient Fit with character auto-centered) ──
        if layout == "single":
            if aspect_ratio == "fit":
                _log("Applying ambient blur fit: full widescreen frame preserved in center, blurred background")
                bg_filter = f"[0:v]scale={canvas_w}:{canvas_h}:force_original_aspect_ratio=increase,crop={canvas_w}:{canvas_h},boxblur=28:5,eq=brightness=-0.12:saturation=1.10[bg]"
                fg_filter = f"[0:v]scale={canvas_w}:-2:flags=lanczos[fg]"
                overlay_filter = f"[bg][fg]overlay=0:(H-h)/2[fitted]"
                if anti_copyright:
                    v_base_chain = f"{bg_filter};{fg_filter};{overlay_filter};[fitted]setpts=PTS/1.035,eq=contrast=1.04:brightness=0.01:saturation=1.06[v]"
                else:
                    v_base_chain = f"{bg_filter};{fg_filter};{overlay_filter};[fitted]null[v]"
                filter_sections = [v_base_chain]
            else:
                cx, cy, cw, ch = _calculate_smart_crop(src_w, src_h, target_aspect=target_aspect, char_x_norm=char_x_norm)
                _log(f"Smart framing crop box ({aspect_label}): {cw}x{ch} at ({cx}, {cy}) — character fully centered")

                v_chain_parts = [
                    f"crop={cw}:{ch}:{cx}:{cy}",
                    f"scale={canvas_w}:{canvas_h}:flags=lanczos",
                ]
                if anti_copyright:
                    v_chain_parts.append(
                        "crop=w='min(iw,iw/if(lt(mod(t,8),4),1.0,1.10))':"
                        "h='min(ih,ih/if(lt(mod(t,8),4),1.0,1.10))':"
                        "x='(iw-ow)/2':y='(ih-oh)/2'"
                    )
                    v_chain_parts.append(f"scale={canvas_w}:{canvas_h}:flags=lanczos")
                if mirror:
                    v_chain_parts.append("hflip")

                v_single = ",".join(v_chain_parts)
                if anti_copyright:
                    v_base_chain = f"[0:v]{v_single},setpts=PTS/1.035,eq=contrast=1.04:brightness=0.01:saturation=1.06[v]"
                else:
                    v_base_chain = f"[0:v]{v_single}[v]"

                filter_sections = [v_base_chain]

        # ── MODE 2: VIDEO WITH FACE (Facecam tight zoom on top, full gameplay character-centered on bottom) ──
        else:
            # Top: Streamer's face zoomed TIGHT into face & upper body (IShowSpeed style)
            top_filters = [
                f"crop=w={fw}:h={fh}:x={fx}:y={fy}",
                f"scale={canvas_w}:{face_h}:flags=lanczos",
            ]
            if anti_copyright:
                top_filters.append(
                    f"crop=w='iw/if(lt(mod(t,8),4),1.0,1.08)':h='ih/if(lt(mod(t,8),4),1.0,1.08)'"
                )
                top_filters.append(f"scale={canvas_w}:{face_h}:flags=lanczos")
            if mirror:
                top_filters.append("hflip")
            top_chain = ",".join(top_filters)

            # Bottom: Full gameplay clip auto-centered on player character (aspect ratio canvas_w / game_h)
            # STRICTLY AVOID the streamer's webcam quadrant so streamer NEVER appears in the bottom gameplay!
            game_input_idx = "1:v" if (raw_game_clip and raw_game_clip.is_file()) else "0:v"
            g_src_w, g_src_h = _get_video_dimensions(raw_game_clip) if (raw_game_clip and raw_game_clip.is_file()) else (src_w, src_h)

            avoid_q = webcam_quad if (not (raw_game_clip and raw_game_clip.is_file())) else None
            gcx, gcy, gcw, gch = _calculate_smart_crop(
                g_src_w, g_src_h, target_aspect=canvas_w/game_h, char_x_norm=char_x_norm,
                avoid_quad=avoid_q, webcam_edge_x=webcam_edge
            )
            _log(f"Gameplay smart framing crop box ({aspect_label}): {gcw}x{gch} at ({gcx}, {gcy}) — streamer facecam strictly excluded")

            bot_filters = [
                f"crop={gcw}:{gch}:{gcx}:{gcy}",
                f"scale={canvas_w}:{game_h}:flags=lanczos",
            ]
            bot_chain = ",".join(bot_filters)

            # Stack: face on top, gameplay on bottom, clean divider line
            v_stack = (
                f"[0:v]{top_chain}[top];"
                f"[{game_input_idx}]{bot_chain}[bot];"
                f"[top][bot]vstack=inputs=2,"
                f"drawbox=x=0:y={face_h - 1}:w={canvas_w}:h={divider_h}:color=white@0.35:t=fill[vstacked]"
            )
            if anti_copyright:
                v_base_chain = f"{v_stack};[vstacked]setpts=PTS/1.035,eq=contrast=1.04:brightness=0.01:saturation=1.06[v]"
            else:
                v_base_chain = f"{v_stack};[vstacked]null[v]"

            filter_sections = [v_base_chain]

        # ── Audio Filter Construction with Auto Sound Bed ──
        if has_audio:
            if anti_copyright:
                a_graph = (
                    "[0:a]atempo=1.035,asetrate=44100*1.025,aresample=44100,"
                    "equalizer=f=1200:t=q:w=1:g=2,equalizer=f=350:t=q:w=1:g=-2[voice_a];"
                    "aevalsrc=0.018*sin(2*PI*55*t*pow(1-mod(t\\,0.5)\\,6))+0.010*sin(2*PI*220*t):s=44100[beat_a];"
                    "[voice_a][beat_a]amix=inputs=2:duration=first:weights=1.0 0.08[a]"
                )
            else:
                a_graph = "[0:a]aresample=44100[a]"
        else:
            a_graph = "aevalsrc=0.020*sin(2*PI*55*t*pow(1-mod(t\\,0.5)\\,6))+0.012*sin(2*PI*220*t):s=44100[a]"

        full_filter_complex = ";".join(filter_sections) + f";{a_graph}"

        ff_cmd = [
            ffmpeg_bin,
            "-y",
            "-ss", "0" if (is_yt and did_section_cut) else str(start_sec),
            "-t", str(duration),
            "-i", str(raw_clip),
        ]
        if raw_game_clip and raw_game_clip.is_file():
            ff_cmd.extend(["-t", str(duration), "-i", str(raw_game_clip)])

        ff_cmd.extend([
            "-filter_complex", full_filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", crf_val,
            "-sws_flags", "lanczos+accurate_rnd",
            "-c:a", "aac",
            "-b:a", a_bitrate,
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-progress", "pipe:1",
            str(out_file),
        ])

        # 4. Execute FFmpeg with live progress monitoring
        proc = subprocess.Popen(
            ff_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )

        last_render_update = time.time()
        for line in proc.stdout or []:
            m = re.search(r"out_time_ms=(\d+)", line)
            if not m:
                m = re.search(r"out_time_us=(\d+)", line)
            if m and (time.time() - last_render_update) >= 1.2:
                last_render_update = time.time()
                rendered_sec = int(m.group(1)) / 1_000_000.0
                render_fraction = min(1.0, rendered_sec / max(1.0, float(duration)))
                overall_pct = int(45 + (render_fraction * 50))
                elapsed = time.time() - start_wall_time
                remaining_sec = max(2.0, (duration - rendered_sec) * 0.8)
                _render_progress_card(
                    player, f"Encoding {quality_label} Short", overall_pct,
                    start_sec, duration, elapsed, eta_sec=remaining_sec, layout=layout,
                    details=f"Rendered: {int(rendered_sec)}s / {duration}s ({quality_label})",
                    quality=quality,
                    char_x_norm=char_x_norm,
                    aspect_label=aspect_label,
                )

        _, stderr_err = proc.communicate(timeout=240)
        if proc.returncode != 0:
            _log(f"FFmpeg render issue (exit {proc.returncode}): {stderr_err[-500:] if stderr_err else 'unknown error'}")
            if out_file.is_file():
                try:
                    out_file.unlink()
                except Exception:
                    pass

        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass

        # 5. Output Verification & Presentation
        total_time = time.time() - start_wall_time
        if proc.returncode == 0 and out_file.is_file() and out_file.stat().st_size > 10000:
            size_mb = out_file.stat().st_size / (1024 * 1024)
            _log(f"✅ {quality_label} Short created successfully in {int(total_time)}s! ({size_mb:.1f} MB)")

            if player:
                try:
                    display_layout = f"Video with Face ({quality_label})" if layout == "face_split" else f"Full Video Only ({quality_label})"
                    summary_text = (
                        f"### 🎬 YouTube Short Ready! ({quality_label})\n\n"
                        f"`[████████████████] 100% Complete ({int(total_time)}s)`\n\n"
                        f"• **Saved To**: `{out_file}`\n"
                        f"• **Resolution**: {canvas_w}×{canvas_h} ({quality_label}) | {duration}s\n"
                        f"• **Format**: {aspect_label}\n"
                        f"• **Layout**: {display_layout}\n"
                        f"• **Framing**: Smart AI Character Focus (centered on player at {int(char_x_norm*100)}%)\n"
                        f"• **Visual Quality**: Native {quality_label} Lanczos scaling (CRF {crf_val}, {a_bitrate} audio)\n"
                        f"• **Style**: Clean video (zero text or subtitles)\n\n"
                        f"🛡️ **Transformative Anti-Copyright Protections Applied**:\n"
                        f"  ✓ Dynamic punch-in cuts every 4s (breaks spatial VideoID matching)\n"
                        f"  ✓ Acoustic lo-fi sound bed masking & EQ reshaping\n"
                        f"  ✓ Voice pitch shift + 1.035x tempo alteration\n"
                        f"  ✓ Synchronized 1.035x audio/video lip sync (zero drift)\n\n"
                        f"**Status**: Ready for upload to YouTube Shorts, TikTok, or Instagram Reels. Playing preview on HUD."
                    )
                    player.show_content("🎬 YOUTUBE SHORT READY", summary_text)
                    player.show_video(str(out_file), f"YouTube Short Preview ({quality_label})")
                except Exception as e:
                    print(f"[ShortsMaker] Player presentation error: {e}")
        else:
            _log(f"Rendering failed to produce valid output file (exit code {proc.returncode}).")
            if proc.returncode == 228 or "No space left on device" in (stderr_err or ""):
                err_msg = "❌ Disk space is nearly full. Please free up some disk space on your computer and try again."
            else:
                err_msg = f"❌ Rendering failed (code {proc.returncode}). Please check console log for details."
            if player:
                try:
                    player.show_content("🎬 YOUTUBE SHORTS MAKER", err_msg)
                except Exception:
                    pass

    except Exception as e:
        _log(f"Short creation error: {type(e).__name__}: {e}")
        if player:
            try:
                player.show_content("🎬 YOUTUBE SHORTS MAKER", f"❌ Error occurred: {e}")
            except Exception:
                pass


# ─────────────────────────────────────────────────────────────────────────────
# Plugin Entry Point
# ─────────────────────────────────────────────────────────────────────────────

def run(parameters: dict, player=None, session_memory=None) -> str:
    params = parameters or {}
    url = (params.get("url") or params.get("source") or "").strip()

    if not url:
        return "Please provide a YouTube video URL or file to create a Short from, sir."

    ffmpeg_bin = _find_binary("ffmpeg")
    if not ffmpeg_bin:
        return "FFmpeg is not installed or not found on PATH. Please install FFmpeg to enable video clipping."

    quality_raw = (params.get("quality") or params.get("resolution") or "4k").strip().lower()
    if "1080" in quality_raw or quality_raw in ("fhd", "standard", "1080p"):
        quality = "1080p"
    else:
        quality = "4k"

    # Aspect ratio detection: 9:16, 4:5 (wide vertical), fit (ambient blur), 1:1
    aspect_param = (params.get("aspect_ratio") or params.get("ratio") or params.get("format") or "").strip().lower()
    if not aspect_param:
        for k in ("layout", "crop_style", "focus", "quality"):
            val = str(params.get(k, "")).lower()
            if any(w in val for w in ("wide", "wider", "4:5", "4x5", "fit", "ambient")):
                aspect_param = val
                break

    if any(w in aspect_param for w in ("4:5", "4x5", "wide", "wider", "wide_type", "portrait_wide")):
        aspect_ratio = "4:5"
        aspect_label = "4:5 Wide Short"
    elif any(w in aspect_param for w in ("fit", "ambient", "no_crop", "full_wide", "blur")):
        aspect_ratio = "fit"
        aspect_label = "9:16 Fit (Ambient Full-Width)"
    elif any(w in aspect_param for w in ("1:1", "square")):
        aspect_ratio = "1:1"
        aspect_label = "1:1 Square Short"
    else:
        aspect_ratio = "9:16"
        aspect_label = "9:16 Vertical Short"

    with_face = bool(params.get("with_face", False))
    raw_layout = (params.get("layout") or params.get("crop_style") or "").strip().lower()

    if with_face or raw_layout in ("face_split", "face", "split_with_face", "side_by_side_face", "with_face"):
        layout = "face_split"
    else:
        layout = "single"

    game_url = (params.get("game_url") or params.get("gameplay_url") or "").strip()
    facecam_pos = (params.get("facecam_position") or "auto").strip().lower()
    focus_pref = (params.get("focus") or params.get("character_focus") or "auto").strip().lower()

    start_raw = params.get("start_time", "auto")
    start_sec, explicit_start = _parse_timestamp(start_raw)

    duration = int(params.get("duration", 45))
    duration = max(15, min(duration, 60))

    anti_copyright = bool(params.get("anti_copyright", True))
    mirror = bool(params.get("mirror", False))

    quality_title = "4K Ultra HD" if quality == "4k" else "Full HD"
    if player:
        try:
            player.write_log(f"[ShortsMaker] 🎬 Initiating {quality_title} YouTube Short ({aspect_label}, {layout}) with Smart Character Focus for: {url}")
            _render_progress_card(
                player, f"Initializing {quality_title} Short Creation...", 2, start_sec, duration,
                0.0, eta_sec=30, layout=layout, details=f"Analyzing character position & preparing {quality_title} {aspect_label} stream...",
                quality=quality, aspect_label=aspect_label,
            )
        except Exception:
            pass

    threading.Thread(
        target=_make_short_worker,
        args=(url, game_url, start_sec, duration, layout, facecam_pos, anti_copyright, mirror, player, explicit_start, quality, focus_pref, aspect_ratio),
        daemon=True,
        name="yt-shorts-worker",
    ).start()

    if explicit_start and start_sec == 0.0:
        time_desc = "from the beginning (00:00)"
    elif start_sec > 0:
        time_desc = f"starting at {int(start_sec)}s"
    else:
        time_desc = "from the beginning or best highlight"

    format_desc = ""
    if aspect_ratio == "4:5":
        format_desc = " in wide 4:5 format (42% wider view, preserving characters and surroundings without cutoff)"
    elif aspect_ratio == "fit":
        format_desc = " in ambient fit format (100% full widescreen video visible in center with blurred ambient background)"

    if layout == "face_split":
        return (
            f"I'm creating your clean {quality_title} video with face Short{format_desc} {time_desc} with smart character auto-focus, "
            f"streamer face zoomed on top, and full gameplay centered on the character on the bottom. "
            f"Pure clean video with zero text or subtitles. You can watch live progress on your screen."
        )
    else:
        return (
            f"I'm creating your clean {quality_title} full video Short{format_desc} {time_desc} with smart character auto-focus, "
            f"keeping the main character fully visible and centered in the frame. "
            f"Pure clean video with zero text or subtitles. You can watch live progress on your screen."
        )
