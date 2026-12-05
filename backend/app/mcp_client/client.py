"""Minimal MCP stdio client: spawns the timeseries-data server and calls tools."""

from __future__ import annotations

import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER_MODULE = "app.mcp_servers.timeseries_data.server"


def _params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", SERVER_MODULE],
        env=dict(os.environ),
    )


async def list_tools() -> list[dict]:
    async with stdio_client(_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            return [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.inputSchema,
                }
                for tool in result.tools
            ]


async def call_tool(name: str, arguments: dict | None = None) -> dict:
    async with stdio_client(_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments or {})
            text = "\n".join(getattr(c, "text", "") for c in result.content if getattr(c, "text", None))
            parsed = None
            try:
                parsed = json.loads(text) if text else None
            except ValueError:
                parsed = None
            return {
                "ok": not bool(result.isError),
                "result": parsed if parsed is not None else text,
            }
