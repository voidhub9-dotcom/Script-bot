from __future__ import annotations

import asyncio
import datetime
import logging
import os
import re

import discord
from discord import app_commands
from discord.ext import commands, tasks

import store
import game_monitor
import monitor_settings
import monitor_log
import monitor_status
from config import Config
from pipeline import Pipeline, Result, VerificationFailed, BusyRun, PublicScriptAvailable
from game_switch import wait_for_switch, SwitchTimeout, SwitchSuperseded
from phone_status import describe as describe_phone

LOG = logging.getLogger("scriptbot.discord")
_ACTIVE_STORE = None

PINK = 0xFF8FAB
GREEN = 0x7BD88F
RED = 0xE75480
FOOTER = ""

# --- Custom Ivory emoji set ---
# The bot uploads emojis/ivory_*.png to its guilds once and then swaps the
# plain unicode emojis in its cards for the custom ones. If the upload is not
# possible, every message silently falls back to the unicode emojis.
EMOJI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emojis")

EMOJI_UNI_MAP = {
    "ivory_load": "\U0001f504",   # working / initializing
    "ivory_gear": "\u2699\ufe0f",  # processing
    "ivory_down": "\U0001f4e5",   # downloading
    "ivory_up": "\U0001f4e4",     # output ready
    "ivory_flask": "\U0001f9ea",   # sandbox
    "ivory_check": "\u2705",       # success
    "ivory_warn": "\u26a0\ufe0f", # warning
    "ivory_error": "\u274c",       # error
    "ivory_ai": "\U0001f914",      # AI rewrite
    "ivory_game": "\U0001f3ae",    # minigame / game
    "ivory_clock": "\u23f1\ufe0f", # time's up
    "ivory_trophy": "\U0001f3c6", # winner
    "ivory_flag": "\U0001f3c1",   # finished
    "ivory_gift": "\U0001f381",   # keys
    "ivory_stop": "\U0001f6d1",   # stopped
    "ivory_bolt": "\u26a1",       # fast
    "ivory_tag": "\U0001f3f7\ufe0f",  # tag
    "ivory_star": "\u2b50",       # star
    "ivory_party": "\U0001f389",  # celebration
    "ivory_q": "\u2753",          # question
}

EMOJI_ALIASES = {
    "\u2699": "ivory_gear",
    "\u26a0": "ivory_warn",
    "\u23f1": "ivory_clock",
    "\u231b": "ivory_clock",
    "\u23f3": "ivory_clock",
    "\U0001f3ad": "ivory_game",
    "\U0001f6ab": "ivory_error",
}

EMOJI_MAP: dict[str, str] = {}  # name -> "<:ivory_x:id>" once uploaded

# longest-first so "\u26a0\ufe0f" is replaced before the bare "\u26a0"
_EMOJI_SUB_RULES = sorted(
    [(u, n) for n, u in EMOJI_UNI_MAP.items()]
    + [(u, n) for u, n in EMOJI_ALIASES.items()],
    key=lambda kv: -len(kv[0]),
)


def emo(name: str) -> str:
    """Custom emoji string for a name, or its unicode fallback."""
    return EMOJI_MAP.get(name) or EMOJI_UNI_MAP.get(name, "")


def emo_button(name: str) -> discord.PartialEmoji:
    """Emoji for a ui.Button - PartialEmoji so custom emojis render properly."""
    return discord.PartialEmoji.from_str(emo(name))


def _sub_emojis(text) -> str:
    """Swap unicode emojis for the custom Ivory set when it's available."""
    text = str(text)
    if not EMOJI_MAP:
        return text
    for uni, name in _EMOJI_SUB_RULES:
        if uni in text:
            text = text.replace(uni, EMOJI_MAP[name])
    return text


def _fit_v2_text(text: str) -> str:
    """Cap a TextDisplay body at 4000 chars without cutting an emoji tag."""
    if len(text) <= 4000:
        return text
    text = text[:4000]
    cut = text.rfind("<:")
    if cut != -1 and ">" not in text[cut:]:
        text = text[:cut]
    return text


async def sync_ivory_emojis(bot: commands.Bot) -> None:
    """Upload the Ivory emoji set to the bot's guilds once; reuse after restarts."""
    global EMOJI_MAP
    state_path = os.path.join(bot.config.data_dir, "emoji_map.json")
    saved: dict = {}
    try:
        if os.path.exists(state_path):
            import json as _json

            with open(state_path, "r", encoding="utf-8") as handle:
                loaded = _json.load(handle)
            if isinstance(loaded, dict):
                saved = loaded
    except Exception as exc:  # corrupt state is not fatal
        LOG.warning("emoji map unreadable: %s", exc)

    changed = False
    for guild in bot.guilds:
        existing = {e.name: e for e in guild.emojis}
        for name in EMOJI_UNI_MAP:
            if name in existing:
                saved[name] = f"<:{name}:{existing[name].id}>"
                continue
            path = os.path.join(EMOJI_DIR, f"{name}.png")
            if not os.path.exists(path):
                LOG.info("emoji %s.png missing - keeping the default", name)
                continue
            try:
                with open(path, "rb") as handle:
                    created = await guild.create_custom_emoji(
                        name=name, image=handle.read(),
                        reason="ScriptBot custom emoji set")
                saved[name] = f"<:{name}:{created.id}>"
                changed = True
                LOG.info("uploaded emoji %s to guild %s", name, guild.id)
            except discord.Forbidden:
                LOG.warning(
                    "no Manage Emojis permission in guild %s - using default emojis",
                    guild.id)
            except Exception as exc:
                LOG.warning("emoji %s upload failed: %s", name, exc)

    EMOJI_MAP = dict(saved)
    if EMOJI_MAP and changed:
        try:
            import json as _json

            with open(state_path, "w", encoding="utf-8") as handle:
                _json.dump(EMOJI_MAP, handle, indent=2)
        except Exception as exc:
            LOG.warning("emoji map save failed: %s", exc)
    if EMOJI_MAP:
        LOG.info("%d custom emoji active", len(EMOJI_MAP))

async def _report_command_failure(ctx_or_interaction, message: str) -> None:
    """Best-effort clean error reply; never leaks tracebacks to users."""
    try:
        # Duck-typed: an (app-command) interaction carries response/followup;
        # a prefix-command Context instead carries reply().
        if hasattr(ctx_or_interaction, "response") and hasattr(ctx_or_interaction, "followup"):
            if ctx_or_interaction.response.is_done():
                await ctx_or_interaction.followup.send(message, ephemeral=True)
            else:
                await ctx_or_interaction.response.send_message(message, ephemeral=True)
        else:
            await ctx_or_interaction.reply(message, mention_author=False)
    except Exception:
        LOG.debug("error reply could not be delivered", exc_info=True)


class ScriptBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(
            command_prefix=config.command_prefix,
            intents=intents,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.config = config
        self.pipeline = Pipeline(config)
        self.store = store.Store(config.data_dir)
        self.pending: dict[int, dict] = {}
        self._runs: dict[str, tuple[asyncio.Task, object | None]] = {}
        global _ACTIVE_STORE
        _ACTIVE_STORE = self.store

    async def setup_hook(self) -> None:
        self.add_view(ChannelMenuView(self))
        self.tree.on_error = self._on_tree_error
        await self._sync_commands_resilient()

    async def _sync_commands_resilient(self, attempts: int = 3) -> None:
        """Sync slash commands with bounded retries: a transient Discord API
        failure at boot must not take the whole bot down."""
        if self.config.guild_ids:
            for gid in self.config.guild_ids:
                guild = discord.Object(id=gid)
                self.tree.copy_global_to(guild=guild)
                await self._sync_with_retry(guild=guild, attempts=attempts)
                LOG.info("synced commands to guild %s", gid)
        else:
            await self._sync_with_retry(attempts=attempts)
            LOG.info("synced global commands")

    async def _sync_with_retry(self, guild=None, attempts: int = 3) -> None:
        for attempt in range(1, max(1, attempts) + 1):
            try:
                await self.tree.sync(guild=guild)
                return
            except (discord.HTTPException, OSError) as exc:
                if attempt >= attempts:
                    LOG.error("command sync failed after %d attempt(s): %s", attempt, exc)
                    raise
                wait = 2.0 * attempt
                LOG.warning("command sync attempt %d failed (%s); retrying in %.0fs",
                            attempt, exc, wait)
                await asyncio.sleep(wait)

    async def _on_tree_error(self, interaction: discord.Interaction,
                             error: app_commands.AppCommandError) -> None:
        """Slash-command errors: known failures get a clean message, the rest are logged."""
        # CommandOnCooldown subclasses CheckFailure: check it first.
        if isinstance(error, app_commands.CommandOnCooldown):
            await _report_command_failure(
                interaction, f"Slow down; try again in {error.retry_after:.0f}s.")
            return
        if isinstance(error, app_commands.CheckFailure):
            await _report_command_failure(interaction, "You are not allowed to use this command here.")
            return
        if isinstance(error, app_commands.CommandInvokeError):
            LOG.exception("app command failed: %s", getattr(interaction, "command", None),
                          exc_info=(type(error.original), error.original,
                                    error.original.__traceback__))
            await _report_command_failure(
                interaction, "That command failed. Check the bot logs for details.")
            return
        LOG.error("unhandled app command error: %s", type(error).__name__)
        await _report_command_failure(interaction, "That command failed.")

    async def on_command_error(self, ctx: commands.Context,
                               error: commands.CommandError) -> None:
        """Prefix-command errors: silent for noise, clean for the rest."""
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.NotOwner):
            await _report_command_failure(ctx, "Only the bot owner may use this command.")
            return
        # CommandOnCooldown subclasses CheckFailure: check it first.
        if isinstance(error, commands.CommandOnCooldown):
            await _report_command_failure(ctx, f"Slow down; try again in {error.retry_after:.0f}s.")
            return
        if isinstance(error, (commands.MissingPermissions, commands.CheckFailure)):
            await _report_command_failure(ctx, "You are not allowed to use this command here.")
            return
        if isinstance(error, commands.DisabledCommand):
            await _report_command_failure(ctx, "That command is currently disabled.")
            return
        if isinstance(error, commands.CommandInvokeError):
            LOG.exception("command failed: %s", ctx.command,
                          exc_info=(type(error.original), error.original,
                                    error.original.__traceback__))
            await _report_command_failure(ctx, "That command failed. Check the bot logs for details.")
            return
        LOG.error("unhandled command error (%s): %s", type(error).__name__, error)
        await _report_command_failure(ctx, "That command failed.")

    async def on_ready(self) -> None:
        LOG.info("logged in as %s (%s)", self.user, getattr(self.user, "id", "?"))
        try:
            await sync_ivory_emojis(self)
        except Exception as exc:
            LOG.warning("emoji sync failed: %s", exc)
        if not _presence_tick.is_running():
            try:
                _presence_tick.start(self)
            except RuntimeError as exc:
                LOG.debug("presence loop already running: %s", exc)
        if not _game_presence_tick.is_running():
            try:
                _game_presence_tick.start(self)
            except RuntimeError as exc:
                LOG.debug("game presence heartbeat already running: %s", exc)
        if not _requeue_tick.is_running():
            try:
                _requeue_tick.start(self)
            except RuntimeError as exc:
                LOG.debug("requeue loop already running: %s", exc)
        if not _monitor_tick.is_running():
            try:
                _monitor_tick.start(self)
            except RuntimeError as exc:
                LOG.debug("monitor loop already running: %s", exc)
        if not _watchdog_tick.is_running():
            try:
                _watchdog_tick.start(self)
            except RuntimeError as exc:
                LOG.debug("watchdog loop already running: %s", exc)
        global _STATUS_VIEW_REGISTERED
        if not _STATUS_VIEW_REGISTERED:
            try:
                self.add_view(StatusActionsView(self))
                _STATUS_VIEW_REGISTERED = True
                LOG.info("status buttons registered")
            except Exception as exc:
                LOG.warning("status buttons could not be registered: %s", exc)


_CLIENT_LINE = re.compile(r"([0-9a-fA-F-]{8,})\s*\|\s*([^@\n]+)@([^(]+)\(place=(\d+)")


def _should_autobuild(session: dict) -> bool:
    """First join or capped auto-retry after failure, never an endless loop."""
    if session.get("auto_built"):
        return False
    try:
        if int(session.get("auto_failures") or 0) >= 3:
            return False
    except (TypeError, ValueError):
        return False
    if session.get("next_auto_attempt_at"):
        try:
            next_at = datetime.datetime.fromisoformat(
                str(session["next_auto_attempt_at"]).replace("Z", "+00:00")
            )
            if next_at > datetime.datetime.now(datetime.timezone.utc):
                return False
        except (TypeError, ValueError):
            # Malformed retry timestamp is not permission to spam builds.
            return False
    try:
        if int(session.get("current_version") or 0) > 0:
            return False
    except (TypeError, ValueError):
        pass
    try:
        return int(session.get("place_id") or 0) > 0
    except (TypeError, ValueError):
        return False


async def _connected_places(bot: ScriptBot) -> set[int]:
    """Place IDs with a live executor, best effort (never raises)."""
    try:
        async with bot.pipeline._mcp() as mcp:
            await mcp.list_tools()
            raw = await bot.pipeline._safe(mcp, ("list-clients", "clients"))
    except Exception as exc:
        LOG.debug("presence check failed: %s", exc)
        return set()
    if not raw or "no roblox client" in raw.lower():
        return set()
    places: set[int] = set()
    for line in raw.splitlines():
        match = _CLIENT_LINE.search(line)
        if match:
            try:
                places.add(int(match.group(4)))
            except ValueError:
                continue
    return places


async def _same_game_place(bot: ScriptBot, target: int, place: int) -> bool:
    """Verified same-game check for the switch gate, presence and hop guard.

    A queue legitimately moves the client from a lobby place into that game's
    gameplay place. Only the place -> universe relations proven from a live
    client (recorded at queue success) can confirm this; anything unproven stays
    False, so the gate keeps its original exact-place behaviour.
    """
    try:
        return bot.store.same_place_family(int(target), int(place))
    except Exception:
        return False


async def _cancel_old_game_runs(bot: ScriptBot, target: int) -> None:
    """New operator game choice supersedes in-flight work for other places."""
    current = asyncio.current_task()
    for key, (task, _msg) in list(bot._runs.items()):
        if task is current or task.done() or key in (f"gen:{target}", f"rev:{target}"):
            continue
        if key.startswith(("gen:", "rev:")):
            await _stop_run(bot, key)


async def _publish_and_wait_for_game(bot: ScriptBot, session: dict,
                                     on_stage=None, *,
                                     already_published: dict | None = None) -> dict:
    """Publish the user's game choice, then verify the new executor BEFORE AI.

    This runs on every explicit action, including old game-channel buttons.
    The background presence tick supplies server-side join acknowledgements.
    """
    selected = already_published or bot.store.select_game(session)
    target = int(selected["placeId"])
    request_id = str(selected["requestId"])
    await _cancel_old_game_runs(bot, target)
    if on_stage:
        await on_stage(f"Checking UGPhone for place {target} before running AI. No credits spent yet.")
    import adb_switch
    await wait_for_switch(target, request_id, bot.store.load_selected,
                          lambda: _connected_places(bot),
                          timeout=max(30.0, float(os.getenv("GAME_SWITCH_TIMEOUT", "180"))),
                          interval=5.0, on_stage=on_stage,
                          same_game=lambda place: _same_game_place(bot, target, place),
                          on_retry=adb_switch.switch if adb_switch.configured() else None,
                          retry_after=90.0)
    return selected


async def _post_public_matches(target, exc: "PublicScriptAvailable") -> None:
    """Show what already exists instead of writing a new script."""
    lines = [f"**{discord.utils.escape_markdown(str(exc.game_label))}** — public scripts already cover this:"]
    for item in exc.matches[:3]:
        title = discord.utils.escape_markdown(str(item.get("title") or "")[:90])
        kind = "readable code" if item.get("readable") else "loader only"
        lines.append(f"• **{title}** · `{item.get('provider') or 'public'}` · {kind}")
        lines.append(f"  {item.get('url') or ''}")
    lines.append("")
    lines.append("Third-party loaders: ScriptBot has not unpacked, run or verified them. "
                 "Open a link only if you trust that source.")
    lines.append("")
    lines.append("Want a checked build anyway? Send `build: <what you want>`.")
    try:
        await target.send(view=v2_text("Already available publicly", "\n".join(lines)))
    except discord.HTTPException:
        LOG.warning("could not report public matches")


async def _auto_generate(bot: ScriptBot, session: dict) -> bool | None:
    """Build + verify + deliver for a channel whose first client just arrived."""
    channel_id = int(session.get("channel_id") or 0)
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            LOG.warning("auto-generate: cannot reach channel %s", channel_id)
            return False
    place_id = int(session.get("place_id") or 0)
    model_filter = str(session.get("model_filter") or "")
    feature = ""
    for turn in session.get("turns", []) or []:
        if turn.get("kind") == "generate" and turn.get("request"):
            feature = str(turn.get("request"))
            break
    if not feature:
        feature = "a useful script for this game"
    try:
        prog = await channel.send(view=v2_text("Working", "Executor joined — auto-building the script…"))
    except discord.HTTPException:
        LOG.warning("auto-generate: cannot post progress in channel %s", channel_id)
        return False

    _track_run(bot, f"gen:{place_id}", prog)

    _stage = _progress_writer(prog)

    try:
        result = await bot.pipeline.generate(
            str(place_id), feature, model=model_filter, verify=True,
            max_attempts=bot.config.generate_attempts, on_stage=_stage,
        )
    except BusyRun:
        await _safe_edit(prog, "Already running", "Another run for this game is in progress.")
        return None  # another run owns this game; don't consume retry budget
    except PublicScriptAvailable as exc:
        await _safe_edit(prog, "Already available", "A public script already covers this request.")
        await _post_public_matches(channel, exc)
        return False
    except VerificationFailed as exc:
        await _safe_edit(prog, "Verification failed", "Auto-build could not verify. Use Generate to retry.")
        try:
            await channel.send(view=failure_view("generate", exc.log))
        except discord.HTTPException:
            pass
        return False
    except Exception:
        LOG.exception("auto-generate failed for place %s", place_id)
        await _safe_edit(prog, "Failed", "Auto-build failed. Use Generate to retry.")
        return False
    finally:
        _untrack_run(bot, f"gen:{place_id}")
    updated = bot.store.append_turn(
        channel_id, "generate", feature, result.script, result.verified,
        result.attempts, result.provider, result.model_actual, result.verification,
    )
    bot.store.log_history({
        "guild": session.get("guild_id"),
        "channel": channel_id,
        "game": result.game.name,
        "place": result.game.place_id,
        "kind": "generate",
        "model": result.model_actual,
        "provider": result.provider,
        "verified": result.verified,
        "attempts": result.attempts,
        "auto": True,
    })
    try:
        await post_script(channel, result, "generate", updated["current_version"])
    except discord.HTTPException:
        LOG.exception("auto-generate: delivery failed in channel %s", channel_id)
        await _safe_edit(prog, "Delivery failed", "Script saved but file post failed.")
        return False
    await _safe_edit(prog, " Done ", f"Auto-built v{updated['current_version']}.")
    return True


_HOP_COOLDOWN_SECONDS = 300
_hop_state: dict[str, float] = {}


async def _maybe_hop(bot: ScriptBot) -> bool:
    """Move the executor to the selected game when it sits in another one.

    JoinKeeper cannot relaunch Roblox while it is already foreground, so the
    bridge performs the switch and the connector reconnects on the new join.
    """
    import time

    # JoinKeeper is responsible for switching Android tasks. The optional
    # Roblox teleport is only a fallback and must not close active games by
    # default: most third-party place teleports silently fail.
    if os.getenv("HOP_ROBLOX_TELEPORT", "0").strip() != "1":
        return False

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
    # Same game, different place (lobby vs gameplay): never hop the client
    # back out of the game the queue just entered.
    for place in sorted(places):
        if await _same_game_place(bot, target, place):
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


@tasks.loop(seconds=15)
async def _game_presence_tick(bot: ScriptBot) -> None:
    """Keep a fresh independent executor acknowledgement while long AI runs execute."""
    _beat("game-presence")
    try:
        selected = bot.store.load_selected()
        if selected:
            places = await _connected_places(bot)
            target = int(selected.get("placeId") or 0)
            universe_match = False
            if target not in places:
                for place in sorted(places):
                    if await _same_game_place(bot, target, place):
                        universe_match = True
                        break
            bot.store.record_game_presence(selected, places,
                                           universe_match=universe_match)
            # Presence is informational, not trusted execution evidence.
            if bot.config.session_supervisor_enabled and target > 0:
                bot.pipeline.sessions.observe_presence(
                    target, int(selected.get('universeId') or 0),
                    present=(target in places or universe_match))
    except Exception:
        LOG.exception("game presence heartbeat failed")


_REQUEUE_LAST: dict[int, float] = {}
_REQUEUE_COOLDOWN = 300.0


def _requeue_due(places: set[int], lobby: int, busy: bool, last_at: float,
                 now: float, cooldown: float = _REQUEUE_COOLDOWN) -> bool:
    """True only when the executor sits idle in the lobby and the cooldown elapsed.

    A client anywhere other than the lobby is still inside its round, so a
    finished moon has to hand the executor back to the lobby before we queue
    again. A busy run also blocks the queue so a delivery is never disturbed.
    """
    if busy or lobby <= 0 or lobby not in places:
        return False
    if any(int(place) != int(lobby) for place in places):
        return False
    return (now - last_at) >= cooldown


@tasks.loop(seconds=45)
async def _requeue_tick(bot: ScriptBot) -> None:
    """Cycle rounds: when the client falls back to the lobby, queue the next moon."""
    _beat("requeue")
    if not getattr(bot.config, "auto_requeue_enabled", False):
        return
    try:
        selected = bot.store.load_selected()
        if not selected:
            return
        lobby = 0
        try:
            lobby = int(selected.get("placeId") or 0)
        except (TypeError, ValueError):
            return
        if lobby <= 0 or bot._runs:
            return
        places = await _connected_places(bot)
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if not _requeue_due(places, lobby, bool(bot._runs),
                            _REQUEUE_LAST.get(lobby, 0.0), now):
            return
        # Stamp the attempt first so a slow bridge cannot stack up a second one.
        _REQUEUE_LAST[lobby] = now
        from roblox import GameRef
        ref = GameRef(place_id=lobby,
                      universe_id=int(selected.get("universeId") or 0) or None,
                      name=str(selected.get("name") or ""))
        warnings: list[str] = []
        async with bot.pipeline._mcp() as mcp:
            await mcp.list_tools()
            started = await bot.pipeline._auto_enter_gameplay(mcp, ref, warnings)
        LOG.info("requeue: %s for lobby %s%s", "queued" if started else "declined", lobby,
                 (" - " + "; ".join(warnings[:2])) if warnings else "")
        if started:
            await _monitor_alert(bot, "queue",
                                 f"🚶 **Queueing the next moon** in lobby {lobby}.")
        else:
            detail = (": " + "; ".join(warnings[:2])) if warnings else "."
            await _monitor_alert(bot, "queue-failed",
                                 f"⚠️ **Queue attempt did not start** in lobby {lobby}{detail}")
    except Exception:
        LOG.exception("requeue tick failed")


_MONITOR_STATE: dict[str, dict] = {}
_MONITOR_ALERTS: dict[tuple[int, str], float] = {}
_LAST_ALERT: dict = {}
_ALERT_COOLDOWN = 600.0


async def _monitor_alert(bot: ScriptBot, kind: str, text: str) -> None:
    """Post one monitor alert to the selected game's channel, throttled per kind."""
    try:
        selected = bot.store.load_selected() or {}
        channel_id = int(selected.get("channelId") or 0)
    except (TypeError, ValueError):
        return
    if channel_id <= 0:
        return
    try:
        place_id = int(selected.get("placeId") or 0)
    except (TypeError, ValueError):
        place_id = 0
    limits = monitor_settings.settings_for(bot.config.data_dir, place_id)
    now = datetime.datetime.now(datetime.timezone.utc).timestamp()
    key = (channel_id, kind)
    if now - _MONITOR_ALERTS.get(key, 0.0) < float(limits["alert_cooldown"]):
        return
    _MONITOR_ALERTS[key] = now
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except Exception as exc:
            LOG.debug("monitor alert: channel %s unavailable: %s", channel_id, exc)
            return
    try:
        await channel.send(text)
        _LAST_ALERT.update({"kind": kind, "at": now, "channel": channel_id})
    except Exception as exc:
        LOG.warning("monitor alert failed for %s: %s", kind, exc)


async def _read_monitor(bot: ScriptBot) -> dict | None:
    """Read one bounded in-game sample; never raises."""
    try:
        async with bot.pipeline._mcp() as mcp:
            await mcp.list_tools()
            tool = mcp.find_tool("get-data-by-code", "data-by-code")
            if not tool:
                return None
            key = mcp.arg_key(tool, "code", "source", "script")
            if not key:
                return None
            raw = await mcp.call_tool(tool, {key: game_monitor.MONITOR_LUA})
        return game_monitor.parse_monitor(str(raw))
    except Exception as exc:
        LOG.debug("monitor probe failed: %s", exc)
        return None


async def _send_nudge(bot: ScriptBot) -> bool:
    """Small jump-and-step so a stalled avatar can unstick itself."""
    try:
        async with bot.pipeline._mcp() as mcp:
            await mcp.list_tools()
            tool = mcp.find_tool("execute", "execute-file", "execute_file")
            if not tool:
                return False
            key = mcp.arg_key(tool, "code", "content", "source", "script")
            if not key:
                return False
            reply = str(await mcp.call_tool(tool, {key: game_monitor.NUDGE_LUA}))
        return "no-character" not in reply
    except Exception as exc:
        LOG.debug("monitor nudge failed: %s", exc)
        return False


async def _monitor_step(bot: ScriptBot) -> None:
    """Notice a stalled, dead or lobby-displaced client and recover from it."""
    if not getattr(bot.config, "game_monitor_enabled", False):
        return
    try:
        selected = bot.store.load_selected() or {}
        try:
            lobby = int(selected.get("placeId") or 0)
        except (TypeError, ValueError):
            lobby = 0
        info = await _read_monitor(bot)
        place = int((info or {}).get("place") or 0)
        state = _MONITOR_STATE.setdefault("current", {"still": 0, "nudges": 0, "dead_since": None,
                                                 "stalled": 0, "progress": {}})
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        was_offline = state.get("phase") == "offline"
        if info and was_offline:
            await _monitor_alert(bot, "online",
                                 f"🟢 **Client back online** in place {place}. Resuming.")
        if not info:
            if state.get("phase") not in (None, "offline"):
                await _monitor_alert(bot, "offline",
                                     "🔌 **Client offline** — no Roblox client is connected to the "
                                     "bridge. The queue loop waits until it comes back.")
            monitor_log.record(bot.config.data_dir,
                               {"kind": "decision", "place": 0, "action": "offline",
                                "still": 0, "nudges": 0, "stalled": 0})
            state.update({"still": 0, "nudges": 0, "dead_since": None, "phase": "offline",
                          "place": 0, "health": None, "moving": False, "counters": {},
                          "updated": now, "last_action": "offline"})
            return
        if int(info.get("health") or 0) > 0:
            state["dead_since"] = None
        else:
            died_now = state["dead_since"] is None
            state["dead_since"] = state["dead_since"] or now
            if died_now:
                await _monitor_alert(bot, "dead",
                                     f"💀 **Died in place {place}.** Waiting for the respawn; "
                                     "if it has not recovered in 60 s I will return it to the lobby "
                                     "and queue the next moon.")
        dead_seconds = (now - state["dead_since"]) if state["dead_since"] else 0.0
        if info.get("moving"):
            state["still"] = 0
        else:
            state["still"] += 1
        # Alive and walking is not the same as earning this round: watch the
        # leaderstat counters and escalate when they stop rising.
        progress = info.get("progress") or {}
        gain = game_monitor.progress_increased(state.get("progress"), progress)
        if gain is False:
            state["stalled"] = int(state.get("stalled") or 0) + 1
        else:
            # True (earning) or None (no comparable counters, or counters reset
            # by a new round): neither is evidence of a stall.
            state["stalled"] = 0
        if progress:
            state["progress"] = progress
        if lobby > 0 and place != lobby and state.get("game_place") != place:
            state["game_place"] = place
            # A fresh round starts its counters near zero, so never carry the
            # previous round's stall count or baseline into it.
            state["stalled"] = 0
            earned = ", ".join(f"{k}={v}" for k, v in sorted(progress.items())) if progress else "no counters"
            await _monitor_alert(bot, "round",
                                 f"🌕 **Round started** in place {place} ({earned}).")
        elif lobby > 0 and place == lobby and state.get("game_place"):
            state["game_place"] = 0
            await _monitor_alert(bot, "lobby",
                                 "🏠 **Back in the lobby.** Queueing the next moon.")
        limits = monitor_settings.settings_for(bot.config.data_dir, lobby)
        action = game_monitor.monitor_decision(info, lobby, state["still"],
                                               dead_seconds, state["nudges"],
                                               stalled_checks=int(state.get("stalled") or 0),
                                               dead_grace=float(limits["dead_grace"]),
                                               max_nudges=int(limits["max_nudges"]),
                                               max_stalled=int(limits["stall_checks"]))
        monitor_log.record(bot.config.data_dir, {
            "kind": "decision", "place": place, "action": action,
            "health": info.get("health"), "moving": bool(info.get("moving")),
            "state": str(info.get("state") or ""), "still": state["still"],
            "nudges": state["nudges"], "stalled": int(state.get("stalled") or 0),
            "dead_seconds": round(dead_seconds, 1), "counters": progress,
            "stall_limit": int(limits["stall_checks"]),
        })
        state.update({"place": place, "health": info.get("health"),
                      "moving": bool(info.get("moving")), "counters": dict(progress),
                      "updated": now, "last_action": action,
                      "stall_limit": int(limits["stall_checks"]),
                      "max_nudges": int(limits["max_nudges"])})
        if action == "ok":
            state["nudges"] = 0
            state["phase"] = "playing"
            return
        if action == "nudge":
            sent = await _send_nudge(bot)
            state["nudges"] += 1
            LOG.info("monitor: stationary in %s, nudge %s (%s)", place, state["nudges"],
                     "sent" if sent else "failed")
            return
        if action == "wait-respawn":
            LOG.info("monitor: dead in %s for %.0fs, waiting for respawn", place, dead_seconds)
            state["phase"] = "dead"
            return
        if action == "in-lobby":
            state.update({"still": 0, "nudges": 0, "phase": "lobby",
                          "stalled": 0, "progress": {}})
            return
        if action == "offline":
            state.update({"still": 0, "nudges": 0, "dead_since": None})
            return
        if action == "stalled":
            LOG.warning("monitor: no progress in %s across %s checks; recovering",
                        place, state.get("stalled"))
            await _monitor_alert(bot, "stalled",
                                 f"📉 **No progress in place {place}** for {state.get('stalled')} "
                                 f"checks while alive and moving (counters held at "
                                 f"{', '.join(f'{k}={v}' for k, v in sorted(progress.items())) or 'nothing'}). "
                                 "Returning it to the lobby and queueing the next moon.")
            state.update({"still": 0, "nudges": 0, "dead_since": None,
                          "stalled": 0, "progress": {}, "phase": "stalled"})
            if lobby > 0:
                _REQUEUE_LAST[lobby] = 0.0
                await bot.pipeline.hop_client(lobby)
            return
        # Nothing has moved it: dead too long, or stationary through every nudge.
        reason = "dead" if dead_seconds else "stuck"
        LOG.warning("monitor: %s in %s after %d nudges and %.0fs dead; forcing a return to the lobby",
                    reason, place, state["nudges"], dead_seconds)
        if reason == "stuck":
            await _monitor_alert(bot, "stuck",
                                 f"🧱 **Stuck in place {place}** after {state['nudges']} nudges. "
                                 "Returning it to the lobby and queueing the next moon.")
        else:
            await _monitor_alert(bot, "dead-escalated",
                                 f"💀 **Dead in place {place} for {dead_seconds:.0f}s.** Returning it "
                                 "to the lobby and queueing the next moon.")
        state.update({"still": 0, "nudges": 0, "dead_since": None})
        if lobby > 0:
            _REQUEUE_LAST[lobby] = 0.0  # requeue the moment the client lands
            await bot.pipeline.hop_client(lobby)
    except Exception:
        LOG.exception("monitor tick failed")


_LOOP_BEATS: dict[str, float] = {}
_LOOP_BAD: dict[str, bool] = {}
_LOOP_INTERVALS = {"monitor": 60.0, "requeue": 45.0, "presence": 120.0,
                   "game-presence": 15.0, "watchdog": 60.0}
_LOOPS_OVERRIDE: dict | None = None
_WATCHDOG_READY = False


def _beat(name: str) -> None:
    """Record that a background loop finished an iteration."""
    _LOOP_BEATS[name] = datetime.datetime.now(datetime.timezone.utc).timestamp()


@tasks.loop(seconds=60)
async def _watchdog_tick(bot: ScriptBot) -> None:
    """Warn in Discord when a background loop stops or stops making progress."""
    global _WATCHDOG_READY
    _beat("watchdog")
    loops = _LOOPS_OVERRIDE if _LOOPS_OVERRIDE is not None else {
        "monitor": _monitor_tick, "requeue": _requeue_tick,
        "presence": _presence_tick, "game-presence": _game_presence_tick}
    try:
        now = datetime.datetime.now(datetime.timezone.utc).timestamp()
        if not _WATCHDOG_READY and all(name in _LOOP_BEATS for name in loops):
            _WATCHDOG_READY = True
            LOG.info("watchdog: watching %s", ", ".join(sorted(loops)))
        for name, loop in loops.items():
            beat = _LOOP_BEATS.get(name)
            if beat is None:
                # Never ticked since startup: nothing has stopped yet.
                continue
            interval = _LOOP_INTERVALS.get(name, 60.0)
            stopped = not loop.is_running()
            silent = (now - beat) > (interval * 2.5 + 30)
            broken = stopped or silent
            if broken and not _LOOP_BAD.get(name):
                _LOOP_BAD[name] = True
                why = ("is not running" if stopped
                       else f"has not ticked for {int(now - beat)}s")
                LOG.error("watchdog: %s loop %s", name, why)
                await _monitor_alert(bot, f"loop-{name}",
                                     f"⚠️ **The {name} loop {why}.** The monitor cannot act until "
                                     "it recovers; check `journalctl -u scriptbot -n 100`.")
            elif not broken and _LOOP_BAD.get(name):
                _LOOP_BAD[name] = False
                LOG.warning("watchdog: %s loop recovered", name)
                await _monitor_alert(bot, f"loop-{name}-back",
                                     f"✅ **The {name} loop is running again** "
                                     f"(last tick {int(now - beat)}s ago).")
    except Exception:
        LOG.exception("watchdog tick failed")


@tasks.loop(seconds=60)
async def _monitor_tick(bot: ScriptBot) -> None:
    """Sample once, act on it, then bring the pinned status message up to date."""
    _beat("monitor")
    if not getattr(bot.config, "game_monitor_enabled", False):
        return
    try:
        await _monitor_step(bot)
    except Exception:
        LOG.exception("monitor tick failed")
    try:
        await _refresh_status(bot)
    except Exception:
        LOG.exception("status refresh failed")


async def _refresh_status(bot: ScriptBot) -> None:
    """Create the pinned status message once, then edit it only when it changed."""
    try:
        selected = bot.store.load_selected() or {}
        channel_id = int(selected.get("channelId") or 0)
    except (TypeError, ValueError):
        return
    if channel_id <= 0:
        return
    state = _MONITOR_STATE.get("current") or {}
    body = monitor_status.render(int(selected.get("placeId") or 0), state)
    saved = monitor_status.load(bot.config.data_dir)
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except Exception:
            return
    message = None
    if saved.get("messageId") and int(saved.get("channelId") or 0) == channel_id:
        try:
            message = await channel.fetch_message(int(saved["messageId"]))
        except Exception:
            message = None
    if message is not None:
        missing_view = not message.components
        changed = message.content != body
        if changed or missing_view:
            # Never pass view=None: discord.py reads that as "strip the components".
            kwargs: dict = {}
            if changed:
                kwargs["content"] = body
            if missing_view:
                kwargs["view"] = StatusActionsView(bot)
            try:
                await message.edit(**kwargs)
            except Exception:
                LOG.debug("status edit failed", exc_info=True)
        return
    try:
        message = await channel.send(content=body, view=StatusActionsView(bot))
    except Exception:
        LOG.exception("status message could not be posted")
        return
    try:
        await message.pin()
    except Exception:
        LOG.warning("status message could not be pinned (needs Manage Messages)")
    monitor_status.save(bot.config.data_dir, channel_id, message.id)


@tasks.loop(minutes=2)
async def _presence_tick(bot: ScriptBot) -> None:
    """Auto-build once per game channel when its first executor arrives."""
    _beat("presence")
    try:
        sessions = bot.store.list_sessions()
    except Exception as exc:
        LOG.warning("presence: cannot list sessions: %s", exc)
        return
    selected = bot.store.load_selected()
    if not selected:
        return
    places = await _connected_places(bot)
    if await _maybe_hop(bot):
        return
    target = int(selected.get("placeId") or 0)
    pending = [s for s in sessions if _should_autobuild(s)
               and int(s.get("place_id") or 0) == target]
    if not pending or target not in places:
        return
    for session in pending:
        try:
            place_id = int(session.get("place_id") or 0)
        except (TypeError, ValueError):
            continue
        if place_id not in places:
            continue
        channel_id = int(session.get("channel_id") or 0)
        if (f"gen:{place_id}" in bot._runs or
                f"rev:{place_id}" in bot._runs):
            continue  # the operator already has a run waiting or executing
        LOG.info("presence: first client in place %s, auto-building for channel %s", place_id, channel_id)
        try:
            ok = await _auto_generate(bot, session)
        except Exception:
            LOG.exception("presence: auto-generate crashed for channel %s", channel_id)
            continue
        if ok is None:
            continue
        if ok:
            session["auto_built"] = True
            session.pop("next_auto_attempt_at", None)
        else:
            failures = int(session.get("auto_failures") or 0) + 1
            session["auto_failures"] = failures
            if failures < 3:
                delay = (15, 60)[failures - 1]
                next_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=delay)
                session["next_auto_attempt_at"] = next_at.isoformat()
            else:
                session["auto_built"] = True  # exhausted; manual Generate remains available
        try:
            bot.store.save_session(session)
        except Exception as exc:
            LOG.warning("presence: cannot save session %s: %s", channel_id, exc)
            continue
        if not ok:
            LOG.info("presence: auto-build did not deliver for channel %s", channel_id)


def v2_text(title: str, description: str, color: int = PINK) -> discord.ui.LayoutView:
    """Components-V2 replacement for the old embed helper."""
    box = discord.ui.Container(accent_colour=color)
    # TextDisplay is capped at 4000 chars by Discord; cap the whole body so
    # a long title plus description can never make the send/edit fail.
    # Unicode emojis are swapped for the custom Ivory set when uploaded.
    text = _fit_v2_text(_sub_emojis(f"## {title}\n{description}"))
    box.add_item(discord.ui.TextDisplay(text))
    view = discord.ui.LayoutView()
    view.add_item(box)
    return view


def menu_markdown(pending: dict) -> str:
    game = discord.utils.escape_markdown(str(pending.get("game") or "_not set_"))
    feature = discord.utils.escape_markdown(str(pending.get("feature") or "_general utility_"))
    return (
        "Pick a game and the bot will build and load-check a Snowy script for it.\n\n"
        f"**Game:** {game}\n"
        f"**Feature:** {feature}\n\n"
        "1. **Set game**   2. **Generate**"
    )


def _script_tabs(script: str, limit: int = 12) -> list[str]:
    """Pull the tab names the script actually creates (Snowy win:Tab{Name=...})."""
    tabs: list[str] = []
    for match in re.finditer(r":Tab\s*\(", script):
        chunk = script[match.end():match.end() + 250]
        found = re.search(r'Name\s*=\s*"([^"]{1,40})"', chunk) or \
            re.search(r'Title\s*=\s*"([^"]{1,40})"', chunk)
        if found and found.group(1) not in tabs:
            tabs.append(found.group(1))
        if len(tabs) >= limit:
            break
    if "local LEARNED = nil" in script:
        tabs = [t for t in tabs if t != "Learned"]  # that tab is built only when learned data is baked in
    return tabs


_THUMB_CACHE: dict[int, str | None] = {}


async def _game_thumb(place_id: int) -> str | None:
    """Official Roblox game icon URL for a place, cached; None on any failure."""
    if place_id in _THUMB_CACHE:
        return _THUMB_CACHE[place_id]
    url: str | None = None
    try:
        import aiohttp

        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=8)
        ) as http:
            async with http.get(
                "https://thumbnails.roblox.com/v1/places/gameicons",
                params={
                    "placeIds": str(place_id),
                    "size": "512x512",
                    "format": "Png",
                    "isCircular": "false",
                },
            ) as resp:
                data = await resp.json(content_type=None)
                items = (data or {}).get("data") or []
                if items and items[0].get("state") == "Completed":
                    url = items[0].get("imageUrl")
    except Exception:
        url = None
    _THUMB_CACHE[place_id] = url
    return url


def result_view(
    result: Result,
    kind: str,
    note: str = "",
    thumb: str | None = None,
    attachment: discord.File | None = None,
) -> discord.ui.LayoutView:
    """Premium delivery card: game header + thumbnail, features, checklist, stats."""
    delivery_mode = (result.feature_audit or {}).get("request_fulfillment", {}).get("delivery_mode")
    fallback = delivery_mode in ("read_only_fallback", "universal_toolkit")
    if delivery_mode == "universal_toolkit":
        from universal_toolkit import UNIVERSAL_SCRIPT_LABEL
        badge = UNIVERSAL_SCRIPT_LABEL
    else:
        badge = ("READ-ONLY FALLBACK — no gameplay automation" if fallback else
                 ("UI startup checked (features untested)" if result.verified else "Unverified"))
    color = (PINK if fallback else (GREEN if result.verified else RED))
    game_name = discord.utils.escape_markdown(
        str(result.game.name or result.game.label()))
    lines = [
        f"**{game_name}** · place `{result.game.place_id}`",
    ]
    if result.feature:
        lines.append(
            "**Requested:** "
            + discord.utils.escape_markdown(result.feature)[:400])
    tabs = _script_tabs(result.script)
    if tabs:
        lines.append(
            "**UI tabs:** "
            + " · ".join(discord.utils.escape_markdown(t) for t in tabs))
    stats: list[str] = []
    if result.model_actual:
        stats.append(f"model `{result.model_actual}`")
    if result.elapsed_seconds:
        stats.append(f"took {_fmt_elapsed(result.elapsed_seconds)}")
    if result.provider:
        stats.append(f"via {result.provider}")
    if result.known_api_cost_usd > 0 or result.unknown_api_cost_calls:
        stats.append(f"API reported ${result.known_api_cost_usd:.5f}"
                     + (" + unknown charges" if result.unknown_api_cost_calls else ""))
    if result.client_name:
        stats.append(f"client `{result.client_name}`")
    audit = result.feature_audit or {}
    if audit:
        stats.append(f"{audit.get('control_count', 0)} UI controls audited")
        stats.append(f"{audit.get('blocker_count', 0)} static blockers")
    if stats:
        lines.append(" · ".join(stats))
    if note:
        lines.append(note)
    if result.warnings:
        lines.append(f"{emo('ivory_warn')} " + "; ".join(result.warnings)[:300])
    main = _fit_v2_text(_sub_emojis("\n".join(lines)))

    checklist = ""
    if result.verification:
        # Earlier attempts may have crashed. Never display their errors with
        # green check marks on the final verified deliverable.
        entries = result.verification
        last_load = [i for i, line in enumerate(entries)
                     if line == "script loaded in live client"]
        if result.verified and last_load:
            entries = entries[last_load[-1]:]
        marks = [f"{emo('ivory_check') if not any(x in line.lower() for x in ('error', 'failed', 'not callable', 'unavailable')) else emo('ivory_warn')} {line[:150]}"
                 for line in entries[-8:]]
        checklist = _fit_v2_text(_sub_emojis("\n".join(marks)))

    container = discord.ui.Container(accent_colour=color)
    if thumb:
        section = discord.ui.Section(accessory=discord.ui.Thumbnail(thumb))
        section.add_item(discord.ui.TextDisplay(main))
        container.add_item(section)
    else:
        container.add_item(discord.ui.TextDisplay(main))
    if checklist:
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(checklist))
    container.add_item(discord.ui.Separator())
    container.add_item(discord.ui.TextDisplay(_fit_v2_text(_sub_emojis(
        f"{emo('ivory_party')} **{badge}** · delivered by ScriptBot"))))
    view = discord.ui.LayoutView()
    view.add_item(container)
    if attachment is not None:
        # Discord silently drops unreferenced attachments on Components-V2
        # messages, so the .lua must be referenced by a File component to be
        # uploaded and rendered inside the card.
        view.add_item(discord.ui.File(attachment))
    return view


_FAILURE_HINTS = {
    "generate": "Press **Generate** again — every retry feeds the errors back to the model. If it keeps failing, ask for fewer features at once.",
    "fix": "Try **Fix** again with a more specific problem description.",
    "update": "Try **Update** again, or ask for a smaller change so the model can keep the rest intact.",
    "reverify": "Make sure the game client is running and connected, then press **Re-verify**.",
    "re-verify": "Make sure the game client is running and connected, then press **Re-verify**.",
}


def _failure_explanation(kind: str, log: list[str]) -> tuple[str, str]:
    """Distinguish provider capacity errors from actual gameplay verification failures."""
    combined = " ".join(str(line) for line in log).lower()
    if ("providerratelimited" in combined or "rate limited" in combined or
            "rate-limited" in combined or "429" in combined and
            ("provider" in combined or "upstream" in combined)):
        return (
            "The AI provider is temporarily rate-limited; generation did not finish. No script was delivered.",
            "Wait for the provider cooldown before retrying. If you configured another permitted model, "
            "ScriptBot can try it automatically; otherwise check your provider status or change models "
            "in configuration. Reducing features does not remove an upstream 429.",
        )
    if ("no implemented gameplay utility" in combined or
            "settings/unload-only shell" in combined or
            "empty or nonfunctional utility" in combined):
        return (
            "The AI returned a settings-only Snowy UI without a working gameplay feature. "
            "ScriptBot rejected it before live verification; no script was delivered.",
            "Do not repeatedly press **Generate** for the same request. Use **Set game** to "
            "request one specific, observable feature. Check that the inventory and "
            "current-session action evidence are present; if no action is observed, "
            "investigate the game's controls or provide an authorized test contract. "
            "Switching models may improve code quality, but cannot supply missing evidence.",
        )
    return ("The live check did not pass, so no script was delivered.",
            _FAILURE_HINTS.get(kind, "Try again; if it keeps failing, check the bot logs."))


def failure_view(kind: str, log: list[str]) -> discord.ui.LayoutView:
    explanation, hint = _failure_explanation(kind, log)
    lines = [
        f"{emo('ivory_error')} {explanation}",
        "",
    ]
    body = "\n".join(str(line)[:200] for line in log[-16:])
    if len(body) > 1500:
        # keep the newest errors: drop from the front, never the tail
        body = "…" + body[-1500:]
    if body:
        lines.append(f"```\n{body}\n```")
    lines.append("")
    lines.append(f"{emo('ivory_q')} **Next step:** "
                 + hint)
    return v2_text(f"Failed - {kind}", "\n".join(lines)[:4000], RED)


async def post_script(target, result: Result, kind: str, version: int = 1) -> None:
    """Write the script to disk on the host, then attach that file."""
    import hashlib
    expected_hash = result.feature_audit.get('script_sha256') if result.feature_audit else None
    if expected_hash and expected_hash != hashlib.sha256(result.script.encode('utf-8')).hexdigest():
        raise ValueError('Lua bytes do not match the evidence report; refusing delivery')
    lines = result.script.count("\n") + 1
    store_obj = getattr(target, "store", None) or _ACTIVE_STORE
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
            LOG.warning("could not export script to disk")
    filename = (
        os.path.basename(path) if path else f"{result.game.place_id}_v{version}.lua"
    )
    attachment = (
        discord.File(path, filename=filename)
        if path
        else discord.File(_io_bytes(result.script), filename=filename)
    )
    thumb = None
    try:
        thumb = await _game_thumb(int(result.game.place_id))
    except (TypeError, ValueError):
        thumb = None
    # Guard the actual publish boundary, after thumbnail/network awaits.
    if result.selection_request_id and store_obj is not None:
        selected = store_obj.load_selected() or {}
        if (selected.get('requestId') != result.selection_request_id
                or selected.get('placeId') != result.game.place_id):
            attachment.close()
            raise SwitchSuperseded('Selection changed before delivery; saved candidate was not published')
    # Discord rejects `content` on Components-V2 messages, so the caption
    # lives inside the card instead.
    await target.send(
        view=result_view(
            result, kind, f"**File:** `{filename}` · {lines} lines", thumb=thumb,
            attachment=attachment),
        file=attachment,
    )
    if result.feature_audit:
        try:
            from feature_audit import audit_script, write_report
            from pathlib import Path
            import tempfile
            audit = audit_script(result.script)
            # Store one JSON audit sidecar with the exact Lua SHA; it is not
            # a second executable deliverable and contains no private tokens.
            if path:
                report_path = str(Path(path).with_suffix(".audit.json"))
            else:
                report_path = str(Path(target.bot.config.data_dir) / "feature_reports" / f"{filename}.audit.json") if getattr(target, "bot", None) else ""
            if report_path:
                await asyncio.to_thread(write_report, report_path, audit,
                    place_id=int(result.game.place_id), live_ui_passed=result.verified,
                    report_data=result.feature_audit)
            delivery_mode = result.feature_audit.get("request_fulfillment", {}).get("delivery_mode")
            fulfillment = result.feature_audit.get("request_fulfillment", {})
            if delivery_mode == "universal_toolkit":
                report_lines = [
                    ("**Delivery:** Requested feature NOT built (it failed the evidence gates); universal toolkit delivered instead."
                     if fulfillment.get("requested_feature_built") is False else
                     "**Delivery:** Universal toolkit; game-specific automation NOT written (no observed remote contract)."),
                    f"**Static:** {len(audit.features)} controls inspected; {len(audit.blockers)} blockers.",
                    "**Scope:** Engine-level client features (movement, ESP, aim assist, camera, utility). "
                    "Startup checked only; no feature has been tested in this game.",
                ]
                profile = fulfillment.get("game_profile") or {}
                if profile.get("learned"):
                    report_lines.append("**Learned from this game:** " + "; ".join(profile.get("summary", [])[:6])[:600])
                else:
                    report_lines.append("**Learned from this game:** nothing (could not dump the client); generic toolkit only.")
            elif delivery_mode == "read_only_fallback":
                report_lines = [
                    "**Delivery:** Read-only fallback; requested gameplay automation NOT implemented.",
                    "**Scope:** Game/player/status inspection only. No gameplay outcomes verified.",
                ]
            else:
                report_lines = [
                f"**Static:** {len(audit.features)} controls inspected; {len(audit.blockers)} blockers.",
                "**Live:** " + ("UI startup only; individual behaviors not tested." if result.verified
                                else "not tested."),
                "**Safety:** No game-changing buttons were pressed by the audit.",
                ]
            warnings = [f for f in audit.findings if f.severity == 'warning']
            if warnings:
                report_lines.append("**Warnings:** " + "; ".join(f.message for f in warnings[:3])[:350])
            await target.send(view=v2_text("Feature audit", "\n".join(report_lines)))
        except (OSError, discord.HTTPException, ValueError) as exc:
            LOG.warning("feature audit report could not be posted/saved: %s", exc)
    if result.reasoning:
        try:
            await target.send(
                view=v2_text("Model reasoning", result.reasoning[:1200])
            )
        except discord.HTTPException:
            LOG.warning("reasoning post failed")


async def _safe_edit(message, title: str, description: str) -> None:
    """Edit an in-channel progress message; never raises."""
    try:
        await message.edit(view=v2_text(title, description[:4000]))
    except discord.HTTPException as exc:
        LOG.warning("progress edit failed: %s", exc)


def _fmt_elapsed(seconds: float) -> str:
    """Compact human elapsed time: 42s / 3m 05s / 1h 04m."""
    total = int(max(0.0, seconds))
    if total < 60:
        return f"{total}s"
    minutes, secs = divmod(total, 60)
    if minutes < 60:
        return f"{minutes}m {secs:02d}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02d}m"


_ATTEMPT_RE = re.compile(r"attempt (\d+) of (\d+)")


def _tidy_stream(text: str) -> str:
    """Collapse a streaming code-tail update into one tidy line."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    phase = next((ln.lstrip("✨ ").strip() for ln in lines if not ln.startswith("```")), "writing code")
    phase = phase.rstrip("…").strip() or "writing code"
    tail = next(
        (ln.replace("`", "'") for ln in reversed(lines) if not ln.startswith("```")), "")
    if tail:
        return f"✨ {phase} · `{tail[:80]}`"
    return f"✨ {phase}"


def _progress_body(history: list[str], elapsed: float, attempt: str, keep: int = 6) -> str:
    """Render the live progress card body: status line + recent stages."""
    bits = [f"⏱ {_fmt_elapsed(elapsed)}"]
    if attempt:
        bits.append(f"attempt {attempt}")
    body = " · ".join(bits) + "\n" + "\n".join(history[-keep:])
    return body


def _progress_writer(message, title: str = "Working", keep: int = 6):
    """Stage writer that keeps recent stages visible instead of overwriting.

    The card shows a live elapsed clock and the current attempt counter.
    Streaming code-tail updates (✨ …) collapse into a single tidy line in a
    single history slot so a long generation never floods the stages.
    """
    import time as _time

    history: list[str] = []
    started = _time.monotonic()
    attempt = [""]

    async def write(text: str) -> None:
        stripped = text.strip()
        if not stripped:
            return
        found = _ATTEMPT_RE.search(stripped)
        if found:
            attempt[0] = f"{found.group(1)}/{found.group(2)}"
        streaming = stripped.startswith("✨")
        if streaming:
            tidied = _tidy_stream(stripped)
            if history and history[-1].startswith("✨"):
                history[-1] = tidied
            else:
                history.append(tidied)
        elif not history or history[-1] != stripped:
            history.append(stripped)
        body = _progress_body(history, _time.monotonic() - started, attempt[0], keep)
        await _safe_edit(message, title, body)

    return write


_run_started: dict[str, float] = {}


def _track_run(bot: ScriptBot, key: str, message=None) -> None:
    """Register the current task as the stoppable run for key.

    Never clobbers a live foreign entry: if another task still owns this key,
    its run stays stoppable (the caller will get BusyRun from the pipeline).
    """
    import time

    now = time.monotonic()
    if len(_run_started) > 500:
        _run_started.clear()
    try:
        current = asyncio.current_task()
    except RuntimeError:
        current = None
    if current is None:
        return
    entry = bot._runs.get(key)
    if entry is not None and not entry[0].done() and entry[0] is not current:
        return  # another live run owns this key
    bot._runs[key] = (current, message)
    _run_started[key] = now


def _untrack_run(bot: ScriptBot, key: str | None) -> None:
    """Remove this task's registration for key; never removes another task's run."""
    if not key:
        return
    try:
        current = asyncio.current_task()
    except RuntimeError:
        current = None
    entry = bot._runs.get(key)
    if entry is not None and current is not None and entry[0] is not current:
        return
    bot._runs.pop(key, None)
    _run_started.pop(key, None)


async def _stop_run(bot: ScriptBot, key: str) -> bool:
    """Cancel a tracked run and mark its message stopped. Returns True if one ran."""
    entry = bot._runs.get(key)
    if entry is None:
        return False
    task, message = entry
    if task.done():
        bot._runs.pop(key, None)
        _run_started.pop(key, None)
        return False
    task.cancel()
    # Retain ownership until cleanup actually completes. wait() does not hang
    # forever when a dependency suppresses CancelledError.
    done, _ = await asyncio.wait({task}, timeout=5.0)
    stopped = task in done
    if message is not None:
        try:
            await message.edit(
                view=v2_text("Stopped" if stopped else "Stop requested",
                    "Stopped by operator." if stopped else
                    "Cancellation is still pending. This run remains locked until cleanup finishes.")
            )
        except discord.HTTPException:
            pass
    if stopped and bot._runs.get(key) is entry:
        bot._runs.pop(key, None)
        _run_started.pop(key, None)
    return True


def _io_bytes(text: str):
    import io

    return io.BytesIO(text.encode("utf-8"))


class GameModal(discord.ui.Modal, title="Pick a game"):
    def __init__(self, bot: ScriptBot) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.game_input = discord.ui.TextInput(
            label="Game link, place id, or name",
            placeholder="https://www.roblox.com/games/… or Break and Steal an Egg",
            required=True,
            max_length=300,
        )
        self.feature_input = discord.ui.TextInput(
            label="What should it do? (optional)",
            placeholder="auto farm eggs, auto buy, speed hub…",
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=1000,
        )
        self.add_item(self.game_input)
        self.add_item(self.feature_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        pending = self.bot.pending.setdefault(interaction.user.id, {})
        text = str(self.game_input.value).strip()
        pending["game"] = text
        pending["feature"] = str(self.feature_input.value or "").strip()

        # Modal interactions die after 3 seconds, so acknowledge immediately and
        # do the Roblox lookup afterwards. Numeric place IDs skip the network
        # entirely (the API is often blocked from the VPS).
        try:
            await interaction.response.send_message(
                view=v2_text("Setting game", f"Resolving `{text}`…")
            )
        except discord.HTTPException:
            LOG.warning("set-game: interaction already expired")
            return

        target = None
        try:
            import roblox

            place_id = roblox.parse_place_id(text)
            if place_id is not None:
                ref = roblox.GameRef(place_id=place_id, name=f"place {place_id}")
                try:
                    async with roblox.make_session(10) as http:
                        ref = await roblox.enrich(http, ref)
                except Exception:
                    pass
                target = ref
            else:
                async with roblox.make_session(20) as http:
                    target = await roblox.resolve(http, text)
        except Exception as exc:
            LOG.warning("set-game could not resolve %r: %s", text, exc)

        if target is not None:
            try:
                self.bot.store.select_game({
                    "place_id": target.place_id,
                    "universe_id": target.universe_id,
                    "game": target.name or target.label(),
                    "channel_id": getattr(interaction.channel, "id", 0),
                })
                await _cancel_old_game_runs(self.bot, target.place_id)
            except Exception:
                LOG.exception("set-game could not publish the phone target")

        # Update the menu message directly (bot-authored message, no interaction
        # token involved) and confirm privately.
        message = interaction.message
        if message is not None:
            try:
                await message.edit(view=MenuView(self.bot, pending))
            except discord.HTTPException:
                LOG.warning("set-game: could not update the menu message")
        note = (
            f"Game set to `{target.place_id}`. Press **Generate** to build it."
            if target is not None
            else "Saved, but the game could not be resolved. Use the numeric place ID."
        )
        try:
            await interaction.edit_original_response(
                view=v2_text("Game set" if target is not None else "Game not resolved", note)
            )
        except discord.HTTPException:
            LOG.warning("set-game: could not update the status message")


class FeaturePickerView(discord.ui.LayoutView):
    """One-shot multi-selection of observed, *unverified* game features.

    Never treats discovered names as evidence of working remote calls. The
    original Generate handler performs all existing generation/verification.
    """
    def __init__(self, bot: ScriptBot, owner_id: int, place_id: int,
                 request_id: str, choices: list) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.owner_id = owner_id
        self.place_id = place_id
        self.request_id = request_id
        self.choices = choices[:25]
        self.selected_indices: list[int] = []
        from feature_picker import choice_label, choice_description
        options = [discord.SelectOption(
            label=choice_label(c, self.choices), value=str(idx),
            description=choice_description(c)
        ) for idx, c in enumerate(self.choices)]
        select = discord.ui.Select(
            placeholder="Select feature ideas or game objects (up to 5)", options=options,
            min_values=1, max_values=min(len(options), 5),
            custom_id="scriptbot:feature-picker:select")
        select.callback = self._select
        self.selector = select
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(discord.ui.TextDisplay(
            "## Possible features and game objects\nSelect up to five to investigate. "
            "Potential ideas are inferred from game clues, and raw objects show their parent paths. "
            "**Nothing listed is behaviorally verified.**"))
        select_row = discord.ui.ActionRow()
        select_row.add_item(select)
        box.add_item(select_row)
        confirm = discord.ui.Button(label="Generate selected", style=discord.ButtonStyle.success,
                                    custom_id="scriptbot:feature-picker:confirm")
        confirm.callback = self._confirm
        actions = discord.ui.ActionRow()
        actions.add_item(confirm)
        cancel = discord.ui.Button(label="Cancel", style=discord.ButtonStyle.secondary,
                                   custom_id="scriptbot:feature-picker:cancel")
        cancel.callback = self._cancel
        actions.add_item(cancel)
        box.add_item(actions)
        self.add_item(box)

    async def _authorized(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This selection belongs to another user.", ephemeral=True)
            return False
        selected = self.bot.store.load_selected() or {}
        same_request = str(selected.get('requestId') or '') == self.request_id
        selected_place = int(selected.get('placeId') or 0)
        place_ok = selected_place == self.place_id
        if not place_ok and selected_place > 0 and self.place_id > 0:
            # A queue can move the client from the selected lobby place into the
            # same game's gameplay place before this picker is confirmed. Only a
            # relation proven from a live client may bridge that difference.
            try:
                place_ok = self.bot.store.same_place_family(selected_place, self.place_id)
            except Exception:
                place_ok = False
        if not (same_request and place_ok):
            await interaction.response.send_message(
                "The selected game changed. Open the menu and scan again.", ephemeral=True)
            return False
        return True

    async def _select(self, interaction: discord.Interaction) -> None:
        if not await self._authorized(interaction):
            return
        raw = self.selector.values
        self.selected_indices = sorted({int(v) for v in raw if v.isdigit() and int(v) < len(self.choices)})
        await interaction.response.send_message(
            f"Selected {len(self.selected_indices)} candidate(s). Press **Generate selected** to continue. "
            "These are not verified gameplay features.", ephemeral=True)

    async def _confirm(self, interaction: discord.Interaction) -> None:
        if not await self._authorized(interaction):
            return
        if not self.selected_indices:
            await interaction.response.send_message("Choose at least one item first.", ephemeral=True)
            return
        from feature_picker import request_for_selection
        feature = request_for_selection([self.choices[i] for i in self.selected_indices])
        self.selector.disabled = True
        self.stop()
        # Same existing generation pipeline, with its paid-call gates and checks.
        await MenuView(self.bot, {})._on_generate(interaction, selected_feature=feature)

    async def _cancel(self, interaction: discord.Interaction) -> None:
        if not await self._authorized(interaction):
            return
        self.stop()
        await interaction.response.edit_message(view=v2_text(
            "Canceled", "No feature was generated or billed."))


class MenuView(discord.ui.LayoutView):
    """Components-V2 menu: text + buttons + model select in one container."""

    def __init__(self, bot: ScriptBot, pending: dict) -> None:
        super().__init__(timeout=600)
        self.bot = bot
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(
            discord.ui.TextDisplay(f"## Script menu\n{menu_markdown(pending)}")
        )
        row = discord.ui.ActionRow()
        set_btn = discord.ui.Button(
            label="Set game",
            style=discord.ButtonStyle.primary,
            custom_id="scriptbot:setgame",
        )
        set_btn.callback = self._on_set_game
        gen_btn = discord.ui.Button(
            label="Generate",
            style=discord.ButtonStyle.success,
            custom_id="scriptbot:generate",
        )
        gen_btn.callback = self._on_generate
        row.add_item(set_btn)
        row.add_item(gen_btn)
        box.add_item(row)
        self.add_item(box)

    async def _on_set_game(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(GameModal(self.bot))

    async def _on_generate(self, interaction: discord.Interaction, *, selected_feature: str | None = None) -> None:
        bot = self.bot
        pending = bot.pending.get(interaction.user.id, {})
        query = (pending.get("game") or "").strip()
        if not query:
            await interaction.response.send_message(
                view=v2_text("Game not set", "Set a game first with **Set game**."),
                ephemeral=False,
            )
            return
        feature = selected_feature if selected_feature is not None else (pending.get("feature") or "").strip()
        model_filter = (pending.get("model_filter") or "").strip()
        await interaction.response.defer(ephemeral=False, thinking=True)
        follow = interaction.followup
        try:
            import roblox

            async with roblox.make_session() as http:
                ref = await roblox.resolve(http, query)
        except Exception as exc:
            await follow.send(
                view=v2_text(
                    "Could not resolve that game",
                    f"```{exc}```"[:1500]
                    + "\nTip: paste the Roblox game link or place ID instead of the name.",
                    RED,
                ),
                ephemeral=False,
            )
            return
        guild = interaction.guild
        if guild is None:
            await follow.send(
                view=v2_text("Server only", "Channel creation needs a server. Run /menu in a server.", RED),
                ephemeral=False,
            )
            return
        # An empty request is a discovery request, not permission to silently
        # generate a read-only fallback. Ask the user to choose multiple items.
        if not feature and getattr(bot.config, "auto_learn", False):
            # Auto-learn: the empty request goes straight into generation, where the pipeline learns the
            # game itself (client scripts, UI, observed traffic) and builds features from what it found.
            pass
        elif not feature:
            selection = bot.store.select_game({
                "place_id": ref.place_id, "universe_id": ref.universe_id,
                "game": ref.name or ref.label(), "channel_id": interaction.channel.id,
            })
            scan_msg = await follow.send(view=v2_text(
                "Finding possible features", "Checking UGPhone and scanning client-visible game objects. "
                "No OpenRouter requests are being made."))
            try:
                await _publish_and_wait_for_game(bot, {
                    "place_id": ref.place_id, "universe_id": ref.universe_id,
                    "game": ref.name or ref.label(), "channel_id": interaction.channel.id,
                }, already_published=selection)
                candidates, summary = await bot.pipeline.discover_feature_choices(ref)
            except (SwitchTimeout, SwitchSuperseded, asyncio.TimeoutError) as exc:
                await _safe_edit(scan_msg, "Game not ready", str(exc))
                return
            except Exception:
                LOG.exception("feature picker discovery failed")
                await _safe_edit(scan_msg, "Discovery unavailable", "Retry after the executor reconnects.")
                return
            if not candidates:
                await _safe_edit(scan_msg, "No selectable features found",
                                 summary + "\nUse **Set game** to enter a specific feature request. "
                                 "No gameplay functionality has been guessed or generated.")
                return
            picker = FeaturePickerView(bot, interaction.user.id, ref.place_id,
                                       str(selection['requestId']), candidates)
            await scan_msg.edit(view=picker)
            return
        slug = store.channel_slug(ref.name, ref.place_id)
        channel = next(
            (candidate for candidate in guild.text_channels
             if (existing := bot.store.load_session(candidate.id))
             and existing.get("guild_id") == guild.id
             and existing.get("place_id") == ref.place_id),
            None,
        )
        try:
            if channel is None:
                channel = await guild.create_text_channel(
                    slug,
                    topic=f"{ref.label()} | place {ref.place_id} | Snowy scripts"[:1024],
                )
        except discord.Forbidden:
            await follow.send(
                view=v2_text(
                    "Missing permission",
                    "I need **Manage Channels** to create the game channel.",
                    RED,
                ),
                ephemeral=False,
            )
            return
        except discord.HTTPException:
            LOG.exception("could not create game channel for %s", ref.place_id)
            await follow.send(
                view=v2_text("Channel failed", "I could not create the game channel. Try again shortly.", RED),
                ephemeral=False,
            )
            return
        session = bot.store.load_session(channel.id)
        if session is None or session.get("place_id") != ref.place_id:
            session = store.new_session(
                guild.id,
                channel.id,
                ref.name or ref.label(),
                ref.place_id,
                ref.universe_id,
                model_filter,
            )
            session["channel_name"] = channel.name
            bot.store.save_session(session)
        else:
            session["model_filter"] = model_filter
            bot.store.save_session(session)
        try:
            menu_message = await channel.send(
                view=ChannelMenuView(
                    bot,
                    f"{ref.name or 'Game menu'}",
                    f"Place `{ref.place_id}`\n"
                    "Choose an action.",
                ),
            )
        except discord.HTTPException:
            LOG.exception("could not post game menu to channel %s", channel.id)
            await follow.send(
                view=v2_text("Channel failed", "I could not post in the game channel. Check my Send Messages permission.", RED),
                ephemeral=False,
            )
            return
        session["menu_message_id"] = menu_message.id
        bot.store.save_session(session)
        # Only an explicit game pick changes the phone's desired destination.
        # A background session update must not redirect JoinKeeper.
        try:
            selected_game = bot.store.select_game(session)
        except (OSError, ValueError):
            LOG.exception("could not publish selected game to panel")
            await follow.send(view=v2_text("Switch failed", "Could not save game selection", RED),
                              ephemeral=False)
            return
        # Arm auto-build for this game so it starts by itself the moment the
        # phone actually joins it, without another Generate press.
        session["auto_built"] = True  # Explicit menu selection owns this generation.
        session["auto_failures"] = 0
        session.pop("next_auto_attempt_at", None)
        bot.store.save_session(session)
        try:
            prog = await channel.send(view=v2_text("Working", "Warming up…"))
        except discord.HTTPException:
            LOG.exception("could not post progress to channel %s", channel.id)
            await follow.send(
                view=v2_text("Channel failed", "I could not post progress in the game channel. Check my Send Messages permission.", RED),
                ephemeral=False,
            )
            return

        _track_run(bot, f"gen:{ref.place_id}", prog)

        _stage = _progress_writer(prog)

        try:
            await _publish_and_wait_for_game(bot, session, _stage,
                                             already_published=selected_game)
            result = await bot.pipeline.generate(
                str(ref.place_id), feature, model=model_filter, verify=True,
                max_attempts=bot.config.generate_attempts, on_stage=_stage,
            )
        except BusyRun:
            await _safe_edit(prog, "Already running", "Another run for this game is in progress.")
            await follow.send(
                view=v2_text("Already running", "A run for this game is already in progress."),
                ephemeral=False,
            )
            return
        except PublicScriptAvailable as exc:
            await _safe_edit(prog, "Already available", "A public script already covers this request.")
            await _post_public_matches(channel, exc)
            return
        except (SwitchTimeout, SwitchSuperseded) as exc:
            if prog is not None:
                await _safe_edit(prog, "Game switch not ready", str(exc))
            try:
                await interaction.followup.send(
                    view=v2_text("Waiting for UGPhone failed", str(exc), RED),
                    ephemeral=False)
            except discord.HTTPException:
                LOG.warning("could not report switch timeout to interaction")
            return
        except asyncio.CancelledError:
            await _safe_edit(prog, " Stopped", "Stopped by operator. Safe to start again.")
            return
        except VerificationFailed as exc:
            await _safe_edit(prog, "Verification failed", "The script did not pass the live check.")
            try:
                await channel.send(view=failure_view("generate", exc.log))
            except discord.HTTPException:
                pass
            return
        except Exception:
            LOG.exception("generation failed")
            await _safe_edit(prog, "Failed", "Generation failed. Check the bot logs for details.")
            return
        finally:
            _untrack_run(bot, f"gen:{ref.place_id}")
        session = bot.store.append_turn(
            channel.id,
            "generate",
            feature or query,
            result.script,
            result.verified,
            result.attempts,
            result.provider,
            result.model_actual,
            result.verification,
        )
        bot.store.log_history(
            {
                "guild": guild.id,
                "channel": channel.id,
                "game": result.game.name,
                "place": result.game.place_id,
                "kind": "generate",
                "model": result.model_actual,
                "provider": result.provider,
                "verified": result.verified,
                "attempts": result.attempts,
            }
        )
        try:
            await post_script(channel, result, "generate", session["current_version"])
        except discord.HTTPException:
            LOG.exception("could not deliver generated script to channel %s", channel.id)
            await _safe_edit(prog, "Delivery failed", "I saved the script, but could not post the file. Check my channel permissions.")
            return
        await _safe_edit(
            prog, " Done ",
            f"{emo('ivory_check')} Script v{session['current_version']} delivered below.")


class DetailModal(discord.ui.Modal):
    def __init__(self, bot: ScriptBot, kind: str, title: str, placeholder: str) -> None:
        super().__init__(title=title, timeout=300)
        self.bot = bot
        self.kind = kind
        self.details = discord.ui.TextInput(
            label="Details",
            placeholder=placeholder,
            style=discord.TextStyle.paragraph,
            required=kind != "rewrite",
            max_length=2000,
        )
        self.add_item(self.details)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        bot = self.bot
        channel = interaction.channel
        if channel is None:
            await interaction.response.send_message(
                view=v2_text("Wrong channel", "Run this inside a game channel.", RED),
                ephemeral=False,
            )
            return
        session = bot.store.load_session(channel.id)
        if session is None:
            await interaction.response.send_message(
                view=v2_text("No session here", "Use /menu to start one.", RED),
                ephemeral=False,
            )
            return
        # A fresh game channel has no saved .lua yet. Don't post a perpetual
        # "Working" card when Fix/Update/Rewrite has nothing to revise.
        current = bot.store.get_script(channel.id)
        if not current and self.kind != "rewrite":
            await interaction.response.send_message(
                view=v2_text("Nothing to modify",
                             "This channel has no delivered Lua yet. Generate a script first.", RED),
                ephemeral=False)
            return
        await interaction.response.defer(thinking=True)
        try:
            prog = await channel.send(view=v2_text(
                "Checking game connection",
                f"{self.kind.title()} requested for place `{session.get('place_id')}`. "
                "Checking UGPhone before using AI credits…"))
        except (discord.HTTPException, AttributeError):
            LOG.warning("progress post failed in channel %s", getattr(channel, "id", "?"))
            prog = None

        _stage = _progress_writer(prog) if prog is not None else None

        import roblox

        ref = roblox.GameRef(
            place_id=int(session.get("place_id") or 0),
            universe_id=session.get("universe_id"),
            name=str(session.get("game") or ""),
        )

        _track_run(bot, f"rev:{ref.place_id}", prog)
        model_filter = str(session.get("model_filter") or "")
        details = str(self.details.value or "").strip()
        if self.kind == "fix" and current:
            # Human test results never override the generation request. They
            # are bounded, explicitly untrusted diagnostics for the repair AI.
            try:
                from feature_audit import audit_script
                from feature_receipts import read_receipts, failed_receipts_for_repair
                current_audit = audit_script(current)
                reports = read_receipts(bot.config.data_dir, channel.id,
                                        ref.place_id, current_audit)
                failures = failed_receipts_for_repair(current_audit, reports)
                if failures:
                    details += "\n\n" + failures[:2100]
                # Read-only OFF/ON trials are a *separate*, weaker signal than
                # an explicit user report. Include only repeatable discrepancies
                # for the exact saved Lua version, never unvalidated successes.
                from feature_diagnostics import trial_repair_feedback
                comparison_feedback = trial_repair_feedback(
                    current_audit, bot.config.data_dir, channel.id, ref.place_id)
                if comparison_feedback:
                    details += "\n\n" + comparison_feedback[:1900]
            except (OSError, ValueError, KeyError) as exc:
                LOG.warning("could not load feature repair observations: %s", exc)
        try:
            await _publish_and_wait_for_game(bot, session, _stage)
            if self.kind == "fix":
                result = await bot.pipeline.fix(ref, current, details, model=model_filter, max_attempts=bot.config.revise_attempts, on_stage=_stage)
            elif self.kind == "update":
                result = await bot.pipeline.update(ref, current, details, model=model_filter, max_attempts=bot.config.revise_attempts, on_stage=_stage)
            else:
                original = next(
                    (str(turn.get("request") or "") for turn in session.get("turns", [])
                     if turn.get("kind") == "generate"),
                    "",
                )
                fresh = details or original or "a useful script for this game"
                result = await bot.pipeline.generate(
                    str(ref.place_id), fresh, model=model_filter, verify=True,
                    max_attempts=bot.config.generate_attempts, on_stage=_stage,
                )
        except (SwitchTimeout, SwitchSuperseded) as exc:
            if prog is not None:
                await _safe_edit(prog, "Game switch not ready", str(exc))
            try:
                await interaction.followup.send(
                    view=v2_text("Waiting for UGPhone failed", str(exc), RED),
                    ephemeral=False)
            except discord.HTTPException:
                LOG.warning("could not report switch timeout to interaction")
            return
        except asyncio.CancelledError:
            if prog is not None:
                await _safe_edit(prog, " Stopped", "Stopped by operator. Safe to start again.")
            return
        except BusyRun:
            if prog is not None:
                await _safe_edit(prog, "Already running", "Another run for this game is in progress.")
            await interaction.followup.send(
                view=v2_text("Already running", "A run for this game is already in progress."),
                ephemeral=False,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "Verification failed", "The script did not pass the live check.")
            await interaction.followup.send(view=failure_view(self.kind, exc.log))
            return
        except Exception:
            LOG.exception("%s failed", self.kind)
            if prog is not None:
                await _safe_edit(prog, "Failed", "The request failed. Check the bot logs for details.")
            await interaction.followup.send(
                view=v2_text("Failed", "The request failed. Check the bot logs for details.", RED)
            )
            return
        finally:
            _untrack_run(bot, f"rev:{ref.place_id}")
        session = bot.store.append_turn(
            channel.id,
            self.kind,
            details,
            result.script,
            result.verified,
            result.attempts,
            result.provider,
            result.model_actual,
            result.verification,
        )
        bot.store.log_history(
            {
                "guild": getattr(channel, "guild", None) and channel.guild.id,
                "channel": channel.id,
                "game": result.game.name,
                "place": result.game.place_id,
                "kind": self.kind,
                "model": result.model_actual,
                "provider": result.provider,
                "verified": result.verified,
                "attempts": result.attempts,
            }
        )
        try:
            await post_script(interaction.followup, result, self.kind, session["current_version"])
        except discord.HTTPException:
            LOG.exception("could not deliver %s script in channel %s", self.kind, channel.id)
            await interaction.followup.send(view=v2_text(
                "Delivery failed", "The version was saved, but I could not attach the file here.", RED
            ))
            return
        if prog is not None:
            await _safe_edit(prog, " Done ", f"{self.kind} v{session['current_version']} posted.")


class ChannelMenuView(discord.ui.LayoutView):
    """Components-V2 persistent channel menu: one row of action buttons."""

    async def on_error(self, interaction: discord.Interaction, error: Exception, item) -> None:
        LOG.error("game menu action failed for item %s: %s", getattr(item, 'custom_id', '?'),
                  error, exc_info=(type(error), error, error.__traceback__))
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    view=v2_text("Action failed", "The button failed; check the bot logs.", RED),
                    ephemeral=False)
            else:
                await interaction.followup.send(
                    view=v2_text("Action failed", "The button failed; check the bot logs.", RED),
                    ephemeral=False)
        except discord.HTTPException:
            pass

    def __init__(
        self,
        bot: ScriptBot,
        title: str = "Game menu",
        description: str = "Choose an action.",
    ) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        row = discord.ui.ActionRow()
        for label, style, custom_id, handler in (
            ("Fix", discord.ButtonStyle.primary, "scriptbot:fix", self.fix),
            ("Update", discord.ButtonStyle.secondary, "scriptbot:update", self.update),
            ("Rewrite", discord.ButtonStyle.secondary, "scriptbot:rewrite", self.rewrite),
            ("Re-verify", discord.ButtonStyle.success, "scriptbot:reverify", self.reverify),
            ("Info", discord.ButtonStyle.secondary, "scriptbot:info", self.info),
        ):
            button = discord.ui.Button(label=label, style=style, custom_id=custom_id)
            button.callback = handler
            row.add_item(button)
        stop_row = discord.ui.ActionRow()
        stop_button = discord.ui.Button(
            label="Stop",
            style=discord.ButtonStyle.danger,
            custom_id="scriptbot:stop",
        )
        stop_button.callback = self.stop
        stop_row.add_item(stop_button)
        phone_button = discord.ui.Button(
            label="Phone status",
            style=discord.ButtonStyle.secondary,
            custom_id="scriptbot:phone-status",
        )
        phone_button.callback = self.phone_status
        stop_row.add_item(phone_button)
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(
            discord.ui.TextDisplay(f"## {title}\n{description}\n-# {FOOTER}")
        )
        box.add_item(row)
        box.add_item(stop_row)
        self.add_item(box)

    async def phone_status(self, interaction: discord.Interaction) -> None:
        """Read-only status; safe even while another game is being requested."""
        selected = self.bot.store.load_selected()
        presence = self.bot.store.load_game_presence()
        status, connected = describe_phone(selected, presence)
        await interaction.response.send_message(
            view=v2_text("UGPhone connected" if connected else "UGPhone not ready", status,
                         GREEN if connected else PINK),
            ephemeral=False,
        )

    async def stop(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel
        session = self.bot.store.load_session(channel.id) if channel else None
        if session is None:
            await interaction.response.send_message(
                view=v2_text("No session here", "Use /menu to start one.", RED),
                ephemeral=False,
            )
            return
        place_id = int(session.get("place_id") or 0)
        await interaction.response.defer(thinking=True)
        stopped = False
        for key in (f"gen:{place_id}", f"rev:{place_id}"):
            if await _stop_run(self.bot, key):
                stopped = True
        pending = any(key in self.bot.pipeline._run_locks for key in
                      (f"gen:{place_id}", f"rev:{place_id}"))
        if stopped:
            await interaction.followup.send(
                view=v2_text("Stop requested" if pending else "Stopped",
                             "Cleanup is still pending; the run remains locked." if pending else
                             "Cancelled the running job."),
                ephemeral=False,
            )
        else:
            await interaction.followup.send(
                view=v2_text("Nothing running", "No active job here."),
                ephemeral=False,
            )

    async def fix(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DetailModal(
                self.bot,
                "fix",
                "Describe the problem",
                "What's broken? Paste the error or describe it…",
            )
        )

    async def update(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DetailModal(
                self.bot,
                "update",
                "Describe the update",
                "What should change or be added?…",
            )
        )

    async def rewrite(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            DetailModal(
                self.bot,
                "rewrite",
                "Rewrite the script",
                "New direction? Leave blank to rebuild as-is…",
            )
        )

    async def reverify(self, interaction: discord.Interaction) -> None:
        bot = self.bot
        channel = interaction.channel
        if channel is None:
            return
        session = bot.store.load_session(channel.id)
        if session is None:
            await interaction.response.send_message(
                view=v2_text("No session here", "Use /menu to start one.", RED),
                ephemeral=False,
            )
            return
        current = bot.store.get_script(channel.id)
        if not current:
            await interaction.response.send_message(
                view=v2_text("Nothing to verify", "Generate a script first.", RED),
                ephemeral=False)
            return
        await interaction.response.defer(thinking=True)
        try:
            prog = await channel.send(view=v2_text(
                "Checking game connection",
                f"Re-verify requested for place `{session.get('place_id')}`. "
                "Checking UGPhone before executing the saved script…"))
        except (discord.HTTPException, AttributeError):
            LOG.warning("progress post failed in channel %s", getattr(channel, "id", "?"))
            prog = None

        async def _stage(text: str) -> None:
            if prog is not None:
                await _safe_edit(prog, "Working", text)

        import roblox

        ref = roblox.GameRef(
            place_id=int(session.get("place_id") or 0),
            universe_id=session.get("universe_id"),
            name=str(session.get("game") or ""),
        )

        _track_run(bot, f"rev:{ref.place_id}", prog)
        try:
            await _publish_and_wait_for_game(bot, session, _stage)
            result = await bot.pipeline.reverify(ref, current, on_stage=_stage)
        except (SwitchTimeout, SwitchSuperseded) as exc:
            if prog is not None:
                await _safe_edit(prog, "Game switch not ready", str(exc))
            try:
                await interaction.followup.send(
                    view=v2_text("Waiting for UGPhone failed", str(exc), RED),
                    ephemeral=False)
            except discord.HTTPException:
                LOG.warning("could not report switch timeout to interaction")
            return
        except asyncio.CancelledError:
            if prog is not None:
                await _safe_edit(prog, " Stopped", "Stopped by operator. Safe to start again.")
            return
        except BusyRun:
            if prog is not None:
                await _safe_edit(prog, "Already running", "Another run for this game is in progress.")
            await interaction.followup.send(
                view=v2_text("Already running", "A run for this game is already in progress."),
                ephemeral=False,
            )
            return
        except VerificationFailed as exc:
            if prog is not None:
                await _safe_edit(prog, "Verification failed", "The script did not pass the live check.")
            await interaction.followup.send(view=failure_view("re-verify", exc.log))
            return
        except Exception:
            LOG.exception("re-verification failed")
            if prog is not None:
                await _safe_edit(prog, "Failed", "The check failed. Check the bot logs for details.")
            await interaction.followup.send(
                view=v2_text("Failed", "The check failed. Check the bot logs for details.", RED)
            )
            return
        finally:
            _untrack_run(bot, f"rev:{ref.place_id}")
        try:
            await post_script(interaction.followup, result, "re-verify", int(session.get("current_version") or 1))
        except discord.HTTPException:
            LOG.exception("could not deliver re-verified script in channel %s", channel.id)
            await interaction.followup.send(view=v2_text(
                "Delivery failed", "I could not attach the script file here.", RED
            ))
            return
        if prog is not None:
            await _safe_edit(prog, " Done ", "Re-verified and posted below ")

    async def info(self, interaction: discord.Interaction) -> None:
        channel = interaction.channel
        session = self.bot.store.load_session(channel.id) if channel else None
        if not session:
            await interaction.response.send_message(
                view=v2_text("No session here", "Use /menu to start one.", RED),
                ephemeral=False,
            )
            return
        turns = session.get("turns", [])
        selected = self.bot.store.load_selected()
        presence = self.bot.store.load_game_presence()
        phone_text, _ = describe_phone(selected, presence)
        lines = [
            f" **Game:** {session.get('game')} (`{session.get('place_id')}`)",
            f" **Model:** {session.get('model_actual') or session.get('model_filter') or 'default'}",
            f" **Versions:** {session.get('current_version', 0)}",
        ]
        for turn in turns[-8:]:
            mark = "✅" if turn.get("verified") else "⚠️"
            lines.append(
                f"{mark} v{turn.get('n')} · {turn.get('kind')} · "
                f"{str(turn.get('request') or '')[:80]}"
            )
        lines.append("\n**UGPhone**\n" + phone_text)
        await interaction.response.send_message(
            view=v2_text(" Session memory ", "\n".join(lines)[:4000]), ephemeral=False
        )


_DASH_INTERVAL = 30
_DASH_TASKS: dict[int, asyncio.Task] = {}


def dash_texts(
    client_line: str, stats: list[str], live: bool
) -> tuple[str, str, int]:
    """(header, body, colour) for the dashboard card."""
    match = re.search(r"\|\s*([^|@]+?)\s*@\s*([^(]+)", client_line or "")
    if match:
        who = discord.utils.escape_markdown(match.group(1).strip())
        gname = discord.utils.escape_markdown(match.group(2).strip())
        match_txt = f"\U0001f7e2 **{who}** — in game ({gname})"
    else:
        match_txt = "\u26aa No client connected to this game"
    stats_txt = "\n".join(stats[:12]) if stats else "_waiting for a client\u2026_"
    header = (
        "## Dashboard\n"
        "Click **Start** to go live — the card then refreshes with real "
        "leaderstats every 30s.\n"
        "-# You need the script executed on the selected account"
    )
    body = f"**Match Info**\n{match_txt}\n\n**Stats**\n{stats_txt}"
    return header, body, GREEN if live else PINK


class DashboardView(discord.ui.LayoutView):
    """Dashboard card with Start/Stop/Delete; one instance per message."""

    def __init__(
        self,
        bot: "ScriptBot",
        session: dict,
        user_name: str,
        client_line: str = "",
        stats: list[str] | None = None,
        thumb: str | None = None,
        live: bool = False,
    ):
        super().__init__(timeout=None)
        self.bot = bot
        self.session = session
        self.user_name = user_name
        self.thumb = thumb
        self._client_line = client_line
        self._stats = stats or []
        header, body, color = dash_texts(client_line, self._stats, live)
        box = discord.ui.Container(accent_colour=color)
        box.add_item(discord.ui.TextDisplay(
            _fit_v2_text(_sub_emojis(header))))
        text_item = discord.ui.TextDisplay(_fit_v2_text(_sub_emojis(body)))
        if thumb:
            try:
                section = discord.ui.Section(
                    accessory=discord.ui.Thumbnail(media=thumb))
                section.add_item(text_item)
                box.add_item(section)
            except (TypeError, ValueError):
                box.add_item(text_item)
        else:
            box.add_item(text_item)
        stamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        box.add_item(discord.ui.TextDisplay(
            f"-# Sent by @{user_name} \u2022 {stamp}"))
        row = discord.ui.ActionRow()
        for label, style, custom_id, handler in (
            ("START", discord.ButtonStyle.success,
             "scriptbot:dash_start", self.start),
            ("STOP", discord.ButtonStyle.primary,
             "scriptbot:dash_stop", self.stop),
            ("DELETE", discord.ButtonStyle.danger,
             "scriptbot:dash_delete", self.delete),
        ):
            button = discord.ui.Button(
                label=label, style=style, custom_id=custom_id)
            button.callback = handler
            row.add_item(button)
        box.add_item(row)
        self.add_item(box)

    def refresh(
        self, client_line: str, stats: list[str], live: bool
    ) -> "DashboardView":
        """Fresh view instance for a message edit (rebinds the buttons)."""
        return DashboardView(
            self.bot, self.session, self.user_name,
            client_line, stats, self.thumb, live,
        )

    def _cancel_task(self, message) -> bool:
        task = _DASH_TASKS.get(message.id) if message else None
        if task and not task.done():
            task.cancel()
            _DASH_TASKS.pop(message.id, None)
            return True
        return False

    async def start(self, interaction: discord.Interaction) -> None:
        message = interaction.message
        if message and message.id in _DASH_TASKS and not _DASH_TASKS[message.id].done():
            await interaction.response.send_message(
                view=v2_text("Already live",
                             "This dashboard is already updating.", GREEN),
                ephemeral=False,
            )
            return
        await interaction.response.defer()
        place = int(self.session.get("place_id") or 0)
        try:
            client_line, stats = await self.bot.pipeline.dash_snapshot(place)
        except Exception:
            client_line, stats = "", []
        if message is None:
            return
        try:
            await message.edit(
                view=self.refresh(client_line, stats, live=True))
        except discord.HTTPException:
            return
        task = self.bot.loop.create_task(
            _dash_loop(self.bot, message, self, client_line, stats))
        _DASH_TASKS[message.id] = task

    async def stop(self, interaction: discord.Interaction) -> None:
        message = interaction.message
        was_live = self._cancel_task(message)
        await interaction.response.defer()
        if message is not None:
            try:
                await message.edit(
                    view=self.refresh(self._client_line, self._stats,
                                      live=False))
            except discord.HTTPException:
                pass
        try:
            await interaction.followup.send(
                view=v2_text(
                    "Stopped" if was_live else "Not live",
                    "Live updates stopped." if was_live
                    else "This dashboard was not running.",
                    GREEN if was_live else PINK),
                ephemeral=False,
            )
        except discord.HTTPException:
            pass

    async def delete(self, interaction: discord.Interaction) -> None:
        message = interaction.message
        self._cancel_task(message)
        await interaction.response.defer()
        if message is not None:
            try:
                await message.delete()
            except discord.HTTPException:
                pass


async def _dash_loop(
    bot: "ScriptBot",
    message,
    view: DashboardView,
    client_line: str,
    stats: list[str],
) -> None:
    """Refresh a dashboard card with live stats every _DASH_INTERVAL seconds."""
    place = int(view.session.get("place_id") or 0)
    consecutive_failures = 0
    try:
        while True:
            await asyncio.sleep(_DASH_INTERVAL)
            try:
                client_line, stats = await bot.pipeline.dash_snapshot(place)
            except Exception:
                consecutive_failures += 1
                if consecutive_failures >= 10:
                    LOG.warning("dashboard live refresh giving up after repeated snapshot failures")
                    return
                continue
            consecutive_failures = 0
            try:
                await message.edit(
                    view=view.refresh(client_line, stats, live=True))
            except discord.HTTPException:
                return
            except Exception:
                consecutive_failures += 1
                if consecutive_failures >= 10:
                    LOG.exception("dashboard live refresh crashed repeatedly")
                    return
    except asyncio.CancelledError:
        pass


def _selected_lobby(bot: ScriptBot) -> int:
    try:
        return int((bot.store.load_selected() or {}).get("placeId") or 0)
    except (TypeError, ValueError):
        return 0


async def _action_nudge(bot: ScriptBot) -> str:
    """Nudge the character; returns the operator-facing result."""
    sent = await _send_nudge(bot)
    monitor_log.record(bot.config.data_dir,
                       {"kind": "button", "button": "Nudge", "result": "sent" if sent else "failed"})
    return ("Nudge sent (jump and step 6 studs)." if sent
            else "Nudge failed: no character or the bridge is unreachable.")


async def _action_lobby(bot: ScriptBot) -> str:
    """Ask the phone app to return to the selected lobby."""
    lobby = _selected_lobby(bot)
    if lobby <= 0:
        return "No game selected; pick one with /menu."
    ok = await bot.pipeline.hop_client(lobby)
    monitor_log.record(bot.config.data_dir,
                       {"kind": "button", "button": "Send to lobby", "lobby": lobby,
                        "result": "requested" if ok else "declined"})
    return (f"Lobby switch {'requested' if ok else 'declined'} for {lobby}."
            + ("" if ok else " The phone app must open it; see the journal for the reason."))


async def _action_queue(bot: ScriptBot) -> str:
    """Run one queue attempt and stamp the cooldown so the loop does not repeat it."""
    lobby = _selected_lobby(bot)
    if lobby <= 0:
        return "No game selected; pick one with /menu."
    selected = bot.store.load_selected() or {}
    from roblox import GameRef
    ref = GameRef(place_id=lobby,
                  universe_id=int(selected.get("universeId") or 0) or None,
                  name=str(selected.get("name") or ""))
    warnings: list[str] = []
    async with bot.pipeline._mcp() as mcp:
        await mcp.list_tools()
        started = await bot.pipeline._auto_enter_gameplay(mcp, ref, warnings)
    _REQUEUE_LAST[lobby] = datetime.datetime.now(datetime.timezone.utc).timestamp()
    monitor_log.record(bot.config.data_dir,
                       {"kind": "button", "button": "Queue round", "lobby": lobby,
                        "result": "started" if started else "declined",
                        "warnings": warnings[:2]})
    detail = (" - " + "; ".join(warnings[:2])) if warnings else ""
    return ("Queue started." if started else "Queue declined.") + detail


class MonitorActionsView(discord.ui.View):
    """Buttons under an /monitor card; only the caller may press them."""

    def __init__(self, bot: ScriptBot, user_id: int) -> None:
        super().__init__(timeout=300)
        self.bot = bot
        self.user_id = user_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "Only the operator who ran /monitor can use these buttons.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Nudge", style=discord.ButtonStyle.secondary)
    async def nudge(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_nudge(self.bot), ephemeral=True)

    @discord.ui.button(label="Send to lobby", style=discord.ButtonStyle.secondary)
    async def to_lobby(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_lobby(self.bot), ephemeral=True)

    @discord.ui.button(label="Queue round", style=discord.ButtonStyle.primary)
    async def queue_round(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_queue(self.bot), ephemeral=True)


_STATUS_VIEW_REGISTERED = False


class StatusActionsView(discord.ui.View):
    """Persistent buttons on the pinned status message; staff only.

    custom_ids keep these working after a restart, so they are registered once
    with the client rather than living inside a single message.
    """

    def __init__(self, bot: ScriptBot) -> None:
        super().__init__(timeout=None)
        self.bot = bot

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        permissions = getattr(interaction.user, "guild_permissions", None)
        allowed = bool(permissions and permissions.manage_messages)
        if not allowed:
            try:
                allowed = await self.bot.is_owner(interaction.user)
            except Exception:
                allowed = False
        if not allowed:
            await interaction.response.send_message(
                "These buttons are limited to staff who can manage messages.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Nudge", style=discord.ButtonStyle.secondary,
                       custom_id="status:nudge")
    async def nudge(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_nudge(self.bot), ephemeral=True)

    @discord.ui.button(label="Send to lobby", style=discord.ButtonStyle.secondary,
                       custom_id="status:lobby")
    async def to_lobby(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_lobby(self.bot), ephemeral=True)

    @discord.ui.button(label="Queue round", style=discord.ButtonStyle.primary,
                       custom_id="status:queue")
    async def queue_round(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer(ephemeral=True)
        await interaction.followup.send(await _action_queue(self.bot), ephemeral=True)


def build_bot(config: Config) -> ScriptBot:
    bot = ScriptBot(config)

    @bot.hybrid_command(
        name="menu",
        description=" Open the script menu: pick a game + model, generate into its own channel.",
    )
    async def menu(ctx: commands.Context) -> None:
        pending = bot.pending.setdefault(ctx.author.id, {})
        # Public on purpose: everyone in the channel shares the menu.
        await ctx.send(view=MenuView(bot, pending), ephemeral=False)

    @bot.hybrid_command(
        name="phone",
        description="Read-only UGPhone requested-place and live executor status.",
    )
    async def phone(ctx: commands.Context) -> None:
        status, ready = describe_phone(bot.store.load_selected(), bot.store.load_game_presence())
        await ctx.send(view=v2_text("UGPhone connected" if ready else "UGPhone not ready",
                                    status, GREEN if ready else PINK), ephemeral=False)

    @bot.hybrid_command(name="monitorset",
        description="Set this game's monitor thresholds, or reset it to defaults.")
    async def monitorset(ctx: commands.Context, stall: int | None = None,
                         cooldown: float | None = None,
                         respawn: float | None = None,
                         reset: bool = False) -> None:
        await ctx.defer()
        selected = bot.store.load_selected() or {}
        try:
            place_id = int(selected.get("placeId") or 0)
        except (TypeError, ValueError):
            place_id = 0
        if place_id <= 0:
            await ctx.send(view=v2_text("No game selected",
                                        "Pick a game with /menu first.", RED))
            return
        provided = any(value is not None for value in (stall, cooldown, respawn))
        if reset:
            # Reset wins; values passed together with reset are ignored on purpose.
            monitor_settings.reset(bot.config.data_dir, place_id)
            updated = monitor_settings.settings_for(bot.config.data_dir, place_id)
            title = "Monitor settings reset"
            if provided:
                title += " (values ignored)"
        elif provided:
            updated = monitor_settings.update(bot.config.data_dir, place_id,
                                              stall_checks=stall, alert_cooldown=cooldown,
                                              dead_grace=respawn)
            title = "Monitor settings saved"
        else:
            updated = monitor_settings.settings_for(bot.config.data_dir, place_id)
            title = "Monitor settings"
        custom = monitor_settings.is_custom(bot.config.data_dir, place_id)
        body = (f"Game: **{selected.get('game') or place_id}** (`{place_id}`)\n"
                f"Stall checks: **{updated['stall_checks']}**\n"
                f"Alert cooldown: **{updated['alert_cooldown']:.0f}s**\n"
                f"Respawn grace: **{updated['dead_grace']:.0f}s**\n"
                f"Max nudges: **{updated['max_nudges']}**\n"
                f"Source: **{'custom for this game' if custom else 'defaults'}**")
        await ctx.send(view=v2_text(title, body, GREEN), ephemeral=False)

    @bot.hybrid_command(name="monitorlog",
        description="Show the most recent monitor decisions and button presses.")
    async def monitorlog(ctx: commands.Context, count: int | None = None) -> None:
        await ctx.defer(ephemeral=True)
        limit = max(1, min(20, count or 5))
        entries = monitor_log.tail(bot.config.data_dir, limit)
        if not entries:
            await ctx.send(view=v2_text("Monitor log", "No decisions recorded yet.", PINK),
                           ephemeral=True)
            return
        lines = []
        for entry in entries:
            when = str(entry.get("at") or "")[11:19]
            if entry.get("kind") == "button":
                lines.append(f"`{when}` button **{entry.get('button')}** -> {entry.get('result')}")
                continue
            counters = entry.get("counters") or {}
            shown = ", ".join(f"{k}={v}" for k, v in sorted(counters.items())) or "none"
            lines.append(f"`{when}` **{entry.get('action')}** place {entry.get('place')} · "
                         f"hp {entry.get('health')} · moving {int(bool(entry.get('moving')))} · "
                         f"still {entry.get('still')} · stalled {entry.get('stalled')} · {shown}")
        body = "\n".join(lines)
        await ctx.send(view=v2_text(f"Last {len(entries)} monitor events", body, GREEN),
                       ephemeral=True)

    @bot.hybrid_command(name="monitor",
        description="Read-only in-game monitor: phase, live counters and last alert.")
    async def monitor(ctx: commands.Context) -> None:
        await ctx.defer()
        state = _MONITOR_STATE.get("current") or {}
        selected = bot.store.load_selected() or {}
        place_id = int(selected.get("placeId") or 0)
        limits = monitor_settings.settings_for(bot.config.data_dir, place_id)
        custom_settings = monitor_settings.is_custom(bot.config.data_dir, place_id)
        info = await _read_monitor(bot)
        loops = ", ".join(f"{label}={'on' if loop.is_running() else 'off'}"
                          for loop, label in ((_monitor_tick, "monitor"), (_requeue_tick, "requeue"),
                                              (_watchdog_tick, "watchdog")))
        if info:
            counters = ", ".join(f"{k}={v}" for k, v in sorted((info.get("progress") or {}).items()))
            sample = (f"place {info['place']} · health {info['health']} · {info['state']} · "
                      f"{'moving' if info['moving'] else 'still'}\ncounters: {counters or 'none exposed'}")
        else:
            sample = "no live sample (client offline or unreachable)"
        if _LAST_ALERT:
            when = datetime.datetime.fromtimestamp(_LAST_ALERT["at"], datetime.timezone.utc)
            last = f"{_LAST_ALERT['kind']} at {when:%Y-%m-%d %H:%M} UTC in <#{_LAST_ALERT['channel']}>"
        else:
            last = "none since this process started"
        body = (f"**Phase:** {state.get('phase') or 'unknown'}\n**Live sample:** {sample}\n"
                f"**Stalled checks:** {state.get('stalled', 0)} · **Nudges:** {state.get('nudges', 0)}\n"
                f"**Loops:** {loops}\n**Limits:** stall>{limits['stall_checks']} checks · "
                f"cooldown {limits['alert_cooldown']:.0f}s · respawn {limits['dead_grace']:.0f}s · "
                f"nudges {limits['max_nudges']} "
                f"({'custom' if custom_settings else 'defaults'})\n"
                f"**Last alert:** {last}")
        header = "**In-game monitor**" + chr(10)
        await ctx.send(content=header + body,
                       view=MonitorActionsView(bot, ctx.author.id))

    @bot.hybrid_command(
        name="audit",
        description="Read-only per-feature inspection of this channel's saved Lua script.",
    )
    async def audit(ctx: commands.Context) -> None:
        from feature_audit import audit_script
        channel = ctx.channel
        session = bot.store.load_session(channel.id) if channel else None
        if not session:
            await ctx.send(view=v2_text("No script to audit",
                "Use /menu and generate a script in this game channel first.", RED),
                ephemeral=False)
            return
        saved = bot.store.get_script(channel.id)
        if not saved:
            await ctx.send(view=v2_text("No script to audit",
                "No saved Lua file exists for this game yet.", RED),
                ephemeral=False)
            return
        report = audit_script(saved)
        from feature_receipts import read_receipts, receipt_summary
        receipts = read_receipts(bot.config.data_dir, channel.id,
                                 int(session['place_id']), report)
        coverage = receipt_summary(report, receipts)
        errors = [f for f in report.findings if f.severity == 'blocker']
        warnings = [f for f in report.findings if f.severity == 'warning']
        lines = [
            f"**Saved version:** {session.get('current_version', '?')}",
            f"**Lua SHA256:** `{report.script_sha256[:16]}`",
            f"**UI controls detected:** {report.control_count}",
            f"**Static blockers:** {len(errors)} · **Warnings:** {len(warnings)}",
            "**Automated behavioral verification:** NOT performed; a displayed UI cannot prove each action works.",
            f"**Human-reported tests (this exact Lua):** {coverage['pass']} pass · "
            f"{coverage['fail']} fail · {coverage['untested'] + coverage['unreported']} untested.",
        ]
        if errors:
            lines.append("**Static blockers:**")
            lines.extend(f"L{f.line} {discord.utils.escape_markdown(f.message[:135])}"
                         for f in errors[:10])
        if warnings:
            lines.append("**Warnings:**")
            lines.extend(f"L{f.line} {discord.utils.escape_markdown(f.message[:135])}"
                         for f in warnings[:5])
        if not errors:
            lines.append("No known static blockers found. Live feature behavior remains unproven.")
        lines.append("**Observed outcomes:** use /featurebefore <number>, activate the control yourself, then /featureafter <number> within 5 minutes. This measures selected leaderstats only, not causation.")
        lines.append("**Controls (numbers for /featuretest):**")
        lines.extend(f"{i}. {discord.utils.escape_markdown(f.title[:54])} "
                     f"[{f.control}] — "
                     f"{receipts.get(f.feature_id, {}).get('result', 'unreported')}"
                     for i, f in enumerate(report.features[:12], 1))
        if len(report.features) > 12:
            lines.append(f"...and {len(report.features) - 12} more; see the local JSON report.")
        lines.append("Run /featuretest <number> <pass|fail|untested> after personally testing. "
                     "These are self-reports, never automatic proof.")
        await ctx.send(view=v2_text("Script feature audit", "\n".join(lines)[:3800],
                                    RED if errors else PINK), ephemeral=False)

    @bot.hybrid_command(
        name="featurelist",
        description="List per-control manual test statuses in this game channel (paged).",
    )
    async def featurelist(ctx: commands.Context, page: int = 1) -> None:
        from feature_audit import audit_script
        from feature_receipts import read_receipts, feature_page
        session = bot.store.load_session(ctx.channel.id) if ctx.channel else None
        script = bot.store.get_script(ctx.channel.id) if session else None
        if not script:
            await ctx.send(view=v2_text("No saved script", "Generate in a game channel first.", RED),
                           ephemeral=False)
            return
        audit = audit_script(script)
        receipts = read_receipts(bot.config.data_dir, ctx.channel.id,
                                 int(session['place_id']), audit)
        try:
            current, pages, rows = feature_page(audit, receipts, page)
        except ValueError as exc:
            await ctx.send(view=v2_text("Invalid page", str(exc), RED), ephemeral=False)
            return
        lines = [f"**Version:** v{session.get('current_version', '?')} · "
                 f"**SHA:** `{audit.script_sha256[:12]}` · **Page:** {current}/{pages}"]
        lines.extend(f"{r['index']}. {discord.utils.escape_markdown(r['title'][:70])} "
                     f"[{r['control']}] — {r['manual_result']} "
                     f"(static: {r['static_status']})" for r in rows)
        lines.append("Results are human-reported, not automated verification. "
                     "Use /featuretest <number> <pass|fail|untested> after testing the control.")
        await ctx.send(view=v2_text("Feature checklist", "\n".join(lines)[:3800]),
                       ephemeral=False)

    @bot.hybrid_command(
        name="featureguide",
        description="Show a safe manual test suggestion for one saved Lua control.",
    )
    async def featureguide(ctx: commands.Context, number: int) -> None:
        from feature_audit import audit_script
        session = bot.store.load_session(ctx.channel.id) if ctx.channel else None
        script = bot.store.get_script(ctx.channel.id) if session else None
        if not script:
            await ctx.send(view=v2_text("No saved script", "Generate a script first.", RED),
                           ephemeral=False)
            return
        audit = audit_script(script)
        if not (1 <= number <= len(audit.features)):
            await ctx.send(view=v2_text("Invalid control number", "Use /featurelist to view control numbers.", RED),
                           ephemeral=False)
            return
        feature = audit.features[number - 1]
        findings = [f.message[:180] for f in audit.findings
                    if f.feature == feature.title]
        lines = [f"**Control:** {discord.utils.escape_markdown(feature.title)}",
                 f"**Type:** {feature.control} · **Line:** {feature.line}",
                 f"**Static assessment:** {feature.static_status}",
                 f"**Manual test guidance:** {feature.test_guidance}",
                 "**Do not** spend currency, sell valuable items, or affect other players "
                 "just to obtain a pass result."]
        if findings:
            lines.append("**Source concerns:** " + "; ".join(findings[:4]))
        lines.append("After testing, use /featuretest to record pass or fail; "
                     "a report isn't automated proof.")
        await ctx.send(view=v2_text("Manual feature guidance", "\n".join(lines)[:3500]),
                       ephemeral=False)

    @bot.hybrid_command(
        name="featuretest",
        description="Record a MANUAL feature test for this exact saved Lua version.",
    )
    async def featuretest(ctx: commands.Context, number: int, result: str, notes: str = "") -> None:
        from feature_audit import audit_script
        from feature_receipts import record_receipt, receipt_summary, read_receipts
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, "guild_permissions", None), "manage_guild", False)
            )
        if not allowed:
            await ctx.send(view=v2_text("Access denied",
                "Only the bot owner or server managers may record feature test results.", RED),
                ephemeral=False)
            return
        channel = ctx.channel
        session = bot.store.load_session(channel.id) if channel else None
        script = bot.store.get_script(channel.id) if session else None
        if not session or not script:
            await ctx.send(view=v2_text("No saved script", "Generate in a game channel first.", RED),
                           ephemeral=False)
            return
        report = audit_script(script)
        try:
            receipt = await asyncio.to_thread(
                record_receipt, bot.config.data_dir, channel.id, int(session['place_id']),
                report, number, result, actor_id=ctx.author.id, note=notes)
        except (ValueError, OSError) as exc:
            await ctx.send(view=v2_text("Feature result not recorded", str(exc)[:300], RED),
                           ephemeral=False)
            return
        current = await asyncio.to_thread(read_receipts, bot.config.data_dir,
                              channel.id, int(session['place_id']), report)
        coverage = receipt_summary(report, current)
        feature = report.features[number - 1]
        await ctx.send(view=v2_text("Manual feature test recorded",
            f"**Control:** {discord.utils.escape_markdown(feature.title[:120])}\n"
            f"**Result:** {receipt['result']} (self-reported, not machine-verified)\n"
            f"**Lua SHA256:** `{report.script_sha256[:16]}`\n"
            f"**Reported pass/fail:** {coverage['pass']} / {coverage['fail']}\n"
            "A new Lua version will have a new test record; run /audit to check it."),
            ephemeral=False)

    async def _outcome_command(ctx: commands.Context, number: int, after: bool) -> None:
        from feature_audit import audit_script
        from feature_outcomes import capture, save_before, compare_after
        from mcp_client import MCPError
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, "guild_permissions", None), "manage_guild", False))
        if not allowed:
            await ctx.send(view=v2_text("Access denied", "Only owner/server managers can capture feature outcomes.", RED))
            return
        channel=ctx.channel
        session=bot.store.load_session(channel.id) if channel else None
        script=bot.store.get_script(channel.id) if session else None
        if not script or not session:
            await ctx.send(view=v2_text("No script", "Generate a script in this game channel first.", RED))
            return
        report=audit_script(script)
        if number<1 or number>len(report.features):
            await ctx.send(view=v2_text("Invalid control", "Use /featurelist to find the number.", RED))
            return
        place=int(session['place_id'])
        chosen=bot.store.load_selected() or {}
        presence=bot.store.load_game_presence() or {}
        if (int(chosen.get('placeId') or 0)!=place or not presence.get('connected')
                or int(presence.get('placeId') or 0)!=place):
            await ctx.send(view=v2_text("Wrong game", "Select and connect this game first; no measurement taken.", RED))
            return
        if getattr(bot.pipeline, '_run_locks', {}):
            await ctx.send(view=v2_text("Busy", "Finish the running generation first.", RED))
            return
        feature=report.features[number-1]
        try:
            obs=await capture(bot.pipeline,place)
            # A selection can change while an awaited bridge request is running.
            chosen=bot.store.load_selected() or {}
            if int(chosen.get('placeId') or 0)!=place:
                raise ValueError('game selection changed during measurement')
            if after:
                result=compare_after(bot.config.data_dir,channel.id,place,report.script_sha256,
                                     feature.feature_id,obs)
                changes=', '.join(f"{x['name']}: {x['before']} → {x['after']}" for x in result['changes'][:8])
                detail=(f"**{feature.title[:100]}**\n{result['status']}\n"
                        f"{changes or 'No monitored stat changed.'}\n"
                        f"Compared {result['metric_count']} stats; incomplete={result['incomplete']}.\n"
                        "This does not prove the feature caused the change or behaved correctly.")
                await ctx.send(view=v2_text("Outcome observation",detail[:3600]))
            else:
                save_before(bot.config.data_dir,channel.id,place,report.script_sha256,
                            feature.feature_id,obs)
                await ctx.send(view=v2_text("Baseline captured",
                    f"**{feature.title[:100]}**\n{len(obs['stats'])} numeric/boolean leaderstats monitored. "
                    "Activate this feature once yourself, then run /featureafter with the same number "
                    "within 5 minutes. Do not use for unintended purchases/sales/trades."))
        except (ValueError, OSError, MCPError, asyncio.TimeoutError) as exc:
            await ctx.send(view=v2_text("Observation unavailable",str(exc)[:300],RED))

    @bot.hybrid_command(name="featurebefore", description="Read-only baseline before YOU test a feature.")
    async def featurebefore(ctx: commands.Context, number: int) -> None:
        await _outcome_command(ctx, number, False)

    @bot.hybrid_command(name="featureafter", description="Read-only measurement after YOU test a feature.")
    async def featureafter(ctx: commands.Context, number: int) -> None:
        await _outcome_command(ctx, number, True)

    async def _dynamic_outcome_command(ctx: commands.Context, number: int, phase: str) -> None:
        """Opt-in read-only OFF/ON comparison; never clicks a control."""
        from feature_audit import audit_script
        from feature_outcomes import capture
        from dynamic_outcomes import record_phase
        from mcp_client import MCPError
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, 'guild_permissions', None), 'manage_guild', False))
        if not allowed:
            await ctx.send(view=v2_text('Access denied', 'Only owner/server managers can measure features.', RED))
            return
        channel = ctx.channel
        session = bot.store.load_session(channel.id) if channel else None
        script = bot.store.get_script(channel.id) if session else None
        if not session or not script:
            await ctx.send(view=v2_text('No saved script', 'Generate in this game channel first.', RED))
            return
        audit = audit_script(script)
        if number < 1 or number > len(audit.features):
            await ctx.send(view=v2_text('Invalid control', 'Use /featurelist to find its number.', RED))
            return
        place = int(session['place_id'])
        selected = bot.store.load_selected() or {}
        presence = bot.store.load_game_presence() or {}
        if (int(selected.get('placeId') or 0) != place or not presence.get('connected')
                or int(presence.get('placeId') or 0) != place):
            await ctx.send(view=v2_text('Wrong game', 'Connect the selected game before measuring.', RED))
            return
        if getattr(bot.pipeline, '_run_locks', {}):
            await ctx.send(view=v2_text('Busy', 'Finish the current generation first.', RED))
            return
        feature = audit.features[number-1]
        try:
            obs = await capture(bot.pipeline, place)
            if int((bot.store.load_selected() or {}).get('placeId') or 0) != place:
                raise ValueError('selected game changed during measurement')
            result = record_phase(bot.config.data_dir, channel.id, place,
                                  audit.script_sha256, feature.feature_id, phase, obs)
            if phase == 'on_end':
                lines = []
                for metric in result['metrics'][:10]:
                    if metric['kind'] == 'numeric_rate':
                        lines.append(f"{metric['name']}: OFF {metric['off_rate_per_second']}/s, "
                                     f"ON {metric['on_rate_per_second']}/s, "
                                     f"difference {metric['rate_difference_per_second']:+}/s")
                    else:
                        lines.append(f"{metric['name']}: OFF {metric['off_start']}→{metric['off_end']}; "
                                     f"ON {metric['on_start']}→{metric['on_end']}")
                msg = (f"**{feature.title[:100]}**\n" + '\n'.join(lines or ['No comparable metrics.']) +
                       f"\nOFF {result['off_seconds']}s / ON {result['on_seconds']}s. "
                       f"Incomplete={result['incomplete']}.\n"
                       'OBSERVATION ONLY: correlation is not proof of the intended feature behavior.')
                await ctx.send(view=v2_text('OFF / ON feature comparison', msg[:3600]))
            else:
                instructions = {
                    'off_start': 'Keep the feature OFF, allow normal gameplay to continue, then run /featureoffend after at least 5 seconds.',
                    'off_end': 'Now enable the feature yourself, then run /featureonstart.',
                    'on_start': 'Keep the feature ON, then run /featureonend after at least 5 seconds.',
                }
                await ctx.send(view=v2_text('Measurement captured',
                    f"**{feature.title[:100]}** | {phase}\n{instructions[phase]}\n"
                    'No gameplay action was automatically triggered.'))
        except (ValueError, OSError, MCPError, asyncio.TimeoutError) as exc:
            await ctx.send(view=v2_text('Comparison unavailable', str(exc)[:300], RED))

    @bot.hybrid_command(name='featurediagnose', description='Diagnose a saved control from source, human tests and read-only trials.')
    async def featurediagnose(ctx: commands.Context, number: int) -> None:
        from feature_audit import audit_script
        from feature_diagnostics import diagnose_feature
        from gameplay_verification import evaluate_feature
        from feature_receipts import read_receipts
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, 'guild_permissions', None), 'manage_guild', False))
        if not allowed:
            await ctx.send(view=v2_text('Access denied',
                'Only owner/server managers can inspect feature diagnostics.', RED))
            return
        channel = ctx.channel
        session = bot.store.load_session(channel.id) if channel else None
        source = bot.store.get_script(channel.id) if session else None
        if not session or not source:
            await ctx.send(view=v2_text('No saved script',
                'Generate a script in this game channel first.', RED))
            return
        audit = audit_script(source)
        if not 1 <= number <= len(audit.features):
            await ctx.send(view=v2_text('Invalid control',
                'Use /featurelist to find the current control number.', RED))
            return
        place = int(session['place_id'])
        try:
            receipts = read_receipts(bot.config.data_dir, channel.id, place, audit)
            diag = diagnose_feature(audit, number, bot.config.data_dir,
                                    channel.id, place, receipts)
            trial = diag['trial_summary']
            health = bot.pipeline.sessions.snapshot()
            latest = health.get('last_operation') or {}
            same_startup = (health['status'] == 'healthy'
                            and health['target_place_id'] == place
                            and latest.get('sha256') == audit.script_sha256
                            and latest.get('outcome') == 'startup_verified')
            assessment = evaluate_feature(diag, {'startup_verified':same_startup})
            lines = [f"**{discord.utils.escape_markdown(diag['title'])}**",
                     f"**Verification gate:** {assessment['level']} (not server-confirmed)",
                     f"**Diagnostic:** {diag['status']}",
                     f"**Human report:** {diag['human_report']} (self-reported)",
                     f"**OFF/ON measurements:** {trial['status']} ({trial.get('trials', 0)} comparable trials)"]
            if diag['static_blockers']:
                lines.append('**Source blockers:** ' + ' | '.join(diag['static_blockers'][:3]))
            if diag['static_warnings']:
                lines.append('**Warnings:** ' + ' | '.join(diag['static_warnings'][:2]))
            for metric in trial.get('metrics', [])[:6]:
                diff = metric.get('mean_rate_difference')
                suffix = f" (average {diff:+}/sec)" if type(diff) in (float, int) else ''
                lines.append(f"{metric['name']}: {metric['classification']}{suffix}")
            if not diag['candidate_metrics']:
                lines.append('No name-linked metric was observable; this is NOT evidence the feature failed.')
            lines.append('This diagnostic never executes a feature or proves server acceptance. '
                         'Use /featuretest to report a real in-game result; Fix can incorporate '
                         'measured discrepancies without assuming causation.')
            await ctx.send(view=v2_text('Feature diagnosis', '\n'.join(lines)[:3600]))
        except (OSError, ValueError) as exc:
            await ctx.send(view=v2_text('Diagnosis unavailable', str(exc)[:300], RED))

    @bot.hybrid_command(name='featureplan', description='Show a read-only test plan for a saved feature.')
    async def featureplan(ctx: commands.Context, number: int) -> None:
        from feature_audit import audit_script
        from feature_outcomes import capture
        from feature_test_plans import plan_for_feature
        from mcp_client import MCPError
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, 'guild_permissions', None), 'manage_guild', False))
        if not allowed:
            await ctx.send(view=v2_text('Access denied', 'Only owner/server managers can inspect feature plans.', RED))
            return
        channel=ctx.channel
        session=bot.store.load_session(channel.id) if channel else None
        script=bot.store.get_script(channel.id) if session else None
        if not session or not script:
            await ctx.send(view=v2_text('No saved script', 'Generate in this game channel first.', RED))
            return
        audit=audit_script(script)
        if not 1 <= number <= len(audit.features):
            await ctx.send(view=v2_text('Invalid control', 'Use /featurelist to choose a control.', RED))
            return
        place=int(session['place_id'])
        selected=bot.store.load_selected() or {}
        presence=bot.store.load_game_presence() or {}
        if (int(selected.get('placeId') or 0)!=place or not presence.get('connected')
            or int(presence.get('placeId') or 0)!=place):
            await ctx.send(view=v2_text('Wrong game', 'Connect the selected game before planning a test.', RED))
            return
        if getattr(bot.pipeline,'_run_locks',{}):
            await ctx.send(view=v2_text('Busy', 'Finish the current run first.', RED))
            return
        feature=audit.features[number-1]
        try:
            obs=await capture(bot.pipeline,place)
            if int((bot.store.load_selected() or {}).get('placeId') or 0)!=place:
                raise ValueError('game selection changed during scan')
            plan=plan_for_feature(feature.feature_id,feature.title,
                                  audit.script_sha256,obs['stats'],place_id=place)
            top=plan['candidate_metrics'][:8]
            lines=[f"{x['name']} ({x['type']}) — name overlap: {x['name_overlap']}" for x in top]
            msg=(f"**{feature.title[:100]}**\nCandidate metrics (not confirmed effects):\n"
                 + '\n'.join(lines or ['No compatible client-visible metrics.'])
                 + '\nUse /featureoffstart, /featureoffend, /featureonstart, /featureonend. '
                   'Repeat under similar conditions. Never activate a purchase/sale/trade without approval. '
                   'An observed difference does NOT prove that the feature works.')
            await ctx.send(view=v2_text('Feature test plan',msg[:3600]))
        except (ValueError, OSError, MCPError, asyncio.TimeoutError) as exc:
            await ctx.send(view=v2_text('Plan unavailable',str(exc)[:300],RED))

    @bot.hybrid_command(name='featuretrials', description='Summarize repeated OFF/ON trials without claiming success.')
    async def featuretrials(ctx: commands.Context, number: int) -> None:
        from feature_audit import audit_script
        from dynamic_outcomes import load_trials
        from feature_test_plans import plan_for_feature, evaluate_repeated_trials
        allowed=await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed=allowed or ctx.author.id==ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author,'guild_permissions',None),'manage_guild',False))
        if not allowed:
            await ctx.send(view=v2_text('Access denied','Only owner/server managers can inspect results.',RED))
            return
        channel=ctx.channel
        session=bot.store.load_session(channel.id) if channel else None
        script=bot.store.get_script(channel.id) if session else None
        if not session or not script:
            await ctx.send(view=v2_text('No saved script','Generate in this game channel first.',RED))
            return
        audit=audit_script(script)
        if not 1<=number<=len(audit.features):
            await ctx.send(view=v2_text('Invalid control','Use /featurelist first.',RED))
            return
        feature=audit.features[number-1]
        place=int(session['place_id'])
        trials=load_trials(bot.config.data_dir,channel.id,place,audit.script_sha256,feature.feature_id)
        names={m['name'] for t in trials for m in t.get('metrics',[]) if isinstance(m,dict) and isinstance(m.get('name'),str)}
        metric_types = {m['name']: ('boolean' if m.get('kind') == 'boolean_transition' else 'number')
                        for t in trials if isinstance(t,dict) for m in t.get('metrics',[])
                        if isinstance(m,dict) and isinstance(m.get('name'),str)}
        plan=plan_for_feature(feature.feature_id,feature.title,audit.script_sha256,
                     [{'n':n,'t':metric_types[n]} for n in sorted(names)],place_id=place)
        result=evaluate_repeated_trials(plan,trials)
        msg=(f"**{feature.title[:100]}** — {result['status']}\n"
             f"Valid trials: {result.get('trials',0)}\n"
             + '\n'.join(f"{m['name']}: {m['classification']}" +
                           (f" (average {m['mean_rate_difference']:+}/s)"
                            if type(m.get('mean_rate_difference')) in (int,float) else '')
                         for m in result.get('metrics',[])[:8])
             + '\nNo causal or gameplay-functionality claim is made by this report.')
        await ctx.send(view=v2_text('Repeatability report',msg[:3600]))

    @bot.hybrid_command(name='featureoffstart', description='Start normal gameplay (feature OFF) measurement.')
    async def featureoffstart(ctx: commands.Context, number: int) -> None:
        await _dynamic_outcome_command(ctx, number, 'off_start')

    @bot.hybrid_command(name='featureoffend', description='Finish normal gameplay (feature OFF) measurement.')
    async def featureoffend(ctx: commands.Context, number: int) -> None:
        await _dynamic_outcome_command(ctx, number, 'off_end')

    @bot.hybrid_command(name='featureonstart', description='Start feature ON measurement.')
    async def featureonstart(ctx: commands.Context, number: int) -> None:
        await _dynamic_outcome_command(ctx, number, 'on_start')

    @bot.hybrid_command(name='featureonend', description='Finish feature ON measurement and compare rates.')
    async def featureonend(ctx: commands.Context, number: int) -> None:
        await _dynamic_outcome_command(ctx, number, 'on_end')

    @bot.hybrid_command(
        name="costs",
        description="Private month-to-date API usage, cost and successful UI checks.",
    )
    async def costs(ctx: commands.Context) -> None:
        allowed = await bot.is_owner(ctx.author)
        if ctx.guild:
            allowed = allowed or ctx.author.id == ctx.guild.owner_id or bool(
                getattr(getattr(ctx.author, "guild_permissions", None), "manage_guild", False)
            )
        if not allowed:
            await ctx.send(view=v2_text("Access denied", "Only server managers can view API costs.", RED),
                           ephemeral=False)
            return
        snapshot = bot.pipeline.usage.summary()
        models = snapshot["models"]
        lines = [
            f"**Month (UTC):** {snapshot['period']}",
            f"**Known API charge:** ${snapshot['known_cost_usd']:.4f} USD",
            f"**Unpriced responses:** {snapshot['unknown_cost_calls']} (NOT assumed free)",
            f"**Input/output tokens:** {snapshot['input_tokens']:,} / {snapshot['output_tokens']:,}",
            f"**Model requests started:** {snapshot['requests_started']}",
            f"**Runs:** {snapshot['runs']} total · {snapshot['successful_runs']} completed · "
            f"{snapshot['ui_verified_runs']} UI-checked",
            f"**Local soft guard:** ${bot.config.monthly_api_budget_usd:.2f}"
            if bot.config.monthly_api_budget_usd > 0 else
            "**Local soft guard:** off",
            "**Models:**",
        ]
        lines.extend(f"{name[:65]} · {count} responses · ${cost:.4f}"
                     + (f" · {unknown} unknown" if unknown else "")
                     for name, count, cost, unknown in models)
        lines.append("Amounts are only the costs reported by providers. "
                     "Set a hard OpenRouter API-key limit separately.")
        await ctx.send(view=v2_text("API usage", "\n".join(lines)[:3800]), ephemeral=False)

    @bot.hybrid_command(
        name="dashboard",
        description="Live dashboard for this channel's game: stats + Start/Stop/Delete.",
    )
    async def dashboard(ctx: commands.Context) -> None:
        channel = ctx.channel
        session = bot.store.load_session(channel.id) if channel else None
        if not session:
            await ctx.send(
                view=v2_text("No session here", "Use /menu to start one.", RED),
                ephemeral=False,
            )
            return
        place = int(session.get("place_id") or 0)
        if not place:
            await ctx.send(
                view=v2_text("No game set", "Set a game first via /menu.", RED),
                ephemeral=False,
            )
            return
        try:
            client_line, stats = await bot.pipeline.dash_snapshot(place)
        except Exception:
            client_line, stats = "", []
        thumb = None
        try:
            thumb = await _game_thumb(place)
        except Exception:
            thumb = None
        try:
            await ctx.send(view=DashboardView(
                bot, session, str(ctx.author.display_name),
                client_line, stats, thumb))
        except discord.HTTPException as exc:
            LOG.warning("dashboard post failed: %s", exc)

    @bot.hybrid_command(
        name="test",
        description="Preview ScriptBot cards, colors and custom emojis",
    )
    async def test_preview(ctx: commands.Context) -> None:
        """Preview of the Components V2 card styles and the custom emoji set."""
        lines = [
            "## ScriptBot \u2014 Preview",
            "",
            f"{emo('ivory_load')} **Working** \u2014 pink card, live status lines",
            f"{emo('ivory_check')} **Verified** \u2014 green card, load-checked scripts",
            f"{emo('ivory_warn')} **Unverified** \u2014 amber accents on warnings",
            f"{emo('ivory_error')} **Failed** \u2014 red card, failed runs",
            "",
            "**Custom emoji set:**",
            " ".join(emo(name) for name in EMOJI_UNI_MAP),
            "",
            f"-# {FOOTER or 'Everything the bot posts uses these cards.'}",
        ]
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(discord.ui.TextDisplay(_fit_v2_text("\n".join(lines))))
        sample = discord.ui.Button(
            label="Sample Button", style=discord.ButtonStyle.secondary,
            emoji=emo_button("ivory_game"), disabled=True)
        box.add_item(discord.ui.ActionRow(sample))
        view = discord.ui.LayoutView()
        view.add_item(box)
        try:
            await ctx.send(view=view)
        except Exception as exc:
            LOG.warning("/test preview send failed: %s", exc)

    @bot.hybrid_command(
        name="switchgame",
        description="Move UGPhone to a Roblox game without generating or paying for AI.",
    )
    @app_commands.describe(query="Roblox game URL, numeric place ID, or game name")
    async def switchgame(ctx: commands.Context, query: str) -> None:
        await ctx.defer()
        status = await ctx.send(view=v2_text("Switching game", f"Resolving `{query}`…"))
        try:
            import roblox as _roblox
            async with _roblox.make_session() as http:
                ref = await _roblox.resolve(http, query)
            temporary = {
                "place_id": ref.place_id, "universe_id": ref.universe_id,
                "game": ref.name or ref.label(),
                "channel_id": ctx.channel.id if ctx.channel else 0,
            }
            async def show(text: str) -> None:
                await _safe_edit(status, "Switching game", text)
            await _publish_and_wait_for_game(bot, temporary, show)
        except (SwitchTimeout, SwitchSuperseded) as exc:
            await _safe_edit(status, "Game switch not ready", str(exc))
            return
        except Exception:
            LOG.exception("switchgame failed")
            await _safe_edit(status, "Switch failed", "Couldn't resolve the game or contact the bridge.")
            return
        await _safe_edit(status, "Game connected", f"UGPhone executor confirmed in place `{ref.place_id}`.")

    @bot.hybrid_command(
        name="script",
        description="Generate a verified Snowy Luau script for a Roblox game.",
    )
    @app_commands.describe(
        query="Roblox game link, place id, or game name",
        feature="What the script should do (optional)",
        model="Model filter, e.g. Opus, Sonnet, DeepSeek (optional)",
        verify="Verify live before delivery (default true)",
    )
    async def script(
        ctx: commands.Context,
        query: str,
        feature: str = "",
        model: str = "",
        verify: bool = True,
    ) -> None:
        await ctx.defer()
        status = await ctx.send(view=v2_text("Working", f"Resolving `{query}`…"))
        try:
            import roblox as _roblox
            async with _roblox.make_session() as http:
                ref = await _roblox.resolve(http, query)
            transient_session = {
                "place_id": ref.place_id, "universe_id": ref.universe_id,
                "game": ref.name or ref.label(),
                "channel_id": ctx.channel.id if ctx.channel else 0,
            }
            if verify:
                async def _status(text: str) -> None:
                    await _safe_edit(status, "Switching game", text)
                await _publish_and_wait_for_game(bot, transient_session, _status)
            else:
                bot.store.select_game(transient_session)
            result = await bot.pipeline.generate(
                query, feature, model=model, verify=verify,
                max_attempts=bot.config.generate_attempts,
            )
        except (SwitchTimeout, SwitchSuperseded) as exc:
            await status.edit(view=v2_text("Game switch not ready", str(exc), RED))
            return
        except BusyRun:
            await status.edit(view=v2_text("Already running", "A run for this query is already in progress "))
            return
        except VerificationFailed as exc:
            await status.edit(view=failure_view("generate", exc.log))
            return
        except Exception as exc:
            LOG.exception("generation failed")
            import roblox as _roblox

            if isinstance(exc, _roblox.RobloxError):
                await status.edit(
                    view=v2_text(
                        "Could not resolve that game",
                        f"```{exc}```"[:1500]
                        + "\nTip: paste the Roblox game link or place ID instead of the name.",
                        RED,
                    )
                )
                return
            await status.edit(
                view=v2_text("Failed", "Generation failed. Check the bot logs for details.", RED)
            )
            return
        bot.store.log_history(
            {
                "guild": ctx.guild.id if ctx.guild else None,
                "channel": ctx.channel.id if ctx.channel else None,
                "game": result.game.name,
                "place": result.game.place_id,
                "kind": "generate",
                "model": result.model_actual,
                "provider": result.provider,
                "verified": result.verified,
                "attempts": result.attempts,
            }
        )
        try:
            await post_script(ctx, result, "generate")
        except discord.HTTPException:
            LOG.exception("could not deliver one-off script")
            await status.edit(view=v2_text("Delivery failed", "I could not post the script file here. Check my attachment permissions.", RED))
            return
        await status.edit(view=v2_text(" Done ", "Script file posted below. "))

    @bot.hybrid_command(name='sessionhealth',
                        description='Read-only session supervisor and latest startup check.')
    async def sessionhealth(ctx: commands.Context, live: bool = False) -> None:
        if ctx.guild and not (ctx.author.guild_permissions.manage_guild or
                              await bot.is_owner(ctx.author)):
            await ctx.send('Only the server manager or bot owner can inspect session recovery state.',
                           ephemeral=True)
            return
        data = bot.pipeline.sessions.snapshot()
        operation = data.get('last_operation') or {}
        current = data.get('active_operation') or {}
        # No bridge tokens, job IDs, script source, or user identifiers exposed.
        summary = (f"State: **{data['status']}**\n"
                   f"Target: `{data['target_place_id']}`\n"
                   f"Heartbeat misses: {data['heartbeat_misses']}\n"
                   f"Recovery failures: {data['recovery_failures']}\n"
                   f"Last startup: `{operation.get('outcome','none')}`\n"
                   f"Operation in progress: **{'yes' if current else 'no'}**\n"
                   f"Last problem: {str(data.get('last_error') or 'none')[:180]}\n"
                   "Presence is not gameplay verification; interrupted actions are never automatically replayed.")
        if live:
            # Explicit read-only health probe: never call execute, teleport,
            # client selection, reset, or any other gameplay mutation.
            await ctx.defer(ephemeral=True)
            from production_readiness import probe_bridge, saved_state, overall
            snapshot = saved_state(bot.config.data_dir)
            bridge = await probe_bridge(
                bot.config,
                target_place=snapshot['target_place_id'],
                target_universe=snapshot['target_universe_id'],
                timeout=10.0,
            )
            assessment = overall(snapshot, bridge)
            summary += (f"\n\n**Live read-only bridge check**\n"
                        f"Verdict: `{assessment['result']}`\n"
                        f"Transport: `{bridge['transport']}`\n"
                        f"Inspection: `{bridge['inspection_contract']}`\n"
                        f"Current identity: `{bridge['identity']}`\n"
                        f"Observed place: `{bridge['place_id']}`\n"
                        f"Reason: `{bridge['reason'] or 'none'}`\n"
                        "JobId/client identity is not server-authenticated gameplay proof.")
        await ctx.send(view=v2_text('ScriptBot Session Supervisor', summary), ephemeral=True)

    @bot.hybrid_command(name='sessionreset',
                        description='After investigating, explicitly clear a quarantined session.')
    async def sessionreset(ctx: commands.Context, confirmation: str) -> None:
        if not (ctx.author.guild_permissions.manage_guild if ctx.guild else
                await bot.is_owner(ctx.author)):
            await ctx.send('Server manager or bot owner permission required.', ephemeral=True)
            return
        if confirmation != 'ACKNOWLEDGE_UNKNOWN_OUTCOME':
            await ctx.send('Review the running Roblox session first. To clear the block, '
                           'run `/sessionreset ACKNOWLEDGE_UNKNOWN_OUTCOME`. '
                           'A previous script may have partially executed.', ephemeral=True)
            return
        if bot.pipeline._run_locks or bot._runs:
            await ctx.send('An operation is still running. Stop it and let cleanup complete first.',
                           ephemeral=True)
            return
        from session_supervisor import SessionUnavailable
        try:
            bot.pipeline.sessions.clear_quarantine(operator_approved=True)
        except SessionUnavailable as exc:
            await ctx.send(f'Cannot reset: {exc}', ephemeral=True)
            return
        await ctx.send('Session state cleared. A NEW live preflight and exact-session startup '
                       'verification are required before success can be reported.', ephemeral=True)

    @bot.hybrid_command(name="mcpstatus", description="Check the Delta MCP bridge status.")
    async def mcpstatus(ctx: commands.Context) -> None:
        await ctx.defer()
        text = await bot.pipeline.status()
        await ctx.send(view=v2_text(" MCP status", f"```{text[:1900]}```"))

    @bot.hybrid_command(
        name="connect",
        description="Get the loadstring that connects an executor to this bridge.",
    )
    @app_commands.describe(
        host="Public host:port the phone should reach, e.g. 1.2.3.4:16384"
    )
    async def connect(ctx: commands.Context, host: str = "") -> None:
        await ctx.defer()
        if bot.config.mcp_token and not ctx.interaction:
            await ctx.send(view=v2_text(
                " Private connection", "Use the /connect slash command to receive the token privately."
            ))
            return
        try:
            text = await bot.pipeline.connector_script(host)
        except Exception:
            LOG.exception("connector command failed")
            await ctx.send(
                view=v2_text("Connect failed", "Check the host setting and bot logs.", RED)
            )
            return
        target = (
            ctx.send(view=v2_text(" Connect your executor (private)", f"```lua\n{text[:3900]}\n```"), ephemeral=False)
            if ctx.interaction
            else ctx.send(view=v2_text(" Connect your executor", f"```lua\n{text[:3900]}\n```"))
        )
        await target

    return bot


