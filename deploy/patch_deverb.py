import re
import sys

DPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
SPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\store.py"
PPATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

dsrc = open(DPATH, encoding="utf-8").read()

# ---------------- 1. plain-language replacements ----------------
REPL = [
    ("FOOTER = \"made with 💖\"", "FOOTER = \"\""),
    ('"✨ Account default"', '"Account default"'),
    ('"🚀 DeepSeek Flash Slow"', '"DeepSeek Flash Slow"'),
    ('"⚡ DeepSeek Flash Fast"', '"DeepSeek Flash Fast"'),
    ('"💫 Muse Spark"', '"Muse Spark"'),
    ('"🌙 GPT Luna"', '"GPT Luna"'),
    ('"📚 Claude Haiku"', '"Claude Haiku"'),
    ('"☀️ Solar Pro"', '"Solar Pro"'),
    ('"🌱 Solar Mini"', '"Solar Mini"'),
    ('"🌩️ Nemotron Lightning"', '"Nemotron Lightning"'),
    ('"👻 Glyph Cluster"', '"Glyph Cluster"'),
    ('"💖 Working 💖"', '"Working"'),
    ('"🌸 Done 🌸"', '"Done"'),
    ('"🌸 Verification failed 🌸"', '"Verification failed"'),
    ('"🌸 Failed 🌸"', '"Failed"'),
    ('"🌸 Delivery failed 🌸"', '"Delivery failed"'),
    ('"🌸 Channel failed 🌸"', '"Channel failed"'),
    ('"🌸 Missing permission 🌸"', '"Missing permission"'),
    ('"🌸 Already working 🌸"', '"Already running"'),
    ('"🌸 Hold on 🌸"', '"Game not set"'),
    ('"🌸 Couldn\'t resolve that game 🌸"', '"Could not resolve that game"'),
    ('"🌸 Server only 🌸"', '"Server only"'),
    ('"🌸 Oops 🌸"', '"Wrong channel"'),
    ('"🌸 No session here 🌸"', '"No session here"'),
    ('"🌸 Nothing to work with 🌸"', '"Nothing to work with"'),
    ('"🌸 Nothing to verify 🌸"', '"Nothing to verify"'),
    ('"🌸 Nothing running 🌸"', '"Nothing running"'),
    ('"🌸 Game menu 🌸"', '"Game menu"'),
    ('"🌸 Script Menu 🌸"', '"Script menu"'),
    ('"{badge} - {kind}"', '"{badge} - {kind}"'),
    ('"## 🌸 Script Menu 🌸\\n{menu_markdown(pending)}\\n-# {FOOTER}"', '"## Script menu\\n{menu_markdown(pending)}"'),
    ('"🎮 Set game"', '"Set game"'),
    ('"✨ Generate"', '"Generate"'),
    ('"🛠️ Fix"', '"Fix"'),
    ('"🔄 Update"', '"Update"'),
    ('"✏️ Rewrite"', '"Rewrite"'),
    ('"✅ Re-verify"', '"Re-verify"'),
    ('"ℹ️ Info"', '"Info"'),
    ('"⏹ Stop"', '"Stop"'),
    ('"🎮 Pick a game"', '"Pick a game"'),
    ('"🤖 Choose a model…"', '"Choose a model"'),
    ('"🛠️ Fix it, bestie"', '"Describe the problem"'),
    ('"🔄 Update time"', '"Describe the update"'),
    ('"✏️ Fresh start"', '"Rewrite the script"'),
    ('"🧠 How the model thought"', '"Model reasoning"'),
    ('"Stopped by operator — safe to start again 💖"', '"Stopped by operator. Safe to start again."'),
    ('"Cancelled the running job. Tap Generate to start fresh 💖"', '"Cancelled the running job."'),
    ('"No active job here — safe to Generate 💖"', '"No active job here."'),
    ('"A run for this game is already in progress — watch the game channel 💖"', '"A run for this game is already in progress."'),
    ('"A run for this game is already in progress 💖"', '"A run for this game is already in progress."'),
    ('"Set a game first with **🎮 Set game** 💖"', '"Set a game first with **Set game**."'),
    ('"\\nTip: paste the Roblox game link or place ID instead of the name 💖"', '"\\nTip: paste the Roblox game link or place ID instead of the name."'),
    ('"Channel creation needs a server — run /menu in a server 💖"', '"Channel creation needs a server. Run /menu in a server."'),
    ('"・゚✧ place `{ref.place_id}` · model **{pending.get(\'model_label\') or \'✨ Account default\'}**\\n"', '"Place `{ref.place_id}` | model **{pending.get(\'model_label\') or \'Account default\'}**\\n"'),
    ('"Pick what to do, cutie 💅"', '"Choose an action."'),
    ('"🌸 {ref.label()} · place {ref.place_id} · scripts by Snowy menu 💖"', '"{ref.label()} | place {ref.place_id} | Snowy scripts"'),
    ('"🌸 {ref.name or \'Game menu\'} 🌸"', '"{ref.name or \'Game menu\'}"'),
    ('"Script v{session[\'current_version\']} posted below ✨"', '"Script v{session[\'current_version\']} posted."'),
    ('"{self.kind} v{session[\'current_version\']} posted below ✨"', '"{self.kind} v{session[\'current_version\']} posted."'),
    ('"Auto-built v{updated[\'current_version\']} — executor is in game ✨"', '"Auto-built v{updated[\'current_version\']}."'),
    ('"Run this inside a game channel 💖"', '"Run this inside a game channel."'),
    ('"Use /menu to start one 💖"', '"Use /menu to start one."'),
    ('"Generate a script first 💖"', '"Generate a script first."'),
    ('"・゚✧ Pick a game and I\'ll build and load-check a Snowy script for it.\\n\\n"', '"Pick a game and the bot will build and load-check a Snowy script for it.\\n\\n"'),
    ('"🎮 **Game:** {game}\\n"', '"**Game:** {game}\\n"'),
    ('"✨ **Feature:** {feature}\\n"', '"**Feature:** {feature}\\n"'),
    ('"🤖 **Model:** {model}\\n\\n"', '"**Model:** {model}\\n\\n"'),
    ('"① Tap **Set game** ② press **Generate** 💖"', '"1. **Set game**   2. **Generate**"'),
    ('"✅ Load checked"', '"Load checked"'),
    ('"⚠️ Unverified"', '"Unverified"'),
    ('"The startup check did not pass, so no script was delivered. 💔"', '"The startup check did not pass, so no script was delivered."'),
    ('f"🌸 {badge} — {kind} 🌸"', 'f"{badge} - {kind}"'),
    ('f"🌸 Failed — {kind} 🌸"', 'f"Failed - {kind}"'),
]

for old, new in REPL:
    if old in dsrc:
        dsrc = dsrc.replace(old, new)

# generic: strip any remaining emoji/pictographs from the source
EMOJI = re.compile(
    r'[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2460-\u24FF'
    r'\u25A0-\u27BF\u2B00-\u2BFF\uFE0F\u200D\u2022]'
)
dsrc = EMOJI.sub("", dsrc)

# tidy artifacts left behind
dsrc = dsrc.replace("##  Script Menu ", "## Script menu ")
dsrc = dsrc.replace("##   Script menu", "## Script menu")
dsrc = dsrc.replace("  \\n", "\\n")
dsrc = dsrc.replace("   - ", " - ")
dsrc = dsrc.replace("{title}\\n{description[:3800]}\\n-# {FOOTER}", "{title}\\n{description[:3800]}")
dsrc = re.sub(r"##\s+([A-Za-z])", r"## \1", dsrc)
dsrc = re.sub(r"([\"']) {2,}", r"\1", dsrc)

open(DPATH, "w", encoding="utf-8", newline="").write(dsrc)
print("discord strings cleaned")
