# Opt-in deterministic module shell

The normal generation path still produces a complete Lua file. This module builder is implemented and simulated, but is not connected to Discord's default generation flow pending live acceptance.

```python
from snowy_shell import FeatureModule, assemble

lua = assemble(123, "Example", [
    FeatureModule(
        "show_place", "Show current place",
        "return {run=function(ctx) print(game.PlaceId) end}"
    )
])
```

Use the real selected place ID. Each module is at most 6,000 UTF-8 bytes and returns a table with a `run(ctx)` function and optional `stop()` function. The builder accepts at most five modules and creates the controls itself, with an untested label. Module factories must not perform actions when constructed.

- `ctx:every(seconds, callback)` schedules repeat work at intervals from 0.1 to 60 seconds; the shell owns cancellation. The first invocation occurs after the interval.
- `ctx:track(signal, callback)` tracks a connection and disconnects it during cancellation/unload.
- Re-running a module cancels its previous work. Callback errors cancel that module. Unload stops all modules and destroys the window; initialization failure cleans up.
- Direct unmanaged repeat/task/coroutine/connection construction and module-created Snowy controls are rejected by the conservative source check.

This interface is for small reviewed modules. It is not a sandbox, comprehensive Lua analyzer or evidence source. Do not insert arbitrary code and treat acceptance by the assembler as proof of safety or functionality. Remote actions still need exact evidence, semantics review and controlled per-feature tests. The fetched Snowy library remains an external mutable dependency.
