# Dependency and API notes (no invented versions)

This project deliberately avoids hardcoding package versions. On a fresh board
or PC, install from your distro/pip index, then run `eduvision doctor` to see
what is actually available. Record verified versions here before field use.

## APIs checked against upstream docs on 2026-11-22

| Component | Documented usage | Source |
| --- | --- | --- |
| RKNN-Toolkit2 (PC) | `RKNN(verbose=False)`, `config(mean_values, std_values, target_platform)`, `load_onnx`, `build(do_quantization, dataset)`, `export_rknn`, `release` | `airockchip/rknn-toolkit2` README; `airockchip/rknn_model_zoo/examples/yolo11/python/convert.py` |
| RKNN Model Zoo YOLO11 ONNX | Optimised graph removes postprocess/DFL and adds score-sum branch; RK3566 INT8 benchmark listed | `rknn_model_zoo/examples/yolo11/README.md` |
| Ultralytics export | `YOLO(weights).export(format="onnx", imgsz=640)` | `ultralytics/ultralytics/docs/en/modes/export.md` |
| Piper TTS CLI | `python3 -m piper -m VOICE -f out.wav -- "text"`; voices via `python3 -m piper.download_voices` | `OHF-Voice/piper1-gpl/docs/CLI.md` |
| MMS-TTS | `VitsModel.from_pretrained(...)`, `AutoTokenizer.from_pretrained(...)`, `model(**inputs).waveform` | `huggingface.co/facebook/mms-tts-eng` model card (states Transformers >= 4.33) |
| Argos Translate | `argostranslate.translate.translate(text, from_code, to_code)`; CLI `argos-translate --from-lang en --to-lang de "..."` | `argosopentech/argos-translate` README |
| Lingua | `LanguageDetectorBuilder.from_iso_codes_639_1(...).build()`, `detect_language_of(text)`, `IsoCode639_1.EN` | `pemistahl/lingua-py` README. README states v2.2.0 requires Python >= 3.12; 1.x pure-Python branch exists for older Python. Our code falls back to script heuristics if import fails. |
| eSpeak-NG | CLI `espeak-ng -v VOICE -w out.wav "text"` | standard eSpeak-NG CLI; verify `espeak-ng --help` on your image |
| VL53L1X | I2C sensor, default address commonly `0x29`; exact driver API depends on the library you install | ST/STM32duino VL53L1X README; confirm with `i2cdetect` on your board |

## Known uncertainty (must be resolved on real hardware)

- Radxa Zero 3W 40-pin header line numbers and `/dev/i2c-*` bus number.
- Pi 5 `gpiochip` naming underneath gpiozero (gpiozero handles this, but verify).
- `ncnn` Python binding API and blob names for the converted model.
- RKNN Runtime Lite2 version-specific arguments (`inference` vs `run`, `init_runtime` options).
- Charging module telemetry: your BQ25895/IP5306 module has **no** verified
  fuel gauge path yet, so battery percentage is an estimate, not a measurement.
