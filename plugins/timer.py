import threading
import time
import re

PLUGIN = {
    "name": "timer",
    "description": (
        "Manage background timers for JARVIS. Use this tool to create new timers, "
        "check the remaining time on active timers, scrap/cancel specific running timers by label, "
        "add/subtract time, or exactly set an existing active timer to a specific new duration."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": "The action to perform: 'create', 'check', 'scrap' (cancel), 'add' (modify relative time), or 'set' (set exact new remaining time for an existing timer).",
                "enum": ["create", "check", "scrap", "add", "set"]
            },
            "duration": {
                "type": "STRING",
                "description": "Duration for the timer written out fully in words (e.g., '6 minutes 30 seconds', '10 minutes', '30 seconds', '1 hour 30 minutes'). Never use decimals like 6.5 minutes."
            },
            "label": {
                "type": "STRING",
                "description": "Optional name, label, or ID for the timer (e.g., 'pizza', 'laundry', '1'). Required when modifying, setting exact time, or scrapping a specific timer."
            }
        },
        "required": ["action"]
    },
}

ACTIVE_TIMERS = {}
TIMER_COUNTER = 1
timers_lock = threading.Lock()
STORED_PLAYER = None

def format_seconds_to_natural(total_seconds: int) -> str:
    
    if total_seconds <= 0:
        return "0 seconds"
    
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    
    parts = []
    if hours > 0:
        parts.append(f"{hours} hour{'s' if hours > 1 else ''}")
    if minutes > 0:
        parts.append(f"{minutes} minute{'s' if minutes > 1 else ''}")
    if seconds > 0 or not parts:
        parts.append(f"{seconds} second{'s' if seconds > 1 else ''}")
        
    return " ".join(parts)

def parse_duration_to_seconds(duration_str: str, allow_negative: bool = False) -> int:
    
    if not duration_str:
        return 0
    
    is_negative = False
    clean_str = duration_str.strip()
    if clean_str.startswith("-"):
        is_negative = True
        clean_str = clean_str[1:]
    
    total_seconds = 0
    
    decimal_matches = re.findall(r'(\d*\.\d+)\s*(?:hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)', clean_str, re.IGNORECASE)
    if decimal_matches:
        val = float(decimal_matches[0])
        if any(u in clean_str.lower() for u in ['hour', 'hr', 'h']):
            total_seconds += int(val * 3600)
        elif any(u in clean_str.lower() for u in ['min', 'm']) and not any(u in clean_str.lower() for u in ['sec', 's']):
            total_seconds += int(val * 60)
        elif any(u in clean_str.lower() for u in ['sec', 's']):
            total_seconds += int(val)
    else:
        hours = re.findall(r'(\d+)\s*(?:hour|hr|h)', clean_str, re.IGNORECASE)
        minutes = re.findall(r'(\d+)\s*(?:minute|min|m)', clean_str, re.IGNORECASE)
        seconds = re.findall(r'(\d+)\s*(?:second|sec|s)', clean_str, re.IGNORECASE)

        if hours:
            total_seconds += int(hours[0]) * 3600
        if minutes:
            total_seconds += int(minutes[0]) * 60
        if seconds:
            total_seconds += int(seconds[0])

        if not hours and not minutes and not seconds:
            digits = re.findall(r'(\d+)', clean_str)
            if digits:
                total_seconds = int(digits[0]) * 60

    if is_negative and allow_negative:
        return -total_seconds
    return total_seconds

def timer_worker(timer_id: int, label: str):
    
    while True:
        with timers_lock:
            if timer_id not in ACTIVE_TIMERS:
                return
            
            data = ACTIVE_TIMERS[timer_id]
            remaining = data["end_time"] - time.time()
            
            if remaining <= 0:
                del ACTIVE_TIMERS[timer_id]
                break
        
        time.sleep(min(1.0, max(0.1, remaining)))

    display_label = f" for your {label}" if label else ""
    notification_instruction = f"Say out loud right now: Sir, your timer{display_label} has expired."
    
    global STORED_PLAYER
    if STORED_PLAYER and hasattr(STORED_PLAYER, "request_say"):
        try:
            STORED_PLAYER.request_say(notification_instruction)
        except Exception:
            pass

def run(parameters: dict, player=None, session_memory=None) -> str:
    global TIMER_COUNTER, STORED_PLAYER
    if player:
        STORED_PLAYER = player

    action = parameters.get("action", "").lower()
    duration_str = parameters.get("duration", "")
    label = parameters.get("label", "").strip()

    try:
        if action == "create":
            total_secs = parse_duration_to_seconds(duration_str)
            if total_secs <= 0:
                return "Sir, please specify a valid positive duration for the timer."

            natural_duration = format_seconds_to_natural(total_secs)

            with timers_lock:
                t_id = TIMER_COUNTER
                TIMER_COUNTER += 1
                
                t = threading.Thread(target=timer_worker, args=(t_id, label), daemon=True)
                ACTIVE_TIMERS[t_id] = {
                    "label": label or f"Timer #{t_id}",
                    "end_time": time.time() + total_secs,
                    "original_duration": total_secs,
                    "thread": t
                }
                t.start()

            timer_name = f"'{label}'" if label else f"#{t_id}"
            return f"Timer {timer_name} set for {natural_duration}. I will notify you when it expires, Sir."

        elif action == "check":
            with timers_lock:
                if not ACTIVE_TIMERS:
                    return "Sir, there are currently no active timers running."
                
                status_parts = []
                now = time.time()
                for t_id, data in ACTIVE_TIMERS.items():
                    remaining = int(data["end_time"] - now)
                    if remaining < 0:
                        remaining = 0
                    time_left_str = format_seconds_to_natural(remaining)
                    status_parts.append(f"Timer {data['label']} with {time_left_str} remaining")
                
                return "Sir, active timers: " + ", ".join(status_parts) + "."

        elif action == "add":
            delta_secs = parse_duration_to_seconds(duration_str, allow_negative=True)
            if delta_secs == 0:
                return "Sir, please specify how much time to add or subtract."
            
            natural_delta = format_seconds_to_natural(abs(delta_secs))

            with timers_lock:
                if not ACTIVE_TIMERS:
                    return "Sir, there are no active timers to modify."
                
                matched_id = None
                if label:
                    for t_id, data in ACTIVE_TIMERS.items():
                        if label.lower() in data['label'].lower() or str(t_id) == label:
                            matched_id = t_id
                            break
                elif len(ACTIVE_TIMERS) == 1:
                    matched_id = list(ACTIVE_TIMERS.keys())[0]

                if not matched_id:
                    return f"Sir, I couldn't find a specific active timer matching '{label}'."

                ACTIVE_TIMERS[matched_id]["end_time"] += delta_secs
                if ACTIVE_TIMERS[matched_id]["end_time"] < time.time():
                    ACTIVE_TIMERS[matched_id]["end_time"] = time.time()

                timer_label = ACTIVE_TIMERS[matched_id]['label']
                action_word = "added to" if delta_secs > 0 else "subtracted from"
                return f"Sir, I have {action_word} timer '{timer_label}' by {natural_delta}."

        elif action == "set":
            new_secs = parse_duration_to_seconds(duration_str)
            if new_secs < 0:
                return "Sir, please specify a valid positive remaining time."

            natural_new = format_seconds_to_natural(new_secs)

            with timers_lock:
                if not ACTIVE_TIMERS:
                    return "Sir, there are no active timers running to update."

                matched_id = None
                if label:
                    for t_id, data in ACTIVE_TIMERS.items():
                        if label.lower() in data['label'].lower() or str(t_id) == label:
                            matched_id = t_id
                            break
                elif len(ACTIVE_TIMERS) == 1:
                    matched_id = list(ACTIVE_TIMERS.keys())[0]

                if not matched_id:
                    return f"Sir, I couldn't find an active timer matching '{label}' to set."

                ACTIVE_TIMERS[matched_id]["end_time"] = time.time() + new_secs
                timer_label = ACTIVE_TIMERS[matched_id]['label']
                return f"Sir, I have set the remaining time for timer '{timer_label}' to exactly {natural_new}."

        elif action == "scrap":
            with timers_lock:
                if not ACTIVE_TIMERS:
                    return "Sir, there are no active timers to scrap."
                
                if label:
                    matched_ids = [t_id for t_id, data in ACTIVE_TIMERS.items() if label.lower() in data['label'].lower() or str(t_id) == label]
                    if not matched_ids:
                        return f"Sir, I couldn't find any active timer matching '{label}'."
                    
                    for t_id in matched_ids:
                        del ACTIVE_TIMERS[t_id]
                    return f"Sir, I have cancelled the timer for '{label}'."
                else:
                    count = len(ACTIVE_TIMERS)
                    ACTIVE_TIMERS.clear()
                    return f"Sir, I have scrapped all {count} active timer(s)."

        else:
            return f"Sir, I am unfamiliar with the action '{action}'."

    except Exception as e:
        return f"Sir, an error occurred while processing the timer: {e}"