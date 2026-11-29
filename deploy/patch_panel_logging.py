PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\deploy\bridge-panel-route.ts"
src = open(PATH, encoding="utf-8").read()

old_sig = "export async function GET(_req: IncomingMessage, res: ServerResponse): Promise<void> {\n    // Explicit operator selection takes priority over session timestamps."
new_sig = '''export async function GET(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const ua = String(req.headers["user-agent"] ?? "-").slice(0, 60);
    console.error(`[panel] GET ua="${ua}" at ${new Date().toISOString()}`);
    // Explicit operator selection takes priority over session timestamps.'''
assert src.count(old_sig) == 1
src = src.replace(old_sig, new_sig, 1)

# log the resolved payload too
old_send = "function send(res: ServerResponse, payload: object): void {"
new_send = '''function send(res: ServerResponse, payload: object): void {
    try {
        const p = payload as Record<string, unknown>;
        console.error(
            `[panel] -> ok=${String(p.ok)} placeId=${String(p.placeId ?? "-")} ` +
            `universeId=${String(p.universeId ?? "-")} source=${String(p.source ?? p.reason ?? "-")}`
        );
    } catch {
        /* logging must never break the response */
    }'''
assert src.count(old_send) == 1
src = src.replace(old_send, new_send, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("panel logging added")
