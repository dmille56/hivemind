# HiveMind agent notes

- Entry points: `hivemind` and `python -m hivemind` both call `hivemind.cli:main`.
- Code lives in `hivemind/`; tests live in `tests/`; tmux bindings are generated into `tmux/hivemind.tmux` and should not be hand-edited.
- Trust `pyproject.toml` and `flake.nix` over README text when commands or tool versions differ.
- `hivemind.toml` is local and gitignored. Copy `hivemind.example.toml` for a template.
- Defaults from config: `.hivemind/` state, `.hivemind/socket`, `.pi-agent/` Pi state, `assets/animations/ai_genie.milli`, `sidebar_theme = "default"`.
- Config lookup order is `hivemind.toml`, then `.hivemind.toml`, then `~/.config/hivemind/config.toml`; relative paths resolve from the config file directory.
- Inside tmux, `HM_TMUX_SESSION_ID` scopes daemon state to `.hivemind/tmux/<session_id>/` so sessions do not collide. Outside tmux, `ctl` targets the single live tmux-scoped daemon or errors if more than one is alive.
- The daemon uses `.hivemind/daemon.lock` to prevent duplicate starts. Set `HIVEMIND_DEBUG=1` for daemon logs.
- Main commands: `hivemind sidebar`, `hivemind tmux toggle`, `hivemind ctl new|next|prev|select <index>|delete|hints|music-toggle|music-enable|music-disable|music-volume <n>|music-stop|sounds-toggle|sounds-enable|sounds-disable|sounds-volume <n>|shutdown|debug|prompt ...|state|tmux-config`.
- Regenerate tmux bindings with `hivemind tmux config tmux/hivemind.tmux` (or `hivemind ctl tmux-config`).
- Verification uses `unittest`, not `pytest`: `python -m unittest discover -s tests`; single file `python -m unittest tests.test_tmux`; single test `python -m unittest tests.test_tmux.TmuxTests.test_toggle_opens_and_tracks_new_pane`; compile check `python -m compileall hivemind tests`.
- `nix develop` is the dev shell; it sets `PI_CODING_AGENT_DIR=$PWD/.pi-agent` and creates the directory.
