from __future__ import annotations

import pytest

from app.core.orchestrator import LLMOrchestrator


class DummyOrchestrator(LLMOrchestrator):
    def __init__(self, responses: list[dict]):
        super().__init__(api_key="k", model="m", tool_list=[], base_url="https://example.com")
        self._responses = list(responses)

    async def _chat_completion(self, messages: list[dict]) -> dict:
        return self._responses.pop(0)


@pytest.mark.asyncio
async def test_orchestrator_fallbacks_when_content_is_empty():
    orch = DummyOrchestrator([{"role": "assistant", "content": ""}])
    out = await orch.run(1, "hello")
    assert out == "I can't do that right now."


@pytest.mark.asyncio
async def test_orchestrator_fallbacks_when_content_is_only_think():
    orch = DummyOrchestrator([{"role": "assistant", "content": "<think>internal only</think>"}])
    out = await orch.run(1, "hello")
    assert out == "I can't do that right now."


@pytest.mark.asyncio
async def test_orchestrator_returns_visible_content_after_think_stripping():
    orch = DummyOrchestrator([{"role": "assistant", "content": "<think>t</think>OK"}])
    out = await orch.run(1, "hello")
    assert out == "OK"
