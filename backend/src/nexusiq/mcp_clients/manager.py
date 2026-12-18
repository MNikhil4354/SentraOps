"""MCP Client Manager connecting FastAPI/LangGraph to olist-intel and olist-ops MCP servers."""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import anyio
import httpx2
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from nexusiq.config import PROJECT_ROOT, Settings

SERVER_SCRIPT = PROJECT_ROOT / "mcp_servers" / "olist_intel" / "server.py"
OPS_SERVER_SCRIPT = PROJECT_ROOT / "mcp_servers" / "olist_ops" / "server.py"


def _parse_tool_result(result: types.CallToolResult) -> dict[str, Any]:
    """Extract structured or JSON-encoded text content from an MCP CallToolResult."""
    if result.is_error:
        err_text = " ".join(
            block.text for block in result.content if isinstance(block, types.TextContent)
        )
        raise RuntimeError(f"MCP tool execution failed: {err_text or 'unknown error'}")

    if result.structured_content is not None:
        return dict(result.structured_content)

    text_blocks = [
        block.text for block in result.content if isinstance(block, types.TextContent)
    ]
    joined = "\n".join(text_blocks).strip()
    if not joined:
        return {"result": None}
    try:
        parsed = json.loads(joined)
        if isinstance(parsed, dict):
            return parsed
        return {"result": parsed}
    except json.JSONDecodeError:
        return {"text": joined}


def _unwrap_exception_group(exc: BaseException) -> BaseException:
    """Unwrap single-leaf ExceptionGroups created by anyio TaskGroups."""
    current = exc
    while isinstance(current, BaseExceptionGroup) and len(current.exceptions) == 1:
        current = current.exceptions[0]
    return current


class OlistMCPClientManager:
    """Manages capability discovery, resource reads, and tool calls against MCP servers."""

    def __init__(
        self,
        settings: Settings,
        server_script: Path = SERVER_SCRIPT,
        http_url: str | None = None,
    ) -> None:
        self.settings = settings
        self.server_script = server_script
        self.http_url = http_url

    def _resolve_http_url(self) -> str:
        if self.http_url:
            return self.http_url
        if self.server_script == OPS_SERVER_SCRIPT:
            return self.settings.mcp_olist_ops_url
        return self.settings.mcp_olist_intel_url

    async def _run_with_session(
        self,
        fn: Callable[[ClientSession], Awaitable[Any]],
    ) -> Any:
        try:
            if self.settings.mcp_transport == "streamable-http":
                async with httpx2.AsyncClient(
                    timeout=httpx2.Timeout(30.0, read=60.0),
                ) as http_client:
                    async with streamable_http_client(
                        self._resolve_http_url(),
                        http_client=http_client,
                    ) as (read_stream, write_stream):
                        async with ClientSession(read_stream, write_stream) as session:
                            await session.initialize()
                            return await fn(session)

            server_params = StdioServerParameters(
                command=sys.executable,
                args=[str(self.server_script), "--transport", "stdio"],
            )

            async def _run_stdio() -> Any:
                async with stdio_client(server_params) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        return await fn(session)

            # On Windows, psycopg requires SelectorEventLoop while asyncio subprocesses
            # require ProactorEventLoop; run stdio subprocesses in a worker thread with Proactor.
            if sys.platform == "win32":
                def _thread_target() -> Any:
                    return asyncio.run(
                        _run_stdio(),
                        loop_factory=asyncio.ProactorEventLoop,
                    )

                return await anyio.to_thread.run_sync(_thread_target)

            return await _run_stdio()
        except BaseExceptionGroup as eg:
            raise _unwrap_exception_group(eg) from None

    async def list_tools(self) -> list[dict[str, Any]]:
        """Discover available tools and their JSON schemas from the MCP server."""
        async def _op(session: ClientSession) -> list[dict[str, Any]]:
            result = await session.list_tools()
            return [
                {
                    "name": tool.name,
                    "description": tool.description or "",
                    "input_schema": tool.input_schema,
                }
                for tool in result.tools
            ]

        tools: list[dict[str, Any]] = await self._run_with_session(_op)
        return tools

    async def read_resource(self, uri: str) -> str:
        """Read a text resource exposed by the MCP server."""
        async def _op(session: ClientSession) -> str:
            res = await session.read_resource(uri)
            parts = [
                item.text
                for item in res.contents
                if isinstance(item, types.TextResourceContents)
            ]
            return "\n".join(parts)

        text: str = await self._run_with_session(_op)
        return text

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a named MCP tool with arguments and return parsed output."""
        async def _op(session: ClientSession) -> dict[str, Any]:
            result = await session.call_tool(tool_name, arguments=arguments or {})
            if not isinstance(result, types.CallToolResult):
                raise RuntimeError(f"Unexpected MCP response type: {type(result).__name__}")
            return _parse_tool_result(result)

        output: dict[str, Any] = await self._run_with_session(_op)
        return output
