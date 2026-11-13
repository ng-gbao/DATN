#!/bin/sh
set -eu
# Compose file secrets cannot set per-user ownership on all Docker platforms.
# Copy private broker material into a private runtime directory before dropping uid.
umask 077
mkdir -p /tmp/mqtt-private
cp /run/secrets/mqtt_passwords /tmp/mqtt-private/passwords
cp /run/secrets/broker.key /tmp/mqtt-private/broker.key
cp /mosquitto/config/acl /tmp/mqtt-private/acl
chmod 600 /tmp/mqtt-private/*
chown -R mosquitto:mosquitto /tmp/mqtt-private /mosquitto/data
exec /usr/sbin/mosquitto -c /mosquitto/config/mosquitto.conf
