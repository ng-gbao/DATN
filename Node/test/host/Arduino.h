#pragma once

// Minimal host adapter for exercising the production power monitor with fake I2C.
#include <cstddef>
#include <cstdint>
#include <cstdarg>
#include <cstdio>
#include <string>

uint32_t millis();

struct HostSerial {
    std::string output;
    void printf(const char *format, ...) {
        char text[1024];
        va_list args;
        va_start(args, format);
        std::vsnprintf(text, sizeof(text), format, args);
        va_end(args);
        output += text;
    }
    void print(const char *text) { output += text; }
    void print(float number, int digits) { printf("%.*f", digits, double(number)); }
    void println(char value) { output += value; output += '\n'; }
};

extern HostSerial Serial;
