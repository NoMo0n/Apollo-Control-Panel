// =============================================================================
//  Apollo Switch Panel - Adafruit ItsyBitsy 32u4 USB game controller + keyboard
// =============================================================================
//
//  Builds for the full panel or the mini panel: set APOLLO_MINI below.
//
//  Shows up on Windows and macOS (no drivers) as:
//    * a USB joystick   - button 1 = first entry in INPUT_PINS, ...
//    * a USB keyboard   - each button can press keys (configured from the
//                         Apollo LED app, stored in EEPROM on the board)
//    * a serial port    - so normal uploads keep working
//
//  LED: the computer sets it with a 1-byte HID output report:
//         0 = off, 1 = on, 2 = slow blink, 3 = fast blink,
//         4 = custom pattern (uploaded with feature command 0x05; see app/src/led.py)
//       Blink speeds can be changed with feature command 0x04.
//
//  Key actions per button:
//    None - joystick only
//    Hold - hold the "ON" key combo while the switch is on
//    Tap  - tap the "ON" combo when switched on, the "OFF" combo when switched off
//  Plus, independently: "LED reset" - switching the button ON turns the LED off
//  until the computer sends the next LED update (a new event).
//
//  Wiring assumed: every switch / button connects its pin to GND when ON.
//  The internal pull-ups are used, so no external resistors are needed.
//  LED: pin -> LED anode (+), LED cathode (-) -> GND.
// =============================================================================

#include <PluggableUSB.h>
#include <HID.h>
#include <EEPROM.h>

// ----------------------------------------------------------------------------
//  CONFIGURATION - change these to match your wiring
// ----------------------------------------------------------------------------

// Which panel is this firmware for?
//   0 = full panel: 3 ON-OFF switches, 3 ON-OFF-ON switches, Master Alarm
//   1 = mini panel: 1 ON-OFF switch and Master Alarm
// The Apollo LED app tells them apart by their button count (10 or 2).
#ifndef APOLLO_MINI
#define APOLLO_MINI 0
#endif

// One entry per joystick button, in button order.
// An ON-OFF-ON (3-position) switch uses two pins: one per ON position.
// When it sits in the centre (off) position, neither of its buttons is pressed.
#if APOLLO_MINI
#define NUM_BUTTONS 2
const uint8_t INPUT_PINS[NUM_BUTTONS] = {
  7,        // Button 1 : ON-OFF switch
  11,       // Button 2 : Master Alarm push button
};
#else
#define NUM_BUTTONS 10
const uint8_t INPUT_PINS[NUM_BUTTONS] = {
  7,        // Button 1  : 2-position switch #1
  9,        // Button 2  : 2-position switch #2
  10,       // Button 3  : 2-position switch #3
  A0, A1,   // Buttons 4-5  : 3-position switch #1 (up, down)
  A2, A3,   // Buttons 6-7  : 3-position switch #2 (up, down)
  A4, A5,   // Buttons 8-9  : 3-position switch #3 (up, down)
  11,       // Button 10 : push button
};
#endif

const uint8_t LED_PIN = 12;          // external LED (13 = on-board red LED)
const bool    LED_ACTIVE_HIGH = true;
const uint8_t DEBOUNCE_MS = 10;
const unsigned long POWER_ON_MS = 5000;  // LED stays solid this long after plugging in
const uint8_t TAP_MS = 40;           // how long a tapped key is held down
const uint8_t TAP_GAP_MS = 20;       // pause between queued taps

// ----------------------------------------------------------------------------

static_assert(NUM_BUTTONS >= 1 && NUM_BUTTONS <= 16, "1..16 buttons supported");

// Joystick interface report descriptor:
//   input   2 bytes - button bits
//   output  1 byte  - LED mode
//   feature 8 bytes - key-mapping configuration (protocol below)
static const uint8_t reportDescriptor[] PROGMEM = {
  0x05, 0x01,                    // Usage Page (Generic Desktop)
  0x09, 0x04,                    // Usage (Joystick)
  0xA1, 0x01,                    // Collection (Application)

  0x05, 0x09,                    //   Usage Page (Button)
  0x19, 0x01,                    //   Usage Minimum (Button 1)
  0x29, NUM_BUTTONS,             //   Usage Maximum (Button N)
  0x15, 0x00,                    //   Logical Minimum (0)
  0x25, 0x01,                    //   Logical Maximum (1)
  0x75, 0x01,                    //   Report Size (1)
  0x95, NUM_BUTTONS,             //   Report Count (N)
  0x81, 0x02,                    //   Input (Data, Var, Abs)
#if NUM_BUTTONS < 16
  0x75, 0x01,                    //   Report Size (1)
  0x95, (16 - NUM_BUTTONS),      //   Report Count (padding)
  0x81, 0x03,                    //   Input (Const) - pad to 16 bits
#endif

  0x06, 0x00, 0xFF,              //   Usage Page (Vendor Defined 0xFF00)
  0x09, 0x01,                    //   Usage (0x01) - LED mode
  0x15, 0x00,                    //   Logical Minimum (0)
  0x26, 0xFF, 0x00,              //   Logical Maximum (255)
  0x75, 0x08,                    //   Report Size (8)
  0x95, 0x01,                    //   Report Count (1)
  0x91, 0x02,                    //   Output (Data, Var, Abs)

  0x09, 0x02,                    //   Usage (0x02) - configuration
  0x95, 0x08,                    //   Report Count (8)
  0xB1, 0x02,                    //   Feature (Data, Var, Abs)

  0xC0                           // End Collection
};
#define FEATURE_LEN 8

// Keyboard: added to the Arduino core's HID interface with report ID 2.
#define KB_REPORT_ID 2
static const uint8_t keyboardDescriptor[] PROGMEM = {
  0x05, 0x01, 0x09, 0x06,        // Usage Page (Generic Desktop), Usage (Keyboard)
  0xA1, 0x01,                    // Collection (Application)
  0x85, KB_REPORT_ID,            //   Report ID
  0x05, 0x07,                    //   Usage Page (Keyboard)
  0x19, 0xE0, 0x29, 0xE7,        //   Usage Min/Max (Left Ctrl .. Right GUI)
  0x15, 0x00, 0x25, 0x01,        //   Logical 0..1
  0x75, 0x01, 0x95, 0x08,        //   8 x 1 bit
  0x81, 0x02,                    //   Input (Data, Var, Abs) - modifiers
  0x75, 0x08, 0x95, 0x01,        //   1 x 8 bits
  0x81, 0x03,                    //   Input (Const) - reserved
  0x15, 0x00, 0x25, 0x73,        //   Logical 0..0x73 (F24)
  0x19, 0x00, 0x29, 0x73,        //   Usage Min/Max
  0x75, 0x08, 0x95, 0x06,        //   6 x 8 bits
  0x81, 0x00,                    //   Input (Data, Array) - key codes
  0xC0                           // End Collection
};
static HIDSubDescriptor keyboardNode(keyboardDescriptor, sizeof(keyboardDescriptor));
struct KeyboardInit { KeyboardInit() { HID().AppendDescriptor(&keyboardNode); } } keyboardInit;

// HID class request values (HID 1.11 spec, section 7.2)
#define REQ_GET_REPORT   0x01
#define REQ_GET_IDLE     0x02
#define REQ_GET_PROTOCOL 0x03
#define REQ_SET_REPORT   0x09
#define REQ_SET_IDLE     0x0A
#define REQ_SET_PROTOCOL 0x0B
#define REPORT_TYPE_INPUT   1
#define REPORT_TYPE_OUTPUT  2
#define REPORT_TYPE_FEATURE 3

// ----------------------------------------------------------------------------
//  Key mapping (stored in EEPROM)
// ----------------------------------------------------------------------------
enum : uint8_t { MODE_NONE = 0, MODE_HOLD = 1, MODE_TAP = 2 };
#define MODE_MASK     0x03
#define FLAG_ACK_LED  0x80   // switching ON turns the LED off until the next LED update

struct KeyCombo { uint8_t mods; uint8_t key; };   // HID modifier bits + usage ID
struct ButtonKeys { uint8_t mode; KeyCombo on; KeyCombo off; };

ButtonKeys keymap[NUM_BUTTONS];
inline uint8_t keyMode(uint8_t i) { return keymap[i].mode & MODE_MASK; }
inline bool validMode(uint8_t m) {
  return (m & ~(MODE_MASK | FLAG_ACK_LED)) == 0 && (m & MODE_MASK) <= MODE_TAP;
}
volatile bool saveRequested = false;
volatile uint8_t selectedButton = 0;

// LED timing, set by the app (not saved: the app sends it whenever it connects).
const uint8_t MAX_PATTERN = 32;
volatile uint16_t blinkHalfMs[2] = { 500, 125 };   // slow / fast blink: ms on (= ms off)
volatile uint16_t pattern[MAX_PATTERN];            // mode 4: ms on, ms off, ms on, ... (loops)
volatile uint8_t patternLen = 0;
volatile bool patternChanged = false;

#define EEPROM_MAGIC 0xA7
#define EEPROM_BASE  2   // [0] magic, [1] NUM_BUTTONS, then 5 bytes per button

void loadKeymap() {
  bool valid = EEPROM.read(0) == EEPROM_MAGIC && EEPROM.read(1) == NUM_BUTTONS;
  for (uint8_t i = 0; i < NUM_BUTTONS; i++) {
    if (valid) {
      EEPROM.get(EEPROM_BASE + i * sizeof(ButtonKeys), keymap[i]);
      if (!validMode(keymap[i].mode)) keymap[i].mode = MODE_NONE;
    } else {
      keymap[i] = { MODE_NONE, {0, 0}, {0, 0} };
    }
  }
}

void saveKeymap() {
  for (uint8_t i = 0; i < NUM_BUTTONS; i++) {
    EEPROM.put(EEPROM_BASE + i * sizeof(ButtonKeys), keymap[i]);  // put() skips unchanged bytes
  }
  EEPROM.update(1, NUM_BUTTONS);
  EEPROM.update(0, EEPROM_MAGIC);
}

// Configuration protocol (8-byte feature report, no report ID):
//   SET [0x01, idx, mode, onMods, onKey, offMods, offKey, 0]  set button idx (and select it)
//   SET [0x02, idx, ...]                                      select button idx for GET
//   SET [0x03, ...]                                           save all to EEPROM
//   SET [0x04, slowLo, slowHi, fastLo, fastHi, ...]          blink half-periods in ms
//   SET [0x05, start, count, aLo, aHi, bLo, bHi, ...]         pattern steps start, start+1
//                                                             (ms; count = total steps)
//   GET -> [0xA1, idx, mode, onMods, onKey, offMods, offKey, NUM_BUTTONS]
void handleConfigCommand(const uint8_t* d) {
  switch (d[0]) {
    case 0x04: {
      const uint16_t slow = d[1] | (d[2] << 8), fast = d[3] | (d[4] << 8);
      if (slow >= 20) blinkHalfMs[0] = slow;
      if (fast >= 20) blinkHalfMs[1] = fast;
      break;
    }
    case 0x05: {
      const uint8_t start = d[1], count = d[2] > MAX_PATTERN ? MAX_PATTERN : d[2];
      for (uint8_t k = 0; k < 2; k++) {
        if (start + k < count) {
          const uint16_t ms = d[3 + 2 * k] | (d[4 + 2 * k] << 8);
          pattern[start + k] = ms < 10 ? 10 : ms;
        }
      }
      patternLen = count;
      patternChanged = true;
      break;
    }
    case 0x01:
      if (d[1] < NUM_BUTTONS && validMode(d[2])) {
        keymap[d[1]] = { d[2], { d[3], d[4] }, { d[5], d[6] } };
        selectedButton = d[1];
      }
      break;
    case 0x02:
      if (d[1] < NUM_BUTTONS) selectedButton = d[1];
      break;
    case 0x03:
      saveRequested = true;   // EEPROM writes are slow: done in loop(), not here
      break;
  }
}

void fillConfigReply(uint8_t* d) {
  const uint8_t i = selectedButton;
  d[0] = 0xA1; d[1] = i; d[2] = keymap[i].mode;
  d[3] = keymap[i].on.mods;  d[4] = keymap[i].on.key;
  d[5] = keymap[i].off.mods; d[6] = keymap[i].off.key;
  d[7] = NUM_BUTTONS;
}

// ----------------------------------------------------------------------------
//  USB HID joystick interface (PluggableUSB module, beside the serial port)
// ----------------------------------------------------------------------------
class PanelHID : public PluggableUSBModule {
public:
  PanelHID() : PluggableUSBModule(1, 1, epType) {
    epType[0] = EP_TYPE_INTERRUPT_IN;
    PluggableUSB().plug(this);
  }

  // Send the 2-byte button state. Returns false if USB is not ready.
  bool sendButtons(uint16_t buttons) {
    current = buttons;
    uint8_t buf[2] = { (uint8_t)(buttons & 0xFF), (uint8_t)(buttons >> 8) };
    return USB_Send(pluggedEndpoint | TRANSFER_RELEASE, buf, sizeof(buf)) >= 0;
  }

  volatile uint8_t ledMode = 0;     // written from the USB interrupt
  volatile bool ledAck = false;     // true = a button dismissed the LED

protected:
  uint8_t epType[1];
  uint16_t current = 0;
  uint8_t protocol = 1;  // report protocol
  uint8_t idle = 0;

  int getInterface(uint8_t* interfaceCount) override {
    *interfaceCount += 1;
    HIDDescriptor desc = {
      D_INTERFACE(pluggedInterface, 1, USB_DEVICE_CLASS_HUMAN_INTERFACE,
                  HID_SUBCLASS_NONE, HID_PROTOCOL_NONE),
      D_HIDREPORT(sizeof(reportDescriptor)),
      D_ENDPOINT(USB_ENDPOINT_IN(pluggedEndpoint), USB_ENDPOINT_TYPE_INTERRUPT,
                 USB_EP_SIZE, 0x01)
    };
    return USB_SendControl(0, &desc, sizeof(desc));
  }

  int getDescriptor(USBSetup& setup) override {
    if (setup.bmRequestType != REQUEST_DEVICETOHOST_STANDARD_INTERFACE) return 0;
    if (setup.wValueH != HID_REPORT_DESCRIPTOR_TYPE) return 0;
    if (setup.wIndex != pluggedInterface) return 0;
    return USB_SendControl(TRANSFER_PGM, reportDescriptor, sizeof(reportDescriptor));
  }

  bool setup(USBSetup& setup) override {
    if (setup.wIndex != pluggedInterface) return false;
    const uint8_t request = setup.bRequest;
    const uint8_t type = setup.bmRequestType;

    if (type == REQUEST_DEVICETOHOST_CLASS_INTERFACE) {
      if (request == REQ_GET_REPORT && setup.wValueH == REPORT_TYPE_INPUT) {
        uint8_t buf[2] = { (uint8_t)(current & 0xFF), (uint8_t)(current >> 8) };
#if NUM_BUTTONS < 16
        // Bit 15 sits in the padding (ignored by the OS): 1 = a button has
        // reset the LED and it stays dark until the next LED update.
        if (ledAck) buf[1] |= 0x80;
#endif
        USB_SendControl(0, buf, sizeof(buf));
        return true;
      }
      if (request == REQ_GET_REPORT && setup.wValueH == REPORT_TYPE_OUTPUT) {
        uint8_t m = ledMode;
        USB_SendControl(0, &m, 1);
        return true;
      }
      if (request == REQ_GET_REPORT && setup.wValueH == REPORT_TYPE_FEATURE) {
        uint8_t buf[FEATURE_LEN];
        fillConfigReply(buf);
        USB_SendControl(0, buf, setup.wLength < FEATURE_LEN ? setup.wLength : FEATURE_LEN);
        return true;
      }
      if (request == REQ_GET_PROTOCOL) { USB_SendControl(0, &protocol, 1); return true; }
      if (request == REQ_GET_IDLE)     { USB_SendControl(0, &idle, 1);     return true; }
    }

    if (type == REQUEST_HOSTTODEVICE_CLASS_INTERFACE) {
      if (request == REQ_SET_PROTOCOL) { protocol = setup.wValueL; return true; }
      if (request == REQ_SET_IDLE)     { idle = setup.wValueH;     return true; }
      if (request == REQ_SET_REPORT) {
        // Windows and macOS send output/feature reports here because the
        // interface has no interrupt OUT endpoint. No report IDs are used.
        uint8_t data[FEATURE_LEN] = { 0 };
        uint16_t len = setup.wLength;
        if (len > sizeof(data)) len = sizeof(data);
        if (len > 0) {
          USB_RecvControl(data, len);
          if (setup.wValueH == REPORT_TYPE_OUTPUT) {
            ledMode = data[0];
            ledAck = false;          // any LED update from the computer = new event
          }
          if (setup.wValueH == REPORT_TYPE_FEATURE) handleConfigCommand(data);
        }
        return true;
      }
    }
    return false;
  }
};

PanelHID panel;

// ----------------------------------------------------------------------------
//  Keyboard output
// ----------------------------------------------------------------------------
KeyCombo tapQueue[16];
uint8_t tapHead = 0, tapTail = 0;
enum : uint8_t { TAP_IDLE, TAP_DOWN, TAP_GAP } tapPhase = TAP_IDLE;
KeyCombo activeTap;
unsigned long tapPhaseStart = 0;
uint8_t lastKbReport[8] = { 0 };
bool kbDirty = false;               // last send failed - retry

void queueTap(const KeyCombo& c) {
  if (!c.key && !c.mods) return;
  const uint8_t next = (tapTail + 1) % 16;
  if (next != tapHead) { tapQueue[tapTail] = c; tapTail = next; }
}

void addKey(uint8_t* r, uint8_t& n, const KeyCombo& c) {
  r[0] |= c.mods;
  if (!c.key || n >= 6) return;
  for (uint8_t i = 0; i < n; i++) if (r[2 + i] == c.key) return;
  r[2 + n++] = c.key;
}

void updateKeyboard(uint16_t buttons, unsigned long now) {
  // Advance the tap state machine.
  if (tapPhase == TAP_IDLE && tapHead != tapTail) {
    activeTap = tapQueue[tapHead];
    tapHead = (tapHead + 1) % 16;
    tapPhase = TAP_DOWN;
    tapPhaseStart = now;
  } else if (tapPhase == TAP_DOWN && now - tapPhaseStart >= TAP_MS) {
    tapPhase = TAP_GAP;
    tapPhaseStart = now;
  } else if (tapPhase == TAP_GAP && now - tapPhaseStart >= TAP_GAP_MS) {
    tapPhase = TAP_IDLE;
  }

  // Build the report: held keys + the current tap.
  uint8_t r[8] = { 0 };
  uint8_t n = 0;
  for (uint8_t i = 0; i < NUM_BUTTONS; i++) {
    if (keyMode(i) == MODE_HOLD && (buttons & (1u << i))) addKey(r, n, keymap[i].on);
  }
  if (tapPhase == TAP_DOWN) addKey(r, n, activeTap);

  if (kbDirty || memcmp(r, lastKbReport, sizeof(r)) != 0) {
    kbDirty = HID().SendReport(KB_REPORT_ID, r, sizeof(r)) < 0;
    memcpy(lastKbReport, r, sizeof(r));
  }
}

// ----------------------------------------------------------------------------
//  Main program
// ----------------------------------------------------------------------------
uint16_t stableState = 0;            // debounced button bits
uint16_t lastRaw = 0;
unsigned long lastChangeMs = 0;
bool needSend = true;                // send once at start-up

uint16_t readRaw() {
  uint16_t bits = 0;
  for (uint8_t i = 0; i < NUM_BUTTONS; i++) {
    if (digitalRead(INPUT_PINS[i]) == LOW) bits |= (1u << i);  // LOW = closed
  }
  return bits;
}

void writeLed(bool on) {
  digitalWrite(LED_PIN, (on == LED_ACTIVE_HIGH) ? HIGH : LOW);
}

// Mode 4: loop the uploaded pattern from the moment it was (re)started.
bool patternLit(unsigned long now) {
  static unsigned long startMs = 0;
  static uint8_t lastMode = 0;
  if (panel.ledMode != lastMode || patternChanged) {
    lastMode = panel.ledMode;
    patternChanged = false;
    startMs = now;
  }
  const uint8_t n = patternLen;
  if (n == 0) return false;
  uint32_t total = 0;
  for (uint8_t i = 0; i < n; i++) total += pattern[i];
  uint32_t t = (now - startMs) % total;
  for (uint8_t i = 0; i < n; i++) {
    if (t < pattern[i]) return (i % 2) == 0;   // even steps = on
    t -= pattern[i];
  }
  return false;
}

void updateLed(unsigned long now) {
  const bool lit4 = patternLit(now);          // keeps the pattern clock running
  if (now < POWER_ON_MS) { writeLed(true); return; }   // "powered up" light, beats everything
  if (panel.ledAck) { writeLed(false); return; }
  switch (panel.ledMode) {
    case 0:  writeLed(false); break;
    case 1:  writeLed(true); break;
    case 2:  writeLed((now / blinkHalfMs[0]) % 2); break;   // slow blink (default 1 Hz)
    case 3:  writeLed((now / blinkHalfMs[1]) % 2); break;   // fast blink (default 4 Hz)
    case 4:  writeLed(lit4); break;                          // recorded pattern
    default: writeLed(true); break;                          // any other value = on
  }
}

void setup() {
  for (uint8_t i = 0; i < NUM_BUTTONS; i++) pinMode(INPUT_PINS[i], INPUT_PULLUP);
  pinMode(LED_PIN, OUTPUT);
  writeLed(false);
  loadKeymap();
  lastRaw = stableState = readRaw();
}

void loop() {
  const unsigned long now = millis();

  // Debounce: accept a new state once it has been steady for DEBOUNCE_MS.
  const uint16_t raw = readRaw();
  if (raw != lastRaw) {
    lastRaw = raw;
    lastChangeMs = now;
  } else if (raw != stableState && (now - lastChangeMs) >= DEBOUNCE_MS) {
    const uint16_t changed = raw ^ stableState;
    for (uint8_t i = 0; i < NUM_BUTTONS; i++) {
      if (!(changed & (1u << i))) continue;
      const bool nowOn = raw & (1u << i);
      if (keyMode(i) == MODE_TAP) queueTap(nowOn ? keymap[i].on : keymap[i].off);
      if (nowOn && (keymap[i].mode & FLAG_ACK_LED)) panel.ledAck = true;
    }
    stableState = raw;
    needSend = true;
  }

  // Joystick: report changes, retrying if USB was not ready.
  if (needSend && panel.sendButtons(stableState)) needSend = false;

  updateKeyboard(stableState, now);
  updateLed(now);

  if (saveRequested) {
    saveRequested = false;
    saveKeymap();
  }
}
