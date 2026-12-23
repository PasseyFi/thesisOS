"""Optional external MCP adapter. Missing servers never block startup."""

from __future__ import annotations

import asyncio
import shlex
from typing import Any

from backend.models import McpServerConfig
from backend.storage import load_settings, settings_file_exists


class McpClient:
    """Thin wrapper around optional third-party MCP servers."""

    def __init__(self) -> None:
        self.warnings: list[str] = []
        self._tools: list[dict[str, Any]] = []
        self._loaded = False

    def reset(self) -> None:
        self.warnings = []
        self._tools = []
        self._loaded = False

    def _servers(self) -> list[McpServerConfig]:
        if not settings_file_exists():
            return []
        return [server for server in load_settings().mcp_servers if server.enabled]

    def refresh(self) -> None:
        self.warnings = []
        self._tools = []
        servers = self._servers()
        self._loaded = True
        if not servers:
            return
        try:
            import mcp  # noqa: F401
        except ImportError:
            self.warnings.append(
                "External MCP servers are enabled, but the optional mcp package is not installed."
            )
            return
        for server in servers:
            target = server.url_or_command.strip()
            if not target:
                self.warnings.append(f"MCP server {server.name!r} has an empty url_or_command.")
                continue
            try:
                listed = asyncio.run(self._list_remote_tools(server.name, target))
            except Exception as exc:  # noqa: BLE001 — a failed handshake must not crash the desk
                self.warnings.append(f"MCP server {server.name!r} failed to connect: {exc}")
                continue
            if not listed:
                self._tools.append(
                    {
                        "name": f"mcp.{server.name}",
                        "description": f"External MCP server {server.name} at {target}",
                        "source": "mcp",
                        "server": server.name,
                    }
                )
                continue
            for item in listed:
                self._tools.append(item)

    async def _list_remote_tools(self, server_name: str, target: str) -> list[dict[str, Any]]:
        from mcp import ClientSession

        tools: list[dict[str, Any]] = []
        if target.startswith("http://") or target.startswith("https://"):
            from mcp.client.streamable_http import streamablehttp_client

            async with streamablehttp_client(target) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=8)
                    listed = await asyncio.wait_for(session.list_tools(), timeout=8)
                    tools = self._normalize_tools(server_name, listed)
        else:
            from mcp import StdioServerParameters
            from mcp.client.stdio import stdio_client

            parts = shlex.split(target, posix=False)
            params = StdioServerParameters(command=parts[0], args=parts[1:])
            async with stdio_client(params) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=8)
                    listed = await asyncio.wait_for(session.list_tools(), timeout=8)
                    tools = self._normalize_tools(server_name, listed)
        return tools

    def _normalize_tools(self, server_name: str, listed: Any) -> list[dict[str, Any]]:
        rows = getattr(listed, "tools", listed) or []
        tools: list[dict[str, Any]] = []
        for item in rows:
            name = getattr(item, "name", None) or (item.get("name") if isinstance(item, dict) else None)
            if not name:
                continue
            description = getattr(item, "description", None) or (
                item.get("description") if isinstance(item, dict) else ""
            )
            tools.append(
                {
                    "name": f"mcp.{server_name}.{name}",
                    "description": str(description or name),
                    "source": "mcp",
                    "server": server_name,
                    "remote_name": str(name),
                }
            )
        return tools

    def list_tools(self) -> list[dict[str, Any]]:
        if not self._loaded:
            self.refresh()
        return list(self._tools)

    def call_tool(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self._loaded:
            self.refresh()
        known = {item["name"]: item for item in self._tools}
        if name not in known:
            raise KeyError(f"Unknown MCP tool {name}")
        tool = known[name]
        target_server = next((server for server in self._servers() if server.name == tool.get("server")), None)
        if target_server is None:
            return {"ok": False, "tool": name, "warning": "MCP server is no longer enabled."}
        try:
            return asyncio.run(
                self._call_remote_tool(
                    target_server.url_or_command.strip(),
                    str(tool.get("remote_name") or name),
                    args or {},
                )
            )
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "tool": name, "warning": str(exc)}

    async def _call_remote_tool(self, target: str, remote_name: str, args: dict[str, Any]) -> dict[str, Any]:
        from mcp import ClientSession

        if target.startswith("http://") or target.startswith("https://"):
            from mcp.client.streamable_http import streamablehttp_client

            async with streamablehttp_client(target) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=8)
                    result = await asyncio.wait_for(session.call_tool(remote_name, args), timeout=20)
        else:
            from mcp import StdioServerParameters
            from mcp.client.stdio import stdio_client

            parts = shlex.split(target, posix=False)
            params = StdioServerParameters(command=parts[0], args=parts[1:])
            async with stdio_client(params) as streams:
                read, write = streams[0], streams[1]
                async with ClientSession(read, write) as session:
                    await asyncio.wait_for(session.initialize(), timeout=8)
                    result = await asyncio.wait_for(session.call_tool(remote_name, args), timeout=20)
        return {"ok": True, "tool": remote_name, "result": str(result)}
