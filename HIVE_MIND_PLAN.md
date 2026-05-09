# HiveMind Implementation Plan

## Recommendation

Use **headless Pi RPC agents** for the first version.

HiveMind should own one `pi --mode rpc` subprocess per tab, listen to Pi JSONL events, and render tab state in a tmux sidebar. This is the cleanest MVP because it avoids scraping interactive panes, gives accurate status transitions, and keeps most of the control logic in Python.

## MVP Scope

Build the smallest end-to-end system that is actually usable:

1. tmux sidebar with tabs and status indicators.
2. Pi agent process per tab.
3. Keybindings for showing/hiding the sidebar and managing tabs.
4. Sounds for create, select, delete, and finish events.
5. Looping bottom animation using milli assets.
6. Agent profiles for different sounds, animations, and defaults.
7. Optional background music.

## Architecture

### 1. Core Daemon

Create a Python daemon that manages the whole system.

Responsibilities:

1. Start and supervise Pi RPC processes.
2. Track tab state.
3. Translate Pi events into sidebar state.
4. Expose a local control channel for tmux keybindings.

Suggested tab states:

1. `new`
2. `idle`
3. `busy`
4. `tool`
5. `requesting_permissions`
6. `stale`
7. `error`

Event mapping:

1. `agent_start` -> `busy`
2. `tool_execution_start` -> `tool`
3. `extension_ui_request` -> `requesting_permissions`
4. `agent_end` -> `idle` and play finish sound
5. process exit or RPC error -> `error`

### 2. Sidebar UI

Use a Python terminal UI, likely `curses`, for the first pass.

Layout:

1. Top row: tab strip with title and indicator.
2. Middle area: selected tab summary/log preview.
3. Bottom area: rectangle that plays a looped milli animation.

For the animation, the simplest runtime approach is to export milli frames as JSON and render them from Python.

### 3. tmux Integration

Add tmux bindings for control and visibility.

Suggested keybindings:

1. Toggle sidebar visibility.
2. Cycle tabs forward and backward.
3. Switch directly to a tab.
4. Create a new tab.
5. Delete the current tab.

Behavior:

1. Hiding the sidebar should not stop the daemon or agents.
2. The daemon should survive tmux pane toggling.

### 4. Profiles

Support agent profiles through config.

Profiles should define:

1. Pi provider/model defaults.
2. Animation asset.
3. Event sounds.
4. Stale timeout.
5. Background music preferences.

### 5. Audio

Implement a sound manager for short event sounds and looping music.

Sounds:

1. Tab created.
2. Tab selected.
3. Tab deleted.
4. Agent finished.

Background music:

1. Optional.
2. Looping.
3. Configurable per profile.
4. Disabled by default.

## Proposed File Layout

```text
pyproject.toml
README.md
hivemind/
  __init__.py
  cli.py
  config.py
  daemon.py
  protocol.py
  pi_rpc.py
  sidebar.py
  sound.py
  tmux.py
  animation.py
tmux/
  hivemind.tmux
assets/
  animations/
tests/
```

## Build Order

1. Scaffold the Python package and CLI.
2. Implement the Pi RPC process wrapper.
3. Build the daemon and tab state model.
4. Add the sidebar UI.
5. Wire tmux commands and keybindings.
6. Add sounds and profile loading.
7. Add milli animation playback.
8. Add background music support.
9. Add tests and smoke checks.

## Deferred For Later

1. Visible interactive Pi panes.
2. TypeScript extension integration.
3. Rich prompt editing inside the sidebar.
4. Advanced permission UI beyond status indication.
