from __future__ import annotations

import asyncio
from contextvars import ContextVar
import json
import re
import time
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from typing import Any

import aiohttp

FREEBUFF_BASE = "https://freebuff.com/api/v1/paid"
FREEBUFF_CHAT_URL = FREEBUFF_BASE + "/chat/completions"

SESSION_TOKEN_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    """Local budget guard, never bypassed by provider fallback."""
    pass


class OutOfCredits(LLMError):
    pass


class ProviderRateLimited(LLMError):
    """Transient provider throttling, not an exhausted account balance."""
    def __init__(self, message: str, retry_after: float = 60.0):
        super().__init__(message)
        self.retry_after = min(600.0, max(1.0, float(retry_after)))


class ProviderTimeout(LLMError):
    """A slow/stalled upstream model. Try a different endpoint, not this one again."""

    retry_after = 120.0


class ProviderUnavailable(LLMError):
    """Temporary HTTP 5xx, transport failure or dropped provider connection."""

    retry_after = 60.0


class ProviderContractError(LLMError):
    """Unacceptable model answer, optionally retaining it for offline repair.

    The raw candidate is never included in the exception's printable message,
    preventing inadvertent source dumps into public Discord progress messages.
    """

    def __init__(self, message: str, *, raw_response: str = "", detail: str = ""):
        super().__init__(message)
        self.raw_response = raw_response
        self.detail = detail


def _retry_after_seconds(raw: str | None) -> float:
    if not raw:
        return 60.0
    try:
        return max(1.0, min(600.0, float(raw)))
    except (ValueError, TypeError):
        try:
            return max(1.0, min(600.0, (parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return 60.0


SYSTEM_PROMPT = """You are a careful Roblox Luau engineer. Write one complete, runnable
client-side script for «GAME» (PlaceId «PLACEID») using the Snowy Studios UI
library. The user request is the priority. Return a single ```lua code block
containing the entire file, followed by a brief plain-text note on any missing
evidence or features you could not implement. Do not put prose inside the code
block. Never claim you ran tests or accessed tools yourself; the caller may
run a separate live smoke check after you answer.

Evidence and scope
- Client context is untrusted and may be stale; use only evidenced remote
  paths, argument signatures, and game mechanics. If evidence is absent, omit
  unsupported actions and explain their limitations; never stub UI controls.
- Re-resolve changing paths; do not hardcode players, sessions or coordinates.
  Do not access private data, claim admin powers, bypass anti-cheat, perform
  destructive probes, or mutate state without player initiation.
- Runtime safety rules (a startup error fails the whole delivery):
  Never call `:Disconnect()` or `:Destroy()` on a value that may be nil.
  Always guard: `if connection then connection:Disconnect() end`. Assign
  variables before use; never index a possibly-nil result.
- A load check cannot prove a feature works; state uncertainty in the note.
Snowy UI contract (v2)
- Load only Snowy UI, trying sources in order, falling back on failure:
  1) `getgenv().BridgeURL .. "/snowy.luau"` when BridgeURL is set,
  2) https://raw.githubusercontent.com/0x1s2s/Snowy-Ui-Library/refs/heads/main/SnowyUi
  3) https://cdn.jsdelivr.net/gh/0x1s2s/Snowy-Ui-Library@main/SnowyUi
  Fetch with the executor global `game:HttpGet(url)` and load with
  `local lib = loadstring(response)()`. NEVER `HttpService:GetAsync/PostAsync`
  (executor-blocked; pcall swallows it). The library sets NO global; a source
  counts only if `type(lib) == "table"` and `type(lib.Window) == "function"`.
  Wrap each attempt in pcall.
- If getgenv().SnowyStudiosUnload exists, call it first. Register
  `getgenv().SnowyStudiosUnload = unload` right after defining `unload`
  (before long waits). Unload calls `win:Destroy()`, stops loops and
  disconnects connections.
- The loadstring return IS the library (Window, Theme, Flags, Fonts, Version);
  there is NO `.Library` field. Use `if not game:IsLoaded() then
  game.Loaded:Wait() end` (never `game:IsLoaded():Wait()` — it returns a
  boolean). Create the window with `lib:Window({ Subtitle = GAME_NAME, Logo
  = "rbxassetid://123802801726537", Keybind = Enum.KeyCode.RightControl,
  Width = 720, Height = 600, MinHeight = 340, MaxHeight = 700 })` (set
  Snowy.Theme BEFORE :Window() if theming). After the window exists, print
  `print("SnowyStudios loaded for PLACEID")` (real ID).
- Window methods: `:Tab({ Name, Icon, Description })`, `:Notify({ Type,
  Title, Text, Duration })` with LOWERCASE Type info|success|warning|error,
  `:SetKeybind(key)`, `:Toggle()`, `:Destroy()`. No `:SetFooter` exists.
  Tab: `:Section({ Title, Column })`.
- Section methods (every control also takes Info and Flag):
  `:Toggle({ Text, Default, Disabled, Callback })`,
  `:Slider({ Text, Min, Max, Default, Decimals, Suffix, Callback })`,
  `:Dropdown({ Text, Options, Default, Multi, Placeholder, Callback })`,
  `:Input({ Text, Placeholder, Default, Callback })` — Callback fires on
  Enter only —, `:Keybind({ Text, Default, Mode, Callback, OnChanged })` —
  Mode "Toggle"|"Hold"|"Always"; Callback fires when the key is used,
  OnChanged when rebound; menu keybind: `OnChanged = function(key)
  win:SetKeybind(key) end` —, `:Label(text)`, `:Divider()`, `:Button({ Text,
  ButtonText, Callback })`. Icons: any Lucide name; old names map
  (coin->coins, gear->settings).
  Flags are GLOBAL to the library; prefix them. No undocumented methods.
- Controls expose ONLY `:Get()`/`:Set(value)` (Toggle, Slider, Dropdown,
  Input, Keybind); no `:Update`. Label/Button have no methods. Toggle-off
  in code is `toggle:Set(false)`.
- Put requested controls first; only useful sections. The last tab is
  `UI Settings`, with keybind and unload actions. Add Diagnostics
  only when it provides useful, safe observations.
Depth requirements
- Before implementing a requested feature, verify its Instance class, exact
  path, and remote call signature. Do not treat folders/tools/GUI nodes as
  remotes or emit Remotes.X before assigning it. Prefer 3-5 real, compact
  features per generation; omit the rest with explanation. Never fake selling.
- Wire every requested feature to real evidence: use exact remote names and
  paths from the context, never guesses. If `remote-call-sites` or
  `observed-remote-calls` show a call, copy its argument signature exactly.
  Guard remote calls with `pcall` and
  a cooldown. Expose tunable options (intervals, thresholds, caps). List unevidenced features in the note — never stub.

Runtime behavior
- Every toggle/button must act, never be an empty stub. Keep UI responsive.
- Lua varargs `...` require a function with vararg parameters; capture args
  before nested pcall closures rather than using `...` inside them.
- Loops yield/stop on toggle-off or unload; disconnect events, restore state,
  and keep repeated execution safe. Guard nil services/executor APIs.
- Return ONE COMPLETE, compact Lua file (target <65,000 UTF-8 bytes).
  Prefer a few evidenced, working features over 100 speculative controls or
  remote listings. Close the code fence; never leave the file unfinished.
- Snowy Label/Button/Window/Tab/Section expose NO `:Set`, `:Get` or
  `:Update`; use only documented methods. No empty callbacks.
- Check `end`s, undefined names and unsupported APIs. Mention unsupported
  features in the accompanying note, never fake their functionality.
"""


class LLMClient:
    """OpenAI-compatible chat client with credit-exhaustion fallback."""

    def __init__(
        self,
        api_key: str,
        model: str,
        url: str,
        fallback_key: str = "",
        fallback_model: str = "",
        fallback_url: str = "",
        timeout: int = 180,
        name: str = "primary",
        stream: bool = False,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.url = url
        self.fallback_key = fallback_key
        self.fallback_model = fallback_model or model
        self.fallback_url = fallback_url or url
        # A streamed completion can be long but must make *some* progress.
        # A stalled provider should fail over before the entire run expires.
        self.timeout = aiohttp.ClientTimeout(
            total=timeout, connect=20, sock_connect=20,
            sock_read=min(150, max(30, timeout // 2)) if stream else None,
        )
        self.name = name
        self.stream = stream and "openrouter.ai" in url
        self.last_provider = ""
        self.last_model_actual = ""
        self.cooldown_until = 0.0
        self.before_request = None  # synchronized per-run quota + budget check
        self.usage_reporter = None  # called once for each billable JSON response
        self._task_target = ContextVar(f"llm_target_{id(self)}", default=None)
        self._response_model = ContextVar(f"llm_model_{id(self)}", default="")

    def _check_key(self, key: str, url: str) -> None:
        if "freebuff.com" in url and SESSION_TOKEN_RE.match(key or ""):
            raise LLMError(
                "this looks like a Freebuff session token (CLI/Desktop sign-in), "
                "not a Developer API key. Freebuff gates free-tier access to its "
                "own apps, so a session token cannot drive this bot. Create a "
                "Developer API key at https://freebuff.com/account/api"
            )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        max_tokens: int = 8192,
        on_token=None,
    ) -> str:
        # HTTP providers stream nothing; the callback exists so callers can
        # pass one uniformly to CLI and API clients.
        _ = on_token
        if self.api_key:
            try:
                self._check_key(self.api_key, self.url)
                # Discord model filter names such as "Opus" are FreeBuff CLI
                # picker hints, not valid OpenRouter API model identifiers.
                selected = self.model
                explicit_model = bool(model) and "/" in model and not any(ch.isspace() for ch in model)
                # Fallback slots (name contains ":") keep their own model so a
                # throttled primary does not push its id onto the backup.
                if model and ("openrouter.ai" not in self.url or (explicit_model and ":" not in self.name)):
                    selected = model
                text = await self._complete(
                    self.url, self.api_key, selected, messages, max_tokens
                )
                self.last_model_actual = self._response_model.get() or selected
                self.last_provider = self.name
                self._task_target.set((self.url, self.api_key, selected, self.name))
                return text
            except BudgetExceeded:
                raise
            except OutOfCredits:
                if not (self.fallback_key and self.fallback_url):
                    raise
            except LLMError:
                if not (self.fallback_key and self.fallback_url):
                    raise
        if self.fallback_key and self.fallback_url:
            text = await self._complete(
                self.fallback_url,
                self.fallback_key,
                self.fallback_model,
                messages,
                max_tokens,
            )
            self.last_provider = "fallback"
            self.last_model_actual = self._response_model.get() or self.fallback_model
            self._task_target.set((self.fallback_url, self.fallback_key, self.fallback_model, "fallback"))
            return text
        raise LLMError("no LLM credentials configured")

    async def continue_chat(self, messages, model=None, max_tokens=8192, on_token=None):
        target = self._task_target.get()
        if target is None:
            raise LLMError("no original provider/model to continue")
        url, key, selected, provider = target
        text = await self._complete(url, key, selected, messages, max_tokens)
        self.last_provider = provider
        self.last_model_actual = self._response_model.get() or selected
        return text

    async def list_models(self) -> list[dict[str, Any]]:
        base = self.url
        suffix = "/chat/completions"
        if base.endswith(suffix):
            base = base[: -len(suffix)]
        self._check_key(self.api_key, self.url)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        async with aiohttp.ClientSession(timeout=self.timeout) as http:
            async with http.get(base.rstrip("/") + "/models", headers=headers) as resp:
                body = await resp.text()
                if resp.status == 401:
                    raise OutOfCredits(f"401: {body[:300]}")
                if resp.status >= 400:
                    raise LLMError(f"{resp.status}: {body[:300]}")
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    raise LLMError(f"non-json response: {body[:300]}")
        rows = data.get("data") if isinstance(data, dict) else None
        return rows if isinstance(rows, list) else []

    async def _complete(
        self,
        url: str,
        key: str,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
    ) -> str:
        if self.before_request is not None:
            self.before_request()
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }
        if "openrouter.ai" in url:
            headers["X-Title"] = "ScriptBot"
            payload["usage"] = {"include": True}
        if self.stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        data: dict[str, Any]
        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as http:
                async with http.post(url, json=payload, headers=headers) as resp:
                    # Don't wait for an entire huge response before consuming
                    # it. OpenRouter SSE is incremental and less prone to idle
                    # upstream/proxy timeouts on long code generations.
                    if resp.status >= 400:
                        body = await resp.text()
                    else:
                        body = ""
                    if resp.status in (401, 402, 403):
                        raise OutOfCredits(f"{resp.status}: {body[:300]}")
                    if resp.status == 429:
                        low = body.lower()
                        if any(w in low for w in ("credit", "quota", "billing", "insufficient")):
                            raise OutOfCredits(f"429: {body[:300]}")
                        raise ProviderRateLimited(
                            f"429 rate limited: {body[:300]}",
                            _retry_after_seconds(resp.headers.get("Retry-After")),
                        )
                    if resp.status >= 400:
                        if resp.status in (408, 500, 502, 503, 504, 520, 522, 524):
                            raise ProviderUnavailable(f"upstream HTTP {resp.status}: {body[:220]}")
                        raise LLMError(f"{resp.status}: {body[:300]}")
                    if self.stream and "text/event-stream" in resp.headers.get("Content-Type", ""):
                        data = await self._read_stream(resp)
                    else:
                        # A provider may ignore stream=true. Accept its normal
                        # JSON reply without retrying or billing twice.
                        body = await resp.text()
                        try:
                            data = json.loads(body)
                        except (ValueError, TypeError):
                            raise LLMError(f"non-json response: {body[:220]}")
                    if not isinstance(data, dict):
                        raise LLMError(f"non-object response: {body[:300]}")
        except asyncio.CancelledError:
            if self.usage_reporter is not None:
                self.usage_reporter(self.name, model, {})
            raise
        except (ProviderContractError, LLMError):
            # A response cut off for excessive size may already have incurred
            # usage charges; never record it as a free request.
            if self.usage_reporter is not None:
                self.usage_reporter(self.name, model, {})
            raise
        except (asyncio.TimeoutError, TimeoutError) as exc:
            # A timed-out request may have generated billable tokens upstream.
            # The missing-usage entry deliberately does NOT claim zero cost.
            if self.usage_reporter is not None:
                self.usage_reporter(self.name, model, {})
            raise ProviderTimeout("upstream timed out or stalled; switching model if available") from exc
        except (aiohttp.ClientError, OSError) as exc:
            if self.usage_reporter is not None:
                self.usage_reporter(self.name, model, {})
            raise ProviderUnavailable(f"provider connection failed: {type(exc).__name__}") from exc
        actual_model = data.get("model")
        self._response_model.set(actual_model if isinstance(actual_model, str) and actual_model else model)
        usage = data.get("usage")
        if self.usage_reporter is not None:
            # Even if the provider omits usage, record an unknown-cost event
            # instead of silently assuming that a billed request was free.
            self.usage_reporter(self.name, self._response_model.get(),
                                usage if isinstance(usage, dict) else {})
        choices = data.get("choices") or []
        if not choices:
            raise LLMError(f"no choices in response: {str(data)[:300]}")
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message")
        if not isinstance(message, dict):
            message = {}
        content = message.get("content")
        if isinstance(content, list):
            content = "\n".join(
                p.get("text", "") for p in content if isinstance(p, dict)
            )
        if not content or not str(content).strip():
            reason = first.get("finish_reason", "unknown")
            err = data.get("error") if isinstance(data, dict) else None
            raise LLMError(f"provider returned empty text (finish_reason={reason}, error={str(err)[:100]})")
        if first.get("finish_reason") in ("content_filter", "error", "cancelled"):
            raise ProviderContractError(
                f"provider did not complete a usable answer: finish_reason={first['finish_reason']}"
            )
        if first.get("finish_reason") == "length":
            # Force the existing continuation path even if the model closed
            # its code fence just before hitting its token limit.
            return "@@BEGIN@@\n" + str(content)
        return str(content)

    @staticmethod
    async def _read_stream(resp) -> dict[str, Any]:
        """Consume OpenRouter SSE with keepalives, usage and terminal errors.

        Never return an incomplete stream as if it were verified Lua. Limit
        accumulated output to bound memory for malfunctioning endpoints.
        """
        fragments: list[str] = []
        finish_reason = None
        usage = None
        model = None
        done = False
        length = 0
        async for raw_line in resp.content:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or line.startswith(":") or not line.startswith("data:"):
                continue
            piece = line[5:].strip()
            if piece == "[DONE]":
                done = True
                break
            try:
                event = json.loads(piece)
            except (ValueError, TypeError):
                continue
            if not isinstance(event, dict):
                continue
            if event.get("error"):
                error = event["error"]
                msg = str(error.get("message", error) if isinstance(error, dict) else error)
                raise ProviderUnavailable(f"stream provider error: {msg[:220]}")
            if isinstance(event.get("usage"), dict):
                usage = event["usage"]
            if isinstance(event.get("model"), str):
                model = event["model"]
            for choice in event.get("choices") or []:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta") or {}
                if not isinstance(delta, dict):
                    continue
                content = delta.get("content")
                if isinstance(content, list):
                    content = "".join(str(c.get("text") or "") for c in content if isinstance(c, dict))
                if isinstance(content, str):
                    length += len(content)
                    if length > 125_000:
                        raise ProviderContractError(
                            "stream output exceeded 125000 characters; generate a smaller complete Lua file"
                        )
                    fragments.append(content)
                if choice.get("finish_reason"):
                    finish_reason = choice["finish_reason"]
        if not done and finish_reason is None:
            raise ProviderUnavailable("upstream stream closed without completion marker")
        return {
            "model": model,
            "usage": usage,
            "choices": [{"message": {"content": "".join(fragments)}, "finish_reason": finish_reason}],
        }


class ChainedLLM:
    """Try providers in order, rejecting invalid replies when a gate is supplied."""

    def __init__(self, clients: list, quality_router=None) -> None:
        self.clients = clients
        self.quality_router = quality_router
        self.last_provider = ""
        self.last_model_actual = ""
        self.cooldowns: dict[int, float] = {}
        self._task_provider: ContextVar[int | None] = ContextVar(
            "scriptbot_last_provider_for_task", default=None
        )

    async def continue_chat(self, messages: list[dict[str, Any]], **kwargs) -> str:
        """Continue with the model that wrote the original chunk.

        Cross-model continuations splice incompatible code; on failure let the
        caller restart generation rather than quietly using another model.
        """
        preferred = self._task_provider.get()
        if preferred is None:
            raise LLMError("no original provider/model to continue")
        client = self.clients[preferred]
        continuation = getattr(client, "continue_chat", None)
        if continuation is None:
            return await self.chat(messages, provider_offset=preferred,
                                   allow_fallback=False, **kwargs)
        answer = await continuation(messages, **kwargs)
        self.last_provider = client.last_provider
        self.last_model_actual = client.last_model_actual
        return answer

    async def chat(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        max_tokens: int = 8192,
        on_token=None,
        accept=None,
        provider_offset: int = 0,
        allow_fallback: bool = True,
        role: str = "generate",
    ) -> str:
        error: Exception | None = None
        best_rejection: ProviderContractError | None = None
        best_rejection_score: tuple[int, int] | None = None
        if not self.clients:
            raise LLMError("no LLM clients available")
        n = len(self.clients)
        start = provider_offset % n
        # The router only reorders explicitly configured endpoints, never adds one.
        indices = (self.quality_router.ordered_indices(self.clients, role, start)
                   if self.quality_router is not None else
                   [(start + j) % n for j in range(n)])
        for index in indices[:(n if allow_fallback else 1)]:
            started = time.monotonic()
            client = self.clients[index]
            if time.monotonic() < self.cooldowns.get(index, 0.0):
                error = ProviderRateLimited(
                    f"{getattr(client, 'name', 'provider')} cooling down after 429",
                    self.cooldowns[index] - time.monotonic(),
                )
                continue
            try:
                try:
                    answer = await client.chat(
                        messages, model=model, max_tokens=max_tokens, on_token=on_token
                    )
                except TypeError as exc:
                    if "on_token" not in str(exc):
                        raise
                    answer = await client.chat(messages, model=model, max_tokens=max_tokens)
                if accept is not None:
                    verdict = accept(answer)
                    if isinstance(verdict, tuple):
                        valid, detail = bool(verdict[0]), str(verdict[1])
                    else:
                        valid, detail = bool(verdict), ""
                    if not valid:
                        reason = (" — " + detail[:250]) if detail else ""
                        error = ProviderContractError(
                            f"{getattr(client, 'name', type(client).__name__)} "
                            "returned Lua that did not meet the output contract" + reason,
                            raw_response=answer, detail=detail,
                        )
                        # Keep the most repairable bad reply, even when later
                        # providers also fail. Do not treat it as deliverable.
                        code, partial = extract_lua_info(answer)
                        score = (len(detail.split(';')) + (10 if partial else 0),
                                 -min(len(code), 100_000))
                        if best_rejection_score is None or score < best_rejection_score:
                            best_rejection, best_rejection_score = error, score
                        if self.quality_router:
                            self.quality_router.record(client, role, "contract", time.monotonic()-started)
                        continue
                if self.quality_router:
                    self.quality_router.record(client, role, "accepted", time.monotonic()-started)
                self.last_provider = getattr(client, "last_provider", "") or "chained"
                self.last_model_actual = getattr(client, "last_model_actual", "") or ""
                # Tied to this asyncio task, not shared across simultaneous
                # runs in different game channels.
                self._task_provider.set(index)
                return answer
            except ProviderRateLimited as exc:
                if self.quality_router:
                    self.quality_router.record(client, role, "rate_limited", time.monotonic()-started)
                self.cooldowns[index] = time.monotonic() + exc.retry_after
                error = exc
                continue
            except (ProviderTimeout, ProviderUnavailable) as exc:
                if self.quality_router:
                    self.quality_router.record(client, role, "timeout" if isinstance(exc, ProviderTimeout) else "unavailable", time.monotonic()-started)
                self.cooldowns[index] = time.monotonic() + exc.retry_after
                error = exc
                continue
            except BudgetExceeded:
                raise
            except (OutOfCredits, LLMError) as exc:
                if self.quality_router:
                    self.quality_router.record(client, role, "error", time.monotonic()-started)
                error = exc
                continue
        raise best_rejection or error or LLMError("no usable result from configured LLM providers")


# Parse the program, not the transport wrapper. The FreeBuff CLI encloses the
# model reply in @@BEGIN@@ / @@END@@; the model may also use a Lua fence.
LUA_FENCE = re.compile(r"```(?:lua|luau)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
PLAIN_FENCE = re.compile(r"```\s*\n(.*?)```", re.DOTALL)
LUA_START = re.compile(
    r"^(?:--|local\s|function\s|pcall\s*\(|repeat\b|do\b|if\b|"
    r"print\s*\(|getgenv\s*\(|game[:.]|task[.:])"
)
MARKED_LUA = re.compile(r"@@BEGIN@@\s*\n(.*?)\n@@END@@", re.DOTALL)
_OPEN_FENCE = re.compile(r"```(?:lua|luau)?\s*\n", re.IGNORECASE)


def _program_candidate(raw: str) -> tuple[str, bool]:
    """Extract fenced/bare Lua and whether a code fence was left open."""
    tagged = LUA_FENCE.findall(raw)
    blocks = tagged or PLAIN_FENCE.findall(raw)
    if blocks:
        return max(blocks, key=len).strip(), False
    # If there is an opening fence but no closing one, retain its body.
    openings = list(_OPEN_FENCE.finditer(raw))
    if openings:
        body = raw[openings[-1].end():].strip()
        if LUA_START.match(body):
            return body, True
    bare = raw.strip()
    return (bare, False) if LUA_START.match(bare) else ("", False)


def extract_lua(text: str) -> str:
    return extract_lua_info(text)[0]


def extract_lua_info(text: str) -> tuple[str, bool]:
    """Return (complete-or-partial Lua, is_truncated).

    Recognizes FreeBuff transport markers and the Lua fence independently.
    Missing @@END@@ is always considered incomplete, even with a closed fence.
    A completed bare Lua answer is not incorrectly continued forever.
    """
    raw = (text or "").replace("\r\n", "\n").strip()
    if not raw:
        return "", False
    wrapper = MARKED_LUA.findall(raw)
    if wrapper:
        return _program_candidate(wrapper[-1])
    begin = raw.rfind("@@BEGIN@@")
    if begin >= 0:
        body = raw[begin + len("@@BEGIN@@"):].strip()
        code, _ = _program_candidate(body)
        return code, bool(code)
    return _program_candidate(raw)


_THINK_BLOCK = re.compile(r"<think(?:ing)?>(.*?)</think(?:ing)?>", re.DOTALL | re.IGNORECASE)


def extract_reasoning(text: str, script: str = "") -> str:
    """Best-effort model reasoning: explicit think blocks first, else prose."""
    raw = text or ""
    match = _THINK_BLOCK.search(raw)
    if match and match.group(1).strip():
        thought = match.group(1)
    else:
        thought = LUA_FENCE.sub("", raw)
        thought = PLAIN_FENCE.sub("", thought)
        if script:
            thought = thought.replace(script, "")
    lines = [line.strip() for line in thought.splitlines()]
    lines = [line for line in lines if line and not line.startswith("```")]
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out).strip()
    return out[:1200]
