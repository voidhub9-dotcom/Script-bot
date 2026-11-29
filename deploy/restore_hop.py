PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()


def sub(old, new, label):
    global src
    got = src.count(old)
    if got != 1:
        print(f"ABORT {label}: {got}x")
        raise SystemExit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


# 1. drop the attempt counter from the card
sub(
    '''    if result.attempts:
        stats.append(f"{result.attempts} attempt" + ("s" if result.attempts != 1 else ""))
''',
    "",
    "attempts",
)

# 2. re-add the game-hop helper + presence hook
sub(
    "async def _presence_tick(bot: ScriptBot) -> None:",
    '''_HOP_COOLDOWN_SECONDS = 300
_hop_state: dict[str, float] = {}


async def _maybe_hop(bot: ScriptBot) -> bool:
    """Move the executor to the selected game when it sits in another one.

    JoinKeeper cannot relaunch Roblox while it is already foreground, so the
    bridge performs the switch and the connector reconnects on the new join.
    """
    import time

    try:
        selected = bot.store.load_selected()
    except Exception as exc:
        LOG.debug("hop: cannot read selection: %s", exc)
        return False
    if not selected:
        return False
    try:
        target = int(selected.get("placeId") or 0)
    except (TypeError, ValueError):
        return False
    if target <= 0:
        return False

    places = await _connected_places(bot)
    if not places or target in places:
        return False

    key = f"{target}:{sorted(places)}"
    now = time.monotonic()
    if now - _hop_state.get(key, 0.0) < _HOP_COOLDOWN_SECONDS:
        return False
    _hop_state[key] = now
    if len(_hop_state) > 50:
        _hop_state.clear()

    LOG.info("hop: executor is in %s, selected game is %s - teleporting",
             sorted(places), target)
    sent = await bot.pipeline.hop_client(target)
    if sent:
        LOG.info("hop: teleport requested to %s; connector will reconnect", target)
    else:
        LOG.warning("hop: teleport request failed for %s", target)
    return sent


@tasks.loop(minutes=2)
async def _presence_tick(bot: ScriptBot) -> None:''',
    "hop/helper",
)

# 3. call it before auto-build work
sub(
    '''    pending = [s for s in sessions if _should_autobuild(s)]''',
    '''    if await _maybe_hop(bot):
        return
    pending = [s for s in sessions if _should_autobuild(s)]''',
    "hop/call",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("hop restored, attempts removed")
