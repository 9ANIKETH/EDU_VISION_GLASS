#!/usr/bin/env bash
# Read-only verification helper for the Pi 5 J2 power-button setup.
# Does NOT press anything, change config, or claim hardware verification.
set -uo pipefail

SUDO="${SUDO:-sudo}"
SERVICE_USER="${SERVICE_USER:-pi}"
SERVICE="eduvision@${SERVICE_USER}.service"

echo "== Eduvision Glass: power button check (read-only) =="
echo

if [ -r /proc/device-tree/model ]; then
  model="$(tr -d '\000' < /proc/device-tree/model)"
  echo "Board: $model"
  case "$model" in
    *"Raspberry Pi 5"*) echo "J2 power-button header: expected on this board" ;;
    *) echo "WARNING: not a Pi 5; J2 guidance in docs/POWER_BUTTON.md may not apply" ;;
  esac
else
  echo "WARNING: cannot read /proc/device-tree/model"
fi

echo
echo "-- Firmware status --"
if command -v rpi-eeprom-update >/dev/null 2>&1; then
  "$SUDO" rpi-eeprom-update || true
else
  echo "rpi-eeprom-update not installed; install rpi-eeprom or skip if not on Pi OS"
fi

echo
echo "-- Service state --"
if command -v systemctl >/dev/null 2>&1; then
  systemctl status "$SERVICE" --no-pager --lines=0 || true
else
  echo "systemctl not available"
fi

echo
echo "-- Last 5 service log lines --"
if command -v journalctl >/dev/null 2>&1; then
  "$SUDO" journalctl -u "$SERVICE" -n 5 --no-pager || true
else
  echo "journalctl not available"
fi

echo
echo "-- Manual tests still required (this script cannot press the button) --"
echo "  1. Briefly press the separate J2 button -> journalctl should show"
echo "     'Shutdown signal 15 received' then 'Eduvision Glass stopped'."
echo "  2. Press it again after halt -> board boots, service returns to active."
echo "  3. Press the MODE button -> object mode must still work independently."
echo
echo "Docs: docs/POWER_BUTTON.md | Safety: docs/SAFETY.md"
