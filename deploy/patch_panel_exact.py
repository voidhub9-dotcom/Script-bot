PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\deploy\bridge-panel-route.ts"
src = open(PATH, encoding="utf-8").read()

# 1. exact channel id from the raw file text
old = '''        const data: unknown = JSON.parse(raw);
        if (data !== null && typeof data === "object") {
            return data as PanelSession;
        }
        return null;'''
new = '''        const data: unknown = JSON.parse(raw);
        if (data !== null && typeof data === "object") {
            const session = data as PanelSession;
            // Discord snowflakes exceed Number.MAX_SAFE_INTEGER; JSON.parse
            // rounds them, so pull the raw digits out of the text instead.
            const match = /"channel_id"\\s*:\\s*(\\d+)/.exec(raw);
            if (match) {
                session.channelIdRaw = match[1];
            }
            return session;
        }
        return null;'''
assert src.count(old) == 1, src.count(old)
src = src.replace(old, new, 1)

old_type = "    updated_at?: unknown;\n};"
new_type = "    updated_at?: unknown;\n    channelIdRaw?: string;\n};"
assert src.count(old_type) == 1
src = src.replace(old_type, new_type, 1)

old_id = '        channelId: String(best.channel_id ?? ""),'
new_id = ('        channelId: typeof best.channelIdRaw === "string"\n'
          '            ? best.channelIdRaw\n'
          '            : String(best.channel_id ?? ""),')
assert src.count(old_id) == 1
src = src.replace(old_id, new_id, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("panel patched")
