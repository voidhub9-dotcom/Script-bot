import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import discord

from config import Config, load_env


def _blob(message: discord.Message) -> str:
    parts = [message.content or ""]
    for embed in message.embeds:
        parts.append(embed.title or "")
        parts.append(embed.description or "")
    for comp in message.components:
        try:
            parts.append(json.dumps(comp.to_dict(), default=str))
        except Exception:
            parts.append(repr(comp)[:500])
    return "\n".join(parts)


async def run() -> None:
    load_env(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    config = Config.from_env()
    intents = discord.Intents.default()
    client = discord.Client(intents=intents)
    await client.login(config.discord_token)
    try:
        from discord_app import v2_text

        sessions_dir = os.path.join(config.data_dir, "sessions")
        try:
            names = sorted(os.listdir(sessions_dir))
        except OSError:
            names = []
        for name in names:
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(sessions_dir, name), encoding="utf-8") as handle:
                    session = json.load(handle)
            except (OSError, ValueError):
                continue
            channel_id = session.get("channel_id")
            if not channel_id:
                continue
            try:
                channel = await client.fetch_channel(int(channel_id))
            except Exception as exc:
                print(f"channel {channel_id}: fetch failed {type(exc).__name__}")
                continue
            fixed = False
            try:
                async for message in channel.history(limit=20):
                    if message.author != client.user:
                        continue
                    blob = _blob(message)
                    if "Working" in blob and "Stopped by operator" not in blob:
                        try:
                            await message.edit(
                                view=v2_text(
                                    "⏹ Stopped",
                                    "Stopped by operator — safe to start again.",
                                )
                            )
                            fixed = True
                            print(f"channel {channel_id}: marked stopped on {message.id}")
                            break
                        except Exception as exc:
                            print(f"channel {channel_id}: edit failed {type(exc).__name__}")
            except Exception as exc:
                print(f"channel {channel_id}: history failed {type(exc).__name__}")
            if not fixed:
                print(f"channel {channel_id}: nothing to fix")
    finally:
        await client.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
