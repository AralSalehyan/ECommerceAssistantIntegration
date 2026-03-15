class ShopifyStaticTokenAuth:
    def __init__(self, token: str):
        self._token = token

    async def get_access_token(self) -> str:
        return self._token

    async def refresh_if_needed(self) -> None:
        return None
