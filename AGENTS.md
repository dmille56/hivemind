# HiveMind agent notes (OpenCode)

Entry point: `hivemind` runs `hivemind.cli:main` (also available as `python -m hivemind`).

Start/tmux usage:
- `hivemind sidebar` (starts/uses the detached daemon, then runs the curses sidebar).
- `hivemind tmux toggle` (toggles the sidebar pane).
- Tabs: `hivemind ctl new`, `hivemind ctl next`, `hivemind ctl prev`, `hivemind ctl select <index>`, `hivemind ctl delete`.
- UI/controls: `hivemind ctl hints`, `hivemind ctl music-toggle`, `hivemind ctl music-stop`, `hivemind ctl mute-toggle`, `hivemind ctl mute`, `hivemind ctl unmute`, `hivemind ctl shutdown`, `hivemind ctl debug`.

Config/state defaults (from `hivemind.toml`/`hivemind.example.toml`):
- state_dir = `.hivemind/`; socket_path = `.hivemind/socket`; pi_config_dir = `.pi-agent/`.
- `hivemind.toml` is local/ignored; use `hivemind.example.toml` as the template.

Tmux scoping (important for socket/state correctness):
- In tmux, ctl commands scope to `HM_TMUX_SESSION_ID` (cli rewrites `state_dir` to `.hivemind/tmux/<session_id>/` and socket to the session’s `socket`).
- Outside tmux, ctl picks a single live tmux-scoped daemon; if multiple live sessions exist, ctl returns an “ambiguous daemon” error instead of guessing.

Daemon/socket behavior (important for debugging):
- Daemon uses an exclusive lock file at `config.state_dir/daemon.lock` to prevent multiple daemons.
- Enable daemon debug logs with `HIVEMIND_DEBUG=1`.

Tmux bindings (don’t hand-edit unless you intend to):
- Regenerate the checked-in file with `hivemind tmux config tmux/hivemind.tmux`.
- The generator embeds the repo root as an absolute path for the `nix run` fallback.

Verification:
- Tests: `python -m unittest discover -s tests`.
- Compile check: `python -m compileall hivemind tests`.
- Nix dev shell: `nix develop` (sets `PI_CODING_AGENT_DIR=$PWD/.pi-agent` and ensures it exists).
