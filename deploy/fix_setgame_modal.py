PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

old_start = src.find("    async def on_submit(self, interaction: discord.Interaction) -> None:\n        pending = self.bot.pending.setdefault(interaction.user.id, {})\n        pending[\"game\"] = str(self.game_input.value).strip()")
assert old_start != -1
old_end = src.find("class MenuView(", old_start)
assert old_end != -1

new = '''    async def on_submit(self, interaction: discord.Interaction) -> None:
        pending = self.bot.pending.setdefault(interaction.user.id, {})
        text = str(self.game_input.value).strip()
        pending["game"] = text
        pending["feature"] = str(self.feature_input.value or "").strip()

        # Modal interactions die after 3 seconds, so acknowledge immediately and
        # do the Roblox lookup afterwards. Numeric place IDs skip the network
        # entirely (the API is often blocked from the VPS).
        try:
            await interaction.response.defer(thinking=True, ephemeral=True)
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
            f"Game set to `{target.place_id}`." if target is not None
            else "Saved, but the game could not be resolved. Use the numeric place ID."
        )
        try:
            await interaction.followup.send(
                view=v2_text("Game set", note), ephemeral=True
            )
        except discord.HTTPException:
            LOG.warning("set-game: could not send confirmation")


'''

src = src[:old_start] + new + src[old_end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)
print("GameModal.on_submit rewritten")
