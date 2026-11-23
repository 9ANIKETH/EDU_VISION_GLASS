#!/usr/bin/env bash
# Radxa Zero 3W (RK3566) scaffold setup for Eduvision Glass.
# STATUS: SCAFFOLD ONLY — camera, GPIO lines, I2C bus and RKNN runtime are UNVERIFIED.
# Do not assume pin numbers. Confirm from your board's schematic/pinout first.
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/eduvision}"
SERVICE_USER="${SERVICE_USER:-radxa}"
FORCE=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
else
  SUDO="${SUDO:-sudo}"
fi
run_sudo() {
  if [ -n "$SUDO" ]; then "$SUDO" "$@"; else "$@"; fi
}

echo "== Eduvision Glass: Radxa Zero 3W scaffold setup =="
if [ -r /proc/device-tree/compatible ]; then
  compatible="$(tr '\000' ' ' < /proc/device-tree/compatible)"
  echo "Detected compatible: $compatible"
  case "$compatible" in
    *rk3566*|*radxa*) ;;
    *)
      if [ "$FORCE" -eq 1 ]; then
        echo "WARNING: not an rk3566/radxa board, continuing due to --force."
      else
        echo "ERROR: this script targets Radxa Zero 3W / RK3566. Use --force to override." >&2
        exit 1
      fi
      ;;
  esac
else
  echo "WARNING: cannot read /proc/device-tree/compatible."
fi

if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  echo "ERROR: service user '$SERVICE_USER' does not exist. Set SERVICE_USER correctly." >&2
  exit 1
fi
if [ ! -d "$INSTALL_DIR/.git" ] && [ ! -f "$INSTALL_DIR/pyproject.toml" ]; then
  echo "ERROR: copy this repository to $INSTALL_DIR before running setup." >&2
  exit 1
fi

echo
echo "!!!! UNVERIFIED HARDWARE AREAS — you must resolve these yourself !!!!"
echo "  * CSI/USB camera device path (config camera.device); run: v4l2-ctl --list-devices"
echo "  * GPIO chip + line numbers (config gpio.radxa_chip / radxa_button_line)"
echo "  * I2C bus for VL53L1X (config i2c.bus); run: i2cdetect -l, then i2cdetect -y <bus>"
echo "  * RKNN Runtime Lite2 installation — follow YOUR toolkit version's vendor docs."
echo "    This script does NOT install it, because package names/versions differ by release."
echo

echo "-- Installing base OS packages --"
run_sudo apt-get update
run_sudo apt-get install -y \
  python3 python3-venv python3-pip python3-opencv python3-numpy \
  tesseract-ocr tesseract-ocr-eng \
  alsa-utils espeak-ng i2c-tools v4l-utils libgpiod-tools

echo "-- Creating directories and restricting config/log permissions --"
run_sudo mkdir -p /etc/eduvision /var/log/eduvision /var/lib/eduvision "$INSTALL_DIR/models/piper"
run_sudo chown -R "$SERVICE_USER":"$SERVICE_USER" \
  /etc/eduvision /var/log/eduvision /var/lib/eduvision "$INSTALL_DIR"
run_sudo chmod 700 /etc/eduvision /var/log/eduvision /var/lib/eduvision

echo "-- Creating Python virtual environment --"
python3 -m venv --system-site-packages "$INSTALL_DIR/.venv"
# shellcheck disable=SC1090
source "$INSTALL_DIR/.venv/bin/activate"
python -m pip install -e "$INSTALL_DIR"

echo
echo "== Next steps =="
echo "  1. Install RKNN Runtime Lite2 per your vendor docs; verify with:"
echo "       .venv/bin/python -c 'from rknnlite.api import RKNNLite; print(\"ok\")'"
echo "  2. Copy config: sudo cp config/example_user.json /etc/eduvision/config.json"
echo "  3. Optional env: cp .env.example .env && chmod 600 .env (fill only needed EDUVISION_* values)."
echo "  4. Fill in radxa_chip / radxa_button_line / camera.device / i2c.bus after checking hardware."
echo "  5. Run: cd $INSTALL_DIR && .venv/bin/eduvision doctor"
echo "  6. Convert the model on a PC following docs/RKNN_CONVERSION.md."
echo
echo "SAFETY: brand Li-Po with protection circuit only. Not a white cane replacement."
