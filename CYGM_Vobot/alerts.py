import asyncio
import time
import lvgl as lv
import peripherals

URGENT_LOW, URGENT_HIGH, LOW, HIGH, GAP = "urgent_low", "urgent_high", "low", "high", "gap"
RANK = {URGENT_LOW: 3, URGENT_HIGH: 2, LOW: 1, HIGH: 1, GAP: 1}
TITLE = {URGENT_LOW: "URGENT LOW", URGENT_HIGH: "URGENT HIGH", LOW: "LOW", HIGH: "HIGH", GAP: "NO DATA"}
SNOOZE_SECS = 1800
GAP_SECS = 1200
STALE_SECS = 600
TONE_CAP_MS = 180000
TONE_HZ = 2400
CYCLE_MS = 10000
ALARM_RGB = (255, 0, 0)
CLOCK_FADE_MS = 500
CLOCK_STEP_MS = 20


# Each tone is (Hz, ms on, ms off) steps at the buzzer's loudest pitches.
TONES = {
    "triple": [(TONE_HZ, 200, 100)] * 3,
    "double": [(TONE_HZ, 300, 200)] * 2,
    "long": [(TONE_HZ, 600, 0)],
    "pulse": [(TONE_HZ, 80, 70)] * 6,
    "siren": [(TONE_HZ, 250, 0), (2000, 250, 0)] * 2,
}
TONE_NAMES = ("triple", "double", "long", "pulse", "siren")
TONE_LABELS = {"triple": "Triple", "double": "Double", "long": "Long", "pulse": "Pulse", "siren": "Siren"}
DEFAULT_TONE = {URGENT_LOW: "triple", URGENT_HIGH: "triple", LOW: "double", HIGH: "double", GAP: "long"}


def _is_on(enabled, kind):
    return enabled.get(kind, False) if isinstance(enabled, dict) else bool(enabled)


def tier(mgdl, th, enabled):
    # Urgent low can't be switched off. A disabled tier falls through to the next.
    if mgdl <= th["urgent_low"]:
        return URGENT_LOW
    if mgdl >= th["urgent_high"] and _is_on(enabled, URGENT_HIGH):
        return URGENT_HIGH
    if mgdl <= th["low"] and _is_on(enabled, LOW):
        return LOW
    if mgdl >= th["high"] and _is_on(enabled, HIGH):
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
            elif _is_on(enabled, GAP) and age >= GAP_SECS:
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


class Effects:
    def __init__(self, led=None):
        self.led = led
        self.clock_level = None
        self.timer = None
        self.task = None
        self.kind = None
        self.buzzer = False
        self.light = False
        self.run = 0

    def start(self, kind, volume, light=True, clock=True, tone=None):
        if kind == self.kind and self.task is not None:
            return
        self.stop()
        self.kind = kind
        self.run += 1
        tone = tone if tone in TONES else DEFAULT_TONE.get(kind, "double")
        self.task = asyncio.create_task(self._run(self.run, kind, volume, light, clock, tone))

    def preview(self, tone, volume):
        # Plays a tone once, unless an alarm has the buzzer.
        if self.task is None and tone in TONES:
            asyncio.create_task(self._preview(tone, volume))

    async def _preview(self, tone, volume):
        b = peripherals.buzzer
        if not b.enabled or not b.acquire():
            return
        try:
            await self._play(tone, volume)
        finally:
            try:
                b.set_volume(0)
                b.release()
            except Exception:
                pass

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
        self._clock_off()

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

    async def _play(self, tone, vol):
        b = peripherals.buzzer
        for hz, on, off in TONES[tone]:
            b.set_freq(hz)
            b.set_volume(vol)
            await asyncio.sleep_ms(on)
            b.set_volume(0)
            if off:
                await asyncio.sleep_ms(off)

    def _flash(self, on):
        if not self.light:
            return
        try:
            peripherals.ambient_light.set_color([ALARM_RGB if on else (0, 0, 0)], True)
        except Exception:
            pass

    def _clock_on(self):
        # An LVGL timer drives the fade, so the beeps can't stall it. A machine.Timer
        # at this rate starves the firmware's scheduler and hangs the dock.
        led = self.led
        lc = peripherals.led_clock
        led.show(SEG_ALRM)
        if not led.held:
            return
        if self.clock_level is None:
            self.clock_level = lc.brightness()
        if self.timer is not None:
            try:
                self.timer.delete()
            except Exception:
                pass
        t0 = time.ticks_ms()

        def tick(_):
            ph = time.ticks_diff(time.ticks_ms(), t0) % (2 * CLOCK_FADE_MS)
            if ph >= CLOCK_FADE_MS:
                ph = 2 * CLOCK_FADE_MS - ph
            try:
                lc.brightness(100 - 100 * ph // CLOCK_FADE_MS)
            except Exception:
                pass

        self.timer = lv.timer_create(tick, CLOCK_STEP_MS, None)

    def _clock_off(self):
        if self.timer is not None:
            try:
                self.timer.delete()
            except Exception:
                pass
            self.timer = None
        # Back to the user's brightness before anyone releases the clock.
        if self.clock_level is not None:
            try:
                peripherals.led_clock.brightness(self.clock_level)
            except Exception:
                pass
            self.clock_level = None

    async def _run(self, rid, kind, volume, light, clock, tone):
        started = time.ticks_ms()
        n = 0
        try:
            if clock and self.led is not None:
                try:
                    self._clock_on()
                except Exception as e:
                    print("LED clock alarm failed:", e)
            if light:
                try:
                    self.light = bool(peripherals.ambient_light.acquire())
                    if self.light:
                        peripherals.ambient_light.brightness(100)
                except Exception:
                    self.light = False
            while True:
                t0 = time.ticks_ms()
                urgent = kind == URGENT_LOW
                # Everything but urgent low goes silent after 3 minutes.
                if urgent or time.ticks_diff(t0, started) < TONE_CAP_MS:
                    vol = min(100, max(volume, 60) + 15 * n) if urgent else volume
                    b = peripherals.buzzer
                    if b.enabled and vol > 0:
                        if not self.buzzer:
                            self.buzzer = bool(b.acquire())
                        if self.buzzer:
                            self._flash(True)
                            await self._play(tone, vol)
                n += 1
                on = True
                while time.ticks_diff(time.ticks_ms(), t0) < CYCLE_MS:
                    self._flash(on)
                    on = not on
                    await asyncio.sleep_ms(500)
        finally:
            # Don't release what a newer run has acquired.
            if rid == self.run:
                self._release()
                self._clock_off()


SEG = (0x5F, 0x06, 0x3B, 0x2F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F)
SEG_DASH = 0x20
# Segment bits: a 0x01, b 0x02, c 0x04, d 0x08, e 0x10, g 0x20, f 0x40.
SEG_ALRM = [0x77, 0x58, 0x30, 0x57]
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
