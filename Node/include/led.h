#pragma once

namespace LED {

// Defaults to the DevKitM-1 onboard WS2812 on GPIO8; configured in i2c.h.
void begin();
void update();

// Called by ArduinoOTA callbacks (from the main Arduino task).
void setOTAActive();
void setOTAResult(bool success);

} // namespace LED
