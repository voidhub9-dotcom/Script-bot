PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\discord_app.py"
src = open(PATH, encoding="utf-8").read()

# 1. stop posting inline code
old_call = "    await post_code(target, result.script, filename)\n"
assert src.count(old_call) == 1, src.count(old_call)
src = src.replace(old_call, "", 1)

# 2. remove the helpers so nothing keeps sending chat messages
start = src.find("CODE_CHUNK = 1800")
end = src.find("async def post_script(", start)
assert start != -1 and end != -1, (start, end)
src = src[:start] + src[end:]

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("inline code posting removed; file attachment only")
