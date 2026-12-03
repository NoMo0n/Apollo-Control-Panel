"""Watch other apps' notifications, for the "App notification" trigger.

Windows (10 1809+ / 11): reads the notification centre. Only each
    notification's id, app name, app id and time are read - never its text.
macOS: apps can't read each other's notifications, so this reads the red
    badge counts on Dock icons instead (Discord, Slack, Mail, Messages...).
    Needs Accessibility permission for Apollo LED.

A single background thread polls; every App-notification trigger reads from it.
Both systems are reduced to the same shape: a set of "notes", each with an id,
an app name, an app id and a timestamp. On macOS a badge of 3 is three notes.
"""
import re
import subprocess
import sys
import threading
import time

from applog import log

IS_MAC = sys.platform == "darwin"
AVAILABLE = IS_MAC
if sys.platform == "win32":
    try:
        import asyncio

        from winrt.windows.ui.notifications import NotificationKinds
        from winrt.windows.ui.notifications.management import (UserNotificationListener,
                                                               UserNotificationListenerAccessStatus)
        AVAILABLE = True
    except Exception:  # bindings missing or Windows too old
        pass

if IS_MAC:
    ACCESS_HELP = ("Apollo LED needs Accessibility access to read Dock badges: System Settings › "
                   "Privacy & Security › Accessibility, turn on Apollo LED, then restart the app.")
else:
    ACCESS_HELP = ("Windows notification access is off. Turn on Settings › Privacy & security › "
                   "Notifications › 'Let apps access your notifications'.")

# Every Dock item's name and badge ("" when it has none), one per line.
_DOCK_SCRIPT = '''
tell application "System Events" to tell process "Dock"
    set out to ""
    repeat with e in (UI elements of list 1)
        try
            set b to value of attribute "AXStatusLabel" of e
            if b is missing value then set b to ""
            set out to out & (name of e) & tab & b & linefeed
        end try
    end repeat
    return out
end tell
'''


def _norm(text):
    """Lowercase letters and digits only, so 'Spotify Music' matches 'SpotifyAB.SpotifyMusic'."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


# Registered notification senders that aren't apps a person would pick.
_SKIP_IDS = re.compile(r"^(Microsoft\.Explorer\.Notification\.|NotifyIconGeneratedAumid_|Windows\.SystemToast\.|"
                       r"Windows\.ActionCenter\.|Windows\.Defender\.|PlatformExperienceHelper|\{|"
                       r"ApolloSwitch\.|Microsoft\.Windows\.DynamicLighting)", re.I)


def _name_from_id(aumid):
    """Readable fallback name for an app id with no Start menu entry."""
    m = re.match(r"com\.squirrel\.([^.]+)\.", aumid, re.I)        # Electron apps: Slack, Discord...
    if m:
        part = m.group(1)
    else:                                                          # packaged: Pub.AppName_hash!Entry
        entry = aumid.partition("!")[2].split(".")[-1]
        if entry and entry.lower() != "app" and entry.isalpha():   # Office.Desktop!Excel -> Excel
            part = entry
        else:
            part = aumid.split("!")[0].split("_")[0].split(".")[-1]
    part = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", part)              # CamelCase -> Camel Case
    return part[:1].upper() + part[1:]


def registered_windows_apps():
    """Names of apps registered to send Windows notifications (ever, not just now)."""
    import winreg
    ids = []
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Notifications\Settings") as key:
            i = 0
            while True:
                try:
                    ids.append(winreg.EnumKey(key, i))
                except OSError:
                    break
                i += 1
    except OSError:
        return []
    start = {}
    try:   # Start menu names, keyed by app id
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-StartApps | ForEach-Object { $_.AppID + [char]9 + $_.Name }"],
            capture_output=True, text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW).stdout
        for line in out.splitlines():
            aid, _, name = line.partition("\t")
            if aid and name:
                start[aid.strip().lower()] = name.strip()
    except Exception:
        pass
    names = set()
    for aid in ids:
        name = start.get(aid.lower())
        if not name and _SKIP_IDS.match(aid):
            continue
        names.add(name or _name_from_id(aid))
    return sorted((n for n in names if n), key=str.lower)


def _badge_count(text):
    text = text.strip()
    if not text:
        return 0
    digits = "".join(ch for ch in text if ch.isdigit())
    return min(int(digits), 99) if digits else 1     # "•" or "!" badges count as one


class NotificationWatcher:
    INTERVAL = 2.0 if IS_MAC else 1.0

    def __init__(self):
        self.lock = threading.Lock()
        self.notes = {}         # id -> (app name, app id, created: unix time)
        self.seen_apps = set()  # app names seen this session (for the app picker)
        self.error = None
        self.registered = []    # Windows: every app registered for notifications
        self._to_clear = set()  # Windows: notification ids to remove from the notification centre
        self._thread = None

    def start(self):
        """Begin polling (no-op if already running or unavailable). Safe to call often:
        it also restarts the watcher if its thread ever stopped."""
        if not AVAILABLE or (self._thread and self._thread.is_alive()):
            return
        if self._thread is not None:
            log("notification watcher had stopped - restarting")
        self._thread = threading.Thread(target=self._run_mac if IS_MAC else self._run_windows,
                                        daemon=True)
        self._thread.start()

    def _set_error(self, error):
        if error != self.error:
            log(f"notifications: {error or 'OK'}")
        self.error = error

    # ---- Windows -------------------------------------------------------------
    def _run_windows(self):
        # Never give up: right after login (app started hidden by "Start with Windows")
        # the notification platform may not be ready yet, so every step is retried.
        loop = asyncio.new_event_loop()
        listener, allowed, next_request = None, False, 0.0
        while True:
            try:
                if not self.registered:
                    self.registered = registered_windows_apps()
                if listener is None:
                    listener = UserNotificationListener.current
                if not allowed:
                    allowed = (listener.get_access_status() == UserNotificationListenerAccessStatus.ALLOWED)
                if not allowed and time.monotonic() >= next_request:
                    next_request = time.monotonic() + 10
                    status = loop.run_until_complete(listener.request_access_async())
                    allowed = status == UserNotificationListenerAccessStatus.ALLOWED
                if not allowed:
                    self._set_error(ACCESS_HELP)
                else:
                    self._remove_requested(listener)
                    notes = loop.run_until_complete(listener.get_notifications_async(NotificationKinds.TOAST))
                    self._update_windows(notes)
                    self._set_error(None)
            except Exception as err:
                self._set_error(f"Could not read notifications: {err}")
                listener, allowed = None, False      # start fresh next time
                time.sleep(4)
            time.sleep(self.INTERVAL)

    def _remove_requested(self, listener):
        with self.lock:
            ids, self._to_clear = self._to_clear, set()
        for nid in ids:
            try:
                listener.remove_notification(nid)
            except Exception as err:          # already dismissed, or no longer allowed
                log(f"notifications: couldn't remove one: {err}")

    def clear(self, ids):
        """Remove these notifications from the notification centre (Windows only; done on
        the watcher's thread within a second). macOS badges can't be cleared by other apps."""
        if IS_MAC or not ids:
            return
        with self.lock:
            self._to_clear.update(ids)

    def _update_windows(self, notes):
        fresh = {}
        for n in notes:
            try:
                info = n.app_info
                name = info.display_info.display_name or ""
                aumid = info.app_user_model_id or ""
            except Exception:
                name, aumid = "", ""
            try:
                created = n.creation_time.timestamp()
            except Exception:
                old = self.notes.get(n.id)
                created = old[2] if old else time.time()
            fresh[n.id] = (name, aumid, created)
        with self.lock:
            self.notes = fresh
            self.seen_apps.update(v[0] for v in fresh.values() if v[0])

    # ---- macOS ------------------------------------------------------------------
    def _run_mac(self):
        while True:
            try:
                r = subprocess.run(["osascript", "-e", _DOCK_SCRIPT], capture_output=True,
                                   text=True, timeout=10)
                if r.returncode != 0:
                    err = r.stderr.strip()
                    self._set_error(ACCESS_HELP if any(s in err for s in ("-1719", "-25211", "assistive", "not allowed"))
                                    else f"Could not read Dock badges: {err}")
                else:
                    self._update_mac(r.stdout)
                    self._set_error(None)
            except Exception as err:
                self._set_error(f"Could not read Dock badges: {err}")
            time.sleep(self.INTERVAL)

    def _update_mac(self, text):
        now = time.time()
        fresh, names = {}, set()
        for line in text.splitlines():
            name, _, badge = line.partition("\t")
            name = name.strip()
            if not name or name == "missing value":
                continue
            names.add(name)
            for i in range(_badge_count(badge)):
                nid = f"{name}#{i}"
                old = self.notes.get(nid)
                fresh[nid] = (name, name, old[2] if old else now)
        with self.lock:
            self.notes = fresh
            self.seen_apps.update(names)

    # ---- queries --------------------------------------------------------------------
    def matching(self, apps):
        """[(id, created unix time)] of notes whose app name or id contains any of `apps`."""
        wanted = [w for w in (_norm(a) for a in apps.split(",")) if w]
        if not wanted:
            return []
        with self.lock:
            items = list(self.notes.items())
        return [(nid, created) for nid, (name, aumid, created) in items
                if any(w in _norm(name) or w in _norm(aumid) for w in wanted)]

    def app_names(self):
        with self.lock:
            names = set(self.seen_apps) | set(self.registered)
            names.update(v[0] for v in self.notes.values() if v[0])
        return sorted(names, key=str.lower)


WATCHER = NotificationWatcher()


class NotificationSource:
    """Trigger source: active while the chosen apps have notifications waiting
    (Windows: in the notification centre; macOS: a Dock badge).

    Value = number of matching notifications (ones older than the rule's timeout
    are ignored). Each new notification is a new event, which also clears a
    panel button's LED reset."""

    def __init__(self):
        self._known = set()
        self.events = 0
        self._primed = False
        WATCHER.start()

    def clear(self, rule):
        """Remove the rule's matching notifications. Returns how many were asked to go."""
        ids = [nid for nid, _ in WATCHER.matching(rule.get("notify_apps", ""))]
        WATCHER.clear(ids)
        return len(ids)

    def poll(self, rule):
        WATCHER.start()                  # revives the watcher if it ever stopped
        if not AVAILABLE:
            raise RuntimeError("App notifications need Windows 10/11 or macOS.")
        if WATCHER.error:
            raise RuntimeError(WATCHER.error)
        apps = rule.get("notify_apps", "")
        timeout = float(rule.get("clear_after") or 0)   # ignore notifications older than this
        now = time.time()
        ids = {nid for nid, created in WATCHER.matching(apps) if not timeout or now - created < timeout}
        if ids - self._known and self._primed:
            self.events += 1
        self._known = ids
        self._primed = True
        return len(ids) if apps.strip() else None
