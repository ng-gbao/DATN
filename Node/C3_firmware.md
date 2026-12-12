# ESP32-C3 firmware v1.3.0

Technical reference for the implementation in `src/`. See [README.md](README.md)
for the module map and a short build/test walkthrough. This firmware provides
local sensing, display, Wi-Fi, HTTP diagnostics, authenticated OTA and MQTT Core
telemetry through the Raspberry Pi Gateway.

## Hardware and dependencies

[`platformio.ini`](platformio.ini) selects `espressif32 @ 8.0.0`, Arduino and
`esp32-c3-devkitm-1`: 160 MHz CPU, 4 MB flash, 40 MHz DIO flash mode and
`ARDUINO_USB_CDC_ON_BOOT=0` (UART serial). The verified local framework is
Arduino-ESP32 3.3.12, resolved by the platform rather than separately pinned.

| Peripheral | Current configuration |
| --- | --- |
| Shared I2C | SDA GPIO0, SCL GPIO1, 100 kHz, 20 ms Wire timeout |
| BME280 | Address `0x76`; temperature, humidity and pressure; chip ID `0x60` required |
| AHT2x | Address `0x38`; temperature and humidity |
| ENS160 | Address `0x53`; AQI, TVOC and equivalent CO2 |
| SSD1306 OLED | Address `0x3C`, 128x64 pixels, no reset GPIO |
| INA219 | Default address `0x40`, R100 / 0.1 ohm shunt |
| Page switch | GPIO10 to 3.3 V when pressed; active HIGH with internal pull-down |
| Onboard WS2812 | GPIO8, one pixel at brightness 20/255 |

Pins, temperature offsets, LED type/polarity, button settings and INA219
address/shunt resistance are defaults in [`include/i2c.h`](include/i2c.h).
Supported macros can be overridden with build flags. Pin assertions reserve
strapping, flash, USB and UART pins, with a specific exception for the onboard
GPIO8 WS2812. GPIO0/1 cannot simultaneously serve an optional 32 kHz crystal.
Actual wiring still needs hardware verification.

PlatformIO installs these direct dependencies from `lib_deps`:

| Library | Pinned version |
| --- | --- |
| Adafruit BME280 Library | 2.3.0 |
| Adafruit SSD1306 | 2.5.17 |
| Adafruit GFX Library | 1.13.0 |
| Adafruit NeoPixel | 1.15.5 |
| DFRobot_ENS160 | 1.0.1 |

Adafruit Unified Sensor and Adafruit BusIO are transitive dependencies. The
Arduino framework supplies Wire, WiFi, WebServer, ArduinoOTA and its supporting
Update, ESPmDNS and Hash libraries, plus the ESP-IDF APIs used by the firmware.
AHT2x and INA219 use local register/byte handling through the shared I2C helpers;
neither needs an additional sensor library. Host tests need `g++` with C++11
support; the runner enables `-Wall -Wextra -Werror`.

## Sampling and calibration

[`src/sensors.cpp`](src/sensors.cpp) starts a measurement cycle immediately on
its first update, then every 5 seconds. BME280 uses forced mode, x1 temperature,
pressure and humidity oversampling, and no filter. AHT2x uses a triggered 20-bit
conversion. The loop first checks their results after 90 ms and treats a sensor
still busy at 250 ms as timed out. Conversion waits span loop iterations so
network, power, button and display updates can continue; individual I2C calls
and OLED transfers still take time.

BME280/AHT2x readings require finite temperatures in -40 to 85 C and humidity in
0 to 100%; BME280 also requires pressure strictly between 300 and 1200 hPa.
Temperature offsets default to **-2.0 C for BME280** and **-4.0 C for AHT2x**.
Raw and offset-adjusted temperatures are retained separately. These defaults
were inherited from another assembly; calibrate the C3 hardware independently.
Humidity and pressure have no software offset in this implementation.

ENS160 is read when the cycle finishes. Temperature/humidity compensation uses
the current cycle's **raw AHT2x** readings first, then **raw BME280** as fallback;
the temperature offsets do not affect compensation. With neither reading valid,
the cycle reports `compensation_source="none"` and sends no new compensation.
Gas data is available only with ENS160 status `0` and AQI in `1..5`; other status
values, including warm-up, are reported without valid gas measurements.

The OLED normally refreshes once per second, with immediate redraw after a page
change. A 40 ms debounced press cycles Sensors -> Network -> Power -> Sensors.
The Sensors page prefers BME280's adjusted temperature and raw humidity, falling
back to AHT2x. The Network page's `PHY MAX` is a capability estimate, not measured
throughput.

## INA219 measurement scope

The INA219 measures total current in **one shared supply rail**. Wire the sensor
boards and OLED in parallel after its shunt:

```text
ESP32-C3 3.3V ----+---- INA219 VCC (logic power)
                 |
                 +---- INA219 VIN+ --[R100 shunt]-- VIN- ---- measured + rail
                                                             |-- BME280 VCC
                                                             |-- ENS160/AHT2x VCC
                                                             +-- OLED VCC

ESP32-C3 GND ---------- INA219 GND + all sensor/OLED grounds
ESP32-C3 GPIO0 -------- INA219 SDA + existing I2C SDA
ESP32-C3 GPIO1 -------- INA219 SCL + existing I2C SCL
```

Remove any direct 3.3 V feed bypassing the shunt. VIN- feeds the loads' positive
supply pins; it is not ground. Power the ESP32-C3 and INA219 VCC upstream to
exclude their own consumption. Any other downstream load is included. One
INA219 cannot separate individual device currents or measure the whole board
when the board is powered upstream as shown.

[`src/power_monitor.cpp`](src/power_monitor.cpp) starts a triggered sample once
per second, with 64-sample averaging on each ADC channel (about 68 ms combined).
It checks conversion readiness after 70 ms and times out at 250 ms. Configured
measurement limits are bus voltage below 16 V and shunt voltage strictly within
+/-40 mV: current magnitude below 400 mA with a 0.1 ohm shunt. Saturation, missing
devices, I2C errors and unexpected configuration invalidate the reading. An
unavailable monitor does not stop other modules; the next scheduled sample
retries automatically.

| Value | Meaning |
| --- | --- |
| `load_voltage_v` | VIN- relative to GND: voltage delivered to the load rail |
| `supply_voltage_v` | VIN+ relative to GND: load voltage plus shunt drop |
| `shunt_voltage_mv` | VIN+ minus VIN-; signed |
| `current_ma` | Shunt mV divided by shunt ohms; positive for VIN+ -> VIN- current |
| `power_mw` | Load voltage multiplied by total load current |

Current and power are computed from raw voltage registers; the INA219 hardware
current/power registers are unused. These are periodic averaged DC measurements,
not peak-current or accumulated-energy readings. Set `C3_INA219_SHUNT_OHMS` to
the installed/measured shunt value and validate against a multimeter. An I2C
scan alone does not verify wiring or calibration. Values appear in serial output,
OLED page 3/3 and the HTTP `power` object.

## Private configuration

From `Node/`, copy [`include/secrets.example.h`](include/secrets.example.h) only
if the private file does not already exist:

```powershell
if (-not (Test-Path -LiteralPath include/secrets.h)) {
    Copy-Item -LiteralPath include/secrets.example.h -Destination include/secrets.h
}
```

Keep all eight string macros defined in `include/secrets.h`:

| Macro | Meaning |
| --- | --- |
| `WIFI_SSID` | Local network name; empty skips Wi-Fi connection attempts |
| `WIFI_PASSWORD` | Wi-Fi password for that network |
| `OTA_HOSTNAME` | Device hostname without `.local`; example default is `esp32-c3` |
| `OTA_PASSWORD_HASH` | OTA password digest; takes precedence over `OTA_PASSWORD` |
| `OTA_PASSWORD` | Firmware plaintext-password fallback when the hash is empty |
| `MQTT_DEVICE_ID` | `node_01` for this mixed-sensor assembly |
| `MQTT_USERNAME` | Must equal `MQTT_DEVICE_ID` |
| `MQTT_PASSWORD` | Existing Local Mosquitto password; empty disables telemetry |

Empty Wi-Fi and OTA credentials in the example allow both environments to
compile without real credentials. Empty OTA hash and password disable OTA;
Wi-Fi/HTTP can still run if Wi-Fi is configured. Never commit the private header,
passwords or password hashes. [`Node/.gitignore`](.gitignore) excludes
`include/secrets.h`, `.env`/`.env.*`, `*.local.ini`, `.vscode/`, `.pio/` and Python
bytecode directories, while leaving `secrets.example.h` eligible for tracking.
Do not put credentials in tracked build flags, shell history, screenshots or logs.

For the **configured uploader**, set `OTA_PASSWORD_HASH` to the **64-character
lowercase SHA-256 hex digest** of the exact UTF-8 password, without a trailing
newline; leave `OTA_PASSWORD` empty. Provide the matching plaintext privately
through the upload process environment variable `ESP32_OTA_PASSWORD`. The upload
wrapper checks that password's SHA-256 digest against the private header. The
firmware supports the `OTA_PASSWORD` fallback, but that value alone does not
satisfy this uploader's hash precheck. Setting `ESP32_OTA_PASSWORD` alone does
not populate the header or enable OTA in a build.

Wi-Fi uses station mode and DHCP, with automatic reconnection plus a retry every
15 seconds while disconnected. HTTP and enabled OTA services start once an IP is
assigned, stop on disconnection and restart if the IP changes. ArduinoOTA uses
port 3232 and reboots after a successful update.

When OTA is enabled, ArduinoOTA advertises `OTA_HOSTNAME` via mDNS. The default
upload host is `esp32-c3.local`; if the hostname changes, match `upload_port` or
set `ESP32_OTA_HOST` in the local upload process. This override accepts a hostname
or IPv4 address. Keep the PC and board on a reachable LAN with mDNS available
when using `.local`. With OTA disabled, use the DHCP IP for HTTP because this
firmware does not start mDNS independently.

## MQTT telemetry and isolated-network time

The built-in ESP-IDF MQTT client publishes MQTT 3.1.1, QoS 1, retain=false to
`192.168.50.1:1883`, topic `node/node_01/data`, every 10 seconds. Its client ID
includes the logical identity and chip MAC to avoid collisions. No additional
MQTT dependency is required. It reconnects automatically after a network outage.

The four-field envelope and the 11 possible Core measurement fields follow the
[approved contract](../docs/contracts/m04/README.md). Environmental samples must
be at most 6000 ms old; power samples at most 2000 ms. Each numeric value must
also satisfy its registry bounds. Missing, invalid, stale and out-of-range
values are omitted; an empty snapshot is skipped. Core temperatures are raw
sensor values, matching their field names. Calibration values remain available
through existing diagnostics.

SNTP uses only `192.168.50.1`, where the Pi serves synchronized time on its AP
interface. The Node needs no Internet route, DNS, NAT or IP forwarding. Nothing
is published until a time-sync callback confirms UTC. Each new snapshot gets
one random UUIDv4 and a `YYYY-MM-DDTHH:MM:SS.sssZ` timestamp. At most one snapshot
is queued in RAM, with a 4096-byte MQTT outbox cap. SDK retries retain its original
bytes, ID and timestamp; sufficiently delayed ingress can be rejected as stale
by the Gateway. Node RAM state does not survive power loss. Durable storage starts
at Gateway acceptance, and a Node broker PUBACK does not establish that acceptance
or InfluxDB persistence.

## HTTP API

[`src/ota.cpp`](src/ota.cpp) serves the following routes on port 80 while Wi-Fi
is connected. The API uses plain HTTP and has no authentication; OTA password
authentication does not protect HTTP.

| Request | Response |
| --- | --- |
| `GET /` | `200 text/plain`: `ESP32-C3 IoT Node` and the `/stats` hint |
| `GET /stats` | `200 application/json` with `Cache-Control: no-store`; `500` if the system-stat buffer overflows |
| Unmatched request | `404 application/json` with an error object |

Use `http://<device-ip>/stats`, or `http://esp32-c3.local/stats` when mDNS is active.
The JSON fields currently emitted are:

| Group | Fields |
| --- | --- |
| Identity and hardware | `firmware`, `chip_model`, `chip_revision`, `cpu_mhz`, `flash_size`, `firmware_size` |
| Memory and uptime | `free_heap`, `min_free_heap`, `total_psram`, `free_psram`, `uptime_seconds` |
| Network | `wifi_rssi` (dBm), `local_ip`, `mac_address` |
| OTA | `ota_enabled`, `ota_port`, `running_partition`, `ota_slot_size`, `next_ota_slot_size` |
| Sensor/display state | `sensor_updated_ms`, `display_available` |
| `sensors.bme280` | `available`, `present`, `temperature_c`, `temperature_calibrated_c`, `temperature_offset_c`, `humidity_percent`, `pressure_hpa` |
| `sensors.aht2x` | `available`, `present`, `temperature_c`, `temperature_calibrated_c`, `temperature_offset_c`, `humidity_percent` |
| `sensors.ens160` | `available`, `present`, `status`, `aqi`, `tvoc_ppb`, `eco2_ppm`, `compensation_source` |
| `power` | `present`, `available`, `out_of_range`, `shunt_ohms`, `load_voltage_v`, `supply_voltage_v`, `shunt_voltage_mv`, `current_ma`, `power_mw`, `updated_ms` |

Memory, flash and slot sizes are in bytes. `present` reflects an I2C address
response; `available` indicates a valid reading. Invalid measurement values are
JSON `null`, not zero. ENS160 status is `null` when no status was read in the
current cycle, and `compensation_source` is `aht2x_raw`, `bme280_raw` or `none`.
Temperature offsets and shunt resistance remain numeric configuration values
even when readings are unavailable. `sensor_updated_ms` is the last completed
sensor cycle;
`power.updated_ms` is the last valid power sample, reset to zero when invalidated.
Both timestamps use `millis()` and wrap; `uptime_seconds` uses the 64-bit ESP timer.

## Serial and local diagnostics

Serial runs at 115200 baud. Sensor/power readings and connection/OTA state are
logged automatically; online system status is logged every 30 seconds.

| Command | Action |
| --- | --- |
| `i` | Start a cooperative I2C scan (`0x08` through `0x77`, one address per loop) |
| `d` | Print I2C, sensors, power-monitor and display/button diagnostics |
| `b` | Toggle button edge/debounce tracing |
| `1`, `2`, `3` | Select Sensors, Network or Power OLED page |
| `?` | Print command help |

Diagnostics use `[diag]`-prefixed JSON records. `i2c_scan` includes sequence,
start/finish times, pins, clock, discovered addresses, NACK/error/timeout counts
and pin levels. The `i2c` record includes initialization and scan state. `sensors`
includes initialization/conversion flags, BME280/AHT2x/ENS160 registers,
compensation words, trigger/sample counts, read failures and busy timeouts.
`power_monitor` includes address, validity/range flags, conversion state, shunt
value, error/timeout counters and measurements. `display_button` includes page,
render timings, framebuffer checksum/nonzero count, button state/edge/press
counters and GPIO pull configuration. These detailed records are serial-only;
they are not additional HTTP endpoints. Scan labels identify possible device
types rather than verifying a model.

The onboard LED patterns are:

| State | Pattern |
| --- | --- |
| Before first Wi-Fi connection | Yellow blink, 500 ms per phase |
| Connected | Solid green |
| Disconnected after being online | Red blink, 350 ms per phase |
| OTA in progress | Blue blink, 250 ms per phase |
| OTA success | Cyan briefly before reboot |
| OTA failure | Magenta for 2 seconds |

## Builds, serial ports and manual uploads

Run from `Node/` after creating the local header. To select the existing managed
Core for just the current PowerShell session when multiple installations exist
(requires `%USERPROFILE%\.platformio\penv\Scripts\pio.exe`):

```powershell
$env:Path = "$env:USERPROFILE\.platformio\penv\Scripts;$env:Path"
pio --version
```

Build and test without touching hardware:

```powershell
pio run -e usb
pio run -e ota
.\test\run_power_monitor.ps1
```

Both environments compile the same application using [`partitions.csv`](partitions.csv):
4 MB flash, OTA metadata and two 1,966,080-byte (`0x1E0000`) application slots at
`0x10000` and `0x1F0000`. `board_upload.maximum_size` matches one slot. The final
`0x30000` bytes are reserved for SPIFFS; this application does not mount a
filesystem. Each firmware image must fit one OTA slot.

The host runner builds against Arduino/I2C stubs and tests 15 scenarios for both
0.1 and 0.2 ohm shunts (30 cases): positive/negative/zero current, missing devices,
timeout, timer rollover, bus/shunt/configuration read failures, disconnection,
write failure, positive/negative shunt limits, bus limit and reset recovery.
It does not test real I2C hardware, network services or OTA authentication. If
PowerShell policy blocks the runner, use a process-local invocation:

```powershell
powershell -ExecutionPolicy Bypass -File test/run_power_monitor.ps1
```

On Linux with PowerShell and `g++` installed, run
`pwsh -File test/run_power_monitor.ps1`. The [Node CI workflow](../.github/workflows/node-ci.yml)
uses Ubuntu 24.04, Python 3.11 and PlatformIO Core 6.2.0, copies the safe example
to a temporary private header, then runs both builds and all host cases. No real
credentials, firmware uploads or hardware access are part of this job.

Manual USB upload and monitoring are separate hardware operations. Defaults are
COM4, 115200-baud upload/monitor, with monitor DTR/RTS disabled. Find the actual
port with `pio device list`; replace COM4 in these per-command overrides without
editing tracked configuration:

```powershell
pio run -e usb -t upload --upload-port COM4
pio device monitor -e usb --port COM4 --baud 115200
```

Manual OTA requires an initial firmware installation with the same partition
layout, configured Wi-Fi and OTA authentication, a reachable board and the
matching upload password. The wrapper resolves the host, checks the private
hash, reads `/stats`, requires `chip_model="ESP32-C3"` and `ota_enabled=true`,
and verifies the binary fits `next_ota_slot_size` before calling `espota`.
Provide the password using a private prompt rather than a command-line literal:

```powershell
$otaSecret = Read-Host 'OTA password' -AsSecureString
$env:ESP32_OTA_PASSWORD = [System.Net.NetworkCredential]::new('', $otaSecret).Password
try {
    pio run -e ota -t upload
} finally {
    Remove-Item Env:ESP32_OTA_PASSWORD -ErrorAction SilentlyContinue
    $otaSecret = $null
}
```

`ESP32_OTA_HOST` optionally overrides `esp32-c3.local` for that upload process;
the old `ESP32_OTA_IP` variable is not read. These environment variables are not
required for builds, and `.env` files are not automatically loaded by this wrapper.

## Known limitations

- Firmware builds do not establish physical MQTT or sensor operation. See the
  [deployment report](../DATN_DEPLOYMENT_REPORT.md) for actual hardware evidence
  and outstanding integration requirements.
- Hardware wiring, sensor calibration, INA219 accuracy, button/display behavior
  and USB/OTA uploads require board testing. Successful builds and host tests do
  not establish hardware readiness.
- BME280, AHT2x and ENS160 initialize at boot; a missing or failed initial device
  is not automatically reinitialized. A disconnected OLED also remains disabled
  until reinitialization/reboot. INA219 retries its measurement setup every
  scheduled sample. A BMP280 is not a supported substitute for BME280 humidity.
- HTTP is unauthenticated and unencrypted. There is no remote provisioning,
  historical data store or energy accumulator. Local credentials and network
  reachability are required for network/hardware checks.

INA219 references: [TI datasheet, sections 8.5 and 8.6](https://www.ti.com/lit/ds/symlink/ina219.pdf)
and [Adafruit load wiring](https://learn.adafruit.com/adafruit-ina219-current-sensor-breakout/wiring).
