# HiveMind Next Steps

## Immediate

1. Run the daemon and sidebar together in a real tmux session.
2. Verify the `hivemind tmux toggle` binding opens and closes the sidebar pane reliably.
3. Confirm `pi --mode rpc` launches correctly inside a new tab.
4. Test tab state transitions with a real Pi session:
   - `new`
   - `idle`
   - `busy`
   - `tool`
   - `requesting_permissions`
   - `finish`
5. Replace the placeholder animation with a real milli-generated asset.

## Next Implementation Pass

1. Add a proper event stream from Pi RPC into the sidebar instead of polling state.
2. Show per-tab metadata in the sidebar, including model, session name, and last event time.
3. Add explicit sound configuration per profile.
4. Add separate background-music and sound-effect controls with independent volume.
5. Improve stale detection with a configurable timer and visual emphasis.

## Integration Work

1. Add a Pi extension for richer lifecycle integration when needed.
2. Support deeper permission prompts and action routing from Pi into HiveMind.
3. Add a project-local install flow for tmux config and CLI entrypoints.
4. Add packaging metadata so HiveMind can be installed cleanly.

## Testing

1. Add integration tests for the daemon control socket.
2. Add fixture-based tests for Pi JSONL event handling.
3. Add tmux smoke tests if tmux is available in CI.
4. Add tests for sound backend detection without actually playing audio.

## Polish

1. Improve sidebar layout and tab indicators.
2. Add better empty-state and error-state rendering.
3. Add profile presets for different agent styles.
4. Add documentation for config, tmux setup, and runtime commands.
