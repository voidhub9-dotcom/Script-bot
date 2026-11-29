"""Read-only diagnostic for OpenRouter reliability settings (never prints secrets)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Config, load_env

root = Path(__file__).resolve().parents[1]
load_env(root / ".env")
cfg = Config.from_env()
print("OpenRouter API key configured:", "YES" if cfg.openrouter_key else "NO")
print("FreeBuff CLI enabled:", "YES" if cfg.freebuff_cli else "NO")
print("Primary model:", cfg.openrouter_model)
print("Fallback models:", ", ".join(cfg.openrouter_fallback_models) or "NONE")
print("Streaming enabled:", cfg.openrouter_stream)
print("Maximum request duration:", cfg.request_timeout, "seconds")
print("Max API requests per run:", cfg.max_api_requests_per_run)
print("Monthly local budget USD:", cfg.monthly_api_budget_usd)
if cfg.request_timeout < 300:
    print("WARNING: timeout below 300 seconds may interrupt long Luau responses")
if not cfg.openrouter_fallback_models:
    print("WARNING: no alternate OpenRouter model configured for upstream errors")
print("No network request was made; no API tokens were spent.")
