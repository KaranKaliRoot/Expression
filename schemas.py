"""
LLM tool schemas for expressions plugin.
Each schema includes precise descriptions for when to call each tool
and how Hermes delivers results via MEDIA: lines.
"""

EXPRESSION_SAVE_SCHEMA = {
    "name": "expression_save",
    "description": (
        "Save a photo, GIF, video, voice clip, or audio file to the expressions collection. "
        "Call this when the user sends media in Telegram and asks to save it, "
        "or when they want to add a local file. "
        "Returns structured fields for Hermes gateway delivery: file_path, media_type, deliver_as_voice. "
        "Never embed MEDIA: strings in the JSON response."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "source_path": {
                "type": "string",
                "description": "Absolute path to the source file on disk (from Telegram download or local folder)."
            },
            "name": {
                "type": "string",
                "description": "Short display name for the expression (e.g., 'thumbs up', 'laugh react').",
                "default": ""
            },
            "description": {
                "type": "string",
                "description": "Optional longer description for search context.",
                "default": ""
            },
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Searchable tags (e.g., ['reaction', 'funny', 'approval']).",
                "default": []
            },
            "category": {
                "type": "string",
                "description": "Category folder (e.g., 'reactions', 'memes', 'voice'). Defaults to 'uncategorized'.",
                "default": "uncategorized"
            },
            "media_type": {
                "type": "string",
                "enum": ["photo", "gif", "video", "voice", "audio"],
                "description": "Explicit media type override. If omitted, inferred from file extension. "
                               "Use 'gif' for Telegram looping MP4/WebM animations.",
                "default": ""
            },
            "deliver_as_voice": {
                "type": "boolean",
                "description": "If true and media_type is 'voice' or 'audio', attempt ffmpeg conversion to Ogg/Opus "
                               "for Telegram native voice bubbles. Returns deliver_as_voice in result.",
                "default": False
            },
            "source": {
                "type": "string",
                "enum": ["telegram", "folder", "tts"],
                "description": "Source of the file: 'telegram' for incoming messages, 'folder' for local drops, "
                               "'tts' for generated speech clips saved by user request.",
                "default": "telegram"
            },
            "is_telegram_gif": {
                "type": "boolean",
                "description": "Set true when saving a Telegram .mp4/.webm that should be treated as a GIF "
                               "(looping animation without audio).",
                "default": False
            }
        },
        "required": ["source_path"]
    }
}

EXPRESSION_SEARCH_SCHEMA = {
    "name": "expression_search",
    "description": (
        "Search saved expressions by query across tags, name, description, and category. "
        "Returns ranked results with file_path, media_type, deliver_as_voice for Hermes gateway delivery. "
        "To send results: emit MEDIA:<absolute_path> for each item (up to 10 for Telegram albums). "
        "For voice items (deliver_as_voice=true), prefix with [[audio_as_voice]] on the line before MEDIA:."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query (matches tags, name, description, category). Empty returns recent.",
                "default": ""
            },
            "media_type": {
                "type": "string",
                "enum": ["photo", "gif", "video", "voice", "audio"],
                "description": "Filter by media type.",
                "default": ""
            },
            "category": {
                "type": "string",
                "description": "Filter by category folder.",
                "default": ""
            },
            "limit": {
                "type": "integer",
                "description": "Maximum results to return (default from config).",
                "default": 5,
                "minimum": 1,
                "maximum": 50
            },
            "offset": {
                "type": "integer",
                "description": "Pagination offset.",
                "default": 0,
                "minimum": 0
            }
        },
        "required": []
    }
}

EXPRESSION_LIST_SCHEMA = {
    "name": "expression_list",
    "description": (
        "List expressions with optional filters. Returns file_path, media_type, deliver_as_voice "
        "for Hermes gateway delivery. Use MEDIA:<absolute_path> to send, "
        "[[audio_as_voice]] + MEDIA: for voice items."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "media_type": {
                "type": "string",
                "enum": ["photo", "gif", "video", "voice", "audio"],
                "description": "Filter by media type.",
                "default": ""
            },
            "category": {
                "type": "string",
                "description": "Filter by category folder.",
                "default": ""
            },
            "limit": {
                "type": "integer",
                "description": "Maximum results to return.",
                "default": 50,
                "minimum": 1,
                "maximum": 200
            },
            "offset": {
                "type": "integer",
                "description": "Pagination offset.",
                "default": 0,
                "minimum": 0
            }
        },
        "required": []
    }
}

EXPRESSION_UPDATE_SCHEMA = {
    "name": "expression_update",
    "description": "Update metadata (name, description, tags, category, media_type, deliver_as_voice) for a saved expression.",
    "parameters": {
        "type": "object",
        "properties": {
            "id": {
                "type": "integer",
                "description": "Expression ID to update."
            },
            "name": {
                "type": "string",
                "description": "New display name.",
                "default": ""
            },
            "description": {
                "type": "string",
                "description": "New description.",
                "default": ""
            },
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "New tags array (replaces existing).",
                "default": []
            },
            "category": {
                "type": "string",
                "description": "New category.",
                "default": ""
            },
            "media_type": {
                "type": "string",
                "enum": ["photo", "gif", "video", "voice", "audio"],
                "description": "New media type.",
                "default": ""
            },
            "deliver_as_voice": {
                "type": "boolean",
                "description": "New deliver_as_voice flag.",
                "default": False
            }
        },
        "required": ["id"]
    }
}

EXPRESSION_DELETE_SCHEMA = {
    "name": "expression_delete",
    "description": "Delete an expression by ID. Optionally keep the file on disk.",
    "parameters": {
        "type": "object",
        "properties": {
            "id": {
                "type": "integer",
                "description": "Expression ID to delete."
            },
            "delete_file": {
                "type": "boolean",
                "description": "If true, also delete the file from disk. Default true.",
                "default": True
            }
        },
        "required": ["id"]
    }
}

EXPRESSION_SYNC_SCHEMA = {
    "name": "expression_sync",
    "description": (
        "Synchronize the expressions database with the media folder: "
        "add new files dropped into the folder (including categorized subfolders), "
        "remove database entries for files deleted from disk. "
        "Call after user mentions adding/removing files locally."
    ),
    "parameters": {
        "type": "object",
        "properties": {},
        "required": []
    }
}

ALL_SCHEMAS = [
    EXPRESSION_SAVE_SCHEMA,
    EXPRESSION_SEARCH_SCHEMA,
    EXPRESSION_LIST_SCHEMA,
    EXPRESSION_UPDATE_SCHEMA,
    EXPRESSION_DELETE_SCHEMA,
    EXPRESSION_SYNC_SCHEMA,
]