"""Shared rules for the release zip scripts: what must never be packed."""
import os
import zipfile

SKIP_DIRS = {".venv", "__pycache__", ".git", "node_modules", "data", ".mypy_cache"}
SKIP_SUFFIX = (".pyc", ".pyo", ".zip")
ENV_TEMPLATES = {".env.example"}


def is_secret_name(name: str) -> bool:
    """Any .env file or backup of one (.env.bak, .env.bak2, .env.local, .env.production, ...) except the template."""
    lowered = name.lower()
    return lowered.startswith(".env") and lowered not in ENV_TEMPLATES


def should_skip_file(name: str) -> bool:
    return is_secret_name(name) or name.lower().endswith(SKIP_SUFFIX)


def assert_no_secrets(zip_path: str) -> None:
    """Delete the zip and exit if anything secret-named got packed."""
    with zipfile.ZipFile(zip_path) as zf:
        bad = [n for n in zf.namelist() if is_secret_name(n.replace("\\", "/").rsplit("/", 1)[-1])]
    if bad:
        os.remove(zip_path)
        raise SystemExit(f"refusing: secret-looking files were packed, zip deleted: {bad}")
