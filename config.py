from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_env(path: str | Path = ".env") -> None:
    p = Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _csv(name: str, default: str = "") -> list[str]:
    raw = os.getenv(name, default)
    return [x.strip() for x in raw.split(",") if x.strip()]


class ConfigError(ValueError):
    """An environment value is malformed; the variable is named in the message."""


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        raise ConfigError(f"{name} must be an integer between {lo} and {hi}, got {raw.strip()!r}") from None
    return max(lo, min(hi, value))


def _env_float(name: str, default: float, lo: float, hi: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        raise ConfigError(f"{name} must be a number between {lo} and {hi}, got {raw.strip()!r}") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ConfigError(f"{name} must be a finite number, got {raw.strip()!r}")
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class Config:
    discord_token: str = ""
    command_prefix: str = "!"
    guild_ids: list[int] = field(default_factory=list)

    mcp_url: str = "http://127.0.0.1:16384/mcp"
    mcp_token: str = ""
    connect_host: str = ""

    perplexity_key: str = ""
    perplexity_model: str = "sonar-pro"
    perplexity_url: str = "https://api.perplexity.ai/chat/completions"

    freebuff_key: str = ""
    freebuff_model: str = "deepseek-v4-pro"
    freebuff_url: str = "https://freebuff.com/api/v1/paid/chat/completions"

    allow_freebuff_provider: bool = False  # opt-in; disabled for unattended operation
    freebuff_cli: bool = False
    freebuff_bin: str = "/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff"
    freebuff_cli_model: str = ""
    freebuff_cli_timeout: int = 600

    openrouter_key: str = ""
    openrouter_model: str = "qwen/qwen3-coder-next"
    openrouter_fallback_models: list[str] = field(default_factory=list)
    openrouter_repair_model: str = ""
    openrouter_url: str = "https://openrouter.ai/api/v1/chat/completions"
    openrouter_stream: bool = True
    quality_router_enabled: bool = True
    deterministic_snowy_shell: bool = False  # opt in until verified on UGPhone
    passive_observation_seconds: int = 0  # unattended default; opt in to a demonstration window
    autonomous_general_fallback: bool = True  # only read-only if no verified call contracts
    # With no verified call contract, deliver the engine-level universal toolkit instead of the
    # four read-only inspections. UNIVERSAL_TOOLKIT=0 restores the old read-only hub.
    universal_toolkit: bool = True
    # Learn the game first (full client dump, then decide features from it). GAME_PROFILE=0 skips it.
    game_profile: bool = True
    # The active probe fires a few safe interaction points to see what they do. PROFILE_ACTIVE_PROBE=0 = observe only.
    profile_active_probe: bool = True
    # Seconds the learner watches the game's real remote traffic (someone should be playing); 0 = unattended.
    profile_observe_seconds: int = 0
    # Generate with no feature named learns the game by itself instead of opening the feature picker.
    # AUTO_LEARN=0 restores the picker. When on and PROFILE_OBSERVE_SECONDS is unset, from_env watches 30 s.
    auto_learn: bool = True
    # Read the game's own client scripts (needs an executor with getscripts and decompile).
    profile_read_scripts: bool = True
    game_web_research_enabled: bool = True  # search public metadata for feature ideas
    brave_search_key: str = ""  # optional broader script-site search

    gemini_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

    fallback_key: str = ""
    fallback_model: str = ""
    fallback_url: str = ""

    max_context_chars: int = 60000
    request_timeout: int = 420
    generate_attempts: int = 5
    revise_attempts: int = 3
    data_dir: str = "data"
    monthly_api_budget_usd: float = 0.0  # soft local ceiling, 0 disables
    max_api_requests_per_run: int = 16
    max_run_seconds: float = 1800.0
    bridge_breaker_threshold: int = 2
    bridge_breaker_cooldown: int = 120
    session_supervisor_enabled: bool = True
    queue_allow_local_snap: bool = True  # compatibility with the previously successful queue release; opt out with 0
    auto_requeue_enabled: bool = True  # queue the next moon when the client returns to the lobby
    game_monitor_enabled: bool = True  # notice a stalled, dead or displaced client and recover
    session_recovery_threshold: int = 3
    session_recovery_cooldown: int = 60
    session_recovery_attempts: int = 2

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            discord_token=os.getenv("DISCORD_TOKEN", ""),
            command_prefix=os.getenv("COMMAND_PREFIX", "!"),
            guild_ids=[int(x) for x in _csv("GUILD_IDS") if x.isdigit()],
            mcp_url=os.getenv("MCP_URL", "http://127.0.0.1:16384/mcp"),
            mcp_token=os.getenv("MCP_AUTH_TOKEN") or os.getenv("PHONE_BRIDGE_TOKEN", ""),
            connect_host=os.getenv("CONNECT_HOST", ""),
            perplexity_key=os.getenv("PERPLEXITY_API_KEY", ""),
            perplexity_model=os.getenv("PERPLEXITY_MODEL", "sonar-pro"),
            perplexity_url=os.getenv(
                "PERPLEXITY_URL", "https://api.perplexity.ai/chat/completions"
            ),
            freebuff_key=os.getenv("FREEBUFF_API_KEY", ""),
            freebuff_model=os.getenv("FREEBUFF_MODEL", "deepseek-v4-pro"),
            freebuff_url=os.getenv(
                "FREEBUFF_URL", "https://freebuff.com/api/v1/paid/chat/completions"
            ),
            allow_freebuff_provider=os.getenv("ALLOW_FREEBUFF_PROVIDER", "0").strip().lower() in ("1", "true", "yes", "on"),
            freebuff_cli=os.getenv("FREEBUFF_CLI", "").strip().lower()
            in ("1", "true", "yes", "on"),
            freebuff_bin=os.getenv(
                "FREEBUFF_BIN",
                "/home/ubuntu/.nvm/versions/node/v20.20.2/bin/freebuff",
            ),
            freebuff_cli_model=os.getenv("FREEBUFF_CLI_MODEL", ""),
            freebuff_cli_timeout=_env_int("FREEBUFF_CLI_TIMEOUT", 600, 1, 3600),
            openrouter_key=os.getenv("OPENROUTER_API_KEY", ""),
            openrouter_model=os.getenv("OPENROUTER_MODEL", "qwen/qwen3-coder-next"),
            openrouter_url="https://openrouter.ai/api/v1/chat/completions",
            openrouter_fallback_models=_csv("OPENROUTER_FALLBACK_MODELS"),
            openrouter_repair_model=os.getenv("OPENROUTER_REPAIR_MODEL", "").strip(),
            openrouter_stream=os.getenv("OPENROUTER_STREAM", "1").strip().lower()
            in ("1", "true", "yes", "on"),
            quality_router_enabled=os.getenv("QUALITY_ROUTER_ENABLED", "1").lower() not in ("0", "false", "no"),
            deterministic_snowy_shell=os.getenv("DETERMINISTIC_SNOWY_SHELL", "0").lower() in ("1", "true", "yes", "on"),
            passive_observation_seconds=_env_int("PASSIVE_OBSERVATION_SECONDS", 0, 0, 60),
            autonomous_general_fallback=os.getenv("AUTONOMOUS_GENERAL_FALLBACK", "1").lower() not in ("0", "false", "no"),
            universal_toolkit=os.getenv("UNIVERSAL_TOOLKIT", "1").lower() not in ("0", "false", "no"),
            game_profile=os.getenv("GAME_PROFILE", "1").lower() not in ("0", "false", "no"),
            profile_active_probe=os.getenv("PROFILE_ACTIVE_PROBE", "1").lower() not in ("0", "false", "no"),
            profile_observe_seconds=_env_int(
                "PROFILE_OBSERVE_SECONDS",
                30 if os.getenv("AUTO_LEARN", "1").lower() not in ("0", "false", "no") else 0,
                0, 120),
            auto_learn=os.getenv("AUTO_LEARN", "1").lower() not in ("0", "false", "no"),
            profile_read_scripts=os.getenv("PROFILE_READ_SCRIPTS", "1").lower() not in ("0", "false", "no"),
            game_web_research_enabled=os.getenv("GAME_WEB_RESEARCH_ENABLED", "1").lower() not in ("0", "false", "no"),
            queue_allow_local_snap=os.getenv("AUTO_QUEUE_ALLOW_LOCAL_SNAP", "1").strip().lower() in ("1", "true", "yes", "on"),
            auto_requeue_enabled=os.getenv("AUTO_REQUEUE", "1").strip().lower() in ("1", "true", "yes", "on"),
            game_monitor_enabled=os.getenv("GAME_MONITOR", "1").strip().lower() in ("1", "true", "yes", "on"),
            brave_search_key=os.getenv("BRAVE_SEARCH_API_KEY", ""),
            gemini_key=os.getenv("GEMINI_API_KEY", ""),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            gemini_url=os.getenv(
                "GEMINI_URL",
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            ),
            fallback_key=os.getenv("FALLBACK_API_KEY", ""),
            fallback_model=os.getenv("FALLBACK_MODEL", ""),
            fallback_url=os.getenv("FALLBACK_URL", ""),
            max_context_chars=_env_int("MAX_CONTEXT_CHARS", 60000, 1000, 2_000_000),
            request_timeout=_env_int("REQUEST_TIMEOUT", 420, 45, 900),
            generate_attempts=_env_int("GENERATE_ATTEMPTS", 5, 1, 8),
            revise_attempts=_env_int("REVISE_ATTEMPTS", 3, 1, 6),
            data_dir=os.getenv("DATA_DIR", "data"),
            monthly_api_budget_usd=_env_float("MONTHLY_API_BUDGET_USD", 0.0, 0.0, 1_000_000.0),
            max_api_requests_per_run=_env_int("MAX_API_REQUESTS_PER_RUN", 16, 1, 80),
            max_run_seconds=_env_float("MAX_RUN_SECONDS", 1800.0, 30.0, 7200.0),
            bridge_breaker_threshold=_env_int("BRIDGE_BREAKER_THRESHOLD", 2, 1, 10),
            bridge_breaker_cooldown=_env_int("BRIDGE_BREAKER_COOLDOWN", 120, 10, 3600),
            session_supervisor_enabled=os.getenv('SESSION_SUPERVISOR_ENABLED', '1').lower()
                in ('1','true','yes','on'),
            session_recovery_threshold=_env_int("SESSION_RECOVERY_THRESHOLD", 3, 1, 8),
            session_recovery_cooldown=_env_int("SESSION_RECOVERY_COOLDOWN", 60, 1, 3600),
            session_recovery_attempts=_env_int("SESSION_RECOVERY_ATTEMPTS", 2, 1, 3),
        )

    def validate(self) -> list[str]:
        problems: list[str] = []
        if not self.discord_token:
            problems.append("DISCORD_TOKEN missing")
        if (
            not self.openrouter_key
            and not (self.freebuff_key and self.allow_freebuff_provider)
            and not self.perplexity_key
            and not self.gemini_key
            and not self.fallback_key
            and not (self.freebuff_cli and self.allow_freebuff_provider)
        ):
            problems.append(
                "no LLM provider: set OPENROUTER_API_KEY or FREEBUFF_CLI=1 / FREEBUFF_API_KEY / "
                "PERPLEXITY_API_KEY / GEMINI_API_KEY / FALLBACK_API_KEY"
            )
        return problems
