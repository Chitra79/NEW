"""
Shared WhatsApp core driver for JARVIS — supports macOS, Windows, and Web.
Used by plugins/whatsapp_call.py, plugins/whatsapp_guard.py, and actions/send_message.py.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
from typing import Any, Optional

NS = "whatsapp"


class Unsupported(Exception):
    """Raised when an action or transport is not supported on this platform."""
    pass


# ─────────────────────────────────────────────────────────────────────────────
# Normalisation & String Matching
# ─────────────────────────────────────────────────────────────────────────────

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def fold(text: str) -> str:
    """Normalize text: decompose, remove combining marks, remove punctuation, casefold."""
    norm = unicodedata.normalize("NFKD", str(text or ""))
    norm = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return _PUNCT.sub("", norm).casefold().strip()


def name_in_phrase(name: str, phrase: str) -> bool:
    """Word-boundary check if name is in phrase."""
    w = fold(name)
    p = fold(phrase)
    if not w or not p:
        return False
    start = p.find(w)
    while start != -1:
        end = start + len(w)
        before_ok = start == 0 or not p[start - 1].isalnum()
        after_ok = end == len(p) or not p[end].isalnum()
        if before_ok and after_ok:
            return True
        start = p.find(w, start + 1)
    return False


def names_match(contact: str, opened: str) -> bool:
    """Compare requested contact name with opened chat title."""
    c = fold(contact)
    o = fold(opened)
    if not c or not o:
        return False
    return c == o or c in o or o in c or name_in_phrase(c, o) or name_in_phrase(o, c)


# ─────────────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────────────

def cfg() -> dict:
    """Return plugin configuration merged with defaults."""
    base = {
        "transport": "auto",
        "app_name": "WhatsApp",
        "verify_contact": True,
        "launch_wait": 8,
        "search_wait": 4,
    }
    try:
        from memory import config_manager
        stored = config_manager.get_plugin_config(NS)
        if isinstance(stored, dict):
            base.update(stored)
    except Exception:
        pass
    return base


# ─────────────────────────────────────────────────────────────────────────────
# Chat Object
# ─────────────────────────────────────────────────────────────────────────────

class Chat:
    """Represents an active chat conversation."""
    def __init__(self, raw_title: str):
        self.raw_title = str(raw_title or "").strip()

    def name(self, contact: str = "") -> str:
        return self.raw_title or contact


# ─────────────────────────────────────────────────────────────────────────────
# Transports
# ─────────────────────────────────────────────────────────────────────────────

class DesktopTransport:
    label = "Desktop App (macOS / Windows)"

    @classmethod
    def usable(cls) -> tuple[bool, str]:
        if sys.platform == "darwin":
            candidates = [
                "/Applications/WhatsApp.app",
                os.path.expanduser("~/Applications/WhatsApp.app"),
                "/System/Applications/WhatsApp.app",
            ]
            if any(os.path.exists(p) for p in candidates):
                return True, ""
            # Check via mdfind
            try:
                out = subprocess.check_output(["mdfind", "kMDItemCFBundleIdentifier == 'net.whatsapp.WhatsApp'"], text=True)
                if out.strip():
                    return True, ""
            except Exception:
                pass
            return False, "WhatsApp desktop application not found in /Applications"

        if sys.platform == "win32":
            # Windows check
            appdata = os.environ.get("LOCALAPPDATA", "")
            wa_path = os.path.join(appdata, "WhatsApp", "WhatsApp.exe")
            if os.path.exists(wa_path) or shutil.which("WhatsApp.exe"):
                return True, ""
            return False, "WhatsApp desktop application not found on Windows"

        return False, "Desktop transport is not supported on Linux"

    def diagnose(self, conf: dict) -> tuple[bool, list[str]]:
        lines: list[str] = []
        usable, why = self.usable()
        if not usable:
            lines.append(f"  ✗ {why}")
            return False, lines
        lines.append("  ✓ WhatsApp desktop application is installed.")
        return True, lines

    def focus(self) -> bool:
        if sys.platform == "darwin":
            try:
                subprocess.run(["osascript", "-e", 'tell application "WhatsApp" to activate'],
                               capture_output=True, timeout=5)
                return True
            except Exception:
                return False
        return False

    def current_chat(self) -> Optional[Chat]:
        if sys.platform == "darwin":
            # Attempt to read window title via AppleScript
            try:
                sc = 'tell application "System Events" to get name of first window of application process "WhatsApp"'
                r = subprocess.run(["osascript", "-e", sc], capture_output=True, text=True, timeout=3)
                if r.returncode == 0 and r.stdout.strip():
                    title = r.stdout.strip()
                    if title.lower() != "whatsapp":
                        return Chat(title)
            except Exception:
                pass
        return None

    def open_chat(self, contact: str, conf: dict, before: str = "") -> Optional[Chat]:
        clean = contact.strip()
        # If it's digits/phone number, use deep link
        digits = re.sub(r"[^\d+]", "", clean)
        if len(digits) >= 7:
            num = digits.lstrip("+")
            url = f"whatsapp://send?phone={num}"
            if sys.platform == "darwin":
                subprocess.run(["open", url], capture_output=True)
            elif sys.platform == "win32":
                os.startfile(url)
            time.sleep(float(conf.get("search_wait", 4)))
            return Chat(contact)

        self.focus()
        # Use hotkey to focus search, type contact
        try:
            import pyautogui
            import pyperclip
            pyautogui.PAUSE = 0.05
            mod = "command" if sys.platform == "darwin" else "ctrl"
            pyautogui.hotkey(mod, "f")
            time.sleep(0.3)
            pyperclip.copy(clean)
            pyautogui.hotkey(mod, "v")
            time.sleep(float(conf.get("search_wait", 4)))
            pyautogui.press("enter")
            time.sleep(0.5)
            return Chat(contact)
        except Exception:
            return Chat(contact)

    def press_call(self, chat: Chat, call_type: str) -> tuple[bool, str]:
        self.focus()
        # In WhatsApp macOS desktop app, Voice call shortcut is Cmd+Shift+C, Video call is Cmd+Shift+V
        if sys.platform == "darwin":
            try:
                import pyautogui
                if call_type == "video":
                    pyautogui.hotkey("command", "shift", "v")
                else:
                    pyautogui.hotkey("command", "shift", "c")
                return True, "shortcut"
            except Exception as e:
                return False, str(e)
        return False, "no-button"

    def hangup(self) -> bool:
        if sys.platform == "darwin":
            try:
                import pyautogui
                # Cmd+W or Escape often closes/ends active call
                pyautogui.hotkey("command", "w")
                return True
            except Exception:
                pass
        return False

    def send_message_to(self, receiver: str, message: str) -> tuple[bool, str]:
        chat = self.open_chat(receiver, cfg())
        if not chat:
            return False, f"Could not find or open chat with '{receiver}'"
        try:
            import pyautogui
            import pyperclip
            pyautogui.PAUSE = 0.05
            mod = "command" if sys.platform == "darwin" else "ctrl"
            pyperclip.copy(message)
            pyautogui.hotkey(mod, "v")
            time.sleep(0.2)
            pyautogui.press("enter")
            return True, ""
        except Exception as e:
            return False, str(e)


class WebTransport:
    label = "WhatsApp Web (Browser)"

    @classmethod
    def usable(cls) -> tuple[bool, str]:
        return True, ""

    def diagnose(self, conf: dict) -> tuple[bool, list[str]]:
        return True, ["  ✓ WhatsApp Web is available via web browser."]

    def focus(self) -> bool:
        return True

    def current_chat(self) -> Optional[Chat]:
        return None

    def open_chat(self, contact: str, conf: dict, before: str = "") -> Optional[Chat]:
        digits = re.sub(r"[^\d+]", "", contact.strip())
        if len(digits) >= 7:
            num = digits.lstrip("+")
            url = f"https://web.whatsapp.com/send?phone={num}"
        else:
            url = f"https://web.whatsapp.com/"
        import webbrowser
        webbrowser.open(url)
        time.sleep(float(conf.get("search_wait", 4)))
        return Chat(contact)

    def press_call(self, chat: Chat, call_type: str) -> tuple[bool, str]:
        return False, "WhatsApp Web does not support direct calling through browser controls."

    def hangup(self) -> bool:
        return False

    def send_message_to(self, receiver: str, message: str) -> tuple[bool, str]:
        digits = re.sub(r"[^\d+]", "", receiver.strip())
        if len(digits) >= 7:
            num = digits.lstrip("+")
            encoded = urllib.parse.quote(message)
            url = f"https://web.whatsapp.com/send?phone={num}&text={encoded}"
            import webbrowser
            webbrowser.open(url)
            return True, ""
        return False, "Receiver must be a valid phone number for WhatsApp Web."


# ─────────────────────────────────────────────────────────────────────────────
# Factory & Registry
# ─────────────────────────────────────────────────────────────────────────────

def transports_for_diagnosis(conf: dict) -> list[type]:
    return [DesktopTransport, WebTransport]


def choose(conf: dict) -> tuple[Optional[type], str]:
    t = (conf.get("transport") or "auto").strip().lower()
    if t == "desktop":
        usable, why = DesktopTransport.usable()
        return (DesktopTransport, "") if usable else (None, why)
    if t == "web":
        usable, why = WebTransport.usable()
        return (WebTransport, "") if usable else (None, why)

    # auto
    usable, _ = DesktopTransport.usable()
    if usable:
        return DesktopTransport, ""
    usable_web, _ = WebTransport.usable()
    if usable_web:
        return WebTransport, ""
    return None, "No suitable WhatsApp transport found."


def get(conf: Optional[dict] = None) -> tuple[Optional[Any], str]:
    c = conf or cfg()
    cls, why = choose(c)
    if cls is None:
        return None, why
    try:
        return cls(), ""
    except Exception as e:
        return None, str(e)

