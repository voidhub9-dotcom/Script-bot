"""GitHub reads must stay on github.com/raw.githubusercontent.com."""
from __future__ import annotations

import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from game_web_research import _github_source, _raw_get  # noqa: E402


def test_raw_get_refuses_any_other_host():
    for url in ("https://evil.example/x.lua",
                "http://raw.githubusercontent.com/a/b/main/x.lua",
                "https://raw.githubusercontent.com.evil.example/a/b/main/x.lua",
                "https://user:pw@raw.githubusercontent.com/a/b/main/x.lua"):
        assert asyncio.run(_raw_get(None, url)) == "", url


def test_github_source_ignores_non_repo_urls():
    for url in ("https://scriptblox.com/script/abc",
                "https://github.com/onlyowner",
                "https://evil.example/owner/repo"):
        assert asyncio.run(_github_source(None, {"url": url})) == {}, url


def test_github_source_skips_subpages():
    # /blob/ and /tree/ URLs are file views, not repositories.
    for url in ("https://github.com/owner/blob",
                "https://github.com/owner/tree"):
        assert asyncio.run(_github_source(None, {"url": url})) == {}, url


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
