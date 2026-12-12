# ESP32-C3 Node firmware

Firmware **v1.3.0** targets the **ESP32-C3-DevKitM-1** with a 160 MHz CPU and
4 MB flash, using Arduino and PlatformIO. It reads BME280 temperature, humidity
and pressure; AHT2x temperature and humidity; ENS160 air-quality data; and INA219
voltage, combined load current and power. A 128x64 SSD1306 OLED shows Sensors,
Network and Power pages, selected by a button. The onboard RGB LED indicates
Wi-Fi and OTA status.

The firmware supports Wi-Fi station mode, a local HTTP status API and
password-authenticated ArduinoOTA updates. Core sensor telemetry uses authenticated
MQTT 3.1.1/QoS 1 to the Raspberry Pi, which forwards over verified TLS to the Server.
Build verification and physical deployment results are recorded separately in the
[deployment report](../DATN_DEPLOYMENT_REPORT.md).

## Architecture and files

The Arduino `setup()` initializes the modules, and `loop()` cooperatively updates
network services, sensors, power measurements, display/button, I2C scanning and
the status LED. Sensor conversion waits span loop iterations.

| Path | Responsibility |
| --- | --- |
| [`src/main.cpp`](src/main.cpp) | Firmware version, initialization, loop and serial command dispatch |
| [`src/i2c.cpp`](src/i2c.cpp) | Shared I2C bus, checked transfers and cooperative device scan |
| [`src/sensors.cpp`](src/sensors.cpp) | BME280/AHT2x sampling, temperature offsets and ENS160 compensation/readings |
| [`src/power_monitor.cpp`](src/power_monitor.cpp) | INA219 register access and periodic shared-rail measurements |
| [`src/display.cpp`](src/display.cpp) | OLED pages, button debounce and display diagnostics |
| [`src/led.cpp`](src/led.cpp) | Wi-Fi and OTA LED patterns |
| [`src/ota.cpp`](src/ota.cpp) | Wi-Fi connection/reconnection, HTTP handlers and authenticated OTA |
| [`src/telemetry.cpp`](src/telemetry.cpp) | Core sensor snapshots, local SNTP, UUIDv4 and bounded QoS 1 publishing |
| [`include/`](include/) | Module interfaces; [`i2c.h`](include/i2c.h) holds board pins, offsets and shunt settings |
| [`include/secrets.example.h`](include/secrets.example.h) | Safe template for the ignored local `include/secrets.h` |
| [`platformio.ini`](platformio.ini), [`partitions.csv`](partitions.csv) | Build environments, dependencies and dual-slot OTA flash layout |
| [`test/`](test/) | INA219 host tests and PowerShell runner |

## Configure and build

Run commands from `Node/`. Install PlatformIO Core and make `pio` available on
PATH. PlatformIO resolves the libraries listed in `platformio.ini`. Host tests
also require `g++` on PATH; they do not require a connected board.

Create the private header only when it is absent:

```powershell
if (-not (Test-Path -LiteralPath include/secrets.h)) {
    Copy-Item -LiteralPath include/secrets.example.h -Destination include/secrets.h
}
```

The template defines the Wi-Fi, OTA and MQTT macros. Empty credentials allow builds
with those services disabled. For hardware use, edit only the ignored local
header; see [private configuration and OTA requirements](C3_firmware.md#private-configuration).

```powershell
pio run -e usb
pio run -e ota
.\test\run_power_monitor.ps1
```

`usb` uses `esptool` and defaults to COM4 for uploads; `ota` uses `espota` and
defaults to `esp32-c3.local`. Both compile the same firmware and partition layout.
The commands above only build and run host tests. The host runner checks 15
scenarios at each of two shunt values, for **30 cases**.

The [Node CI workflow](../.github/workflows/node-ci.yml) runs both builds and all
30 host cases on Ubuntu 24.04 for relevant pull requests, pushes to `main` and
manual dispatches. It uses empty credentials from the safe example, never a
device's private configuration. The same test runner supports Windows PowerShell
and PowerShell (`pwsh`) on Linux with `g++` on PATH.

See [builds, serial ports and manual uploads](C3_firmware.md#builds-serial-ports-and-manual-uploads)
for managed-Core selection, COM4 overrides and separate upload procedures.

## Local operation

Configure the existing `hikari` Wi-Fi credentials and the existing `node_01`
MQTT password in the private header and rebuild. MQTT username and device ID
must both be `node_01` for this mixed-sensor assembly. The board uses DHCP and
publishes to `192.168.50.1:1883`, topic `node/node_01/data`, every 10 seconds.
It waits for synchronized UTC from the Pi's NTP listener at `192.168.50.1:123`;
no Node Internet route or DNS is required. Stale or invalid physical readings
are omitted, and an empty snapshot is skipped. Serial reports queued UUIDs and
broker PUBACKs; confirm database storage separately. While connected, it also
serves HTTP on port 80:

- `GET /`: plain-text firmware identification and the status route.
- `GET /stats`: JSON system, Wi-Fi, OTA partition, sensor, power and display status.

Use `http://<device-ip>/stats`, with the IP from serial output or the Network OLED
page. When authenticated OTA starts mDNS, the default hostname also supports
`http://esp32-c3.local/stats`. HTTP has no authentication or TLS.

See [`C3_firmware.md`](C3_firmware.md) for wiring, library versions, sampling and
calibration, the complete HTTP field reference, serial diagnostics, INA219
measurement limitations and MQTT behavior.
