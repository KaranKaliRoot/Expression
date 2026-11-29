"""
Slash command handler for /expressions.
Returns plain formatted text without using print().
"""

import json
from typing import Dict, Any, List
from storage import ExpressionStorage


def _get_storage(ctx) -> ExpressionStorage:
    """Get or create ExpressionStorage from context."""
    if not hasattr(ctx, "_expressions_storage"):
        plugin_db = ctx.get_config("plugins.plugin_storage.plugin_db")
        plugin_data_dir = ctx.get_config("plugins.plugin_storage.plugin_data_dir")
        file_safety = ctx.get_config("agent.file_safety.get_read_block_error")
        config = ctx.get_config("plugins.expressions") or {}

        ctx._expressions_storage = ExpressionStorage(
            plugin_db_func=plugin_db,
            plugin_data_dir_func=plugin_data_dir,
            file_safety_func=file_safety,
            config=config,
        )
    return ctx._expressions_storage


def handle_expressions_command(args: List[str], ctx) -> str:
    """
    Handle /expressions slash command.
    Subcommands: stats, list [type], search <query>, sync, path, help
    """
    if not args:
        return _help_text()

    subcommand = args[0].lower()
    storage = _get_storage(ctx)

    try:
        if subcommand == "help":
            return _help_text()

        elif subcommand == "stats":
            return _format_stats(storage.get_stats())

        elif subcommand == "path":
            stats = storage.get_stats()
            return f"Media directory: {stats.get('media_dir', 'unknown')}\nDatabase: {stats.get('db_path', 'unknown')}"

        elif subcommand == "sync":
            result = storage.sync()
            if "error" in result:
                return f"Sync failed: {result['error']}"
            return (
                f"Sync complete:\n"
                f"  Added: {result.get('added', 0)}\n"
                f"  Removed: {result.get('removed', 0)}\n"
                f"  Errors: {result.get('errors', 0)}"
            )

        elif subcommand == "list":
            media_type = args[1] if len(args) > 1 else None
            if media_type and media_type not in ("photo", "gif", "video", "voice", "audio"):
                return f"Unknown media type: {media_type}. Use: photo, gif, video, voice, audio"
            results = storage.list_all(media_type=media_type, limit=20)
            return _format_list(results, media_type)

        elif subcommand == "search":
            if len(args) < 2:
                return "Usage: /expressions search <query>"
            query = " ".join(args[1:])
            results = storage.search(query=query, limit=10)
            return _format_search(results, query)

        else:
            return f"Unknown subcommand: {subcommand}\n{_help_text()}"

    except Exception as e:
        return f"Command failed: {e}"


def _help_text() -> str:
    return (
        "Expressions Plugin Commands:\n"
        "  /expressions stats          - Show collection statistics\n"
        "  /expressions path           - Show media directory and database paths\n"
        "  /expressions sync           - Sync folder drops with database\n"
        "  /expressions list [type]    - List expressions (type: photo, gif, video, voice, audio)\n"
        "  /expressions search <query> - Search expressions by tags/name/description\n"
        "  /expressions help           - Show this help"
    )


def _format_stats(stats: Dict[str, Any]) -> str:
    if "error" in stats:
        return f"Stats error: {stats['error']}"

    lines = [
        f"Total expressions: {stats.get('total', 0)}",
        f"Total size: {_format_bytes(stats.get('total_size_bytes', 0))}",
        "",
        "By media type:",
    ]
    for mtype, count in stats.get("by_media_type", {}).items():
        lines.append(f"  {mtype}: {count}")

    lines.append("")
    lines.append("By category:")
    for cat, count in stats.get("by_category", {}).items():
        lines.append(f"  {cat}: {count}")

    return "\n".join(lines)


def _format_list(results: List[Dict], media_type: str = None) -> str:
    if not results or ("error" in results[0] if results else False):
        return "No expressions found." if results else "No expressions found."

    if "error" in results[0]:
        return f"Error: {results[0]['error']}"

    lines = [f"Expressions{f' ({media_type})' if media_type else ''}:"]
    for expr in results:
        tags = ", ".join(expr.get("tags", [])[:3])
        voice = " 🎤" if expr.get("deliver_as_voice") else ""
        lines.append(
            f"  #{expr['id']} [{expr['media_type']}] {expr['name'] or expr['filename']}{voice}"
            f"  ({expr['category']})"
            + (f"  Tags: {tags}" if tags else "")
        )
    return "\n".join(lines)


def _format_search(results: List[Dict], query: str) -> str:
    if not results or ("error" in results[0] if results else False):
        return f"No results for '{query}'."

    if "error" in results[0]:
        return f"Search error: {results[0]['error']}"

    lines = [f"Search results for '{query}':"]
    for expr in results:
        tags = ", ".join(expr.get("tags", [])[:3])
        voice = " 🎤" if expr.get("deliver_as_voice") else ""
        lines.append(
            f"  #{expr['id']} [{expr['media_type']}] {expr['name'] or expr['filename']}{voice}"
            f"  ({expr['category']})"
            + (f"  Tags: {tags}" if tags else "")
        )
    return "\n".join(lines)


def _format_bytes(size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"