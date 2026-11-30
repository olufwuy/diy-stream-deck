// DIY Stream Deck — прошивка v0 (макет).
//
// Плата: Raspberry Pi Pico, ядро arduino-pico, USB Stack: Adafruit TinyUSB.
// 8 кнопок: GPx -> кнопка -> GND, внутренняя подтяжка (INPUT_PULLUP).
// Раскладка 2x4: кнопки 1–4 сверху (GP2–GP5), 5–8 снизу (GP6–GP9).
//
// Протокол по serial (115200, строки):
//   "D<n>" — кнопка n нажата, "U<n>" — кнопка n отпущена (n = 1..8).
//
// Встроенный светодиод (GP25) горит, пока зажата хотя бы одна кнопка —
// удобно проверять проводку без монитора порта.

#include <Adafruit_TinyUSB.h>

const uint8_t BUTTON_PINS[] = {2, 3, 4, 5, 6, 7, 8, 9};
const uint8_t BUTTON_COUNT = sizeof(BUTTON_PINS) / sizeof(BUTTON_PINS[0]);

// Сколько миллисекунд сигнал должен быть стабильным, чтобы считать его настоящим.
const uint32_t DEBOUNCE_MS = 20;

struct Button {
  bool rawPressed;      // последнее прочитанное «сырое» состояние
  bool stablePressed;   // подтверждённое состояние (после антидребезга)
  uint32_t changedAt;   // когда сырое состояние последний раз менялось
};

Button buttons[BUTTON_COUNT];

void sendEvent(char type, uint8_t number) {
  // Пишем только если монитор/программа реально открыли порт (DTR),
  // чтобы не зависнуть на отправке, когда порт никто не читает.
  if (!Serial) return;
  Serial.print(type);
  Serial.println(number);
}

void setup() {
  Serial.begin(115200);
  // Не ждём открытия порта: устройство должно работать и без программы.

  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  uint32_t now = millis();
  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    pinMode(BUTTON_PINS[i], INPUT_PULLUP);
    bool pressed = digitalRead(BUTTON_PINS[i]) == LOW;  // замкнута на GND = нажата
    buttons[i] = {pressed, pressed, now};
  }
}

void loop() {
#ifdef TINYUSB_NEED_POLLING_TASK
  TinyUSBDevice.task();
#endif

  uint32_t now = millis();
  bool anyPressed = false;

  for (uint8_t i = 0; i < BUTTON_COUNT; i++) {
    Button &b = buttons[i];
    bool pressed = digitalRead(BUTTON_PINS[i]) == LOW;

    if (pressed != b.rawPressed) {
      // Контакт дрогнул — перезапускаем отсчёт.
      b.rawPressed = pressed;
      b.changedAt = now;
    } else if (pressed != b.stablePressed && now - b.changedAt >= DEBOUNCE_MS) {
      // Новое состояние продержалось DEBOUNCE_MS — принимаем.
      b.stablePressed = pressed;
      sendEvent(pressed ? 'D' : 'U', i + 1);
    }

    anyPressed |= b.stablePressed;
  }

  digitalWrite(LED_BUILTIN, anyPressed ? HIGH : LOW);
}
