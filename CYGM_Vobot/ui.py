import lvgl as lv
from . import cgm
from . import alerts

W, H = 320, 240
WHITE, LIGHT, GRAYT, DIM, AMBER = 0xFFFFFF, 0xE5E7EB, 0x9CA3AF, 0x6B7280, 0xF59E0B
ALERT_BG = {alerts.URGENT_LOW: 0xB91C1C, alerts.URGENT_HIGH: 0xB91C1C, alerts.LOW: 0xB45309,
            alerts.HIGH: 0xB45309, alerts.GAP: 0x374151}
HOURS = (3, 6, 12)
MENU_ROWS = 7
SELECT_BG = 0x1F2937

# x right, y down
_DIRS = {cgm.DOUBLE_UP: (0, -1), cgm.SINGLE_UP: (0, -1), cgm.FORTY_FIVE_UP: (0.707, -0.707),
         cgm.FLAT: (1, 0), cgm.FORTY_FIVE_DOWN: (0.707, 0.707), cgm.SINGLE_DOWN: (0, 1),
         cgm.DOUBLE_DOWN: (0, 1)}


def _c(hex_color):
    return lv.color_hex(hex_color)


def _box(parent, w, h, bg=None):
    o = lv.obj(parent)
    o.set_size(w, h)
    o.set_style_border_width(0, 0)
    o.set_style_pad_all(0, 0)
    o.set_style_radius(0, 0)
    o.remove_flag(lv.obj.FLAG.SCROLLABLE)
    if bg is None:
        o.set_style_bg_opa(lv.OPA.TRANSP, 0)
    else:
        o.set_style_bg_color(_c(bg), 0)
        o.set_style_bg_opa(lv.OPA.COVER, 0)
    return o


def _label(parent, font, color, text):
    l = lv.label(parent)
    l.set_style_text_font(font, 0)
    l.set_style_text_color(_c(color), 0)
    l.set_text(text)
    return l


def _line(parent, pts, color, width):
    ln = lv.line(parent)
    ln.set_points([{"x": int(x), "y": int(y)} for x, y in pts], len(pts))
    ln.set_style_line_width(width, 0)
    ln.set_style_line_color(_c(color), 0)
    ln.set_style_line_rounded(True, 0)
    return ln


def _dim(hex_color, k):
    r, g, b = (hex_color >> 16) & 255, (hex_color >> 8) & 255, hex_color & 255
    return (int(r * k) << 16) | (int(g * k) << 8) | int(b * k)


def arrow_polylines(trend, cx, cy, r):
    d = _DIRS.get(trend)
    if d is None:
        return []
    dx, dy = d
    px, py = -dy, dx
    offsets = (-9, 9) if trend in (cgm.DOUBLE_UP, cgm.DOUBLE_DOWN) else (0,)
    h = r * 0.55
    out = []
    for o in offsets:
        ox, oy = cx + px * o, cy + py * o
        tip = (ox + dx * r, oy + dy * r)
        tail = (ox - dx * r, oy - dy * r)
        bx, by = tip[0] - dx * h, tip[1] - dy * h
        out.append([tail, tip])
        out.append([(bx + px * h, by + py * h), tip, (bx - px * h, by - py * h)])
    return out


class UI:
    def __init__(self, scr):
        self.scr = scr
        self.sig = None
        self.hours = 3
        self.page = "home"

    def cycle_hours(self, step):
        i = HOURS.index(self.hours)
        self.hours = HOURS[(i + step) % len(HOURS)]
        self.sig = None

    def render(self, st):
        reading = st.get("reading")
        now = st["now"]
        age = cgm.age_secs(reading, now)
        if self.page == "settings":
            mode = "settings"
        else:
            mode = st.get("msg") and "msg" or ("night" if st.get("night") else self.page)
        sig = (mode, st.get("menu"), st.get("msg"), reading, st.get("delta"), st.get("status"), st.get("clock"),
               None if age is None else age // 60, st.get("alert"), self.hours, st.get("mmol"),
               len(st["history"].rows) if mode == "chart" else 0)
        if sig == self.sig:
            return
        self.sig = sig
        self.scr.clean()
        root = _box(self.scr, W, H, 0x000000)
        if mode == "msg":
            self._msg(root, st["msg"])
        elif mode == "night":
            self._night(root, st, age)
        elif mode == "chart":
            self._chart(root, st)
        elif mode == "settings":
            self._settings(root, st)
        else:
            self._home(root, st, age)
        if st.get("alert") and mode != "msg":
            self._alert(st, age)

    def _value_text(self, st, reading, age):
        if reading is None or age is None or age > cgm.HIDE_SECS:
            return "---", True
        return cgm.fmt_value(reading[1], st["mmol"]), False

    def _msg(self, root, msg):
        title, body = msg
        t = _label(root, lv.font_ascii_bold_22, WHITE, title)
        t.align(lv.ALIGN.TOP_MID, 0, 40)
        b = _label(root, lv.font_ascii_18, GRAYT, body)
        b.set_width(W - 30)
        b.set_long_mode(lv.label.LONG.WRAP)
        b.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
        b.align(lv.ALIGN.TOP_MID, 0, 85)

    def _home(self, root, st, age):
        reading = st.get("reading")
        stale = age is None or age > cgm.STALE_SECS
        text, hidden = self._value_text(st, reading, age)
        color = DIM if stale else cgm.zone_color(reading[1], st["th"])

        _label(root, lv.font_ascii_18, GRAYT, st.get("clock", "")).align(lv.ALIGN.TOP_LEFT, 10, 6)
        _label(root, lv.font_ascii_14, GRAYT, st.get("source", "")).align(lv.ALIGN.TOP_RIGHT, -10, 8)

        if hidden:
            v = _label(root, lv.font_ascii_bold_48, DIM, text)
        else:
            v = _label(root, lv.font_numbers_92, color, text)
            if stale:
                v.set_style_text_decor(lv.TEXT_DECOR.STRIKETHROUGH, 0)
        v.align(lv.ALIGN.LEFT_MID, 14, -12)

        if reading and not hidden:
            lines = arrow_polylines(reading[2], 0, 0, 26)
            if lines:
                box = _box(root, 80, 80)
                box.align(lv.ALIGN.RIGHT_MID, -10, -22)
                for pts in lines:
                    _line(box, [(x + 40, y + 40) for x, y in pts], color, 7)
            else:
                _label(root, lv.font_ascii_bold_28, color, "?").align(lv.ALIGN.RIGHT_MID, -42, -22)
        unit = "mmol/L" if st["mmol"] else "mg/dL"
        _label(root, lv.font_ascii_14, GRAYT, unit).align(lv.ALIGN.RIGHT_MID, -22, 30)

        if not stale and st.get("delta"):
            _label(root, lv.font_ascii_bold_22, WHITE, st["delta"] + " " + unit).align(lv.ALIGN.BOTTOM_LEFT, 14, -34)
        if age is not None:
            m = age // 60
            ago = "just now" if m < 1 else ("%d min ago" % m if m < 120 else "%d h ago" % (m // 60))
            _label(root, lv.font_ascii_18, AMBER if stale else GRAYT, ago).align(lv.ALIGN.BOTTOM_RIGHT, -12, -36)
        status = st.get("status")
        if status:
            s = _label(root, lv.font_ascii_14, AMBER, status)
            s.set_width(W - 20)
            s.set_long_mode(lv.label.LONG.SCROLL_CIRCULAR)
            s.set_style_text_align(lv.TEXT_ALIGN.CENTER, 0)
            s.align(lv.ALIGN.BOTTOM_MID, 0, -8)

    def _night(self, root, st, age):
        reading = st.get("reading")
        stale = age is None or age > cgm.STALE_SECS
        text, hidden = self._value_text(st, reading, age)
        if hidden:
            v = _label(root, lv.font_ascii_bold_48, 0x3A3A3A, text)
        else:
            col = 0x3A3A3A if stale else _dim(cgm.zone_color(reading[1], st["th"]), 0.45)
            v = _label(root, lv.font_numbers_92, col, text)
            if stale:
                v.set_style_text_decor(lv.TEXT_DECOR.STRIKETHROUGH, 0)
        v.center()

    def _chart(self, root, st):
        th, mmol, now = st["th"], st["mmol"], st["now"]
        rows = st["history"].window(self.hours, now)
        _label(root, lv.font_ascii_bold_18, WHITE, "%d h" % self.hours).align(lv.ALIGN.TOP_LEFT, 10, 4)
        reading = st.get("reading")
        if reading:
            _label(root, lv.font_ascii_18, GRAYT,
                   cgm.fmt_value(reading[1], mmol) + (" mmol/L" if mmol else " mg/dL")).align(lv.ALIGN.TOP_RIGHT, -10, 4)
        x0, x1, y0, y1 = 36, 312, 30, 186
        top = 300
        for r in rows:
            if r[1] + 10 > top:
                top = min(400, r[1] + 10)
        bot = 40
        t0 = now - self.hours * 3600

        def yv(v):
            v = min(top, max(bot, v))
            return y1 - (v - bot) * (y1 - y0) // (top - bot)

        def xt(t):
            return x0 + (t - t0) * (x1 - x0) // (self.hours * 3600)

        band = _box(root, x1 - x0, yv(th["low"]) - yv(th["high"]), cgm.GREEN)
        band.set_style_bg_opa(40, 0)
        band.set_pos(x0, yv(th["high"]))
        for v, col in ((th["urgent_low"], cgm.RED), (th["low"], cgm.YELLOW), (th["high"], cgm.YELLOW)):
            _line(root, [(x0, yv(v)), (x1, yv(v))], col, 1)
            _label(root, lv.font_ascii_10, col, cgm.fmt_value(v, mmol)).set_pos(4, yv(v) - 6)
        _label(root, lv.font_ascii_10, DIM, "-%dh" % self.hours).set_pos(x0, y1 + 2)
        _label(root, lv.font_ascii_10, DIM, "now").set_pos(x1 - 18, y1 + 2)

        if len(rows) < 2:
            _label(root, lv.font_ascii_18, GRAYT, "Not enough readings yet").align(lv.ALIGN.CENTER, 0, -10)
        else:
            step = len(rows) // 150 + 1
            seg = []
            prev_t = None
            for r in rows[::step] + ([rows[-1]] if (len(rows) - 1) % step else []):
                if prev_t is not None and r[0] - prev_t > 900 and seg:
                    if len(seg) > 1:
                        _line(root, seg, LIGHT, 2)
                    seg = []
                seg.append((xt(r[0]), yv(r[1])))
                prev_t = r[0]
            if len(seg) > 1:
                _line(root, seg, LIGHT, 2)
            last = rows[-1]
            dot = _box(root, 8, 8, cgm.zone_color(last[1], th))
            dot.set_style_radius(lv.RADIUS_CIRCLE, 0)
            dot.set_pos(xt(last[0]) - 4, yv(last[1]) - 4)

        s = cgm.stats(rows, th["low"], th["high"])
        if s:
            items = (("Low %d%%" % s[0], cgm.YELLOW), ("In range %d%%" % s[1], cgm.GREEN),
                     ("High %d%%" % s[2], cgm.YELLOW),
                     ("Avg " + cgm.fmt_value(s[3], mmol), WHITE))
            x = 8
            for text, col in items:
                l = _label(root, lv.font_ascii_14, col, text)
                l.set_pos(x, 212)
                x += 8 + 7 * len(text)

    def _settings(self, root, st):
        title, i, editing, rows = st["menu"]
        _label(root, lv.font_ascii_bold_22, WHITE, title).align(lv.ALIGN.TOP_LEFT, 10, 6)
        top = max(0, min(i - MENU_ROWS // 2, len(rows) - MENU_ROWS))
        for n in range(top, min(len(rows), top + MENU_ROWS)):
            label, value = rows[n]
            y = 38 + (n - top) * 26
            sel = n == i
            if sel:
                bar = _box(root, W - 12, 24, SELECT_BG)
                bar.set_style_radius(6, 0)
                bar.set_pos(6, y - 2)
            _label(root, lv.font_ascii_18, WHITE if sel else LIGHT, label).set_pos(14, y)
            if sel and editing:
                col = AMBER
            elif value == "On":
                col = cgm.GREEN
            elif value == "Off":
                col = DIM
            else:
                col = GRAYT
            _label(root, lv.font_ascii_18, col, value).align(lv.ALIGN.TOP_RIGHT, -14, y)
        hint = "Turn: adjust  Press: save  ESC: cancel" if editing else "Turn: move  Press: change  ESC: back"
        _label(root, lv.font_ascii_14, DIM, hint).align(lv.ALIGN.BOTTOM_MID, 0, -6)

    def _alert(self, st, age):
        kind = st["alert"]
        ov = _box(self.scr, W, H, ALERT_BG.get(kind, 0x374151))
        _label(ov, lv.font_ascii_bold_28, WHITE, alerts.TITLE.get(kind, "ALERT")).align(lv.ALIGN.TOP_MID, 0, 22)
        reading = st.get("reading")
        if kind == alerts.GAP:
            m = 0 if age is None else age // 60
            body = _label(ov, lv.font_ascii_22, WHITE, "No new reading for %d min" % m)
        else:
            body = _label(ov, lv.font_numbers_72, WHITE, cgm.fmt_value(reading[1], st["mmol"]))
        body.align(lv.ALIGN.CENTER, 0, 0)
        hint = "Press to acknowledge" if kind == alerts.URGENT_LOW else "Press to snooze 30 min"
        _label(ov, lv.font_ascii_18, WHITE, hint).align(lv.ALIGN.BOTTOM_MID, 0, -20)
