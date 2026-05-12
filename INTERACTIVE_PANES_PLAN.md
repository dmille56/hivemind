# Interactive PI Panes Plan

## Goal
Add one **tmux pane per tab** so the **main pane** becomes the active Pi agent target with real keyboard interaction when switching tabs.

## Plan

1. **Confirm the interactive PI launch command**
   - The repo currently documents only `pi --mode rpc`.
   - We need the exact non-RPC command (or a safe inference) for launching a Pi agent interactively inside a pane.

2. **Add pane ownership to each tab**
   - Extend the `Tab` model with `pane_id` (and any additional launch metadata needed).
   - Keep existing session metadata fields if PI still emits them (`session_id`, `session_file`).

3. **Replace the headless worker with a tmux-backed launcher**
   - Implement a helper that creates a pane (e.g. via `tmux split-window`).
   - Start `pi` inside that pane (ensuring `PI_CODING_AGENT_DIR` and per-tab session dir/env are set).
   - Capture the new pane id and store it on the `Tab`.

4. **Make tab switching focus the real agent pane**
   - On `next`, `prev`, and `select`, run `tmux select-pane -t <pane_id>`.
   - Keep sidebar state synchronized so the highlighted tab always matches the focused pane.

5. **Handle tab deletion cleanly**
   - On `delete`, kill the tab’s pane (e.g. `tmux kill-pane -t <pane_id>`).
   - If the last tab is deleted, ensure HiveMind still creates a replacement tab/pane so the UI doesn’t become unusable.

6. **Update the sidebar to match the new interaction model**
   - Show active tab metadata (and optionally pane id/session name) so it’s obvious which agent you’re interacting with.
   - Preserve the existing state indicators, but treat the pane as the primary “interaction surface.”

7. **Add tests**
   - Unit tests for: tab creation stores `pane_id`, tab switching focuses the correct pane, deleting kills the correct pane, sidebar rendering still works.
