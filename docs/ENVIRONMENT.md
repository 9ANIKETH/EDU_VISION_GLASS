# Environment and `.env` setup

The project has a dependency-free `.env` loader. It uses only the Python
standard library, so it works on a fresh Debian/Pi OS image before any extra
pip packages are installed.

## Rules

1. **Only `EDUVISION_*` keys are loaded.** Generic variables such as
   `PYTHONPATH` must be set by your shell or systemd unit. This prevents a
   local file from silently changing unrelated system behaviour.
2. **Exported variables win by default.** A variable already present in the
   process environment is not replaced by `.env`. Use
   `eduvision --dotenv-override ...` if you deliberately want the opposite.
3. **Nothing is logged.** Warnings mention a key name or line number, never a
   value. The file must still be treated as secret because it can hold tokens.
4. **Missing files are fine.** A warning is printed only for malformed lines,
   unreadable files or files larger than 64 KiB.

## Precedence (highest first)

| Source | Effect |
| --- | --- |
| Exported `EDUVISION_*` variable | Overrides JSON config and `.env` |
| `.env` value | Overrides JSON config; loses to an exported variable unless `--dotenv-override` |
| `--config` / `EDUVISION_CONFIG` JSON | Merged over defaults |
| `config/default.json` | Built-in defaults |

`--no-env` ignores the JSON override mapping. `--no-dotenv` skips reading a
`.env` file. Both leave already-exported variables available to secret
consumers, which is intentional for systemd/CI.

## Create the local file

```bash
cp .env.example .env
chmod 600 .env
# edit .env with your own values
eduvision --env-file .env doctor
```

PowerShell:

```powershell
Copy-Item .env.example .env
# edit .env with your own values
$env:PYTHONPATH='src'; python -m edu_vision --env-file .env doctor
```

`.env` is gitignored. `.env.example` is tracked and contains placeholders only.

### Where the loader looks

1. `--env-file PATH` when given.
2. `EDUVISION_ENV_FILE` from the process environment (set this in the shell or
   unit, not inside the file itself).
3. `./.env` in the current working directory.
4. `<repo>/.env` next to the source tree.

## Known variables

| Variable | Purpose |
| --- | --- |
| `EDUVISION_CONFIG` | Path to user JSON config override |
| `EDUVISION_ENV_FILE` | Path to a specific `.env` file |
| `EDUVISION_DISABLE_DOTENV` | Set to `1` to skip `.env` loading |
| `EDUVISION_BOARD_BACKEND` | `auto`, `pi5`, `pizero`, `radxa`, `sim` |
| `EDUVISION_CAMERA_DEVICE` | Verified camera device path |
| `EDUVISION_INFERENCE_BACKEND` | `auto`, `rknn`, `ncnn`, `onnxruntime`, `none` |
| `EDUVISION_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `EDUVISION_LOG_DIR` | Writable log directory |
| `EDUVISION_DATA_DIR` | Writable data directory |
| `EDUVISION_BUTTON_PIN` | Verified GPIO pin after wiring check |
| `EDUVISION_VIBRATION_PIN` | Verified GPIO pin after wiring check |
| `EDUVISION_DESCRIBE_ENDPOINT` | Optional online describe endpoint you control |
| `EDUVISION_OUTPUT_LANGUAGE` | Installed output language code, e.g. `en`, `bn`, `hi` |
| `EDUVISION_DESCRIBE_API_KEY` | Optional bearer token for describe endpoint |
| `EDUVISION_TWILIO_ACCOUNT_SID` | Twilio Account SID, only when Twilio provider is enabled |
| `EDUVISION_TWILIO_AUTH_TOKEN` | Twilio Auth Token, only when Twilio provider is enabled |

No phone numbers, emergency numbers, GPS pins, map keys or API endpoints are
provided by the template. Those must come from your own verified configuration
and consent process.

## systemd

The shipped unit already contains:

```ini
EnvironmentFile=-/opt/eduvision/.env
EnvironmentFile=-/etc/eduvision/env
```

The leading `-` means a missing file is ignored. `scripts/install_service.sh`
sets mode `0600` on either file when present. systemd reads them before
dropping privileges; the Python loader also reads `./.env` for interactive CLI
runs from `/opt/eduvision`.

After editing either file:

```bash
sudo chmod 600 /etc/eduvision/env
sudo systemctl daemon-reload
sudo systemctl restart eduvision@pi.service
sudo journalctl -u eduvision@pi.service -f
```

Replace `pi` with your actual service user.

## SOS reminder

SOS stays disabled until explicitly enabled in JSON config and verified in a
supervised drill. A gateway acceptance response is **not** proof of a call
connection or that help has arrived. IP/Wi-Fi location is approximate and can
be wrong by kilometres.

Not a white cane replacement. Obstacle warning from the sensor only.
