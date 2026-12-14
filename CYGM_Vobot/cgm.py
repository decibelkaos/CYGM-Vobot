import json
import gc

# Same order as Nightscout's numeric trend.
NONE, DOUBLE_UP, SINGLE_UP, FORTY_FIVE_UP, FLAT, FORTY_FIVE_DOWN, SINGLE_DOWN, DOUBLE_DOWN, NOT_COMPUTABLE, RATE_OUT_OF_RANGE = range(10)

_TREND_NAMES = ("DoubleUp", "SingleUp", "FortyFiveUp", "Flat", "FortyFiveDown", "SingleDown", "DoubleDown")
_DEX_TREND = {"NotComputable": NOT_COMPUTABLE, "RateOutOfRange": RATE_OUT_OF_RANGE}
_NS_DIR = {"NOT COMPUTABLE": NOT_COMPUTABLE, "RATE OUT OF RANGE": RATE_OUT_OF_RANGE}
for _i, _n in enumerate(_TREND_NAMES):
    _DEX_TREND[_n] = _i + 1
    _NS_DIR[_n] = _i + 1
# Libre has no double arrows.
_LIBRE_TREND = {1: SINGLE_DOWN, 2: FORTY_FIVE_DOWN, 3: FLAT, 4: FORTY_FIVE_UP, 5: SINGLE_UP}

MIN_MGDL = 20
MAX_MGDL = 600
CLOCK_SKEW = 300
STALE_SECS = 600
HIDE_SECS = 900
DELTA_MAX_GAP = 720
HISTORY_SECS = 12 * 3600
DEDUPE_SECS = 120

DEX_APP_ID = "d89443d2-327c-4a6f-89e5-496bbb0317db"
DEX_APP_ID_JP = "d8665ade-9673-4e27-9ff6-92db4ce13d13"
DEX_HOSTS = {
    "us": "https://share2.dexcom.com/ShareWebServices/Services",
    "ous": "https://shareous1.dexcom.com/ShareWebServices/Services",
    "jp": "https://share.dexcom.jp/ShareWebServices/Services",
}
DEX_UA = "Dexcom Share/3.0.2.11 CFNetwork/711.2.23 Darwin/14.0.0"
_NULL_GUID = "00000000-0000-0000-0000-000000000000"

LLU_PRODUCT = "llu.android"
LLU_VERSION = "4.16.0"
LLU_DEFAULT = "https://api.libreview.io"


class CgmError(Exception):
    pass


class AuthError(CgmError):
    pass


def _is_num(v):
    return type(v) in (int, float)


def _plausible(v):
    return _is_num(v) and MIN_MGDL <= v <= MAX_MGDL


async def http(method, url, headers=None, body=None):
    import arequests
    kw = {}
    if headers:
        kw["headers"] = headers
    if body is not None:
        kw["data"] = body
    resp = await arequests.request(method, url, **kw)
    status = resp.status_code
    try:
        data = await resp.json()
    except Exception:
        data = None
    try:
        resp.close()
    except Exception:
        pass
    gc.collect()
    return status, data


def parse_dexcom_ts(s):
    # "Date(1731645818222)" or "/Date(1731645818222+0000)/"
    if not isinstance(s, str):
        return 0
    i = s.find("Date(")
    if i < 0:
        return 0
    i += 5
    j = i
    while j < len(s) and s[j] not in ")+-":
        j += 1
    try:
        return int(s[i:j]) // 1000
    except ValueError:
        return 0


def _bound_ts(ts, now):
    if ts <= 0 or ts > now + CLOCK_SKEW:
        return 0
    return ts


def parse_dexcom(payload, now):
    out = []
    if not isinstance(payload, list):
        return out
    for r in payload:
        if not isinstance(r, dict):
            continue
        v = r.get("Value")
        ts = _bound_ts(parse_dexcom_ts(r.get("WT")), now)
        if not _plausible(v) or not ts:
            continue
        t = r.get("Trend")
        if isinstance(t, str):
            t = _DEX_TREND.get(t, NONE)
        elif not (_is_num(t) and 0 <= t <= 9):
            t = NONE
        out.append((ts, int(v), int(t)))
    return out


def parse_nightscout(payload, now):
    out = []
    if not isinstance(payload, list):
        return out
    for e in payload:
        if not isinstance(e, dict):
            continue
        v = e.get("sgv")
        d = e.get("date")
        if not _plausible(v) or not _is_num(d) or not (0 <= d < 4e12):
            continue
        ts = _bound_ts(int(d // 1000), now)
        if not ts:
            continue
        t = e.get("trend")
        if _is_num(t):
            t = int(t) if 1 <= t <= 9 else NONE
        else:
            t = _NS_DIR.get(e.get("direction"), NONE)
        out.append((ts, int(v), t))
    return out


def days_from_civil(y, m, d):
    y -= 1 if m <= 2 else 0
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def parse_libre_ts(s, tz_offset=0):
    # "M/d/yyyy h:mm:ss AM"
    if not isinstance(s, str):
        return 0
    parts = s.strip().split(" ")
    try:
        mo, d, y = [int(x) for x in parts[0].split("/")]
        hms = [int(x) for x in parts[1].split(":")]
        h, mi, se = hms[0], hms[1], hms[2] if len(hms) > 2 else 0
    except (ValueError, IndexError):
        return 0
    ampm = parts[2].upper() if len(parts) > 2 else ""
    if ampm.startswith("P") and h != 12:
        h += 12
    elif ampm.startswith("A") and h == 12:
        h = 0
    if not (1970 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31 and 0 <= h <= 23 and 0 <= mi <= 59 and 0 <= se <= 60):
        return 0
    secs = days_from_civil(y, mo, d) * 86400 + h * 3600 + mi * 60 + se - tz_offset
    return secs if 0 < secs <= 0x7FFFFFFF else 0


def _libre_item(m, now, tz_offset):
    if not isinstance(m, dict):
        return None
    v = m.get("ValueInMgPerDl")
    if not _plausible(v):
        return None
    # FactoryTimestamp is UTC, Timestamp is local time.
    ts = parse_libre_ts(m.get("FactoryTimestamp"))
    if not ts:
        ts = parse_libre_ts(m.get("Timestamp"), tz_offset)
    ts = _bound_ts(ts, now)
    if not ts:
        return None
    t = m.get("TrendArrow")
    t = _LIBRE_TREND.get(t, NONE) if _is_num(t) else NONE
    return (ts, int(v), t)


def parse_libre_connections(payload, now, tz_offset=0):
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return None, []
    c = data[0]
    r = _libre_item(c.get("glucoseMeasurement"), now, tz_offset)
    return c.get("patientId"), [r] if r else []


def parse_libre_graph(payload, now, tz_offset=0):
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return []
    out = []
    for m in data.get("graphData") or []:
        r = _libre_item(m, now, tz_offset)
        if r:
            out.append(r)
    conn = data.get("connection")
    if isinstance(conn, dict):
        r = _libre_item(conn.get("glucoseMeasurement"), now, tz_offset)
        if r:
            out.append(r)
    return out


def _valid_id(s):
    return isinstance(s, str) and len(s) > 0 and _NULL_GUID not in s and "AccountNotFound" not in s and "InvalidPassword" not in s


def sha256_hex(s):
    import hashlib
    import binascii
    return binascii.hexlify(hashlib.sha256(s.encode()).digest()).decode()


def normalize_ns_url(url):
    url = (url or "").strip()
    if not url:
        return ""
    if not (url.startswith("http://") or url.startswith("https://")):
        url = "https://" + url
    while url.endswith("/"):
        url = url[:-1]
    return url


_TOKEN_OK = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.~"


def token_ok(token):
    for ch in token:
        if ch not in _TOKEN_OK:
            return False
    return True


def libre_base(region):
    if not region or region == "auto":
        return LLU_DEFAULT
    if region == "ru":
        return "https://api.libreview.ru"
    return "https://api-" + region + ".libreview.io"


def _region_ok(code):
    if not isinstance(code, str) or not 0 < len(code) <= 8:
        return False
    for ch in code:
        if not ("a" <= ch <= "z" or "0" <= ch <= "9"):
            return False
    return True


def backfill_count(gap):
    if gap is None or gap >= HISTORY_SECS:
        return 145
    return min(145, gap // 300 + 2)


class Dexcom:
    label = "Dexcom"

    def __init__(self, user, password, region):
        self.user = user
        self.password = password
        self.base = DEX_HOSTS.get(region, DEX_HOSTS["us"])
        self.app_id = DEX_APP_ID_JP if region == "jp" else DEX_APP_ID
        self.session = None

    def _headers(self):
        return {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": DEX_UA}

    async def _post(self, path, body):
        return await http("POST", self.base + path, self._headers(), json.dumps(body))

    async def login(self):
        self.session = None
        cred = {"password": self.password, "applicationId": self.app_id}
        body = {"accountName": self.user}
        body.update(cred)
        st, acct = await self._post("/General/AuthenticatePublisherAccount", body)
        if st == 200 and _valid_id(acct):
            body = {"accountId": acct}
            body.update(cred)
            st, sid = await self._post("/General/LoginPublisherAccountById", body)
            if st == 200 and _valid_id(sid):
                self.session = sid
                return
        body = {"accountName": self.user}
        body.update(cred)
        st, sid = await self._post("/General/LoginPublisherAccountByName", body)
        if st == 200 and _valid_id(sid):
            self.session = sid
            return
        raise AuthError("Dexcom sign-in failed")

    async def fetch(self, now, gap):
        if not self.session:
            await self.login()
        n = backfill_count(gap)
        minutes = 1440 if gap is None else min(1440, gap // 60 + 10)
        for attempt in (0, 1):
            st, data = await self._post("/Publisher/ReadPublisherLatestGlucoseValues",
                                        {"sessionId": self.session, "minutes": minutes, "maxCount": n})
            expired = st == 401 or (st == 500 and ("SessionNotValid" in str(data) or "SessionIdNotFound" in str(data)))
            if expired and attempt == 0:
                await self.login()
                continue
            if expired:
                raise AuthError("Dexcom session rejected")
            if st != 200:
                raise CgmError("Dexcom HTTP %d" % st)
            return parse_dexcom(data, now)
        return []


class Libre:
    label = "LibreLinkUp"

    def __init__(self, email, password, region):
        self.email = email
        self.password = password
        self.base = libre_base(region)
        self.token = None
        self.expires = 0
        self.account = None
        self.patient = None
        self.graph_at = 0

    def _headers(self, auth):
        h = {"product": LLU_PRODUCT, "version": LLU_VERSION, "Content-Type": "application/json"}
        if auth:
            h["Authorization"] = "Bearer " + self.token
            h["cache-control"] = "no-cache"
            if self.account:
                h["account-id"] = self.account
        else:
            h["Accept"] = "application/json"
        return h

    async def login(self):
        self.token = None
        body = json.dumps({"email": self.email, "password": self.password})
        for _ in (0, 1):
            st, resp = await http("POST", self.base + "/llu/auth/login", self._headers(False), body)
            if st == 429:
                raise CgmError("LibreLinkUp rate limited")
            if st != 200 or not isinstance(resp, dict):
                raise AuthError("LibreLinkUp sign-in failed (HTTP %d)" % st)
            data = resp.get("data")
            if not isinstance(data, dict):
                raise AuthError("LibreLinkUp sign-in failed")
            if data.get("redirect") is True:
                region = data.get("region")
                if not _region_ok(region):
                    raise AuthError("LibreLinkUp region not recognised")
                self.base = libre_base(region)
                continue
            ticket = data.get("authTicket")
            if not isinstance(ticket, dict):
                if data.get("step"):
                    raise AuthError("Accept the terms in the LibreLinkUp app")
                raise AuthError("LibreLinkUp sign-in failed")
            tok = ticket.get("token")
            if not isinstance(tok, str):
                raise AuthError("LibreLinkUp sign-in failed")
            self.token = tok
            exp = ticket.get("expires")
            self.expires = int(exp) if _is_num(exp) else 0
            user = data.get("user")
            uid = user.get("id") if isinstance(user, dict) else None
            self.account = sha256_hex(uid) if isinstance(uid, str) else None
            return
        raise AuthError("LibreLinkUp redirect loop")

    async def _get(self, path):
        st, data = await http("GET", self.base + path, self._headers(True))
        if st == 401:
            raise AuthError("LibreLinkUp token rejected")
        if st != 200:
            raise CgmError("LibreLinkUp HTTP %d" % st)
        return data

    async def fetch(self, now, gap, tz_offset=0):
        if not self.token or (self.expires and now >= self.expires - 86400):
            await self.login()
        # The graph is big, so only fetch it to fill a gap.
        want_graph = (gap is None or gap > 900) and now - self.graph_at > 900
        for attempt in (0, 1):
            try:
                if not self.patient or want_graph:
                    pid, rows = parse_libre_connections(await self._get("/llu/connections"), now, tz_offset)
                    if not pid:
                        raise CgmError("No LibreLinkUp connection shared")
                    self.patient = pid
                    if want_graph:
                        self.graph_at = now
                        gc.collect()
                        rows = parse_libre_graph(await self._get("/llu/connections/" + pid + "/graph"), now, tz_offset) or rows
                    return rows
                return parse_libre_connections(await self._get("/llu/connections"), now, tz_offset)[1]
            except AuthError:
                if attempt:
                    raise
                await self.login()
        return []


class Nightscout:
    label = "Nightscout"

    def __init__(self, url, token):
        self.url = normalize_ns_url(url)
        self.token = (token or "").strip()
        if not token_ok(self.token):
            raise AuthError("API token has characters a URL cannot carry")

    async def fetch(self, now, gap):
        u = self.url + "/api/v1/entries/sgv.json?count=%d" % backfill_count(gap)
        if self.token:
            u += "&token=" + self.token
        st, data = await http("GET", u)
        if st == 401:
            raise AuthError("Nightscout token rejected")
        if 300 <= st < 400:
            raise CgmError("Nightscout redirected; enter the final address")
        if st != 200:
            raise CgmError("Nightscout HTTP %d" % st)
        return parse_nightscout(data, now)


def make_source(cfg):
    src = cfg.get("source", "dexcom")
    if src == "dexcom":
        u, p = cfg.get("dex_user", "").strip(), cfg.get("dex_pass", "")
        return Dexcom(u, p, cfg.get("dex_region", "us")) if u and p else None
    if src == "libre":
        u, p = cfg.get("llu_email", "").strip(), cfg.get("llu_pass", "")
        return Libre(u, p, cfg.get("llu_region", "auto")) if u and p else None
    if src == "nightscout":
        u = normalize_ns_url(cfg.get("ns_url", ""))
        return Nightscout(u, cfg.get("ns_token", "")) if u else None
    return None


class History:
    def __init__(self):
        self.rows = []

    def clear(self):
        self.rows = []

    def merge(self, readings, now):
        rows = self.rows
        for r in readings:
            dup = False
            for i in range(len(rows) - 1, -1, -1):
                if abs(rows[i][0] - r[0]) < DEDUPE_SECS:
                    rows[i] = r if r[0] >= rows[i][0] else rows[i]
                    dup = True
                    break
                if rows[i][0] < r[0] - DEDUPE_SECS:
                    break
            if not dup:
                rows.append(r)
        rows.sort(key=lambda x: x[0])
        cut = now - HISTORY_SECS
        while rows and rows[0][0] < cut:
            rows.pop(0)

    def latest(self):
        return self.rows[-1] if self.rows else None

    def gap(self, now):
        return None if not self.rows else max(0, now - self.rows[-1][0])

    def delta(self):
        if len(self.rows) < 2:
            return None
        a, b = self.rows[-2], self.rows[-1]
        if not 0 < b[0] - a[0] <= DELTA_MAX_GAP:
            return None
        return b[1] - a[1]

    def window(self, hours, now):
        cut = now - hours * 3600
        return [r for r in self.rows if r[0] >= cut]


def stats(rows, low, high):
    n = len(rows)
    if not n:
        return None
    lo = hi = total = 0
    for r in rows:
        v = r[1]
        total += v
        if v < low:
            lo += 1
        elif v > high:
            hi += 1
    lp = (lo * 100 + n // 2) // n
    hp = (hi * 100 + n // 2) // n
    return lp, 100 - lp - hp, hp, (total + n // 2) // n


def mmol_tenths(mgdl):
    return (mgdl * 555 + 500) // 1000


def fmt_value(mgdl, mmol):
    if not mmol:
        return str(mgdl)
    t = mmol_tenths(mgdl)
    return "%d.%d" % (t // 10, t % 10)


def fmt_delta(delta, prev_mgdl, mmol):
    # In mmol/L, the difference of the rounded values shown.
    if delta is None:
        return ""
    if mmol:
        d = mmol_tenths(prev_mgdl + delta) - mmol_tenths(prev_mgdl)
        s = "-" if d < 0 else "+"
        d = abs(d)
        return "%s%d.%d" % (s, d // 10, d % 10)
    return ("-" if delta < 0 else "+") + str(abs(delta))


def age_secs(reading, now):
    return None if not reading or now < 0 else max(0, now - reading[0])


def is_stale(reading, now):
    a = age_secs(reading, now)
    return a is None or a > STALE_SECS


RED, YELLOW, GREEN, GRAY = 0xEF4444, 0xFACC15, 0x22C55E, 0x6B7280


def zone_color(mgdl, th):
    if mgdl <= th["urgent_low"] or mgdl >= th["urgent_high"]:
        return RED
    if mgdl <= th["low"] or mgdl >= th["high"]:
        return YELLOW
    return GREEN


URGENT_LOW_MIN, URGENT_LOW_MAX = 40, 90


def thresholds(cfg):
    def num(key, default, lo, hi):
        try:
            v = int(float(str(cfg.get(key, default)).strip()))
        except ValueError:
            v = default
        return min(hi, max(lo, v))
    ulow = num("urgent_low", 55, URGENT_LOW_MIN, URGENT_LOW_MAX)
    low = num("low", 80, ulow + 1, 150)
    high = num("high", 180, low + 10, 350)
    uhigh = num("urgent_high", 250, high, 400)
    return {"urgent_low": ulow, "low": low, "high": high, "urgent_high": uhigh}
