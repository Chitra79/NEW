"""J.A.R.V.I.S. // FUTURISTIC HAND CONTROL (Mark 54 plugin)

Gestures:
- Index fingertip: move cursor
- Single pinch/release: left-click; two quick pinch/release taps: double left-click
- Pinch and move or hold: drag; release pinch to drop
- Index + middle finger raised: fast vertical scrolling
- Hold fist: right-click once
- Esc or window X: stop safely

Install:
  python -m pip install opencv-python mediapipe pyautogui pillow
"""
import time
import math
import threading
import queue
import tkinter as tk
import os
import sys
import subprocess

PLUGIN = {
    "name": "jarvis_hand_gesture_mouse",
    "description": "Futuristic hand mouse: single-pinch left-click, double-pinch double-click, stable pinch drag, fast scroll, fist right-click.",
    "parameters": {
        "type": "OBJECT",
        "properties": {"action": {"type": "STRING", "enum": ["start", "stop", "status"]}},
        "required": ["action"]
    }
}

_process = None
_running = False
_worker = None
_status = "Stopped"
_stop_event = threading.Event()
_state_lock = threading.Lock()


def _get_camera_backend(cv2_module):
    if sys.platform == "win32":
        return getattr(cv2_module, "CAP_DSHOW", cv2_module.CAP_ANY)
    if sys.platform == "darwin":
        return getattr(cv2_module, "CAP_AVFOUNDATION", cv2_module.CAP_ANY)
    return cv2_module.CAP_ANY


def _open_camera(cv2_module, index, skip_static=True):
    backend = _get_camera_backend(cv2_module)
    cap = cv2_module.VideoCapture(index, backend)
    if not cap.isOpened() and backend != cv2_module.CAP_ANY:
        cap.release()
        cap = cv2_module.VideoCapture(index, cv2_module.CAP_ANY)
    if not cap.isOpened():
        cap.release()
        return None
    for _ in range(4):
        cap.read()
    ret1, f1 = cap.read()
    ret2, f2 = cap.read()
    if not ret1 or f1 is None:
        cap.release()
        return None
    if skip_static and ret2 and f2 is not None:
        import numpy as np
        # Detect static virtual camera placeholders (such as inactive OBS Virtual Camera)
        diff = float(np.mean(np.abs(f1.astype(np.float32) - f2.astype(np.float32))))
        if diff == 0.0:
            cap.release()
            return None
    return cap


def run(parameters=None, player=None, session_memory=None):
    global _running, _worker, _status, _process
    parameters = parameters or {}
    action = str(parameters.get("action", "start")).lower()
    if action == "status":
        if _process is not None:
            if _process.poll() is None:
                return "Hand control status: Running"
            _process = None
            _status = "Stopped"
        return f"Hand control status: {_status}"
    if action == "stop":
        if _process is not None:
            try:
                _process.terminate()
            except Exception:
                pass
            _process = None
            _status = "Stopped"
            return "Stopping J.A.R.V.I.S. hand control."
        _stop_event.set()
        _status = "Stopping"
        return "Stopping J.A.R.V.I.S. hand control."
    if action == "start":
        with _state_lock:
            if _process is not None and _process.poll() is None:
                return "J.A.R.V.I.S. hand control is already running."
            if _running:
                return "J.A.R.V.I.S. hand control is already running."
            
            # On macOS (Cocoa), Tkinter windows can ONLY be created on the main thread of a process.
            # Launching as a dedicated process gives it a clean main thread without crashing
            # or freezing the main JARVIS assistant session.
            if sys.platform == "darwin":
                try:
                    script_path = os.path.abspath(__file__)
                    _process = subprocess.Popen([sys.executable, script_path])
                    _status = "Running"
                    return "Starting the J.A.R.V.I.S. hand control HUD."
                except Exception as exc:
                    _status = f"Error: {exc}"
                    return f"Failed to start hand control: {exc}"

            _stop_event.clear()
            _running = True
        _worker = threading.Thread(target=_hand_control, daemon=True)
        _worker.start()
        return "Starting the J.A.R.V.I.S. hand control HUD."
    return "Unknown action. Use start, stop, or status."


def _hand_control():
    global _running, _status
    cv2 = mp = pyautogui = None
    camera = hands = root = None
    active_camera_index = None
    camera_request = {"index": None}
    camera_request_lock = threading.Lock()
    sensitivity_state = {"value": 1.5}
    sensitivity_lock = threading.Lock()
    frame_queue = queue.Queue(maxsize=1)
    status_queue = queue.Queue(maxsize=2)
    mouse_down = False

    def publish_frame(item):
        try:
            if frame_queue.full():
                try:
                    frame_queue.get_nowait()
                except queue.Empty:
                    pass
            frame_queue.put_nowait(item)
        except queue.Full:
            pass

    def publish_status(text):
        try:
            if status_queue.full():
                try:
                    status_queue.get_nowait()
                except queue.Empty:
                    pass
            status_queue.put_nowait(text)
        except queue.Full:
            pass

    try:
        import cv2
        import mediapipe as mp
        import pyautogui
        from PIL import Image, ImageTk

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0
        screen_w, screen_h = pyautogui.size()

        preferred_idx = None
        try:
            import json
            from pathlib import Path
            cfg_path = Path(__file__).resolve().parent.parent / "config" / "api_keys.json"
            if cfg_path.exists():
                preferred_idx = int(json.loads(cfg_path.read_text(encoding="utf-8")).get("camera_index", 0))
        except Exception:
            pass

        indices_to_try = []
        if preferred_idx is not None and 0 <= preferred_idx <= 4:
            indices_to_try.append(preferred_idx)
        for i in (0, 1, 2, 3, 4):
            if i not in indices_to_try:
                indices_to_try.append(i)

        # First pass: try live webcam feeds, skipping static virtual placeholders (e.g. OBS logo)
        for camera_index in indices_to_try:
            candidate = _open_camera(cv2, camera_index, skip_static=True)
            if candidate is not None:
                camera = candidate
                active_camera_index = camera_index
                break

        # Fallback pass: if no live camera found, accept any openable camera
        if camera is None:
            for camera_index in indices_to_try:
                candidate = _open_camera(cv2, camera_index, skip_static=False)
                if candidate is not None:
                    camera = candidate
                    active_camera_index = camera_index
                    break

        if camera is None:
            _status = "Camera unavailable"
            print("[JARVIS HAND] Could not open a webcam.")
            return

        camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        mp_hands = mp.solutions.hands
        hands = mp_hands.Hands(
            static_image_mode=False, max_num_hands=1, model_complexity=0,
            min_detection_confidence=0.58, min_tracking_confidence=0.58
        )
        drawing = mp.solutions.drawing_utils

        # Native, resizable Windows window. Tracking runs on a separate thread
        # so window dragging/resizing doesn't pause camera/gesture processing.
        root = tk.Tk()
        root.title("J.A.R.V.I.S. // HAND CONTROL")
        root.geometry("1000x760")
        root.minsize(760, 680)
        root.configure(bg="#06111b")
        root.resizable(True, True)
        root.option_add("*Font", ("Segoe UI", 10))

        header = tk.Frame(root, bg="#071a28", height=62)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="◈  J.A.R.V.I.S.", bg="#071a28", fg="#00e5ff",
                 font=("Consolas", 20, "bold")).pack(side="left", padx=18, pady=10)
        tk.Label(header, text="// NEURAL HAND INTERFACE", bg="#071a28", fg="#6bbed0",
                 font=("Consolas", 10)).pack(side="left", pady=16)
        status_var = tk.StringVar(value="INITIALIZING OPTICAL SENSOR")
        tk.Label(header, textvariable=status_var, bg="#071a28", fg="#00ffb3",
                 font=("Consolas", 9, "bold")).pack(side="right", padx=14)
        tk.Frame(root, bg="#00cfe8", height=2).pack(fill="x")

        main = tk.Frame(root, bg="#06111b")
        main.pack(fill="both", expand=True, padx=12, pady=10)
        # Keep the camera panel at a fixed height so it cannot push the
        # sensitivity/camera controls below the visible window.
        panel = tk.Frame(main, bg="#0a1b28", height=360,
                         highlightbackground="#087e9a", highlightthickness=1)
        panel.pack(fill="x", expand=False)
        panel.pack_propagate(False)
        tk.Label(panel, text="  LIVE OPTICAL TRACKING  //  CAMERA FEED", bg="#0a1b28",
                 fg="#00e5ff", font=("Consolas", 10, "bold"), anchor="w").pack(fill="x", padx=8, pady=(8, 4))
        preview = tk.Label(panel, bg="#02080d", fg="#00e5ff", text="INITIALIZING SENSOR...",
                           font=("Consolas", 12))
        preview.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        gesture_var = tk.StringVar(value="GESTURE: WAITING FOR HAND")
        tk.Label(main, textvariable=gesture_var, bg="#06111b", fg="#d4f8ff",
                 font=("Consolas", 11, "bold"), anchor="w").pack(fill="x", pady=(9, 6))

        # ---------- LIVE SENSITIVITY + CAMERA CONTROLS ----------
        controls = tk.Frame(main, bg="#071a28", highlightbackground="#087e9a", highlightthickness=1)
        controls.pack(fill="x", pady=(2, 8))
        tk.Label(controls, text="CURSOR SENSITIVITY", bg="#071a28", fg="#00e5ff",
                 font=("Consolas", 9, "bold")).pack(side="left", padx=(10, 5), pady=7)
        sensitivity_text = tk.StringVar(value="150%")

        def set_sensitivity(value):
            value = max(50, min(500, int(float(value))))
            with sensitivity_lock:
                sensitivity_state["value"] = value / 100.0
            sensitivity_text.set(f"{value}%")

        sensitivity_slider = tk.Scale(
            controls, from_=50, to=500, resolution=10, orient="horizontal",
            showvalue=False, length=220, command=set_sensitivity,
            bg="#071a28", fg="#00e5ff", troughcolor="#123344",
            activebackground="#00e5ff", highlightthickness=0, bd=0
        )
        sensitivity_slider.set(150)
        sensitivity_slider.pack(side="left", padx=4, pady=2)
        tk.Label(controls, textvariable=sensitivity_text, bg="#071a28", fg="#00e5ff",
                 font=("Consolas", 10, "bold"), width=5).pack(side="left", padx=3)

        def max_sensitivity():
            sensitivity_slider.set(500)
            set_sensitivity(500)

        tk.Button(controls, text="MAX 500%", command=max_sensitivity,
                  bg="#063543", fg="#00ffff", activebackground="#00e5ff",
                  activeforeground="#001018", font=("Consolas", 9, "bold"),
                  relief="flat", padx=8, pady=5, cursor="hand2").pack(side="left", padx=6)

        tk.Frame(controls, bg="#174354", width=1).pack(side="left", fill="y", padx=7, pady=5)
        tk.Label(controls, text="CAMERA", bg="#071a28", fg="#00e5ff",
                 font=("Consolas", 9, "bold")).pack(side="left", padx=(2, 4))
        camera_choice = tk.StringVar(value=str(active_camera_index if active_camera_index is not None else 0))
        camera_menu = tk.OptionMenu(controls, camera_choice, "0", "1", "2", "3", "4")
        camera_menu.configure(bg="#0a2634", fg="#d4f8ff", activebackground="#00e5ff",
                              activeforeground="#001018", relief="flat", highlightthickness=0)
        camera_menu["menu"].configure(bg="#0a2634", fg="#d4f8ff", activebackground="#00e5ff")
        camera_menu.pack(side="left", padx=3)

        def request_camera_switch():
            try:
                requested = int(camera_choice.get())
            except Exception:
                return
            with camera_request_lock:
                camera_request["index"] = requested
            status_var.set(f"SWITCHING TO CAMERA {requested}...")

        tk.Button(controls, text="SWITCH CAMERA", command=request_camera_switch,
                  bg="#092a36", fg="#00ffff", activebackground="#00e5ff",
                  activeforeground="#001018", font=("Consolas", 9, "bold"),
                  relief="flat", padx=7, pady=5, cursor="hand2").pack(side="left", padx=5)

        tk.Label(main, text="SINGLE PINCH: LEFT CLICK   |   DOUBLE PINCH: DOUBLE CLICK   |   PINCH + MOVE: DRAG   |   INDEX + MIDDLE: SCROLL   |   FIST: RIGHT CLICK",
                 bg="#06111b", fg="#6b9daf", font=("Consolas", 8), anchor="w",
                 wraplength=820, justify="left").pack(fill="x")
        tk.Label(root, text="SYSTEM ONLINE  •  OPTICAL TRACKING  •  ESC TO EXIT", bg="#071a28",
                 fg="#008aa5", font=("Consolas", 9)).pack(fill="x", ipady=7)

        # Tuned for reliable quick double-pinch and continuous drag.
        CURSOR_SMOOTHING = 0.86       # higher = less lag
        PINCH_ON = 0.36               # normalized thumb-index distance
        PINCH_OFF = 0.58              # hysteresis avoids flicker
        TAP_MAX = 0.24                # quick pinch release counts as a tap
        DOUBLE_TAP_WINDOW = 0.60
        DRAG_HOLD = 0.27              # held pinch turns into drag
        DRAG_MOVE = 0.025             # or move while pinched
        RELEASE_FRAMES = 4
        HAND_LOSS_GRACE = 12
        FIST_RIGHT_CLICK_TIME = 0.85
        SCROLL_DEADZONE = 0.0015
        SCROLL_GAIN = 3000
        SCROLL_SMOOTH = 0.72

        def distance(a, b):
            return math.hypot(a.x - b.x, a.y - b.y)

        def finger_up(lm, tip, joint):
            return lm[tip].y < lm[joint].y

        def worker_loop():
            nonlocal mouse_down, camera, active_camera_index
            smooth_x = smooth_y = None
            pinch_started = None
            pinch_start_x = pinch_start_y = None
            pinch_active = False
            release_count = 0
            pending_tap = None
            last_click = 0.0
            missing = 0
            previous_fist = False
            fist_started = None
            fist_clicked = False
            prev_scroll_y = None
            scroll_delta_smooth = 0.0
            last_status = "READY"

            def release_mouse():
                nonlocal mouse_down, pinch_active, release_count, pinch_started
                if mouse_down:
                    try:
                        pyautogui.mouseUp(button="left")
                    except Exception:
                        pass
                mouse_down = False
                pinch_active = False
                release_count = 0
                pinch_started = None

            try:
                while not _stop_event.is_set():
                    # Camera switching is performed on the tracking thread so the
                    # UI thread never releases a camera while it is being read.
                    requested = None
                    with camera_request_lock:
                        if camera_request["index"] is not None:
                            requested = camera_request["index"]
                            camera_request["index"] = None
                    if requested is not None and requested != active_camera_index:
                        old_index = active_camera_index
                        try:
                            if camera is not None:
                                camera.release()
                            candidate = _open_camera(cv2, requested, skip_static=False)
                            if candidate is not None:
                                candidate.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                                candidate.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                                candidate.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                                camera = candidate
                                active_camera_index = requested
                                publish_status(f"CAMERA {requested} ACTIVE")
                                missing = 0
                            else:
                                camera = _open_camera(cv2, old_index if old_index is not None else 0, skip_static=False)
                                active_camera_index = old_index
                                if camera is not None and camera.isOpened():
                                    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                                    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                                    camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                                publish_status(f"CAMERA {requested} UNAVAILABLE - RESTORED PREVIOUS")
                        except Exception as switch_exc:
                            publish_status(f"CAMERA SWITCH ERROR: {switch_exc}")
                    ok, frame = camera.read() if camera is not None else (False, None)
                    if not ok:
                        missing += 1
                        if missing > HAND_LOSS_GRACE:
                            release_mouse()
                        time.sleep(0.005)
                        continue

                    frame = cv2.flip(frame, 1)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    result = hands.process(rgb)
                    now = time.monotonic()
                    label = "MOVE INDEX FINGER"
                    ratio = 1.0

                    if result.multi_hand_landmarks:
                        missing = 0
                        lm = result.multi_hand_landmarks[0].landmark
                        drawing.draw_landmarks(frame, result.multi_hand_landmarks[0], mp_hands.HAND_CONNECTIONS)

                        # Cursor maps to screen. During a drag, response is high
                        # to reduce the feeling that the held object trails behind.
                        tip = lm[8]
                        nx = max(0.0, min(1.0, (tip.x - 0.04) / 0.92))
                        ny = max(0.0, min(1.0, (tip.y - 0.05) / 0.90))
                        with sensitivity_lock:
                            sensitivity = sensitivity_state["value"]
                        # Scale cursor travel around screen center; values above
                        # 100% make small hand movements travel farther.
                        tx = screen_w / 2 + (nx - 0.5) * screen_w * sensitivity
                        ty = screen_h / 2 + (ny - 0.5) * screen_h * sensitivity
                        tx = max(1, min(screen_w - 2, tx))
                        ty = max(1, min(screen_h - 2, ty))
                        alpha = 0.94 if mouse_down else CURSOR_SMOOTHING
                        if smooth_x is None:
                            smooth_x, smooth_y = tx, ty
                        else:
                            smooth_x += (tx - smooth_x) * alpha
                            smooth_y += (ty - smooth_y) * alpha
                        pyautogui.moveTo(int(smooth_x), int(smooth_y), _pause=False)

                        i_up = finger_up(lm, 8, 6)
                        m_up = finger_up(lm, 12, 10)
                        r_up = finger_up(lm, 16, 14)
                        p_up = finger_up(lm, 20, 18)
                        count = sum((i_up, m_up, r_up, p_up))
                        is_fist = count == 0
                        is_scroll = i_up and m_up and not r_up and not p_up

                        # Palm-width normalization is more robust than fixed pixel distance.
                        palm_width = max(distance(lm[5], lm[17]), 0.0001)
                        ratio = distance(lm[4], lm[8]) / palm_width
                        pinched = ratio < (PINCH_OFF if pinch_active else PINCH_ON)
                        pinch_allowed = not is_fist and not is_scroll

                        # A tap is counted on release; the second tap produces double-click.
                        # Drag only begins after a hold or meaningful finger movement.
                        if pinch_allowed and pinched:
                            if pinch_started is None:
                                pinch_started = now
                                pinch_start_x, pinch_start_y = lm[8].x, lm[8].y
                                release_count = 0
                            elapsed = now - pinch_started
                            moved = math.hypot(lm[8].x - pinch_start_x, lm[8].y - pinch_start_y)
                            if not pinch_active and (elapsed >= DRAG_HOLD or moved >= DRAG_MOVE):
                                pending_tap = None
                                pinch_active = True
                                pyautogui.mouseDown(button="left")
                                mouse_down = True
                                label = "DRAG STARTED"
                            elif pinch_active:
                                label = "DRAGGING"
                            else:
                                label = "PINCH DETECTED"
                            release_count = 0
                        else:
                            if pinch_active:
                                release_count += 1
                                if release_count >= RELEASE_FRAMES:
                                    release_mouse()
                                    label = "DROP"
                            elif pinch_started is not None:
                                duration = now - pinch_started
                                if duration <= TAP_MAX:
                                    if pending_tap is not None and now - pending_tap <= DOUBLE_TAP_WINDOW and now - last_click >= 0.18:
                                        pyautogui.doubleClick(interval=0.08, button="left")
                                        last_click = now
                                        pending_tap = None
                                        label = "DOUBLE PINCH - DOUBLE CLICK"
                                    else:
                                        pending_tap = now
                                        label = "PINCH TAP 1 - TAP AGAIN"
                                pinch_started = None
                                pinch_start_x = pinch_start_y = None
                            else:
                                if not pinch_active:
                                    label = "MOVE INDEX FINGER"

                        # If no second pinch arrives within the double-tap window,
                        # commit the pending tap as one normal left-click. Deferring
                        # briefly lets a second pinch remain a true double-click.
                        if pending_tap is not None and now - pending_tap > DOUBLE_TAP_WINDOW:
                            pyautogui.click(button="left")
                            last_click = now
                            pending_tap = None
                            label = "SINGLE PINCH - LEFT CLICK"

                        # Scroll pose: use the average vertical movement of index/middle tips.
                        if is_scroll and not mouse_down:
                            current_scroll_y = (lm[8].y + lm[12].y) / 2
                            if prev_scroll_y is not None:
                                delta = prev_scroll_y - current_scroll_y
                                if abs(delta) > SCROLL_DEADZONE:
                                    scroll_delta_smooth = (scroll_delta_smooth * (1 - SCROLL_SMOOTH)
                                                           + delta * SCROLL_SMOOTH)
                                    amount = int(scroll_delta_smooth * SCROLL_GAIN)
                                    if amount:
                                        pyautogui.scroll(amount)
                                        label = "FAST SCROLL"
                            prev_scroll_y = current_scroll_y
                        else:
                            prev_scroll_y = None
                            scroll_delta_smooth = 0.0

                        # Fist right-click once per held fist.
                        if is_fist:
                            if not previous_fist:
                                fist_started = now
                                fist_clicked = False
                            if fist_started is not None and not fist_clicked and now - fist_started >= FIST_RIGHT_CLICK_TIME:
                                release_mouse()
                                pyautogui.click(button="right")
                                fist_clicked = True
                                label = "FIST - RIGHT CLICK"
                            elif not fist_clicked:
                                label = "HOLD FIST FOR RIGHT CLICK"
                        else:
                            fist_started = None
                            fist_clicked = False
                        previous_fist = is_fist

                        cv2.putText(frame, "J.A.R.V.I.S. // OPTICAL TRACKING", (12, 25),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, (0, 230, 255), 2, cv2.LINE_AA)
                        cv2.putText(frame, label, (12, 52), cv2.FONT_HERSHEY_SIMPLEX,
                                    0.66, (0, 255, 180), 2, cv2.LINE_AA)
                        cv2.putText(frame, f"PINCH RATIO: {ratio:.2f}", (12, 78),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.48, (160, 220, 255), 1, cv2.LINE_AA)
                        last_status = label
                    else:
                        missing += 1
                        label = "HAND NOT DETECTED"
                        if missing > HAND_LOSS_GRACE:
                            release_mouse()
                            previous_fist = False
                            fist_started = None
                            fist_clicked = False
                            pinch_started = None
                            pending_tap = None
                            prev_scroll_y = None
                        cv2.putText(frame, label, (12, 35), cv2.FONT_HERSHEY_SIMPLEX,
                                    0.72, (0, 165, 255), 2, cv2.LINE_AA)
                        last_status = label

                    # Publish latest frame only; never block the tracking thread on UI.
                    publish_frame((frame, last_status, ratio))
            except Exception as exc:
                publish_status(f"ERROR: {exc}")
                print(f"[JARVIS HAND] Tracking error: {exc}")
            finally:
                try:
                    pyautogui.mouseUp(button="left")
                except Exception:
                    pass

        tracking_thread = threading.Thread(target=worker_loop, daemon=True)
        tracking_thread.start()
        _status = "Running"

        def update_ui():
            if _stop_event.is_set():
                try:
                    root.destroy()
                except Exception:
                    pass
                return
            special_status = None
            try:
                while True:
                    special_status = status_queue.get_nowait()
            except queue.Empty:
                pass
            if special_status:
                status_var.set(special_status)
            try:
                frame, label, ratio = frame_queue.get_nowait()
                # Resize in the UI thread only; no camera processing here.
                target_w = max(320, preview.winfo_width())
                target_h = max(180, min(300, preview.winfo_height()))
                fh, fw = frame.shape[:2]
                scale = min(target_w / fw, target_h / fh)
                size = (max(1, int(fw * scale)), max(1, int(fh * scale)))
                frame = cv2.resize(frame, size, interpolation=cv2.INTER_AREA)
                image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                photo = ImageTk.PhotoImage(image=image)
                preview.configure(image=photo, text="")
                preview.image = photo
                gesture_var.set(f"GESTURE: {label}    |    PINCH RATIO: {ratio:.2f}")
                if not special_status:
                    status_var.set("OPTICAL SENSOR ONLINE" if "NOT DETECTED" not in label else "SEARCHING FOR HAND")
            except queue.Empty:
                pass
            except tk.TclError:
                return
            root.after(15, update_ui)

        def on_close():
            _stop_event.set()
            try:
                root.destroy()
            except Exception:
                pass

        root.protocol("WM_DELETE_WINDOW", on_close)
        root.bind("<Escape>", lambda _event: on_close())
        root.after(30, update_ui)
        root.mainloop()

    except Exception as exc:
        _status = f"Error: {exc}"
        print(f"[JARVIS HAND] Error: {exc}")
    finally:
        _stop_event.set()
        try:
            if pyautogui is not None:
                pyautogui.mouseUp(button="left")
        except Exception:
            pass
        try:
            if camera is not None:
                camera.release()
        except Exception:
            pass
        try:
            if hands is not None:
                hands.close()
        except Exception:
            pass
        try:
            if root is not None:
                root.destroy()
        except Exception:
            pass
        _running = False
        _status = "Stopped"


if __name__ == "__main__":
    _hand_control()
