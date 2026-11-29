# Hermes Expressions Plugin

Save, organize, search, and send personal photos, memes, reaction GIFs, and voice/audio clips in Telegram (and any Hermes messaging gateway).

## Features

- **Zero dependencies** — Pure Python 3.11+ standard library
- **Cross-platform** — Runs on Windows, Linux, macOS, and Android Termux
- **Telegram-ready** — Native voice bubble support via Ogg/Opus conversion
- **Folder drops** — Add media by dropping files into categorized folders
- **Deduplication** — SHA-256 based, merges tags on re-save
- **Searchable** — Ranked search across tags, names, descriptions, categories
- **Hermes native** — Uses gateway media mechanism (`MEDIA:` lines, `[[audio_as_voice]]`)

## Installation

### Via Hermes CLI (recommended)

```bash
# Primary: install from GitHub repo
hermes plugins install KaranKaliRoot/Expression
hermes plugins enable expressions

# After enabling, the /expressions slash command works immediately.
# The six tools (expression_save, expression_search, etc.) activate on the next session:
# run `/new` in chat, or restart the gateway: `hermes gateway restart`
```

### Manual fallback

```bash
# Clone into Hermes plugins directory
git clone https://github.com/KaranKaliRoot/Expression \
  ~/.hermes/plugins/expressions

# Then enable
hermes plugins enable expressions
```

### Validate

```bash
# Before install (from repo root)
hermes plugins doctor . --ci
hermes plugins validate .

# After install
hermes plugins doctor expressions
hermes plugins validate expressions
```

## Configuration

Settings are declared in `plugin.yaml`'s `config_schema` and managed via Hermes's plugin config CLI — **do not edit `config.yaml` directly**.

```bash
# View current settings
hermes plugins config expressions

# Set a value (persisted under plugins.entries.expressions.settings)
hermes plugins config expressions media_dir "/sdcard/Expressions"
hermes plugins config expressions convert_voice_with_ffmpeg true
hermes plugins config expressions auto_sync_on_search true
hermes plugins config expressions default_search_limit 5
```

Available settings (matching `config_schema`):
| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `media_dir` | string | `plugin_data_dir/expressions/files` | Custom media directory |
| `auto_sync_on_search` | bool | `true` | Auto-sync folder drops before search/list |
| `default_search_limit` | int | `5` | Default results per search |
| `convert_voice_with_ffmpeg` | bool | `true` | Convert audio to Ogg/Opus for voice bubbles (requires ffmpeg) |

### Voice Bubble Setup (Optional)

For Telegram native voice bubbles (round bubbles), install **ffmpeg**:

- **Windows**: `winget install ffmpeg` or download from ffmpeg.org
- **Linux**: `apt install ffmpeg` / `pacman -S ffmpeg`
- **macOS**: `brew install ffmpeg`
- **Termux**: `pkg install ffmpeg`

With ffmpeg on PATH, saving audio files (MP3, WAV, M4A, etc.) with `deliver_as_voice: true` will auto-convert to mono Ogg/Opus.

**Without ffmpeg**: Files are kept as-is, `deliver_as_voice` is set to `false`, and a note is included in the save result.

### Gateway & Session Activation

- Hermes runs via `hermes gateway` / `hermes gateway restart` (not `hermes start`).
- After `hermes plugins enable expressions`:
  - The `/expressions` slash command works **immediately** in the current chat.
  - The six tools (`expression_save`, `expression_search`, `expression_list`, `expression_update`, `expression_delete`, `expression_sync`) activate on the **next session** — run `/new` in chat, or `hermes gateway restart`.

### Pairing with `text_to_speech`

- **Saved voice clips** (`expressions`): Use for recurring reactions, soundboard clips, consistent audio branding
- **`text_to_speech` tool**: Use for fresh spoken replies, dynamic content, reading messages aloud

Save favorite TTS clips to expressions:
1. Generate with `text_to_speech` → returns `.ogg` path
2. Save with `expression_save` using `source: "tts"` and `media_type: "voice"`

## Usage

### Slash Commands (in-session)

```
/expressions stats          # Collection statistics
/expressions path           # Show media dir and database paths
/expressions sync           # Sync folder drops
/expressions list [type]    # List (type: photo, gif, video, voice, audio)
/expressions search <query> # Search by tags/name/description
/expressions help           # Show help
```

### Tool Examples (for agent/LLM)

**Save a reaction photo:**
```json
{
  "source_path": "/downloads/photo.jpg",
  "name": "thumbs up",
  "tags": ["reaction", "approval"],
  "category": "reactions"
}
```

**Save Telegram GIF (looping MP4):**
```json
{
  "source_path": "/downloads/anim.mp4",
  "name": "laughing",
  "media_type": "gif",
  "is_telegram_gif": true,
  "category": "reactions"
}
```

**Save audio as voice bubble:**
```json
{
  "source_path": "/downloads/sound.mp3",
  "name": "bruh",
  "media_type": "audio",
  "deliver_as_voice": true,
  "category": "voice"
}
```

**Search and deliver:**
```json
{ "query": "laugh", "media_type": "gif", "limit": 3 }
```

Then in your reply:
```
Here's a laugh reaction:
MEDIA:/absolute/path/to/laugh.gif
```

**Deliver voice bubble:**
```
[[audio_as_voice]]
MEDIA:/absolute/path/to/bruh.ogg
```

### Folder Drop Workflow

Drop files into the media directory (default: `plugin_data_dir/expressions/files/`):

```
expressions/files/
├── reactions/
│   ├── thumbs_up.png
│   └── laugh.gif
├── memes/
│   └── drake.mp4
└── voice/
    └── bruh.ogg
```

Subfolder name becomes the `category`. Filename stem becomes initial `tags`. Run `/expressions sync` or search to index.

## Media Types

| Type | Extensions | Telegram Rendering |
|------|------------|-------------------|
| Photo | .png, .jpg, .jpeg, .webp | Image |
| GIF | .gif, .mp4 (looping), .webm (looping) | Animation |
| Video | .mp4, .mov, .webm | Video player |
| Voice | .ogg, .opus | **Native voice bubble** |
| Audio | .mp3, .wav, .m4a, .aac, .flac | Audio player |

## Multi-Device Syncing

1. Set `media_dir` to a shared folder (Syncthing, Dropbox, etc.)
2. Run `expression_sync` on each device after changes
3. Database is per-device but references shared files by relative path

## Development

### Run Tests

```bash
cd Expression
python -m pytest tests/ -v
```

### Validate Plugin

```bash
# From repo root
hermes plugins doctor . --ci
hermes plugins validate .

# After install
hermes plugins doctor expressions
hermes plugins validate expressions
```

## License

MIT