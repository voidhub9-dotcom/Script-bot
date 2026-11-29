import sys

SPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\store.py"
DPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
PPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

ssrc = open(SPATH, encoding="utf-8").read()
dsrc = open(DPATH, encoding="utf-8").read()
psrc = open(PPATH, encoding="utf-8").read()


def sub(src, old, new, label, count=1):
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x")
        sys.exit(1)
    print("ok", label)
    return src.replace(old, new, 1)


# ---------- store: exported .lua files on disk ----------
ssrc = sub(
    ssrc,
    '''        self.sessions_dir = os.path.join(root, "sessions")
        os.makedirs(self.sessions_dir, exist_ok=True)''',
    '''        self.sessions_dir = os.path.join(root, "sessions")
        self.exports_dir = os.path.join(root, "scripts")
        os.makedirs(self.sessions_dir, exist_ok=True)
        os.makedirs(self.exports_dir, exist_ok=True)''',
    "store/dirs",
)

ssrc = sub(
    ssrc,
    '''    def save_script(self, channel_id: int, version: int, script: str) -> str:''',
    '''    def export_script(self, game: str, place_id: int, version: int, script: str) -> str:
        """Write the deliverable .lua to data/scripts and return its path."""
        slug = slugify(game, place_id)
        path = os.path.join(self.exports_dir, f"{slug}_v{version}.lua")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(script)
        return path

    def save_script(self, channel_id: int, version: int, script: str) -> str:''',
    "store/export",
)

# ---------- discord: attach the exported file ----------
dsrc = sub(
    dsrc,
    '''    await target.send(
        view=result_view(result, kind),
        file=discord.File(
            _io_bytes(result.script), filename=f"snowy_{result.game.place_id}_v{version}.lua"
        ),
    )''',
    '''    lines = result.script.count("\\n") + 1
    path = None
    try:
        path = target.store.export_script(
            result.game.name or f"place_{result.game.place_id}",
            result.game.place_id,
            version,
            result.script,
        )
    except OSError:
        LOG.warning("could not export script to disk")
    filename = (
        os.path.basename(path)
        if path
        else f"{result.game.place_id}_v{version}.lua"
    )
    if path:
        attachment = discord.File(path, filename=filename)
    else:
        attachment = discord.File(_io_bytes(result.script), filename=filename)
    await target.send(
        content=f"{filename} | {lines} lines",
        view=result_view(result, kind),
        file=attachment,
    )''',
    "discord/attach-file",
)

# `target` may be a followup (no .store). Use the module-level store via bot when absent.
dsrc = sub(
    dsrc,
    '''    lines = result.script.count("\\n") + 1
    path = None
    try:
        path = target.store.export_script(''',
    '''    lines = result.script.count("\\n") + 1
    store_obj = getattr(target, "store", None) or _ACTIVE_STORE
    path = None
    try:
        path = store_obj.export_script(''',
    "discord/store-fallback",
)

dsrc = sub(
    dsrc,
    '''LOG = logging.getLogger("scriptbot.discord")''',
    '''LOG = logging.getLogger("scriptbot.discord")
_ACTIVE_STORE = None''',
    "discord/active-store",
)

# register the store when the bot starts
dsrc = sub(
    dsrc,
    '''        self.store = store.Store(config.data_dir)''',
    '''        self.store = store.Store(config.data_dir)
        global _ACTIVE_STORE
        _ACTIVE_STORE = self.store''',
    "discord/store-register",
)

# os is used for basename
if "\nimport os\n" not in dsrc:
    dsrc = sub(dsrc, "\nimport asyncio\n", "\nimport asyncio\nimport os\n", "discord/import-os")

open(SPATH, encoding="utf-8").read()
dsrc = open(DPATH, encoding="utf-8").read()
psrc = open(PPATH, encoding="utf-8").read()


def sub(src, old, new, label, count=1):
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x")
        sys.exit(1)
    print("ok", label)
    return src.replace(old, new, 1)


# ---------- store: exported .lua files on disk ----------
ssrc = sub(
    ssrc,
    '''        self.sessions_dir = os.path.join(root, "sessions")
        os.makedirs(self.sessions_dir, exist_ok=True)''',
    '''        self.sessions_dir = os.path.join(root, "sessions")
        self.exports_dir = os.path.join(root, "scripts")
        os.makedirs(self.sessions_dir, exist_ok=True)
        os.makedirs(self.exports_dir, exist_ok=True)''',
    "store/dirs",
)

ssrc = sub(
    ssrc,
    '''    def save_script(self, channel_id: int, version: int, script: str) -> str:''',
    '''    def export_script(self, game: str, place_id: int, version: int, script: str) -> str:
        """Write the deliverable .lua to data/scripts and return its path."""
        slug = slugify(game, place_id)
        path = os.path.join(self.exports_dir, f"{slug}_v{version}.lua")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(script)
        return path

    def save_script(self, channel_id: int, version: int, script: str) -> str:''',
    "store/export",
)

# ---------- discord: attach the exported file ----------
dsrc = sub(
    dsrc,
    '''    await target.send(
        view=result_view(result, kind),
        file=discord.File(
            _io_bytes(result.script), filename=f"snowy_{result.game.place_id}_v{version}.lua"
        ),
    )''',
    '''    lines = result.script.count("\\n") + 1
    path = None
    try:
        path = target.store.export_script(
            result.game.name or f"place_{result.game.place_id}",
            result.game.place_id,
            version,
            result.script,
        )
    except OSError:
        LOG.warning("could not export script to disk")
    filename = (
        os.path.basename(path)
        if path
        else f"{result.game.place_id}_v{version}.lua"
    )
    if path:
        attachment = discord.File(path, filename=filename)
    else:
        attachment = discord.File(_io_bytes(result.script), filename=filename)
    await target.send(
        content=f"{filename} | {lines} lines",
        view=result_view(result, kind),
        file=attachment,
    )''',
    "discord/attach-file",
)

# `target` may be a followup (no .store). Use the module-level store via bot when absent.
dsrc = sub(
    dsrc,
    '''    lines = result.script.count("\\n") + 1
    path = None
    try:
        path = target.store.export_script(''',
    '''    lines = result.script.count("\\n") + 1
    store_obj = getattr(target, "store", None) or _ACTIVE_STORE
    path = None
    try:
        path = store_obj.export_script(''',
    "discord/store-fallback",
)

dsrc = sub(
    dsrc,
    '''LOG = logging.getLogger("scriptbot.discord")''',
    '''LOG = logging.getLogger("scriptbot.discord")
_ACTIVE_STORE = None''',
    "discord/active-store",
)

# register the store when the bot starts
dsrc = sub(
    dsrc,
    '''        self.store = store.Store(config.data_dir)''',
    '''        self.store = store.Store(config.data_dir)
        global _ACTIVE_STORE
        _ACTIVE_STORE = self.store''',
    "discord/store-register",
)

# os is used for basename
if "\nimport os\n" not in dsrc:
    dsrc = sub(dsrc, "\nimport asyncio\n", "\nimport asyncio\nimport os\n", "discord/import-os")

# ---------- pipeline: continue long files instead of shrinking ----------
psrc = sub(
    psrc,
    '''                script, truncated = extract_lua_info(raw)
                if truncated:
                    log.append(f"attempt {attempt}: reply hit the output limit")
                    await _emit(
                        "\\u2702\\ufe0f Attempt %d/%d was cut off by the output limit \\u2014 retrying compact"
                        % (attempt, max_attempts)
                    )
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": ''' + repr(
        "Your previous reply was cut off by the output limit before the code fence "
        "closed. Reply again with the COMPLETE file in one ```lua block and keep it "
        "compact: under about 900 lines, no long comment banners, no repeated helper "
        "blocks. Include the Snowy library load, the window, a UI Settings tab, every "
        "feature requested, and the SnowyStudiosUnload hook."
    ) + '''},
                    ]
                    continue''',
    '''                script, truncated = extract_lua_info(raw)
                rounds = 0
                while truncated and rounds < 10:
                    rounds += 1
                    await _emit(
                        "Output limit hit; requesting continuation %d (have %d lines)"
                        % (rounds, script.count(chr(10)) + 1)
                    )
                    tail = script[-1200:]
                    more = await self.llm.chat(
                        history
                        + [
                            {"role": "assistant", "content": script},
                            {
                                "role": "user",
                                "content": (
                                    "Your previous reply was cut off. Continue the SAME Lua file "
                                    "exactly where it stopped. Do not repeat earlier lines, do not "
                                    "open a new code fence, do not add commentary. Resume after this "
                                    "exact tail:\\\\n" + tail
                                ),
                            },
                        ],
                        model=model or None,
                        max_tokens=16000,
                        on_token=_fire_stream,
                    )
                    addition, still_open = extract_lua_info(more)
                    if not addition:
                        addition = more.strip().strip("`").strip()
                    if not addition:
                        break
                    script = (script.rstrip() + "\\n" + addition.lstrip()).strip()
                    raw = raw + "\\n" + more
                    closed = not still_open or "SnowyStudiosUnload" in script
                    truncated = not closed
                    if closed:
                        break
                if truncated:
                    log.append(f"attempt {attempt}: reply never completed")
                    history = history + [
                        {"role": "assistant", "content": raw},
                        {"role": "user", "content": "The file is still incomplete. Return the full corrected Snowy Luau file in one ```lua block."},
                    ]
                    continue''',
    "pipeline/continuation",
)

open(SPATH, "w", encoding="utf-8", newline="").write(ssrc)
open(DPATH, "w", encoding="utf-8", newline="").write(dsrc)
print("file export + continuation wired")
