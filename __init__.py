"""
Expressions plugin for Hermes Agent.
Registers tools, slash command, and bundled skill.
"""

from schemas import ALL_SCHEMAS
from tools import TOOL_HANDLERS
from commands import handle_expressions_command


def register(ctx):
    """
    Register the expressions plugin with Hermes Agent.
    Called by Hermes plugin loader.
    """
    # Register tools under toolset "expressions"
    for schema in ALL_SCHEMAS:
        tool_name = schema["name"]
        handler = TOOL_HANDLERS.get(tool_name)
        if handler:
            ctx.register_tool(
                name=tool_name,
                schema=schema,
                handler=handler,
                toolset="expressions",
            )

    # Register /expressions slash command
    ctx.register_command(
        name="expressions",
        handler=handle_expressions_command,
        description="Manage saved expressions (photos, GIFs, voice clips, etc.)",
    )

    # Register bundled skill
    ctx.register_skill("expressions", "skills/expressions/SKILL.md")