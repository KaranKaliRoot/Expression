"""
Storage and indexing layer for expressions plugin.
Pure Python stdlib: sqlite3, hashlib, pathlib, json, shutil, subprocess.
"""

import sqlite3
import hashlib
import json
import shutil
import subprocess
import os
import re
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass

# Media type constants
MEDIA_TYPE_PHOTO = "photo"
MEDIA_TYPE_GIF = "gif"
MEDIA_TYPE_VIDEO = "video"
MEDIA_TYPE_VOICE = "voice"
MEDIA_TYPE_AUDIO = "audio"

SUPPORTED_EXTENSIONS = {
    # Photos
    ".png": MEDIA_TYPE_PHOTO,
    ".jpg": MEDIA_TYPE_PHOTO,
    ".jpeg": MEDIA_TYPE_PHOTO,
    ".webp": MEDIA_TYPE_PHOTO,
    # GIFs (including Telegram's looping mp4/webm)
    ".gif": MEDIA_TYPE_GIF,
    ".mp4": MEDIA_TYPE_VIDEO,  # could be GIF if Telegram animation
    ".mov": MEDIA_TYPE_VIDEO,
    ".webm": MEDIA_TYPE_VIDEO,
    # Voice (Telegram native)
    ".ogg": MEDIA_TYPE_VOICE,
    ".opus": MEDIA_TYPE_VOICE,
    # Audio
    ".mp3": MEDIA_TYPE_AUDIO,
    ".wav": MEDIA_TYPE_AUDIO,
    ".m4a": MEDIA_TYPE_AUDIO,
    ".aac": MEDIA_TYPE_AUDIO,
    ".flac": MEDIA_TYPE_AUDIO,
}

# Extensions that indicate Telegram GIF (looping mp4/webm)
TELEGRAM_GIF_EXTENSIONS = {".mp4", ".webm"}

# Audio extensions that can be converted to voice
AUDIO_EXTENSIONS_CONVERTIBLE = {".mp3", ".wav", ".m4a", ".aac", ".flac"}

# Windows forbidden characters (includes backslash)
WINDOWS_FORBIDDEN = r'[<>:"/\\|?*\x00-\x1f]'
# Also strip trailing dots/spaces on Windows
WINDOWS_TRAILING = r'[.\s]+$'


@dataclass
class Expression:
    id: int
    sha256: str
    filename: str
    relative_path: str
    media_type: str
    deliver_as_voice: bool
    name: str
    description: str
    tags: str  # JSON string
    category: str
    source: str
    file_size_bytes: int
    created_at: str
    updated_at: str
    last_sent_at: Optional[str]
    send_count: int
    file_path: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sha256": self.sha256,
            "filename": self.filename,
            "relative_path": self.relative_path,
            "media_type": self.media_type,
            "deliver_as_voice": self.deliver_as_voice,
            "name": self.name,
            "description": self.description,
            "tags": json.loads(self.tags) if self.tags else [],
            "category": self.category,
            "source": self.source,
            "file_size_bytes": self.file_size_bytes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_sent_at": self.last_sent_at,
            "send_count": self.send_count,
            "file_path": self.file_path,
        }


def get_db_path(plugin_db_func) -> Path:
    """Get the SQLite database path using Hermes plugin_db helper."""
    db_dir = Path(plugin_db_func("expressions"))
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "expressions.db"


def get_media_dir(plugin_data_dir_func, config_media_dir: Optional[str] = None) -> Path:
    """Get the media directory, using config override or default."""
    if config_media_dir:
        return Path(config_media_dir).resolve()
    data_dir = Path(plugin_data_dir_func("expressions"))
    return (data_dir / "files").resolve()


def sanitize_filename(filename: str) -> str:
    """Sanitize filename for cross-platform safety (Windows + Unix)."""
    # Strip Windows forbidden characters
    name = re.sub(WINDOWS_FORBIDDEN, "_", filename)
    # Strip trailing dots and spaces
    name = re.sub(WINDOWS_TRAILING, "", name)
    # Limit length
    if len(name) > 255:
        stem, ext = os.path.splitext(name)
        name = stem[:255 - len(ext)] + ext
    return name


def compute_sha256(filepath: Path) -> str:
    """Compute SHA-256 hash of a file."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def infer_media_type(filepath: Path, is_telegram_gif: bool = False) -> str:
    """Infer media type from file extension."""
    ext = filepath.suffix.lower()
    if ext in TELEGRAM_GIF_EXTENSIONS and is_telegram_gif:
        return MEDIA_TYPE_GIF
    return SUPPORTED_EXTENSIONS.get(ext, MEDIA_TYPE_PHOTO)


def infer_category_from_path(filepath: Path, media_root: Path) -> str:
    """Derive category from parent subfolder relative to media root."""
    try:
        rel = filepath.relative_to(media_root)
        if len(rel.parts) > 1:
            return rel.parts[0].lower()
    except ValueError:
        pass
    return "uncategorized"


def infer_tags_from_filename(filepath: Path) -> List[str]:
    """Derive initial tags from filename stem."""
    stem = filepath.stem
    # Split on common separators
    tags = re.split(r'[-_\s]+', stem)
    # Filter out empty and very short tags
    return [t.lower() for t in tags if len(t) > 1]


def convert_audio_to_voice(input_path: Path, output_path: Path) -> Tuple[bool, str]:
    """
    Convert audio file to mono Ogg/Opus using ffmpeg.
    Returns (success, error_message).
    """
    try:
        # Check ffmpeg exists
        if not shutil.which("ffmpeg"):
            return False, "ffmpeg not found on PATH"

        # Run ffmpeg: mono, opus codec, ~48kbps, no video
        cmd = [
            "ffmpeg", "-y", "-i", str(input_path),
            "-ac", "1", "-c:a", "libopus", "-b:a", "48k",
            "-vn", str(output_path)
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=60)
        if result.returncode != 0:
            return False, f"ffmpeg failed: {result.stderr.decode().strip()}"
        return True, ""
    except subprocess.TimeoutExpired:
        return False, "ffmpeg timeout"
    except Exception as e:
        return False, f"ffmpeg error: {e}"


class ExpressionStorage:
    def __init__(
        self,
        plugin_db_func,
        plugin_data_dir_func,
        file_safety_func,
        config: Dict[str, Any]
    ):
        self._plugin_db = plugin_db_func
        self._plugin_data_dir = plugin_data_dir_func
        self._file_safety = file_safety_func
        self._config = config
        self._db_path = get_db_path(plugin_db_func)
        self._media_dir = get_media_dir(plugin_data_dir_func, config.get("media_dir"))
        self._media_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize SQLite database with expressions table."""
        with sqlite3.connect(self._db_path) as conn:
            conn.execute("PRAGMA journal_mode=DELETE")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS expressions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sha256 TEXT UNIQUE NOT NULL,
                    filename TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    media_type TEXT NOT NULL,
                    deliver_as_voice INTEGER NOT NULL DEFAULT 0,
                    name TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '[]',
                    category TEXT NOT NULL DEFAULT 'uncategorized',
                    source TEXT NOT NULL DEFAULT 'folder',
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_sent_at TEXT,
                    send_count INTEGER NOT NULL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_expressions_media_type
                ON expressions(media_type)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_expressions_category
                ON expressions(category)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_expressions_sha256
                ON expressions(sha256)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_expressions_updated
                ON expressions(updated_at DESC)
            """)
            conn.commit()

    def _with_path(self, expr_dict: Dict[str, Any]) -> Dict[str, Any]:
        """Attach absolute file_path for Hermes gateway delivery."""
        try:
            expr_dict["file_path"] = str(
                self._get_absolute_path(expr_dict["relative_path"])
            )
        except (ValueError, KeyError):
            expr_dict["file_path"] = ""
        return expr_dict

    def _row_to_expression(self, row: tuple) -> Expression:
        file_path = ""
        try:
            file_path = str(self._get_absolute_path(row[3]))
        except ValueError:
            pass
        return Expression(
            id=row[0],
            sha256=row[1],
            filename=row[2],
            relative_path=row[3],
            media_type=row[4],
            deliver_as_voice=bool(row[5]),
            name=row[6],
            description=row[7],
            tags=row[8],
            category=row[9],
            source=row[10],
            file_size_bytes=row[11],
            created_at=row[12],
            updated_at=row[13],
            last_sent_at=row[14],
            send_count=row[15],
            file_path=file_path,
        )

    def _get_absolute_path(self, relative_path: str) -> Path:
        """Resolve relative path within media_dir with containment check."""
        abs_path = (self._media_dir / relative_path).resolve()
        # Containment check
        if not str(abs_path).startswith(str(self._media_dir.resolve())):
            raise ValueError("Path traversal attempt blocked")
        return abs_path

    def save(
        self,
        source_path: Path,
        name: str = "",
        description: str = "",
        tags: Optional[List[str]] = None,
        category: str = "uncategorized",
        media_type: Optional[str] = None,
        deliver_as_voice: bool = False,
        source: str = "telegram",
        is_telegram_gif: bool = False,
    ) -> Dict[str, Any]:
        """
        Save a file to the expressions collection.
        Returns dict with expression data or error.
        """
        try:
            # Safety check on source path
            blocked = self._file_safety(source_path)
            if blocked:
                return {"error": f"Blocked: {blocked}"}

            if not source_path.exists():
                return {"error": "Source file does not exist"}

            # Compute hash for deduplication
            file_hash = compute_sha256(source_path)
            file_size = source_path.stat().st_size

            # Determine media type if not provided
            if media_type is None:
                media_type = infer_media_type(source_path, is_telegram_gif)

            # Voice files deliver as voice by default
            if media_type == MEDIA_TYPE_VOICE:
                deliver_as_voice = True

            # Sanitize filename
            safe_filename = sanitize_filename(source_path.name)

            now = datetime.utcnow().isoformat() + "Z"
            tags_json = json.dumps(tags or [])

            with sqlite3.connect(self._db_path) as conn:
                # Check for existing by hash
                cursor = conn.execute(
                    "SELECT id, relative_path, tags, name, description, category, media_type, deliver_as_voice FROM expressions WHERE sha256 = ?",
                    (file_hash,)
                )
                existing = cursor.fetchone()

                if existing:
                    # Merge tags and update metadata
                    existing_tags = json.loads(existing[2] or "[]")
                    merged_tags = list(set(existing_tags + (tags or [])))
                    merged_tags_json = json.dumps(merged_tags)

                    # Update fields if provided
                    update_name = name or existing[3]
                    update_desc = description or existing[4]
                    update_cat = category if category != "uncategorized" else existing[5]
                    update_media_type = media_type or existing[6]
                    update_voice = deliver_as_voice or bool(existing[7])

                    conn.execute("""
                        UPDATE expressions
                        SET name = ?, description = ?, tags = ?, category = ?,
                            media_type = ?, deliver_as_voice = ?, updated_at = ?
                        WHERE id = ?
                    """, (update_name, update_desc, merged_tags_json, update_cat,
                          update_media_type, update_voice, now, existing[0]))
                    conn.commit()

                    expr_id = existing[0]
                    rel_path = existing[1]
                    saved_path = self._get_absolute_path(rel_path)
                    return {
                        "id": expr_id,
                        "sha256": file_hash,
                        "filename": safe_filename,
                        "relative_path": rel_path,
                        "media_type": update_media_type,
                        "deliver_as_voice": update_voice,
                        "name": update_name,
                        "description": update_desc,
                        "tags": merged_tags,
                        "category": update_cat,
                        "source": source,
                        "file_size_bytes": file_size,
                        "created_at": now,
                        "updated_at": now,
                        "deduplicated": True,
                        "file_path": str(saved_path),
                    }

                # New file - determine destination path
                # Use category subfolder
                cat_dir = self._media_dir / sanitize_filename(category)
                cat_dir.mkdir(parents=True, exist_ok=True)

                # Avoid collision: add hash prefix if needed
                dest_path = cat_dir / safe_filename
                if dest_path.exists():
                    stem, ext = os.path.splitext(safe_filename)
                    dest_path = cat_dir / f"{stem}_{file_hash[:8]}{ext}"

                # Copy file
                shutil.copy2(source_path, dest_path)

                # Handle voice conversion if requested
                final_media_type = media_type
                final_deliver_as_voice = deliver_as_voice
                final_path = dest_path
                conversion_note = None

                # Handle voice conversion if requested
                final_media_type = media_type
                final_deliver_as_voice = deliver_as_voice
                final_path = dest_path
                conversion_note = None

                if (deliver_as_voice and media_type == MEDIA_TYPE_AUDIO
                        and self._config.get("convert_voice_with_ffmpeg", True)):
                    # Convert to Ogg/Opus
                    out_path = dest_path.with_suffix(".ogg")
                    success, err = convert_audio_to_voice(dest_path, out_path)
                    if success:
                        # Remove original, use converted
                        dest_path.unlink(missing_ok=True)
                        final_path = out_path
                        final_media_type = MEDIA_TYPE_VOICE
                        final_deliver_as_voice = True
                    else:
                        conversion_note = f"Voice conversion failed: {err}. Kept original audio."
                        # Fall back to original audio
                        final_deliver_as_voice = False

                # Compute relative path for storage
                try:
                    rel_path = final_path.relative_to(self._media_dir)
                except ValueError:
                    rel_path = Path(final_path.name)

                # Insert into database
                cursor = conn.execute("""
                    INSERT INTO expressions
                    (sha256, filename, relative_path, media_type, deliver_as_voice,
                     name, description, tags, category, source, file_size_bytes,
                     created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (file_hash, final_path.name, str(rel_path), final_media_type,
                      final_deliver_as_voice, name, description, tags_json,
                      category, source, file_size, now, now))
                conn.commit()

                expr_id = cursor.lastrowid

                result = {
                    "id": expr_id,
                    "sha256": file_hash,
                    "filename": final_path.name,
                    "relative_path": str(rel_path),
                    "media_type": final_media_type,
                    "deliver_as_voice": final_deliver_as_voice,
                    "name": name,
                    "description": description,
                    "tags": tags or [],
                    "category": category,
                    "source": source,
                    "file_size_bytes": file_size,
                    "created_at": now,
                    "updated_at": now,
                    "deduplicated": False,
                    "file_path": str(final_path),
                }
                if conversion_note:
                    result["note"] = conversion_note
                return result

        except Exception as e:
            return {"error": f"Save failed: {e}"}

    def search(
        self,
        query: str = "",
        media_type: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 5,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Ranked search across tags, name, category, description."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                # Build WHERE clause
                conditions = []
                params = []

                if query:
                    # Search in tags, name, description, category
                    like = f"%{query.lower()}%"
                    conditions.append("""
                        (LOWER(tags) LIKE ? OR LOWER(name) LIKE ?
                         OR LOWER(description) LIKE ? OR LOWER(category) LIKE ?)
                    """)
                    params.extend([like, like, like, like])

                if media_type:
                    conditions.append("media_type = ?")
                    params.append(media_type)

                if category:
                    conditions.append("category = ?")
                    params.append(category)

                where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

                # Simple ranking: prefer exact tag matches, then name, then description
                # We'll do post-query ranking in Python for simplicity
                sql = f"""
                    SELECT * FROM expressions
                    {where_clause}
                    ORDER BY updated_at DESC
                    LIMIT ? OFFSET ?
                """
                params.extend([limit * 3, offset])  # Fetch more for ranking
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()

            expressions = [self._row_to_expression(row).to_dict() for row in rows]

            # Rank results if query provided
            if query:
                expressions = self._rank_results(expressions, query.lower())

            return expressions[:limit]

        except Exception as e:
            return [{"error": f"Search failed: {e}"}]

    def _rank_results(self, expressions: List[Dict], query: str) -> List[Dict]:
        """Rank search results by relevance."""
        def score(expr: Dict) -> int:
            s = 0
            tags = expr.get("tags", [])
            name = expr.get("name", "").lower()
            desc = expr.get("description", "").lower()
            cat = expr.get("category", "").lower()

            # Tag exact match
            if query in tags:
                s += 100
            # Tag partial match
            for tag in tags:
                if query in tag:
                    s += 50
            # Name exact
            if query == name:
                s += 80
            # Name partial
            if query in name:
                s += 40
            # Category exact
            if query == cat:
                s += 30
            # Description
            if query in desc:
                s += 10
            # Recent bonus
            return s

        return sorted(expressions, key=score, reverse=True)

    def list_all(
        self,
        media_type: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """List expressions with optional filters."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                conditions = []
                params = []
                if media_type:
                    conditions.append("media_type = ?")
                    params.append(media_type)
                if category:
                    conditions.append("category = ?")
                    params.append(category)

                where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
                sql = f"""
                    SELECT * FROM expressions
                    {where_clause}
                    ORDER BY updated_at DESC
                    LIMIT ? OFFSET ?
                """
                params.extend([limit, offset])
                cursor = conn.execute(sql, params)
                rows = cursor.fetchall()

            return [self._row_to_expression(row).to_dict() for row in rows]

        except Exception as e:
            return [{"error": f"List failed: {e}"}]

    def get(self, expr_id: int) -> Optional[Dict[str, Any]]:
        """Get a single expression by ID."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                cursor = conn.execute("SELECT * FROM expressions WHERE id = ?", (expr_id,))
                row = cursor.fetchone()
            if row:
                return self._row_to_expression(row).to_dict()
            return None
        except Exception:
            return None

    def update(
        self,
        expr_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        category: Optional[str] = None,
        media_type: Optional[str] = None,
        deliver_as_voice: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Update expression metadata."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                cursor = conn.execute("SELECT * FROM expressions WHERE id = ?", (expr_id,))
                row = cursor.fetchone()
                if not row:
                    return {"error": "Expression not found"}

                expr = self._row_to_expression(row)
                now = datetime.utcnow().isoformat() + "Z"

                update_name = name if name is not None else expr.name
                update_desc = description if description is not None else expr.description
                update_tags = json.dumps(tags) if tags is not None else expr.tags
                update_cat = category if category is not None else expr.category
                update_media = media_type if media_type is not None else expr.media_type
                update_voice = deliver_as_voice if deliver_as_voice is not None else expr.deliver_as_voice

                conn.execute("""
                    UPDATE expressions
                    SET name = ?, description = ?, tags = ?, category = ?,
                        media_type = ?, deliver_as_voice = ?, updated_at = ?
                    WHERE id = ?
                """, (update_name, update_desc, update_tags, update_cat,
                      update_media, update_voice, now, expr_id))
                conn.commit()

            return self.get(expr_id) or {"error": "Update failed"}

        except Exception as e:
            return {"error": f"Update failed: {e}"}

    def delete(self, expr_id: int, delete_file: bool = True) -> Dict[str, Any]:
        """Delete an expression, optionally removing the file."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                cursor = conn.execute("SELECT relative_path FROM expressions WHERE id = ?", (expr_id,))
                row = cursor.fetchone()
                if not row:
                    return {"error": "Expression not found"}

                rel_path = row[0]
                abs_path = self._get_absolute_path(rel_path)

                if delete_file and abs_path.exists():
                    abs_path.unlink()

                conn.execute("DELETE FROM expressions WHERE id = ?", (expr_id,))
                conn.commit()

            return {"success": True, "deleted_id": expr_id}

        except Exception as e:
            return {"error": f"Delete failed: {e}"}

    def sync(self) -> Dict[str, Any]:
        """
        Sync filesystem with database:
        - Add new files found in media_dir
        - Remove database entries for deleted files
        """
        try:
            stats = {"added": 0, "removed": 0, "errors": 0}

            # Get all existing database entries
            with sqlite3.connect(self._db_path) as conn:
                cursor = conn.execute("SELECT id, relative_path FROM expressions")
                db_entries = {row[0]: row[1] for row in cursor.fetchall()}

            # Check for deleted files
            for expr_id, rel_path in db_entries.items():
                abs_path = self._get_absolute_path(rel_path)
                if not abs_path.exists():
                    with sqlite3.connect(self._db_path) as conn:
                        conn.execute("DELETE FROM expressions WHERE id = ?", (expr_id,))
                        conn.commit()
                    stats["removed"] += 1

            # Scan for new files
            for filepath in self._media_dir.rglob("*"):
                if not filepath.is_file():
                    continue

                ext = filepath.suffix.lower()
                if ext not in SUPPORTED_EXTENSIONS:
                    continue

                # Skip if already in DB (by hash)
                file_hash = compute_sha256(filepath)
                with sqlite3.connect(self._db_path) as conn:
                    cursor = conn.execute("SELECT id FROM expressions WHERE sha256 = ?", (file_hash,))
                    if cursor.fetchone():
                        continue

                # Infer metadata from path
                try:
                    rel_path = filepath.relative_to(self._media_dir)
                except ValueError:
                    continue

                category = infer_category_from_path(filepath, self._media_dir)
                tags = infer_tags_from_filename(filepath)
                is_tg_gif = ext in TELEGRAM_GIF_EXTENSIONS
                media_type = infer_media_type(filepath, is_tg_gif)
                deliver_voice = media_type == MEDIA_TYPE_VOICE

                # Save using internal logic (avoid duplicate copy)
                name = filepath.stem
                now = datetime.utcnow().isoformat() + "Z"
                file_size = filepath.stat().st_size
                tags_json = json.dumps(tags)

                # Compute relative path for DB
                try:
                    db_rel_path = filepath.relative_to(self._media_dir)
                except ValueError:
                    db_rel_path = Path(filepath.name)

                with sqlite3.connect(self._db_path) as conn:
                    conn.execute("""
                        INSERT INTO expressions
                        (sha256, filename, relative_path, media_type, deliver_as_voice,
                         name, description, tags, category, source, file_size_bytes,
                         created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (file_hash, filepath.name, str(db_rel_path), media_type,
                          deliver_voice, name, "", tags_json, category, "folder",
                          file_size, now, now))
                    conn.commit()
                stats["added"] += 1

            return stats

        except Exception as e:
            return {"error": f"Sync failed: {e}"}

    def get_stats(self) -> Dict[str, Any]:
        """Get collection statistics."""
        try:
            with sqlite3.connect(self._db_path) as conn:
                cursor = conn.execute("SELECT COUNT(*) FROM expressions")
                total = cursor.fetchone()[0]

                cursor = conn.execute("""
                    SELECT media_type, COUNT(*) FROM expressions GROUP BY media_type
                """)
                by_type = dict(cursor.fetchall())

                cursor = conn.execute("""
                    SELECT category, COUNT(*) FROM expressions GROUP BY category
                """)
                by_category = dict(cursor.fetchall())

                cursor = conn.execute("""
                    SELECT SUM(file_size_bytes) FROM expressions
                """)
                total_size = cursor.fetchone()[0] or 0

            return {
                "total": total,
                "by_media_type": by_type,
                "by_category": by_category,
                "total_size_bytes": total_size,
                "media_dir": str(self._media_dir),
                "db_path": str(self._db_path),
            }
        except Exception as e:
            return {"error": f"Stats failed: {e}"}