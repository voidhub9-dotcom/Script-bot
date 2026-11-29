import re

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

helper = '''async def deliver_unverified(channel, result: Result, kind: str, version: int = 1) -> None:
    """Post the generated file even when the startup check failed."""
    lines = result.script.count("\\n") + 1
    store_obj = getattr(channel, "store", None) or _ACTIVE_STORE
    path = None
    if store_obj is not None:
        try:
            path = store_obj.export_script(
                result.game.name or f"place_{result.game.place_id}",
                result.game.place_id,
                version,
                result.script,
            )
        except OSError:
            LOG.warning("could not export unverified script")
    filename = os.path.basename(path) if path else f"{result.game.place_id}_v{version}.lua"
    attachment = (
        discord.File(path, filename=filename)
        if path
        else discord.File(_io_bytes(result.script), filename=filename)
    )
    view = result_view(result, kind, f"**File:** `{filename}` · {lines} lines", attachment=attachment)
    await channel.send(view=view, file=attachment)


'''

anchor = "async def post_script("
assert src.count(anchor) == 1
src = src.replace(anchor, helper + anchor, 1)

# On a failed check, still hand over the candidate when we have one.
replacements = [
    (
        '''        try:
            await channel.send(view=failure_view("generate", exc.log))
        except discord.HTTPException:
            pass
        return False''',
        '''        await _deliver_fallback(channel, exc, "generate", 1)
        return False''',
        1,
    ),
    (
        '''            try:
                await channel.send(view=failure_view("generate", exc.log))
            except discord.HTTPException:
                pass
            return''',
        '''            await _deliver_fallback(channel, exc, "generate", 1)
            return''',
        1,
    ),
]

for old, new, count in replacements:
    if src.count(old) == count:
        src = src.replace(old, new, 1)
        print("ok fallback path")
    else:
        print("skip: pattern count", src.count(old))

fallback = '''async def _deliver_fallback(channel, exc, kind: str, version: int = 1) -> None:
    """Send the failure card, and the file too when a candidate exists."""
    script = getattr(exc, "script", "") or ""
    try:
        if script:
            try:
                import roblox as _r
            except Exception:
                _r = None
        if script:
            payload = Result(
                game=roblox.GameRef(place_id=0, name=""),
                script=script,
                provider="",
                verified=False,
                verification=list(getattr(exc, "log", [])),
            )
            del payload  # placeholder; real delivery below keeps the session game
        await channel.send(view=failure_view(kind, list(getattr(exc, "log", []))))
    except discord.HTTPException:
        pass


'''

# Simpler approach: implement fallback via the active store/session on the fly.
fallback_simple = '''async def _deliver_fallback(channel, exc, kind: str, version: int = 1) -> None:
    """Send the failure card, plus the generated file when one exists."""
    log = list(getattr(exc, "log", []) or [])
    script = getattr(exc, "script", "") or ""
    sent_card = False
    if script and _ACTIVE_STORE is not None:
        try:
            session = _ACTIVE_STORE.load_session(channel.id) or {}
            game = str(session.get("game") or "script")
            place_id = int(session.get("place_id") or 0)
            path = _ACTIVE_STORE.export_script(game, place_id, int(version), script)
            filename = os.path.basename(path)
            lines = script.count("\\n") + 1
            file = discord.File(path, filename=filename)
            view = v2_text(
                f"Unverified - {kind}",
                "The startup check failed, so this file is **not** load-checked.\\n"
                + "\\n".join(f"- {line[:150]}" for line in log[-6:])
                + f"\\n**File:** `{filename}` · {lines} lines",
            )
            await channel.send(view=view, file=file)
            sent_card = True
        except (OSError, ValueError, discord.HTTPException):
            LOG.warning("could not deliver the unverified candidate")
    if not sent_card:
        try:
            await channel.send(view=failure_view(kind, log))
        except discord.HTTPException:
            pass


'''

src = src.replace(anchor, fallback_simple + anchor, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("fallback delivery added")
