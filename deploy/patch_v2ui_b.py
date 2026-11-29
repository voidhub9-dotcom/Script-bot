import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()
patches = []

# ---------- class header -> LayoutView with button row ----------
patches.append((
    '''class ChannelMenuView(discord.ui.View):
    def __init__(self, bot: ScriptBot) -> None:
        super().__init__(timeout=None)
        self.bot = bot
''',
    '''class ChannelMenuView(discord.ui.LayoutView):
    """Components-V2 persistent channel menu: one row of action buttons."""

    def __init__(self, bot: ScriptBot) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        row = discord.ui.ActionRow()
        for label, style, custom_id, handler in (
            ("🛠️ Fix", discord.ButtonStyle.primary, "scriptbot:fix", self.fix),
            ("🔄 Update", discord.ButtonStyle.secondary, "scriptbot:update", self.update),
            ("✏️ Rewrite", discord.ButtonStyle.secondary, "scriptbot:rewrite", self.rewrite),
            ("✅ Re-verify", discord.ButtonStyle.success, "scriptbot:reverify", self.reverify),
            ("ℹ️ Info", discord.ButtonStyle.secondary, "scriptbot:info", self.info),
        ):
            button = discord.ui.Button(label=label, style=style, custom_id=custom_id)
            button.callback = handler
            row.add_item(button)
        box = discord.ui.Container(accent_colour=PINK)
        box.add_item(
            discord.ui.TextDisplay(f"## 🌸 Game menu 🌸\\nPick what to do, cutie 💅\\n-# {FOOTER}")
        )
        box.add_item(row)
        self.add_item(box)
''',
))

# ---------- 5 methods: drop decorator, drop item param ----------
for label, name in [
    ("🛠️ Fix", "fix"),
    ("🔄 Update", "update"),
    ("✏️ Rewrite", "rewrite"),
    ("✅ Re-verify", "reverify"),
    ("ℹ️ Info", "info"),
]:
    patches.append((
        f'''    @discord.ui.button(label="{label}",''',
        f'''    # V2 button "{label}" wired in __init__''',
    ))

for name in ["fix", "update", "rewrite", "reverify", "info"]:
    patches.append((
        f'''    async def {name}(self, interaction: discord.Interaction, _: discord.ui.Button) -> None:''',
        f'''    async def {name}(self, interaction: discord.Interaction) -> None:''',
    ))

for i, (old, new) in enumerate(patches):
    count = src.count(old)
    if count != 1:
        print(f"patch {i}: found {count}x, ABORT")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print(f"patch {i}: ok")

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("stage 2 written")
