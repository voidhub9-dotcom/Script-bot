import re
import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()


def sub(old, new, label, count=1):
    global src
    got = src.count(old)
    if got != count:
        print(f"ABORT {label}: found {got}x")
        sys.exit(1)
    src = src.replace(old, new, 1)
    print("ok", label)


# 1. menu text: drop the model line (the model is fixed by config now)
sub(
    '''    model = pending.get("model_label") or "Account default"
    return (
        "Pick a game and the bot will build and load-check a Snowy script for it.\\n\\n"
        f"**Game:** {game}\\n"
        f"**Feature:** {feature}\\n"
        f"**Model:** {model}\\n\\n"
        "1. **Set game**   2. **Generate**"
    )''',
    '''    return (
        "Pick a game and the bot will build and load-check a Snowy script for it.\\n\\n"
        f"**Game:** {game}\\n"
        f"**Feature:** {feature}\\n\\n"
        "1. **Set game**   2. **Generate**"
    )''',
    "menu/text",
)

# 2. menu view: no select row at all
sub(
    '''        box.add_item(row)
        if bot.config.freebuff_cli:
            sel_row = discord.ui.ActionRow()
            sel_row.add_item(ModelSelect(bot))
            box.add_item(sel_row)
        self.add_item(box)''',
    '''        box.add_item(row)
        self.add_item(box)''',
    "menu/no-select",
)

# 3. remove the ModelSelect class entirely
start = src.find("class ModelSelect(discord.ui.Select):")
if start != -1:
    end = src.find("class MenuView(", start)
    if end == -1:
        print("ABORT: could not find MenuView after ModelSelect")
        sys.exit(1)
    src = src[:start] + src[end:]
    print("ok removed ModelSelect")
else:
    print("note: ModelSelect already absent")

# 4. remove the option table
start = src.find("MODEL_OPTIONS: list[tuple[str, str, str]] = [")
if start != -1:
    end = src.find("]\n", src.find("]", start)) + 2
    # find the closing bracket of the literal robustly
    depth = 0
    idx = src.find("[", start)
    for pos in range(idx, len(src)):
        ch = src[pos]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                end = pos + 1
                break
    src = src[:start] + src[end:].lstrip("\n")
    print("ok removed MODEL_OPTIONS")
else:
    print("note: MODEL_OPTIONS already absent")

# 5. channel menu header: no model label
sub(
    '''                    f"Place `{ref.place_id}` | model **{pending.get('model_label') or 'Account default'}**\\n"''',
    '''                    f"Place `{ref.place_id}`\\n"''',
    "channel/header",
)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("dropdown removed")
