import io

PATH = "/home/ubuntu/mcp-mobile/src/http/routes/api/panel.ts"
src = open(PATH, encoding="utf-8").read()

old_type = """type PanelSession = {
    place_id?: unknown;
    game?: unknown;
    updated_at?: unknown;
    channelIdRaw?: string;
};"""
new_type = """type PanelSession = {
    place_id?: unknown;
    universe_id?: unknown;
    game?: unknown;
    updated_at?: unknown;
    channelIdRaw?: string;
};"""
assert src.count(old_type) == 1, "type block"
src = src.replace(old_type, new_type, 1)

old_resp = """    res.end(JSON.stringify({
        ok: true,
        placeId: Number(best.place_id),
        game: typeof best.game === "string" ? best.game : "",
        channelId: typeof best.channelIdRaw === "string" ? best.channelIdRaw : "",
        updatedAt: bestAt,
        source: "most-recent-session",
    }));"""
new_resp = """    res.end(JSON.stringify({
        ok: true,
        placeId: Number(best.place_id),
        universeId: typeof best.universe_id === "number" ? best.universe_id : null,
        game: typeof best.game === "string" ? best.game : "",
        channelId: typeof best.channelIdRaw === "string" ? best.channelIdRaw : "",
        updatedAt: bestAt,
        source: "most-recent-session",
    }));"""
assert src.count(old_resp) == 1, "resp block"
src = src.replace(old_resp, new_resp, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("patched")
