// DIY Stream Deck — прошивка v0 (макет).
//
// Плата: Raspberry Pi Pico, ядро arduino-pico, USB Stack: Adafruit TinyUSB.
// 8 кнопок: GPx -> кнопка -> GND, внутренняя подтяжка (INPUT_PULLUP).
// Раскладка 2x4: кнопки 1–4 сверху, 5–8 снизу. Пины по умолчанию GP2–GP9 по порядку;
// назначение GP кнопкам меняется командой G (и хранится в EEPROM после S).
//
// Протокол по serial (115200, строки):
//   плата -> ПК: "D<n>" — кнопка n нажата, "U<n>" — отпущена (n = 1..8);
//     шлются всегда, в любом режиме кнопки.
//   ПК -> плата (строка, конец \n, \r игнорируется, до 31 байта):
//     "K<n> <mods hex> <key hex>" — кнопка n = клавиша (HID usage) + модификаторы, напр. "K3 03 10"
//     "C<n> <usage hex>"          — кнопка n = медиа (Consumer Control), напр. "C1 00E9"
//     "E<n>"                      — кнопка n только шлёт D/U (по умолчанию)
//     "G <p1> .. <p8>"            — GP кнопок 1..8 (десятичные, GP0–22 и 26–28, все разные), напр. "G 5 4 3 2 8 7 6 9"
//     "L1" / "L0"                — индикатор нажатия (светодиод на плате) вкл / выкл; по умолчанию вкл
//     "S"                         — записать раскладку, пины и индикатор в EEPROM (если изменились)
//     "P1"                        — пауза HID на 5 с (аренда, повторный P1 продлевает); D/U шлются как обычно
//     "P0"                        — снять паузу сразу (пауза только в RAM; снимается и при закрытии порта)
//     "?"                         — вывести "V1", по строке на слот ("K1 03 10", "E2", ...),
//                                   "G 2 3 4 5 6 7 8 9" (пины), "L1"/"L0" (индикатор), "P0"/"P1" (пауза), "OK"
//   На K/C/E/G/L/S ответ "OK", на ошибку "ERR". Изменение K/C/E действует сразу (в RAM).
//   Модификаторы: 01 Ctrl, 02 Shift, 04 Alt, 08 Win (левые).
//
// Встроенный светодиод (GP25) горит, пока зажата хотя бы одна кнопка (если индикатор включён командой L1) —
// удобно проверять проводку без монитора порта.

#include <Adafruit_TinyUSB.h>
#include <EEPROM.h>

enum { RID_KEYBOARD = 1, RID_CONSUMER = 2 };
const uint8_t HID_DESC[] = {
  TUD_HID_REPORT_DESC_KEYBOARD(HID_REPORT_ID(RID_KEYBOARD)),
  TUD_HID_REPORT_DESC_CONSUMER(HID_REPORT_ID(RID_CONSUMER))
};
Adafruit_USBD_HID usb_hid;

const uint8_t BUTTON_COUNT = 8;
const uint8_t DEFAULT_PINS[BUTTON_COUNT] = {2, 3, 4, 5, 6, 7, 8, 9};
uint8_t buttonPins[BUTTON_COUNT] = {2, 3, 4, 5, 6, 7, 8, 9};  // меняется командой G

// Сколько миллисекунд сигнал должен быть стабильным, чтобы считать его настоящим.
const uint32_t DEBOUNCE_MS = 20;

struct Button {
  bool rawPressed;      // последнее прочитанное «сырое» состояние
  bool stablePressed;   // подтверждённое состояние (после антидребезга)
  uint32_t changedAt;   // когда сырое состояние последний раз менялось
  bool hidMuted;        // нажата во время паузы HID: HID только со следующего нажатия
};

Button buttons[BUTTON_COUNT];
bool ledIndicator = true;  // светодиод горит при нажатии; команда L1/L0

// Режимы слотов.
enum : uint8_t { M_EVENT = 0, M_KEY = 1, M_CONSUMER = 2 };
struct Slot {
  uint8_t mode;
  uint8_t mods;   // M_KEY
  uint16_t code;  // M_KEY: usage клавиши; M_CONSUMER: usage
};
Slot slots[BUTTON_COUNT];

// EEPROM: [0]=магия, [1]=версия, затем 8 слотов по 4 байта (тип, mods, code lo, code hi) = байты 2..33, затем 8 пинов = байты 34..41, затем байт индикатора (0 = выкл, иначе вкл) = 42.
const uint8_t EE_PINS = 2 + BUTTON_COUNT * 4;
const uint8_t EE_LED = EE_PINS + BUTTON_COUNT;
const uint8_t EE_MAGIC = 0xD5;
const uint8_t EE_VERSION = 1;
const size_t EE_SIZE = 256;

// Пауза HID (аренда от программы, только RAM).
const uint32_t PAUSE_MS = 5000;
bool hidPaused = false;
uint32_t pauseStart = 0;

void setPause(bool on) {
  hidPaused = on;
  if (!on) return;
  pauseStart = millis();
  // Зажатое сейчас не должно нажаться посреди удержания после паузы; из HID-отчёта оно пропадёт → отпустится.
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) buttons[i].hidMuted |= buttons[i].stablePressed;
}

void sendEvent(char type, uint8_t number) {
  // Пишем только если монитор/программа реально открыли порт (DTR),
  // чтобы не зависнуть на отправке, когда порт никто не читает.
  if (!Serial) return;
  Serial.print(type);
  Serial.println(number);
}

void reply(const char *text) {
  if (!Serial) return;
  Serial.println(text);
}

// GP0–GP22 и GP26–GP28 (23 SMPS, 24 VBUS, 25 светодиод — нельзя); все разные.
bool pinsValid(const uint8_t *p) {
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    if (p[i] > 28 || (p[i] > 22 && p[i] < 26)) return false;
    for (uint8_t j = 0; j < i; j++) if (p[j] == p[i]) return false;
  }
  return true;
}

void loadSlots() {
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) slots[i] = {M_EVENT, 0, 0};
  memcpy(buttonPins, DEFAULT_PINS, BUTTON_COUNT);
  ledIndicator = true;
  if (EEPROM.read(0) != EE_MAGIC || EEPROM.read(1) != EE_VERSION) return;
  uint8_t pins[BUTTON_COUNT];
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) pins[i] = EEPROM.read(EE_PINS + i);
  if (pinsValid(pins)) memcpy(buttonPins, pins, BUTTON_COUNT);
  ledIndicator = EEPROM.read(EE_LED) != 0;  // 0xFF у старых плат = вкл
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    uint8_t a = 2 + i * 4;
    uint8_t mode = EEPROM.read(a);
    if (mode > M_CONSUMER) continue;
    slots[i] = {mode, EEPROM.read(a + 1), (uint16_t)(EEPROM.read(a + 2) | EEPROM.read(a + 3) << 8)};
  }
}

// Пишем в буфер только отличающиеся байты; commit() (стирание flash) — только если что-то изменилось.
void saveSlots() {
  uint8_t data[EE_LED + 1] = {EE_MAGIC, EE_VERSION};
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    uint8_t *d = data + 2 + i * 4;
    d[0] = slots[i].mode;
    d[1] = slots[i].mods;
    d[2] = slots[i].code & 0xFF;
    d[3] = slots[i].code >> 8;
  }
  memcpy(data + EE_PINS, buttonPins, BUTTON_COUNT);
  data[EE_LED] = ledIndicator ? 1 : 0;
  bool dirty = false;
  for (size_t a = 0; a < sizeof(data); a++) {
    if (EEPROM.read(a) != data[a]) {
      EEPROM.write(a, data[a]);
      dirty = true;
    }
  }
  if (dirty) EEPROM.commit();
}

void printSlot(uint8_t i) {
  if (!Serial) return;
  char buf[24];
  const Slot &s = slots[i];
  if (s.mode == M_KEY) snprintf(buf, sizeof buf, "K%u %02X %02X", i + 1, s.mods, (unsigned)(s.code & 0xFF));
  else if (s.mode == M_CONSUMER) snprintf(buf, sizeof buf, "C%u %04X", i + 1, (unsigned)s.code);
  else snprintf(buf, sizeof buf, "E%u", i + 1);
  Serial.println(buf);
}

// Читает одно hex-слово (до 4 цифр) после пробелов; возвращает указатель за ним или nullptr.
const char *parseHex(const char *p, uint32_t &out) {
  while (*p == ' ') p++;
  if (!isxdigit((unsigned char)*p)) return nullptr;
  out = 0;
  uint8_t digits = 0;
  while (isxdigit((unsigned char)*p)) {
    char c = *p++;
    out = out << 4 | (c <= '9' ? c - '0' : (c | 0x20) - 'a' + 10);
    if (++digits > 4) return nullptr;
  }
  return (*p == 0 || *p == ' ') ? p : nullptr;
}

// K/C/E: разбирает всю строку, слот меняет только если она корректна.
bool handleSet(const char *line) {
  char kind = line[0];
  if (line[1] < '1' || line[1] > '8') return false;
  if (line[2] != 0 && line[2] != ' ') return false;  // "K103 10" — не "K1 03 10"
  uint8_t i = line[1] - '1';
  const char *p = line + 2;
  uint32_t a = 0, b = 0;
  Slot s = {M_EVENT, 0, 0};
  if (kind == 'K') {
    p = parseHex(p, a);
    if (p) p = parseHex(p, b);
    if (!p || a > 0xFF || b > 0xFF) return false;
    s = {M_KEY, (uint8_t)a, (uint16_t)b};
  } else if (kind == 'C') {
    p = parseHex(p, a);
    if (!p) return false;
    s = {M_CONSUMER, 0, (uint16_t)a};
  }
  while (*p == ' ') p++;
  if (*p) return false;
  slots[i] = s;
  return true;
}

// G: 8 десятичных GP целиком; при любой ошибке ничего не меняем.
bool handlePins(const char *line) {
  uint8_t pins[BUTTON_COUNT];
  const char *p = line + 1;
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    if (*p != ' ') return false;
    while (*p == ' ') p++;
    if (*p < '0' || *p > '9') return false;
    uint16_t v = 0;
    while (*p >= '0' && *p <= '9') {
      v = v * 10 + (*p++ - '0');
      if (v > 99) return false;
    }
    pins[i] = v;
  }
  while (*p == ' ') p++;
  if (*p || !pinsValid(pins)) return false;
  if (memcmp(pins, buttonPins, BUTTON_COUNT) == 0) return true;  // ПК шлёт G при каждой синхронизации — не трогаем кнопки

  for (uint8_t i = 0; i < BUTTON_COUNT; i++)
    if (buttons[i].stablePressed) sendEvent('U', i + 1);  // чтобы ПК не застрял на нажатии
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    bool used = false;
    for (uint8_t j = 0; j < BUTTON_COUNT; j++) used |= pins[j] == buttonPins[i];
    if (!used) pinMode(buttonPins[i], INPUT);
  }
  memcpy(buttonPins, pins, BUTTON_COUNT);
  uint32_t now = millis();
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    pinMode(buttonPins[i], INPUT_PULLUP);
    bool pressed = digitalRead(buttonPins[i]) == LOW;
    buttons[i] = {pressed, pressed, now, false};
  }
  return true;
}

void handleLine(const char *line) {
  char c = line[0];
  if (c == '?' && line[1] == 0) {
    reply("V1");
    for (uint8_t i = 0; i < BUTTON_COUNT; i++) printSlot(i);
    if (Serial) {
      char buf[40];
      int n = snprintf(buf, sizeof buf, "G");
      for (uint8_t i = 0; i < BUTTON_COUNT; i++) n += snprintf(buf + n, sizeof buf - n, " %u", buttonPins[i]);
      Serial.println(buf);
    }
    reply(ledIndicator ? "L1" : "L0");
    reply(hidPaused ? "P1" : "P0");
    reply("OK");
  } else if (c == 'P' && (line[1] == '0' || line[1] == '1') && line[2] == 0) {
    setPause(line[1] == '1');
    reply("OK");
  } else if (c == 'G' && handlePins(line)) {
    reply("OK");
  } else if (c == 'L' && (line[1] == '0' || line[1] == '1') && line[2] == 0) {
    ledIndicator = line[1] == '1';
    reply("OK");
  } else if (c == 'S' && line[1] == 0) {
    saveSlots();
    reply("OK");
  } else if ((c == 'K' || c == 'C' || c == 'E') && handleSet(line)) {
    reply("OK");
  } else {
    reply("ERR");
  }
}

// Читаем без блокировки; на слишком длинную строку отвечаем ERR.
void pollSerial() {
  static char buf[32];
  static uint8_t len = 0;
  static bool overflow = false;
  while (Serial.available() > 0) {
    char ch = Serial.read();
    if (ch == '\r') continue;
    if (ch == '\n') {
      if (overflow) {
        reply("ERR");
      } else if (len > 0) {
        buf[len] = 0;
        handleLine(buf);
      }
      len = 0;
      overflow = false;
    } else if (len < sizeof(buf) - 1) {
      buf[len++] = ch;
    } else {
      overflow = true;
    }
  }
}

// HID-отчёты собираем из ВСЕХ зажатых кнопок, шлём только при отличии от прошлого.
// Вызывается каждый loop: если USB был не готов, отправка повторится сама.
void updateHid() {
  if (!usb_hid.ready()) return;
  uint8_t keys[6] = {0};
  uint8_t mods = 0, n = 0;
  uint16_t cons = 0;
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    if (!buttons[i].stablePressed || buttons[i].hidMuted) continue;
    if (slots[i].mode == M_KEY) {
      mods |= slots[i].mods;
      if (slots[i].code && n < 6) keys[n++] = (uint8_t)slots[i].code;
    } else if (slots[i].mode == M_CONSUMER) {
      cons = slots[i].code;  // при нескольких зажатых — с наибольшим номером
    }
  }
  static uint8_t lastKeys[6] = {0};
  static uint8_t lastMods = 0;
  static uint16_t lastCons = 0;
  if (mods != lastMods || memcmp(keys, lastKeys, 6) != 0) {
    if (usb_hid.keyboardReport(RID_KEYBOARD, mods, keys)) {
      lastMods = mods;
      memcpy(lastKeys, keys, 6);
    }
    return;  // consumer — на следующем проходе, интерфейс занят
  }
  if (cons != lastCons && usb_hid.sendReport16(RID_CONSUMER, cons)) lastCons = cons;
}

void setup() {
  // HID до подъёма USB, иначе хост не увидит интерфейс.
  usb_hid.setPollInterval(2);
  usb_hid.setReportDescriptor(HID_DESC, sizeof(HID_DESC));
  usb_hid.begin();

  EEPROM.begin(EE_SIZE);
  loadSlots();

  Serial.begin(115200);
  // Не ждём открытия порта: устройство должно работать и без программы.

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  uint32_t now = millis();
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    pinMode(buttonPins[i], INPUT_PULLUP);
    bool pressed = digitalRead(buttonPins[i]) == LOW;  // замкнута на GND = нажата
    buttons[i] = {pressed, pressed, now, false};
  }
}

void loop() {
#ifdef TINYUSB_NEED_POLLING_TASK
  TinyUSBDevice.task();
#endif

  uint32_t now = millis();
  bool anyPressed = false;

  // Пауза кончается сама: аренда истекла или порт закрыт (DTR упал).
  if (hidPaused && (!Serial || now - pauseStart >= PAUSE_MS)) hidPaused = false;

  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    Button &b = buttons[i];
    bool pressed = digitalRead(buttonPins[i]) == LOW;

    if (pressed != b.rawPressed) {
      // Контакт дрогнул — перезапускаем отсчёт.
      b.rawPressed = pressed;
      b.changedAt = now;
    } else if (pressed != b.stablePressed && now - b.changedAt >= DEBOUNCE_MS) {
      // Новое состояние продержалось DEBOUNCE_MS — принимаем.
      b.stablePressed = pressed;
      b.hidMuted = pressed && hidPaused;  // при отпускании сбрасывается
      sendEvent(pressed ? 'D' : 'U', i + 1);
    }

    anyPressed |= b.stablePressed;
  }

  updateHid();
  pollSerial();

  digitalWrite(LED_BUILTIN, ledIndicator && anyPressed ? HIGH : LOW);
}
