# Apollo Switch Panel

An Adafruit ItsyBitsy 32u4 that shows up as a USB joystick on Windows and macOS (no drivers needed). The computer can control the panel's LED.

## Wiring (defaults; change `INPUT_PINS` / `LED_PIN` at the top of the sketch)

Every switch connects its pin to **GND** when it is ON. The sketch uses the chip's internal pull-up resistors.

| Button | Pin | Hardware |
|---|---|---|
| 1 | 7 | 2-position switch #1 |
| 2 | 9 | 2-position switch #2 |
| 3 | 10 | 2-position switch #3 |
| 4 / 5 | A0 / A1 | 3-position switch #1, up / down |
| 6 / 7 | A2 / A3 | 3-position switch #2, up / down |
| 8 / 9 | A4 / A5 | 3-position switch #3, up / down |
| 10 | 11 | Push button |
| LED | 12 | Pin → 220–1kΩ resistor → LED → GND |

Wire a 3-position switch with its **common (middle) terminal to GND** and its two outer terminals to its two pins. In the centre (OFF) position, neither of its buttons is pressed.

## Upload

1. Arduino IDE → **File › Preferences › Additional boards manager URLs**: add
   `https://adafruit.github.io/arduino-board-index/package_adafruit_index.json`
2. **Tools › Board › Boards Manager**: install **Adafruit AVR Boards**.
3. Select **Adafruit ItsyBitsy 32u4 5V 16MHz** (or 3V 8MHz) and the board's port.
4. Open `apollo_switch/apollo_switch.ino` and click Upload.
   If no port shows up, double-tap the reset button and upload while the red LED pulses.

## Testing

- **Windows:** Win+R → `joy.cpl` → select the ItsyBitsy → Properties.
- **macOS / either:** open a browser gamepad tester, such as gamepad-tester.com, and flip switches.

## Controlling the LED

When the panel is plugged in, the LED stays solid for 5 seconds to show it has power (change `POWER_ON_MS` in the sketch). After that, the computer controls it.

### Apollo LED app (Windows / macOS)

The app has four pages, chosen from the sidebar:
- **LED:** the triggers that drive the LED, blink speeds, recorded light patterns, and a live copy of the LED.
- **Keys:** sets what each switch types.
- **Panel:** a live "digital twin" of the faceplate for testing switches and the button.
- **Settings:** theme, start at login, and app info.

It follows your system's dark or light mode, or you can force either under **Settings › Appearance**.

On the **LED** page, click **Add trigger** for each event the LED should show. A trigger watches one source and, while it's active, sets the LED to **On**, **Slow blink**, **Fast blink** or one of your recorded **Patterns**. When several triggers are active, the most urgent wins: Fast blink, then Pattern, then Slow blink, then On. Each trigger can be edited, disabled or deleted. Settings are saved and restored automatically.

| Source | Active when… |
|---|---|
| App notification | The chosen apps (e.g. `Discord`, `Teams`; separate with commas) have notifications waiting. **Windows:** notifications in the notification centre; opening or dismissing them turns it off. Turn on desktop notifications in the app (Discord: **Settings › Notifications**). **macOS:** the red badge on the app's Dock icon (needs **System Settings › Privacy & Security › Accessibility** for Apollo LED). Only the app name and time are read, never the message text. |
| Program running | A chosen program (e.g. `notepad.exe`, `Safari`) is open |
| Text file | The file's text is `on` / `true` / `1` (`blink` / `fast` pick that mode instead) |
| Web URL | The page (or one JSON field, e.g. `status.armed`) is truthy |
| Local listener | Another app calls `http://localhost:8765/<channel>/on` (localhost only). Each listener trigger has its own channel, e.g. `/alarm/on`, `/alarm/off`. `GET /status` lists all channels. |

**Turn off after** (each trigger, in seconds): the trigger goes dark when a panel button with LED reset is pressed **or** this many seconds after its last event, whichever comes first. A new event (a new notification, a file save, a listener call…) starts the timer again. Leave it at **never** to stay lit while the source is active.

**Blink speed:** set how many flashes per second Slow blink and Fast blink use (defaults 1 and 4).

**Light patterns:** click **Record pattern**, then press and hold the big light (or the Space bar) to turn it on and release to turn it off, tapping out any rhythm (up to 16 flashes). Click **Finish**; the pause before Finish becomes the gap before the pattern repeats. **Play on panel** loops it on the real LED while the window is open. Save as many named patterns as you like, then pick one as a trigger's LED mode (**Pattern**). Patterns live in the app's settings; the app sends the right one to the panel when its trigger takes over.

**Manual override** (Off / On / Slow blink / Fast blink) beats every trigger; set it back to **Auto** to let the triggers drive the LED again.

**Running in the background:** closing the window only hides it. The app keeps running from the **system tray** on Windows, or the **menu bar** on macOS. The Saturn V icon has a status dot: grey = off, amber = on, a ring = blinking, and a red ✕ = panel unplugged. Click the icon, or open the app again, to show the window. Choose **Quit** from the icon's menu (or press Cmd+Q on a Mac) to really exit; the LED turns off when the app quits. Under **Settings**, tick **Start with Windows** / **Start at login** to have it start hidden whenever you log in.

**Build it**
- Windows: run `tools\build_windows.bat` → `tools\dist\Apollo LED.exe`
- Mac: run `bash tools/build_mac.sh` **on a Mac** → `tools/dist/Apollo LED.app`
  (unsigned, so the first time, right-click it and choose **Open**)

### Keys page: make switches type keys

Many games only accept Xbox-style controllers and ignore generic joysticks like this panel. Since the panel is also a USB keyboard, any switch can type keys instead:

1. Open the **Keys** page and flip a switch; its row is selected and highlighted.
2. Choose an action:
   - **Tap on change:** taps one key combo when the switch turns on and another when it turns off. Best for toggle switches.
   - **Hold while ON:** holds the key down while the switch is on. Best for push buttons.
3. Click **Capture** and press the key, including any Ctrl, Shift, Alt or Cmd. You can also click the modifier chips and pick the key from the list.
4. Optionally tick **Also turn the LED off until the next event (LED reset)**. It works like a master caution reset: pressing the button (or switching it ON) darkens the LED right away, and the LED comes back on the next event. A new event is a save of the watched file (even with the same text), a listener request, the program starting or stopping, the web value changing, or clicking Apply.
5. Click **Save to panel**.

**Open a program with a switch:** in a switch's **Also open** box, type or **Browse…** for a program, shortcut, file or link, e.g. `C:\Games\game.exe`, a Start-menu shortcut, `https://discord.com/app`, `steam://rungameid/…`, or a command such as `notepad.exe C:\notes.txt`. On a Mac, an app name such as `Safari` also works. It opens each time that switch turns **ON** (or the button is pressed). **Test** opens it right away. This is saved instantly and works alongside the switch's keys, but unlike keys it needs Apollo LED running (in the window or the tray).

The bindings are stored on the panel itself, so they keep working with the app closed, after unplugging, and on any computer. The panel still works as a joystick at the same time.

### Command line

```
pip install hidapi
python tools/led.py on      # off | on | blink | fast | 0-255
```

From your own Python code: `from led import set_led; set_led("blink")`.
Any other language with a HID library works too. Send a 1-byte output report (no report ID) to VID `0x239A`, usage page 0x01, usage 0x04. Values: 0 = off, 1 = on, 2 = slow blink, 3 = fast blink.
