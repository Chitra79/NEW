"""J.A.R.V.I.S. GOD'S EYE plugin for the Mark-LIII/Mark-54 plugin loader.
Keep this file beside gods_eye_view.html in the JARVIS plugins directory.
"""
from __future__ import annotations

from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote
import json
import threading
import webbrowser
import os
import subprocess
import sys
import time

try:
    from memory.config_manager import get_plugin_config, save_plugin_config
    _HAS_CONFIG = True
except ImportError:
    _HAS_CONFIG = False
    def get_plugin_config(namespace: str) -> dict: return {}
    def save_plugin_config(namespace: str, values: dict) -> None: pass

_NS = "gods_eye"

# ─────────────────────────────────────────────────────────────────────────────
# Settings schema — rendered by the generic ⚙ plugin-settings tab
# ─────────────────────────────────────────────────────────────────────────────
def _test_or_detect_location(values: dict) -> tuple[bool, str]:
    """Called by the settings tab's 'CHECK / DETECT' button."""
    raw_lat = str(values.get("latitude") or "").strip()
    raw_lon = str(values.get("longitude") or "").strip()
    name = str(values.get("location_name") or "").strip()

    if raw_lat and raw_lon:
        try:
            lat = float(raw_lat)
            lon = float(raw_lon)
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                return False, f"Coordinates out of bounds: Lat must be -90..90, Lon -180..180 (got {lat}, {lon})."
            if not name:
                try:
                    import urllib.request
                    req = urllib.request.Request(
                        f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat={lat}&lon={lon}",
                        headers={"User-Agent": "JARVIS-GodsEye/1.0"}
                    )
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        name = data.get("name") or (data.get("display_name", "").split(",")[0] if data.get("display_name") else "")
                except Exception:
                    pass
            loc_label = f"'{name}' " if name else ""
            return True, f"Coordinates valid: {loc_label}({lat:.4f}, {lon:.4f}) ✓  Click SAVE to apply."
        except ValueError:
            return False, "Latitude and Longitude must be numbers (e.g. 27.7172, 85.3240)."

    # If coordinates are blank, auto-detect via public IP
    detected = _detect_ip_location()
    if detected.get("lat") is not None and detected.get("lon") is not None:
        c_lat, c_lon = detected["lat"], detected["lon"]
        c_name = detected.get("name", "Current Location")
        return True, f"Detected current location: {c_name} ({c_lat:.4f}, {c_lon:.4f}) ✓  Enter these into the boxes and click SAVE."

    return False, "Enter latitude and longitude, or check internet connection to auto-detect."


PLUGIN_SETTINGS = {
    "namespace": _NS,
    "title": "👁  GOD'S EYE RECONNAISSANCE",
    "fields": [
        {"key": "location_name", "label": "Base / Location Name", "type": "text",
         "placeholder": "e.g. Home Base, London, Kathmandu, Tokyo (optional)"},
        {"key": "latitude", "label": "Latitude", "type": "text",
         "placeholder": "e.g. 27.7172 (leave blank to auto-detect)"},
        {"key": "longitude", "label": "Longitude", "type": "text",
         "placeholder": "e.g. 85.3240 (leave blank to auto-detect)"},
    ],
    "action": {"label": "CHECK / DETECT COORDINATES", "run": lambda values: _test_or_detect_location(values or {})},
}

# ─────────────────────────────────────────────────────────────────────────────
# Tool declaration
# ─────────────────────────────────────────────────────────────────────────────
PLUGIN = {
    "name": "gods_eye_view",
    "description": (
        "Opens the GOD'S EYE Earth observation HUD with daytime Earth, "
        "operator camera feed, tactical map, public surveillance camera discovery, and live video feeds. "
        "No longer uses static coordinates — tracks the user's configured location or current GPS/IP. "
        "Actions: open, gods_eye, search, set_location, status, close. "
        "Say 'open Gods Eye', 'show Gods Eye on my location', 'search <topic> on Gods Eye', or 'set Gods Eye location'."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "enum": ["open", "gods_eye", "search", "set_location", "status", "close"],
                "description": "Open God's Eye, search inside HUD, set location, check status, or close it."
            },
            "query": {
                "type": "STRING",
                "description": "Search query or location to focus inside GOD'S EYE, e.g. Tokyo live cameras, Eiffel Tower, or a topic."
            },
            "latitude": {
                "type": "NUMBER",
                "description": "Optional latitude to focus or configure as home base."
            },
            "longitude": {
                "type": "NUMBER",
                "description": "Optional longitude to focus or configure as home base."
            }
        },
        "required": ["action"]
    }
}

_ROOT = Path(__file__).resolve().parent
_HTML = _ROOT / "gods_eye_view.html"
_SERVER = None
_SERVER_THREAD = None
_SERVER_LOCK = threading.Lock()
_CACHED_IP_LOC: dict | None = None
_CACHED_IP_TIME = 0.0


def _detect_ip_location() -> dict:
    """Best-effort IP geolocation with caching."""
    global _CACHED_IP_LOC, _CACHED_IP_TIME
    now = time.time()
    if _CACHED_IP_LOC and (now - _CACHED_IP_TIME < 600):
        return _CACHED_IP_LOC

    try:
        import urllib.request
        req = urllib.request.Request("http://ip-api.com/json/", headers={"User-Agent": "JARVIS-GodsEye/1.0"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "success":
                lat = float(data.get("lat"))
                lon = float(data.get("lon"))
                city = data.get("city") or data.get("regionName") or "Operator Location"
                country = data.get("country") or ""
                name = f"{city}, {country}" if country else city
                res = {"lat": lat, "lon": lon, "name": name, "city": city, "country": country}
                _CACHED_IP_LOC = res
                _CACHED_IP_TIME = now
                return res
    except Exception:
        pass
    return {"lat": None, "lon": None, "name": "Global Earth"}


def _get_effective_location() -> dict:
    """Retrieve saved coordinates from config, or fallback to auto-detected IP."""
    cfg = get_plugin_config(_NS) if _HAS_CONFIG else {}
    raw_lat = str(cfg.get("latitude") or "").strip()
    raw_lon = str(cfg.get("longitude") or "").strip()
    name = str(cfg.get("location_name") or "").strip()

    if raw_lat and raw_lon:
        try:
            return {
                "lat": float(raw_lat),
                "lon": float(raw_lon),
                "name": name or f"{raw_lat}, {raw_lon}",
                "configured": True
            }
        except ValueError:
            pass

    # Auto-detected IP location
    detected = _detect_ip_location()
    if detected.get("lat") is not None and detected.get("lon") is not None:
        return {
            "lat": detected["lat"],
            "lon": detected["lon"],
            "name": name or detected.get("name") or "Operator Location",
            "configured": False
        }

    return {"lat": 20.0, "lon": 0.0, "name": name or "Global Earth", "configured": False}


def _search_youtube(query: str):
    """No-key YouTube search endpoint used by the HUD. yt-dlp installs lazily."""
    try:
        import yt_dlp
    except ImportError:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "--quiet", "-U", "yt-dlp"],
                check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            import yt_dlp
        except Exception as exc:
            return {"ok": False, "error": "yt-dlp unavailable: " + str(exc)[:180], "results": []}
    query = (query or "public live webcam").strip()[:180]
    opts = {"quiet": True, "no_warnings": True, "skip_download": True,
            "extract_flat": True, "ignoreerrors": True, "socket_timeout": 15,
            "playlistend": 20}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info("ytsearch20:" + query, download=False)
        results = []
        for item in (info or {}).get("entries") or []:
            if not item or not item.get("id"):
                continue
            title = item.get("title") or "YouTube video"
            status = item.get("live_status") or "unknown"
            is_live = bool(item.get("is_live")) or status == "is_live"
            if not is_live:
                continue
            vid = str(item["id"])
            results.append({"id": vid, "title": title,
                            "uploader": item.get("uploader") or item.get("channel") or "",
                            "live_status": "is_live", "is_live": True,
                            "thumbnail": item.get("thumbnail") or "",
                            "url": "https://www.youtube.com/watch?v=" + vid})
        return {"ok": True, "results": results[:20]}
    except Exception as exc:
        return {"ok": False, "error": "YouTube search failed: " + str(exc)[:220], "results": []}


class _QuietHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(_ROOT), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path == "/api/youtube-search":
            query = qs.get("q", ["public live webcam"])[0]
            body = json.dumps(_search_youtube(query), ensure_ascii=False).encode("utf-8")
            self._send_json(body)
            return

        if parsed.path == "/api/location":
            loc = _get_effective_location()
            body = json.dumps({"ok": True, **loc}, ensure_ascii=False).encode("utf-8")
            self._send_json(body)
            return

        if parsed.path == "/api/save-location":
            lat = qs.get("lat", [""])[0].strip()
            lon = qs.get("lon", [""])[0].strip()
            name = qs.get("name", [""])[0].strip()
            if lat and lon and _HAS_CONFIG:
                try:
                    float(lat)
                    float(lon)
                    save_plugin_config(_NS, {
                        "latitude": lat,
                        "longitude": lon,
                        "location_name": name
                    })
                    body = json.dumps({"ok": True, "message": f"Base location updated to {name or lat + ', ' + lon}"}).encode("utf-8")
                except ValueError:
                    body = json.dumps({"ok": False, "error": "Coordinates must be numbers"}).encode("utf-8")
            else:
                body = json.dumps({"ok": False, "error": "Missing coordinates"}).encode("utf-8")
            self._send_json(body)
            return

        return super().do_GET()

    def _send_json(self, body: bytes):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def _start_server():
    global _SERVER, _SERVER_THREAD
    with _SERVER_LOCK:
        if _SERVER is not None:
            return _SERVER
        _SERVER = ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
        _SERVER.daemon_threads = True
        _SERVER_THREAD = threading.Thread(target=_SERVER.serve_forever, daemon=True,
                                          name="GodsEyeLocalServer")
        _SERVER_THREAD.start()
        return _SERVER


def _launch_hud(url: str) -> str:
    """Prefer a clean app-style window without browser chrome."""
    # macOS app mode: Chrome, Edge, or Brave
    if sys.platform == "darwin":
        mac_apps = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            os.path.expanduser("~/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ]
        for app in mac_apps:
            if os.path.isfile(app):
                try:
                    subprocess.Popen([app, f"--app={url}", "--new-window"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     close_fds=True)
                    return "app-window"
                except Exception:
                    pass

    # Windows Edge app mode
    candidates = [
        os.path.join(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Google", "Chrome", "Application", "chrome.exe"),
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen([exe, "--app=" + url, "--new-window"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 close_fds=True)
                return "app-window"
            except Exception:
                pass

    # Native WebView window fallback
    try:
        import webview
        threading.Thread(target=lambda: webview.create_window("J.A.R.V.I.S. // GOD'S EYE", url, width=1440, height=900),
                         daemon=True, name="GodsEyeWebViewWindow").start()
        threading.Thread(target=lambda: webview.start(), daemon=True,
                         name="GodsEyeWebViewLoop").start()
        return "webview"
    except Exception:
        webbrowser.open(url)
        return "browser-fallback"


def run(parameters=None, player=None, session_memory=None) -> str:
    parameters = parameters or {}
    action = str(parameters.get("action", "open") or "open").strip().lower()
    query = str(parameters.get("query", "") or "").strip()
    param_lat = parameters.get("latitude")
    param_lon = parameters.get("longitude")

    if action == "status":
        cfg = get_plugin_config(_NS) if _HAS_CONFIG else {}
        lat = cfg.get("latitude") or "auto"
        lon = cfg.get("longitude") or "auto"
        name = cfg.get("location_name") or "default"
        return f"GOD'S EYE plugin is active. Base: {name} (Lat: {lat}, Lon: {lon}). HTML: {'found' if _HTML.is_file() else 'MISSING'}"

    if action == "close":
        global _SERVER
        if _SERVER is not None:
            try:
                _SERVER.shutdown()
                _SERVER.server_close()
            except Exception:
                pass
            _SERVER = None
            return "GOD'S EYE local server closed."
        return "GOD'S EYE server is not running."

    if action == "set_location":
        if param_lat is not None and param_lon is not None:
            try:
                plat = float(param_lat)
                plon = float(param_lon)
                save_plugin_config(_NS, {
                    "latitude": str(plat),
                    "longitude": str(plon),
                    "location_name": query or f"{plat:.2f}, {plon:.2f}"
                })
                return f"Sir, I have updated your GOD'S EYE home base coordinates to {plat:.4f}, {plon:.4f} ({query or 'Custom'})."
            except ValueError:
                return "Latitude and longitude must be valid numbers."
        return "Please specify both latitude and longitude to set the location."

    if action not in ("open", "gods_eye", "search"):
        return "Unknown action. Use open, gods_eye, search, set_location, status, or close."

    if not _HTML.is_file():
        return "GOD'S EYE could not start: gods_eye_view.html must be beside gods_eye_plugin.py in the plugins folder."

    try:
        server = _start_server()
        loc = _get_effective_location()
        lat = param_lat if param_lat is not None else loc.get("lat", 20.0)
        lon = param_lon if param_lon is not None else loc.get("lon", 0.0)
        loc_name = loc.get("name", "Operator Base")

        url = f"http://127.0.0.1:{server.server_port}/gods_eye_view.html?lat={lat}&lon={lon}&name={quote(str(loc_name))}&v=20261027"

        if query:
            fragment_key = "search" if action == "search" else "location"
            url += "#" + fragment_key + "=" + quote(query)

        launch_mode = _launch_hud(url)
        target_desc = f" targeting {loc_name}" if not query else f" searching for '{query}'"
        if launch_mode == "app-window":
            return f"GOD'S EYE online in HUD window{target_desc}."
        if launch_mode == "webview":
            return f"GOD'S EYE opened in native WebView{target_desc}."
        return f"GOD'S EYE opened in your browser{target_desc}."

    except Exception as exc:
        return "GOD'S EYE launch failed: " + str(exc)[:220]


if __name__ == "__main__":
    print(run({"action": "open"}))
