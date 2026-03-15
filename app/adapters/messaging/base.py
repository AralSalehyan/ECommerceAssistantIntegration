from dataclasses import dataclass
from typing import Protocol


@dataclass(slots=True)
class IncomingMessage:
    chat_id: int
    text: str
    locale_hint: str | None
    raw: dict


class MessagingAdapter(Protocol):
    async def verify_request(self, headers: dict, body: bytes) -> bool: ...

    async def parse_update(self, payload: dict) -> IncomingMessage: ...

    async def send_message(self, chat_id: int, text: str) -> None: ...
