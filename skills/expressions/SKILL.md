---
name: expressions
description: "Save, organize, search, and send personal photos, memes, reaction GIFs, and voice/audio clips in Hermes messaging gateways"
version: "1.0.0"
---

# Expressions Skill

This skill teaches the agent how to use the `expressions` toolset to manage a personal media library for Telegram (and other Hermes gateways).

## Overview

The expressions plugin provides a searchable collection of:
- **Photos** (PNG, JPG, JPEG, WebP)
- **GIFs** (GIF, plus Telegram's looping MP4/WebM animations)
- **Videos** (MP4, MOV, WebM)
- **Voice clips** (Ogg/Opus - Telegram native voice bubbles)
- **Audio** (MP3, WAV, M4A, AAC, FLAC - can be converted to voice)

## Saving Incoming Media

When a user sends media in Telegram and asks to save it:

1. **Photos/Albums**: Use `expression_save` for each photo. For albums, save each with related tags.
2. **GIFs/Animations**: Use `expression_save` with `media_type: "gif"` and `is_telegram_gif: true` for Telegram's looping MP4/WebM.
3. **Voice/Audio**: Use `expression_save` with `deliver_as_voice: true` to attempt ffmpeg conversion to Ogg/Opus for native Telegram voice bubbles.

### Save Examples

```json
// Save a reaction photo
{
  "source_path": "/path/to/downloaded/photo.jpg",
  "name": "thumbs up",
  "description": "Thumbs up reaction",
  "tags": ["reaction", "approval", "positive"],
  "category": "reactions",
  "source": "telegram"
}

// Save a Telegram GIF (looping MP4)
{
  "source_path": "/path/to/animation.mp4",
  "name": "laughing",
  "description": "Laughing animation",
  "tags": ["reaction", "funny", "laugh"],
  "category": "reactions",
  "media_type": "gif",
  "is_telegram_gif": true,
  "source": "telegram"
}

// Save a voice clip with conversion
{
  "source_path": "/path/to/audio.mp3",
  "name": "bruh sound",
  "description": "Bruh sound effect",
  "tags": ["reaction", "sound", "bruh"],
  "category": "voice",
  "media_type": "audio",
  "deliver_as_voice": true,
  "source": "telegram"
}
```

## Searching and Delivering Expressions

### Search
Use `expression_search` to find expressions by query, media type, or category.

```json
{
  "query": "laugh",
  "media_type": "gif",
  "limit": 5
}
```

### Delivery via Hermes Gateway

**Critical**: Tool results return structured fields (`file_path`, `media_type`, `deliver_as_voice`). 
**Never embed `MEDIA:` strings in tool responses.**

To deliver media in your final reply:

#### Photos, GIFs, Videos, Audio
Emit a `MEDIA:` line with the absolute `file_path` from the tool result:

```
Here's that reaction:
MEDIA:/absolute/path/to/expression.png
```

For Telegram albums (up to 10 photos), emit multiple `MEDIA:` lines:
```
MEDIA:/path/to/photo1.jpg
MEDIA:/path/to/photo2.jpg
MEDIA:/path/to/photo3.jpg
```

#### Voice Clips (Telegram Native Voice Bubbles)
For items with `deliver_as_voice: true` (Ogg/Opus files), prefix with `[[audio_as_voice]]`:

```
[[audio_as_voice]]
MEDIA:/absolute/path/to/voice.ogg
```

This renders as a round voice bubble in Telegram.

## Voice: Saved Clips vs. TTS

### Use Saved Voice Clips (expressions) When:
- Recurring reactions/soundboard clips (e.g., "bruh", "laugh", "sigh")
- User specifically asks for a saved clip by name
- Consistent audio branding needed

### Use Hermes `text_to_speech` Tool When:
- Fresh spoken voice replies (e.g., reading a message aloud)
- Dynamic content that changes each time
- No saved clip matches the needed content

### Saving Generated TTS Clips
If the user likes a TTS-generated clip and wants to save it:
1. Generate with `text_to_speech` (returns Ogg/Opus file path)
2. Save with `expression_save` using `source: "tts"` and `media_type: "voice"`

```json
{
  "source_path": "/path/to/generated.tts.ogg",
  "name": "custom greeting",
  "description": "My personalized greeting",
  "tags": ["greeting", "personal"],
  "category": "voice",
  "media_type": "voice",
  "source": "tts"
}
```

## Folder Drop Workflow

Users can drop files directly into the configured media directory:
- `media_dir/reactions/` → category "reactions"
- `media_dir/memes/` → category "memes"
- `media_dir/voice/` → category "voice" (auto-detected as voice if .ogg/.opus)

After dropping files, either:
- Run `/expressions sync` slash command, or
- Call `expression_sync` tool, or
- Search/list will auto-sync if `auto_sync_on_search` config is enabled (default)

## Slash Commands

In-session management via `/expressions`:
- `/expressions stats` - Collection statistics
- `/expressions path` - Show media directory and database paths
- `/expressions sync` - Manual folder sync
- `/expressions list [type]` - List expressions (filter by type)
- `/expressions search <query>` - Search expressions
- `/expressions help` - Show help

## Configuration

Managed via `hermes plugins config expressions` CLI — do not edit `config.yaml` directly.

```bash
# View current settings
hermes plugins config expressions

# Set a value (persisted under plugins.entries.expressions.settings)
hermes plugins config expressions media_dir "/sdcard/Expressions"
hermes plugins config expressions convert_voice_with_ffmpeg true
hermes plugins config expressions auto_sync_on_search true
hermes plugins config expressions default_search_limit 5
```

Key config options:
- `media_dir`: Custom media directory (default: plugin_data_dir/expressions/files)
- `auto_sync_on_search`: Auto-sync before search/list (default: true)
- `default_search_limit`: Default result limit (default: 5)
- `convert_voice_with_ffmpeg`: Convert audio to Ogg/Opus for voice bubbles (default: true, requires ffmpeg)

## Multi-Device Syncing

The expressions database and media folder can be synced across devices:
- Use a shared folder (Syncthing, Dropbox, etc.) for `media_dir`
- Point `media_dir` config to the shared folder
- Run `expression_sync` on each device after changes
- Database is device-specific but references shared files by relative path