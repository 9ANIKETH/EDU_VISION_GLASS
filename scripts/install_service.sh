#!/usr/bin/env bash
# Install the systemd template unit for the given user.
# Usage: sudo bash scripts/install_service.sh pi
#        INSTALL_DIR=/opt/eduvision sudo bash scripts/install_service.sh pi
set -euo pipefail

USERNAME="${1:-}"
if [ -z "$USERNAME" ]; then
  echo "Usage: $0 <service-user>   (e.g. pi, radxa)" >&2
  exit 2
fi
if ! id "$USERNAME" >/dev/null 2>&1; then
  echo "ERROR: service user '$USERNAME' does not exist." >&2
  exit 1
fi
if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
else
  SUDO="${SUDO:-sudo}"
fi
run_sudo() {
  if [ -n "$SUDO" ]; then "$SUDO" "$@"; else "$@"; fi
}

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_SRC="$REPO_DIR/deploy/eduvision@.service"
UNIT_DST="/etc/systemd/system/eduvision@.service"
INSTALL_DIR="${INSTALL_DIR:-/opt/eduvision}"
CONFIG_FILE="/etc/eduvision/config.json"

if [ ! -f "$UNIT_SRC" ]; then
  echo "ERROR: unit file not found: $UNIT_SRC" >&2
  exit 1
fi
if [ ! -x "$INSTALL_DIR/.venv/bin/eduvision" ]; then
  echo "ERROR: $INSTALL_DIR/.venv/bin/eduvision not found. Run setup first." >&2
  exit 1
fi

UNIT_TMP="$(mktemp)"
sed "s#/opt/eduvision#$INSTALL_DIR#g" "$UNIT_SRC" > "$UNIT_TMP"
run_sudo install -m 0644 "$UNIT_TMP" "$UNIT_DST"
rm -f "$UNIT_TMP"

run_sudo mkdir -p /var/log/eduvision /etc/eduvision /var/lib/eduvision
run_sudo chown -R "$USERNAME":"$USERNAME" /var/log/eduvision /var/lib/eduvision /etc/eduvision
run_sudo chmod 700 /var/log/eduvision /etc/eduvision /var/lib/eduvision
if [ -f "$CONFIG_FILE" ]; then
  # This file can contain phone numbers and API keys once SOS is configured.
  run_sudo chown "$USERNAME":"$USERNAME" "$CONFIG_FILE"
  run_sudo chmod 600 "$CONFIG_FILE"
else
  echo "WARNING: $CONFIG_FILE is missing; copy config/example_user.json before starting."
fi

# .env files can hold Twilio/describe secrets. systemd reads them as root.
for ENV_FILE in "$INSTALL_DIR/.env" "/etc/eduvision/env"; do
  if [ -f "$ENV_FILE" ]; then
    run_sudo chown "$USERNAME":"$USERNAME" "$ENV_FILE"
    run_sudo chmod 600 "$ENV_FILE"
  fi
done

run_sudo systemctl daemon-reload
run_sudo systemctl enable "eduvision@${USERNAME}.service"
run_sudo systemctl start "eduvision@${USERNAME}.service"
if run_sudo systemctl is-active --quiet "eduvision@${USERNAME}.service"; then
  echo "Installed $UNIT_DST and eduvision@${USERNAME}.service is active."
else
  echo "ERROR: eduvision@${USERNAME}.service failed to start. Check journalctl." >&2
  exit 1
fi
echo "Check with:  sudo journalctl -u eduvision@${USERNAME}.service -f"
echo "Config and .env may contain secrets; keep them mode 0600. Use journald for logs."
