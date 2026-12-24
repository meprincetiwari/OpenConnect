from abc import ABC, abstractmethod

from core.protocol import Message, Platform


class BaseAdapter(ABC):

    @property
    @abstractmethod
    def platform(self) -> Platform:
        pass

    @abstractmethod
    async def send_message(
        self,
        message: Message
    ) -> dict:
        pass

    @abstractmethod
    async def healthcheck(self) -> dict:
        pass
