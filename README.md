# HiveMind

HiveMind is a tmux sidebar controller for Pi coding agents.

It manages agent tabs, tracks daemon state, shows status indicators, plays sounds, and renders a sidebar panel with milli when available.

## Features

- tmux sidebar with tab switching and hints
- daemon-backed control socket
- Pi RPC agent per tab
- status indicators for busy, idle, new, stale, requesting permissions, and error states
- profile-based sounds and animation assets
- optional background music plus separate sound/music controls
- per-tab model, session, and last-event metadata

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
- `assets/animations/ai_genie.milli` for the rich sidebar animation
- `sidebar_theme = "default"` for the curses UI

Useful config keys:

- `milli_binary` to override the `milli` executable
- `sidebar_width` to change the sidebar width
- `stale_after_seconds` to tune stale detection
- global `music_enabled`, `music_volume`, and `music_path`
- per-profile `sounds_enabled`, `sounds_volume`, `animation_path`, and sound overrides
- `mp3` and `ogg` assets are fine for sounds and music
- `permission_request_sound` for permission prompts / approval requests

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

This starts the detached daemon if needed, then opens the sidebar.

### Toggle the tmux sidebar

```bash
hivemind tmux toggle
```

### Inspect or control tabs

```bash
hivemind ctl state
hivemind ctl new
hivemind ctl next
hivemind ctl prev
hivemind ctl select 0
hivemind ctl delete
```

Other useful controls:

```bash
hivemind ctl hints
hivemind ctl debug
hivemind ctl prompt "Continue."
hivemind ctl music-enable
hivemind ctl music-disable
hivemind ctl music-volume 80
hivemind ctl music-toggle
hivemind ctl music-stop
hivemind ctl sounds-enable
hivemind ctl sounds-disable
hivemind ctl sounds-volume 80
hivemind ctl sounds-toggle
```

### Generate tmux bindings

```bash
hivemind tmux config tmux/hivemind.tmux
hivemind ctl tmux-config
```

Then source it from your tmux config:

```tmux
source-file ~/path/to/HiveMind/tmux/hivemind.tmux
```

The generated tmux bindings fall back to `nix run` if `hivemind` is not on `PATH`, which helps when tmux was started before `nix develop`.

Inside tmux, `ctl` commands are scoped to the current tmux session so separate sessions do not collide.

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
- `prefix + h`, then `M`: toggle sound effects
- `prefix + h`, then `q` or `Escape`: leave the HiveMind table

Opening the sidebar with `prefix + h`, then `h` also flashes the hint overlay for a few seconds.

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

## Notes

- Set `HIVEMIND_DEBUG=1` to enable debug logging for the sidebar.
- The project currently ships as a working MVP with daemon, sidebar, tmux control, sound hooks, and milli-backed animation support.
