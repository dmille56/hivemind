# Audio Pack

Warm, playful mascot-style cues for HiveMind.

## Files to generate

- `create.wav`
- `select.wav`
- `delete.wav`
- `finish.wav`
- `permission_request.wav`
- `music.mp3` or `music.ogg`

## Guidance

- Keep event sounds short, bright, and distinct.
- Make `permission_request` a little more attention-grabbing than `select`.
- Avoid speech and lyrics.
- Use a soft, loopable bed for background music.
- After generation, trim silence, normalize levels, and add fades where needed.

## Suggested usage

Point each profile in `hivemind.toml` at these files with:

- `create_sound`
- `select_sound`
- `delete_sound`
- `finish_sound`
- `permission_request_sound`
- `music_path`
