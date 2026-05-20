# Milli Feature Plan

## Goal
Replace the bottom ASCII animation box in the HiveMind sidebar with a live embedded terminal widget that runs `milli play` itself inside a curses subwindow, so the bottom region can show real milli frames, color, and timing instead of a hand-painted ASCII loop.

## Recommended approach
Use a PTY-backed terminal emulator layer:
- start `milli play <profile.animation_path>` as a child process inside a pseudo-terminal
- parse the terminal stream with `pyte` (VT100/ANSI emulator)
- render the emulator screen into a dedicated bottom `curses` subwindow
- keep the existing JSON animation loader only as a fallback if `milli` or the asset is unavailable

This gives us the “its own terminal” behavior the request asks for without creating another tmux pane.

## Implementation plan
1. Normalize the milli asset/config path
   - Treat `animation_path` as a real `.milli` playback source, not a JSON frame file.
   - Pick/rename a committed default `.milli` asset so `hivemind.toml` and profile overrides point at files that actually exist.
   - Update `hivemind.example.toml`, `README.md`, and any docs that still describe the bottom area as a static ASCII animation.
   - Add a binary-resolution policy for the widget: `milli` on PATH first, optional configured override next, then fallback mode if unavailable.

2. Add an embedded terminal widget module
   - Create a small module such as `hivemind/embedded_terminal.py` to own the child-process lifecycle.
   - It should:
     - open a PTY
     - spawn `milli play <asset>` in that PTY
     - set `TERM=xterm-256color` / preserve `COLORTERM=truecolor` when available
     - read the PTY output in a background thread or task
     - feed bytes into `pyte.Stream` backed by a `pyte.Screen`
     - support `resize()` by sending the PTY window size and resizing the `pyte` screen
     - terminate cleanly on sidebar shutdown or asset swap
   - Add a small RGB/attribute mapping cache so ANSI colors from milli are rendered with the best available curses colors instead of collapsing to monochrome.

3. Rework the sidebar bottom region to host the widget
   - Replace the current ASCII box in `sidebar._render()` with a real subwindow for the embedded terminal.
   - Keep the top tab list, summary block, and help overlay behavior unchanged.
   - Size the widget to the lower portion of the sidebar with min/max bounds so it has enough room to show richer milli art.
   - Handle `curses.KEY_RESIZE` and sidebar size changes by resizing the widget and the PTY.
   - Remove the current `animation_index`-based loop for this region; the child process should drive animation timing instead of the sidebar faking frames.

4. Wire profile-aware playback and fallback behavior
   - Use the active tab’s profile to choose which `.milli` asset is shown in the bottom widget.
   - Restart the widget when the selected tab changes to a different profile or asset.
   - If `milli` fails to start, exits early, or the terminal cannot be initialized, fall back to the current JSON/ASCII animation path so the sidebar never goes blank.
   - Keep the widget display-only; do not route sidebar keybindings into milli.

5. Update CLI, tests, and packaging docs
   - Pass the needed runtime config into `run_sidebar()` from `cli.py` so the sidebar can resolve the milli asset/binary without extra RPCs.
   - Add tests for:
     - PTY startup/shutdown
     - resize propagation
     - ANSI-to-screen rendering with a deterministic fake terminal producer
     - fallback when `milli` is missing
   - Update docs to note that the embedded panel now depends on `milli` being installed for the rich-animation path, with fallback behavior documented.
   - If adding `pyte` as a dependency, wire it into `pyproject.toml` and the Nix/dev shell package list.

## Out of scope for this pass
- Do not move the bottom widget into a separate tmux pane; it should stay embedded inside the sidebar curses app.
- Do not rework the Pi agent pane layout for this change.
- Do not remove the current JSON animation fallback until the embedded widget is stable.

## Success criteria
- The sidebar bottom area can run a real milli animation directly, not just ASCII text.
- Resizing the sidebar resizes the embedded animation cleanly.
- The sidebar still works when milli is absent, using fallback rendering instead of crashing.
- Existing tmux/tab management behavior remains intact.
