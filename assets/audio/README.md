# Audio Pack

Warm, playful mascot-style cues for HiveMind.

## Files to generate

- `create.mp3`
- `select.mp3`
- `delete.mp3`
- `finish.mp3`
- `permission_request.mp3`
- `music.mp3`

## Guidance

- Keep event sounds short, bright, and distinct.
- Make `permission_request` a little more attention-grabbing than `select`.
- Avoid speech and lyrics.
- Use a soft, loopable bed for background music.
- After generation, trim silence, normalize levels, and add fades where needed.
- Prefer `mp3` for the generated assets tracked in this repo.

## Suggested usage

Point each profile in `hivemind.toml` at these files with:

- `create_sound`
- `select_sound`
- `delete_sound`
- `finish_sound`
- `permission_request_sound`

Set global music with:

- `music_path`
- `music_enabled`
- `music_volume`

Set per-profile sound effects with:

- `sounds_enabled`
- `sounds_volume`

## Prompt sheet

Use `prompts.md` in this directory for copy-pasteable generator prompts.
