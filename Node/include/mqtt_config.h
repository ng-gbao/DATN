#pragma once
#include "secrets.h"
#ifndef NODE_MQTT_HOST
#define NODE_MQTT_HOST ""
#endif
#ifndef NODE_MQTT_PASSWORD
#define NODE_MQTT_PASSWORD ""
#endif
#ifndef NODE_MQTT_DEVICE_ID
#define NODE_MQTT_DEVICE_ID "node_01"
#endif
#ifndef NODE_MQTT_PORT
#define NODE_MQTT_PORT 1883
#endif
#ifndef NODE_NTP_SERVER
#define NODE_NTP_SERVER "192.168.50.1"
#endif
#ifndef NODE_UTC_MAX_SYNC_AGE_MS
#define NODE_UTC_MAX_SYNC_AGE_MS 3600000UL
#endif
