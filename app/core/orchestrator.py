from __future__ import annotations

import json
import logging
import re

import httpx

from app.core import tools
from app.core.system_prompt import SYSTEM_PROMPT

logger = logging.getLogger(__name__)


def strip_think_tags(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()


class LLMOrchestrator:
    def __init__(self, api_key: str, model: str, tool_list: list[dict], base_url: str):
        self._api_key = api_key
        self._model = model
        self._tool_list = tool_list
        self._base_url = base_url.rstrip("/")

    async def run(self, chat_id: int, user_text: str) -> str:
        fallback_reply = "I can't do that right now."
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ]

        for _ in range(8):
            message = await self._chat_completion(messages)
            tool_calls = message.get("tool_calls") or []
            if tool_calls:
                messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                for tool_call in tool_calls:
                    fn = tool_call.get("function", {})
                    fn_name = fn.get("name")
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}

                    try:
                        result = await tools.dispatch_tool(fn_name, args, chat_id)
                    except KeyError:
                        logger.warning("Unknown tool requested by model: %s", fn_name)
                        return fallback_reply

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.get("id", ""),
                            "name": fn_name,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
                continue

            final_text = strip_think_tags(message.get("content") or "")
            if final_text:
                return final_text
            logger.warning("Model returned empty assistant content after processing.")
            return fallback_reply

        return fallback_reply

    async def _chat_completion(self, messages: list[dict]) -> dict:
        url = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self._model,
            "messages": messages,
            "tools": self._tool_list,
            "tool_choice": "auto",
        }
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()

        choices = body.get("choices") or []
        if not choices:
            return {"role": "assistant", "content": ""}
        return choices[0].get("message") or {"role": "assistant", "content": ""}
