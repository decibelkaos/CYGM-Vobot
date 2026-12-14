<p align="center">
  <img src="docs/assets/banner.svg" alt="CYGM Vobot: your CGM readings on the Vobot Mini Dock" width="100%">
</p>

<p align="center">
  <a href="https://github.com/decibelkaos/CYGM-Vobot/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/decibelkaos/CYGM-Vobot?color=22c55e&label=release"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-22c55e"></a>
  <a href="https://dock.myvobot.com/"><img alt="Vobot Mini Dock" src="https://img.shields.io/badge/device-Vobot%20Mini%20Dock-1c1f24"></a>
  <img alt="MicroPython and LVGL" src="https://img.shields.io/badge/MicroPython-LVGL%209-1c1f24">
  <a href="https://github.com/decibelkaos/CYGM"><img alt="Fork of CYGM" src="https://img.shields.io/badge/fork%20of-CYGM-22c55e"></a>
</p>

<p align="center">
  <a href="https://decibelkaos.github.io/CYGM-Vobot/"><b>Project page</b></a> ·
  <a href="https://github.com/decibelkaos/CYGM"><b>CYGM (parent project)</b></a> ·
  <a href="#install">Install</a> ·
  <a href="#set-up">Set up</a> ·
  <a href="#troubleshooting">Troubleshooting</a> ·
  <a href="#safety">Safety</a> ·
  <a href="https://github.com/decibelkaos/CYGM-Vobot/issues">Report a problem</a>
</p>

---

> **CYGM Vobot is a fork of [CYGM](https://github.com/decibelkaos/CYGM)**, the
> open-source DIY glucose display ([cygm.me](https://cygm.me)). CYGM is the
> parent project; this fork rebuilds it as an app for the
> [Vobot Mini Dock](https://dock.myvobot.com/).

CYGM Vobot puts your glucose on the Vobot Mini Dock. It reads what
your CGM system already shares through **Dexcom Share**, **LibreLinkUp** or
**Nightscout**, and shows it on the dock with a trend arrow, a chart and
bedside alerts. You don't need extra hardware, a CYGM account or a
subscription.

> [!IMPORTANT]
> CYGM Vobot is a **secondary display**. Keep using your official CGM app or
> receiver, and keep its alerts on. See [Safety](#safety).

## Contents

- [What it looks like](#what-it-looks-like)
- [Features](#features)
- [What you need](#what-you-need)
- [Install](#install)
- [Set up](#set-up)
- [Using it](#using-it)
- [Alarms](#alarms)
- [Updating and removing](#updating-and-removing)
- [Troubleshooting](#troubleshooting)
- [Privacy](#privacy)
- [Safety](#safety)
- [Development](#development)
- [CYGM, the parent project](#cygm-the-parent-project)
- [License](#license)

## What it looks like

<table>
  <tr>
    <td align="center"><img src="docs/assets/screen-home.svg" width="340" alt="Home screen: 112 mg/dL in green, a rising arrow, +4 mg/dL, 2 min ago"><br><sub><b>Home.</b> The value in its range color, the trend arrow, the change since the last reading and its age.</sub></td>
    <td align="center"><img src="docs/assets/screen-chart.svg" width="340" alt="Chart screen: three hours of readings over a green target band, with low, in range, high and average below"><br><sub><b>Chart.</b> 3, 6 or 12 hours over your target band, with time in each range.</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/assets/screen-alert.svg" width="340" alt="Urgent low alert: red screen, 52, press to acknowledge"><br><sub><b>Alert.</b> Buzzer, ambient light and a full-screen color you can read across the room.</sub></td>
    <td align="center"><img src="docs/assets/screen-night.svg" width="340" alt="Night face: a dim green 112 on black"><br><sub><b>Night.</b> In nightstand mode, one dim number in its range color.</sub></td>
  </tr>
</table>

<p align="center"><sub>Drawings of the dock's 320 × 240 screen, made from the app's own layout and colors.</sub></p>

## Features

- **Three data sources.** Dexcom Share (US, outside US and Japan), LibreLinkUp
  (every region, found automatically) and Nightscout.
- **A home screen you can trust at a glance.** The value is colored by range:
  green in range, yellow low or high, red urgent. Readings older than 10
  minutes turn gray and are struck through, and after 15 minutes the value is
  replaced with `---`, so an old number is never shown as current.
- **Chart.** Turn the knob to switch between 3, 6 and 12 hours. Below the chart
  are the Low, In range and High shares and the average. In range means
  between *your* low and high settings; it is not clinical Time in Range.
- **Bedside alarms.** Urgent low, low, high, urgent high and no data, each
  with its own level, on/off switch and tone. During an alarm the light flashes
  red and the LED clock fades **ALRM** in and out. Details under
  [Alarms](#alarms).
- **Settings on the dock.** Press the knob on the home screen to change levels,
  alarms, tones, volume and more, with no browser needed.
- **Keeps watch behind other apps.** CYGM Vobot keeps checking your readings
  while another app is on screen, even if the dock starts up in another app.
  An alarm still sounds, flashes the light and pops up over the other app.
- **Night face.** In the dock's nightstand mode the screen shows one dim,
  colored number.
- **LED clock.** While CYGM Vobot is on screen, your glucose replaces the time
  on the dock's LED clock. You can turn this off.
- **Units.** mg/dL or mmol/L. The clock follows the dock's 12- or 24-hour
  setting.
- **Private by design.** No CYGM account and no CYGM cloud. Your sign-in stays
  on the dock. See [Privacy](#privacy).

## What you need

- A **Vobot Mini Dock** on Wi-Fi, running firmware 1.1.0 or later. CYGM Vobot
  is tested on 1.2.5.
- One of these, already working on your phone:
  - **Dexcom Share**: the Dexcom app with **Share** turned on. You'll sign in
    with the account of the person wearing the sensor (the sharer).
  - **LibreLinkUp**: a LibreLinkUp *follower* account that has accepted the
    share invitation from the Libre app.
  - **Nightscout**: your site's address, and a token with read access if the
    site is locked.
- For installing by hand: a computer and a USB-C **data** cable. Some cables
  only carry power, and the dock won't show up with those.

## Install

CYGM Vobot is not in the Vobot App Gallery yet. Once it is, you'll install it
from the gallery like any other app. Until then, install it by hand. It takes
about five minutes.

### 1. Download the app

Download this repository as a ZIP (**Code → Download ZIP**) and unzip it, or
clone it:

```sh
git clone https://github.com/decibelkaos/CYGM-Vobot.git
```

The app is the `CYGM_Vobot` folder inside.

### 2. Turn on Developer Mode

On the dock, open **Settings → Miscellaneous → Experimental Features** and
turn on **Developer Mode**. Then **unplug the dock and plug it back in**.
Developer Mode only takes effect after a full power-off.

### 3. Copy the app to the dock

Connect the dock to your computer with the USB-C data cable, then use either
Thonny or the command line.

<details open>
<summary><b>Option A: Thonny (no command line)</b></summary>

1. Install [Thonny](https://thonny.org/).
2. In Thonny, open **Run → Configure interpreter**, choose
   **MicroPython (ESP32)**, and pick the dock's USB serial port. Click **OK**.
3. Click **Stop** in the toolbar. The Shell should show a `>>>` prompt.
4. Open **View → Files**. In the top pane, browse to the folder you unzipped.
5. In the bottom pane (the dock), open the `apps` folder. If there isn't one,
   right-click, choose **New directory** and name it `apps`.
6. In the top pane, right-click the `CYGM_Vobot` folder and choose
   **Upload to /apps**.
7. When the upload finishes, close Thonny, then unplug the dock and plug it
   back in.

Vobot's [developer guide](https://dock.myvobot.com/developer/getting_started/)
walks through the same steps with screenshots.

</details>

<details>
<summary><b>Option B: command line (Linux, macOS, Windows)</b></summary>

You need Python 3 and `pyserial`:

```sh
python3 -m pip install pyserial
```

Tell the tools which port the dock is on. On Linux it is usually
`/dev/ttyACM0`, on macOS `/dev/cu.usbmodem…`, and on Windows a `COM` port:

```sh
export VOBOT_PORT=/dev/ttyACM0          # Linux
export VOBOT_PORT=/dev/cu.usbmodem1101  # macOS; list them with ls /dev/cu.usbmodem*
set VOBOT_PORT=COM5                     # Windows (cmd); see Device Manager → Ports
```

Then copy the app and restart the dock:

```sh
python3 tools/upload.py CYGM_Vobot
python3 tools/reset.py
```

`upload.py` checks the size of every file after copying it. `reset.py`
restarts the dock and prints its boot messages, so you can see CYGM_Vobot
load.

</details>

> [!NOTE]
> On firmware 1.2.5, a soft reboot (Ctrl+D in a REPL) after uploading can leave
> the screen blank. Unplugging the dock and plugging it back in, or running
> `tools/reset.py`, always brings it back.

## Set up

1. On the dock, open **Home → Settings → Application Settings**.
2. On a phone or computer on the **same Wi-Fi**, open the dock's IP address in
   a browser (your router's list of connected devices shows it), and choose
   **CYGM_Vobot**.
3. Pick your **Data source** and fill in its fields. You only need the fields
   for the source you chose.

   | Source | Fields |
   |---|---|
   | Dexcom Share | **Dexcom username** and **Dexcom password** of the sharer's account, and **Dexcom region**: United States, Outside US or Japan. |
   | LibreLinkUp | **LibreLinkUp email** and **LibreLinkUp password** of the follower account. Leave **LibreLinkUp region** on Automatic unless sign-in fails. |
   | Nightscout | **Nightscout URL**, such as `https://your-site.example`, and a **Nightscout API token** if your site needs one. |

4. Choose your preferences. You can also change all of these later on the
   dock itself; see [Settings on the dock](#settings-on-the-dock).

   | Setting | Default | What it does |
   |---|---|---|
   | Units | mg/dL | How values are shown. |
   | Urgent low (mg/dL) | 55 | At or below this is red and sounds the urgent-low alarm, which is always on. Allowed: 40 to 90. |
   | Low (mg/dL) | 80 | At or below this is yellow and sounds the low alarm. Allowed: up to 150. |
   | High (mg/dL) | 180 | At or above this is yellow and sounds the high alarm. |
   | Urgent high (mg/dL) | 250 | At or above this is red and sounds the urgent-high alarm. |
   | Low / High / Urgent high / No data alarm | On | Turns that alarm on or off. |
   | Tone, for each alarm | see [Alarms](#alarms) | Triple, Double, Long, Pulse or Siren. |
   | Flash the light red during alarms | On | The dock's ambient light flashes red. |
   | Flash ALRM on the LED clock during alarms | On | The LED clock fades ALRM in and out. |
   | Alert volume | 100% | Buzzer loudness. |
   | Show glucose on the LED clock | On | Puts your glucose on the LED clock instead of the time while CYGM Vobot is on screen. |

   Levels are always entered in mg/dL, even when you display mmol/L. Each level
   stays below the next one up, so urgent low is always under low, and so on.

5. **Save**, then open **CYGM_Vobot** on the dock. The first reading appears
   within a few seconds. If the app was already open, it picks up the new
   settings within about 90 seconds.

The app checks for new readings about every 90 seconds. How often a new one
appears depends on your CGM: every five minutes for Dexcom, and as often as
every minute for Libre 3.

## Using it

The dock has a knob (turn and press) and an ESC button.

| On | Turn the knob | Press the knob | ESC |
|---|---|---|---|
| Home | Open the chart | Open the settings | Leave the app |
| Chart | 3 h / 6 h / 12 h | Back to home | Back to home |
| Settings | Move up and down | Change, or open an alarm's screen | Back |
| Alarm | | Acknowledge or snooze | |

CYGM Vobot takes part in the dock's app carousel, so it shows up when the dock
rotates between apps. When you leave it for another app, it keeps checking
your readings and keeps its alarms on.

### Settings on the dock

Press the knob on the home screen to open **Settings**. Turn to move, press to
change, and press ESC to go back.

- **Urgent low ›, Low ›, High ›, Urgent high ›, No data ›** each open that
  alarm's own screen:
  - **Alarm:** On or Off. Urgent low shows *Always on* and can't be switched
    off.
  - **Level:** press, turn to adjust in 5 mg/dL steps, then press to save or
    ESC to cancel. No data has no level.
  - **Tone:** each press moves to the next tone and plays it once.
  - **Test:** plays that alarm for 12 seconds. Press again to stop it.
- **Volume:** each press steps through 25, 50, 75 and 100%.
- **Flash light, Flash clock, Glucose on clock:** press to switch On or Off.
- **Units:** mg/dL or mmol/L.
- **Test alarm:** plays an alarm with the sound, light and clock together.

Sign-in details are only set from the web page, since the dock has no keyboard.

## Alarms

| Alarm | When | Can be turned off | Default tone | Press the knob to |
|---|---|---|---|---|
| **Urgent low** | At or below your urgent-low level (55 mg/dL by default) | No | Triple | Acknowledge this reading. The next reading at urgent low alarms again. |
| **Urgent high** | At or above your urgent-high level | Yes | Triple | Snooze 30 minutes |
| **Low** | At or below your low level | Yes | Double | Snooze 30 minutes |
| **High** | At or above your high level | Yes | Double | Snooze 30 minutes |
| **No data** | No new reading for 20 minutes | Yes | Long | Snooze 30 minutes |

The tones are **Triple** (three quick beeps), **Double** (two beeps), **Long**
(one long beep), **Pulse** (six fast beeps) and **Siren** (two alternating
pitches). They repeat every 10 seconds, at the buzzer's loudest pitch.

- During an alarm the screen turns red (urgent), amber (low or high) or gray
  (no data), the ambient light flashes red, and the LED clock fades **ALRM**
  in and out. When the alarm ends, the clock goes back to the time at your
  usual brightness.
- A worse alarm still sounds during a snooze. A snoozed low, for example,
  still alarms if you drop to urgent low. If you switch urgent high off, a
  reading above it still sounds the high alarm.
- Every alarm except urgent low stops beeping after three minutes. The light
  keeps flashing until you press the knob or the alarm clears.
- **With another app on screen,** the alarm still sounds and flashes the
  light, and a pop-up appears over that app. Press the knob on the pop-up to
  snooze or acknowledge. The dock keeps the LED clock for itself while another
  app is on screen, so ALRM only shows while CYGM Vobot is open.
- Urgent low keeps beeping until you acknowledge it or the reading rises. It
  starts at 60% volume, or your alert volume if that's higher, and gets louder
  each time it repeats.

## Updating and removing

**Update:** download the new version and repeat
[step 3](#3-copy-the-app-to-the-dock). Your settings are kept, because the dock
stores them outside the app folder.

**Remove:** in Thonny's **View → Files**, right-click `/apps/CYGM_Vobot` on
the dock and choose **Delete**, then unplug the dock and plug it back in.

## Troubleshooting

| You see | What to do |
|---|---|
| **Set up CYGM_Vobot** | No source is set up yet. Follow [Set up](#set-up). |
| **Dexcom sign-in failed** | Use the *sharer's* Dexcom account, not a follower's. Check the region (outside the US, pick *Outside US*) and make sure Share is on in the Dexcom app. |
| **LibreLinkUp sign-in failed** | Use the *follower* account. Check that it has accepted the invitation, and try signing in to the LibreLinkUp phone app with the same details. |
| **Accept the terms in the LibreLinkUp app** | Open the LibreLinkUp phone app with the follower account and accept the new terms. CYGM Vobot tries again on its own. |
| **No recent readings from …** | Sign-in worked, but the service has no new readings. Check that your phone app is uploading. |
| **Connection problem, retrying** | The service couldn't be reached. The app retries on its own, waiting longer between tries. |
| **No network** | Connect the dock to Wi-Fi. If it was already showing readings, the last one stays up with its age. |
| **Waiting for the clock** | The dock hasn't set its clock from the internet yet, and readings can't be dated without it. This clears once the dock is online. |
| The value is gray and struck through, or `---` | The newest reading is more than 10 (gray) or 15 (`---`) minutes old. See *No recent readings* above. |
| CYGM_Vobot isn't on the dock after copying | Check that the folder is `/apps/CYGM_Vobot` exactly, with `__init__.py` directly inside it, then unplug the dock and plug it back in. |
| The screen stays blank after a reboot from Thonny | Unplug the dock and plug it back in. |
| An alarm sounds but the clock doesn't show ALRM | Another app is on screen, and the dock doesn't share the LED clock then. Open CYGM Vobot, or answer the pop-up. |
| The dock doesn't show up on the computer | Try another USB-C cable (it must carry data). Check that Developer Mode is on and that you power-cycled the dock after turning it on. |

After a failed sign-in the app waits five minutes before trying again, so it
doesn't lock your account. Changing the sign-in details makes it try again
within about 90 seconds.

Still stuck? [Open an issue](https://github.com/decibelkaos/CYGM-Vobot/issues/new/choose)
with your data source, region and dock firmware version. **Never post your
password.**

## Privacy

There is no CYGM account and no CYGM cloud. Your sign-in details are saved on
the dock by its settings system. They are sent only to the service you chose,
when CYGM Vobot signs in to it. Readings go from that service straight to
your dock.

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
readings can be late or missing. Keep your official CGM app or receiver and
its alerts on. Never use CYGM Vobot as the only basis for a treatment
decision. Always confirm on your official CGM system before dosing or
treating.

## Development

```
CYGM_Vobot/           the app, exactly as it goes on the dock
  __init__.py         lifecycle, settings form, polling, heartbeat
  cgm.py              Dexcom Share, LibreLinkUp and Nightscout clients, history
  alerts.py           alert rules, buzzer, ambient light, LED clock
  ui.py               screens
  manifest.yml        App Gallery manifest
  resources/icon.png  app icon
tests/                host tests (CPython, device modules stubbed)
tools/                USB helpers for working on a real dock
docs/                 project page and README images
```

Run the tests on your computer, no dock needed:

```sh
python3 tests/test_cygm_vobot.py
```

The tools in `tools/` talk to the dock's REPL over USB. They need `pyserial`
and `VOBOT_PORT`, as in [Install, option B](#3-copy-the-app-to-the-dock).

```sh
python3 tools/upload.py CYGM_Vobot     # copy the app to /apps
python3 tools/reset.py                 # restart the dock, show boot messages
python3 tools/logcap.py 300 dock.log   # save five minutes of serial log
python3 tools/repl.py "import os; print(os.listdir('/apps'))"
```

`repl.py` stops the dock's app loop, so run `reset.py` after it. Network
calls only work inside the running app, not from the REPL.

**Packaging.** The App Gallery takes a `.vbt` package. Build one by running
Vobot's packaging tool from the
[publishing guide](https://dock.myvobot.com/developer/guides/publishing-guide/)
on the `CYGM_Vobot` folder. Ready-made packages are attached to each
[release](https://github.com/decibelkaos/CYGM-Vobot/releases).

Bug reports and pull requests are welcome. Keep changes small, run the tests,
and say which dock firmware and data source you tested on.

## CYGM, the parent project

CYGM Vobot is a fork of [CYGM](https://github.com/decibelkaos/CYGM)
([cygm.me](https://cygm.me)), an open-source glucose display that runs on its
own ESP32 hardware. CYGM is where this project comes from:

- the Dexcom Share, LibreLinkUp and Nightscout clients are ported from the
  CYGM firmware;
- the range colors, the 10-minute stale rule, the urgent-low floor (55 mg/dL
  by default, 40 to 90) and the chart statistics follow CYGM, so both read the
  same way;
- the heartbeat is CYGM's, and Mini Docks are counted alongside CYGM devices
  at [cygm.me](https://cygm.me).

CYGM Vobot rewrites that work in MicroPython and LVGL so it runs as a Mini
Dock app with no extra hardware. The CYGM firmware remains the full-featured
version, with a touchscreen, weather, OTA updates and SD logging. If you want
a dedicated display, start with [CYGM](https://github.com/decibelkaos/CYGM).
Problems with the CYGM firmware itself belong in
[its issues](https://github.com/decibelkaos/CYGM/issues).

### Trademarks

Dexcom, Dexcom Share, LibreLinkUp, FreeStyle Libre and Nightscout are
trademarks of their respective owners. This project is not affiliated with or
endorsed by them, or by Vobot.

## License

[MIT](LICENSE) © 2026 Carl Brothers
