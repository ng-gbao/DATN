#!/bin/sh
set -eu
# Datasource provisioning expands environment variables, not __FILE settings.
# This read-only, bucket-scoped token stays inside the container, never in YAML.
INFLUX_GRAFANA_TOKEN="$(cat /tokens/grafana/token)"
export INFLUX_GRAFANA_TOKEN
exec /run.sh
