"""Serve the approved tools for a single world session over MCP stdio."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import MCPError, types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from ..app_providers.contracts import ToolFailure
from .session import WorldSession
from .world import WorldDefinition, load_world


def create_server(session: WorldSession) -> Server:
    async def list_tools(
        _, _params: types.PaginatedRequestParams | None
    ) -> types.ListToolsResult:
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=tool.id,
                    description=tool.description,
                    input_schema=tool.parameters,
                    output_schema=tool.returns,
                )
                for tool in session.tools()
            ]
        )

    async def call_tool(_, params: types.CallToolRequestParams) -> types.CallToolResult:
        result = session.execute(params.name, params.arguments or {})
        if isinstance(result, ToolFailure):
            if result.error.code == "unknown_tool":
                raise MCPError(types.INVALID_PARAMS, result.error.message)
            return types.CallToolResult(
                is_error=True,
                content=[
                    types.TextContent(type="text", text=result.error.model_dump_json())
                ],
            )
        return types.CallToolResult(
            content=[
                types.TextContent(
                    type="text", text=json.dumps(result.payload, ensure_ascii=False)
                )
            ],
            structured_content=result.payload
            if isinstance(result.payload, dict)
            else None,
        )

    return Server(
        "agent-world-foundry", on_list_tools=list_tools, on_call_tool=call_tool
    )


async def serve_stdio(world: WorldDefinition) -> None:
    with world.open_session() as session:
        server = create_server(session)
        async with stdio_server() as (reader, writer):
            await server.run(reader, writer, server.create_initialization_options())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--world", required=True, type=Path, help="Path to the world bundle"
    )
    args = parser.parse_args()
    asyncio.run(serve_stdio(load_world(args.world)))


if __name__ == "__main__":
    main()
