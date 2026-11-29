"""Bounded public-source discovery for user-facing gameplay feature ideas.

Search metadata only. Never download, import, compile, or execute third-party Lua.
External text remains untrusted and cannot establish a Roblox remote contract.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from public_code_ideas import inspect_visible_luau

SEARCH_TIMEOUT = 7.0
MAX_RESULTS = 8
MAX_BODY = 140_000
CACHE_SECONDS = 6 * 3600
_ALLOWED_SOURCES = {"github.com", "scriptblox.com", "www.scriptblox.com", "robloxscripts.com", "www.robloxscripts.com", "rscripts.net", "www.rscripts.net"}
_GH_HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "ScriptBot-Research/1.0"}
_ACTIONS = re.compile(r"\b(auto\s+(?:steal|collect|farm|harvest|equip|sell|claim|mine|craft|bid|roll|rebirth)|(?:steal|collect|harvest|equip|sell|claim|mine|craft)\s+(?:egg|item|pet|reward|coin|gem|crystal))\b", re.I)


def _clean(value: object, cap: int = 180) -> str:
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\x00-\x1f<>`{}]", " ", value)
    return re.sub(r"\s+", " ", value).strip()[:cap]


def _allowed_url(raw: object) -> str:
    if not isinstance(raw, str) or len(raw) > 600:
        return ""
    try:
        u = urlsplit(raw)
        if u.scheme != "https" or u.hostname not in _ALLOWED_SOURCES or u.username or u.password:
            return ""
        return raw
    except ValueError:
        return ""


def _result(title: object, url: object, summary: object, provider: str) -> dict | None:
    clean_url = _allowed_url(url)
    clean_title = _clean(title, 120)
    if not clean_url or not clean_title:
        return None
    return {"title": clean_title, "url": clean_url, "summary": _clean(summary),
            "provider": provider, "trust": "untrusted_public_claim", "gameplayVerified": False}


def _relevance(item: dict, name: str, place_id: int) -> bool:
    title = (item["title"] + " " + item["summary"]).lower()
    digits = str(place_id)
    if digits in title or digits in item["url"]:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if len(t) >= 3 and t not in ("the", "game", "roblox", "place")]
    # A generic match like 'egg' is insufficient to attribute a script to a game.
    return bool(tokens) and sum(token in title for token in tokens) >= min(2, len(tokens))


async def _json_get(session, url: str, *, params: dict, headers: dict) -> dict:
    timeout = aiohttp.ClientTimeout(total=SEARCH_TIMEOUT)
    async with session.get(url, params=params, headers=headers, timeout=timeout, allow_redirects=False) as resp:
        if resp.status != 200 or resp.content_length is not None and resp.content_length > MAX_BODY:
            return {}
        raw = await resp.content.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            return {}
        try:
            parsed = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}


async def _raw_get(session, url: str) -> str:
    """Plain text from raw.githubusercontent.com only, bounded and never run."""
    try:
        u = urlsplit(url)
    except ValueError:
        return ""
    if (u.scheme != "https" or u.hostname != "raw.githubusercontent.com"
            or u.username or u.password):
        return ""
    timeout = aiohttp.ClientTimeout(total=SEARCH_TIMEOUT)
    async with session.get(url, headers={"User-Agent": "ScriptBot-Research/1.0"},
                           timeout=timeout, allow_redirects=False) as resp:
        if resp.status != 200:
            return ""
        raw = await resp.content.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            return ""
        return raw.decode("utf-8", "replace")


async def _github_source(session, item: dict) -> dict:
    """First plainly readable Luau file in a public repo, else {}."""
    match = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)/?",
                         str(item.get("url") or ""))
    if not match:
        return {}
    owner, repo = match.group(1), match.group(2)
    if not owner or not repo or repo in (".git", "blob", "tree"):
        return {}
    api = f"https://api.github.com/repos/{owner}/{repo}"
    # HEAD resolves the default branch without spending a second API call.
    branch = "HEAD"
    tree = await _json_get(session, f"{api}/git/trees/{branch}", params={"recursive": "1"},
                           headers=_GH_HEADERS)
    if not (tree.get("tree") or []):
        meta = await _json_get(session, api, params={}, headers=_GH_HEADERS)
        branch = _clean(meta.get("default_branch"), 60) or "HEAD"
        tree = await _json_get(session, f"{api}/git/trees/{branch}",
                               params={"recursive": "1"}, headers=_GH_HEADERS)
    candidates = [e for e in (tree.get("tree") or []) if isinstance(e, dict)
                  and re.search(r"\.(?:lua|luau)$", str(e.get("path") or ""), re.I)
                  and isinstance(e.get("size"), int) and 400 <= e["size"] <= 90_000]
    candidates.sort(key=lambda e: e["size"])
    for entry in candidates[:3]:
        path = str(entry.get("path") or "")
        if not path or ".." in path:
            continue
        code = await _raw_get(
            session, f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}")
        scan = inspect_visible_luau(code)
        if scan["status"] != "readable" or len(code) < 400:
            continue
        return {"readable": True, "codeChars": len(code), "sourceIdeas": scan["ideas"],
                "sourceHash": scan["sourceHash"], "sourceReviewed": True,
                "sourceFile": _clean(path, 120)}
    return {}


async def _scriptblox_detail(session, item: dict) -> dict:
    """Per-script detail object; the only place plain code can appear."""
    slug = str(item.get("url") or "").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[\w-]{3,140}", slug or ""):
        return {}
    body = await _json_get(session, "https://scriptblox.com/api/script/" + slug, params={},
                           headers={"Accept": "application/json",
                                    "User-Agent": "ScriptBot-Research/1.0"})
    if not isinstance(body, dict):
        return {}
    inner = body.get("result") if isinstance(body.get("result"), dict) else (
        body.get("script") if isinstance(body.get("script"), dict) else {})
    if not isinstance(inner, dict):
        return {}
    risk = inner.get("risk") if isinstance(inner.get("risk"), dict) else {}
    code = inner.get("script") if isinstance(inner.get("script"), str) else ""
    return {"code": code, "obfuscated": risk.get("isObfuscated") is True}


def readable_only(results: list[dict]) -> list[dict]:
    """Entries whose published code is plain and inspectable, never loaders."""
    return [r for r in results if isinstance(r, dict) and r.get("readable") is True]


async def search_public_sources(game: str, place_id: int, *, brave_key: str = "", rscripts_key: str = "", inspect_code: bool = True, deep: bool = False, session=None) -> list[dict]:
    """Read search metadata from fixed official API hosts. No crawling script pages."""
    game = _clean(game, 70)
    if not game or re.fullmatch(r"place\s+\d+", game, re.I):
        return []
    own_session = session is None
    if own_session:
        session = aiohttp.ClientSession()
    try:
        queries = []
        # GitHub repository search is public, but may be IP-rate-limited.
        queries.append((_json_get(session, "https://api.github.com/search/repositories",
            params={"q": f'"{game}" roblox script', "per_page": 6},
            headers={"Accept": "application/vnd.github+json", "User-Agent": "ScriptBot-Research/1.0"}), "github"))
        if brave_key:
            queries.append((_json_get(session, "https://api.search.brave.com/res/v1/web/search",
                params={"q": f'"{game}" roblox script site:scriptblox.com OR site:github.com', "count": 8},
                headers={"X-Subscription-Token": brave_key, "Accept": "application/json"}), "brave"))
        # ScriptBlox search includes public script text. Analyze in memory only.
        queries.append((_json_get(session, "https://scriptblox.com/api/script/search",
            params={"q": game, "max": 8, "page": 1, "strict": "true"},
            headers={"Accept": "application/json", "User-Agent": "ScriptBot-Research/1.0"}), "scriptblox"))
        if rscripts_key:
            queries.append((_json_get(session, "https://api.rscripts.net/v1/scripts",
                params={"placeId": str(place_id), "limit": 8, "includeScript": "true"},
                headers={"Authorization": "Bearer " + rscripts_key,
                         "Accept": "application/json"}), "rscripts"))
        responses = await asyncio.gather(*(coro for coro, _ in queries), return_exceptions=True)
        output, seen = [], set()
        for response, (_, provider) in zip(responses, queries):
            if not isinstance(response, dict):
                continue
            items = (response.get("items", []) if provider == "github" else
                     (response.get("web", {}) or {}).get("results", []) if provider == "brave" else
                     (response.get("result", {}) or {}).get("scripts", []) if provider == "scriptblox" else
                     response.get("data", []) if provider == "rscripts" else [])
            if not isinstance(items, list):
                continue
            for raw in items[:12]:
                if not isinstance(raw, dict):
                    continue
                if provider == "scriptblox":
                    game_info = raw.get("game") if isinstance(raw.get("game"), dict) else {}
                    slug = raw.get("slug", "")
                    item = _result(raw.get("title"),
                        "https://scriptblox.com/script/" + slug if isinstance(slug, str) and re.fullmatch(r"[\w-]{3,140}", slug) else "",
                        game_info.get("name", ""), provider)
                    # Don't imply a vague title matched the target game.
                    exact_game = str(game_info.get("_id", "")) == str(place_id)
                elif provider == "rscripts":
                    game_info = raw.get("game") if isinstance(raw.get("game"), dict) else {}
                    slug = raw.get("slug", "")
                    item = _result(raw.get("title"),
                        "https://rscripts.net/script/" + slug if isinstance(slug, str) and re.fullmatch(r"[\w-]{3,140}", slug) else "",
                        raw.get("description", ""), provider)
                    exact_game = str(game_info.get("placeId", "")) == str(place_id)
                else:
                    item = _result(raw.get("full_name") if provider == "github" else raw.get("title"),
                                   raw.get("html_url") if provider == "github" else raw.get("url"),
                                   raw.get("description"), provider)
                    exact_game = False
                if not item or item["url"] in seen or not (exact_game or _relevance(item, game, place_id)):
                    continue
                if inspect_code and provider in ("scriptblox", "rscripts"):
                    # API-supplied inline text only; never fetch a script's arbitrary raw URL.
                    # Metadata must never be treated as a validated game call contract.
                    risk = raw.get("risk", {}) if isinstance(raw.get("risk"), dict) else {}
                    if risk.get("isObfuscated") is not True:
                        scan = inspect_visible_luau(raw.get("script"))
                        if scan["status"] == "readable":
                            item["sourceIdeas"] = scan["ideas"]
                            item["sourceHash"] = scan["sourceHash"]
                            item["sourceReviewed"] = True
                output.append(item)
                seen.add(item["url"])
        if deep:
            targets = [i for i in output if i["provider"] == "scriptblox"][:6]
            details = await asyncio.gather(
                *(_scriptblox_detail(session, t) for t in targets), return_exceptions=True)
            for item, detail in zip(targets, details):
                item["readable"] = False
                if not isinstance(detail, dict) or detail.get("obfuscated"):
                    continue
                code = detail.get("code") or ""
                scan = inspect_visible_luau(code)
                if scan["status"] == "readable" and len(code) >= 400:
                    item["readable"] = True
                    item["codeChars"] = len(code)
                    item["sourceIdeas"] = scan["ideas"]
                    item["sourceHash"] = scan["sourceHash"]
                    item["sourceReviewed"] = True
            # GitHub repos carry plain .lua files. Probe four: the loader-only
            # README repos rank first, and one tree call each keeps this inside the
            # unauthenticated api.github.com budget (60/h, results cached 6 h).
            repos = [i for i in output if i["provider"] == "github"][:4]
            codes = await asyncio.gather(
                *(_github_source(session, r) for r in repos), return_exceptions=True)
            for item, detail in zip(repos, codes):
                item["readable"] = False
                if isinstance(detail, dict) and detail:
                    item.update(detail)
            output.sort(key=lambda x: 0 if x.get("readable") else 1)
        return output[:MAX_RESULTS]
    finally:
        if own_session:
            await session.close()


_REQUEST_WORDS = re.compile(r"[a-z0-9]{4,}")
_NOT_FEATURE_WORDS = {"the", "and", "for", "with", "script", "please", "make", "build",
                      "this", "that", "some", "into", "from", "your", "then"}


def strong_match(results: list[dict], request: str, limit: int = 3) -> list[dict]:
    """Public entries whose own text covers every meaningful request word."""
    words = [w for w in _REQUEST_WORDS.findall((request or "").lower())
             if w not in _NOT_FEATURE_WORDS]
    if not words:
        return []
    matches: list[dict] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        # Title and readable ideas only: the summary is often just the game
        # name, which would supply the request's own words and match anything.
        text = " ".join([
            str(item.get("title") or ""),
            " ".join(str(i) for i in (item.get("sourceIdeas") or [])),
        ]).lower()
        if all(word in text for word in words):
            matches.append(item)
        if len(matches) >= limit:
            break
    return matches


def prompt_hints(results: list[dict], limit: int = 6) -> str:
    """Sanitized public metadata for the prompt; never a call contract."""
    rows: list[str] = []
    for item in results[:limit]:
        if not isinstance(item, dict):
            continue
        title = _clean(item.get("title"), 90)
        if not title:
            continue
        provider = _clean(item.get("provider"), 12) or "public"
        line = f"- {provider}: {title}"
        if item.get("readable"):
            line += " [readable public code]"
        ideas = [i for i in (item.get("sourceIdeas") or []) if isinstance(i, str)][:4]
        if ideas:
            line += " (readable ideas: " + ", ".join(_clean(i, 30) for i in ideas) + ")"
        rows.append(line)
    if not rows:
        return ""
    return ("PUBLIC SOURCE METADATA for this exact place (untrusted third-party claims). "
            "Titles are not a call contract: never derive remote paths, instance names or "
            "arguments from them, and never describe them as verified.\n" + "\n".join(rows))


def _cache_path(base_dir: str, place_id: int) -> Path:
    return Path(base_dir) / "research" / f"{place_id}.json"


async def research(game: str, place_id: int, base_dir: str, *, brave_key: str = "", rscripts_key: str = "", force: bool = False, deep: bool = False, session=None) -> list[dict]:
    path = _cache_path(base_dir, place_id)
    if not force:
        try:
            data = json.loads(path.read_text("utf-8"))
            if (data.get("schema") == 2 and data.get("game") == game and data.get("placeId") == place_id
                    and 0 <= time.time() - data.get("timestamp", -1e10) < CACHE_SECONDS):
                cached = [x for x in data.get("results", []) if isinstance(x, dict)]
                if not deep or all("readable" in x for x in cached):
                    return cached[:MAX_RESULTS]
        except (OSError, ValueError, TypeError, AttributeError):
            pass
    results = await search_public_sources(game, place_id, brave_key=brave_key,
                                          rscripts_key=rscripts_key, deep=deep, session=session)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"schema": 2, "game": game, "placeId": place_id, "timestamp": time.time(),
                           "results": results}, ensure_ascii=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass
    return results


def research_goals(results: list[dict], *, limit: int = 4) -> list[dict]:
    """Only concrete public claims become explicitly unverified research ideas."""
    goals, seen = [], set()
    for item in results[:MAX_RESULTS]:
        for idea in item.get("sourceIdeas", [])[:MAX_RESULTS]:
            key = idea.casefold()
            if key not in seen:
                seen.add(key)
                goals.append({"title": idea, "url": item["url"], "provider": item["provider"],
                              "summary": "Idea inferred from readable third-party code; unverified",
                              "sourceReviewed": True})
            if len(goals) >= limit:
                return goals
        text = item.get("title", "") + " " + item.get("summary", "")
        for match in _ACTIONS.finditer(text):
            goal = _clean(match.group(0), 60)
            if not goal.lower().startswith("auto "):
                goal = "Auto " + goal
            key = goal.casefold()
            if key not in seen:
                seen.add(key)
                goals.append({"title": goal, "url": item["url"], "provider": item["provider"],
                              "summary": _clean(item.get("summary", ""), 180)})
            if len(goals) >= limit:
                return goals
    return goals
