import asyncio
import gc
import time
import lvgl as lv
import net
import clocktime
import settings
import device
from . import cgm
from . import alerts
from . import ui

NAME = "CYGM_Vobot"
VERSION = "1.1.0"
CAN_BE_AUTO_SWITCHED = True
ICON = f"A:apps/{NAME}/resources/icon.png"

POLL_SECS = 90
HEARTBEAT_SECS = 900
HEARTBEAT_URL = "https://cygm.me/api/heartbeat.php"
MAX_BACKOFF = 900
AUTH_BACKOFF = 300
SAFETY = ("Secondary display only: keep your official CGM app or receiver and its alerts on. "
          "Not for treatment decisions; always confirm on your official CGM system before dosing or treating.")

_app_mgr = None
_scr = None
_ui = None
_cfg = {}
_cfg_sig = None
_source = None
_th = cgm.thresholds({})
_history = cgm.History()
_engine = alerts.Engine()
_led = alerts.LedClock()
_fx = alerts.Effects(_led)
_status = ""
_next_poll = 0
_errors = 0
_busy = False
_last_tick = -1
_test_until = 0
_dialog = None
_dialog_kind = None

ALARMS = (alerts.URGENT_LOW, alerts.LOW, alerts.HIGH, alerts.URGENT_HIGH, alerts.GAP)
ALARM_NAMES = {alerts.URGENT_LOW: "Urgent low", alerts.LOW: "Low", alerts.HIGH: "High",
               alerts.URGENT_HIGH: "Urgent high", alerts.GAP: "No data"}
MAIN_MENU = ALARMS + ("volume", "alarm_light", "alarm_clock", "led_clock", "units", "test")
MAIN_LABELS = {"volume": "Volume", "alarm_light": "Flash light", "alarm_clock": "Flash clock",
               "led_clock": "Glucose on clock", "units": "Units", "test": "Test alarm"}
ALARM_LABELS = {"on": "Alarm", "level": "Level", "tone": "Tone", "test": "Test"}
# Urgent low has no switch: it always alarms.
ALARM_SWITCHES = (alerts.LOW, alerts.HIGH, alerts.URGENT_HIGH, alerts.GAP)
SWITCHES = {"alarm_light": True, "alarm_clock": True, "led_clock": True}
TONE_OPTIONS = [(alerts.TONE_LABELS[t], t) for t in alerts.TONE_NAMES]
VOLUMES = (25, 50, 75, 100)
LEVEL_STEP = 5
TEST_SECS = 12
_menu = {"alarm": None, "i": 0, "main_i": 0, "edit": None}
_last_cfg_read = -1000
_next_beat = 0


def get_settings_json():
    return {
        "title": "CYGM_Vobot",
        "category": "Health",
        "form": [
            {"type": "select", "name": "source", "caption": "Data source", "default": "dexcom",
             "options": [("Dexcom Share", "dexcom"), ("LibreLinkUp", "libre"), ("Nightscout", "nightscout")],
             "tip": SAFETY},
            {"type": "input", "name": "dex_user", "caption": "Dexcom username", "default": "",
             "attributes": {"maxLength": 64, "placeholder": "Dexcom account (the sharer)"}},
            {"type": "input", "name": "dex_pass", "caption": "Dexcom password", "default": "",
             "attributes": {"maxLength": 64}},
            {"type": "select", "name": "dex_region", "caption": "Dexcom region", "default": "us",
             "options": [("United States", "us"), ("Outside US", "ous"), ("Japan", "jp")]},
            {"type": "input", "name": "llu_email", "caption": "LibreLinkUp email", "default": "",
             "attributes": {"maxLength": 64, "placeholder": "Follower account email"}},
            {"type": "input", "name": "llu_pass", "caption": "LibreLinkUp password", "default": "",
             "attributes": {"maxLength": 64}},
            {"type": "select", "name": "llu_region", "caption": "LibreLinkUp region", "default": "auto",
             "options": [("Automatic", "auto"), ("US", "us"), ("EU", "eu"), ("EU 2", "eu2"), ("Germany", "de"),
                         ("France", "fr"), ("Japan", "jp"), ("Asia Pacific", "ap"), ("Australia", "au"),
                         ("UAE", "ae"), ("Canada", "ca"), ("Latin America", "la"), ("Russia", "ru")]},
            {"type": "input", "name": "ns_url", "caption": "Nightscout URL", "default": "",
             "attributes": {"maxLength": 120, "placeholder": "https://your-site.example"}},
            {"type": "input", "name": "ns_token", "caption": "Nightscout API token", "default": "",
             "attributes": {"maxLength": 64, "placeholder": "Optional, read access"}},
            {"type": "radio", "name": "units", "caption": "Units", "default": "mgdl",
             "options": [("mg/dL", "mgdl"), ("mmol/L", "mmol")]},
            {"type": "input", "name": "urgent_low", "caption": "Urgent low (mg/dL)", "default": "55",
             "attributes": {"maxLength": 2}, "tip": "40 to 90. The urgent low alarm is always on."},
            {"type": "select", "name": "urgent_low_tone", "caption": "Urgent low tone", "default": "triple",
             "options": TONE_OPTIONS},
            {"type": "input", "name": "low", "caption": "Low (mg/dL)", "default": "80",
             "attributes": {"maxLength": 3}},
            {"type": "switch", "name": "low_on", "caption": "Low alarm", "default": True},
            {"type": "select", "name": "low_tone", "caption": "Low tone", "default": "double", "options": TONE_OPTIONS},
            {"type": "input", "name": "high", "caption": "High (mg/dL)", "default": "180",
             "attributes": {"maxLength": 3}},
            {"type": "switch", "name": "high_on", "caption": "High alarm", "default": True},
            {"type": "select", "name": "high_tone", "caption": "High tone", "default": "double", "options": TONE_OPTIONS},
            {"type": "input", "name": "urgent_high", "caption": "Urgent high (mg/dL)", "default": "250",
             "attributes": {"maxLength": 3}},
            {"type": "switch", "name": "urgent_high_on", "caption": "Urgent high alarm", "default": True},
            {"type": "select", "name": "urgent_high_tone", "caption": "Urgent high tone", "default": "triple",
             "options": TONE_OPTIONS},
            {"type": "switch", "name": "gap_on", "caption": "No data alarm (20 minutes without a reading)",
             "default": True},
            {"type": "select", "name": "gap_tone", "caption": "No data tone", "default": "long", "options": TONE_OPTIONS},
            {"type": "switch", "name": "alarm_light", "caption": "Flash the light red during alarms", "default": True},
            {"type": "switch", "name": "alarm_clock", "caption": "Flash ALRM on the LED clock during alarms",
             "default": True},
            {"type": "select", "name": "volume", "caption": "Alert volume", "default": "100",
             "options": [("25%", "25"), ("50%", "50"), ("75%", "75"), ("100%", "100")]},
            {"type": "switch", "name": "led_clock", "caption": "Show glucose on the LED clock", "default": True},
        ],
    }


def _now():
    try:
        return clocktime.now()
    except Exception:
        return -1


def _flag(key, default):
    v = _cfg.get(key, default)
    return v if isinstance(v, bool) else str(v).lower() in ("1", "true", "on", "yes")


def _volume():
    try:
        return min(100, max(0, int(_cfg.get("volume", 100))))
    except ValueError:
        return 100


def _load_config():
    global _cfg, _cfg_sig, _source, _th, _status, _next_poll, _errors
    try:
        _cfg = (_app_mgr.config() if _app_mgr else None) or {}
    except Exception:
        _cfg = {}
    _th = cgm.thresholds(_cfg)
    sig = tuple(str(_cfg.get(k, "")) for k in ("source", "dex_user", "dex_pass", "dex_region", "llu_email",
                                                 "llu_pass", "llu_region", "ns_url", "ns_token"))
    if sig == _cfg_sig:
        return
    _cfg_sig = sig
    _history.clear()
    _next_poll = 0
    _errors = 0
    _status = ""
    try:
        _source = cgm.make_source(_cfg)
    except cgm.CgmError as e:
        _source = None
        _status = str(e)


def _device_id():
    # Random rather than the MAC, same as the CYGM firmware.
    try:
        cfg = _app_mgr.config() or {}
    except Exception:
        cfg = {}
    did = cfg.get("device_id", "")
    if len(did) != 32:
        import os
        import binascii
        did = binascii.hexlify(os.urandom(16)).decode()
        cfg["device_id"] = did
        try:
            _app_mgr.config(cfg)
        except Exception:
            pass
    return did


async def _heartbeat(now):
    global _next_beat
    _next_beat = now + HEARTBEAT_SECS
    try:
        st, _ = await cgm.http("GET", "%s?id=%s&v=%s&hw=vobot" % (HEARTBEAT_URL, _device_id(), VERSION))
        print(NAME, "heartbeat", st)
    except Exception as e:
        print(NAME, "heartbeat failed:", e)


async def _poll():
    global _busy, _status, _next_poll, _errors
    now = _now()
    if _busy or now < 0 or now < _next_poll or _source is None or not net.connected():
        return
    _busy = True
    try:
        try:
            gap = _history.gap(now)
            if isinstance(_source, cgm.Libre):
                rows = await _source.fetch(now, gap, clocktime.tzoffset())
            else:
                rows = await _source.fetch(now, gap)
            _history.merge(rows, now)
            _errors = 0
            _status = "" if rows or _history.latest() else "No recent readings from " + _source.label
            _next_poll = now + POLL_SECS
        except cgm.AuthError as e:
            _errors += 1
            _status = str(e)
            _next_poll = now + AUTH_BACKOFF
        except Exception as e:
            _errors += 1
            _status = "Connection problem, retrying (" + str(e)[:40] + ")"
            _next_poll = now + min(MAX_BACKOFF, POLL_SECS * (1 << min(_errors, 4)))
        if now >= _next_beat:
            await _heartbeat(now)
    finally:
        _busy = False
        gc.collect()
    _evaluate()


def _evaluate():
    now = _now()
    reading = _history.latest()
    kind = _engine.update(reading, now, _th, {k: _switch(k + "_on") for k in ALARM_SWITCHES})
    if kind != _dialog_kind or _ui is not None or not _dialog_alive():
        _close_dialog()
    if kind:
        _alarm(kind)
        if _ui is None and _dialog is None:
            _open_dialog(kind, reading)
        if _switch("alarm_clock"):
            # ALRM owns the LED clock until the alarm ends.
            return
    elif now < _test_until:
        return
    else:
        _fx.stop()
    if _switch("led_clock") and _source is not None:
        try:
            _led.show(alerts.led_groups(reading[1] if reading else None, _cfg.get("units") == "mmol",
                                        cgm.is_stale(reading, now)))
        except Exception:
            _led.release()
    else:
        _led.release()


def _ack():
    global _test_until
    _test_until = 0
    _engine.ack(_now(), _history.latest())
    _close_dialog()
    _evaluate()


def _open_dialog(kind, reading):
    # With another app on screen, a system dialog lets the knob answer the alarm.
    global _dialog, _dialog_kind
    mmol = _cfg.get("units") == "mmol"
    if kind == alerts.GAP:
        body = "No new reading for 20 minutes"
    else:
        body = cgm.fmt_value(reading[1], mmol) + (" mmol/L" if mmol else " mg/dL")
    button = "Acknowledge" if kind == alerts.URGENT_LOW else "Snooze 30 min"

    def on_key(res):
        global _dialog, _dialog_kind
        if _dialog is d[0]:
            _dialog, _dialog_kind = None, None
        if res == lv.KEY.ENTER and _engine.active == kind:
            _ack()

    d = [None]
    try:
        _dialog = d[0] = _app_mgr.custom_dialog(title=alerts.TITLE[kind], content=body, confirm=button, cb=on_key,
                                         style=_app_mgr.DIALOG.WARNING)
        _dialog_kind = kind
    except Exception as e:
        print(NAME, "alarm dialog failed:", e)


def _dialog_alive():
    # The dock deletes the pop-up when another app changes screens, without calling back.
    if _dialog is None:
        return True
    try:
        return _dialog.is_valid()
    except Exception:
        return False


def _close_dialog():
    global _dialog, _dialog_kind
    d = _dialog
    _dialog, _dialog_kind = None, None
    if d is not None:
        try:
            d.delete()
        except Exception:
            pass


def _clock_text():
    try:
        dt = clocktime.datetime()
        h, m = dt[3], dt[4]
    except Exception:
        return ""
    if settings.hour24():
        return "%02d:%02d" % (h, m)
    return "%d:%02d %s" % (h % 12 or 12, m, "PM" if h >= 12 else "AM")


def _state():
    now = _now()
    msg = None
    reading = _history.latest()
    if _source is None:
        msg = ("Set up CYGM_Vobot", _status or "Open this app's settings on the device web settings page "
               "and choose Dexcom Share, LibreLinkUp or Nightscout.")
    elif now < 0:
        msg = ("Waiting for the clock", "Readings are dated, so the device clock must be set first.")
    elif reading is None:
        if not net.connected():
            msg = ("No network", "Connect the device to Wi-Fi. Readings will appear once it is online.")
        else:
            msg = ("Connecting to " + _source.label, _status or "Fetching readings...")
    status = _status
    if not status and not net.connected():
        status = "No network: showing the last reading"
    prev = _history.rows[-2][1] if len(_history.rows) > 1 else 0
    night = False
    try:
        night = device.in_nightstand_mode()
    except Exception:
        pass
    return {
        "now": now, "msg": msg, "reading": reading, "history": _history, "th": _th,
        "mmol": _cfg.get("units") == "mmol", "status": status,
        "delta": cgm.fmt_delta(_history.delta(), prev, _cfg.get("units") == "mmol"),
        "source": _source.label if _source else "", "clock": _clock_text(),
        "night": night, "alert": _engine.active,
        "menu": _menu_state() if _ui and _ui.page == "settings" else None,
    }


def _refresh():
    if _ui is not None:
        try:
            _ui.render(_state())
        except Exception as e:
            print(NAME, "render failed:", e)


def _on_key(key):
    if _engine.active:
        if key == lv.KEY.ENTER:
            _ack()
            _ui.sig = None
        return
    if _ui.page == "settings":
        _menu_key(key)
    elif _ui.page == "chart":
        if key in (lv.KEY.LEFT, lv.KEY.RIGHT):
            _ui.cycle_hours(1 if key == lv.KEY.LEFT else -1)
        elif key in (lv.KEY.ENTER, lv.KEY.ESC):
            _ui.page = "home"
            _ui.sig = None
            _app_mgr.enter_root_page()
    elif key == lv.KEY.ENTER:
        _menu.update(alarm=None, i=0, main_i=0, edit=None)
        _ui.page = "settings"
        _app_mgr.leave_root_page()
    elif key in (lv.KEY.LEFT, lv.KEY.RIGHT) and _history.latest():
        _ui.page = "chart"
        _app_mgr.leave_root_page()


def _switch(key):
    # Per-alarm switches fall back to the old single alerts switch.
    return _flag(key, SWITCHES[key] if key in SWITCHES else _flag("alerts", True))


def _tone(kind):
    t = _cfg.get(kind + "_tone")
    return t if t in alerts.TONES else alerts.DEFAULT_TONE[kind]


def _alarm(kind):
    _fx.start(kind, _volume(), _switch("alarm_light"), _switch("alarm_clock"), _tone(kind))


def _save(key, value):
    cfg = dict(_app_mgr.config() or {})
    # Pin every level to what is in effect now, so moving one never shifts another.
    for k in ("urgent_low", "low", "high", "urgent_high"):
        cfg[k] = str(_th[k])
    cfg[key] = value
    _app_mgr.config(cfg)
    _load_config()


def _level_bounds(key):
    # Same limits cgm.thresholds() enforces, so a saved level is never moved.
    if key == "urgent_low":
        return cgm.URGENT_LOW_MIN, min(cgm.URGENT_LOW_MAX, _th["low"] - 1)
    if key == "low":
        return _th["urgent_low"] + 1, min(150, _th["high"] - 10)
    if key == "high":
        return _th["low"] + 10, min(350, _th["urgent_high"])
    return _th["high"], 400


def _menu_items():
    a = _menu["alarm"]
    if a is None:
        return MAIN_MENU
    return ("on", "tone", "test") if a == alerts.GAP else ("on", "level", "tone", "test")


def _level_text(kind):
    mmol = _cfg.get("units") == "mmol"
    n = _menu["edit"] if _menu["edit"] is not None else _th[kind]
    return cgm.fmt_value(n, mmol) + (" mmol/L" if mmol else " mg/dL")


def _testing():
    return _now() < _test_until


def _menu_state():
    a = _menu["alarm"]
    rows = []
    for k in _menu_items():
        if a is not None:
            label = ALARM_LABELS[k]
            if k == "on":
                v = "Always on" if a == alerts.URGENT_LOW else ("On" if _switch(a + "_on") else "Off")
            elif k == "level":
                v = _level_text(a)
            elif k == "tone":
                v = alerts.TONE_LABELS[_tone(a)]
            else:
                v = "Playing" if _testing() else "Press"
        elif k in ALARMS:
            label = ALARM_NAMES[k] + " >"
            if k != alerts.URGENT_LOW and not _switch(k + "_on"):
                v = "Off"
            elif k == alerts.GAP:
                v = "On"
            else:
                v = _level_text(k)
        else:
            label = MAIN_LABELS[k]
            if k in SWITCHES:
                v = "On" if _switch(k) else "Off"
            elif k == "volume":
                v = "%d%%" % _volume()
            elif k == "units":
                v = "mmol/L" if _cfg.get("units") == "mmol" else "mg/dL"
            else:
                v = "Playing" if _testing() else "Press"
        rows.append((label, v))
    title = "Settings" if a is None else ALARM_NAMES[a] + " alarm"
    return (title, _menu["i"], _menu["edit"] is not None, tuple(rows))


def _test(kind):
    global _test_until
    if _testing():
        _test_until = 0
        _fx.stop()
    elif _now() >= 0:
        _test_until = _now() + TEST_SECS
        _alarm(kind)


def _menu_key(key):
    a = _menu["alarm"]
    items = _menu_items()
    k = items[_menu["i"]]
    if _menu["edit"] is not None:
        if key in (lv.KEY.LEFT, lv.KEY.RIGHT):
            lo, hi = _level_bounds(a)
            step = LEVEL_STEP if key == lv.KEY.LEFT else -LEVEL_STEP
            _menu["edit"] = min(hi, max(lo, _menu["edit"] + step))
        elif key == lv.KEY.ENTER:
            _save(a, str(_menu["edit"]))
            _menu["edit"] = None
        elif key == lv.KEY.ESC:
            _menu["edit"] = None
        return
    if key in (lv.KEY.LEFT, lv.KEY.RIGHT):
        _menu["i"] = (_menu["i"] + (1 if key == lv.KEY.LEFT else -1)) % len(items)
    elif key == lv.KEY.ESC:
        if a is None:
            _ui.page = "home"
            _app_mgr.enter_root_page()
        else:
            _menu.update(alarm=None, i=_menu["main_i"])
    elif key != lv.KEY.ENTER:
        return
    elif a is not None:
        if k == "on":
            if a != alerts.URGENT_LOW:
                _save(a + "_on", not _switch(a + "_on"))
        elif k == "level":
            _menu["edit"] = _th[a]
        elif k == "tone":
            names = alerts.TONE_NAMES
            t = names[(names.index(_tone(a)) + 1) % len(names)]
            _save(a + "_tone", t)
            _fx.preview(t, _volume())
        else:
            _test(a)
    elif k in ALARMS:
        _menu.update(alarm=k, main_i=_menu["i"], i=0)
    elif k in SWITCHES:
        _save(k, not _switch(k))
    elif k == "volume":
        v = _volume()
        _save(k, str(VOLUMES[(VOLUMES.index(v) + 1) % len(VOLUMES)] if v in VOLUMES else 100))
    elif k == "units":
        _save(k, "mgdl" if _cfg.get("units") == "mmol" else "mmol")
    else:
        _test(alerts.HIGH)


def _on_event(e):
    # A knob press sends KEY ENTER on press and CLICKED on release (also after a
    # press that opened the app), so only the key counts.
    if e.get_code() != lv.EVENT.KEY:
        return
    try:
        _on_key(e.get_key())
    except Exception as ex:
        print(NAME, "key failed:", ex)
    _refresh()


async def on_boot(apm):
    global _app_mgr
    _app_mgr = apm
    asyncio.create_task(_service())


async def _service():
    # The dock may boot into another app and never start this one, so alarms
    # can't wait for the lifecycle hooks.
    while _app_mgr is not None:
        await asyncio.sleep(1)
        if _ui is None:
            try:
                await on_running_background()
            except Exception as e:
                print(NAME, "service failed:", e)


async def on_start():
    global _scr, _ui, _last_cfg_read
    _load_config()
    _last_cfg_read = _now()
    if not _scr:
        _scr = lv.obj()
        _scr.set_style_bg_color(lv.color_hex(0x000000), 0)
        _scr.add_event_cb(_on_event, lv.EVENT.ALL, None)
        lv.screen_load(_scr)
    _app_mgr.enter_root_page()
    group = lv.group_get_default()
    group.add_obj(_scr)
    lv.group_focus_obj(_scr)
    group.set_editing(True)
    _ui = ui.UI(_scr)
    _refresh()


async def on_stop():
    global _scr, _ui
    _ui = None
    if _scr:
        _scr.clean()
        _scr.delete_async()
        _scr = None
        _app_mgr.leave_root_page()
    if not _engine.active:
        _fx.stop()


async def on_destroy():
    global _app_mgr
    _app_mgr = None
    _fx.stop()
    _led.release()


def _maybe_reload(now):
    global _last_cfg_read
    if now >= 0 and now - _last_cfg_read >= POLL_SECS:
        _last_cfg_read = now
        _load_config()


async def on_running_foreground():
    global _last_tick
    now = _now()
    _maybe_reload(now)
    if not _busy and now >= 0 and now >= _next_poll:
        asyncio.create_task(_poll())
    if now != _last_tick:
        _last_tick = now
        _evaluate()
        _refresh()


async def on_running_background():
    now = _now()
    _maybe_reload(now)
    if not _busy and now >= 0 and now >= _next_poll:
        asyncio.create_task(_poll())
    _evaluate()
