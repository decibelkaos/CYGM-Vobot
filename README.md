# CYGM Vobot

Your CGM readings on a [Vobot Mini Dock](https://dock.myvobot.com/).

CYGM Vobot is a fork of [CYGM](https://github.com/decibelkaos/CYGM), the
open-source DIY glucose display ([cygm.me](https://cygm.me)), rebuilt as a
Mini Dock app. It shows the readings your CGM system shares through
**Dexcom Share**, **LibreLinkUp** or **Nightscout** on the dock's screen,
with a trend arrow, a chart and bedside alerts. You don't need any extra
hardware, a CYGM account or a subscription.

CYGM Vobot is a **secondary display**. It reads what your CGM system publishes
to its cloud, so keep using your official app or receiver and keep its alerts
on.

## Features

- **Three data sources.** Dexcom Share (US, outside US, Japan), LibreLinkUp
  (every region, found automatically) and Nightscout.
- **Home screen.** A large value colored by range, signed delta, trend arrow,
  minutes since the reading and the time. Readings older than 10 minutes gray
  out and are struck through. After 15 minutes the value is replaced with
  `---`, so an old number is never shown as current.
- **Chart.** Turn the knob to switch between 3, 6 and 12 hours. Below the chart
  are the Low, In range and High shares and the average. In range means
  between *your* low and high settings; it is not clinical Time in Range.
- **Alerts.** Urgent low, low, high, urgent high and no data, sounded on the
  buzzer and flashed on the ambient light.
  - Urgent low (55 mg/dL) is always on and can't be snoozed. Acknowledging it
    silences that one reading only.
  - The other alerts snooze for 30 minutes, and a worse alert still sounds
    during a snooze.
- **Night face.** In nightstand mode the screen shows one dim, colored number.
- **LED clock.** Optionally, the glucose value replaces the time on the dock's
  LED clock.
- **Units.** mg/dL or mmol/L, and a 12- or 24-hour clock following the dock's
  setting.

## Install

CYGM Vobot is not in the Vobot App Gallery yet. Until it is, install it by
hand:

1. On the dock, turn on **Settings → Miscellaneous → Experimental Features →
   Developer Mode**, then unplug the dock and plug it back in.
2. Connect the dock to your computer with a USB-C data cable.
3. Copy the `CYGM_Vobot` folder into `/apps` on the dock. You can use
   [Thonny](https://thonny.org/) (**View → Files**, then right-click the folder
   and choose **Upload to /apps**), following Vobot's
   [developer guide](https://dock.myvobot.com/developer/getting_started/), or
   use `tools/upload.py` from this repo.
4. Unplug the dock and plug it back in.

On firmware 1.2.5, a soft reboot (Ctrl+D) after uploading can leave the
screen blank. Power-cycling the dock, or running `tools/reset.py`, always
brings it back.

## Set up

1. On the dock, open **Home → Settings → Application Settings**.
2. In a browser on the same network, open the dock's IP address and pick
   **CYGM_Vobot**.
3. Choose your data source and sign in:
   - **Dexcom Share**: the account of the person wearing the sensor (the
     sharer), with Share turned on in the Dexcom app, and your region.
   - **LibreLinkUp**: the email and password of a follower account that has
     accepted the share invitation. Accept any pending terms in the
     LibreLinkUp app first.
   - **Nightscout**: your site's address, and a token with read access if the
     site is locked.
4. Set the units, your low, high and urgent-high levels (entered in mg/dL), the
   alert volume, and whether to show glucose on the LED clock.
5. Save, then open CYGM_Vobot. The first reading appears within a few
   seconds, and new ones are checked for about every 90 seconds. How often a
   new reading appears depends on your CGM: every five minutes for Dexcom,
   and as often as every minute for Libre 3.

## Using it

| On | Turn the knob | Press the knob | ESC |
|---|---|---|---|
| Home | Open the chart | Open the chart | Leave the app |
| Chart | 3 h / 6 h / 12 h | Back to home | Back to home |
| Alert | | Acknowledge or snooze | |

## Privacy

There is no CYGM account and no CYGM cloud. Your sign-in details are saved on
the dock by its settings system. They are sent only to the service you chose,
when CYGM Vobot signs in to it. Readings go from that service straight to your
dock.

The app contacts these hosts:

- **Your CGM service:** `share2.dexcom.com`, `shareous1.dexcom.com` or
  `share.dexcom.jp`; `api*.libreview.io` or `api.libreview.ru`; or your
  Nightscout site.
- **`cygm.me`:** a heartbeat every 15 minutes. It carries a random device ID
  (made on the dock the first time, not derived from any hardware address),
  the app version and the word `vobot`. It sends no glucose data, sign-in
  details or location. Like any web request, it arrives from your network's
  public address. It works the same way as the heartbeat in the CYGM firmware:
  the count of active devices tells us the project is being used.

## Safety

CYGM Vobot is an experimental, open-source secondary display. It is not
FDA-cleared or approved, and it has not been clinically validated. It depends
on your phone, your CGM service, your Wi-Fi and the dock all working, so
readings can be late or missing. Keep your official CGM app or receiver and its
alerts on. Never use CYGM Vobot as the only basis for a treatment decision.
Always confirm on your official CGM system before dosing or treating.

## Development

```
CYGM_Vobot/          the app, exactly as it goes on the dock
  __init__.py        lifecycle, settings form, polling, heartbeat
  cgm.py             Dexcom Share, LibreLinkUp and Nightscout clients, history
  alerts.py          alert rules, buzzer, ambient light, LED clock
  ui.py              screens
  manifest.yml       App Gallery manifest
tests/               host tests (CPython, device modules stubbed)
tools/               USB helpers for working on a real dock
```

Run the tests with `python3 tests/test_cygm_vobot.py`.

The tools in `tools/` need `pyserial`. They talk to the dock's REPL over USB.
Set `VOBOT_PORT` if the dock isn't on `/dev/ttyACM0`:

```
export VOBOT_PORT=/dev/ttyACM0
python3 tools/upload.py CYGM_Vobot   # copy the app to /apps
python3 tools/reset.py               # restart the dock, show boot messages
python3 tools/logcap.py 300 dock.log # save the serial log
```

To make a `.vbt` package for the App Gallery, run Vobot's packaging tool
from the [publishing guide](https://dock.myvobot.com/developer/guides/publishing-guide/)
on the `CYGM_Vobot` folder. Ready-made packages are attached to each
[release](https://github.com/decibelkaos/CYGM-Vobot/releases).

Tested on a Mini Dock running firmware 1.2.5, with Dexcom Share.

## Credits

CYGM Vobot is a port of [CYGM](https://github.com/decibelkaos/CYGM), an
open-source ESP32 glucose display, to the
[Vobot Mini Dock](https://dock.myvobot.com/). The CYGM firmware remains the
full-featured version, with a touchscreen, weather, OTA updates and SD
logging.

Dexcom, Dexcom Share, LibreLinkUp, FreeStyle Libre and Nightscout are
trademarks of their respective owners. This project is not affiliated with or
endorsed by them, or by Vobot.

## License

[MIT](LICENSE)
