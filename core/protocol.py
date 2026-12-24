from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class Platform(str, Enum):
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"
    SIGNAL = "signal"
    SNAPCHAT = "snapchat"
    MATRIX = "matrix"


class MessageType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    DOCUMENT = "document"


class Identity(BaseModel):
    platform: Platform
    identifier: str
    display_name: str | None = None


class Message(BaseModel):
    message_id: str = Field(
        default_factory=lambda: str(uuid4())
    )

    sender: Identity
    recipient: Identity
    message_type: MessageType = MessageType.TEXT
    content: str = Field(min_length=1, max_length=3000)

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
