from __future__ import annotations

import asyncio
import itertools
import json
import time
from email.utils import parsedate_to_datetime
from typing import Any

import aiohttp

_TRANSIENT_NETWORK_ERRORS = (aiohttp.ClientConnectionError, aiohttp.ServerDisconnectedError)
_IDEMPOTENT_METHODS = frozenset({"initialize", "tools/list", "ping"})


class MCPError(RuntimeError):
    pass


class MCPRateLimited(MCPError):
    """HTTP 429 from the bridge. ``retry_after`` is seconds (0 = unknown)."""

    def __init__(self, message: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.retry_after = max(0.0, float(retry_after))


class _SessionGone(MCPError):
    # Subclasses MCPError so a session that dies again mid-retry surfaces as a
    # normal bridge error (handled by callers) instead of an unknown exception
    # type that aborts the whole generation run.
    pass


class MCPClient:
    """MCP Streamable HTTP client for the mcp-mobile bridge.

    Hardening on top of the original minimal client:

    - ``ping()`` health check with round-trip latency
    - per-call timeout override (``call_tool(..., timeout=...)``)
    - HTTP 429 surfaces as ``MCPRateLimited`` carrying ``retry_after``
    - one bounded retry with backoff for idempotent requests
      (initialize / tools/list / ping) on transient connection loss;
      ``tools/call`` is NEVER replayed automatically (side effects)
    - server-negotiated protocol version is remembered and reused
    - stricter SSE parsing (event lines, comments, CRLF, multi-block)
    - ``call_tool_result()`` exposes the raw result including
      ``structuredContent`` (MCP 2025-06-18)
    """

    def __init__(
        self,
        url: str,
        token: str = "",
        timeout: int = 180,
        protocol_version: str = "2025-06-18",
    ) -> None:
        self.url = url
        self.token = token
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.protocol_version = protocol_version
        self.negotiated_version = protocol_version
        self.session_id: str | None = None
        self._ids = itertools.count(1)
        self._http: aiohttp.ClientSession | None = None
        self._init_lock = asyncio.Lock()
        self._initialized = False
        self.server_info: dict[str, Any] = {}
        self.tools: list[str] = []
        self.tool_defs: dict[str, dict[str, Any]] = {}
        self.last_error: str = ""

    async def __aenter__(self) -> "MCPClient":
        self._http = aiohttp.ClientSession(timeout=self.timeout)
        try:
            await self.initialize()
        except BaseException:
            await self._http.close()
            self._http = None
            self._initialized = False
            raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._http is not None:
            await self._http.close()
            self._http = None
        self._initialized = False

    def _headers(self) -> dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": self.negotiated_version,
        }
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    async def _http_session(self) -> aiohttp.ClientSession:
        if self._http is None:
            self._http = aiohttp.ClientSession(timeout=self.timeout)
        return self._http

    @staticmethod
    def _parse_sse(body: str) -> list[dict[str, Any]]:
        """Parse an SSE stream body into JSON messages.

        Handles: ``data:`` with or without a space, multi-block streams,
        ``event:``/``id:``/comment lines (ignored), CRLF line endings, and a
        trailing block without a blank-line terminator.
        """
        messages: list[dict[str, Any]] = []
        data_lines: list[str] = []

        def flush() -> None:
            if not data_lines:
                return
            payload = "\n".join(data_lines).strip()
            data_lines.clear()
            if payload and payload != "[DONE]":
                try:
                    messages.append(json.loads(payload))
                except json.JSONDecodeError:
                    pass

        for line in body.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
            elif line.startswith(":"):
                continue  # SSE comment / heartbeat
            elif not line.strip():
                flush()
            # event:/id:/retry: lines carry no JSON payload for us
        flush()
        return messages

    async def _post(
        self, payload: dict[str, Any], timeout: float | None = None
    ) -> dict[str, Any] | None:
        http = await self._http_session()
        request_timeout = (
            aiohttp.ClientTimeout(total=timeout) if timeout else self.timeout
        )
        async with http.post(
            self.url, json=payload, headers=self._headers(), timeout=request_timeout
        ) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self.session_id = sid
            if resp.status == 202:
                return None
            if resp.status in (404, 410):
                text = await resp.text()
                raise _SessionGone(f"{resp.status}: {text[:200]}")
            if resp.status == 429:
                raise MCPRateLimited(
                    "HTTP 429: bridge rate-limited the request",
                    _retry_after_seconds(resp.headers.get("Retry-After")),
                )
            if resp.status >= 400:
                text = await resp.text()
                raise MCPError(f"HTTP {resp.status}: {text[:500]}")
            ctype = resp.headers.get("Content-Type", "")
            body = await resp.text()
            if "text/event-stream" in ctype:
                messages = self._parse_sse(body)
                for msg in messages:
                    if msg.get("id") == payload.get("id"):
                        return msg
                return None
            if not body.strip():
                return None
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                messages = self._parse_sse(body)
                return messages[-1] if messages else None

    async def _request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": next(self._ids),
            "method": method,
        }
        if params is not None:
            payload["params"] = params
        try:
            msg = await self._post_once(payload, method, timeout)
        except _SessionGone:
            self._initialized = False
            self.session_id = None
            if method != "initialize":
                await self.initialize()
            if method == "tools/call":
                raise MCPError("MCP session expired; tool call was not replayed. Re-select the client before retrying.")
            payload["id"] = next(self._ids)
            msg = await self._post_once(payload, method, timeout)
        if msg is None:
            raise MCPError(f"empty response for {method}")
        if not isinstance(msg, dict) or msg.get("id") != payload["id"]:
            raise MCPError(f"mismatched or malformed response for {method}")
        if "error" in msg:
            err = msg["error"]
            raise MCPError(f"{method}: {err.get('message', err)}")
        return msg.get("result")

    async def _post_once(
        self, payload: dict[str, Any], method: str, timeout: float | None
    ) -> dict[str, Any] | None:
        """One POST, with one bounded transient retry for idempotent methods.

        ``tools/call`` and notifications are never retried here: a replayed
        tool call could double-execute gameplay actions.
        """
        try:
            return await self._post(payload, timeout)
        except MCPRateLimited:
            raise  # caller decides; never auto-hammer a throttled bridge
        except _TRANSIENT_NETWORK_ERRORS as exc:
            if method not in _IDEMPOTENT_METHODS:
                raise
            self.last_error = f"{type(exc).__name__}: {exc}"
            await asyncio.sleep(0.5)
            return await self._post(payload, timeout)

    async def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        try:
            await self._post(payload)
        except _SessionGone:
            pass

    async def initialize(self) -> None:
        async with self._init_lock:
            if self._initialized:
                return
            result = await self._request(
                "initialize",
                {
                    "protocolVersion": self.protocol_version,
                    "capabilities": {},
                    "clientInfo": {"name": "scriptbot", "version": "1.1.0"},
                },
            )
            self.server_info = result or {}
            version = self.server_info.get("protocolVersion")
            if isinstance(version, str) and version.strip():
                self.negotiated_version = version.strip()
            await self._notify("notifications/initialized")
            self._initialized = True

    async def ping(self, timeout: float = 10.0) -> float:
        """Health check. Returns the round-trip latency in seconds.

        Raises MCPError when the bridge does not answer pong within the
        per-call timeout; never mutates bridge or client state.
        """
        started = time.monotonic()
        await self._request("ping", {}, timeout=timeout)
        return time.monotonic() - started

    async def list_tools(self) -> list[str]:
        result = await self._request("tools/list", {})
        tools = (result or {}).get("tools", [])
        self.tool_defs = {
            str(t.get("name")): t for t in tools if isinstance(t, dict) and t.get("name")
        }
        self.tools = list(self.tool_defs)
        return self.tools

    def find_tool(self, *candidates: str) -> str | None:
        normalized = {
            name.replace("_", "-").lower(): name for name in self.tool_defs
        }
        for cand in candidates:
            key = cand.replace("_", "-").lower()
            if key in normalized:
                return normalized[key]
        for cand in candidates:
            key = cand.replace("_", "-").lower()
            for norm, name in normalized.items():
                # Allow an explicit server namespace, never a substring such
                # as execute in delete-and-execute or execute-file-preview.
                if any(norm.endswith(separator + key) for separator in ("--", ":", "/", ".")):
                    return name
        return None

    def arg_key(self, tool: str, *candidates: str) -> str | None:
        schema = self.tool_defs.get(tool, {}).get("inputSchema") or {}
        props = schema.get("properties") or {}
        if not props:
            return candidates[0] if candidates else None
        for cand in candidates:
            if cand in props:
                return cand
        return None

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> str:
        result = await self._request(
            "tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout
        )
        if not result:
            return ""
        if result.get("isError"):
            return f"ERROR: {_content_text(result)}"
        return _content_text(result)

    async def call_tool_result(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """Full tool result: content items plus any structuredContent."""
        result = await self._request(
            "tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout
        )
        if not isinstance(result, dict):
            return {}
        return result


def _retry_after_seconds(raw: str | None) -> float:
    """Parse a Retry-After header (delta-seconds or HTTP-date). 0 when unknown."""
    if not raw:
        return 0.0
    value = raw.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return 0.0
    try:
        return max(0.0, (when - parsedate_to_datetime(
            time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime()))).total_seconds())
    except (TypeError, ValueError):
        return 0.0


def _content_text(result: dict[str, Any]) -> str:
    content = result.get("content")
    if isinstance(content, str):
        return content
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and structured:
        # MCP 2025-06-18: a tool may answer with structuredContent only.
        return json.dumps(structured, ensure_ascii=False)[:20000]
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text":
                    parts.append(str(item.get("text", "")))
                elif item.get("type") == "resource":
                    parts.append(str(item.get("resource", {}).get("text", "")))
        return "\n".join(p for p in parts if p)
    return json.dumps(result, ensure_ascii=False)[:20000]
