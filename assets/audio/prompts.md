# HiveMind Audio Prompts for ElevenLabs

Use these prompts with ElevenLabs sound effects generation.

## Shared style block

Warm, playful mascot-style UI sound effect for a developer assistant. Friendly, soft, slightly bouncy, polished product feedback. Short, clean, and easy to recognize in a UI. No speech, no vocals, no lyrics. No cinematic hit, no long reverb wash, no clutter, no distortion, no harsh highs.

## `create`

Warm, playful mascot-style UI sound effect for creating a new agent tab. Soft bright pluck with a tiny cheerful rise, like a friendly confirmation. Short, crisp, polished, and distinct. No speech, no vocals, no lyrics. No long tail. About 0.5 to 1 second.

## `select`

Warm, playful mascot-style UI sound effect for selecting an agent tab. Light happy click-chime with a gentle sparkle. Short, subtle, reassuring, and clean. No speech, no vocals, no lyrics. Very short, with a tidy ending.

## `delete`

Warm, playful mascot-style UI sound effect for deleting an agent tab. Gentle pop with a soft downward hush. Not sad, not alarming, still friendly and playful. No speech, no vocals, no lyrics. Short and clean, without drama.

## `finish`

Warm, playful mascot-style UI sound effect for an agent finishing a task. Satisfying resolution chime with a cheerful glow. Subtle celebratory feel. No speech, no vocals, no lyrics. Short, polished, and tidy at the end.

## `permission_request`

Warm, playful mascot-style UI sound effect for requesting permission or approval. Slightly more attention-grabbing than the select sound, but still friendly. Bright two-note prompt with a gentle call to action. No speech, no vocals, no lyrics. Clear and alert, but not harsh.

## `music`

Warm, playful, light ambient background track for a developer assistant UI. Soft looping bed with gentle motion. Friendly mascot energy, minimal but engaging. No vocals, no distracting lead melody. Seamless loop, 30 to 90 seconds, calm and pleasant.

## Delivery notes

- Generate 3 to 5 candidates per cue.
- Pick the cleanest, most recognizable take.
- Trim silence and normalize loudness.
- Add tiny fades if needed.
- Prefer `ogg` for short cues when you want smaller files.
- Use `ogg` or `mp3` for music.

## If ElevenLabs drifts too much

Add one of these extra constraints to the prompt:

- `single clean UI click`
- `no ambience`
- `no reverb tail`
- `no bass hit`
- `no cinematic effect`
- `dry and minimal`
