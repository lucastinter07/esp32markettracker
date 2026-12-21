# ESP32 Market Tracker

A standalone desk terminal that shows live stock and market data on a 3.5" touchscreen. It runs on an ESP32-S3, connects over Wi-Fi, and needs no computer or phone app after setup.

**Created by Lucas Tinter & Brandon Fulk** · Firmware 12.0

![The Market Tracker on a desk](docs/images/photos/hero-front.jpg)

**Documents:** [demo video (MP4, 83 s)](docs/video/market-tracker-demo.mp4) · [one-page spec sheet (PDF)](docs/spec-sheet/ESP32-Market-Tracker-Spec-Sheet.pdf) · [full data sheet (PDF, 14 pages)](docs/data-sheet/ESP32-Market-Tracker-Data-Sheet.pdf) · [enclosure drawings](docs/drawings/enclosure/) · [wiring diagram](docs/drawings/wiring.svg) · [bill of materials](docs/bom.csv) · [all documentation](docs/README.md)

| Home | Detail (1D chart) | Sector map |
| --- | --- | --- |
| ![Home screen](docs/images/screens/02_home.png) | ![Detail screen](docs/images/screens/03_detail_1d.png) | ![Sector heat map](docs/images/screens/06_sectors.png) |

*The screenshots are rendered on a PC from the firmware's own drawing code with sample prices (see [PC previews](#pc-previews)).*

---

## Features

**Market data**
- 5 stocks you choose, each with price, change, % change and an intraday sparkline
- 2 index quotes through ETFs (choose from SPY, QQQ, DIA, IWM)
- Market phase (pre-market / open / after-hours / closed, holiday- and early-close-aware) with a countdown to the next open or close, and the date and time in US Eastern time
- Detail screen for each stock: 1H / 1D / 5D / 1M charts, the company name, and a stats page (open, day high/low, previous close, 52-week high/low, P/E, market cap, next earnings date)
- **Compare vs SPY:** both lines in %, from the start of the chosen range, with the difference
- **Sector heat map** of the 11 S&P 500 sectors, either as a treemap sized by index weight or as a sorted grid
- **Overnight clock** when the market is closed: large clock, next open, the last session's moves, and earnings in the coming week
- Earnings markers on Home ("E 3D") for stocks reporting within 7 days

**Alerts**
- Daily-move alerts at ±2 / 3 / 5 / 10 %, once per direction per day
- Price targets (one above and one below the price per stock), set on the device with a keypad
- Each alert type has its own buzzer sound and a banner. Alerts wait until 5 minutes after the open so the open chime is still heard.
- Open and close chimes on trading days

**On-device setup, no reflashing**
- Wi-Fi setup through the device's own hotspot and a captive portal
- Watchlist editor with an on-screen keyboard; each new ticker is checked against Finnhub before it's saved
- 16 settings (auto cycle, cycle speed, screen transitions, 5 color themes, brightness, night dimming, sounds, and more), kept across restarts
- Diagnostics screen: memory, Wi-Fi signal, API usage, storage, uptime, last restart reason

**Engineering**
- Two FreeRTOS cores: networking on core 0, UI on core 1, linked only by queues (no shared state, no locks around market data)
- Rate-limit-aware API client: one reused TLS connection, round-robin polling within Finnhub's free tier (60 calls/min); it polls only while the market is open
- Charts and history are built from stored quotes, because Finnhub's candle endpoint is paid-only. Gaps are filled from Twelve Data.
- NYSE calendar computed on the device (holidays, early closes, daylight saving time); no API calls for market hours
- Custom display driver path: 40 MHz SPI, 16-bit color, one SPI transaction per draw window. A full-screen repaint went from 595 ms to 70 ms.
- Watchdogs on the network task and the main loop; a memory check before big downloads
- 80 unit tests of the hardware-free logic, run on the PC

---

## Using the device

### Controls

Touch and the four buttons do the same things. Every input goes into one event queue, and the screens can't tell which one it came from.

| Button | Action |
| --- | --- |
| **PREV / NEXT** | Move the highlight; on a Detail screen, switch to the previous / next stock |
| **SELECT** | Open the highlighted item; on Detail, step through 1H → 1D → 5D → 1M → STATS |
| **BACK** | Go back one screen. **Hold for 2 s** to open Settings from any screen. |

Touch: tap a stock row to open it, tap the index line on Home to open the sector map, tap ☰ (top left) for Settings, tap the chart on Detail to toggle **VS SPY**.

### Screens and the auto cycle

The device cycles through its screens on its own:

```
Home (30 s) → Detail: stock 1 (20 s) → Home → Detail: stock 2 → … → stock 5 → Sector map → Home …
```

Each auto Detail screen shows the 1D chart first and the stats page from halfway. **Any input pins the current screen**: it stays until you press BACK, and PREV/NEXT move between stocks. When the market is closed and Overnight clock is on, the clock takes over after 60 s without input; any input brings back Home.

| Screen | |
| --- | --- |
| ![Stats page](docs/images/screens/05_detail_stats.png) | **Stats page.** The day's figures, 52-week range, P/E, market cap and the next earnings date. P/E and market cap update with the live price. |
| ![Compare vs SPY](docs/images/screens/04_detail_vs_spy.png) | **VS SPY.** Both lines start at 0 % at the start of the range. The legend shows how far the stock is ahead of or behind the S&P 500. |
| ![Overnight clock](docs/images/screens/07_clock.png) | **Overnight clock.** Shown while the market is closed: the next open, the last session's moves, and the coming earnings. |
| ![Alert banner](docs/images/screens/08_banner_target.png) | **Alert banner.** It stays on top for 10 s while the screen under it keeps running. Tap the text (or SELECT) to open the stock; tap X (or BACK) to clear it. |

### First-time Wi-Fi setup

1. Power on. With no saved network (or if it can't connect within 20 s), the device starts a hotspot named `MarketTracker-XXXX` and shows its password on the screen.
2. Join that hotspot from a phone. A setup page opens (otherwise browse to `192.168.4.1`).
3. Pick your network and enter its password. The device connects and goes to Home.

If a saved network fails at boot, the device keeps retrying it every 30 s while it shows the setup screen. **Holding BACK while powering on** erases the saved network. Settings › Wi-Fi reopens setup without erasing anything.

### Changing the watchlist

Settings › Watchlist shows the 5 stock slots and the 2 index slots. Tap a stock slot to:
- **Change ticker:** type it on the on-screen keyboard. The device looks it up and asks for confirmation ("Advanced Micro Devices, Inc. · $158.20 · Use this?"). Only that stock's data is downloaded again.
- **Alert above / Alert below:** set a price target on the keypad. A target fires once, then shows when it was hit until you clear or change it.

### Settings

| Page 1 | Page 2 |
| --- | --- |
| Watchlist · Auto cycle · Cycle speed (fast / normal / slow) · Transitions (rapid / hybrid / smooth) · Sector map (sized / grid) · Overnight clock · Theme (Graphite, Amber, Classic, Phosphor, Ice) · Brightness | Night dimming · Price alerts (off / 2 / 3 / 5 / 10 %) · Click sounds · Chime · Wi-Fi · Diagnostics · Re-download data · Restart |

Tap a row (or SELECT) to change it; changes are saved at once. Actions such as Restart ask you to tap a second time to confirm.

---

## Hardware

| Part | Details |
| --- | --- |
| Microcontroller | ESP32-S3-DevKitC-1 N8R8 (8 MB flash, 8 MB octal PSRAM), single USB-C port (power, flashing, serial log) |
| Display | DFRobot DFR1092: 3.5" 480×320 IPS, ST7365P driver over SPI, used in landscape |
| Touch | GT911 capacitive controller over I²C (address 0x5D) |
| Inputs | 4 momentary push buttons (active-low, internal pull-ups) |
| Sound | Passive buzzer, driven by LEDC PWM |
| Power | 5 V over USB-C; unplug to turn off |

The parts cost **$58.68** ([full bill of materials](docs/bom.csv)). The enclosure is 3D-printed PLA, held together with 12 M2 × 8 mm screws; the four buttons sit on its side.

![Side view with the four buttons](docs/images/photos/crop-side-buttons.jpg)

### Wiring

The display is wired pin by pin (not with the GDI ribbon) and has its own GND pin. The buttons and the buzzer share a ground bus on a small perfboard, wired to a second GND pin. The display runs on 3V3.

![Wiring diagram](docs/drawings/wiring.svg)

The diagram is generated by [docs/drawings/make_wiring.py](docs/drawings/make_wiring.py), which writes both the SVG and an editable draw.io file from one wire list.

### Pin assignments

| Function | GPIO | | Function | GPIO |
| --- | --- | --- | --- | --- |
| Display SCK | 12 | | Touch SDA | 8 |
| Display MOSI | 11 | | Touch SCL | 9 |
| Display MISO | 13 | | Touch INT | 4 |
| Display CS | 10 | | Touch RST | 5 |
| Display DC | 15 | | Button PREV | 7 |
| Display RST | 17 | | Button NEXT | 14 |
| Display backlight (PWM) | 16 | | Button SELECT | 6 |
| Buzzer (PWM) | 18 | | Button BACK | 21 |

All pins are set in [include/config.h](include/config.h).

---

## Building and flashing

**You need:** [PlatformIO](https://platformio.org/) (VS Code extension or CLI), a free [Finnhub](https://finnhub.io/) API key, and optionally a free [Twelve Data](https://twelvedata.com/) key (used for 5D/1M history and to fill chart gaps).

1. Copy `.env.example` to `.env` and put in your keys:
   ```
   FINNHUB_API_KEY = your_finnhub_key
   TWELVEDATA_API_KEY = your_twelvedata_key
   ```
   `.env` is gitignored. A build script ([tools/load_env.py](tools/load_env.py)) passes the keys to the compiler.
2. Connect the board over USB-C and run:
   ```
   pio run -t upload
   pio device monitor
   ```
3. Set up Wi-Fi on the device (see above).

To try it without API keys, set `cfg::DEMO_PRICES = true` in [include/config.h](include/config.h). The device then shows simulated prices labeled as demo.

The default watchlist (`cfg::TICKERS`), timings and all other options are in `include/config.h`. The watchlist can also be changed on the device.

### Tests

The hardware-free logic (market calendar, parsers, chart math, alerts, treemap layout, …) is in [lib/market_core](lib/market_core) and runs on the PC:

```
pio test -e native
```

### PC previews

[tools/preview](tools/preview) compiles the real screen code for the PC against a stand-in display and writes a BMP of every screen. It needs MinGW g++:

```
sh tools/preview/build.sh <output folder> [theme 0-4]
```

---

## How it works

```mermaid
flowchart LR
  subgraph core0 [Core 0: network task]
    QC[quote_client] -->|HTTPS, one reused connection| FH[(Finnhub)]
    QC -->|history, gap fill| TD[(Twelve Data)]
  end
  subgraph core1 [Core 1: main loop]
    MD[market_data] --> SM[screen_manager]
    SM --> UI[ui screens] --> DSP[hal/display: SPI 40 MHz]
    MD --> AL[price_alerts] --> BZ[buzzer]
    ST[storage: LittleFS] <--> MD
  end
  QC -->|FreeRTOS queue| MD
  BTN[buttons] -->|InputEvent queue| SM
  TCH[GT911 touch] -->|InputEvent queue| SM
  NTP[SNTP + NYSE calendar] --> SM
```

- **Polling budget.** While the market is open the client asks for one quote about every 2 s, so each of the 7 symbols is refreshed every 60 s, and every 5 minutes it also fetches the 11 sector ETFs. That is about 9 calls/min, against the free tier's 60. When the market is closed it fetches once at boot and once after the close, then stops.
- **Local history.** Quotes go into an in-RAM ring buffer per symbol and are saved to flash every 5 minutes, so the charts survive a restart. Company stats, profiles and earnings dates are fetched weekly or monthly and cached.
- **Safe saves.** Every file is written to a `.tmp` first and then renamed, so a power cut never leaves a half-written file.
- **Market calendar.** Holidays (including Easter-based Good Friday), early closes and daylight saving time are computed by rule on the device and tested natively.

| Folder | Contents |
| --- | --- |
| [src/app](src/app) | Screen state machine, input queue, alerts, schedule (chimes, night dimming), health and performance logs |
| [src/hal](src/hal) | Display + touch, buttons, buzzer, backlight |
| [src/net](src/net) | Wi-Fi manager + captive portal, SNTP, the Finnhub / Twelve Data client |
| [src/data](src/data) | Market data, sectors, settings, watchlist, price targets, demo feed |
| [src/storage](src/storage) | LittleFS files for charts, history, stats, profiles, earnings, sectors |
| [src/ui](src/ui) | Every screen, the chart renderer, palette and drawing helpers |
| [lib/market_core](lib/market_core) | Hardware-free logic with unit tests |

---

## Performance and reliability

| Measurement | Result |
| --- | --- |
| Power-on to every price on screen | ~8–9 s |
| Full-screen repaint | 70 ms (library default: 595 ms) |
| Home / Detail full redraw | ~180 / ~190 ms |
| Tab switch on Detail | 108–127 ms |
| 11-hour soak test (full session) | No restarts, no Wi-Fi drops, no errors, free memory flat at ~134 KB |
| Finnhub usage while open | ~515 calls/hour (~8.6/min of 60) |

---

## Credits

Designed and built by **Lucas Tinter & Brandon Fulk**.

Market data from [Finnhub](https://finnhub.io/) and [Twelve Data](https://twelvedata.com/). Display library: DFRobot_GDL. JSON parsing: [ArduinoJson](https://arduinojson.org/). The 6×8 screen font is the glcdfont from the Adafruit GFX library (BSD license).
