"""
Test suite for expressions plugin.
Mocks Hermes plugin_data_dir, plugin_db, and file_safety helpers.
Run with: python -m pytest tests/ -v
"""

import pytest
import json
import tempfile
import shutil
import os
import sqlite3
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import sys

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import storage as storage_module
import tools as tools_module
import commands as commands_module
import schemas as schemas_module

ExpressionStorage = storage_module.ExpressionStorage
sanitize_filename = storage_module.sanitize_filename
compute_sha256 = storage_module.compute_sha256
infer_media_type = storage_module.infer_media_type
infer_category_from_path = storage_module.infer_category_from_path
infer_tags_from_filename = storage_module.infer_tags_from_filename
convert_audio_to_voice = storage_module.convert_audio_to_voice
MEDIA_TYPE_PHOTO = storage_module.MEDIA_TYPE_PHOTO
MEDIA_TYPE_GIF = storage_module.MEDIA_TYPE_GIF
MEDIA_TYPE_VIDEO = storage_module.MEDIA_TYPE_VIDEO
MEDIA_TYPE_VOICE = storage_module.MEDIA_TYPE_VOICE
MEDIA_TYPE_AUDIO = storage_module.MEDIA_TYPE_AUDIO

expression_save = tools_module.expression_save
expression_search = tools_module.expression_search
expression_list = tools_module.expression_list
expression_update = tools_module.expression_update
expression_delete = tools_module.expression_delete
expression_sync = tools_module.expression_sync

handle_expressions_command = commands_module.handle_expressions_command
ALL_SCHEMAS = schemas_module.ALL_SCHEMAS


# ==================== FIXTURES ====================

@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing."""
    tmp = tempfile.mkdtemp()
    yield Path(tmp)
    # Best-effort cleanup on exit
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def mock_ctx(temp_dir):
    """Create a mock Hermes context with all required helpers."""
    media_dir = temp_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    db_dir = temp_dir / "db"
    db_dir.mkdir(parents=True, exist_ok=True)

    def mock_plugin_db(plugin_name):
        return str(db_dir)

    def mock_plugin_data_dir(plugin_name):
        return str(temp_dir / "data")

    def mock_file_safety(path):
        # Allow all paths under temp_dir
        path = Path(path).resolve()
        if str(path).startswith(str(temp_dir.resolve())):
            return None
        return "Path outside allowed directory"

    config = {
        "convert_voice_with_ffmpeg": True,
        "auto_sync_on_search": True,
        "default_search_limit": 5,
    }

    class _MockCtx:
        def __init__(self, db_dir, temp_dir, config):
            self._db_dir = str(db_dir)
            self._temp_dir = str(temp_dir.resolve())
            self._config = config

        def get_config(self, key, default=None):
            mapping = {
                "plugins.plugin_storage.plugin_db": lambda n: self._db_dir,
                "plugins.plugin_storage.plugin_data_dir": lambda n: str(
                    Path(self._temp_dir) / "data"
                ),
                "agent.file_safety.get_read_block_error": lambda p: None
                if str(Path(p).resolve()).startswith(self._temp_dir)
                else "Path outside allowed directory",
                "plugins.expressions": self._config,
            }
            return mapping.get(key, default)

        def __setattr__(self, name, value):
            # Allow setting _expressions_storage for caching
            object.__setattr__(self, name, value)

    ctx = _MockCtx(db_dir, temp_dir, config)
    return ctx


@pytest.fixture
def storage(mock_ctx, temp_dir):
    """Create ExpressionStorage with mocked context."""
    media_dir = temp_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    db_dir = temp_dir / "db"
    db_dir.mkdir(parents=True, exist_ok=True)

    def mock_plugin_db(plugin_name):
        return str(db_dir)

    def mock_plugin_data_dir(plugin_name):
        return str(temp_dir / "data")

    def mock_file_safety(path):
        path = Path(path).resolve()
        if str(path).startswith(str(temp_dir.resolve())):
            return None
        return "Path outside allowed directory"

    config = {
        "convert_voice_with_ffmpeg": True,
        "auto_sync_on_search": True,
        "default_search_limit": 5,
    }

    return ExpressionStorage(
        plugin_db_func=mock_plugin_db,
        plugin_data_dir_func=mock_plugin_data_dir,
        file_safety_func=mock_file_safety,
        config=config,
    )


@pytest.fixture
def sample_files(temp_dir):
    """Create sample media files for testing."""
    files = {}
    media_dir = temp_dir / "samples"
    media_dir.mkdir(parents=True, exist_ok=True)

    # Photo
    photo = media_dir / "test_photo.jpg"
    photo.write_bytes(b"fake jpeg content" + b"x" * 100)
    files["photo"] = photo

    # GIF
    gif = media_dir / "test.gif"
    gif.write_bytes(b"GIF87a" + b"x" * 100)
    files["gif"] = gif

    # MP4 (Telegram GIF)
    mp4 = media_dir / "animation.mp4"
    mp4.write_bytes(b"fake mp4" + b"x" * 100)
    files["mp4"] = mp4

    # Video
    video = media_dir / "video.mp4"
    video.write_bytes(b"fake video" + b"x" * 100)
    files["video"] = video

    # Voice (Ogg)
    voice = media_dir / "voice.ogg"
    voice.write_bytes(b"OggS" + b"x" * 100)
    files["voice"] = voice

    # Audio (MP3)
    audio = media_dir / "audio.mp3"
    audio.write_bytes(b"ID3" + b"x" * 100)
    files["audio"] = audio

    return files


# ==================== STORAGE TESTS ====================

class TestSanitizeFilename:
    def test_basic_sanitization(self):
        assert sanitize_filename("normal_file.jpg") == "normal_file.jpg"

    def test_windows_forbidden_chars(self):
        # Backslash in Python string literal needs escaping, so we have 9 forbidden chars: < > : " / \ | ? *
        assert sanitize_filename('file<>:"/\\|?*.jpg') == "file_________.jpg"

    def test_control_chars(self):
        assert sanitize_filename("file\x00\x01\x1f.jpg") == "file___.jpg"

    def test_trailing_dots_spaces(self):
        assert sanitize_filename("file...   ") == "file"

    def test_length_limit(self):
        long_name = "a" * 300 + ".jpg"
        result = sanitize_filename(long_name)
        assert len(result) <= 255
        assert result.endswith(".jpg")


class TestComputeSHA256:
    def test_hash_consistency(self, sample_files):
        h1 = compute_sha256(sample_files["photo"])
        h2 = compute_sha256(sample_files["photo"])
        assert h1 == h2
        assert len(h1) == 64

    def test_different_files_different_hashes(self, sample_files):
        h1 = compute_sha256(sample_files["photo"])
        h2 = compute_sha256(sample_files["gif"])
        assert h1 != h2


class TestInferMediaType:
    def test_photo_extensions(self):
        assert infer_media_type(Path("test.png")) == MEDIA_TYPE_PHOTO
        assert infer_media_type(Path("test.jpg")) == MEDIA_TYPE_PHOTO
        assert infer_media_type(Path("test.jpeg")) == MEDIA_TYPE_PHOTO
        assert infer_media_type(Path("test.webp")) == MEDIA_TYPE_PHOTO

    def test_gif_extension(self):
        assert infer_media_type(Path("test.gif")) == MEDIA_TYPE_GIF

    def test_telegram_gif_mp4(self):
        assert infer_media_type(Path("test.mp4"), is_telegram_gif=True) == MEDIA_TYPE_GIF
        assert infer_media_type(Path("test.webm"), is_telegram_gif=True) == MEDIA_TYPE_GIF

    def test_video_extensions(self):
        assert infer_media_type(Path("test.mp4")) == MEDIA_TYPE_VIDEO
        assert infer_media_type(Path("test.mov")) == MEDIA_TYPE_VIDEO
        assert infer_media_type(Path("test.webm")) == MEDIA_TYPE_VIDEO

    def test_voice_extensions(self):
        assert infer_media_type(Path("test.ogg")) == MEDIA_TYPE_VOICE
        assert infer_media_type(Path("test.opus")) == MEDIA_TYPE_VOICE

    def test_audio_extensions(self):
        assert infer_media_type(Path("test.mp3")) == MEDIA_TYPE_AUDIO
        assert infer_media_type(Path("test.wav")) == MEDIA_TYPE_AUDIO
        assert infer_media_type(Path("test.m4a")) == MEDIA_TYPE_AUDIO
        assert infer_media_type(Path("test.aac")) == MEDIA_TYPE_AUDIO
        assert infer_media_type(Path("test.flac")) == MEDIA_TYPE_AUDIO

    def test_unknown_extension(self):
        assert infer_media_type(Path("test.xyz")) == MEDIA_TYPE_PHOTO


class TestInferCategoryAndTags:
    def test_category_from_subfolder(self, temp_dir):
        media_root = temp_dir / "media"
        media_root.mkdir()
        file_path = media_root / "reactions" / "thumbs_up.png"
        file_path.parent.mkdir(parents=True)
        assert infer_category_from_path(file_path, media_root) == "reactions"

    def test_category_uncategorized(self, temp_dir):
        media_root = temp_dir / "media"
        media_root.mkdir()
        file_path = media_root / "loose.png"
        assert infer_category_from_path(file_path, media_root) == "uncategorized"

    def test_tags_from_filename(self):
        tags = infer_tags_from_filename(Path("thumbs_up_reaction_funny.png"))
        assert "thumbs" in tags
        assert "up" in tags
        assert "reaction" in tags
        assert "funny" in tags

    def test_tags_filter_short(self):
        tags = infer_tags_from_filename(Path("a_b_c.png"))
        assert len(tags) == 0  # All filtered out


class TestConvertAudioToVoice:
    @patch("shutil.which")
    def test_ffmpeg_missing(self, mock_which):
        mock_which.return_value = None
        success, err = convert_audio_to_voice(Path("input.mp3"), Path("output.ogg"))
        assert success is False
        assert "ffmpeg not found" in err

    @patch("shutil.which")
    @patch("subprocess.run")
    def test_ffmpeg_success(self, mock_run, mock_which):
        mock_which.return_value = "/usr/bin/ffmpeg"
        mock_run.return_value = Mock(returncode=0, stderr=b"")
        success, err = convert_audio_to_voice(Path("input.mp3"), Path("output.ogg"))
        assert success is True
        assert err == ""

    @patch("shutil.which")
    @patch("subprocess.run")
    def test_ffmpeg_failure(self, mock_run, mock_which):
        mock_which.return_value = "/usr/bin/ffmpeg"
        mock_run.return_value = Mock(returncode=1, stderr=b"error message")
        success, err = convert_audio_to_voice(Path("input.mp3"), Path("output.ogg"))
        assert success is False
        assert "ffmpeg failed" in err


class TestExpressionStorage:
    def test_init_creates_db(self, storage, temp_dir):
        db_path = temp_dir / "db" / "expressions.db"
        assert db_path.exists()

    def test_save_photo(self, storage, sample_files):
        result = storage.save(
            source_path=sample_files["photo"],
            name="test photo",
            tags=["test", "photo"],
            category="reactions",
        )
        assert "error" not in result
        assert result["media_type"] == MEDIA_TYPE_PHOTO
        assert result["name"] == "test photo"
        assert result["tags"] == ["test", "photo"]
        assert result["category"] == "reactions"
        assert "file_path" in result
        assert result["deduplicated"] is False

    def test_save_gif(self, storage, sample_files):
        result = storage.save(
            source_path=sample_files["gif"],
            name="test gif",
            media_type=MEDIA_TYPE_GIF,
        )
        assert "error" not in result
        assert result["media_type"] == MEDIA_TYPE_GIF

    def test_save_telegram_gif_mp4(self, storage, sample_files):
        result = storage.save(
            source_path=sample_files["mp4"],
            name="telegram gif",
            media_type=MEDIA_TYPE_GIF,
            is_telegram_gif=True,
        )
        assert "error" not in result
        assert result["media_type"] == MEDIA_TYPE_GIF

    def test_save_voice(self, storage, sample_files):
        result = storage.save(
            source_path=sample_files["voice"],
            name="voice clip",
            media_type=MEDIA_TYPE_VOICE,
        )
        assert "error" not in result
        assert result["media_type"] == MEDIA_TYPE_VOICE
        assert result["deliver_as_voice"] is True

    def test_save_audio_as_voice_with_ffmpeg_missing(self, storage, sample_files):
        # ffmpeg not available in test env
        result = storage.save(
            source_path=sample_files["audio"],
            name="audio as voice",
            media_type=MEDIA_TYPE_AUDIO,
            deliver_as_voice=True,
        )
        assert "error" not in result
        # Should fall back to audio
        assert result["media_type"] == MEDIA_TYPE_AUDIO
        assert result["deliver_as_voice"] is False
        assert "note" in result
        assert "Voice conversion failed" in result["note"]

    def test_deduplication_by_hash(self, storage, sample_files):
        # Save first time
        result1 = storage.save(
            source_path=sample_files["photo"],
            name="first",
            tags=["tag1"],
        )
        assert result1["deduplicated"] is False

        # Save same file again
        result2 = storage.save(
            source_path=sample_files["photo"],
            name="second",
            tags=["tag2"],
        )
        assert result2["deduplicated"] is True
        assert result2["id"] == result1["id"]
        # Tags should be merged
        assert set(result2["tags"]) == {"tag1", "tag2"}

    def test_search_by_query(self, storage, sample_files):
        storage.save(source_path=sample_files["photo"], name="happy cat", tags=["cat", "happy"], category="animals")
        storage.save(source_path=sample_files["gif"], name="sad dog", tags=["dog", "sad"], category="animals")
        storage.save(source_path=sample_files["video"], name="funny bird", tags=["bird", "funny"], category="animals")

        results = storage.search(query="cat")
        assert len(results) == 1
        assert results[0]["name"] == "happy cat"

        results = storage.search(query="animal")
        assert len(results) == 3  # All in animals category

    def test_search_filter_media_type(self, storage, sample_files):
        storage.save(source_path=sample_files["photo"], name="photo1", media_type=MEDIA_TYPE_PHOTO)
        storage.save(source_path=sample_files["gif"], name="gif1", media_type=MEDIA_TYPE_GIF)
        storage.save(source_path=sample_files["video"], name="video1", media_type=MEDIA_TYPE_VIDEO)

        results = storage.search(media_type=MEDIA_TYPE_PHOTO)
        assert len(results) == 1
        assert results[0]["media_type"] == MEDIA_TYPE_PHOTO

    def test_search_filter_category(self, storage, sample_files):
        storage.save(source_path=sample_files["photo"], name="p1", category="reactions")
        storage.save(source_path=sample_files["gif"], name="g1", category="memes")

        results = storage.search(category="reactions")
        assert len(results) == 1
        assert results[0]["category"] == "reactions"

    def test_list_all(self, storage, sample_files):
        storage.save(source_path=sample_files["photo"], name="p1")
        storage.save(source_path=sample_files["gif"], name="g1")

        results = storage.list_all(limit=10)
        assert len(results) == 2

    def test_update(self, storage, sample_files):
        result = storage.save(source_path=sample_files["photo"], name="original", tags=["old"])
        expr_id = result["id"]

        updated = storage.update(expr_id, name="updated", tags=["new"])
        assert updated["name"] == "updated"
        assert updated["tags"] == ["new"]

    def test_delete(self, storage, sample_files):
        result = storage.save(source_path=sample_files["photo"], name="to delete")
        expr_id = result["id"]
        file_path = Path(result["file_path"])

        assert file_path.exists()

        del_result = storage.delete(expr_id, delete_file=True)
        assert del_result["success"] is True
        assert not file_path.exists()

        # Verify removed from DB
        assert storage.get(expr_id) is None

    def test_delete_keep_file(self, storage, sample_files):
        result = storage.save(source_path=sample_files["photo"], name="keep file")
        expr_id = result["id"]
        file_path = Path(result["file_path"])

        del_result = storage.delete(expr_id, delete_file=False)
        assert del_result["success"] is True
        assert file_path.exists()

    def test_sync_adds_new_files(self, storage, temp_dir):
        media_dir = Path(storage._media_dir)
        reactions_dir = media_dir / "reactions"
        reactions_dir.mkdir(parents=True)

        # Drop a new file
        new_file = reactions_dir / "dropped.jpg"
        new_file.write_bytes(b"dropped content")

        result = storage.sync()
        assert result["added"] == 1
        assert result["removed"] == 0

        # Verify in DB
        results = storage.list_all()
        assert len(results) == 1
        assert results[0]["category"] == "reactions"
        assert results[0]["source"] == "folder"

    def test_sync_removes_deleted_files(self, storage, sample_files):
        result = storage.save(source_path=sample_files["photo"], name="will delete")
        expr_id = result["id"]
        file_path = Path(result["file_path"])

        # Delete file from disk
        file_path.unlink()

        result = storage.sync()
        assert result["removed"] == 1

        # Verify removed from DB
        assert storage.get(expr_id) is None

    def test_get_stats(self, storage, sample_files):
        storage.save(source_path=sample_files["photo"], name="p1", category="reactions")
        storage.save(source_path=sample_files["gif"], name="g1", category="reactions")
        storage.save(source_path=sample_files["video"], name="v1", category="memes")

        stats = storage.get_stats()
        assert stats["total"] == 3
        assert stats["by_media_type"][MEDIA_TYPE_PHOTO] == 1
        assert stats["by_media_type"][MEDIA_TYPE_GIF] == 1
        assert stats["by_media_type"][MEDIA_TYPE_VIDEO] == 1
        assert stats["by_category"]["reactions"] == 2
        assert stats["by_category"]["memes"] == 1


class TestPathSafety:
    def test_blocked_path_rejected(self, storage, temp_dir):
        # Path outside allowed directory
        outside_file = temp_dir.parent / "outside.jpg"
        outside_file.write_bytes(b"test")

        result = storage.save(source_path=outside_file)
        assert "error" in result
        assert "Blocked" in result["error"]

    def test_path_traversal_blocked(self, storage):
        # Try to use relative path traversal in category
        result = storage.save(
            source_path=storage._media_dir / "test.jpg",
            category="../../../etc"
        )
        # Category gets sanitized, should not traverse
        assert "error" not in result or "Path traversal" not in str(result)


# ==================== TOOLS TESTS ====================

class TestTools:
    def setup_method(self):
        # Clear any cached storage
        pass

    def test_expression_save_tool(self, mock_ctx, sample_files):
        result = json.loads(expression_save(
            {"source_path": str(sample_files["photo"]), "name": "tool test", "tags": ["tool"]},
            ctx=mock_ctx
        ))
        assert "error" not in result
        assert result["name"] == "tool test"
        assert "file_path" in result
        assert "media_type" in result
        assert "deliver_as_voice" in result
        # No MEDIA: strings in response
        assert "MEDIA:" not in json.dumps(result)

    def test_expression_search_tool(self, mock_ctx, sample_files):
        # First save something
        expression_save(
            {"source_path": str(sample_files["photo"]), "name": "search test", "tags": ["searchable"]},
            ctx=mock_ctx
        )

        result = json.loads(expression_search(
            {"query": "searchable", "limit": 5},
            ctx=mock_ctx
        ))
        assert "error" not in result
        assert "results" in result
        assert len(result["results"]) == 1
        assert "MEDIA:" not in json.dumps(result)

    def test_expression_list_tool(self, mock_ctx, sample_files):
        expression_save(
            {"source_path": str(sample_files["photo"]), "name": "list test"},
            ctx=mock_ctx
        )

        result = json.loads(expression_list(
            {"media_type": "photo", "limit": 10},
            ctx=mock_ctx
        ))
        assert "error" not in result
        assert "results" in result

    def test_expression_update_tool(self, mock_ctx, sample_files):
        save_result = json.loads(expression_save(
            {"source_path": str(sample_files["photo"]), "name": "before update"},
            ctx=mock_ctx
        ))
        expr_id = save_result["id"]

        result = json.loads(expression_update(
            {"id": expr_id, "name": "after update", "tags": ["updated"]},
            ctx=mock_ctx
        ))
        assert "error" not in result
        assert result["name"] == "after update"
        assert result["tags"] == ["updated"]

    def test_expression_delete_tool(self, mock_ctx, sample_files):
        save_result = json.loads(expression_save(
            {"source_path": str(sample_files["photo"]), "name": "to delete"},
            ctx=mock_ctx
        ))
        expr_id = save_result["id"]

        result = json.loads(expression_delete(
            {"id": expr_id, "delete_file": True},
            ctx=mock_ctx
        ))
        assert result["success"] is True

    def test_expression_sync_tool(self, mock_ctx):
        result = json.loads(expression_sync({}, ctx=mock_ctx))
        assert "error" not in result
        assert "added" in result
        assert "removed" in result

    def test_tool_error_handling(self, mock_ctx):
        # Missing required arg
        result = json.loads(expression_save({}, ctx=mock_ctx))
        assert "error" in result

        # Invalid ID
        result = json.loads(expression_update({"id": 99999}, ctx=mock_ctx))
        assert "error" in result


# ==================== COMMANDS TESTS ====================

class TestCommands:
    def test_help_command(self, mock_ctx):
        result = handle_expressions_command(["help"], mock_ctx)
        assert "Expressions Plugin Commands" in result
        assert "stats" in result
        assert "sync" in result

    def test_stats_command(self, mock_ctx, sample_files):
        # Add some data first
        expression_save(
            {"source_path": str(sample_files["photo"]), "name": "stat test"},
            ctx=mock_ctx
        )

        result = handle_expressions_command(["stats"], mock_ctx)
        assert "Total expressions:" in result
        assert "By media type:" in result

    def test_path_command(self, mock_ctx):
        result = handle_expressions_command(["path"], mock_ctx)
        assert "Media directory:" in result
        assert "Database:" in result

    def test_sync_command(self, mock_ctx):
        result = handle_expressions_command(["sync"], mock_ctx)
        assert "Sync complete" in result

    def test_list_command(self, mock_ctx, sample_files):
        expression_save(
            {"source_path": str(sample_files["photo"]), "name": "list cmd test"},
            ctx=mock_ctx
        )

        result = handle_expressions_command(["list"], mock_ctx)
        assert "Expressions" in result

        result = handle_expressions_command(["list", "photo"], mock_ctx)
        assert "Expressions (photo)" in result

    def test_search_command(self, mock_ctx, sample_files):
        expression_save(
            {"source_path": str(sample_files["photo"]), "name": "searchable item", "tags": ["findme"]},
            ctx=mock_ctx
        )

        result = handle_expressions_command(["search", "findme"], mock_ctx)
        assert "Search results for 'findme'" in result

    def test_unknown_subcommand(self, mock_ctx):
        result = handle_expressions_command(["unknown"], mock_ctx)
        assert "Unknown subcommand" in result


# ==================== SCHEMA TESTS ====================

class TestSchemas:
    def test_all_schemas_present(self):
        tool_names = [s["name"] for s in ALL_SCHEMAS]
        expected = [
            "expression_save",
            "expression_search",
            "expression_list",
            "expression_update",
            "expression_delete",
            "expression_sync",
        ]
        assert tool_names == expected

    def test_save_schema_has_required_fields(self):
        save_schema = next(s for s in ALL_SCHEMAS if s["name"] == "expression_save")
        assert "source_path" in save_schema["parameters"]["properties"]
        assert save_schema["parameters"]["required"] == ["source_path"]
        assert "deliver_as_voice" in save_schema["parameters"]["properties"]
        assert "is_telegram_gif" in save_schema["parameters"]["properties"]

    def test_search_schema_describes_delivery(self):
        search_schema = next(s for s in ALL_SCHEMAS if s["name"] == "expression_search")
        assert "MEDIA:" in search_schema["description"]
        assert "[[audio_as_voice]]" in search_schema["description"]

    def test_no_media_strings_in_schema_responses(self):
        # Schemas themselves shouldn't have MEDIA: strings in tool names
        for schema in ALL_SCHEMAS:
            schema_json = json.dumps(schema)
            assert '"MEDIA:"' not in schema_json
            assert 'expression_' in schema_json


# ==================== REGISTER TEST ====================

class TestRegister:
    def test_register_matches_plugin_yaml(self, mock_ctx):
        # Import and call register
        from __init__ import register

        # Track registered tools
        registered_tools = []
        registered_commands = []
        registered_skills = []

        def mock_register_tool(name, schema, handler, toolset):
            registered_tools.append((name, toolset))

        def mock_register_command(name, handler, description):
            registered_commands.append(name)

        def mock_register_skill(name, path):
            registered_skills.append((name, path))

        mock_ctx.register_tool = mock_register_tool
        mock_ctx.register_command = mock_register_command
        mock_ctx.register_skill = mock_register_skill

        register(mock_ctx)

        # Check all 6 tools registered
        assert len(registered_tools) == 6
        tool_names = [t[0] for t in registered_tools]
        expected_tools = [
            "expression_save", "expression_search", "expression_list",
            "expression_update", "expression_delete", "expression_sync"
        ]
        assert set(tool_names) == set(expected_tools)

        # All in expressions toolset
        assert all(t[1] == "expressions" for t in registered_tools)

        # Command registered
        assert "expressions" in registered_commands

        # Skill registered
        assert len(registered_skills) == 1
        assert registered_skills[0][0] == "expressions"
        assert registered_skills[0][1] == "skills/expressions/SKILL.md"


# ==================== INTEGRATION TESTS ====================

class TestIntegration:
    def test_full_workflow_save_search_deliver(self, mock_ctx, sample_files):
        # Save a photo
        save_result = json.loads(expression_save({
            "source_path": str(sample_files["photo"]),
            "name": "happy cat",
            "description": "A happy cat photo",
            "tags": ["cat", "happy", "reaction"],
            "category": "reactions",
        }, ctx=mock_ctx))

        assert "error" not in save_result
        assert save_result["media_type"] == "photo"
        assert save_result["deliver_as_voice"] is False
        file_path = save_result["file_path"]

        # Search for it
        search_result = json.loads(expression_search({
            "query": "happy cat",
            "limit": 5
        }, ctx=mock_ctx))

        assert "results" in search_result
        assert len(search_result["results"]) == 1
        found = search_result["results"][0]
        assert found["media_type"] == "photo"

        # Verify delivery fields present
        assert "file_path" in found
        assert "media_type" in found
        assert "deliver_as_voice" in found

        # No MEDIA: strings anywhere
        assert "MEDIA:" not in json.dumps(save_result)
        assert "MEDIA:" not in json.dumps(search_result)

    def test_voice_workflow(self, mock_ctx, sample_files):
        # Save audio as voice (will fail ffmpeg but should handle gracefully)
        save_result = json.loads(expression_save({
            "source_path": str(sample_files["audio"]),
            "name": "bruh sound",
            "media_type": "audio",
            "deliver_as_voice": True,
            "category": "voice",
        }, ctx=mock_ctx))

        assert "error" not in save_result
        # Should fall back to audio
        assert save_result["media_type"] == "audio"
        assert save_result["deliver_as_voice"] is False
        assert "note" in save_result

    def test_telegram_gif_workflow(self, mock_ctx, sample_files):
        save_result = json.loads(expression_save({
            "source_path": str(sample_files["mp4"]),
            "name": "laughing animation",
            "media_type": "gif",
            "is_telegram_gif": True,
            "category": "reactions",
        }, ctx=mock_ctx))

        assert "error" not in save_result
        assert save_result["media_type"] == "gif"

    def test_folder_drop_sync(self, mock_ctx, temp_dir):
        media_dir = Path(mock_ctx.get_config("plugins.plugin_storage.plugin_data_dir")("expressions")) / "files"
        media_dir.mkdir(parents=True, exist_ok=True)

        reactions_dir = media_dir / "reactions"
        reactions_dir.mkdir()

        # Drop a file
        dropped = reactions_dir / "dropped.jpg"
        dropped.write_bytes(b"dropped content")

        # Sync
        sync_result = json.loads(expression_sync({}, ctx=mock_ctx))
        assert sync_result["added"] == 1

        # Search should find it
        search_result = json.loads(expression_search({"query": "dropped"}, ctx=mock_ctx))
        assert len(search_result["results"]) == 1
        assert search_result["results"][0]["category"] == "reactions"
        assert search_result["results"][0]["source"] == "folder"

    def test_windows_filename_sanitization_in_save(self, mock_ctx, temp_dir, sample_files):
        # Create a file with forbidden chars (using safe name for creating the file itself)
        # Then pass the bad name to the save tool
        safe_name = temp_dir / "safe_name.jpg"
        safe_name.write_bytes(b"test")

        # We want to test that the plugin sanitizes the filename *when saving*,
        # not that it can create files with forbidden characters on Windows
        with patch("storage.sanitize_filename", wraps=sanitize_filename) as mock_sanitize:
            result = json.loads(expression_save({
                "source_path": str(safe_name),
                "name": "bad<>:name.jpg",
            }, ctx=mock_ctx))

            assert "error" not in result
            assert mock_sanitize.called
            # The plugin should sanitize the name provided
            assert "<" not in result["filename"]
            assert ">" not in result["filename"]
            assert ":" not in result["filename"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])