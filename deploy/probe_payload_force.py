PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"
src = open(PATH, encoding="utf-8").read()

start_marker = "        numbers = []\n        for token in re.findall("
end_marker = "        place = numbers[0]"

start = src.find(start_marker)
assert start != -1, "start marker not found"
end = src.find(end_marker, start)
assert end != -1 and end > start, "end marker not found"

new_block = '''        # Only the JSON payload line is trustworthy: the bridge prints a
        # "[client=... job=<uuid>]" stamp whose digits would otherwise be read
        # as the place id. Place ids are 14+ digits, so they are parsed as
        # exact strings rather than through float.
        payload = text.strip().splitlines()[-1] if text.strip() else ""
        if payload.startswith("{"):
            payload = payload[1:]
            payload = re.sub(r",n=\\d+\\}$", "", payload).strip().strip('"')
        numbers = [int(tok) for tok in re.findall(r"\\d+", payload)]
        if not numbers:
            return None

'''

src = src[:start] + new_block + src[end:]
open(PATH, "w", encoding="utf-8", newline="").write(src)

check = open(PATH, encoding="utf-8").read()
print("payload parser present:", "payload = text.strip().splitlines()" in check)
