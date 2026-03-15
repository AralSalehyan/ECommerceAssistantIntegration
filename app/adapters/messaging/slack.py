class SlackAdapter:
    async def verify_request(self, headers, body):
        raise NotImplementedError("Slack adapter not yet implemented")

    async def parse_update(self, payload):
        raise NotImplementedError("Slack adapter not yet implemented")

    async def send_message(self, chat_id, text):
        raise NotImplementedError("Slack adapter not yet implemented")
