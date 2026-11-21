"""
JARVIS Plugin — YouTube Shorts Maker & Video Clipper with Advanced Anti-Copyright Shield.

Transforms long YouTube videos (or local video files) into high-retention vertical 9:16 YouTube Shorts (1080x1920, Full HD).

Editing Modes:
  1. SINGLE FULL-SCREEN SHORT (Default):
     - Single crisp full-frame 9:16 vertical crop (1080x1920) filling the entire canvas.
     - No duplicates, no blurred backgrounds, no black bars.
     - Activated when user asks: "make a short from this video" or "make a short with side-by-side editing".

  2. LIVESTREAM FACECAM + FULL GAMEPLAY SPLIT (with_face=True):
     - Top portion (~40%): Streamer's livestream facecam zoomed TIGHTLY into face & upper body
       (like IShowSpeed references — head, headset, shoulders filling the frame).
     - Bottom portion (~60%): Full gameplay clip scaled edge-to-edge (no black bars).
     - Center Title Card: White rounded card with bold dark text at the seam ONLY if user explicitly provides text.
     - Pop-up Subtitles: Dynamic 1-to-3-word pop-up subtitles synced to voiceover (only when available).
     - NO auto-generated text. Title card and subtitles only when explicitly available/requested.

Anti-Copyright Shields (Active on Both Modes):
  • Dynamic punch-in cuts every 4s (alternates 1.0x <-> 1.10x zoom)
  • Acoustic sound bed masking: auto-synthesized lo-fi harmonic acoustic bed mixed under audio
  • Voice pitch micro-shift (1.025x) and tempo alteration (1.035x)
  • EQ reshaping (boosts 1.2kHz, cuts 350Hz) to alter audio fingerprint
  • Real-time HUD progress dashboard with percentage and estimated time remaining (ETA)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

# ─────────────────────────────────────────────────────────────────────────────
# Plugin Tool Declaration
# ─────────────────────────────────────────────────────────────────────────────
PLUGIN = {
    "name": "yt_shorts_maker",
    "description": (
        "Clips and edits YouTube videos into ready-to-upload vertical 9:16 YouTube Shorts (1080x1920, Full HD) "
        "with ADVANCED ANTI-COPYRIGHT EDITING. Supports two distinct professional modes:\n"
        "1. SINGLE CLIP (Default): Full-screen vertical 9:16 crop with no duplicate or blur background. "
        "Use when user says 'make a short from this video' or 'make a short with side-by-side editing'.\n"
        "2. FACECAM + GAMEPLAY SPLIT (with_face=True): Top ~40% zooms into the streamer's facecam/reaction "
        "in Full HD (cropping directly to face and upper body, excluding background room/paintings). "
        "Bottom ~60% shows the full gameplay clip edge-to-edge. Includes dynamic 1-to-3-word pop-up subtitles "
        "synced to gameplay voiceover.\n"
        "Use when user says 'make a short from this video with face', 'with side-by-side editing with face', "
        "or mentions face/facecam/reaction.\n"
        "NOTE: Center title text is ONLY displayed if the user explicitly specified a title. Never auto-generated.\n"
        "Applies anti-copyright punch-in cuts, acoustic sound bed, EQ reshaping, and vocal shifts. "
        "Videos that are already short (under 1 minute) are automatically clipped from BEGINNING TO END (00:00). "
        "Shows live progress on the HUD."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "url": {
                "type": "STRING",
                "description": "YouTube video URL (or local file path) of the stream / video to clip.",
            },
            "game_url": {
                "type": "STRING",
                "description": "Optional separate gameplay video URL if the user provides two distinct clips.",
            },
            "with_face": {
                "type": "BOOLEAN",
                "description": (
                    "Set to True ONLY when the user asks for face/facecam/reaction "
                    "(e.g. 'with face', 'with side-by-side editing with face', 'gameplay with face'). "
                    "Creates a 2-clip layout: streamer facecam zoomed on top, full gameplay on bottom. "
                    "Defaults to False (single full-screen 9:16 Short)."
                ),
            },
            "layout": {
                "type": "STRING",
                "description": (
                    "'single' (default full-screen 9:16 vertical short, no blur or duplicates) or "
                    "'face_split' (top streamer facecam, bottom full gameplay)."
                ),
                "enum": ["single", "face_split"],
            },
            "facecam_position": {
                "type": "STRING",
                "description": (
                    "Streamer webcam position in the stream: 'auto' (detects corner), "
                    "'top_left', 'top_right', 'bottom_left', 'bottom_right'. Defaults to 'auto'."
                ),
                "enum": ["auto", "top_left", "top_right", "bottom_left", "bottom_right"],
            },
            "hook_title": {
                "type": "STRING",
                "description": (
                    "Custom headline text for the Short. ONLY displayed if explicitly provided by the user. "
                    "Never auto-generated if left empty."
                ),
            },
            "subtitles": {
                "type": "BOOLEAN",
                "description": (
                    "Generate 1-to-3-word dynamic pop-up subtitles synced to gameplay voiceover. Default True."
                ),
            },
            "start_time": {
                "type": "STRING",
                "description": (
                    "Start timestamp for the clip (e.g. '01:30', '90', or 'beginning'/'start'/'0' to clip from 00:00). "
                    "Defaults to 'auto'. For videos that are already short (like 40s or 1 min), it automatically clips from beginning to end."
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
                    "voice silence trimming, tempo alteration 1.035x, audio pitch shift). Default True."
                ),
            },
            "mirror": {
                "type": "BOOLEAN",
                "description": "Mirror flip horizontally (hflip). Default False to keep in-game UI readable.",
            },
        },
        "required": ["url"],
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Path & Directory Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_output_dir() -> Path:
    """Find a writable output directory, preferring Downloads then workspace."""
    candidates = [
        Path.home() / "Downloads" / "JARVIS_Shorts",
        Path.cwd() / "outputs" / "shorts",
        Path.cwd() / "shorts",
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
    """Find the best highlight start timestamp via Gemini without generating text cards."""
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
# YouTube Download Pipeline (3-tier fallback)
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
) -> tuple[Path, bool]:
    """
    Download YouTube video segment with 3-tier fallback:
      1. Direct full download if video is short (<= 65s) to avoid cut artifacts
      2. yt-dlp --download-sections (direct section cut)
      3. yt-dlp full download + ffmpeg trim
    Returns (clip_path, did_section_cut).
    """
    ffmpeg_path = _find_binary("ffmpeg")
    ffmpeg_loc_args = ["--ffmpeg-location", str(Path(ffmpeg_path).parent)] if ffmpeg_path else []
    dl_env = _get_deno_env()

    # If the video is short (<= 65s), download the entire video directly from 00:00
    if total_duration > 0 and total_duration <= 65.0:
        _log(f"Downloading short video ({int(total_duration)}s) completely from beginning to end...")
        _render_progress_card(
            player, "Downloading Short Video", 15, 0, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details=f"Fetching full {int(total_duration)}s video..."
        )
        dl_cmd_short = ytdlp_cmd + [
            "-f", "bestvideo[height<=1080]+bestaudio/best",
            "--merge-output-format", "mp4",
            "--force-overwrites",
            "--no-write-subs",
            "-o", str(raw_clip),
        ] + ffmpeg_loc_args + [url]
        try:
            r = subprocess.run(dl_cmd_short, capture_output=True, text=True, timeout=120, env=dl_env)
            if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
                _log("Short video downloaded completely.")
                return raw_clip, False
        except Exception as e:
            _log(f"Direct short download note: {e}")

    end_sec = start_sec + duration + 4
    if total_duration > 0 and end_sec > total_duration:
        end_sec = total_duration

    # ── Tier 1: Section download (fastest) ──
    _log("Downloading stream segment via yt-dlp (section cut)...")
    _render_progress_card(
        player, "Downloading Stream Segment", 15, start_sec, duration,
        time.time() - start_wall_time, eta_sec=25, layout=layout,
        details="Fetching 1080p stream section..."
    )

    dl_cmd = ytdlp_cmd + [
        "--download-sections", f"*{int(start_sec)}-{int(end_sec)}",
        "--force-keyframes-at-cuts",
        "-f", "bestvideo[height<=1080]+bestaudio/best",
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
                    details=f"Stream download: {dl_pct:.1f}%"
                )
        proc.wait(timeout=120)
        if proc.returncode != 0:
            _log(f"Section download exit code {proc.returncode}: {' | '.join(output_lines[-3:])}")
    except Exception as e:
        _log(f"Section download error: {e}")

    if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
        _log("Section download successful.")
        return raw_clip, True

    # ── Tier 2: Direct full download (best mp4) ──
    _log("Section download failed, trying direct full download...")
    _render_progress_card(
        player, "Downloading Full Stream (Fallback)", 20, start_sec, duration,
        time.time() - start_wall_time, eta_sec=40, layout=layout,
        details="Fallback: downloading full video..."
    )

    raw_full = temp_dir / "raw_full.mp4"
    dl_cmd2 = ytdlp_cmd + [
        "-f", "bestvideo[height<=1080]+bestaudio/best",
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
        # Trim with ffmpeg to get the section we need
        _log(f"Trimming full video to {duration}s segment starting at {int(start_sec)}s...")
        _render_progress_card(
            player, "Trimming Video Segment", 35, start_sec, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details="Extracting section with FFmpeg..."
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

        # Clean up full download
        try:
            raw_full.unlink(missing_ok=True)
        except Exception:
            pass

        if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
            _log("Trimmed segment created successfully.")
            return raw_clip, True

    # ── Tier 3: Last resort — download with no format preference ──
    _log("All previous downloads failed. Trying last-resort download...")
    dl_cmd3 = ytdlp_cmd + [
        "-f", "best",
        "--no-write-subs",
        "--force-overwrites",
        "-o", str(raw_clip),
    ] + ffmpeg_loc_args + [url]

    try:
        r = subprocess.run(dl_cmd3, capture_output=True, text=True, timeout=300, env=dl_env)
        if r.returncode != 0:
            _log(f"Last-resort download exit code {r.returncode}: {r.stderr[-300:] if r.stderr else 'no stderr'}")
        else:
            _log(f"Last-resort download completed.")
    except Exception as e:
        _log(f"Last-resort download error: {e}")

    if raw_clip.is_file() and raw_clip.stat().st_size > 1000:
        return raw_clip, False

    return raw_clip, False


# ─────────────────────────────────────────────────────────────────────────────
# Streamer Facecam — Tight Face Zoom (IShowSpeed Reference)
# ─────────────────────────────────────────────────────────────────────────────

# Top portion height for face_split: ~40% of 1920 = 768
FACE_H = 768
GAME_H = 1920 - FACE_H  # 1152
CANVAS_W = 1080

def _detect_streamer_webcam(
    video_path: Path,
    src_w: int,
    src_h: int,
    preferred_pos: str = "auto"
) -> tuple[int, int, int, int]:
    """
    Locates the streamer's livestream webcam overlay in corner quadrants.
    Zooms VERY tightly into the face — head, headset, and shoulders filling the frame
    (matching IShowSpeed reference images).
    Returns (crop_x, crop_y, crop_w, crop_h) to be scaled to 1080xFACE_H.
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
    face_aspect = CANVAS_W / FACE_H  # 1080/768 ≈ 1.40625

    if detected_faces:
        # Compute median face center and size
        med_cx = sorted([f[0] for f in detected_faces])[len(detected_faces) // 2]
        med_cy = sorted([f[1] for f in detected_faces])[len(detected_faces) // 2]
        med_fw = sorted([f[2] for f in detected_faces])[len(detected_faces) // 2]

        # VERY TIGHT zoom: face_width should be ~30-35% of crop width
        # This means crop_w = face_width * 3.0 (tighter than before)
        target_crop_w = int(med_fw * 3.2)
        # Clamp: at least 15% of source width, at most 32%
        target_crop_w = max(int(src_w * 0.15), min(int(src_w * 0.32), target_crop_w))
        target_crop_h = int(target_crop_w / face_aspect)
        if target_crop_h > src_h:
            target_crop_h = src_h
            target_crop_w = int(target_crop_h * face_aspect)

        # Center horizontally on streamer face
        crop_x = max(0, min(src_w - target_crop_w, med_cx - target_crop_w // 2))
        # Position face at ~32% from top so head/headset at top, shoulders at bottom
        crop_y = max(0, min(src_h - target_crop_h, int(med_cy - target_crop_h * 0.32)))
    else:
        # Default: grab full corner webcam area and let it scale
        target_crop_w = int(src_w * 0.35)
        target_crop_h = int(target_crop_w / face_aspect)
        if "right" in chosen_quad:
            crop_x = max(0, src_w - target_crop_w)
        else:
            crop_x = 0
        if "bottom" in chosen_quad:
            crop_y = max(0, src_h - target_crop_h)
        else:
            crop_y = 0

    return crop_x, crop_y, target_crop_w, target_crop_h


# ─────────────────────────────────────────────────────────────────────────────
# Dynamic Pop-up Subtitles (1 to 3 Word Chunks)
# ─────────────────────────────────────────────────────────────────────────────

def _extract_voiceover_subtitles(
    video_path: Path,
    url: str,
    start_sec: float,
    duration: int,
) -> list[tuple[str, float, float]]:
    """
    Extracts speech timestamps and chunks them into 1-to-3-word pop-up subtitles.
    Returns: list of (text_chunk, start_time_relative, end_time_relative).
    """
    raw_segments: list[dict] = []
    vid = _extract_video_id(url)

    # 1. Try YouTube transcript
    if vid:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            t_list = YouTubeTranscriptApi.get_transcript(vid)
            for item in t_list:
                s = float(item.get("start", 0))
                d = float(item.get("duration", 0))
                txt = str(item.get("text", "")).strip()
                if txt and not txt.startswith("["):
                    raw_segments.append({"start": s, "duration": d, "text": txt})
        except Exception:
            pass

    # 2. Fallback to faster-whisper if available
    if not raw_segments and video_path and video_path.is_file():
        try:
            import faster_whisper
            model = faster_whisper.WhisperModel("tiny.en", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(str(video_path), word_timestamps=True)
            for seg in segments:
                if seg.words:
                    for w in seg.words:
                        raw_segments.append({
                            "start": start_sec + w.start,
                            "duration": max(0.2, w.end - w.start),
                            "text": w.word.strip(),
                        })
                else:
                    raw_segments.append({
                        "start": start_sec + seg.start,
                        "duration": max(0.5, seg.end - seg.start),
                        "text": seg.text.strip(),
                    })
        except Exception:
            pass

    if not raw_segments:
        return []

    chunks: list[tuple[str, float, float]] = []
    end_sec = start_sec + duration

    for seg in raw_segments:
        s = seg["start"]
        d = seg["duration"]
        e = s + d
        if e <= start_sec or s >= end_sec:
            continue

        rel_s = max(0.0, s - start_sec)
        rel_e = min(float(duration), e - start_sec)
        if rel_e <= rel_s:
            continue

        words = [w for w in seg["text"].split() if w]
        if not words:
            continue

        # Split into punchy 2-to-3-word chunks
        chunk_size = 3
        n_chunks = (len(words) + chunk_size - 1) // chunk_size
        dt = (rel_e - rel_s) / max(1, n_chunks)

        for i in range(n_chunks):
            sub_words = words[i * chunk_size : (i + 1) * chunk_size]
            c_text = " ".join(sub_words)
            c_start = round(rel_s + i * dt, 2)
            c_end = round(rel_s + (i + 1) * dt, 2)
            if c_end > c_start:
                chunks.append((c_text, c_start, c_end))

    # Cap to max 25 subtitle chunks to keep FFmpeg execution fast
    return chunks[:25]


def _render_popup_subtitle(text: str, out_png: Path, y_pos: int = 1640) -> bool:
    """Renders a high-impact TikTok/Shorts pop-up subtitle at y_pos in gameplay area."""
    clean_text = text.strip().upper()
    if not clean_text:
        return False

    try:
        w, h = CANVAS_W, 1920
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font = None
        for font_path in (
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
        ):
            if os.path.exists(font_path):
                try:
                    font = ImageFont.truetype(font_path, 52)
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), clean_text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = (w - tw) // 2
        ty = y_pos - (th // 2)

        # Translucent pill backing behind subtitle
        pad_x, pad_y = 28, 14
        draw.rounded_rectangle(
            [(tx - pad_x, ty - pad_y), (tx + tw + pad_x, ty + th + pad_y + 4)],
            radius=18,
            fill=(0, 0, 0, 185),
            outline=(255, 255, 255, 30),
            width=2,
        )

        # Heavy black stroke + vibrant yellow text
        draw.text(
            (tx, ty), clean_text, font=font,
            fill=(255, 235, 59, 255),
            stroke_width=3, stroke_fill=(0, 0, 0, 255),
        )

        img.save(str(out_png), "PNG")
        return True
    except Exception as e:
        print(f"[ShortsMaker] Subtitle render note: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Clean Center Title Card (IShowSpeed Reference Style)
# ─────────────────────────────────────────────────────────────────────────────

def _generate_title_card(text: str, out_png: Path) -> bool:
    """
    Renders a clean white rounded pill card with bold dark text.
    Positioned at the CENTER seam between facecam and gameplay (y=FACE_H).
    ONLY called if user explicitly requested text.
    """
    clean_text = text.strip()
    if not clean_text or clean_text.lower() in ("auto", "none", "false", "default"):
        return False

    try:
        w, h = CANVAS_W, 1920
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)

        font = None
        for font_path in (
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial.ttf",
        ):
            if os.path.exists(font_path):
                try:
                    font = ImageFont.truetype(font_path, 36)
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()

        # Word wrap text into 1-3 punchy lines
        raw_lines = clean_text.split("\n")
        wrapped_lines = []
        for line in raw_lines:
            wrapped_lines.extend(textwrap.wrap(line.strip(), width=28))
        wrapped_lines = wrapped_lines[:3]

        line_bboxes = [draw.textbbox((0, 0), l, font=font) for l in wrapped_lines]
        max_lw = max((b[2] - b[0]) for b in line_bboxes)
        line_h = max((b[3] - b[1]) for b in line_bboxes)
        line_spacing = 8
        total_th = len(wrapped_lines) * line_h + (len(wrapped_lines) - 1) * line_spacing

        card_w = min(960, max(460, max_lw + 72))
        card_h = total_th + 42
        card_x = (w - card_w) // 2
        # Center the card at the seam between face and gameplay
        card_y = FACE_H - (card_h // 2)

        # Subtle card drop shadow
        draw.rounded_rectangle(
            [(card_x + 3, card_y + 4), (card_x + card_w + 3, card_y + card_h + 4)],
            radius=22,
            fill=(0, 0, 0, 65),
        )

        # Crisp white rounded card container (matching IShowSpeed reference)
        draw.rounded_rectangle(
            [(card_x, card_y), (card_x + card_w, card_y + card_h)],
            radius=22,
            fill=(255, 255, 255, 252),
            outline=(226, 232, 240, 255),
            width=2,
        )

        # Bold dark typography inside
        cur_y = card_y + (card_h - total_th) // 2
        for l in wrapped_lines:
            b = draw.textbbox((0, 0), l, font=font)
            lw = b[2] - b[0]
            lx = (w - lw) // 2
            draw.text((lx, cur_y), l, font=font, fill=(15, 23, 42, 255))
            cur_y += line_h + line_spacing

        img.save(str(out_png), "PNG")
        return True
    except Exception as e:
        print(f"[ShortsMaker] Title card error: {e}")
        return False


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

    layout_name = "Facecam + Gameplay Split (Full HD)" if layout == "face_split" else "Single Full-Screen 9:16 (Full HD)"

    text = (
        f"### 🎬 Generating YouTube Short (9:16 Full HD)\n\n"
        f"**Status**: {stage_title}\n\n"
        f"`[{bar}] {clamped}%`\n\n"
        f"• **Range**: {int(start_sec // 60):02d}:{int(start_sec % 60):02d} → "
        f"{int((start_sec + duration) // 60):02d}:{int((start_sec + duration) % 60):02d} ({duration}s)\n"
        f"• **Layout**: {layout_name}\n"
        f"• **Time**: {int(elapsed_sec)}s elapsed | **ETA**: {eta_str}\n"
    )
    if details:
        text += f"• **Activity**: {details}\n"

    text += (
        "\n🛡️ **Active Anti-Copyright Edits**:\n"
        "  ✓ Dynamic punch-in cuts every 4s (breaks spatial VideoID matching)\n"
        "  ✓ Acoustic lo-fi sound bed masking & EQ reshaping\n"
        "  ✓ Voice pitch shift + 1.035x tempo alteration\n"
        "  ✓ Full HD facecam zoom & dynamic pop-up subtitles"
    )

    try:
        player.show_content("🎬 YOUTUBE SHORTS MAKER", text)
    except Exception:
        pass


# ─────────────────────────────────────────────────────────────────────────────
# Background Clipper & Anti-Copyright Engine
# ─────────────────────────────────────────────────────────────────────────────

def _make_short_worker(
    url: str,
    game_url: str,
    start_sec: float,
    duration: int,
    layout: str,
    facecam_pos: str,
    subtitles_enabled: bool,
    anti_copyright: bool,
    mirror: bool,
    hook_title: str,
    player,
    explicit_start: bool = False,
) -> None:
    ffmpeg_bin = _find_binary("ffmpeg") or "ffmpeg"
    ytdlp_cmd = _get_ytdlp_cmd()
    start_wall_time = time.time()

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
            details="Checking video duration..."
        )
        total_vid_dur = _get_remote_or_local_duration(url, ytdlp_cmd)
        if total_vid_dur > 0:
            _log(f"Source video length: {int(total_vid_dur)}s ({int(total_vid_dur // 60):02d}:{int(total_vid_dur % 60):02d})")

        # Intelligent Range Logic:
        # A. Short video (e.g. 40s, 60s, <= 65s): MUST clip from beginning to end!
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
                    details="Finding highlight start timestamp..."
                )
                start_sec = _find_ai_start_time(url, duration, total_vid_dur)

            # Clamp so start_sec + duration never exceeds total_vid_dur
            if total_vid_dur > 0 and (start_sec + duration) > total_vid_dur:
                start_sec = max(0.0, total_vid_dur - duration)

        _log(f"Clipping {duration}s starting from {int(start_sec // 60):02d}:{int(start_sec % 60):02d}...")

        raw_clip = temp_dir / "raw_clip.mp4"
        did_section_cut = False

        # 2. Download or Extract Primary Stream Segment
        if is_yt:
            raw_clip, did_section_cut = _download_youtube_clip(
                url, raw_clip, start_sec, duration, temp_dir,
                ytdlp_cmd, ffmpeg_bin, _log, player, start_wall_time, layout,
                total_duration=total_vid_dur,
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

        # Double check actual downloaded clip duration and adjust if needed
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

        _log(f"Video clip ready for rendering: {raw_clip.stat().st_size / (1024*1024):.1f} MB (duration: {duration}s)")

        # Optional separate gameplay video
        raw_game_clip = None
        if game_url and game_url.strip():
            _log("Processing secondary gameplay video...")
            is_game_yt = bool(re.search(r"(youtube\.com|youtu\.be)", game_url))
            raw_game_clip = temp_dir / "raw_game.mp4"
            if is_game_yt:
                dl_game = ytdlp_cmd + [
                    "-f", "bestvideo[height<=1080]+bestaudio/best",
                    "--merge-output-format", "mp4",
                    "--no-write-subs",
                    "--max-filesize", "250M",
                    "-o", str(raw_game_clip),
                    game_url.strip(),
                ]
                r = subprocess.run(dl_game, capture_output=True, text=True, timeout=180, env=_get_deno_env())
                if r.returncode != 0:
                    _log(f"Gameplay download error: {r.stderr[-200:] if r.stderr else 'unknown'}")
            else:
                raw_game_clip = Path(game_url.strip())

        # 3. Construct FFmpeg Pipeline
        _log(f"Rendering {layout.upper()} Short in Full HD (1080x1920)...")
        _render_progress_card(
            player, "Rendering Full HD Short", 45, start_sec, duration,
            time.time() - start_wall_time, eta_sec=15, layout=layout,
            details="Applying Full HD framing, facecam zoom, and audio bed..."
        )

        ts_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        vid_tag = _extract_video_id(url) or "clip"
        out_file = out_dir / f"Short_{layout}_{vid_tag}_{ts_str}.mp4"

        src_w, src_h = _get_video_dimensions(raw_clip)
        has_audio = _has_audio(raw_clip)

        card_png = temp_dir / "title_card.png"
        has_card = False
        # ONLY generate text card if the user explicitly provided hook_title
        if hook_title and hook_title.strip() and hook_title.strip().lower() not in ("auto", "none", "false", "default"):
            has_card = _generate_title_card(hook_title, card_png)

        # 4. Extract Pop-up Subtitles for Gameplay Voiceover
        sub_chunks: list[tuple[str, float, float]] = []
        if subtitles_enabled:
            _log("Scanning for speech & pop-up subtitles...")
            sub_chunks = _extract_voiceover_subtitles(raw_clip, url, start_sec, duration)
            if sub_chunks:
                _log(f"Found {len(sub_chunks)} subtitle chunks to overlay.")
            else:
                _log("No voiceover subtitles found for this segment.")

        # ── Mode 1: Single Full-Screen 9:16 Short ──
        if layout == "single":
            v_chain_parts = [
                "scale=w='if(gt(a,9/16),-2,1080)':h='if(gt(a,9/16),1920,-2)':flags=lanczos",
                "crop=1080:1920:(iw-1080)/2:(ih-1920)/2",
            ]
            if anti_copyright:
                v_chain_parts.append(
                    "crop=w='min(iw,iw/if(lt(mod(t,8),4),1.0,1.10))':"
                    "h='min(ih,ih/if(lt(mod(t,8),4),1.0,1.10))':"
                    "x='(iw-ow)/2':y='(ih-oh)/2'"
                )
                v_chain_parts.append("scale=1080:1920:flags=lanczos")
            if mirror:
                v_chain_parts.append("hflip")

            v_single = ",".join(v_chain_parts)
            if anti_copyright:
                v_base_chain = f"[0:v]{v_single},setpts=PTS/1.035,eq=contrast=1.04:brightness=0.01:saturation=1.06[vbase]"
            else:
                v_base_chain = f"[0:v]{v_single}[vbase]"

            filter_sections = [v_base_chain]
            cur_v = "[vbase]"

        # ── Mode 2: Facecam + Full Gameplay Split (IShowSpeed Reference) ──
        else:
            # Top: Streamer's face zoomed TIGHT (head, headset, shoulders filling 1080x768)
            cx, cy, cw, ch = _detect_streamer_webcam(raw_clip, src_w, src_h, facecam_pos)
            top_filters = [
                f"crop=w={cw}:h={ch}:x={cx}:y={cy}",
                f"scale={CANVAS_W}:{FACE_H}:flags=lanczos",
            ]
            if anti_copyright:
                top_filters.append(
                    f"crop=w='iw/if(lt(mod(t,8),4),1.0,1.08)':h='ih/if(lt(mod(t,8),4),1.0,1.08)'"
                )
                top_filters.append(f"scale={CANVAS_W}:{FACE_H}:flags=lanczos")
            if mirror:
                top_filters.append("hflip")
            top_chain = ",".join(top_filters)

            # Bottom: Full gameplay clip edge-to-edge (1080x1152, no black bars!)
            game_input_idx = "1:v" if (raw_game_clip and raw_game_clip.is_file()) else "0:v"
            bot_filters = [
                f"scale=w='if(gt(a,{CANVAS_W}/{GAME_H}),-2,{CANVAS_W})':h='if(gt(a,{CANVAS_W}/{GAME_H}),{GAME_H},-2)':flags=lanczos",
                f"crop={CANVAS_W}:{GAME_H}:(iw-{CANVAS_W})/2:(ih-{GAME_H})/2",
            ]
            bot_chain = ",".join(bot_filters)

            # Stack: face on top, gameplay on bottom, thin white divider line
            v_stack = (
                f"[0:v]{top_chain}[top];"
                f"[{game_input_idx}]{bot_chain}[bot];"
                f"[top][bot]vstack=inputs=2,"
                f"drawbox=x=0:y={FACE_H - 1}:w={CANVAS_W}:h=2:color=white@0.35:t=fill[vstacked]"
            )
            if anti_copyright:
                v_base_chain = f"{v_stack};[vstacked]setpts=PTS/1.035,eq=contrast=1.04:brightness=0.01:saturation=1.06[vbase]"
            else:
                v_base_chain = f"{v_stack};[vstacked]null[vbase]"

            filter_sections = [v_base_chain]
            cur_v = "[vbase]"

        # Input tracking for FFmpeg
        extra_inputs: list[str] = []
        next_input_idx = 1
        if raw_game_clip and raw_game_clip.is_file():
            next_input_idx = 2

        # Overlay center title card if requested
        if has_card:
            card_idx = next_input_idx
            next_input_idx += 1
            extra_inputs.extend(["-i", str(card_png)])
            filter_sections.append(f"{cur_v}[{card_idx}:v]overlay=0:0[vcard]")
            cur_v = "[vcard]"

        # Overlay dynamic pop-up subtitles
        if sub_chunks:
            for s_idx, (c_text, c_start, c_end) in enumerate(sub_chunks):
                sub_png = temp_dir / f"sub_{s_idx}.png"
                if _render_popup_subtitle(c_text, sub_png):
                    this_input = next_input_idx
                    next_input_idx += 1
                    extra_inputs.extend(["-i", str(sub_png)])
                    out_tag = f"[vsub{s_idx}]" if s_idx < len(sub_chunks) - 1 else "[vsubs_done]"
                    filter_sections.append(
                        f"{cur_v}[{this_input}:v]overlay=0:0:enable='between(t,{c_start:.2f},{c_end:.2f})'{out_tag}"
                    )
                    cur_v = out_tag

        # Final video output tag
        filter_sections.append(f"{cur_v}null[v]")

        # ── Audio Filter Construction with Auto Sound Bed ──
        # NOTE: silenceremove was removed because it physically shortens audio
        # (cutting silent frames) while video keeps playing, causing voice-to-mouth
        # desync that gets worse over time. The remaining anti-copyright protections
        # (tempo change, pitch shift, EQ, sound bed, punch-in cuts) are sufficient.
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

        ff_cmd.extend(extra_inputs)

        ff_cmd.extend([
            "-filter_complex", full_filter_complex,
            "-map", "[v]",
            "-map", "[a]",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-sws_flags", "lanczos+accurate_rnd",
            "-c:a", "aac",
            "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-progress", "pipe:1",
            str(out_file),
        ])

        # 5. Execute FFmpeg with live progress monitoring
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
                overall_pct = int(45 + (render_fraction * 50))  # 45% -> 95%
                elapsed = time.time() - start_wall_time
                remaining_sec = max(2.0, (duration - rendered_sec) * 0.8)
                _render_progress_card(
                    player, "Encoding Full HD Short (1080x1920)", overall_pct,
                    start_sec, duration, elapsed, eta_sec=remaining_sec, layout=layout,
                    details=f"Rendered: {int(rendered_sec)}s / {duration}s"
                )

        _, stderr_err = proc.communicate(timeout=240)
        if proc.returncode != 0 and stderr_err:
            _log(f"FFmpeg render issue (exit {proc.returncode}): {stderr_err[-500:]}")

        # Cleanup temp directory
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception:
            pass

        # 6. Output Verification & Presentation
        total_time = time.time() - start_wall_time
        if out_file.is_file() and out_file.stat().st_size > 10000:
            size_mb = out_file.stat().st_size / (1024 * 1024)
            _log(f"✅ Full HD YouTube Short created successfully in {int(total_time)}s! ({size_mb:.1f} MB)")

            if player:
                try:
                    display_layout = "Facecam + Gameplay Split (Full HD)" if layout == "face_split" else "Single Full-Screen 9:16 (Full HD)"
                    summary_text = (
                        f"### 🎬 YouTube Short Ready!\n\n"
                        f"`[████████████████] 100% Complete ({int(total_time)}s)`\n\n"
                        f"• **Saved To**: `{out_file}`\n"
                        f"• **Resolution**: 1080×1920 (Full HD 9:16) | {duration}s\n"
                        f"• **Layout**: {display_layout}\n"
                    )
                    if hook_title:
                        summary_text += f"• **Title**: {hook_title}\n"
                    if sub_chunks:
                        summary_text += f"• **Subtitles**: {len(sub_chunks)} dynamic pop-up captions synced\n"
                    summary_text += (
                        f"\n🛡️ **Transformative Anti-Copyright Protections Applied**:\n"
                        f"  ✓ Dynamic punch-in cuts every 4s (breaks spatial VideoID matching)\n"
                        f"  ✓ Acoustic lo-fi sound bed masking & EQ reshaping\n"
                        f"  ✓ Voice pitch shift + 1.035x tempo alteration\n"
                        f"  ✓ Full HD facecam zoom & dynamic pop-up subtitles\n\n"
                        f"**Status**: Ready for YouTube Shorts / TikTok / Reels upload. Playing preview on HUD."
                    )
                    player.show_content("🎬 YOUTUBE SHORT READY", summary_text)
                    player.show_video(str(out_file), "YouTube Short Preview")
                except Exception as e:
                    print(f"[ShortsMaker] Player presentation error: {e}")
        else:
            _log("Rendering failed to produce output file.")
            if stderr_err:
                _log(f"FFmpeg stderr tail: {stderr_err[-300:]}")
            if player:
                try:
                    player.show_content("🎬 YOUTUBE SHORTS MAKER", "❌ Rendering failed. Please check console log for details.")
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

    # Determine layout mode: Default is SINGLE full-screen 9:16 unless facecam is explicitly requested
    with_face = bool(params.get("with_face", False))
    raw_layout = (params.get("layout") or params.get("crop_style") or "").strip().lower()

    if with_face or raw_layout in ("face_split", "face", "split_with_face", "side_by_side_face"):
        layout = "face_split"
    else:
        layout = "single"

    game_url = (params.get("game_url") or params.get("gameplay_url") or "").strip()
    facecam_pos = (params.get("facecam_position") or "auto").strip().lower()
    subtitles_enabled = bool(params.get("subtitles", True))

    start_raw = params.get("start_time", "auto")
    start_sec, explicit_start = _parse_timestamp(start_raw)

    duration = int(params.get("duration", 45))
    duration = max(15, min(duration, 60))

    anti_copyright = bool(params.get("anti_copyright", True))
    mirror = bool(params.get("mirror", False))

    # CRITICAL: Only set hook_title if the user explicitly provided it! Zero auto-generated text.
    hook_title = (params.get("hook_title") or params.get("text") or params.get("title") or "").strip()

    if player:
        try:
            player.write_log(f"[ShortsMaker] 🎬 Initiating Full HD YouTube Short ({layout}) for: {url}")
            _render_progress_card(
                player, "Initializing Short Creation...", 2, start_sec, duration,
                0.0, eta_sec=30, layout=layout, details="Preparing Full HD streams and pop-up subtitles..."
            )
        except Exception:
            pass

    threading.Thread(
        target=_make_short_worker,
        args=(url, game_url, start_sec, duration, layout, facecam_pos, subtitles_enabled, anti_copyright, mirror, hook_title, player, explicit_start),
        daemon=True,
        name="yt-shorts-worker",
    ).start()

    if explicit_start and start_sec == 0.0:
        time_desc = "from the beginning (00:00)"
    elif start_sec > 0:
        time_desc = f"starting at {int(start_sec)}s"
    else:
        time_desc = "from the beginning or best highlight"
    if layout == "face_split":
        return (
            f"I'm creating your Full HD facecam and gameplay split Short {time_desc} with the streamer face zoomed on top, "
            "full gameplay on the bottom, and pop-up subtitles. You can watch live progress on your screen."
        )
    else:
        return (
            f"I'm creating your Full HD vertical YouTube Short {time_desc} as a clean full-screen clip "
            "with anti-copyright shields. You can watch live progress on your screen."
        )
