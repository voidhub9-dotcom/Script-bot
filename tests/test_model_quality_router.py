import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from config import Config
from llm import ChainedLLM, ProviderRateLimited
from model_router import ModelQualityRouter
from pipeline import Pipeline


class FakeClient:
    def __init__(self, name, response="good"):
        self.name = name
        self.model = name
        self.response = response
        self.last_provider = name
        self.last_model_actual = name
        self.calls = 0

    async def chat(self, messages, **kwargs):
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def run(coro):
    return asyncio.run(coro)


def test_qwen_is_only_default_model():
    config = Config()
    assert config.openrouter_model == "qwen/qwen3-coder-next"
    assert not config.openrouter_fallback_models


def test_single_model_tracks_roles():
    with TemporaryDirectory() as d:
        router = ModelQualityRouter(Path(d) / "quality.json")
        q = FakeClient("qwen")
        chain = ChainedLLM([q], quality_router=router)
        assert run(chain.chat([], role="generate", accept=lambda x: True)) == "good"
        from llm import ProviderContractError
        try:
            run(chain.chat([], role="repair", accept=lambda x: False))
            assert False, "expected contract rejection"
        except ProviderContractError:
            pass
        stats = router.summary()["qwen|qwen"]
        assert stats["generate"]["accepted"] == 1
        assert stats["repair"]["contract"] == 1


def test_router_chooses_quality_after_sufficient_samples():
    with TemporaryDirectory() as d:
        router = ModelQualityRouter(Path(d) / "quality.json")
        a, b = FakeClient("a"), FakeClient("b")
        for _ in range(7):
            router.record(a, "generate", "contract", 2)
            router.record(b, "generate", "accepted", 1)
        assert router.ordered_indices([a,b], "generate") == [1,0]
        # Separate role history; repair still starts at the configured primary.
        assert router.ordered_indices([a,b], "repair") == [0,1]


def test_rate_limit_uses_only_configured_backup():
    with TemporaryDirectory() as d:
        router = ModelQualityRouter(Path(d) / "quality.json")
        first = FakeClient("primary", ProviderRateLimited("429", 30))
        second = FakeClient("backup", "ok")
        chain = ChainedLLM([first, second], quality_router=router)
        assert run(chain.chat([], accept=lambda x: True)) == "ok"
        assert router.summary()["primary|primary"]["generate"]["rate_limited"] == 1
        assert router.summary()["backup|backup"]["generate"]["accepted"] == 1


def test_corrupt_history_fails_safe():
    with TemporaryDirectory() as d:
        path = Path(d) / "scores.json"
        path.write_text("invalid")
        router = ModelQualityRouter(path)
        assert router.ordered_indices([FakeClient("a")], "generate") == [0]
        router.record(FakeClient("a"), "repair", "accepted", 2)
        assert json.loads(path.read_text())["schema"] == 1


def test_dedicated_repair_model_is_opt_in_and_role_prioritized():
    from dataclasses import replace
    with TemporaryDirectory() as d:
        q = FakeClient('openrouter')
        q.model = 'qwen'
        repair = FakeClient('openrouter-repair:some-model')
        repair.model = 'some-model'
        router = ModelQualityRouter(Path(d) / 'quality.json')
        assert router.ordered_indices([q, repair], 'generate') == [0, 1]
        assert router.ordered_indices([q, repair], 'repair') == [1, 0]
        assert Config().openrouter_repair_model == ''
