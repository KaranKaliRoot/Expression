"""
Tool handlers for expressions plugin.
Each handler accepts (args, **kwargs), catches all exceptions,
never raises, and always returns a valid JSON string.
"""

import json
from typing import Dict, Any, Optional
from storage import ExpressionStorage


def _get_storage(ctx) -> ExpressionStorage:
    """Get or create ExpressionStorage from context attribute."""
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


def expression_save(args: Dict[str, Any], **kwargs) -> str:
    """
    Save a media file to the expressions collection.
    Returns JSON with file_path, media_type, deliver_as_voice for Hermes gateway.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))

        source_path = args.get("source_path", "")
        if not source_path:
            return json.dumps({"error": "source_path is required"})

        from pathlib import Path
        result = storage.save(
            source_path=Path(source_path),
            name=args.get("name", ""),
            description=args.get("description", ""),
            tags=args.get("tags", []),
            category=args.get("category", "uncategorized"),
            media_type=args.get("media_type") or None,
            deliver_as_voice=args.get("deliver_as_voice", False),
            source=args.get("source", "telegram"),
            is_telegram_gif=args.get("is_telegram_gif", False),
        )

        # Ensure no MEDIA: strings in response
        return json.dumps(result, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_save failed: {e}"})


def expression_search(args: Dict[str, Any], **kwargs) -> str:
    """
    Search expressions by query with optional filters.
    Returns ranked results with file_path, media_type, deliver_as_voice.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))

        results = storage.search(
            query=args.get("query", ""),
            media_type=args.get("media_type") or None,
            category=args.get("category") or None,
            limit=args.get("limit", 5),
            offset=args.get("offset", 0),
        )

        return json.dumps({"results": results}, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_search failed: {e}"})


def expression_list(args: Dict[str, Any], **kwargs) -> str:
    """
    List expressions with optional filters.
    Returns results with file_path, media_type, deliver_as_voice.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))

        results = storage.list_all(
            media_type=args.get("media_type") or None,
            category=args.get("category") or None,
            limit=args.get("limit", 50),
            offset=args.get("offset", 0),
        )

        return json.dumps({"results": results}, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_list failed: {e}"})


def expression_update(args: Dict[str, Any], **kwargs) -> str:
    """
    Update expression metadata.
    Returns updated expression with file_path, media_type, deliver_as_voice.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))

        expr_id = args.get("id")
        if expr_id is None:
            return json.dumps({"error": "id is required"})

        # Only pass non-empty values
        update_kwargs = {}
        for key in ["name", "description", "tags", "category", "media_type", "deliver_as_voice"]:
            val = args.get(key)
            if val not in (None, "", []):
                update_kwargs[key] = val

        result = storage.update(expr_id, **update_kwargs)
        return json.dumps(result, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_update failed: {e}"})


def expression_delete(args: Dict[str, Any], **kwargs) -> str:
    """
    Delete an expression by ID.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))

        expr_id = args.get("id")
        if expr_id is None:
            return json.dumps({"error": "id is required"})

        delete_file = args.get("delete_file", True)
        result = storage.delete(expr_id, delete_file=delete_file)
        return json.dumps(result, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_delete failed: {e}"})


def expression_sync(args: Dict[str, Any], **kwargs) -> str:
    """
    Synchronize filesystem with database.
    """
    try:
        storage = _get_storage(kwargs.get("ctx"))
        result = storage.sync()
        return json.dumps(result, ensure_ascii=False)

    except Exception as e:
        return json.dumps({"error": f"expression_sync failed: {e}"})


# Tool registration map for __init__.py
TOOL_HANDLERS = {
    "expression_save": expression_save,
    "expression_search": expression_search,
    "expression_list": expression_list,
    "expression_update": expression_update,
    "expression_delete": expression_delete,
    "expression_sync": expression_sync,
}