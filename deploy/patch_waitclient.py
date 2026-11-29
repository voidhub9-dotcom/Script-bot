import sys

PATH = r"C:\Users\jonas\Documents\Default Project\scriptbot\pipeline.py"

src = open(PATH, encoding="utf-8").read()

old_sig = (
    "    async def _gather(\n"
    "        self, ref: roblox.GameRef, feature: str, warnings: list[str]\n"
    "    ) -> tuple[str, str]:"
)
assert src.count(old_sig) == 1, src.count(old_sig)

new_block = '''    async def _await_client(
        self,
        mcp: MCPClient,
        ref: roblox.GameRef,
        warnings: list[str],
        on_stage=None,
        wait: bool = True,
    ) -> bool:
        """Wait (JoinKeeper joins can take minutes) for an executor in the game."""
        tries = 18 if wait else 1
        for attempt in range(tries):
            attempt_warnings: list[str] = []
            if await self._select_client(mcp, ref, attempt_warnings):
                return True
            if attempt == tries - 1:
                warnings.extend(attempt_warnings)
                return False
            if on_stage is not None and attempt % 3 == 0:
                waited = attempt * 10
                if waited:
                    await on_stage(
                        "Waiting for the executor in %s... (%ss)"
                        % (ref.label(), waited)
                    )
                else:
                    await on_stage(
                        "Waiting for the executor in %s..." % ref.label()
                    )
            await asyncio.sleep(10)
        return False

    async def _gather(
        self,
        ref: roblox.GameRef,
        feature: str,
        warnings: list[str],
        on_stage=None,
        wait_for_client: bool = True,
    ) -> tuple[str, str]:'''

src = src.replace(old_sig, new_block, 1)

old_call = (
    "                if not await self._select_client(mcp, ref, warnings):\n"
    '                    return self._header(ref, feature), ""'
)
assert src.count(old_call) == 1, src.count(old_call)

new_call = (
    "                if not await self._await_client(\n"
    "                    mcp, ref, warnings, on_stage, wait_for_client\n"
    "                ):\n"
    "                    if wait_for_client:\n"
    '                        warnings.append("no executor connected to the requested game (waited ~3 min)")\n'
    '                    return self._header(ref, feature), ""'
)
src = src.replace(old_call, new_call, 1)

open(PATH, "w", encoding="utf-8", newline="").write(src)
print("patched ok")
