PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

# Everything is public now: nothing is secret, and private replies made the
# flow look broken when the placeholder never resolved.
before = src.count("ephemeral=True")
src = src.replace("ephemeral=True", "ephemeral=False")
print("made public:", before)

# Set game: show the resolution steps in the channel instead of a silent wait.
old = '''        try:
            await interaction.response.defer(ephemeral=False)
        except discord.HTTPException:
            LOG.warning("set-game: interaction already expired")
            return'''
new = '''        try:
            await interaction.response.send_message(
                view=v2_text("Setting game", f"Resolving `{text}`…")
            )
        except discord.HTTPException:
            LOG.warning("set-game: interaction already expired")
            return'''
assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)

old_note = '''        note = (
            f"Game set to `{target.place_id}`." if target is not None
            else "Saved, but the game could not be resolved. Use the numeric place ID."
        )
        try:
            await interaction.followup.send(
                view=v2_text("Game set", note), ephemeral=False
            )
        except discord.HTTPException:
            LOG.warning("set-game: could not send confirmation")'''
new_note = '''        note = (
            f"Game set to `{target.place_id}`. Press **Generate** to build it."
            if target is not None
            else "Saved, but the game could not be resolved. Use the numeric place ID."
        )
        try:
            await interaction.edit_original_response(
                view=v2_text("Game set" if target is not None else "Game not resolved", note)
            )
        except discord.HTTPException:
            LOG.warning("set-game: could not update the status message")'''
assert src.count(old_note) == 1, src.count(old_note)
src = src.replace(old_note, new_note, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("set-game status is public and self-explaining")
