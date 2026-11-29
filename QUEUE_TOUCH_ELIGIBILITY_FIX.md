# Queue touch eligibility and disabled prompt diagnostics

The previous engine could choose a `CanCollide=true`, `CanTouch=false` display part as a queue pad, report reaching its center, and wait even though the part could not generate ordinary touch events. In the latest Sweep The Moon survey, every nearby 'Rejoin crew moon' prompt was disabled, and zero touch-enabled parts were observed nearby.

This patch requires `CanTouch=true` before presenting a floor part as a touch-based queue candidate (in both inventory and navigation). The absence of viable surfaces returns a clear diagnostic instead of another bogus activation attempt. It also detects the specific combination of disabled prompts and no touch-trigger candidate in the survey output.

This does NOT identify or activate an undiscovered queue mechanism. Some games require a GUI button, a separate touch surface beyond the scan radius, or a server-side condition. For those, a grounded client trace or observation during legitimate manual queue entry is needed. No unknown remotes are invoked.

Deploy: preserve your `.env`, back up your installed ScriptBot directory, replace the source from this ZIP in a maintenance window, restart only ScriptBot. Do not replace the already-working MCP/JoinKeeper services without reason. Roll back from your backup if necessary.

Local validation: 42 queue-focused tests pass; broader 275 tests executed with 3 import errors due to missing optional `discord.py`/`lupa`. Live Roblox execution not tested.
