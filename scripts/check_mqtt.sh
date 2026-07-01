#!/bin/sh
set -eu

mosquitto_sub -h "${MQTT_HOST:-127.0.0.1}" -t "#" -v

