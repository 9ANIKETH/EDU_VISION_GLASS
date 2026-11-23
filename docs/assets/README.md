# README media assets

This folder is the single home for README screenshots, GIFs and diagrams.
The checked-in files are **placeholders**, not evidence of real hardware
behaviour. Replace them with your own captures.

## Current files

| File | Use | Recommended size |
| --- | --- | --- |
| `hero.png` | Top-of-README product/hero image | 1600 x 900 |
| `architecture.png` | System/data-flow diagram | 1600 x 900 |
| `hardware-layout.png` | Verified wiring or build photo | 1600 x 900 |
| `screenshots/object-mode.png` | Object naming demo frame | 1280 x 720 |
| `screenshots/text-mode.png` | OCR/read-text demo frame | 1280 x 720 |
| `screenshots/describe-mode.png` | Scene description demo frame | 1280 x 720 |
| `screenshots/sos-flow.png` | SOS countdown/confirmation frame | 1280 x 720 |

## GIF slots

Put short demo GIFs here. The checked-in `.gif` files are **static
placeholders** so the README has no broken links; replace each one with your
recorded animation.

| GIF filename | Shows |
| --- | --- |
| `gifs/object-mode.gif` | 1 press -> objects named |
| `gifs/text-mode.gif` | 2 presses -> text read/translated |
| `gifs/describe-mode.gif` | long press -> scene description |
| `gifs/sos-countdown.gif` | 4 presses -> countdown/cancel, supervised only |
| `gifs/button-map.gif` | 1/2/3/long/4-press feedback |

Example replacement in `README.md`:

```markdown
<!-- before -->
![Object mode](docs/assets/screenshots/object-mode.png)

<!-- after -->
![Object mode](docs/assets/gifs/object-mode.gif)
```

## Capture rules

- Use landscape 16:9 video/GIFs. Keep files small enough for a fast page load.
- Remove or blur faces, phone numbers, addresses, exact locations, API keys and
  any other personal data before committing.
- Do not record a live SOS call or a real emergency number. Use the simulator or
  a supervised dry run, and keep the "not a white cane replacement" warning.
- Label diagrams as **assumed/verified** exactly as the wiring docs do. A clean
  diagram must not make an unverified pin look confirmed.
