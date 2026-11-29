# Queue menu detection patch (2026-11-10)

Screenshot-grounded UI pattern: `START A MOON`, `YOUR MOON`, `1 SOLO`, `SLOT 1`, `CREATE`.

Changes in `auto_queue.py`:
- Read visible child `TextLabel`s under `ImageButton`s and `TextButton`s to avoid missing mobile-styled GUI labels.
- Require both menu headings to be visible in enabled `ScreenGui`s before using the staged selector.
- When uniquely identifiable, attempt `SOLO` -> `SLOT 1` -> `CREATE` in order, without generating or invoking arbitrary remotes.
- Refuse ambiguity and unsupported GUI input. The game's actual PlaceId transition remains the only success signal.

This is a best-effort UI activation patch, not proof of completed matchmaking. It does not make an invisible menu appear, discover unseen server-side logic, or bypass executor restrictions on GUI input.

Deploy to staging first. Keep your known-good ZIP and `.env` as backup. Replace changed Python files only after testing; restart service during an idle window. Verify UGPhone bridge reattaches after the game's own teleport.
