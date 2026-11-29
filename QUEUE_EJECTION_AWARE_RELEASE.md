# Queue navigation diagnostics: ejection-aware patch

This patch addresses the log `attempts=3; reached=1; UI options=0; last horizontal distance=40 studs; elapsed=69s`. The old code counted any previous pad arrival while reporting only the final pad's distance, leading to the false summary that the currently selected pad was reached.

Changes: preserve per-attempt arrival and distance, detect character drift off a pad during matchmaking, report ejection/left-pad count in a backwards-compatible diagnostic format, and disambiguate previous successful arrival from the final pad failing. The existing limited retries, Qwen pad suggestion, Roblox server-controlled teleport verification and public-only queue UI controls are unchanged.

This is NOT proof of successful queue activation on UGPhone. A game can require a world-space prompt, selection widget, physical touch registration, party size or server-side checks not visible to this scanner. Test on a staging installation, preserve .env, and only adopt when a real same-universe teleport is observed. Do not delete your existing JoinKeeper or MCP bridge components.
