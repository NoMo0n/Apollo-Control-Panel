# Apollo Control Panel

[![CI](https://github.com/NoMo0n/Apollo-Control-Panel/actions/workflows/ci.yml/badge.svg)](https://github.com/NoMo0n/Apollo-Control-Panel/actions/workflows/ci.yml)

A desk-sized replica of an Apollo Command Module switch panel that plugs into your computer over USB. Its toggle switches and **Master Alarm** button work as a game controller and keyboard. The Master Alarm light can flash for Discord messages, a running game, a failed build, or anything else you hook up to it.

![The Panel page: a live digital twin of the hardware](docs/images/panel-page.png)

It has two parts:

- **Firmware** for an [Adafruit ItsyBitsy 32u4](https://www.adafruit.com/product/3677) microcontroller. The panel shows up as a USB joystick and keyboard on Windows and macOS, with no drivers needed.
- **Apollo LED**, a companion app for Windows and macOS. It decides what the Master Alarm light does, sets what each switch types or opens, and shows a live "digital twin" of the panel for testing.

## Contents

- [Hardware](#hardware)
- [Install the firmware](#install-the-firmware)
- [Install the app](#install-the-app)
- [Using the app](#using-the-app)
- [Control the LED from your own software](#control-the-led-from-your-own-software)
- [Building from source](#building-from-source)
- [Project layout](#project-layout)
- [Credits and license](#credits-and-license)

## Hardware

### Parts

| Part | Notes |
|---|---|
| [Adafruit ItsyBitsy 32u4](https://www.adafruit.com/product/3677) (5V 16 MHz or 3V 8 MHz) | The brains. Its ATmega32u4 chip has native USB, so it can act as a joystick and keyboard. |
| 3 × ON-OFF-ON toggle switches | The top row ("NORMAL"). Each one is two buttons, up and down. |
| 3 × ON-OFF toggle switches | The bottom row ("EMER BYPASS / FUEL CELL HEATERS"). |
| 1 × momentary push button with a built-in LED, or a button plus a separate LED | The **Master Alarm**. |
| 3D-printed faceplate | The [Apollo Command Module Master Alarm Panel Section](https://makerworld.com/en/models/3021734-apollo-command-module-master-alarm-panel-section#profileId-3394991) model on MakerWorld. |

### Wiring

Every switch connects its pin to **GND** when it is ON. The firmware uses the chip's built-in pull-up resistors, so no other resistors are needed.

| Control | Button # | ItsyBitsy pin |
|---|---|---|
| Bottom switch 1 | 1 | 7 |
| Bottom switch 2 | 2 | 9 |
| Bottom switch 3 | 3 | 10 |
| Top switch 1, up / down | 4 / 5 | A0 / A1 |
| Top switch 2, up / down | 6 / 7 | A2 / A3 |
| Top switch 3, up / down | 8 / 9 | A4 / A5 |
| Master Alarm button | 10 | 11 |
| Master Alarm LED | — | 12 → LED +, LED − → GND |

For an ON-OFF-ON switch, wire its **middle (common) terminal to GND** and its two outer terminals to its two pins. In the middle (OFF) position, neither button is pressed.

To use different pins, change `INPUT_PINS` and `LED_PIN` at the top of [`firmware/apollo_switch/apollo_switch.ino`](firmware/apollo_switch/apollo_switch.ino).

### Optional: the mini panel

The mini panel is a smaller build with just the **Master Alarm** button and **one ON-OFF switch**. It uses the same ItsyBitsy and the same pins as the matching controls on the full panel:

| Control | Button # | ItsyBitsy pin |
|---|---|---|
| ON-OFF switch | 1 | 7 |
| Master Alarm button | 2 | 11 |
| Master Alarm LED | — | 12 → LED +, LED − → GND |

It needs the mini version of the firmware (see below). The full panel's firmware is unchanged and stays the default.

## Install the firmware

1. Install the [Arduino IDE](https://www.arduino.cc/en/software).
2. Open **File › Preferences**. Under **Additional boards manager URLs**, add:
   `https://adafruit.github.io/arduino-board-index/package_adafruit_index.json`
3. Open **Tools › Board › Boards Manager**, then install **Adafruit AVR Boards**.
4. Open `firmware/apollo_switch/apollo_switch.ino`.
   **Mini panel only:** near the top, change `#define APOLLO_MINI 0` to `#define APOLLO_MINI 1`. Leave it at `0` for the full panel.
5. Under **Tools › Board**, choose **Adafruit ItsyBitsy 32u4 5V 16MHz** (or **3V 8MHz**). Then pick the board's port.
6. Click **Upload**. If no port shows up, double-tap the board's reset button and upload while its red LED pulses.

When the panel is plugged in, the Master Alarm light stays on for 5 seconds to show it has power. To check the switches without the app, open `joy.cpl` (Windows: press Win+R) or a browser gamepad tester such as [gamepad-tester.com](https://gamepad-tester.com).

Each [release](https://github.com/NoMo0n/Apollo-Control-Panel/releases) also includes compiled `.hex` files for both board versions: `apollo_switch-…` for the full panel and `apollo_mini-…` for the mini panel.

## Install the app

Download the latest build from the [Releases page](https://github.com/NoMo0n/Apollo-Control-Panel/releases):

- **Windows:** `Apollo-LED-Windows.exe`. It's a single file, so there's nothing to install. Windows SmartScreen may warn you because the app is unsigned. Choose **More info › Run anyway**.
- **macOS:** `Apollo-LED-macOS.zip`. Unzip it and move **Apollo LED** to Applications. The app is unsigned, so the first time you open it, right-click it and choose **Open**. This build is for Apple silicon Macs; on an Intel Mac, [build it yourself](#building-from-source).

The latest development builds are also on the [Actions page](https://github.com/NoMo0n/Apollo-Control-Panel/actions/workflows/ci.yml). Open the latest successful run and look under **Artifacts**.

## Using the app

The app has four pages, chosen from the sidebar: **LED**, **Keys**, **Panel** and **Settings**. It follows your system's dark or light mode, or you can choose one under **Settings › Appearance**.

### LED page: what makes the light turn on

![The LED page](docs/images/led-page.png)

The LED is driven by **triggers**. Each trigger watches one thing and, while it's active, sets the LED to **On**, **Slow blink**, **Fast blink**, or one of your recorded **Patterns**. When several triggers are active, the most urgent one wins: Fast blink, then Pattern, then Slow blink, then On. The large light at the top mirrors the real LED and shows which trigger is in charge.

Click **Add trigger** to create one. Use **Edit**, the **Enabled** box, or **✕** to change, pause or delete it. When you click **Save trigger**, the panel previews it for 4 seconds, so you can see what it looks like.

![Editing a trigger](docs/images/trigger-editor.png)

| Watch | The trigger is active when… |
|---|---|
| **Notification** | The chosen apps (e.g. `Discord`, `Teams`; separate them with commas) have unread notifications. **Windows:** the notifications are in the notification centre; opening or dismissing them turns the trigger off. Make sure the app shows desktop notifications (in Discord: **Settings › Notifications**). **macOS:** the app's Dock icon has a red badge. This needs **System Settings › Privacy & Security › Accessibility** turned on for Apollo LED. Only the app name and time are read, never the message. |
| **Program** | A program is running, e.g. `DCS.exe` or `Safari`. |
| **Text file** | A file contains `on`, `true` or `1`. `blink` or `fast` choose that mode instead. |
| **Web URL** | A web page, or one field of a JSON response (e.g. `status.failed`), is truthy. |
| **Listener** | Another program or script calls `http://localhost:8765/<channel>/on`. See [below](#control-the-led-from-your-own-software). |

**Turn off after:** a trigger goes dark when either of these happens first:
- a panel button with **LED reset** is pressed, like acknowledging a real master alarm (set this up on the Keys page);
- this many seconds pass after its last event.

A new event, such as a new notification, starts the timer again. Leave it at **never** to stay lit for as long as the trigger is active.

**Panel reset also clears these notifications** (Notification triggers, Windows): pressing a button with **LED reset** also removes that trigger's notifications from the Windows notification centre, so one press acknowledges the alarm in both places. The messages stay unread in the app itself (Discord, Gmail…). This needs Apollo LED running.

**Manual override:** **Off**, **On**, **Slow blink** or **Fast blink** beat every trigger. Set it back to **Auto (triggers)** to let the triggers drive the light again.

**Blink speed:** sets how many flashes per second Slow blink and Fast blink use. The defaults are 1 and 4.

#### Light patterns

![Recording a light pattern](docs/images/pattern-recorder.png)

Click **Record pattern** in the **Light patterns** section. Press and hold the large light (or the Space bar) to turn it on, and let go to turn it off. Tap out any rhythm, up to 16 flashes, then click **Finish**. The pause before you click Finish becomes the gap before the pattern repeats. **Play on panel** loops it on the real LED while the window is open. Give the pattern a name and save it. You can then choose it as a trigger's **Pattern**. You can save as many patterns as you like.

### Keys page: what each switch types or opens

![The Keys page](docs/images/keys-page.png)

Many games only accept Xbox-style controllers and ignore joysticks like this one. The panel is also a USB keyboard, so any switch can type keys instead:

1. Flip a switch (or click its row) to select it.
2. Choose an **Action**:
   - **Tap on change:** taps one key combo when the switch turns ON, and another when it turns OFF. Best for toggle switches.
   - **Hold while ON:** holds the key down while the switch is ON. Best for push buttons.
3. Click **Capture** and press the key, including any Ctrl, Shift, Alt or Win/Cmd. You can also click the modifier chips and pick the key from the list.
4. Optionally, tick **Also turn the LED off until the next event (LED reset)**. Pressing that button then silences the alarm light until something new happens.
5. Click **Save to panel**.

Key bindings are stored **on the panel itself**. They keep working without the app, after unplugging, and on any computer. The panel still works as a joystick at the same time.

**Open a program with a switch:** in the **Also open** box, type (or **Browse…** for) a program, shortcut, file or link. For example:
- `C:\Games\game.exe`
- `https://discord.com/app`
- `steam://rungameid/…`
- a command such as `notepad.exe C:\notes.txt`
- on a Mac, an app name such as `Safari`

It opens every time the switch turns ON or the button is pressed. **Test** opens it right away. Unlike keys, this setting is saved in the app, so it needs Apollo LED running, either in its window or in the tray.

### Panel page: test your wiring

The [Panel page](#apollo-control-panel) is a live digital twin of the faceplate. Flip a switch on the real panel and it moves on screen. Master Alarm lights up along with the real LED. Hover over a control to see its button number and what it's bound to. The **Activity** log lists every change, which makes it easy to find a miswired switch.

### Using the mini panel

The app works with both panels. Under **Settings › Panel type**:
- **Auto-detect** (the default) uses whichever panel is plugged in. The firmware tells the app which kind it is.
- **Full panel** or **Mini panel** makes the app use only that panel, for example when both are plugged in.

With the mini plugged in, the Keys page lists its two controls, **Switch** and **Master Alarm**, and the Panel page shows the mini faceplate. Key bindings are stored on each panel. Names and **Also open** programs are saved separately for each panel, so setting up the mini doesn't change the full panel's settings.

### Running in the background

Closing the window doesn't quit the app: it keeps running in the **system tray** (Windows) or **menu bar** (macOS). The Saturn V icon has a status dot:
- grey: the LED is off
- amber: the LED is on
- a ring: the LED is blinking
- a red ✕: the panel is unplugged

Click the icon to open the window. To really exit, choose **Quit** from its menu, or press Cmd+Q on a Mac. The LED turns off when the app quits.

Under **Settings**, tick **Start with Windows** (or **Start at login** on a Mac) to have the app start hidden in the tray each time you log in.

The app keeps its settings and a log file in `%APPDATA%\ApolloLED` (Windows) or `~/Library/Application Support/ApolloLED` (macOS). If the light doesn't do what you expect, check `apollo_led.log` there: it records every LED change and the trigger that caused it.

## Control the LED from your own software

**HTTP (easiest):** add a trigger that watches **Listener** and give it a channel name, e.g. `alarm`. Then from any script, Stream Deck or app on the same computer:

```
http://localhost:8765/alarm/on      # trigger active
http://localhost:8765/alarm/off     # trigger inactive
http://localhost:8765/alarm/fast    # active, fast blink
http://localhost:8765/status        # every channel's state, as JSON
```

For example: `curl http://localhost:8765/alarm/on`. The listener only accepts connections from this computer.

**Command line / Python:** if the Apollo LED app is running, its triggers will replace your setting the next time they change, so quit it first or use a Listener trigger instead.

```
cd app
pip install hidapi
python src/led.py on        # off | on | blink | fast | 0-255
```

From your own Python code: `from led import set_led; set_led("blink")`.

**Any language with a HID library:** send a 1-byte output report (no report ID) to the device with Adafruit's vendor ID `0x239A`, usage page `0x01`, usage `0x04`. The values are: 0 = off, 1 = on, 2 = slow blink, 3 = fast blink. [`app/src/led.py`](app/src/led.py) documents the rest of the protocol (blink speeds, patterns and key bindings).

## Building from source

You need Python 3.10 or newer ([python.org](https://www.python.org/downloads/)).

**Run from source:**

```
cd app
python -m venv .venv
.venv\Scripts\activate              # macOS: source .venv/bin/activate
pip install -r requirements.txt
python src/apollo_led_app.py
```

**Run the tests:**

```
pip install -r requirements-dev.txt
pytest
```

**Build the app:**

- **Windows:** run `app\build_windows.bat`. The result is `app\dist\Apollo LED.exe`.
- **macOS:** run `bash app/build_mac.sh`. The result is `app/dist/Apollo LED.app`. This must be run on a Mac, and builds for that Mac's processor type.

Both scripts create their own `.venv` and install everything they need.

**Continuous integration:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request. It:
- runs the tests on Windows and macOS;
- compiles the full and mini firmware for both ItsyBitsy versions;
- builds the Windows `.exe` and the macOS `.app`.

The results are attached to each run as artifacts. To publish a release, push a version tag:

```
git tag v2.1.0
git push origin v2.1.0
```

The workflow then creates a GitHub Release with the Windows app, the Mac app and the firmware `.hex` files attached.

**Screenshots:** `python app/scripts/screenshots.py` regenerates the images in `docs/images/`. It uses sample settings, so your own settings are left alone.

## Project layout

```
firmware/apollo_switch/   Arduino sketch for the ItsyBitsy 32u4 (full panel, or the mini with APOLLO_MINI)
app/
  src/                    Apollo LED app (PySide6)
    apollo_led_app.py     entry point: window, tray, pages
    core.py               settings, triggers and the background LED engine
    led.py                USB HID protocol (also a command-line tool)
    notify.py             reads Windows notifications / macOS Dock badges
    launcher.py           opens programs when switches turn ON
    panels.py             the full and mini panel layouts
    *_page.py, widgets.py, theme.py, logo.py   the user interface
  tests/                  pytest suite (runs in CI)
  scripts/                icon export and README screenshots
  build_windows.bat, build_mac.sh
docs/images/              README screenshots
.github/workflows/ci.yml  tests, builds and releases
```

## Credits and license

- **Faceplate:** the 3D-printed panel is the [Apollo Command Module Master Alarm Panel Section](https://makerworld.com/en/models/3021734-apollo-command-module-master-alarm-panel-section#profileId-3394991) model by its creator on MakerWorld. The model isn't included in this repository; download it from MakerWorld, where its own license applies.
- **Microcontroller:** [Adafruit ItsyBitsy 32u4](https://www.adafruit.com/product/3677).
- **Code:** the firmware and app in this repository are released under the [MIT License](LICENSE).
