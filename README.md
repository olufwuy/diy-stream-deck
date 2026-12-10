# DIY Stream Deck

A do-it-yourself 8-button macro pad on a Raspberry Pi Pico, with a Windows app to configure it. Press a button to send a shortcut, control music, mute the microphone, run a macro, switch an OBS scene or launch a program.

**[⬇ Download for Windows](https://github.com/olufwuy/diy-stream-deck/releases/latest/download/DIYStreamDeck-Setup.exe)** · **[🗺 Interactive roadmap](https://olufwuy.github.io/diy-stream-deck/roadmap.html)** · [All releases](https://github.com/olufwuy/diy-stream-deck/releases)

![Buttons page: a 2×4 grid of buttons and the settings of the selected one](docs/images/buttons.png)

## Install the app

1. Download [`DIYStreamDeck-Setup.exe`](https://github.com/olufwuy/diy-stream-deck/releases/latest/download/DIYStreamDeck-Setup.exe) and run it. It needs no administrator rights.
2. Windows SmartScreen may say "Windows protected your PC", because the installer is not digitally signed. Click **More info**, then **Run anyway**.
3. To update, install the new version over the old one. Your buttons and settings are kept.

First time? [Build the device](#build-the-device) and [flash the board](#flash-the-board) too.

Buttons, settings and the log are stored in `%LOCALAPPDATA%\DIYStreamDeck`.

## Features

- **Keyboard:** single keys, combinations (Alt+Tab, Win+D…), media keys, typing any text.
- **Media and sound:** control a specific player (Spotify, a browser…), mute the microphone, change the volume of one app.
- **OBS Studio:** start or stop the stream and recording, switch scenes, mute sources.
- **Macros:** chains of keys, text and pauses.
- **System:** launch programs, open links and folders, send HTTP requests.
- **Presets:** several button layouts, switched from the app, the tray, a hotkey or a button on the device.
- **Works without the app:** keys can be stored in the board itself, which then acts as a plain USB keyboard.
- English and Russian interface.

![Presets page: cards with button layouts](docs/images/presets.png)

## Roadmap

[![Roadmap: progress by section, stages done and planned](docs/images/roadmap.png)](https://olufwuy.github.io/diy-stream-deck/roadmap.html)

The **[interactive roadmap](https://olufwuy.github.io/diy-stream-deck/roadmap.html)** shows what is done, what comes next, the bug fixes and the full history. Next up: DonationAlerts; a 3D-printed case and the final soldered build come later.

## Build the device

You need:

- a Raspberry Pi Pico (the regular one, with micro-USB);
- 8 push buttons, a breadboard and jumper wires;
- a USB cable that carries data, not a charge-only one;
- a PC with Windows 10 or 11.

Connect one leg of each button to its GP pin and the other leg to any GND pin. No resistors are needed.

| Button | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|:--|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| **Pico pin** | GP2 | GP3 | GP4 | GP5 | GP6 | GP7 | GP8 | GP9 |

The layout is 2×4: buttons 1–4 are the top row, 5–8 the bottom row.

### Other boards (planned)

Only the Raspberry Pi Pico is supported today. It is more powerful than eight buttons need, so support for a simpler or smaller board is on the [roadmap](https://olufwuy.github.io/diy-stream-deck/roadmap.html). The candidates are:

- **RP2040-Zero:** smaller, with the same chip as the Pico. The current firmware should need few or no changes, but this is not tested yet.
- **Pro Micro (ATmega32U4):** a simpler chip. It needs its own firmware build and its own flashing method in the app.

The board must have native USB to act as a keyboard, so a classic Arduino Uno or Nano is not a good fit.

## Flash the board

1. Hold the **BOOTSEL** button on the Pico, plug it into USB, then release the button. A drive named **RPI-RP2** appears.
2. In the app, open **Settings** and click **Flash controller**.

You can also do it by hand: copy [`firmware/streamdeck.uf2`](firmware/streamdeck.uf2) to the RPI-RP2 drive. The board restarts by itself.

## Default buttons

| 1 | 2 | 3 | 4 |
|:-:|:-:|:-:|:-:|
| Previous track | Play / pause | Next track | Mute microphone |
| **5** | **6** | **7** | **8** |
| Alt+Tab | Screenshot (Win+Shift+S) | Open Notepad (macro) | Empty |

Change them on the **Buttons** page.

## Troubleshooting

- **Device not found.** Check that the cable carries data, try another USB port, then look at the **Device** page. You can also pick the COM port manually in **Settings**.
- **The port is busy.** Another program is using the board. Close the Arduino IDE and its serial monitor.
- **Something else.** Open `streamdeck.log` in `%LOCALAPPDATA%\DIYStreamDeck` (in `app\` when running from source) and [open an issue](https://github.com/olufwuy/diy-stream-deck/issues). Check the log for private paths before you post it.

## Run from source

```powershell
git clone https://github.com/olufwuy/diy-stream-deck.git
cd diy-stream-deck
.\setup.bat
```

`setup.bat` installs Python if it is missing, creates `.venv`, installs the libraries and offers a desktop shortcut. The firmware build tools (about 300 MB) are optional. The app then starts from the shortcut or with `.venv\Scripts\python app\main.py`.

| Folder | What is inside |
|:--|:--|
| [`app/`](app) | Windows app: Python, PySide6; self-checks are `app/test_*.py` |
| [`firmware/`](firmware) | Pico firmware: Arduino sketch and a prebuilt `.uf2` |
| [`installer/`](installer), [`tools/`](tools) | Build scripts; `tools\build_installer.bat` makes the installer |
| [`docs/`](docs) | Roadmap, design and development notes (the notes are in Russian) |

## License

[MIT](LICENSE). Bundled third-party components, such as Qt for Python, keep their own licenses.

This is a hobby project. It is not affiliated with Elgato or its Stream Deck products.
