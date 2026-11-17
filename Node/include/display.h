
#pragma once

namespace Display {

void begin();
void update();
bool isAvailable();
void printDiagnostics();
void setButtonDiagnostics(bool enabled);
void selectPage(unsigned int page);

} // namespace Display
