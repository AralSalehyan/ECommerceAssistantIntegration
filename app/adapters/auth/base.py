from typing import Protocol


class AuthProvider(Protocol):
    async def get_access_token(self) -> str: ...

    async def refresh_if_needed(self) -> None: ...
