"""Apollo LED core: settings, LED triggers and the background engine (no UI).

The LED is driven by a list of triggers. Each trigger watches one source and,
while it is active, asks for one LED mode (on / slow blink / fast blink).
When several are active, the most urgent wins: fast > blink > on.
A manual override (off / on / blink / fast) beats all triggers.

Trigger sources:
  Program running   - active while a program is open
  Text file         - reads on/off/blink/fast (or true/false, 1/0) from a file
  Web URL           - polls a URL, optionally reading one field from JSON
  Local listener    - other apps call http://localhost:<port>/<channel>/<value>
  App notification  - active while an app's notifications are in the Windows
                      notification centre (see notify.py)

Settings are saved to:
  Windows: %APPDATA%/ApolloLED/config.json
  macOS:   ~/Library/Application Support/ApolloLED/config.json
"""
import json
import os
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

import psutil

from applog import log
from led import (DEFAULT_BLINK_MS, PanelConfigError, button_count, clean_pattern, find_panel, find_panels,
                 read_status, send_led, set_led_path)
from notify import AVAILABLE as NOTIFY_AVAILABLE, NotificationSource
from panels import MODELS, get_model, model_for_buttons

APP_NAME = "Apollo LED"

LED_MODES = ["off", "on", "blink", "fast"]
LED_MODE_LABELS = {"off": "Off", "on": "On", "blink": "Slow blink", "fast": "Fast blink",
                   "pattern": "Pattern"}
TRIGGER_MODES = ["on", "blink", "fast", "pattern"]   # what an active trigger can ask for
# Most urgent wins: Fast blink > Pattern > Slow blink > On
URGENCY = {"off": 0, "on": 1, "blink": 2, "pattern": 2.5, "fast": 3}
OVERRIDES = ["auto", "off", "on", "blink", "fast"]

SOURCES = [
    *([("notify", "App notification")] if NOTIFY_AVAILABLE else []),
    ("process", "Program running"),
    ("file", "Text file"),
    ("url", "Web URL"),
    ("http", "Local listener"),
]
SOURCE_LABELS = {**dict(SOURCES), "notify": "App notification"}

DEFAULT_RULE = {
    "name": "",
    "enabled": True,
    "source": "process",
    "mode": "on",
    "process_names": "",
    "file_path": "",
    "url": "",
    "url_json_key": "",
    "url_interval": 5,
    "channel": "led",
    "notify_apps": "",          # comma-separated app names, e.g. "Discord, Teams"
    "pattern": "",              # pattern name, for mode "pattern"
    "clear_after": 0,           # seconds after the trigger's last event it goes dark (0 = never)
    "clear_on_reset": False,    # notifications: a panel LED reset also removes them (Windows)
}

DEFAULT_CONFIG = {
    "override": "auto",         # auto = triggers decide
    "blink_ms": dict(DEFAULT_BLINK_MS),   # half-period (ms on = ms off) for slow / fast blink
    "patterns": [],             # recorded patterns: {"name": str, "steps": [ms on, ms off, ...]}
    "rules": [],
    "http_port": 8765,
    "button_names": {},
    "launch": {},               # button index -> program / file / link opened when it turns ON
    "button_names_mini": {},    # the same two, for the mini panel (see panels.py)
    "launch_mini": {},
    "panel_model": "auto",      # which panel to use: auto | full | mini
    "last_model": "full",       # the last panel seen (shown while none is plugged in)
    "theme": "system",          # system | dark | light
    "tray_hint_shown": False,
}

# Settings from v2.0 (one source at a time), converted on load.
_LEGACY_KEYS = ("source", "manual_mode", "process_names", "file_path", "url", "url_json_key",
                "url_interval", "when_on")


# -----------------------------------------------------------------------------
#  Config storage
# -----------------------------------------------------------------------------
def config_path():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "ApolloLED", "config.json")


def clean_channel(text):
    return re.sub(r"[^a-z0-9_-]", "", str(text).strip().lower()) or "led"


def normalize_rule(rule):
    r = dict(DEFAULT_RULE)
    rule = dict(rule or {})
    if "clear_after" not in rule and rule.get("notify_timeout"):    # older builds: minutes
        rule["clear_after"] = int(rule["notify_timeout"]) * 60
    r.update({k: v for k, v in rule.items() if k in DEFAULT_RULE})
    try:
        r["clear_after"] = max(0, int(r["clear_after"] or 0))
    except (TypeError, ValueError):
        r["clear_after"] = 0
    if r["source"] not in SOURCE_LABELS:
        r["source"] = "process"
    if r["mode"] not in TRIGGER_MODES:
        r["mode"] = "on"
    r["channel"] = clean_channel(r["channel"])
    r["clear_on_reset"] = bool(r["clear_on_reset"])
    return r


def _migrate(saved, cfg):
    """Turn a v2.0 single-source config into one trigger."""
    active = saved.get("source")
    if active == "manual" and saved.get("manual_mode") in TRIGGER_MODES:
        cfg["override"] = saved["manual_mode"]     # manual "off" = auto with nothing active
    mode = saved.get("when_on", "on")
    base = {k: saved[k] for k in _LEGACY_KEYS if k in saved}
    filled = {"process": "process_names", "file": "file_path", "url": "url"}
    rules = []
    # Keep every source that was set up; only the one that was selected stays enabled.
    for source in ("process", "file", "url", "http"):
        if source != active and not str(saved.get(filled.get(source), "")).strip():
            continue
        rules.append(normalize_rule({**base, "source": source, "name": SOURCE_LABELS[source],
                                     "mode": mode if mode in TRIGGER_MODES else "on",
                                     "enabled": source == active}))
    cfg["rules"] = rules


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))     # deep copy
    try:
        with open(config_path(), "r", encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        saved = {}
    cfg.update({k: v for k, v in saved.items() if k in DEFAULT_CONFIG})
    if "rules" not in saved and "source" in saved:
        _migrate(saved, cfg)
    for key in ("button_names", "button_names_mini"):
        names = cfg.get(key)
        cfg[key] = dict(names) if isinstance(names, dict) else {}
    for key in ("launch", "launch_mini"):
        launch = cfg.get(key)
        cfg[key] = {str(k): str(v) for k, v in launch.items() if str(v).strip()} if isinstance(launch, dict) else {}
    if cfg.get("panel_model") not in ("auto", *MODELS):
        cfg["panel_model"] = "auto"
    if cfg.get("last_model") not in MODELS:
        cfg["last_model"] = "full"
    rules = cfg.get("rules")
    cfg["rules"] = [normalize_rule(r) for r in rules] if isinstance(rules, list) else []
    if cfg.get("override") not in OVERRIDES:
        cfg["override"] = "auto"
    cfg["blink_ms"] = clean_blink(cfg.get("blink_ms"))
    pats = cfg.get("patterns")
    cfg["patterns"] = [{"name": str(p.get("name") or "Pattern"), "steps": clean_pattern(p.get("steps") or [])}
                       for p in (pats if isinstance(pats, list) else []) if isinstance(p, dict)]
    return cfg


def clean_blink(b):
    b = b if isinstance(b, dict) else {}
    out = {}
    for k, default in DEFAULT_BLINK_MS.items():
        try:
            out[k] = min(5000, max(20, int(b.get(k, default))))
        except (TypeError, ValueError):
            out[k] = default
    return out


def find_pattern(cfg, name):
    """Steps of the named pattern, or None."""
    for p in cfg.get("patterns", []):
        if p["name"] == name and p["steps"]:
            return p["steps"]
    return None


def save_config(cfg):
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, path)


# -----------------------------------------------------------------------------
#  Turning an input value into a trigger state
# -----------------------------------------------------------------------------
FALSY = {"", "0", "off", "false", "no", "none", "null", "disabled", "inactive"}


def classify(value):
    """Map any input value to 'on' / 'off' / 'blink' / 'fast' / 'unavailable'."""
    if value is None:
        return "unavailable"
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, (int, float)):
        return "on" if value else "off"
    text = str(value).strip().lower()
    if text in ("blink", "fast"):
        return text
    return "off" if text in FALSY else "on"


def rule_mode(value, rule):
    """LED mode a trigger asks for right now ('off' = inactive).

    Text 'blink' / 'fast' from the source overrides the trigger's own mode."""
    state = classify(value)
    if state in ("blink", "fast"):
        return state
    return rule["mode"] if state == "on" else "off"


def mode_label(rule):
    if rule["mode"] == "pattern":
        return f"Pattern: {rule['pattern'] or '?'}"
    return LED_MODE_LABELS[rule["mode"]]


def rule_summary(rule):
    src = rule["source"]
    if src == "process":
        detail = rule["process_names"] or "no program chosen"
    elif src == "file":
        detail = os.path.basename(rule["file_path"]) or "no file chosen"
    elif src == "url":
        detail = rule["url"] or "no URL"
    elif src == "notify":
        detail = rule["notify_apps"] or "no app chosen"
    else:
        detail = f"/{rule['channel']}/on"
    if rule["clear_after"]:
        detail += f" · off after {format_seconds(rule['clear_after'])}"
    return f"{SOURCE_LABELS[src]} · {detail}"


def format_seconds(s):
    s = int(s)
    if s < 60:
        return f"{s} s"
    m, s = divmod(s, 60)
    if m < 60:
        return f"{m} min" + (f" {s} s" if s else "")
    h, m = divmod(m, 60)
    return f"{h} h" + (f" {m} min" if m else "")


# -----------------------------------------------------------------------------
#  Sources - each poll(rule) returns the current raw input value (or None)
# -----------------------------------------------------------------------------
class ProcessSource:
    INTERVAL = 2.0

    def __init__(self):
        self._last = 0.0
        self._value = None
        self.events = 0   # bumps on every new event (used to clear an LED reset)

    def poll(self, cfg):
        now = time.monotonic()
        if now - self._last >= self.INTERVAL:
            self._last = now
            wanted = {n.strip().lower() for n in cfg["process_names"].split(",") if n.strip()}
            if not wanted:
                value = None
            else:
                value = any(
                    (p.info.get("name") or "").lower() in wanted
                    for p in psutil.process_iter(["name"])
                )
            if value != self._value:
                self._value = value
                self.events += 1
        return self._value


class FileSource:
    def __init__(self):
        self._sig = None
        self._value = None
        self.events = 0   # bumps on every save of the file

    def poll(self, cfg):
        path = cfg["file_path"]
        try:
            st = os.stat(path)
        except OSError:
            if self._sig is not None:
                self.events += 1          # file disappeared
            self._sig, self._value = None, None
            return None
        sig = (path, st.st_mtime_ns, st.st_size)
        if sig != self._sig:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    self._value = f.read(256).strip()
                self._sig = sig
                self.events += 1
            except OSError:
                self._value = None
        return self._value


def dig_json(data, key_path):
    """Follow a dot path like 'status.lights.0.on' into parsed JSON."""
    for part in key_path.split("."):
        if isinstance(data, list):
            data = data[int(part)]
        else:
            data = data[part]
    return data


class UrlSource:
    def __init__(self):
        self._value = None
        self._last = 0.0
        self._busy = False
        self._lock = threading.Lock()
        self.events = 0   # bumps when the fetched value changes

    def _fetch(self, url, key):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ApolloLED/1.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = resp.read(65536).decode("utf-8", errors="replace")
            value = dig_json(json.loads(body), key) if key else body
        except Exception:  # network error, bad JSON, missing key...
            value = None
        with self._lock:
            if value != self._value:
                self.events += 1
            self._value = value
            self._busy = False

    def poll(self, cfg):
        url = cfg["url"].strip()
        if not url:
            return None
        interval = max(1.0, float(cfg["url_interval"] or 5))
        now = time.monotonic()
        with self._lock:
            if not self._busy and now - self._last >= interval:
                self._last = now
                self._busy = True
                threading.Thread(
                    target=self._fetch, args=(url, cfg["url_json_key"].strip()), daemon=True
                ).start()
            return self._value


class HttpServer:
    """Tiny web server on 127.0.0.1 so other programs can drive listener triggers.

    GET  /<channel>/on       GET /<channel>?value=blink      POST /<channel>  (body: off)
    GET  /status             -> JSON with every channel's value
    Each listener trigger has its own channel; v2.0's /led/<value> is channel "led".
    """

    def __init__(self):
        self.values = {}
        self.events = {}      # per channel; bumps on every request, even with the same value
        self.server = None
        self.port = None
        self.error = None

    def set_value(self, channel, value):
        self.values[channel] = value
        self.events[channel] = self.events.get(channel, 0) + 1

    def start(self, port):
        if self.server and self.port == port:
            return
        self.stop()
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, code, payload):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                url = urlparse(self.path)
                parts = [unquote(p) for p in url.path.strip("/").split("/") if p]
                query = parse_qs(url.query)
                if not parts or parts[0] == "status":
                    self._reply(200, {"channels": srv.values})
                    return
                channel = clean_channel(parts[0])
                if len(parts) >= 2:
                    srv.set_value(channel, parts[1])
                elif "value" in query:
                    srv.set_value(channel, query["value"][0])
                self._reply(200, {"channel": channel, "value": srv.values.get(channel, "off")})

            def do_POST(self):
                parts = [p for p in urlparse(self.path).path.strip("/").split("/") if p]
                if len(parts) != 1 or parts[0] == "status":
                    self._reply(404, {"error": "POST to /<channel>"})
                    return
                channel = clean_channel(unquote(parts[0]))
                length = min(int(self.headers.get("Content-Length") or 0), 1024)
                srv.set_value(channel, self.rfile.read(length).decode("utf-8", "replace").strip())
                self._reply(200, {"channel": channel, "value": srv.values[channel]})

            def log_message(self, *args):
                pass  # keep quiet

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError as err:
            self.server, self.port, self.error = None, None, f"Port {port} unavailable: {err}"
            return
        self.port, self.error = port, None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.server, self.port = None, None


class HttpChannelSource:
    """One listener trigger's view of the shared server."""

    def __init__(self, server):
        self.server = server

    def poll(self, rule):
        return self.server.values.get(rule["channel"], "off")

    def events_for(self, rule):
        return self.server.events.get(rule["channel"], 0)


def make_source(rule, http):
    return {"process": ProcessSource, "file": FileSource, "url": UrlSource,
            "notify": NotificationSource}.get(
        rule["source"], lambda: HttpChannelSource(http))()


# -----------------------------------------------------------------------------
#  Background worker: evaluates the triggers and pushes changes to the panel
# -----------------------------------------------------------------------------
class Engine(threading.Thread):
    TICK = 0.25
    RESET_POLL = 0.5   # seconds between "was the LED reset?" checks

    def __init__(self, cfg):
        super().__init__(daemon=True)
        self.http = HttpServer()
        self._lock = threading.Lock()
        self.status = {"connected": False, "mode": "off", "pattern": None, "reset": False, "error": None,
                       "override": "auto", "winner": None, "rules": []}
        self._reset = False          # a panel button has darkened the LED
        self._reset_checked = 0.0
        self._stop_event = threading.Event()
        self._last_sent = None      # (mode, event count, config generation) last sent
        self._last_path = None
        self._config_gen = 0
        self.path = None   # current HID path of the panel (None = not plugged in)
        self._counts = {}  # HID path -> button count its firmware reports
        self._preview = None   # (mode, pattern, rule name, mode text, ends at, id) while previewing
        self._preview_id = 0
        self._set_config(cfg)
        pref = cfg.get("panel_model", "auto")
        self.model = get_model(pref if pref != "auto" else cfg.get("last_model", "full"))
        self.status["model"] = self.model.key

    def _set_config(self, cfg):
        rules = [normalize_rule(r) for r in cfg.get("rules", [])]
        with self._lock:
            self.cfg = {**cfg, "rules": rules}
            self.sources = [make_source(r, self.http) for r in rules]
            # per trigger: [event count, when the current event started, was active]
            self._timers = [[None, 0.0, False] for _ in rules]
        if any(r["enabled"] and r["source"] == "http" for r in rules):
            self.http.start(int(cfg.get("http_port", 8765)))
        else:
            self.http.stop()

    def resend(self):
        """Send the LED state again (e.g. after the app played a test pattern)."""
        self._last_sent = None

    def update_config(self, cfg):
        self._set_config(cfg)
        self._config_gen += 1       # Apply counts as a new event

    def stop(self):
        self._stop_event.set()

    PREVIEW_SECONDS = 4.0

    def preview(self, rule, seconds=None):
        """Briefly show a trigger's LED mode on the panel (e.g. right after it's saved),
        then go back to whatever the triggers say."""
        rule = normalize_rule(rule)
        mode, pattern = rule["mode"], None
        if mode == "pattern":
            pattern = find_pattern(self.cfg, rule["pattern"])
            if not pattern:
                mode = "on"
        self._preview_id += 1
        name = rule["name"] or SOURCE_LABELS[rule["source"]]
        self._preview = (mode, pattern, name, mode_label(rule) if pattern else LED_MODE_LABELS[mode],
                         time.monotonic() + (seconds or self.PREVIEW_SECONDS), self._preview_id)

    def _on_panel_reset(self, rules_st):
        """A panel button just reset the LED: clear the notifications of every active
        notification trigger that asks for it, so the button acknowledges them too."""
        with self._lock:
            rules, sources = self.cfg["rules"], self.sources
        for rule, src, st in zip(rules, sources, rules_st):
            if rule["enabled"] and rule["source"] == "notify" and rule["clear_on_reset"] and st["active"]:
                count = src.clear(rule)
                log(f"panel reset: clearing {count} notification(s) for "
                    f"'{rule['name'] or rule['notify_apps']}'")

    def pick_panel(self):
        """(path, model, note) of the panel to drive, following Settings › Panel type.

        Each newly plugged-in panel is asked once for its button count (10 = full, 2 = mini).
        `note` explains why a plugged-in panel isn't used."""
        paths = find_panels()
        self._counts = {p: c for p, c in self._counts.items() if p in paths}
        found = []
        for p in paths:
            if p not in self._counts:
                try:
                    self._counts[p] = button_count(p)
                except PanelConfigError:
                    self._counts[p] = None          # very old firmware: a full panel
                except Exception:
                    continue                        # busy right now; ask again next time
            found.append((p, model_for_buttons(self._counts[p])))
        want = self.cfg.get("panel_model", "auto")
        for p, m in found:
            if want == "auto" or m.key == want:
                return p, m, None
        if found:
            return None, None, (f"A {found[0][1].title.lower()} is plugged in, but Settings › Panel type "
                                f"is set to {get_model(want).title}.")
        return None, None, None

    def _evaluate(self):
        """Return (mode, pattern steps, total events, per-rule status, winner, override, error)."""
        with self._lock:
            cfg, sources, timers = self.cfg, self.sources, self._timers
        now = time.monotonic()
        rules_st, events, winner, best, errors = [], 0, None, "off", []
        for i, (rule, src, timer) in enumerate(zip(cfg["rules"], sources, timers)):
            value, mode, err, expired = None, "off", None, False
            if rule["enabled"]:
                try:
                    value = src.poll(rule)
                    mode = rule_mode(value, rule)
                    if mode == "pattern" and not find_pattern(cfg, rule["pattern"]):
                        mode = "on"           # pattern was deleted: plain on
                    rule_events = src.events_for(rule) if rule["source"] == "http" else src.events
                    events += rule_events
                    # "Turn off after": the timer restarts on each new event, or when the
                    # trigger becomes active; once it runs out the trigger goes dark.
                    if rule_events != timer[0] or (mode != "off" and not timer[2]):
                        timer[1] = now
                    timer[0], timer[2] = rule_events, mode != "off"
                    if rule["clear_after"] and mode != "off" and now - timer[1] >= rule["clear_after"]:
                        mode, expired = "off", True
                except Exception as e:    # never let a bad source kill the loop
                    err = str(e)
                if rule["source"] == "http" and self.http.error:
                    err = self.http.error
                if err:
                    errors.append(f"{rule['name'] or SOURCE_LABELS[rule['source']]}: {err}")
            rules_st.append({"value": value, "mode": mode, "active": mode != "off", "error": err,
                             "expired": expired,
                             "pattern": find_pattern(cfg, rule["pattern"]) if mode == "pattern" else None})
            if URGENCY[mode] > URGENCY[best]:
                best, winner = mode, i
        override = cfg.get("override", "auto")
        if override != "auto":
            best, winner = override, None
        pattern = rules_st[winner]["pattern"] if winner is not None else None
        return (best, pattern, events, rules_st, winner, override,
                "; ".join(dict.fromkeys(errors)) or None)

    def run(self):
        log("engine started")
        last_logged = None
        while not self._stop_event.is_set():
            mode, pattern, events, rules_st, winner, override, error = self._evaluate()
            rules = self.cfg["rules"]
            who = ((rules[winner]["name"] or SOURCE_LABELS[rules[winner]["source"]])
                   if winner is not None and winner < len(rules) else None)
            preview = self._preview
            if preview and time.monotonic() >= preview[4]:
                preview = self._preview = None
            if preview:
                mode, pattern = preview[0], preview[1]
                who = f"{preview[2]} (preview)"
            summary = (mode, who, error)
            if summary != last_logged:
                last_logged = summary
                log(f"LED {mode}" + (f" from trigger '{who}'" if who else "") + (f"  [error: {error}]" if error else ""))
            blink = clean_blink(self.cfg.get("blink_ms"))
            try:
                path, model, note = self.pick_panel()
            except Exception:
                path, model, note = None, None, None
            if model is not None:
                self.model = model
            elif self.cfg.get("panel_model", "auto") != "auto":
                self.model = get_model(self.cfg["panel_model"])
            if note:
                error = f"{error}; {note}" if error else note

            # Send when the mode changes OR a new event happens (same mode
            # included): any LED update also clears a button's "LED reset".
            state = (mode, tuple(pattern or ()), tuple(blink.values()), events, self._config_gen,
                     preview[5] if preview else None)
            if path is None:
                self._last_sent = self._last_path = None
                self._reset = False
            elif state != self._last_sent or path != self._last_path:
                try:
                    send_led(path, mode, blink_ms=blink, pattern=pattern)
                    self._last_sent, self._last_path = state, path
                    self._reset = False        # the panel clears it on any LED update
                except Exception as err:
                    error = f"Could not talk to panel: {err}"
                    self._last_sent = None
            elif mode != "off" and time.monotonic() - self._reset_checked >= self.RESET_POLL:
                # Has a panel button reset (darkened) the LED? Only worth asking
                # while it should be lit; each check briefly opens the device.
                self._reset_checked = time.monotonic()
                try:
                    reset = read_status(path)[1]
                    if reset and not self._reset:
                        self._on_panel_reset(rules_st)
                    self._reset = reset
                except Exception:
                    pass

            self.path = path
            self.status = {"connected": path is not None, "mode": mode, "pattern": pattern,
                           "reset": self._reset and mode != "off", "error": error,
                           "override": override, "winner": winner, "rules": rules_st,
                           "model": self.model.key,
                           "preview": {"name": preview[2], "label": preview[3]} if preview else None}
            self._stop_event.wait(self.TICK)

    def shutdown(self, turn_off=True):
        self.stop()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout=2)   # let the last LED write finish so "off" lands last
        self.http.stop()
        if turn_off:
            try:
                path = self.path or find_panel()
                if path:
                    set_led_path(path, "off")
            except Exception:
                pass
