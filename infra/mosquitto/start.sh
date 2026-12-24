#!/bin/sh
# The image has no setting for a password, so its file is written here at each start. The defaults are the ones of
# services/api/sinchai_api/settings.py, for a developer's machine.
set -eu
umask 077
mosquitto_passwd -b -c /mosquitto/passwd "${MQTT_USER:-sinchai}" "${MQTT_PASSWORD:-dev-only-password}"
chown mosquitto:mosquitto /mosquitto/passwd
exec mosquitto -c /mosquitto/config/mosquitto.conf
