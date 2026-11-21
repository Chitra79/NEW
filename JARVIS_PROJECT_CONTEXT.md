**# JARVIS PROJECT CONTEXT**
**## Purpose**
JARVIS (Mark LIV / Mark LV) is a native real-time desktop AI assistant and futuristic HUD application designed for multimodal voice conversation, system control, web automation, vision inspection, and tool-augmented desktop workflows. It connects to Google Gemini Live bidirectional streaming WebSocket models (\`gemini-2.5-flash\` / \`gemini-3.1-flash-live-preview\`), processes real-time bidirectional audio and live screen/webcam visuals, renders a reactive holographic HUD/avatar with custom QPainter graphics, and executes actions and plugins across macOS, Windows, and Linux.
\---
**## Technology Stack**
\- **\*\*Languages:\*\*** Python (3.11 – 3.13; minimum Python 3.11 required)
\- **\*\*Frameworks:\*\***
\- **\*\*Desktop GUI:\*\*** PyQt6 (Qt6, Widgets, Multimedia, Core, Gui)
\- **\*\*Remote Dashboard Server:\*\*** FastAPI + Uvicorn + WebSockets
\- **\*\*Runtime:\*\*** CPython on macOS (\`Darwin\`), Windows (\`win32\`), Linux (\`Linux\`)
\- **\*\*Important Dependencies:\*\***
\- \`PyQt6\` (GUI HUD, widgets, hardware-free software rendering via QPainter)
\- \`google-genai\` (Gemini Live bidirectional WebSockets, multimodal streaming)
\- \`sounddevice\` & \`numpy\` (real-time low-latency audio capture/playback, RMS, spectral processing)
\- \`playwright\` (Chromium and Firefox browser automation)
\- \`pyautogui\`, \`pyperclip\`, \`mss\`, \`opencv-python\`, \`Pillow\` (system automation, clipboard, screen capture, vision)
\- \`psutil\` (hardware and operating system telemetry)
\- \`cryptography\`, \`python-multipart\`, \`qrcode\` (remote dashboard security, tokens, pairing)
\- \`yt-dlp\` (HUD media streaming)
\- \`ddgs\`, \`requests\`, \`beautifulsoup4\` (web search and information retrieval)
\- \`openwakeword\` (optional local wake-word engine for "Hey Jarvis")
\- **\*\*Platform Detection:\*\*** \`config/\_\_init\_\_.py\` exports \`is_windows()\`, \`is_mac()\`, \`is_linux()\` based on \`platform.system()\` or the \`os_system\` field in \`api_keys.json\`. Actions import these from \`config\`.
\---
**## Project Structure**
\- \`main.py\` — Application entry point, \`JarvisLive\` controller, Gemini Live session management, audio loops, tool execution orchestration.
\- \`ui.py\` — Complete PyQt6 user interface, \`MainWindow\`, \`HudCanvas\` (reactor core / waveform / holographic avatar), interactive panels, settings, overlays, theme system. Includes \`JarvisAuthOverlay\` (futuristic password access lock screen with 5 states: LOCKED, AUTHENTICATING, SUCCESS, FAILED, TIMEOUT, masked password entry, and Daniel voiceover).
\- \`core/\` — Core subsystems:
\- \`action_loader.py\` — Auto-discovery and registration for built-in action modules (\`actions/\*.py\`).
\- \`plugin_loader.py\` — Auto-discovery, validation, isolation, and registry for drop-in plugins (\`plugins/\*.py\`).
\- \`avatar.py\` & \`avatar_mesh.py\` — Software-rendered 3D holographic wireframe head (MediaPipe canonical geometry via QPainter + NumPy).
\- \`audio_devices.py\` — OS audio device enumeration and management across CoreAudio, WASAPI, ALSA.
\- \`echo.py\` — Real-time acoustic echo guard and spectral subtraction.
\- \`viseme.py\` — Audio/transcript-driven lip synchronization stream.
\- \`gemini.py\` — Centralized one-shot Gemini call client with a multi-rung fallback ladder (Live throwaway session → pinned REST models → rolling \`-latest\` aliases). Used by actions and plugins that need a separate model call (vision parsing, code generation, structured JSON extraction) without touching the user's live conversation.
\- \`llm_client.py\` — Local LLM client supporting Ollama and OpenAI-compatible endpoints (LM Studio, LocalAI, Jan) for offline use.
\- \`wake_word.py\` — Offline local wake-word engine ("Hey Jarvis").
\- \`hotkey.py\` — Push-to-talk keyboard hook integration.
\- \`confirm.py\` — Human-in-the-loop security gate for irreversible actions (shutdown, destructive file ops). Issues a UI banner with CONFIRM/CANCEL; the model cannot bypass it because the token is issued by the interface, not by the model. Non-blocking: the model keeps talking while the banner is up.
\- \`undo.py\` — Shared reversible action stack (depth 10). Actions push a callable restoring the previous state; the user says "undo" and the model calls the \`undo\` inline tool.
\- \`installer.py\` — Dependency auto-installer invoked on first launch; checks for missing packages and installs only what is needed.
\- \`singing_voice.py\`, \`singing_music.py\`, \`singing_mixer.py\` — Singing subsystem: procedural vocal synthesis, instrumental track management, sidechain-ducked mixing with reverb convolution and soft-knee limiting.
\- \`prompt.txt\` — Base system instructions and behavioral directives for the assistant.
\- \`actions/\` — Built-in core actions exposing a \`TOOL\` dictionary:
\- System and automation: \`computer_control.py\`, \`computer_settings.py\`, \`desktop.py\`, \`open_app.py\`, \`file_controller.py\`, \`file_processor.py\`, \`system_monitor.py\`.
\- Web and external: \`browser_control.py\`, \`web_search.py\`, \`flight_finder.py\`, \`weather_report.py\`, \`youtube_video.py\`, \`video_player.py\`.
\- Productivity: \`code_helper.py\`, \`dev_agent.py\`, \`reminder.py\`, \`send_message.py\`, \`singing.py\`, \`game_updater.py\`.
\- Background: \`background_monitor.py\` (user-configured topic watching via DDG news, once daily), \`proactive.py\` (\`ProactiveEngine\` — context-aware, time-aware autonomous speech trigger after extended silence), \`screen_processor.py\` (screen and webcam capture for vision injection into Gemini Live), \`system_monitor.py\` (periodic hardware metric sampling).
\- \`plugins/\` — Drop-in extensible plugins exposing a \`PLUGIN\` dictionary and optional \`PLUGIN_SETTINGS\`:
\- \`chat_takeover.py\` — Vision-based chat monitoring and automatic replies.
\- \`document_review\.py\` — Contract/document visual and text analysis.
\- \`gmail_control.py\` — Gmail reading, drafting, searching, and sending via OAuth.
\- \`printer_control.py\` — Bambu and MQTT 3D printer telemetry and control.
\- \`quiz.py\` — Interactive visual quiz on the HUD with automated grading.
\- \`\_google_core.py\`, \`\_printer_core.py\` — Private plugin helpers (prefixed with \`\_\`).
\- \`\_template.py\` — Reference blueprint for new plugins.
\- \`memory/\` — State and configuration management:
\- \`memory_manager.py\` — Long-term semantic profile storage (\`long_term.json\`), recall ranking, and prompt formatting.
\- \`config_manager.py\` — Persistent user configuration read/write (\`config/api_keys.json\`), including PBKDF2-HMAC-SHA256 salted password hashing and verification.
\- \`dashboard/\` — Remote control web dashboard:
\- \`server.py\` — FastAPI application providing REST and WebSocket channels for mobile pairing and control.
\- \`static/\` — HTML/JS frontend assets for the mobile interface.
\- \`config/\` — Configuration directory storing \`api_keys.json\`, icons, and local certificates.
\- \`assets/\` — Static visual and media assets.
\---
**## Entry Points**
\- **\*\*Main Application:\*\*** \`main.py\` (\`def main():\`)
\- Instantiates \`JarvisUI("face.png")\`.
\- Starts background worker thread running \`JarvisLive(ui).run()\`.
\- Runs PyQt6 main event loop via \`ui.root.mainloop()\` (which wraps \`QApplication.exec()\`).
\- **\*\*UI:\*\*** \`ui.py\` (\`JarvisUI\`, \`MainWindow\`)
\- **\*\*Backend / Remote Dashboard:\*\*** \`dashboard/server.py\` (\`start_dashboard()\` initialized from \`main.py\`)
\- **\*\*Setup Script:\*\*** \`setup.py\` (CLI installation check, OS-filtered pip install, Playwright browser downloads)
\---
**## UI Architecture**
\- **\*\*UI Framework:\*\*** PyQt6 (Qt Widgets, Core, Gui, Multimedia)
\- **\*\*Main HUD:\*\*** \`HudCanvas(QWidget)\` inside \`MainWindow\`
\- Two visual centerpiece modes:

```
1\. \`face\`: 3D holographic wireframe avatar computed using NumPy projection and rendered with pure \`QPainter\` paths.

2\. \`human\` / \`reactor\`: Sci-fi concentric HUD circles, rotating phase rings, reactive audio spectrum ring, dynamic crosshairs, and corner frame markers.
```

\- Reactive audio waveform and halo lighting that expands and pulses based on live RMS amplitude.
\- Throttled rendering loop (60 Hz state stepping, \~30 Hz active paint, \~20 Hz idle paint, pause when minimized).
\- **\*\*Plugin UI integration:\*\*** Plugins interact with the HUD exclusively through \`JarvisUI\` methods like \`show_content(title, text)\`, \`show_quiz(topic, questions, grade)\`, \`show_review(title, summary, findings, unclear)\`. These methods emit thread-safe Qt signals that render content into the lower HUD content deck. Plugins do **\*\*not\*\*** create their own Qt widgets directly.
\- **\*\*Important Components:\*\***
\- \`MainWindow\` — Splitter layout containing left navigation sidebar, central HUD canvas, right expandable log panel, file drop zone, and bottom interactive content deck.
\- \`LogWidget\` — Colorized conversation history and diagnostic terminal stream.
\- \`FileDropZone\` / \`\_DropCanvas\` — Drag-and-drop file target supporting documents, code, images, and presentations.
\- \`\_CameraPreview\` — Live webcam and vision overlay feed.
\- Overlays: \`SetupOverlay\` (API keys), \`CustomizeOverlay\` (hue wheel theme picker), \`PluginManagerOverlay\` (plugin toggling), \`PluginSettingsOverlay\` (per-plugin configuration forms), \`AudioDeviceOverlay\` (mic/speaker selector), \`MemoryOverlay\` (memory editor), \`RemoteKeyOverlay\` (QR code pairing), \`ConfirmBanner\` (irreversible action gating).
\- **\*\*State Management:\*\***
\- UI states: \`INITIALISING\`, \`SLEEPING\`, \`LISTENING\`, \`THINKING\`, \`PROCESSING\`, \`SPEAKING\`, \`MUTED\`.
\- State changes are broadcast via PyQt signals (\`\_state_sig\`, \`\_log_sig\`, \`\_content_sig\`, \`\_quiz_sig\`, etc.) ensuring cross-thread safety from asynchronous backend workers.
\- **\*\*Styling & Theme:\*\***
\- Defined in class \`C\` in \`ui.py\` using dark cybernetic palettes: \`BG\` (\`#00060a\`), \`PANEL\` (\`#010d14\`), \`PRI\` (Teal \`#00d4ff\`), \`ACC\` (\`#ff6b00\`), \`ACC2\` (\`#ffcc00\`), \`GREEN\` (\`#00ff88\`), \`RED\` (\`#ff3355\`), \`TEXT\` (\`#8ffcff\`).
\- Dynamic live theming via \`apply_ui_accent(hex_code)\` and \`retheme_all_widgets()\`: performs mathematical HSV shifts across all active widgets without restarting.
\- **\*\*Animation System:\*\***
\- Driven by high-frequency \`QTimer\` timers calling \`\_step()\` and triggering selective \`update()\` repaints.
\- Math/phase-driven procedural interpolation (no heavy external animation frameworks).
\---
**## Backend Architecture**
\- **\*\*Backend:\*\*** Asynchronous Python \`asyncio\` event loop running in a dedicated background thread alongside the Qt UI main thread.
\- **\*\*Services:\*\***
\- \`JarvisLive\` — Central orchestrator managing the Gemini Live session, turn-taking, tool dispatch, and hardware streams.
\- \`SystemMonitor\` — Periodic background hardware metric sampler (CPU, RAM, GPU, thermals).
\- \`ProactiveEngine\` — Autonomous background observer evaluating opportune moments to speak or brief.
\- \`DashboardServer\` — Local FastAPI web server on port 8000/8001 providing encrypted phone control.
\- **\*\*APIs:\*\***
\- Google Gemini Live API (\`google.genai\` SDK) over persistent bi-directional WebSockets.
\- REST fallback to Gemini models for offline or secondary processing.
\- Local OS APIs via \`psutil\`, \`osascript\` (macOS), \`win32\` (Windows), \`subprocess\`.
\- **\*\*Communication:\*\***
\- Thread-to-Qt communication via Qt Signals (\`pyqtSignal\`).
\- Async-to-sync bridging using \`asyncio.run_in_executor()\` and \`asyncio.to_thread()\`.
\- Remote client-to-JARVIS communication via WebSockets authenticated with session tokens and AES-256 encrypted payloads.
\---
**## JARVIS Core**
\- **\*\*AI:\*\*** Google Gemini Live native audio model (\`gemini-2.5-flash\` or \`gemini-3.1-flash-live-preview\`).
\- **\*\*Command Processing:\*\***
\- Real-time spoken requests streamed as PCM audio.
\- Text input injected via \`ui.on_text_command\` through Gemini Live client turns.
\- Tool calls produced by Gemini Live function calling schema.
\- **\*\*Actions / Tools:\*\***
\- **\*\*Inline Tools:\*\*** Hardcoded in \`main.py\` due to direct session binding (\`system_status\`, \`screen_process\`, \`close_camera\`, \`save_memory\`, \`recall_memory\`, \`undo\`, \`manage_monitor\`, \`shutdown_jarvis\`).
\- **\*\*Discovered Actions:\*\*** Bundled in \`actions/\*.py\`, discovered at startup by \`core.action_loader.ActionRegistry\`.
\- **\*\*Memory System:\*\***
\- Two-tier storage architecture in \`memory/memory_manager.py\`:

```
1\. Core Prompt Memory: High-priority entries injected directly into the Gemini Live system instructions (capped by \`PROMPT_CORE_CHARS\` = 900 to ensure fast session startup).

2\. Long-term Disk Memory: Full JSON store in \`memory/long_term.json\` (up to 200,000 characters) searched on demand via \`recall_memory\`.
```

\- Categories: \`identity\`, \`preferences\`, \`projects\`, \`relationships\`, \`wishes\`, \`notes\`.
\- Automatic session summarization generated at shutdown and recalled for morning briefings.
\- **\*\*Events & Interruption:\*\***
\- Immediate audio draining and cancellation upon user speech or manual mute/interrupt.
\---
**## Voice System**
\- **\*\*Wake Word:\*\*** Optional local offline engine powered by \`openwakeword\` detecting "Hey Jarvis" at 16 kHz. Zero latency when disabled (idle thread only).
\- **\*\*STT (Speech-to-Text):\*\***
\- Primary: Native real-time streaming inside Gemini Live (direct 16 kHz mono int16 PCM over WebSocket).
\- Fallback / Offline: Faster-Whisper and Vosk implementations in \`core/stt.py\`.
\- **\*\*TTS (Text-to-Speech):\*\***
\- Primary: Native Gemini Live 24 kHz audio stream directly played via \`sounddevice.RawOutputStream\`.
\- Fallback / Offline: EdgeTTS, Kokoro neural TTS, ElevenLabs API in \`core/tts.py\`.
\- **\*\*Audio Pipeline:\*\***
\- Input: \`sounddevice.RawInputStream\` capturing 16 kHz 16-bit mono PCM into an async queue.
\- Output: \`sounddevice.RawOutputStream\` playing 24 kHz 16-bit mono PCM.
\- Device enumeration and hot-swapping via \`core/audio_devices.py\`.
\- **\*\*Voice State & Lip-sync:\*\***
\- Real-time RMS amplitude calculated directly from PCM buffers.
\- \`VisemeStream\` translates output transcripts and audio timestamps into mouth openness and width coordinates for the avatar.
\- **\*\*Interruption & Echo Guard:\*\***
\- \`core/echo.py\` (\`EchoGuard\`) performs spectral subtraction across frequency bands to distinguish user speech from speaker feedback, preventing the assistant from looping on its own voice.
\---
**## Plugin Architecture**
\- **\*\*Plugin Directory:\*\*** \`plugins/\`
\- **\*\*Discovery:\*\***
\- Handled by \`core.plugin_loader.discover_plugins(plugins_dir, core_tool_names, logger, notify)\`.
\- Scans \`plugins/\*.py\`.
\- Skips any file starting with an underscore (\`\_\`), e.g. \`\_template.py\`, \`\_google_core.py\`, \`\_\_init\_\_.py\`.
\- Dynamically imports modules using \`importlib.util\`.
\- **\*\*Registration & Validation:\*\***
\- Validated by \`\_validate(module, filename)\`.
\- Must expose a top-level \`PLUGIN\` dictionary:

```
\`\`\`python

PLUGIN = {

    "name": "unique_plugin_name",      # Regex: ^[a-zA-Z\_][a-zA-Z0-9\_]{0,63}$

    "description": "Natural language prompt routing description for Gemini.",

    "parameters": {

        "type": "OBJECT",

        "properties": { ... },

        "required": [ ... ],

    },

    "behavior": "BLOCKING" | "NON_BLOCKING",     # Optional (default BLOCKING)

    "scheduling": "WHEN_IDLE" | "SILENT" | "INTERRUPT", # Optional

}

\`\`\`
```

\- Must expose a top-level callable:

```
\`\`\`python

def run(parameters: dict, player=None, session_memory=None) -> str:

    ...

\`\`\`
```

\- Collision Guard: Rejected if name collides with an inline tool, a discovered action, or another plugin.
\- **\*\*Initialization & Lifecycle:\*\***
\- Discovered once at boot; cached in \`PluginRegistry\`.
\- Enable/disable state is dynamically evaluated from \`config/api_keys.json\` via \`get_plugin_enabled(name)\` without needing a restart.
\- Execution runs inside worker threads via \`asyncio.get_event_loop().run_in_executor()\`.
\- **\*\*Configuration (\`PLUGIN_SETTINGS\`):\*\***
\- Optional module-level dictionary \`PLUGIN_SETTINGS\`:

```
\`\`\`python

PLUGIN_SETTINGS = {

    "namespace": "my_namespace",

    "title": "Display Title",

    "fields": [

        {"key": "api_key", "label": "API Key", "type": "password"},

        {"key": "endpoint", "label": "Server URL", "type": "text"},

    ],

    "action": {"label": "Test Connection", "callback": test_fn}, # Optional

}

\`\`\`
```

\- Automatically rendered into the UI Settings tab; stored in \`config/api_keys.json\` under \`plugin_config\`.
\- **\*\*Communication with Core:\*\***
\- Returns a natural-language string spoken back to the user.
\- Interacts with UI through the \`player\` parameter (\`JarvisUI\` instance), allowing plugins to call \`player.write_log()\`, \`player.show_content()\`, \`player.show_quiz()\`, \`player.show_review()\`, or custom panel hooks.
\---
**## Existing Plugins**
1\. \`plugins/quiz.py\`
\- **\*\*Purpose:\*\*** Interactive verbal and visual test/quiz engine on the HUD.
\- **\*\*Operation:\*\*** Non-blocking; receives model-generated questions, displays them using \`player.show_quiz()\`, and delivers completion results back through \`on_text_command\`.
2\. \`plugins/document_review\.py\`
\- **\*\*Purpose:\*\*** Structured contract and document analysis.
\- **\*\*Operation:\*\*** Visualizes clauses, risk levels (\`serious\`, \`caution\`, \`note\`), and legal findings in the lower HUD deck via \`player.show_review()\`.
3\. \`plugins/gmail_control.py\`
\- **\*\*Purpose:\*\*** Voice-driven Gmail reading, searching, drafting, and sending.
\- **\*\*Operation:\*\*** OAuth authentication via \`plugins/\_google_core.py\`; integrates UI settings for OAuth client IDs and tokens.
4\. \`plugins/printer_control.py\`
\- **\*\*Purpose:\*\*** Bambu Lab and MQTT 3D printer monitoring and control.
\- **\*\*Operation:\*\*** Queries temperatures, print progress, and camera streams using MQTT/TCP.
5\. \`plugins/chat_takeover.py\`
\- **\*\*Purpose:\*\*** Autonomous chat assistant monitoring on-screen conversations via screenshot analysis and auto-replying in the active window.
\---
**## Important Services**
\- \`JarvisLive\` (\`main.py\`): Manages the full lifecycle of audio streaming, WebSocket connection to Gemini Live, tool invocation, and UI state synchronization.
\- \`JarvisUI\` / \`MainWindow\` (\`ui.py\`): Provides the primary Qt application interface, renders the animated HUD, and coordinates modal overlays.
\- \`ActionRegistry\` (\`core/action_loader.py\`): Automatically loads and dispatches bundled actions in \`actions/\`.
\- \`PluginRegistry\` (\`core/plugin_loader.py\`): Discovers, validates, enables/disables, and executes community and user plugins in \`plugins/\`.
\- \`MemoryManager\` (\`memory/memory_manager.py\`): Reads, writes, indexes, and summarizes long-term memory.
\- \`ConfigManager\` (\`memory/config_manager.py\`): Manages configuration parameters in \`config/api_keys.json\`.
\- \`DashboardServer\` (\`dashboard/server.py\`): Serves the local web dashboard for remote smartphone pairing.
\- \`EchoGuard\` (\`core/echo.py\`): Performs real-time acoustic echo suppression.
\---
**## State Management**
\- **\*\*Central UI State:\*\***
\- States: \`INITIALISING\` → \`SLEEPING\` ↔ \`LISTENING\` ↔ \`THINKING\` / \`PROCESSING\` ↔ \`SPEAKING\`.
\- Driven by \`JarvisLive\` events, pushed to \`JarvisUI.set_state(state)\` which emits \`\_state_sig\` to \`MainWindow\`.
\- \`HudCanvas\` adjusts color themes, halo intensity, and avatar/core rotation speeds based on the active state.
\- **\*\*Audio State:\*\***
\- Mute toggle (\`\_muted\`) gates microphone queue ingestion.
\- Wake word state (\`\_awake\`) toggles between sleeping (low-power listen) and awake (active Gemini Live session).
\- Push-to-talk (\`\_ptt_held\`) gates voice capture on key hold.
\- **\*\*Tool / Plugin State:\*\***
\- Plugin execution is non-blocking to the GUI thread; results flow from worker threads back through Qt signals or async event loops.
\---
**## Assets**
\- \`assets/\` — Icons, HUD reference artwork, static images.
\- \`core/face_model.obj\` — Canonical 3D face mesh geometry loaded by \`core/avatar_mesh.py\`.
\- \`config/jarvis.ico\` — Application window and tray icon.
\- \`dashboard/static/\` — Frontend web client files (HTML, CSS, JS, CryptoJS) for mobile remote control.
\---
**## Configuration**
\- **\*\*File:\*\*** \`config/api_keys.json\`
\- **\*\*Managed by:\*\*** \`memory/config_manager.py\`
\- **\*\*Fields:\*\***
\- \`gemini_api_key\`: Google Gemini API key.
\- \`assistant_name\`: Name used by the assistant (default: \`JARVIS\`).
\- \`user_name\`: User's preferred name or title.
\- \`ui_color\`: Primary UI theme accent hex code (default: \`#00d4ff\`).
\- \`hud_style\`: Central HUD visual style (\`face\` or \`human\`).
\- \`camera_index\`: Default webcam index for vision tools.
\- \`wake_word_enabled\`: Toggle for local wake word listener.
\- \`push_to_talk_enabled\`: Toggle for push-to-talk hotkey mode.
\- \`morning_brief_enabled\`: Toggle for startup morning briefing.
\- \`plugin_config\`: Namespaced dictionary of plugin-specific configurations and credentials.
\> *\*Security Note: Never commit or hardcode actual credentials, tokens, or private keys.\**
\---
**## Build / Run / Test**
\- **\*\*Run Application:\*\***
\`\`\`bash
./.venv/bin/python main.py
\`\`\`
*\*(Or \`python main.py\` with an activated Python 3.11+ virtual environment)\**
\- **\*\*One-time Setup / Verification:\*\***
\`\`\`bash
python setup.py
\`\`\`
\- **\*\*Install Dependencies:\*\***
\`\`\`bash
pip install -r requirements.txt
python -m playwright install chromium firefox
\`\`\`
\- **\*\*Syntax / Compilation Check:\*\***
\`\`\`bash
python -m py_compile main.py ui.py core/plugin_loader.py core/action_loader.py
\`\`\`
\---
**## Geolocation / Location System**
\- **\*\*No location or geolocation system currently exists in the codebase.\*\*** There is no GPS, IP-based geolocation, or coordinate storage. No latitude, longitude, or location plugin is present. Any future feature requiring user location would need to be built from scratch.
\---
**## Important Files**
\- \`main.py\` — Core live session loop, audio pump, Gemini Live connection, and tool routing.
\- \`ui.py\` — PyQt6 HUD, canvas rendering, theme engine, and overlay management.
\- \`core/plugin_loader.py\` — Discovery, validation, and registry for plugins.
\- \`core/action_loader.py\` — Discovery and dispatch for built-in action tools.
\- \`core/prompt.txt\` — Base system prompt defining assistant persona and behavior.
\- \`memory/memory_manager.py\` — Long-term profile memory, ranking, and persistence.
\- \`memory/config_manager.py\` — Configuration accessors for \`api_keys.json\`.
\- \`config/\_\_init\_\_.py\` — Platform detection helpers (\`is_windows()\`, \`is_mac()\`, \`is_linux()\`).
\- \`core/gemini.py\` — Centralized one-shot Gemini client with fallback ladder for actions/plugins.
\- \`core/confirm.py\` — Human-in-the-loop confirmation gate for irreversible operations.
\- \`core/undo.py\` — Shared reversible action undo stack.
\- \`actions/screen_processor.py\` — Screen and webcam capture for vision tools.
\- \`actions/proactive.py\` — \`ProactiveEngine\` for autonomous time-aware speech triggers.
\- \`actions/background_monitor.py\` — User-configured topic monitoring via DDG news.
\- \`plugins/\_template.py\` — Drop-in plugin template and contract guide.
\---
**## Architecture Relationships**
\`\`\`

```
          ┌──────────────────────────────────────────────────┐

          │                   main.py                        │

          │                 (JarvisLive)                     │

          └───┬─────────────┬──────────────┬─────────────┬───┘

              │             │              │             │

    WebSocket │             │              │             │

    Audio/Vis │       Qt    │        Calls │       Calls │

              ▼       Events▼              ▼             ▼

   ┌──────────────┐ ┌──────────────┐ ┌───────────┐ ┌───────────┐

   │ Gemini Live  │ │    ui.py     │ │ actions/  │ │ plugins/  │

   │    Server    │ │ (JarvisUI /  │ │ (Built-in │ │ (Drop-in  │

   │  (Google)    │ │  MainWindow) │ │  Actions) │ │  Plugins) │

   └──────────────┘ └──────┬───────┘ └───────────┘ └─────┬─────┘

                           │                             │

                           ▼                             ▼

                    ┌──────────────┐              ┌──────────────┐

                    │  HudCanvas   │              │ player.\*     │

                    │ (Avatar /    │◄─────────────┤ (UI Content/ │

                    │  Reactor)    │              │  Reviews)    │

                    └──────────────┘              └──────────────┘
```

\`\`\`
1\. **\*\*Audio Ingestion:\*\*** Microphone audio is captured via \`sounddevice\` in \`main.py\`, filtered through \`EchoGuard\`, and streamed over WebSocket to Gemini Live.
2\. **\*\*Audio Output:\*\*** Real-time PCM received from Gemini Live is scheduled onto the audio output stream, while its amplitude and visemes are sent via thread-safe signals to \`ui.py\` (\`HudCanvas\`) to animate the holographic face or reactor core.
3\. **\*\*Tool Invocation:\*\*** When Gemini Live returns a tool call, \`JarvisLive.\_execute_tool()\` inspects inline tools, \`ActionRegistry\`, and \`PluginRegistry\`.
4\. **\*\*Plugin Execution:\*\*** Plugins execute asynchronously in thread pools, interacting safely with \`JarvisUI\` using dedicated signal methods (\`show_content\`, \`show_quiz\`, \`show_review\`, etc.) and returning natural-language strings to resume the conversation.
\---
**## Extension Rules**
Follow these rules when adding or modifying functionality:
**### 1. Adding a New Plugin**
\- Place the single Python file in \`plugins/\` (e.g. \`plugins/my_tool.py\`).
\- Do **\*\*not\*\*** prefix with an underscore (\`\_\`) unless it is a private helper library.
\- Define \`PLUGIN = { "name": "...", "description": "...", "parameters": {...} }\`.
\- Implement \`def run(parameters: dict, player=None, session_memory=None) -> str:\`.
\- If user configuration is needed, define \`PLUGIN_SETTINGS = { ... }\`.
\- Use \`player.write_log()\` for logging; never raise unhandled exceptions out of \`run()\`.
\- Do **\*\*not\*\*** modify \`main.py\` or \`core/plugin_loader.py\` to register the plugin; discovery is completely automatic.
**### 2. Adding a Built-in Action**
\- Place the module in \`actions/\` (e.g. \`actions/my_action.py\`).
\- Define \`TOOL = { "name": "...", "description": "...", "parameters": {...}, "handler": my_handler }\`.
\- Discovery is handled automatically by \`core.action_loader.py\`.
**### 3. Adding UI Elements**
\- All UI components must use \`PyQt6\` and inherit from Qt widgets or overlays in \`ui.py\`.
\- Apply color tokens exclusively from class \`C\` (\`C.PRI\`, \`C.BG\`, \`C.PANEL\`, etc.) so the element responds to dynamic accent recoloring (\`apply_ui_accent\`).
\- Always communicate across threads using PyQt signals (\`pyqtSignal\`); never mutate UI widgets directly from worker threads or plugin routines.
\- High-frequency drawing belongs in \`QPainter\` inside \`paintEvent\` methods with throttling checks (\`isVisible()\`, \`isMinimized()\`).
**### 4. Adding Services or Background Monitors**
\- Run long-lived tasks in background threads or \`asyncio\` tasks initialized within \`JarvisLive\`.
\- Use thread locks or queues when sharing data between background workers and the live session loop.
\---
**## Known Limitations**
\- **\*\*Platform Specifics:\*\*** Certain desktop automation hooks (e.g., deep window controls, native brightness/volume) use platform-specific branches (\`osascript\` on macOS, \`win32\` on Windows).
\- **\*\*Gemini Live Requirements:\*\*** Real-time voice interaction requires a valid Gemini API key with access to Live WebSocket endpoints.
\- **\*\*Headless Environments:\*\*** The application requires a display server for PyQt6 GUI initialization (\`QApplication\`).
\- **\*\*Software Rendering:\*\*** The holographic avatar and reactor HUD run on CPU via QPainter software rasterization; keeping paint operations lightweight and throttled is critical for performance.
\---
**## Last Verified**
\- **\*\*Date:\*\*** October 2, 2026
\- **\*\*Release Target:\*\*** MARK LIV / MARK LV