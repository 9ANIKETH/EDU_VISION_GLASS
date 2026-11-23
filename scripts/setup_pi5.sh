#!/usr/bin/env bash
# Raspberry Pi 5 setup for Eduvision Glass.
# STATUS: not yet hardware-verified. Review every step before running on your board.
# Nothing here enables a pin/pairing silently. Interfaces are left to you via raspi-config.
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/eduvision}"
SERVICE_USER="${SERVICE_USER:-pi}"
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

echo "== Eduvision Glass: Raspberry Pi 5 setup =="
if [ -r /proc/device-tree/model ]; then
  model="$(tr -d '\000' < /proc/device-tree/model)"
  echo "Detected board: $model"
  case "$model" in
    *"Raspberry Pi 5"*) ;;
    *)
      if [ "$FORCE" -eq 1 ]; then
        echo "WARNING: not a Pi 5, continuing because --force was given."
      else
        echo "ERROR: this script targets Raspberry Pi 5. Use --force to override." >&2
        exit 1
      fi
      ;;
  esac
else
  echo "WARNING: cannot read /proc/device-tree/model; cannot verify board."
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
echo "-- Manual steps you must do yourself (not automated, to avoid wrong assumptions) --"
echo "  1. sudo raspi-config -> Interface Options -> enable I2C (needed for VL53L1X)."
echo "  2. Enable the CSI camera for your OS release (Bookworm uses libcamera; verify)."
echo "  3. Confirm the IMX708 cable/orientation and that 'libcamera-hello' sees a camera."
echo "  4. Check the I2C address: i2cdetect -y 1  (default expected 0x29)."
echo

echo "-- Installing OS packages --"
run_sudo apt-get update
# Package names below are standard on Raspberry Pi OS; if any is unavailable on
# your release, check with 'apt-cache search' rather than guessing alternatives.
run_sudo apt-get install -y \
  python3 python3-venv python3-pip \
  python3-picamera2 python3-gpiozero python3-opencv \
  python3-numpy \
  tesseract-ocr tesseract-ocr-eng \
  alsa-utils espeak-ng i2c-tools

echo "-- Optional language packs (install only those you need) --"
echo "  sudo apt-get install -y tesseract-ocr-ben tesseract-ocr-hin"
echo "  (Bangla = ben, Hindi = hin; verify with 'tesseract --list-langs')"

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
echo "  1. Copy your config: sudo cp config/example_user.json /etc/eduvision/config.json"
echo "  2. Optional env: cp .env.example .env && chmod 600 .env (fill only needed EDUVISION_* values)."
echo "  3. Edit pins/device path only after verifying your wiring; chmod 600 the config."
echo "  4. Run: cd $INSTALL_DIR && .venv/bin/eduvision doctor --camera-test"
echo "  5. Install the service: sudo bash scripts/install_service.sh $SERVICE_USER"
echo "  6. See docs/BLIND_USER_TEST_CHECKLIST.md before any real-world trial."
echo
echo "SAFETY: Use a brand Li-Po pack with a protection circuit (PCM)."
echo "This project is not a white cane replacement. Obstacle alerts come from the ToF sensor only."
