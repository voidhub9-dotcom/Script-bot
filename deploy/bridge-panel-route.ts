import fs from "node:fs";
import path from "node:path";
import type { IncomingMessage, ServerResponse } from "http";

const CANDIDATE_DIRS = [
    process.env.SCRIPTBOT_DATA,
    "/home/ubuntu/scriptbot2/data",
    path.join(process.cwd(), "scriptbot-data"),
].filter((d): d is string => typeof d === "string" && d.length > 0);

type PanelSession = {
    place_id?: unknown;
    universe_id?: unknown;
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
}

function positiveId(value: unknown): number | null {
    const n = Number(value);
    return Number.isSafeInteger(n) && n > 0 ? n : null;
}

function send(res: ServerResponse, payload: object): void {
    res.writeHead(200, {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
        "Expires": "0",
    });
    res.end(JSON.stringify(payload));
}

export async function GET(_req: IncomingMessage, res: ServerResponse): Promise<void> {
    // Explicit operator selection takes priority over session timestamps.
    for (const dir of CANDIDATE_DIRS) {
        const selected = readJson(path.join(dir, "selected-game.json")) as (
            PanelSession & { placeId?: unknown; universeId?: unknown;
                channelId?: unknown; updatedAt?: unknown; requestId?: unknown }
        ) | null;
        const id = positiveId(selected?.placeId);
        if (id !== null && selected !== null) {
            const requestId = String(selected.requestId ?? "");
            const presence = readJson(path.join(dir, "game-presence.json")) as (
                PanelSession & { placeId?: unknown; requestId?: unknown;
                    connected?: unknown; observedAt?: unknown;
                    observedPlaceIds?: unknown }
            ) | null;
            const observed = Date.parse(String(presence?.observedAt ?? ""));
            const fresh = Number.isFinite(observed) &&
                observed <= Date.now() + 15_000 && Date.now() - observed < 90_000;
            // JoinKeeper's existing binary only understands {ok, placeId}.
            // Return ok=false once the correct live executor is observed,
            // so it won't relaunch the same game on its cooldown timer.
            if (requestId && presence?.requestId === requestId &&
                positiveId(presence.placeId) === id &&
                presence.connected === true && fresh) {
                send(res, {
                    ok: false, reason: "already-connected",
                    placeId: id, requestId,
                    source: "live-executor-confirmation",
                });
                return;
            }
            send(res, {
                ok: true, placeId: id,
                universeId: positiveId(selected.universeId),
                game: typeof selected.game === "string" ? selected.game : "",
                channelId: String(selected.channelId ?? ""),
                updatedAt: selected.updatedAt ?? "",
                requestId,
                source: "explicit-selection",
            });
            return;
        }
    }
    // Do not silently select an arbitrary old session after a reboot.
    // An explicit Discord request must always establish the active target.
    send(res, {
        ok: false,
        reason: "no game explicitly selected — use /menu in Discord",
    });
}
