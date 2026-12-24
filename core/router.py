from adapters.base import BaseAdapter
from core.protocol import Message, MessageType, Platform


class MessageRouter:

    def __init__(self):
        self.adapters: dict[Platform, BaseAdapter] = {}

    def register(self, adapter: BaseAdapter):

        self.adapters[adapter.platform] = adapter

    async def route(self, message: Message) -> dict:

        if message.message_type != MessageType.TEXT:
            raise ValueError("Only text is currently supported")

        platform = message.recipient.platform

        if platform not in self.adapters:
            raise ValueError(
                f"No adapter registered for {platform.value}"
            )

        return await self.adapters[platform].send_message(
            message
        )

    def available_platforms(self) -> list[str]:

        return [
            platform.value
            for platform in self.adapters
        ]
