# Audio Pack

Warm, playful mascot-style cues for HiveMind.

## Files to generate

- `create.ogg` or `create.mp3`
- `select.ogg` or `select.mp3`
- `delete.ogg` or `delete.mp3`
- `finish.ogg` or `finish.mp3`
- `permission_request.ogg` or `permission_request.mp3`
- `music.ogg` or `music.mp3`

## Guidance

- Keep event sounds short, bright, and distinct.
- Make `permission_request` a little more attention-grabbing than `select`.
- Avoid speech and lyrics.
- Use a soft, loopable bed for background music.
- After generation, trim silence, normalize levels, and add fades where needed.
- Prefer `ogg` for short cues when you want smaller files.

## Suggested usage

Point each profile in `hivemind.toml` at these files with:

- `create_sound`
- `select_sound`
- `delete_sound`
- `finish_sound`
- `permission_request_sound`
- `music_path`

## Prompt sheet

Use `prompts.md` in this directory for copy-pasteable generator prompts.
