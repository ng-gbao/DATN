# ESP32-C3 firmware

Arduino/PlatformIO firmware with Wi-Fi, authenticated OTA, BME280, AHT2x, ENS160,
SSD1306, INA219 and a page switch. GPIOs: SDA 0, SCL 1, active-HIGH switch 10; onboard RGB LED 8.
Connect the tactile page switch between GPIO10 and 3.3 V; an internal pull-down keeps it LOW when released.
Pins and calibration are configured in `include/i2c.h`.
Calibrated temperatures apply offsets of -2.0 C for BME280 and -4.0 C for AHT2x.

The configured ESP32-C3-DevKitM-1 uses one WS2812 on GPIO8 at brightness 20/255,
with the same status patterns as the ESP32-S3 OTA project:

| State | LED behavior |
| --- | --- |
| Connecting to Wi-Fi | Yellow blink, 500 ms per phase |
| Online | Solid green |
| Disconnected after being online | Red blink, 350 ms per phase |
| OTA uploading | Blue blink, 250 ms per phase |
| OTA success | Cyan briefly before reboot |
| OTA failure | Magenta for 2 seconds |

Keep `include/secrets.h` private. Wi-Fi settings and the firmware OTA password
hash are local to this C3 project. `ESP32_OTA_PASSWORD` must match the stored hash.
The board uses DHCP. OTA uploads target the mDNS hostname `esp32-c3.local`, which
is resolved to the current IPv4 address on each upload. The running firmware
already advertises this name through `ArduinoOTA.setHostname(OTA_HOSTNAME)`;
the default `OTA_HOSTNAME` is `esp32-c3`. No USB cable or fixed IP is required
for OTA after the initial firmware installation. Keep the PC and board on the
same LAN with mDNS multicast allowed.
`ESP32_OTA_HOST` optionally overrides the target hostname; it replaces the old
`ESP32_OTA_IP` override. If `OTA_HOSTNAME` is changed, update the `.local` hostname
in `upload_port` to match. System and sensor data are also available at
`http://esp32-c3.local/stats`.

Build: `pio run -e usb -e ota`. USB upload: `pio run -e usb -t upload` (COM4).
Wi-Fi upload: `pio run -e ota -t upload`. Serial monitor: 115200 baud.
Both environments use the same 4 MB partition layout with two 1,966,080-byte slots.

## Combined sensor and OLED power measurement

The INA219 measures the total current in one shared supply rail. Wire the sensor
boards (BME280 and ENS160/AHT2x) and OLED in parallel **after** its shunt:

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

Remove the direct 3.3 V feed to the measured rail so current must pass through
VIN+ and VIN-. VIN- feeds the loads' positive supply pins; it is not ground.
Power the ESP32-C3 and INA219 VCC upstream of the shunt to exclude their own
consumption. Any additional load on the measured rail is also included. The
devices share the same voltage; their currents add together. One INA219 cannot
separate individual device currents.

`include/power_monitor.h` defines the reading and public interface;
`src/power_monitor.cpp` owns INA219 register access and sampling. It reuses the
checked I2C helpers without another library or a second `Wire.begin()` call.
The address and resistor value are configured alongside the board settings in
`include/i2c.h`: `C3_INA219_ADDRESS=0x40`, `C3_INA219_SHUNT_OHMS=0.1f`.
The resistor marked **R100** is 0.1 ohm; change the setting if your module uses
a different shunt or a measured calibration value.

Sampling starts once per second, with 64 averages per ADC channel (about 68 ms
combined). Conversion waiting is cooperative so the main loop can continue
handling Wi-Fi, OTA, sensors and the page button. The configured ranges are
0 to below 16 V and +/-40 mV across the shunt (below +/-400 mA with R100).
Saturated readings, missing devices, I2C failures and conversion timeouts are
reported as unavailable instead of zero. The next scheduled sample retries
automatically. An absent monitor does not stop the other devices.

Reported values:

| Value | Meaning |
| --- | --- |
| Load voltage (V) | VIN- relative to GND: voltage delivered to the shared load rail |
| Supply voltage (V) | VIN+ relative to GND: load voltage plus shunt drop |
| Current (mA) | Combined load current, calculated as shunt mV / shunt ohms |
| Power (mW) | Load voltage multiplied by total current |
| Shunt voltage (mV) | VIN+ minus VIN-; negative current indicates reverse flow |

Current and power are calculated from the raw voltage measurements; the INA219
hardware current/power registers are not used. These are periodic averaged DC
readings, not peak-current or energy measurements. Validate accuracy against a
multimeter; a successful I2C scan alone does not verify load wiring or calibration.

Readings appear in serial output at 115200 baud, OLED page **3/3**, and the
`power` object in `GET /stats`. Invalid numeric fields are JSON `null` with
`available=false`. The button cycles Sensors -> Network -> Power -> Sensors.
Serial commands: `i` scans I2C; `d` prints diagnostics; `b` toggles button tracing;
`1`, `2`, `3` select the corresponding OLED page.

Build both targets with `pio run -e usb -e ota`. Host tests for scaling, signed
current, errors, recovery and timer rollover run with
`powershell -ExecutionPolicy Bypass -File test/run_power_monitor.ps1` (requires
`g++` on PATH). Upload separately with `pio run -e usb -t upload`.

References: [TI INA219 datasheet, sections 8.5 and 8.6](https://www.ti.com/lit/ds/symlink/ina219.pdf)
and [Adafruit INA219 load wiring](https://learn.adafruit.com/adafruit-ina219-current-sensor-breakout/wiring).
