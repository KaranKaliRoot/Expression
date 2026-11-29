"""
Expressions plugin for Hermes Agent.
Registers tools, slash command, and bundled skill.
"""

from schemas import ALL_SCHEMAS
from tools import TOOL_HANDLERS
from commands import handle_expressions_command

# Module-level storage cache (one per process, shared across contexts)
_expressions_storage = None


def _get_storage(ctx):
    """Get or create ExpressionStorage - uses module-level cache."""
    global _expressions_storage
    if _expressions_storage is None:
        plugin_db = ctx.get_config("plugins.plugin_storage.plugin_db")
        plugin_data_dir = ctx.get_config("plugins.plugin_storage.plugin_data_dir")
        file_safety = ctx.get_config("agent.file_safety.get_read_block_error")
        config = ctx.get_config("plugins.expressions") or {}

        from storage import ExpressionStorage
        _expressions_storage = ExpressionStorage(
            plugin_db_func=plugin_db,
            plugin_data_dir_func=plugin_data_dir,
            file_safety_func=file_safety,
            config=config,
        )
    return _expressions_storage


def register(ctx):
    """
    Register the expressions plugin with Hermes Agent.
    Called by Hermes plugin loader.
    """
    # Wrap handlers to inject shared storage
    def make_handler(handler):
        def wrapped(args, **kwargs):
            kwargs["ctx"] = kwargs.get("ctx") or ctx
            # Inject shared storage
            if "ctx" in kwargs:
                kwargs["ctx"]._expressions_storage = _get_storage(ctx)
            return handler(args, **kwargs)
        return wrapped

    # Register tools under toolset "expressions"
    for schema in ALL_SCHEMAS:
        tool_name = schema["name"]
        handler = TOOL_HANDLERS.get(tool_name)
        if handler:
            ctx.register_tool(
                name=tool_name,
                schema=schema,
                handler=make_handler(handler),
                toolset="expressions",
            )

    # Register /expressions slash command (wrap to inject shared storage)
    def wrapped_command(args, ctx_arg):
        ctx_arg._expressions_storage = _get_storage(ctx)
        return handle_expressions_command(args, ctx_arg)

    ctx.register_command(
        name="expressions",
        handler=wrapped_command,
        description="Manage saved expressions (photos, GIFs, voice clips, etc.)",
    )

    # Register bundled skill
    ctx.register_skill("expressions", "skills/expressions/SKILL.md")