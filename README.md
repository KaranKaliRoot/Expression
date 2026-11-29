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

Ask Hermes in Telegram to install from GitHub:

```
/hermes plugins install https://github.com/yourusername/hermes-expressions
/hermes plugins enable expressions
```

Then start a new session with `/new` or restart Hermes to activate the new tools.

### Manual

Clone into your Hermes plugins directory:

```bash
git clone https://github.com/yourusername/hermes-expressions \
  ~/.config/hermes/plugins/expressions
```

Then enable in Hermes config or via `/hermes plugins enable expressions`.

## Configuration

Add to your Hermes config (`config.yaml` or `config.json`):

```yaml
plugins:
  expressions:
    media_dir: "/path/to/custom/media"          # Optional override
    auto_sync_on_search: true                   # Default: true
    default_search_limit: 5                     # Default: 5
    convert_voice_with_ffmpeg: true             # Default: true
```

### Voice Bubble Setup (Optional)

For Telegram native voice bubbles (round bubbles), install **ffmpeg**:

- **Windows**: `winget install ffmpeg` or download from ffmpeg.org
- **Linux**: `apt install ffmpeg` / `pacman -S ffmpeg`
- **macOS**: `brew install ffmpeg`
- **Termux**: `pkg install ffmpeg`

With ffmpeg on PATH, saving audio files (MP3, WAV, M4A, etc.) with `deliver_as_voice: true` will auto-convert to mono Ogg/Opus.

**Without ffmpeg**: Files are kept as-is, `deliver_as_voice` is set to `false`, and a note is included in the save result.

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
cd hermes-expressions
python -m pytest tests/ -v
```

### Validate Plugin

```bash
hermes plugins doctor
hermes plugins validate expressions
```

## License

MIT