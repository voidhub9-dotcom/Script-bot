import unittest
from unittest.mock import AsyncMock, MagicMock
from pipeline import Pipeline
from config import Config

class SnowyBaselineTests(unittest.IsolatedAsyncioTestCase):
    async def state(self, answer):
        pipe = Pipeline(Config(), llm=object())
        mcp = MagicMock()
        mcp.find_tool.return_value = 'get-data-by-code'
        mcp.arg_key.return_value = 'code'
        mcp.call_tool = AsyncMock(return_value=answer)
        return await pipe._snowy_state(mcp)

    async def test_wrapped_nil(self):
        self.assertIs(await self.state('Result: "SB_SNOWY_STATE:nil"'), False)

    async def test_wrapped_hook(self):
        self.assertIs(await self.state('{"result":"SB_SNOWY_STATE:function"}'), True)

    async def test_unknown_not_treated_as_clean(self):
        self.assertIsNone(await self.state('ERROR: no client connected'))

    async def test_raw_backward_compatibility(self):
        self.assertIs(await self.state('nil'), False)
