import re
import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"

src = open(PATH, encoding="utf-8").read()

rules = [
    ("embed=embed(", "view=v2_text("),
    ("embed=result_embed(", "view=result_view("),
    ("embed=failure_embed(", "view=failure_view("),
    (".edit(embed=", ".edit(view="),
    ("ctx.send(embed=", "ctx.send(view="),
    ("follow.send(embed=", "follow.send(view="),
    ("await channel.send(embed=", "await channel.send(view="),
    ("interaction.response.send_message(embed=", "interaction.response.send_message(view="),
    ("interaction.response.edit_message(embed=", "interaction.response.edit_message(view="),
    ("target.send(\n        embed=", "target.send(\n        view="),
]

for old, new in rules:
    n = src.count(old)
    src = src.replace(old, new)
    print(f"{old!r:55} x{n}")

open(PATH, "w", encoding="utf-8", newline="").write(src)

leftovers = [l for l in src.splitlines() if "embed=" in l or "menu_embed(" in l or "result_embed(" in l or "failure_embed(" in l or re.search(r"(?<![_a-zA-Z])embed\(", l)]
print("leftover lines:", len(leftovers))
for line in leftovers[:15]:
    print("  ", line.strip()[:110])
