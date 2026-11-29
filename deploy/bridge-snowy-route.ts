import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import type { IncomingMessage, ServerResponse } from "http";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const LIBRARY_PATH = path.resolve(__dirname, "../../../snowy.luau");

export async function GET(_req: IncomingMessage, res: ServerResponse): Promise<void> {
    try {
        const source = await fs.readFile(LIBRARY_PATH, "utf8");
        res.writeHead(200, {
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "public, max-age=300",
        });
        res.end(source);
    } catch (error) {
        console.error("[snowy.luau] Failed to read library:", error);
        res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" });
        res.end("Snowy UI library unavailable from this host.");
    }
}
