# coffee

A lightweight macOS keep-awake utility that nudges your cursor periodically to prevent the system from going idle.

## How it works

Every N seconds (default 60), `coffee` moves the mouse cursor by a tiny amount (default 1 pixel) and then reverses direction on the next cycle. This keeps macOS from triggering sleep, screen lock, or setting your messaging apps to "Away".

It **only** uses the macOS CoreGraphics API — no network calls, no telemetry, no background daemons.

## Requirements

- macOS 12+ (works on Apple Silicon and Intel)
- Python 3.9+
- `pyobjc-framework-Quartz` (for CoreGraphics cursor control)

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

```bash
source .venv/bin/activate

# Default: nudge 1px every 60 seconds
python coffee.py

# Custom: nudge 2px every 30 seconds with verbose logging
python coffee.py -i 30 -p 2 -v

# Or run as a module
python -m coffee --interval 45 --verbose
```

Press `Ctrl+C` to stop.

## Granting Accessibility Access

macOS requires explicit permission for apps to move the cursor. On first run, you may need to:

1. Open **System Settings → Privacy & Security → Accessibility**
2. Add your terminal app (Terminal.app, iTerm2, etc.) to the allowed list

## Options

| Flag | Description | Default |
|------|-------------|---------|
| `-i`, `--interval` | Seconds between nudges | 60 |
| `-p`, `--pixels` | Pixels to move per nudge | 1 |
| `-v`, `--verbose` | Print each nudge to stdout | off |

## Testing

```bash
source .venv/bin/activate
pytest test_coffee.py -v
```

Tests use a fake cursor backend, so they run without Accessibility permissions and without moving the real cursor.