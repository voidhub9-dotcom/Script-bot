import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()
patches = []

# ---------- 1. builders: Embed -> LayoutView ----------
old_builders = '''def embed(title: str, description: str, color: int = PINK) -> discord.Embed:
    embed_obj = discord.Embed(title=title, description=description[:4000], color=color)
    embed_obj.set_footer(text=FOOTER)
    return embed_obj


def menu_embed(pending: dict) -> discord.Embed:
    game = discord.utils.escape_markdown(str(pending.get("game") or "_not set_"))
    feature = discord.utils.escape_markdown(str(pending.get("feature") or "_general utility_"))
    model = pending.get("model_label") or "✨ Account default"
    return embed(
        "🌸 Script Menu 🌸",
        "・゚✧ Pick a game and I'll build and load-check a Snowy script for it.\\n\\n"
        f"🎮 **Game:** {game}\\n"
        f"✨ **Feature:** {feature}\\n"
        f"🤖 **Model:** {model}\\n\\n"
        "① Tap **Set game** ② press **Generate** 💖",
    )


def result_embed(result: Result, kind: str) -> discord.Embed:'''
new_builders = '''def v2_text(title: str, description: str, color: int = PINK) -> discord.ui.LayoutView:
    """Components-V2 replacement for the old embed helper."""
    box = discord.ui.Container(accent_colour=color)
    box.add_item(discord.ui.TextDisplay(f"## {title}\\n{description[:3800]}\\n-# {FOOTER}"))
    view = discord.ui.LayoutView()
    view.add_item(box)
    return view


def menu_markdown(pending: dict) -> str:
    game = discord.utils.escape_markdown(str(pending.get("game") or "_not set_"))
    feature = discord.utils.escape_markdown(str(pending.get("feature") or "_general utility_"))
    model = pending.get("model_label") or "✨ Account default"
    return (
        "・゚✧ Pick a game and I'll build and load-check a Snowy script for it.\\n\\n"
        f"🎮 **Game:** {game}\\n"
        f"✨ **Feature:** {feature}\\n"
        f"🤖 **Model:** {model}\\n\\n"
        "① Tap **Set game** ② press **Generate** 💖"
    )


def result_view(result: Result, kind: str) -> discord.ui.LayoutView:'''
patches.append((old_builders, new_builders))

# ---------- 2. result body: keep lines, change return ----------
patches.append((
    '''    color = GREEN if result.verified else RED
    return embed(f"🌸 {badge} — {kind} 🌸", "\\n".join(lines)[:4000], color)


def failure_embed(kind: str, log: list[str]) -> discord.Embed:
    lines = ["The startup check did not pass, so no script was delivered. 💔", ""]
    lines.extend(f"· {line}"[:220] for line in log[-12:])
    return embed(f"🌸 Failed — {kind} 🌸", "\\n".join(lines)[:4000], RED)''',
    '''    color = GREEN if result.verified else RED
    return v2_text(f"🌸 {badge} — {kind} 🌸", "\\n".join(lines)[:4000], color)


def failure_view(kind: str, log: list[str]) -> discord.ui.LayoutView:
    lines = ["The startup check did not pass, so no script was delivered. 💔", ""]
    lines.extend(f"· {line}"[:220] for line in log[-12:])
    return v2_text(f"🌸 Failed — {kind} 🌸", "\\n".join(lines)[:4000], RED)''',
))

# ---------- 3. post_script + _safe_edit ----------
patches.append((
    '''async def post_script(target, result: Result, kind: str, version: int = 1) -> None:
    await target.send(
        embed=result_embed(result, kind),''',
    '''async def post_script(target, result: Result, kind: str, version: int = 1) -> None:
    await target.send(
        view=result_view(result, kind),''',
))
patches.append((
    '''    try:
        await message.edit(embed=embed(title, description[:4000]))''',
    '''    try:
        await message.edit(view=v2_text(title, description[:4000]))''',
))

# ---------- 4. GameModal submit (unique via preceding lines) ----------
patches.append((
    '''        pending["game"] = str(self.game_input.value).strip()
        pending["feature"] = str(self.feature_input.value or "").strip()
        await interaction.response.edit_message(embed=menu_embed(pending), view=MenuView(self.bot))''',
    '''        pending["game"] = str(self.game_input.value).strip()
        pending["feature"] = str(self.feature_input.value or "").strip()
        await interaction.response.edit_message(view=MenuView(self.bot, pending))''',
))

# ---------- 5. ModelSelect callback edit ----------
patches.append((
    '''        await interaction.response.edit_message(embed=menu_embed(pending), view=MenuView(self.bot))


class MenuView(discord.ui.View):
    def __init__(self, bot: ScriptBot) -> None:
        super().__init__(timeout=600)
        self.bot = bot
        if bot.config.freebuff_cli:
            self.add_item(ModelSelect(bot))

    @discord.ui.button(label="🎮 Set game", style=discord.ButtonStyle.primary, custom_id="scriptbot:setgame")
    async def set_game(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        await interaction.response.send_modal(GameModal(self.bot))

    @discord.ui.button(label="✨ Generate", style=discord.ButtonStyle.success, custom_id="scriptbot:generate")
    async def generate(
        self, interaction: discord.Interaction, _: discord.ui.Button
    ) -> None:
        bot = self.bot''',
    '''        await interaction.response.edit_message(view=MenuView(self.bot, pending))


class MenuView(discord.ui.LayoutView):
    """Components-V2 menu: text + buttons + model select in one container."""

    def __init__(self, bot: ScriptBot, pending: dict) -> None:
        super().__init__(timeout=600)
        self.bot = bot
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(
            discord.ui.TextDisplay(f"## 🌸 Script Menu 🌸\\n{menu_markdown(pending)}\\n-# {FOOTER}")
        )
        row = discord.ui.ActionRow()
        set_btn = discord.ui.Button(
            label="🎮 Set game",
            style=discord.ButtonStyle.primary,
            custom_id="scriptbot:setgame",
        )
        set_btn.callback = self._on_set_game
        gen_btn = discord.ui.Button(
            label="✨ Generate",
            style=discord.ButtonStyle.success,
            custom_id="scriptbot:generate",
        )
        gen_btn.callback = self._on_generate
        row.add_item(set_btn)
        row.add_item(gen_btn)
        box.add_item(row)
        if bot.config.freebuff_cli:
            sel_row = discord.ui.ActionRow()
            sel_row.add_item(ModelSelect(bot))
            box.add_item(sel_row)
        self.add_item(box)

    async def _on_set_game(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(GameModal(self.bot))

    async def _on_generate(self, interaction: discord.Interaction) -> None:
        bot = self.bot''',
))

# ---------- 6. /menu send (single line) ----------
patches.append((
    '''await ctx.send(embed=menu_embed(pending), view=MenuView(bot), ephemeral=False)''',
    '''await ctx.send(view=MenuView(bot, pending), ephemeral=False)''',
))

for i, (old, new) in enumerate(patches):
    count = src.count(old)
    if count != 1:
        print(f"patch {i}: found {count}x, ABORT")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print(f"patch {i}: ok")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("stage 1 written")
