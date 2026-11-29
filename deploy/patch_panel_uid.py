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
assert src.count(old_type) == 1
src = src.replace(old_type, new_type, 1)

old_num = """function toFiniteNumber(value: unknown): number | null {"""
if src.count(old_num) == 0:
    old_anchor = """        channelId: typeof best.channelIdRaw === "string" ? best.channelIdRaw : "",
"""
    assert src.count(old_anchor) == 1, src.count(old_anchor)
    new_anchor = """        channelId: typeof best.channelIdRaw === "string" ? best.channelIdRaw : "",
        universeId: toFiniteNumber(best.universe_id),
"""
    src = src.replace(old_anchor, new_anchor, 1)
    helper = """
function toFiniteNumber(value: unknown): number | null {
    const n = typeof value === "number" ? value : Number(value);
    if (!Number.isFinite(n) || n <= 0) {
        return null;
    }
    return Math.trunc(n);
}

"""
    anchor2 = "export async function GET("
    assert src.count(anchor2) == 1
    src = src.replace(anchor2, helper.strip() + "\n\n" + anchor2, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("patched")
