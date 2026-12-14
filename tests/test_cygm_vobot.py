"""Host-side tests for CYGM_Vobot under CPython with the device modules stubbed.

Run: python3 tests/test_cygm_vobot.py
"""
import asyncio
import json
import os
import sys
import time
import types
import unittest

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "CYGM_Vobot")

# MicroPython shims
time.ticks_ms = lambda: int(time.monotonic() * 1000)
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
asyncio.sleep_ms = lambda ms: asyncio.sleep(ms / 1000)

NOW = [1765400000]


def _mod(name, **kw):
    m = types.ModuleType(name)
    m.__dict__.update(kw)
    sys.modules[name] = m
    return m


class Periph:
    def __init__(self, name, log):
        self.name, self.log, self.held, self.enabled, self.count = name, log, False, True, 8

    def acquire(self):
        self.held = True
        self.log.append((self.name, "acquire"))
        return True

    def release(self):
        self.held = False
        self.log.append((self.name, "release"))
        return True

    def __getattr__(self, attr):
        def call(*a):
            self.log.append((self.name, attr) + a)
            return True
        return call


PLOG = []
_mod("peripherals", buzzer=Periph("buzzer", PLOG), ambient_light=Periph("light", PLOG),
     led_clock=Periph("led", PLOG), screen=types.SimpleNamespace(screen_resolution=(320, 240)))
TIMERS = []


class FakeLvTimer:
    def __init__(self, cb, period, data):
        self.cb, self.period, self.live = cb, period, True
        TIMERS.append(self)

    def delete(self):
        self.live = False


NET = {"up": True}
_mod("net", connected=lambda: NET["up"])
_mod("clocktime", now=lambda: NOW[0], tzoffset=lambda: -18000,
     datetime=lambda: (2026, 12, 11, 14, 5, 0, 3, 345))
_mod("settings", hour24=lambda: False)
NIGHT = {"on": False}
_mod("device", in_nightstand_mode=lambda: NIGHT["on"])


class _AnyMeta(type):
    def __getattr__(cls, name):
        return Any()


class Any(metaclass=_AnyMeta):
    """LVGL stand-in: every attribute and call returns another Any."""
    created = []

    def __init__(self, *a, **k):
        Any.created.append(a)

    def __getattr__(self, name):
        return Any()

    def __call__(self, *a, **k):
        return Any()

    def __or__(self, o):
        return self


class KEY:
    LEFT, RIGHT, ENTER, ESC = 20, 19, 10, 27


class EVENT:
    KEY, CLICKED, ALL = 1, 2, 3


class LvLine(Any):
    points = []

    def set_points(self, pts, n):
        assert len(pts) == n and all(isinstance(p["x"], int) and isinstance(p["y"], int) for p in pts)
        LvLine.points.append(pts)


class LvLabel(Any):
    texts = []
    LONG = Any()

    def set_text(self, t):
        assert isinstance(t, str)
        LvLabel.texts.append(t)


lv = _mod("lvgl", KEY=KEY, EVENT=EVENT, obj=Any, label=LvLabel, line=LvLine, timer_create=FakeLvTimer)
lv.__getattr__ = lambda name: Any()

# Fake network
ROUTES = []  # (method, url substring, status, payload) consumed in order of match
CALLS = []


class Resp:
    def __init__(self, status, payload):
        self.status_code, self._p = status, payload

    async def json(self):
        if isinstance(self._p, Exception):
            raise self._p
        return json.loads(json.dumps(self._p))

    def close(self):
        pass


async def fake_request(method, url, headers=None, data=None):
    CALLS.append((method, url, headers or {}, json.loads(data) if data else None))
    for i, (m, frag, st, payload) in enumerate(ROUTES):
        if m == method and frag in url:
            ROUTES.pop(i)
            return Resp(st, payload)
    raise OSError("no route for %s %s" % (method, url))


_mod("arequests", request=fake_request)

sys.path.insert(0, APP)
import cgm  # noqa: E402
import alerts  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def ms(ts):
    return ts * 1000


def dex_rec(ts, v, trend="Flat"):
    return {"WT": "Date(%d)" % ms(ts), "ST": "Date(%d)" % ms(ts), "DT": "Date(%d-0500)" % ms(ts),
            "Value": v, "Trend": trend}


def libre_ts(ts):
    tm = time.gmtime(ts)
    h = tm.tm_hour % 12 or 12
    return "%d/%d/%d %d:%02d:%02d %s" % (tm.tm_mon, tm.tm_mday, tm.tm_year, h, tm.tm_min, tm.tm_sec,
                                         "PM" if tm.tm_hour >= 12 else "AM")


TH = {"urgent_low": 55, "low": 80, "high": 180, "urgent_high": 250}


class Parsers(unittest.TestCase):
    def test_dexcom_ts(self):
        self.assertEqual(cgm.parse_dexcom_ts("Date(1731645818222)"), 1731645818)
        self.assertEqual(cgm.parse_dexcom_ts("/Date(1731645818222+0000)/"), 1731645818)
        self.assertEqual(cgm.parse_dexcom_ts("Date(1731645818222-0500)"), 1731645818)
        self.assertEqual(cgm.parse_dexcom_ts("garbage"), 0)
        self.assertEqual(cgm.parse_dexcom_ts(None), 0)

    def test_dexcom_parse(self):
        n = NOW[0]
        payload = [dex_rec(n - 60, 142, "FortyFiveUp"), dex_rec(n - 360, 139, "DoubleDown"),
                   dex_rec(n - 660, 700), dex_rec(n + 3600, 120), {"WT": "x", "Value": 100},
                   dex_rec(n - 960, 101, "RateOutOfRange"), dex_rec(n - 1260, 99, "Weird")]
        self.assertEqual(cgm.parse_dexcom(payload, n), [
            (n - 60, 142, cgm.FORTY_FIVE_UP), (n - 360, 139, cgm.DOUBLE_DOWN),
            (n - 960, 101, cgm.RATE_OUT_OF_RANGE), (n - 1260, 99, cgm.NONE)])
        self.assertEqual(cgm.parse_dexcom({"Code": "SessionNotValid"}, n), [])

    def test_dexcom_trend_names(self):
        names = ["DoubleUp", "SingleUp", "FortyFiveUp", "Flat", "FortyFiveDown", "SingleDown", "DoubleDown",
                 "NotComputable", "RateOutOfRange"]
        n = NOW[0]
        got = [cgm.parse_dexcom([dex_rec(n, 100, t)], n)[0][2] for t in names]
        self.assertEqual(got, list(range(1, 10)))

    def test_nightscout_parse(self):
        n = NOW[0]
        payload = [{"sgv": 142, "date": ms(n - 30), "trend": 4, "direction": "Flat"},
                   {"sgv": 130, "date": ms(n - 330), "direction": "SingleDown"},
                   {"sgv": 129, "date": ms(n - 630), "direction": "NOT COMPUTABLE"},
                   {"sgv": 128, "date": ms(n - 930), "trend": 12},
                   {"sgv": 15, "date": ms(n - 1230)},
                   {"sgv": 120},
                   {"sgv": 110, "date": ms(n + 900)},
                   {"mbg": 100, "date": ms(n)}]
        self.assertEqual(cgm.parse_nightscout(payload, n), [
            (n - 30, 142, cgm.FLAT), (n - 330, 130, cgm.SINGLE_DOWN),
            (n - 630, 129, cgm.NOT_COMPUTABLE), (n - 930, 128, cgm.NONE)])

    def test_libre_ts(self):
        self.assertEqual(cgm.parse_libre_ts("3/17/2026 2:30:45 PM"), 1773757845)
        self.assertEqual(cgm.parse_libre_ts("3/17/2026 12:05:00 AM"), 1773705900)
        self.assertEqual(cgm.parse_libre_ts("3/17/2026 12:05:00 PM"), 1773749100)
        # Local Timestamp read in a UTC-5 zone lands five hours later in UTC.
        self.assertEqual(cgm.parse_libre_ts("3/17/2026 9:30:45 AM", -18000), 1773757845)
        self.assertEqual(cgm.parse_libre_ts("13/40/2026 1:00:00 PM"), 0)
        self.assertEqual(cgm.parse_libre_ts("nonsense"), 0)
        self.assertEqual(cgm.parse_libre_ts("12/31/2099 11:59:59 PM"), 0)  # past the 32-bit bound
        for ts in (0, 951782400, 1773757845, 2000000000):
            if ts:
                self.assertEqual(cgm.parse_libre_ts(libre_ts(ts)), ts)

    def test_libre_connections_and_graph(self):
        n = NOW[0]
        conn = {"status": 0, "data": [{"patientId": "pid-1", "firstName": "A",
                                       "glucoseMeasurement": {"FactoryTimestamp": libre_ts(n - 120),
                                                              "Timestamp": "ignored", "ValueInMgPerDl": 97,
                                                              "TrendArrow": 5, "isHigh": False}}]}
        self.assertEqual(cgm.parse_libre_connections(conn, n), ("pid-1", [(n - 120, 97, cgm.SINGLE_UP)]))
        # Fallback to the local Timestamp when FactoryTimestamp is absent.
        conn["data"][0]["glucoseMeasurement"] = {"Timestamp": libre_ts(n - 120 - 18000), "ValueInMgPerDl": 97,
                                                 "TrendArrow": 1}
        self.assertEqual(cgm.parse_libre_connections(conn, n, -18000)[1], [(n - 120, 97, cgm.SINGLE_DOWN)])
        self.assertEqual(cgm.parse_libre_connections({"data": []}, n), (None, []))
        graph = {"data": {"connection": {"glucoseMeasurement": {"FactoryTimestamp": libre_ts(n - 60),
                                                                 "ValueInMgPerDl": 150, "TrendArrow": 3}},
                          "graphData": [{"FactoryTimestamp": libre_ts(n - 900 * k), "ValueInMgPerDl": 100 + k}
                                        for k in range(1, 5)] + [{"ValueInMgPerDl": 5}]}}
        rows = cgm.parse_libre_graph(graph, n)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[-1], (n - 60, 150, cgm.FLAT))
        self.assertEqual([cgm._LIBRE_TREND.get(i) for i in range(1, 6)],
                         [cgm.SINGLE_DOWN, cgm.FORTY_FIVE_DOWN, cgm.FLAT, cgm.FORTY_FIVE_UP, cgm.SINGLE_UP])

    def test_sha256_and_urls(self):
        self.assertEqual(cgm.sha256_hex("abc"),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        self.assertEqual(cgm.normalize_ns_url(" my.site.example// "), "https://my.site.example")
        self.assertEqual(cgm.normalize_ns_url("http://10.0.0.5:1337/"), "http://10.0.0.5:1337")
        self.assertTrue(cgm.token_ok("reader-abc123.x_~"))
        self.assertFalse(cgm.token_ok("a b&c"))
        self.assertEqual(cgm.libre_base("auto"), "https://api.libreview.io")
        self.assertEqual(cgm.libre_base("eu2"), "https://api-eu2.libreview.io")
        self.assertEqual(cgm.libre_base("ru"), "https://api.libreview.ru")


class Maths(unittest.TestCase):
    def test_mmol(self):
        self.assertEqual(cgm.fmt_value(100, True), "5.6")
        self.assertEqual(cgm.fmt_value(55, True), "3.1")
        self.assertEqual(cgm.fmt_value(400, True), "22.2")
        self.assertEqual(cgm.fmt_value(100, False), "100")
        self.assertEqual(cgm.mmol_tenths(180), 100)

    def test_delta(self):
        n = NOW[0]
        h = cgm.History()
        self.assertIsNone(h.delta())
        h.merge([(n - 300, 120, 4), (n, 126, 3)], n)
        self.assertEqual(h.delta(), 6)
        self.assertEqual(cgm.fmt_delta(6, 120, False), "+6")
        self.assertEqual(cgm.fmt_delta(-4, 120, False), "-4")
        self.assertEqual(cgm.fmt_delta(0, 120, False), "+0")
        self.assertEqual(cgm.fmt_delta(6, 120, True), "+0.3")
        self.assertEqual(cgm.fmt_delta(-18, 120, True), "-1.0")
        self.assertEqual(cgm.fmt_delta(None, 0, False), "")
        h2 = cgm.History()
        h2.merge([(n - 1800, 120, 4), (n, 126, 4)], n)
        self.assertIsNone(h2.delta())

    def test_history_merge(self):
        n = NOW[0]
        h = cgm.History()
        h.merge([(n - 13 * 3600, 90, 4), (n - 600, 100, 4), (n - 300, 110, 4)], n)
        h.merge([(n - 290, 110, 4), (n, 120, 4)], n)
        self.assertEqual([r[1] for r in h.rows], [100, 110, 120])
        self.assertEqual(h.gap(n + 60), 60)
        self.assertIsNone(cgm.History().gap(n))
        self.assertEqual(len(h.window(3, n)), 3)

    def test_backfill_count(self):
        self.assertEqual(cgm.backfill_count(None), 145)
        self.assertEqual(cgm.backfill_count(90), 2)
        self.assertEqual(cgm.backfill_count(3600), 14)
        self.assertEqual(cgm.backfill_count(10 ** 6), 145)

    def test_stale(self):
        n = NOW[0]
        self.assertFalse(cgm.is_stale((n - 600, 100, 4), n))
        self.assertTrue(cgm.is_stale((n - 601, 100, 4), n))
        self.assertTrue(cgm.is_stale(None, n))
        self.assertTrue(cgm.is_stale((n, 100, 4), -1))

    def test_stats(self):
        rows = [(i, v, 4) for i, v in enumerate([60, 70, 100, 120, 150, 170, 190, 250, 110, 130])]
        self.assertEqual(cgm.stats(rows, 80, 180), (20, 60, 20, 135))
        self.assertIsNone(cgm.stats([], 80, 180))
        lo, inr, hi, _ = cgm.stats(rows[:3], 80, 180)
        self.assertEqual(lo + inr + hi, 100)

    def test_thresholds_and_zone(self):
        th = cgm.thresholds({})
        self.assertEqual(th, TH)
        th = cgm.thresholds({"low": "40", "high": "50", "urgent_high": "abc"})
        self.assertEqual(th["urgent_low"], 55)
        self.assertEqual(th["low"], 56)
        self.assertEqual(th["high"], 66)
        self.assertEqual(th["urgent_high"], 250)
        self.assertEqual(cgm.zone_color(55, TH), cgm.RED)
        self.assertEqual(cgm.zone_color(80, TH), cgm.YELLOW)
        self.assertEqual(cgm.zone_color(120, TH), cgm.GREEN)
        self.assertEqual(cgm.zone_color(180, TH), cgm.YELLOW)
        self.assertEqual(cgm.zone_color(260, TH), cgm.RED)


class Alerts(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(alerts.tier(55, TH, True), alerts.URGENT_LOW)
        self.assertEqual(alerts.tier(50, TH, False), alerts.URGENT_LOW)
        self.assertIsNone(alerts.tier(70, TH, False))
        self.assertEqual(alerts.tier(70, TH, True), alerts.LOW)
        self.assertEqual(alerts.tier(200, TH, True), alerts.HIGH)
        self.assertEqual(alerts.tier(260, TH, True), alerts.URGENT_HIGH)
        self.assertIsNone(alerts.tier(120, TH, True))

    def test_snooze_and_escalation(self):
        n = NOW[0]
        e = alerts.Engine()
        r = (n, 200, 4)
        self.assertEqual(e.update(r, n, TH, True), alerts.HIGH)
        self.assertEqual(e.ack(n, r), alerts.HIGH)
        self.assertIsNone(e.update((n + 300, 210, 4), n + 300, TH, True))
        self.assertIsNone(e.update((n + 600, 70, 4), n + 600, TH, True))
        # Escalation to urgent high breaks the snooze.
        self.assertEqual(e.update((n + 900, 260, 4), n + 900, TH, True), alerts.URGENT_HIGH)
        self.assertEqual(e.update((n + 1200, 200, 4), n + 1200, TH, True), alerts.HIGH)
        e.ack(n + 1200, (n + 1200, 200, 4))
        # Snooze expires after 30 min.
        self.assertIsNone(e.update((n + 1200 + 1799, 200, 4), n + 1200 + 1799, TH, True))
        self.assertEqual(e.update((n + 1200 + 1800, 200, 4), n + 1200 + 1800, TH, True), alerts.HIGH)

    def test_urgent_low_cannot_be_disabled_or_snoozed(self):
        n = NOW[0]
        e = alerts.Engine()
        e.update((n, 200, 4), n, TH, True)
        e.ack(n, (n, 200, 4))
        r = (n + 300, 50, 6)
        self.assertEqual(e.update(r, n + 300, TH, False), alerts.URGENT_LOW)
        self.assertEqual(e.ack(n + 300, r), alerts.URGENT_LOW)
        self.assertIsNone(e.update(r, n + 330, TH, False))
        # Next reading still low: alerts again.
        self.assertEqual(e.update((n + 600, 52, 4), n + 600, TH, False), alerts.URGENT_LOW)

    def test_gap_alert(self):
        n = NOW[0]
        e = alerts.Engine()
        r = (n, 120, 4)
        self.assertIsNone(e.update(r, n + 900, TH, True))   # stale: no glucose tier, not yet a gap
        self.assertIsNone(e.update((n, 60, 4), n + 900, TH, True))  # stale low never alerts
        self.assertEqual(e.update(r, n + 1200, TH, True), alerts.GAP)
        self.assertIsNone(e.update(r, n + 1200, TH, False))
        e.update(r, n + 1200, TH, True)
        e.ack(n + 1200, r)
        self.assertIsNone(e.update(r, n + 2000, TH, True))
        self.assertEqual(e.update(r, n + 3000, TH, True), alerts.GAP)
        self.assertIsNone(e.update(None, n, TH, True))

    def test_led_groups(self):
        S = alerts.SEG
        self.assertEqual(alerts.led_groups(123, False, False), [0, S[1], S[2], S[3]])
        self.assertEqual(alerts.led_groups(85, False, False), [0, 0, S[8], S[5]])
        self.assertEqual(alerts.led_groups(100, True, False), [0, S[5], S[6], alerts.COLON])
        self.assertEqual(alerts.led_groups(225, True, False), [S[1], S[2], S[5], alerts.COLON])
        self.assertEqual(alerts.led_groups(120, False, True), [0, 0x20, 0x20, 0])

    def test_per_alarm_switches(self):
        th = cgm.thresholds({"urgent_low": "60", "low": "70", "high": "250", "urgent_high": "300"})
        self.assertEqual(th["urgent_low"], 60)
        on = {alerts.LOW: True, alerts.HIGH: True, alerts.URGENT_HIGH: False, alerts.GAP: False}
        self.assertEqual(alerts.tier(320, th, on), alerts.HIGH)  # urgent high off falls to high
        self.assertEqual(alerts.tier(58, th, {}), alerts.URGENT_LOW)  # urgent low ignores switches
        self.assertIsNone(alerts.tier(65, th, {alerts.LOW: False}))
        e = alerts.Engine()
        self.assertIsNone(e.update((1000, 120, 4), 1000 + 30 * 60, th, on))  # no-data alarm off
        on[alerts.GAP] = True
        self.assertEqual(e.update((1000, 120, 4), 1000 + 30 * 60, th, on), alerts.GAP)
        # The urgent low floor is clamped to 40..90 and kept under low.
        self.assertEqual(cgm.thresholds({"urgent_low": "20"})["urgent_low"], 40)
        t = cgm.thresholds({"urgent_low": "90", "low": "70"})
        self.assertEqual((t["urgent_low"], t["low"]), (90, 91))
        for name, steps in alerts.TONES.items():
            self.assertTrue(steps and all(len(x) == 3 for x in steps), name)

    def test_effects_release(self):
        async def go():
            PLOG.clear()
            led = alerts.LedClock()
            fx = alerts.Effects(led)
            fx.start(alerts.URGENT_LOW, 50)
            await asyncio.sleep(0.9)
            fx.start(alerts.LOW, 50)
            await asyncio.sleep(1.2)
            fx.stop()
            await asyncio.sleep(0.05)
            return fx
        fx = run(go())
        b = [x for x in PLOG if x[0] == "buzzer"]
        vols = [x[2] for x in b if x[1] == "set_volume" and x[2] > 0]
        freqs = [x[2] for x in b if x[1] == "set_freq"]
        self.assertEqual(vols[:3], [60, 60, 60])  # urgent low floor volume, first cycle
        self.assertEqual(set(freqs), {alerts.TONE_HZ})
        self.assertFalse(sys.modules["peripherals"].buzzer.held)
        self.assertFalse(sys.modules["peripherals"].ambient_light.held)
        self.assertIsNone(fx.task)
        # Every alarm flashes the light red and shows ALRM on the LED clock.
        colors = {x[2][0] for x in PLOG if x[0] == "light" and x[1] == "set_color"}
        self.assertEqual(colors, {(255, 0, 0), (0, 0, 0)})
        digits = [x[3] for x in PLOG if x[0] == "led" and x[1] == "set_display" and 1 <= x[2] <= 4]
        self.assertEqual(digits[:4], alerts.SEG_ALRM)
        # The user's level (the stub reports True) is put back when it stops.
        last = [x for x in PLOG if x[0] == "led" and x[1] == "brightness"][-1]
        self.assertEqual(last[2:], (True,))
        # A timer drives the fade, and it is stopped with the alarm.
        t = TIMERS[-1]
        self.assertFalse(t.live)
        n0 = len(PLOG)
        for _ in range(3):
            t.cb(t)
        self.assertTrue(PLOG[n0:] and all(x[1] == "brightness" and 0 <= x[2] <= 100 for x in PLOG[n0:]))
        self.assertIsNone(fx.clock_level)


class Clients(unittest.TestCase):
    def setUp(self):
        ROUTES.clear()
        CALLS.clear()

    def test_dexcom_login_fetch_and_relogin(self):
        n = NOW[0]
        d = cgm.Dexcom("user", "pw", "ous")
        ROUTES.extend([
            ("POST", "/General/AuthenticatePublisherAccount", 200, "acct-1"),
            ("POST", "/General/LoginPublisherAccountById", 200, "sess-1"),
            ("POST", "/Publisher/ReadPublisherLatestGlucoseValues", 200, [dex_rec(n - 60, 111)]),
        ])
        rows = run(d.fetch(n, None))
        self.assertEqual(rows, [(n - 60, 111, cgm.FLAT)])
        self.assertTrue(CALLS[0][1].startswith("https://shareous1.dexcom.com/ShareWebServices/Services"))
        self.assertEqual(CALLS[0][3], {"accountName": "user", "password": "pw",
                                       "applicationId": cgm.DEX_APP_ID})
        self.assertEqual(CALLS[0][2]["Content-Type"], "application/json")
        self.assertEqual(CALLS[1][3]["accountId"], "acct-1")
        self.assertEqual(CALLS[2][3], {"sessionId": "sess-1", "minutes": 1440, "maxCount": 145})
        # Session expiry -> re-login -> retry.
        CALLS.clear()
        ROUTES.extend([
            ("POST", "/Publisher/ReadPublisherLatestGlucoseValues", 500, {"Code": "SessionNotValid"}),
            ("POST", "/General/AuthenticatePublisherAccount", 200, "acct-1"),
            ("POST", "/General/LoginPublisherAccountById", 200, "sess-2"),
            ("POST", "/Publisher/ReadPublisherLatestGlucoseValues", 200, [dex_rec(n, 115)]),
        ])
        rows = run(d.fetch(n, 60))
        self.assertEqual(rows[0][1], 115)
        self.assertEqual(CALLS[0][3]["maxCount"], 2)
        self.assertEqual(CALLS[-1][3]["sessionId"], "sess-2")

    def test_dexcom_legacy_fallback_and_failure(self):
        d = cgm.Dexcom("user", "pw", "jp")
        ROUTES.extend([
            ("POST", "/General/AuthenticatePublisherAccount", 500, {"Code": "AccountPasswordInvalid"}),
            ("POST", "/General/LoginPublisherAccountByName", 200, "sess-9"),
        ])
        run(d.login())
        self.assertEqual(d.session, "sess-9")
        self.assertIn("share.dexcom.jp", CALLS[0][1])
        self.assertEqual(CALLS[0][3]["applicationId"], cgm.DEX_APP_ID_JP)
        ROUTES.extend([
            ("POST", "/General/AuthenticatePublisherAccount", 200, "00000000-0000-0000-0000-000000000000"),
            ("POST", "/General/LoginPublisherAccountByName", 200, "00000000-0000-0000-0000-000000000000"),
        ])
        with self.assertRaises(cgm.AuthError):
            run(d.login())

    def test_libre_redirect_login_graph_then_connections(self):
        n = NOW[0]
        lib = cgm.Libre("a@b.c", "pw", "auto")
        gm = {"FactoryTimestamp": libre_ts(n - 60), "ValueInMgPerDl": 140, "TrendArrow": 4}
        ROUTES.extend([
            ("POST", "api.libreview.io/llu/auth/login", 200, {"status": 0, "data": {"redirect": True, "region": "eu"}}),
            ("POST", "api-eu.libreview.io/llu/auth/login", 200,
             {"status": 0, "data": {"user": {"id": "user-42"},
                                    "authTicket": {"token": "tok", "expires": n + 86400 * 180, "duration": 1}}}),
            ("GET", "/llu/connections/pid-7/graph", 200,
             {"data": {"connection": {"glucoseMeasurement": gm},
                       "graphData": [{"FactoryTimestamp": libre_ts(n - 960), "ValueInMgPerDl": 130}]}}),
            ("GET", "/llu/connections", 200, {"data": [{"patientId": "pid-7", "glucoseMeasurement": gm}]}),
        ])
        rows = run(lib.fetch(n, None))
        self.assertEqual(rows, [(n - 960, 130, cgm.NONE), (n - 60, 140, cgm.FORTY_FIVE_UP)])
        hdr = CALLS[0][2]
        self.assertEqual((hdr["product"], hdr["version"]), ("llu.android", "4.16.0"))
        self.assertEqual(CALLS[1][3], {"email": "a@b.c", "password": "pw"})
        g = CALLS[2][2]
        self.assertEqual(g["Authorization"], "Bearer tok")
        self.assertEqual(g["account-id"], cgm.sha256_hex("user-42"))
        self.assertTrue(CALLS[3][1].endswith("/llu/connections/pid-7/graph"))
        # Steady state: connections only.
        CALLS.clear()
        ROUTES.append(("GET", "/llu/connections", 200, {"data": [{"patientId": "pid-7", "glucoseMeasurement": gm}]}))
        self.assertEqual(run(lib.fetch(n, 90)), [(n - 60, 140, cgm.FORTY_FIVE_UP)])
        self.assertEqual(len(CALLS), 1)
        # 401 -> re-login -> retry.
        CALLS.clear()
        ROUTES.extend([
            ("GET", "/llu/connections", 401, None),
            ("POST", "/llu/auth/login", 200, {"data": {"user": {"id": "user-42"}, "authTicket": {"token": "tok2"}}}),
            ("GET", "/llu/connections", 200, {"data": [{"patientId": "pid-7", "glucoseMeasurement": gm}]}),
        ])
        self.assertEqual(len(run(lib.fetch(n, 90))), 1)
        self.assertEqual(CALLS[-1][2]["Authorization"], "Bearer tok2")

    def test_libre_terms_step(self):
        lib = cgm.Libre("a@b.c", "pw", "us")
        ROUTES.append(("POST", "api-us.libreview.io/llu/auth/login", 200,
                       {"status": 4, "data": {"step": {"type": "tou"}}}))
        with self.assertRaises(cgm.AuthError) as cm:
            run(lib.login())
        self.assertIn("terms", str(cm.exception))

    def test_nightscout(self):
        n = NOW[0]
        ns = cgm.Nightscout("my.ns.example/", "reader-1")
        ROUTES.append(("GET", "/api/v1/entries/sgv.json", 200, [{"sgv": 99, "date": ms(n - 10), "direction": "Flat"}]))
        self.assertEqual(run(ns.fetch(n, 200)), [(n - 10, 99, cgm.FLAT)])
        self.assertEqual(CALLS[0][1], "https://my.ns.example/api/v1/entries/sgv.json?count=2&token=reader-1")
        ROUTES.append(("GET", "/api/v1/entries/sgv.json", 401, {"status": 401}))
        with self.assertRaises(cgm.AuthError):
            run(ns.fetch(n, 200))
        with self.assertRaises(cgm.AuthError):
            cgm.Nightscout("x.example", "bad token")

    def test_make_source(self):
        self.assertIsNone(cgm.make_source({}))
        self.assertIsInstance(cgm.make_source({"source": "dexcom", "dex_user": "u", "dex_pass": "p"}), cgm.Dexcom)
        self.assertIsInstance(cgm.make_source({"source": "libre", "llu_email": "e", "llu_pass": "p"}), cgm.Libre)
        self.assertIsInstance(cgm.make_source({"source": "nightscout", "ns_url": "a.example"}), cgm.Nightscout)
        self.assertIsNone(cgm.make_source({"source": "nightscout", "ns_url": "  "}))


class AppGlue(unittest.TestCase):
    """Runs the whole app against the LVGL stand-in."""

    def test_lifecycle(self):
        sys.path.insert(0, ROOT)
        import CYGM_Vobot as app
        self.assertEqual(app.NAME, "CYGM_Vobot")
        self.assertEqual(app.ICON, "A:apps/CYGM_Vobot/resources/icon.png")
        self.assertTrue(app.CAN_BE_AUTO_SWITCHED)
        form = app.get_settings_json()["form"]
        names = [f["name"] for f in form]
        self.assertEqual(len(names), len(set(names)))
        for f in form:
            if f["type"] in ("select", "radio"):
                self.assertIn(f["default"], [o[1] for o in f["options"]])

        class Dialog:
            def __init__(self, **kw):
                self.kw, self.live = kw, True
                DIALOGS.append(self)

            def delete(self):
                self.live = False

            def is_valid(self):
                return self.live

        DIALOGS = []

        class Mgr:
            cfg = {}
            root = 0
            DIALOG = types.SimpleNamespace(WARNING=2)

            def custom_dialog(self, **kw):
                return Dialog(**kw)

            def config(self, c=None):
                if c is not None:
                    self.cfg = c
                return self.cfg

            def enter_root_page(self):
                Mgr.root += 1

            def leave_root_page(self):
                Mgr.root -= 1

        mgr = Mgr()
        n = NOW[0]

        async def go():
            await app.on_boot(mgr)
            await app.on_start()
            await app.on_running_foreground()
            self.assertIn("Set up CYGM_Vobot", LvLabel.texts)
            mgr.cfg = {"source": "dexcom", "dex_user": "u", "dex_pass": "p", "led_clock": True}
            app._last_cfg_read = -10 ** 6
            ROUTES.extend([
                ("POST", "AuthenticatePublisherAccount", 200, "acct"),
                ("POST", "LoginPublisherAccountById", 200, "sess"),
                ("POST", "ReadPublisherLatestGlucoseValues", 200,
                 [dex_rec(n - 60 - 300 * k, 120 - 2 * k, "FortyFiveDown") for k in range(40)]),
                ("GET", "cygm.me/api/heartbeat.php", 200, {"ok": True}),
            ])
            NOW[0] += 1
            await app.on_running_foreground()
            await asyncio.sleep(0.05)
            NOW[0] += 1
            LvLabel.texts.clear()
            await app.on_running_foreground()
            self.assertIn("120", LvLabel.texts)
            beat = [c[1] for c in CALLS if "heartbeat.php" in c[1]]
            self.assertEqual(len(beat), 1)
            did = mgr.cfg["device_id"]
            self.assertEqual(len(did), 32)
            int(did, 16)
            self.assertEqual(beat[0], "https://cygm.me/api/heartbeat.php?id=%s&v=%s&hw=vobot" % (did, app.VERSION))
            self.assertEqual(mgr.cfg["dex_user"], "u")
            self.assertIn("+2 mg/dL", LvLabel.texts)
            self.assertIn("2:05 PM", LvLabel.texts)
            self.assertTrue(any(x[0] == "led" and x[1] == "set_display" for x in PLOG))
            # Turning opens the chart, turning again cycles hours, a press goes home.
            ev = lambda code, key=None: types.SimpleNamespace(get_code=lambda: code, get_key=lambda: key)
            app._on_event(ev(EVENT.KEY, KEY.LEFT))
            self.assertEqual(app._ui.page, "chart")
            LvLabel.texts.clear()
            app._on_event(ev(EVENT.KEY, KEY.LEFT))
            self.assertEqual(app._ui.hours, 6)
            self.assertIn("6 h", LvLabel.texts)
            self.assertTrue(any(t.startswith("In range") for t in LvLabel.texts))
            app._on_event(ev(EVENT.CLICKED))  # release of a press: ignored
            self.assertEqual(app._ui.page, "chart")
            app._on_event(ev(EVENT.KEY, KEY.ENTER))
            self.assertEqual(app._ui.page, "home")
            # A press on home opens the settings menu.
            app._on_event(ev(EVENT.KEY, KEY.ENTER))
            self.assertEqual(app._ui.page, "settings")
            self.assertIn("Settings", LvLabel.texts)
            self.assertIn("Urgent low >", LvLabel.texts)
            K = lambda k: app._on_event(ev(EVENT.KEY, k))
            go_to = lambda name: app._menu.__setitem__("i", app._menu_items().index(name))
            # Low opens its own screen: Alarm, Level, Tone, Test.
            K(KEY.LEFT)
            K(KEY.ENTER)
            self.assertEqual(app._menu["alarm"], alerts.LOW)
            self.assertIn("Low alarm", LvLabel.texts)
            self.assertEqual(app._menu_items(), ("on", "level", "tone", "test"))
            K(KEY.LEFT)
            K(KEY.ENTER)
            K(KEY.LEFT)
            K(KEY.LEFT)
            self.assertIn("90 mg/dL", LvLabel.texts)
            K(KEY.ENTER)
            self.assertEqual(mgr.cfg["low"], "90")
            self.assertEqual(app._th["low"], 90)
            # Low stops at its ceiling (150, or high - 10); ESC cancels the edit.
            K(KEY.ENTER)
            for _ in range(40):
                K(KEY.LEFT)
            self.assertEqual(app._menu["edit"], min(150, app._th["high"] - 10))
            K(KEY.ESC)
            self.assertEqual(app._th["low"], 90)
            # Switching the low alarm off is saved, and a low reading then stays quiet.
            go_to("on")
            K(KEY.ENTER)
            self.assertIs(mgr.cfg["low_on"], False)
            self.assertIsNone(alerts.tier(85, app._th, {k: app._switch(k + "_on") for k in app.ALARM_SWITCHES}))
            K(KEY.ESC)  # back to the main menu, on the Low row
            self.assertIsNone(app._menu["alarm"])
            self.assertEqual(app._menu_items()[app._menu["i"]], alerts.LOW)
            self.assertIn("Off", LvLabel.texts)
            K(KEY.ENTER)
            K(KEY.ENTER)
            self.assertIs(mgr.cfg["low_on"], True)
            K(KEY.ESC)
            # Urgent low: always on, level 40 .. low - 1.
            go_to(alerts.URGENT_LOW)
            K(KEY.ENTER)
            self.assertIn("Always on", LvLabel.texts)
            K(KEY.ENTER)  # its switch can't be changed
            self.assertNotIn("urgent_low_on", mgr.cfg)
            go_to("level")
            K(KEY.ENTER)
            for _ in range(30):
                K(KEY.RIGHT)
            self.assertEqual(app._menu["edit"], 40)
            for _ in range(30):
                K(KEY.LEFT)
            self.assertEqual(app._menu["edit"], 89)
            K(KEY.ENTER)
            self.assertEqual(app._th["urgent_low"], 89)
            mgr.cfg["urgent_low"] = "55"
            app._load_config()
            K(KEY.ESC)
            # No data has no level row; a tone press cycles and previews it.
            go_to(alerts.GAP)
            K(KEY.ENTER)
            self.assertEqual(app._menu_items(), ("on", "tone", "test"))
            go_to("tone")
            PLOG.clear()
            K(KEY.ENTER)
            self.assertEqual(mgr.cfg["gap_tone"], "pulse")
            await asyncio.sleep(1.0)
            self.assertTrue(any(x[0] == "buzzer" and x[1] == "set_freq" for x in PLOG))
            self.assertIn("Pulse", LvLabel.texts)
            # Test plays this alarm, and survives an evaluate with no real alert.
            go_to("test")
            K(KEY.ENTER)
            self.assertEqual(app._fx.kind, alerts.GAP)
            app._evaluate()
            self.assertEqual(app._fx.kind, alerts.GAP)
            K(KEY.ENTER)  # press again to stop it
            self.assertIsNone(app._fx.task)
            K(KEY.ESC)
            # Main switches and volume.
            go_to("alarm_light")
            K(KEY.ENTER)
            self.assertIs(mgr.cfg["alarm_light"], False)
            K(KEY.ENTER)
            self.assertIs(mgr.cfg["alarm_light"], True)
            go_to("volume")
            K(KEY.ENTER)
            self.assertEqual(mgr.cfg["volume"], "25")
            K(KEY.ESC)
            self.assertEqual(app._ui.page, "home")
            for k in ("gap_tone", "volume"):
                mgr.cfg.pop(k)
            mgr.cfg["low"] = "80"
            app._load_config()
            # Night face.
            NIGHT["on"] = True
            LvLabel.texts.clear()
            NOW[0] += 1
            await app.on_running_foreground()
            self.assertEqual(LvLabel.texts, ["120"])
            NIGHT["on"] = False
            # Urgent low alert, acknowledge.
            app._history.merge([(NOW[0], 50, cgm.SINGLE_DOWN)], NOW[0])
            NOW[0] += 1
            LvLabel.texts.clear()
            await app.on_running_foreground()
            self.assertIn("URGENT LOW", LvLabel.texts)
            self.assertEqual(app._fx.kind, alerts.URGENT_LOW)
            await asyncio.sleep(0.05)
            self.assertEqual(app._led.last, alerts.SEG_ALRM)
            app._on_event(ev(EVENT.KEY, KEY.ENTER))
            self.assertIsNone(app._engine.active)
            self.assertIsNone(app._fx.task)
            # The release of that press must not do anything else.
            app._on_event(ev(EVENT.CLICKED))
            self.assertEqual(app._ui.page, "home")
            self.assertEqual(app._led.last, alerts.led_groups(50, False, False))
            # Stale and hidden.
            NOW[0] += 16 * 60
            LvLabel.texts.clear()
            await app.on_running_foreground()
            self.assertIn("---", LvLabel.texts)
            # Data gap alert after 20 min.
            NOW[0] += 5 * 60
            LvLabel.texts.clear()
            ROUTES.append(("POST", "ReadPublisherLatestGlucoseValues", 200, []))
            await app.on_running_foreground()
            await asyncio.sleep(0.05)
            NOW[0] += 1
            await app.on_running_foreground()
            self.assertIn("NO DATA", LvLabel.texts)
            app._on_event(ev(EVENT.KEY, KEY.ENTER))
            await app.on_stop()
            await app.on_running_background()
            # In the background, an alarm opens a system dialog; its button snoozes.
            app._history.merge([(NOW[0], 260, cgm.SINGLE_UP)], NOW[0])
            await app.on_running_background()
            self.assertEqual(app._fx.kind, alerts.URGENT_HIGH)
            d = DIALOGS[-1]
            self.assertTrue(d.live)
            self.assertEqual((d.kw["title"], d.kw["content"], d.kw["confirm"]),
                             ("URGENT HIGH", "260 mg/dL", "Snooze 30 min"))
            await app.on_running_background()
            self.assertEqual(len(DIALOGS), 1)  # not reopened every tick
            # If the dock deletes it (another app changed screens), it comes back.
            d.live = False
            await app.on_running_background()
            self.assertEqual(len(DIALOGS), 2)
            d = DIALOGS[-1]
            self.assertTrue(d.live)
            d.kw["cb"](KEY.ENTER)
            self.assertIsNone(app._engine.active)
            self.assertIsNone(app._fx.task)
            # A worse alarm replaces it; the dialog closes once it clears.
            app._history.merge([(NOW[0] + 1, 50, cgm.SINGLE_DOWN)], NOW[0] + 1)
            NOW[0] += 2
            await app.on_running_background()
            self.assertEqual(DIALOGS[-1].kw["confirm"], "Acknowledge")
            # A late callback from the replaced pop-up leaves the new one tracked.
            DIALOGS[-2].kw["cb"](KEY.ESC)
            self.assertIs(app._dialog, DIALOGS[-1])
            shown = len(DIALOGS)
            await app.on_running_background()
            self.assertEqual(len(DIALOGS), shown)
            # With ALRM off, the LED clock keeps showing the current glucose.
            app._save("alarm_clock", False)
            app._evaluate()
            self.assertEqual(app._led.last, alerts.led_groups(50, False, False))
            app._save("alarm_clock", True)
            app._history.merge([(NOW[0], 120, cgm.FLAT)], NOW[0])
            await app.on_running_background()
            self.assertFalse(DIALOGS[-1].live)
            # Acknowledging also ends a test that was still playing.
            app._test(alerts.LOW)
            self.assertIsNotNone(app._fx.task)
            app._ack()
            self.assertEqual(app._test_until, 0)
            self.assertIsNone(app._fx.task)
            await app.on_destroy()
            await asyncio.sleep(0.05)

        run(go())
        p = sys.modules["peripherals"]
        self.assertFalse(p.buzzer.held or p.ambient_light.held or p.led_clock.held)
        self.assertEqual(Mgr.root, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
