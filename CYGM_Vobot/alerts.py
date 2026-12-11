import asyncio
import time
import peripherals

URGENT_LOW, URGENT_HIGH, LOW, HIGH, GAP = "urgent_low", "urgent_high", "low", "high", "gap"
RANK = {URGENT_LOW: 3, URGENT_HIGH: 2, LOW: 1, HIGH: 1, GAP: 1}
TITLE = {URGENT_LOW: "URGENT LOW", URGENT_HIGH: "URGENT HIGH", LOW: "LOW", HIGH: "HIGH", GAP: "NO DATA"}
SNOOZE_SECS = 1800
GAP_SECS = 1200
STALE_SECS = 600
TONE_CAP_MS = 180000
CYCLE_MS = 10000


def tier(mgdl, th, enabled):
    # The urgent-low floor applies even with alerts switched off.
    if mgdl <= th["urgent_low"]:
        return URGENT_LOW
    if not enabled:
        return None
    if mgdl >= th["urgent_high"]:
        return URGENT_HIGH
    if mgdl <= th["low"]:
        return LOW
    if mgdl >= th["high"]:
        return HIGH
    return None


class Engine:
    def __init__(self):
        self.active = None
        self.snooze_until = 0
        self.snooze_rank = 0
        self.gap_snooze_until = 0
        self.acked_ts = 0

    def update(self, reading, now, th, enabled):
        kind = None
        if reading and now >= 0:
            age = now - reading[0]
            if age <= STALE_SECS:
                kind = tier(reading[1], th, enabled)
            elif enabled and age >= GAP_SECS:
                kind = GAP
        if kind == URGENT_LOW:
            # Acking urgent low only silences this reading.
            if self.acked_ts == reading[0]:
                kind = None
        elif kind == GAP:
            if now < self.gap_snooze_until:
                kind = None
        elif kind:
            if now < self.snooze_until:
                if RANK[kind] <= self.snooze_rank:
                    kind = None
                else:
                    # A snooze never covers a worse tier.
                    self.snooze_until = 0
                    self.snooze_rank = 0
        self.active = kind
        return kind

    def ack(self, now, reading):
        k = self.active
        if k == URGENT_LOW:
            self.acked_ts = reading[0] if reading else 0
        elif k == GAP:
            self.gap_snooze_until = now + SNOOZE_SECS
        elif k:
            self.snooze_until = now + SNOOZE_SECS
            self.snooze_rank = RANK[k]
        self.active = None
        return k


def _rgb(hex_color):
    return ((hex_color >> 16) & 255, (hex_color >> 8) & 255, hex_color & 255)


class Effects:
    def __init__(self):
        self.task = None
        self.kind = None
        self.buzzer = False
        self.light = False
        self.run = 0

    def start(self, kind, color, volume):
        if kind == self.kind and self.task is not None:
            return
        self.stop()
        self.kind = kind
        self.run += 1
        self.task = asyncio.create_task(self._run(self.run, kind, color, volume))

    def stop(self):
        t = self.task
        self.task = None
        self.kind = None
        self.run += 1
        if t is not None:
            try:
                t.cancel()
            except Exception:
                pass
        self._release()

    def _release(self):
        b = peripherals.buzzer
        if self.buzzer:
            try:
                b.set_volume(0)
                b.release()
            except Exception:
                pass
            self.buzzer = False
        if self.light:
            try:
                peripherals.ambient_light.set_color([(0, 0, 0)], True)
                peripherals.ambient_light.release()
            except Exception:
                pass
            self.light = False

    async def _tone(self, freq, vol, ms):
        b = peripherals.buzzer
        b.set_freq(freq)
        b.set_volume(vol)
        await asyncio.sleep_ms(ms)
        b.set_volume(0)

    async def _pattern(self, kind, vol):
        if kind in (URGENT_LOW, URGENT_HIGH):
            for i in range(3):
                await self._tone(2400, vol, 200)
                await asyncio.sleep_ms(100)
        elif kind == GAP:
            for f in (800, 1000, 1200):
                await self._tone(f, vol, 150)
        else:
            for f in (600, 700, 800):
                await self._tone(f, vol, 150)

    def _flash(self, on, rgb):
        if not self.light:
            return
        try:
            peripherals.ambient_light.set_color([rgb if on else (0, 0, 0)], True)
        except Exception:
            pass

    async def _run(self, rid, kind, color, volume):
        rgb = _rgb(color)
        started = time.ticks_ms()
        n = 0
        try:
            try:
                self.light = bool(peripherals.ambient_light.acquire())
                if self.light:
                    peripherals.ambient_light.brightness(100)
            except Exception:
                self.light = False
            while True:
                t0 = time.ticks_ms()
                urgent = kind == URGENT_LOW
                # Everything but urgent low goes light-only after 3 minutes.
                if urgent or time.ticks_diff(t0, started) < TONE_CAP_MS:
                    vol = min(100, max(volume, 60) + 15 * n) if urgent else volume
                    b = peripherals.buzzer
                    if b.enabled and vol > 0:
                        if not self.buzzer:
                            self.buzzer = bool(b.acquire())
                        if self.buzzer:
                            self._flash(True, rgb)
                            await self._pattern(kind, vol)
                n += 1
                on = True
                while time.ticks_diff(time.ticks_ms(), t0) < CYCLE_MS:
                    self._flash(on, rgb)
                    on = not on
                    await asyncio.sleep_ms(500)
        finally:
            # Don't release what a newer run has acquired.
            if rid == self.run:
                self._release()


SEG = (0x5F, 0x06, 0x3B, 0x2F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
SEG_DASH = 0x20
COLON = 0x80


def led_groups(mgdl, mmol, stale):
    # The colon on group 4 stands in for the mmol/L decimal point.
    if mgdl is None or stale:
        return [0, SEG_DASH, SEG_DASH, 0]
    if mmol:
        t = (mgdl * 555 + 500) // 1000
        i, f = t // 10, t % 10
        g = [SEG[i // 10] if i >= 10 else 0, SEG[i % 10], SEG[f], 0]
        g[3] |= COLON
        return g
    s = str(mgdl)
    s = " " * (4 - len(s)) + s
    return [0 if c == " " else SEG[int(c)] for c in s]


class LedClock:
    def __init__(self):
        self.held = False
        self.last = None

    def show(self, groups):
        led = peripherals.led_clock
        if not self.held:
            try:
                self.held = bool(led.acquire())
            except Exception:
                self.held = False
            self.last = None
            if self.held:
                led.set_display(5, 0)
                led.set_display(6, 0)
        if not self.held or groups == self.last:
            return
        for i in range(4):
            led.set_display(i + 1, groups[i])
        self.last = groups

    def release(self):
        if self.held:
            try:
                peripherals.led_clock.release()
            except Exception:
                pass
        self.held = False
        self.last = None
