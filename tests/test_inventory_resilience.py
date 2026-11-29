"""Offline bridge tests for page timeout and persisted inventory safety."""
import asyncio
import json
from types import SimpleNamespace

from config import Config
from game_intelligence import MARKER, store_snapshot, load_snapshot
from pipeline import Pipeline
from roblox import GameRef


def packet(page, nonce, *, total=64, complete=True, job='server-one'):
    count = min(4, total - 4 * page)
    records = [{'class': 'RemoteEvent', 'name': f'R{i}', 'path': f'ReplicatedStorage.R{i}'}
               for i in range(page * 4, page * 4 + count)]
    done = (page * 4 + count >= total)
    metadata = dict(placeId=123, gameId=456, page=page, scanId=nonce,
                    jobId=job, count=count, total=total, visited=100,
                    scanTruncated=not complete, complete=done and complete,
                    done=done)
    strings = [MARKER + json.dumps(metadata)] + ['SB_INTEL_ITEM:' + json.dumps(r) for r in records]
    return '{' + ','.join(json.dumps(v) for v in strings) + f',n={len(strings)}' + '}'


class FakeBridge:
    def __init__(self, fail_once=None, fail_always=None, change_job=None):
        self.calls = {}
        self.fail_once = fail_once
        self.fail_always = fail_always
        self.change_job = change_job

    def find_tool(self, *args): return 'get-data-by-code'
    def arg_key(self, *args): return 'code'

    async def call_tool(self, tool, args):
        import re
        src = args['code']
        page = int(re.search(r'local page = (\d+)', src).group(1))
        nonce = re.search(r"local scanId = '([^']+)'", src).group(1)
        self.calls[page] = self.calls.get(page, 0) + 1
        if self.fail_always == page or (self.fail_once == page and self.calls[page] == 1):
            raise asyncio.TimeoutError()
        return packet(page, nonce, job=('other-server' if page == self.change_job else 'server-one'))


def test_transient_last_page_recovers(tmp_path):
    async def scenario():
        pipe = Pipeline(Config(data_dir=str(tmp_path)), object())
        bridge = FakeBridge(fail_once=15)
        warnings = []
        result = await pipe._game_intelligence(bridge, GameRef(123), warnings)
        assert result and result['complete']
        assert len(result['records']) == 64
        assert bridge.calls[15] == 2
        assert not warnings
    asyncio.run(scenario())


def test_permanent_failed_page_preserves_saved_complete_snapshot(tmp_path):
    previous = [{'class': 'RemoteEvent', 'name': 'Original', 'path': 'ReplicatedStorage.Original'}]
    store_snapshot(str(tmp_path), 123, previous, True, scan_id='older', job_id='older-server')
    async def scenario():
        pipe = Pipeline(Config(data_dir=str(tmp_path)), object())
        warnings = []
        bridge = FakeBridge(fail_always=15)
        result = await pipe._game_intelligence(bridge, GameRef(123), warnings)
        assert result is None
        assert bridge.calls[15] == 3
        assert 'page 15' in ' '.join(warnings)
        assert load_snapshot(str(tmp_path), 123)['records'] == previous
    asyncio.run(scenario())


def test_server_change_stops_without_splicing_pages(tmp_path):
    async def scenario():
        pipe = Pipeline(Config(data_dir=str(tmp_path)), object())
        warnings = []
        bridge = FakeBridge(change_job=5)
        assert await pipe._game_intelligence(bridge, GameRef(123), warnings) is None
        assert bridge.calls[5] == 1
        assert 'identity' in ' '.join(warnings)
        assert load_snapshot(str(tmp_path), 123) is None
    asyncio.run(scenario())


def test_concurrent_scans_serialize(tmp_path):
    async def scenario():
        pipe = Pipeline(Config(data_dir=str(tmp_path)), object())
        bridge = FakeBridge()
        one, two = await asyncio.gather(
            pipe._game_intelligence(bridge, GameRef(123), []),
            pipe._game_intelligence(bridge, GameRef(123), []))
        assert one and two and one['complete'] and two['complete']
        assert bridge.calls[15] == 2
    asyncio.run(scenario())
