#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include "telemetry_fields.h"

namespace Telemetry {
constexpr size_t maxPayload = 2048;
constexpr uint32_t expiryMs = 90000;
struct Snapshot {
    double values[fieldCount] = {};
    bool present[4] = {}, available[4] = {};
    uint32_t environmentAt = 0, powerAt = 0;
    uint8_t ensStatus = 255;
    bool powerOutOfRange = false;
};
struct Packet {
    char bytes[maxPayload + 1] = {};
    size_t length = 0;
    uint32_t captured = 0;
};
inline bool deviceValid(const char* id) {
    return std::strcmp(id, "node_01") == 0 || std::strcmp(id, "node_02") == 0;
}
inline void uuid4(const uint8_t random[16], char (&out)[37]) {
    uint8_t r[16]; std::memcpy(r, random, 16);
    r[6] = (r[6] & 15) | 64; r[8] = (r[8] & 63) | 128;
    std::snprintf(out, sizeof(out), "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
        r[0],r[1],r[2],r[3],r[4],r[5],r[6],r[7],r[8],r[9],r[10],r[11],r[12],r[13],r[14],r[15]);
}
inline bool utc(uint64_t epochMs, char (&out)[25]) {
    if (epochMs < 1704067200000ULL || epochMs >= 4102444800000ULL) return false;
    time_t seconds = epochMs / 1000;
    tm result{};
    if (!gmtime_r(&seconds, &result)) return false;
    char base[21];
    if (!std::strftime(base, sizeof(base), "%Y-%m-%dT%H:%M:%S", &result)) return false;
    return std::snprintf(out, sizeof(out), "%s.%03uZ", base, unsigned(epochMs % 1000)) == 24;
}
inline bool fresh(uint32_t now, uint32_t at, uint32_t budget) {
    return at != 0 && uint32_t(now - at) <= budget;
}
inline bool build(const Snapshot& sample, const char* device, const char* uuid,
                  uint64_t epochMs, bool synchronized, uint32_t now, Packet& packet,
                  size_t capacity = maxPayload + 1) {
    packet = Packet{};
    char stamp[25];
    if (!synchronized || !deviceValid(device) || !utc(epochMs, stamp) || capacity > sizeof(packet.bytes)) return false;
    int size = std::snprintf(packet.bytes, capacity,
        "{\"device_id\":\"%s\",\"message_id\":\"%s\",\"timestamp\":\"%s\",\"measurements\":{", device, uuid, stamp);
    if (size < 0 || size_t(size) >= capacity) return false;
    size_t used = size; unsigned count = 0;
    for (unsigned i = 0; i < fieldCount; ++i) {
        const Field& f = fields[i]; double value = sample.values[i];
        bool age = f.group == 3 ? fresh(now, sample.powerAt, 2000) : fresh(now, sample.environmentAt, 6000);
        if (!age || !sample.present[f.group] || !sample.available[f.group] ||
            (f.group == 2 && sample.ensStatus != 0) || (f.group == 3 && sample.powerOutOfRange) ||
            (std::strcmp(device, "node_02") == 0 && f.group != 2) || !std::isfinite(value) ||
            (f.lowExclusive ? value <= f.low : value < f.low) ||
            (f.highExclusive ? value >= f.high : value > f.high) ||
            (f.integral && std::floor(value) != value)) continue;
        size = std::snprintf(packet.bytes + used, capacity - used, "%s\"%s\":%.9g", count ? "," : "", f.name, value);
        if (size < 0 || size_t(size) >= capacity - used) return false;
        used += size; ++count;
    }
    if (!count || capacity - used < 3) return false;
    std::memcpy(packet.bytes + used, "}}", 3);
    packet.length = used + 2; packet.captured = now;
    return packet.length <= maxPayload;
}
class Queue {
    Packet data[2]; unsigned head = 0, count = 0;
public:
    bool push(const Packet& packet) {
        if (count == 2 || !packet.length || packet.length > maxPayload) return false;
        data[(head + count++) % 2] = packet; return true;
    }
    bool peek(Packet& out) const { if (!count) return false; out = data[head]; return true; }
    void pop() { if (count) { head = (head + 1) % 2; --count; } }
    unsigned size() const { return count; }
};
class Backoff {
    uint32_t next = 0, delay = 1000; bool scheduled = false;
public:
    bool due(uint32_t now) const { return !scheduled || int32_t(now - next) >= 0; }
    void failed(uint32_t now) { next = now + delay; scheduled = true; delay = delay < 16000 ? delay * 2 : 16000; }
    void success() { scheduled = false; delay = 1000; }
};
} // namespace Telemetry
