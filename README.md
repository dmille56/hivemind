# HiveMind

HiveMind is a tmux sidebar controller for Pi coding agents.

It manages agent tabs, shows status indicators, plays sounds, and renders an embedded milli terminal in the sidebar, with a fallback ASCII panel when milli is unavailable.

## Features

- tmux sidebar with tabs
- Pi RPC agent per tab
- status indicators for busy, idle, new, stale, requesting permissions, and error states
- keybindings for tab management and sidebar toggling
- profile-based sounds and animation assets for the sidebar panel
- optional background music
- per-tab model, session, and last-event metadata in the sidebar

## Requirements

- Python 3.13+
- `tmux` 3.6+
- `pi` on your `PATH`
- `milli` on your `PATH` for the rich sidebar panel, or a configured `milli_binary` override
- optional audio player: `mpv`, `ffplay`, `paplay`, or `aplay`

## Install

### Option 1: Python

```bash
python -m pip install -e .
```

### Option 2: Nix

```bash
nix develop
```

To run the packaged app from Nix:

```bash
nix run .#hivemind -- sidebar
```

## Configuration

Copy the example config:

```bash
cp hivemind.example.toml hivemind.toml
```

The default config uses:

- `.hivemind/` for local runtime state
- `.pi-agent/` for Pi agent state
- `assets/animations/ai_genie.milli` for the rich sidebar animation; the sidebar falls back to the existing ASCII/JSON animation path when milli is missing

### Sidebar Theme

The sidebar UI is curses-based and can be themed with one of the built-in palettes.

Edit `hivemind.toml` and set:

```toml
sidebar_theme = "default"        # or "solarized-dark" / "dracula"
```

## Usage

### Start the sidebar

```bash
hivemind sidebar
```

### Toggle the tmux sidebar

```bash
hivemind tmux toggle
```

### Create / manage tabs

```bash
hivemind ctl new
hivemind ctl next
hivemind ctl prev
hivemind ctl select 0
hivemind ctl delete
```

### Generate tmux bindings

```bash
hivemind tmux config tmux/hivemind.tmux
```

Then source it from your tmux config:

```tmux
source-file ~/path/to/HiveMind/tmux/hivemind.tmux
```

The tmux bindings fall back to `nix run` if `hivemind` is not on `PATH`, which helps when tmux was started before `nix develop`.

## Keybindings

HiveMind uses a two-step tmux flow:

1. Press your tmux prefix.
2. Press `h` to enter the HiveMind key table.
3. Press one more key for the action.

Bindings:

- `prefix + h`, then `h`: toggle the sidebar
- `prefix + h`, then `n`: create a new tab
- `prefix + h`, then `x`: delete the current tab
- `prefix + h`, then `,`: previous tab
- `prefix + h`, then `.`: next tab
- `prefix + h`, then `1` through `9`: select tab 1 through 9
- `prefix + h`, then `?`: show the hint overlay
- `prefix + h`, then `m`: toggle background music
- `prefix + h`, then `s`: stop background music
- `prefix + h`, then `M`: mute or unmute sounds
- `prefix + h`, then `q` or `Escape`: leave the HiveMind table

Opening the sidebar with `prefix + h`, then `h` also flashes the hint overlay for a few seconds.

If you want, you can also regenerate the tmux binding file with:

```bash
hivemind tmux config tmux/hivemind.tmux
```

## Development

### Python workflow

```bash
python -m unittest discover -s tests
python -m compileall hivemind tests
```

### Nix workflow

```bash
nix develop
```

Inside the shell, the repo sets `PI_CODING_AGENT_DIR=.pi-agent` automatically.

## Project layout

```text
hivemind/            Python package
assets/              Animation assets
tmux/                tmux binding file
tests/               Unit tests
```

## Status

This repo currently contains the MVP scaffold:

- daemon and tab state management
- curses sidebar renderer with embedded terminal playback
- tmux control helpers
- sound hooks
- milli-backed sidebar animation with ASCII fallback

The next major step is deeper Pi event streaming and richer sidebar interactivity.
