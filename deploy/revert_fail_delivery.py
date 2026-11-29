import os

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

# Undo the "deliver a broken file" behaviour: a failed check must not ship.
src = src.replace(
    '''        await _deliver_fallback(channel, exc, "generate", 1)
        return False''',
    '''        try:
            await channel.send(view=failure_view("generate", exc.log))
        except discord.HTTPException:
            pass
        return False''',
)
src = src.replace(
    '''            await _deliver_fallback(channel, exc, "generate", 1)
            return''',
    '''            try:
                await channel.send(view=failure_view("generate", exc.log))
            except discord.HTTPException:
                pass
            return''',
)

# remove the helper entirely
start = src.find("async def _deliver_fallback(")
if start != -1:
    end = src.find("async def deliver_unverified(", start)
    if end == -1:
        end = src.find("async def post_script(", start)
    src = src[:start] + src[end:]

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("failure delivery removed; calls left:", src.count("_deliver_fallback("))
