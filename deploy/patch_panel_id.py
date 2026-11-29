import io

PATH = "/home/ubuntu/mcp-mobile/src/http/routes/api/panel.ts"
src = open(PATH, encoding="utf-8").read()

old = '''type PanelSession = {
    place_id?: unknown;
    game?: unknown;
    channel_id?: unknown;
    updated_at?: unknown;
};

function readJson(file: string): PanelSession | null {
    try {
        const raw = fs.readFileSync(file, "utf-8");
        const data: unknown = JSON.parse(raw);
        if (data !== null && typeof data === "object") {
            return data as PanelSession;
        }
        return null;
    } catch {
        return null;
    }
}'''
new = '''type PanelSession = {
    place_id?: unknown;
    game?: unknown;
    updated_at?: unknown;
    channelIdRaw?: string;
};

function readJson(file: string): PanelSession | null {
    try {
        const raw = fs.readFileSync(file, "utf-8");
        const data: unknown = JSON.parse(raw);
        if (data === null || typeof data !== "object") {
            return null;
        }
        const session = data as PanelSession;
        // Discord snowflakes exceed Number.MAX_SAFE_INTEGER: JSON.parse
        // rounds them, so extract the raw digits instead.
        const match = /"channel_id"\\s*:\\s*(\\d+)/.exec(raw);
        if (match) {
            session.channelIdRaw = match[1];
        }
        return session;
    } catch {
        return null;
    }
}'''
assert src.count(old) == 1
src = src.replace(old, new, 1)

old2 = '''        channelId: String(best.channel_id ?? ""),'''
new2 = '''        channelId: typeof best.channelIdRaw === "string" ? best.channelIdRaw : "",'''
assert src.count(old2) == 1
src = src.replace(old2, new2, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("patched")
