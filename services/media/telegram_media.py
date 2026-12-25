import asyncio
from services.media.reverse_stickers import convert_for_telegram
import base64
from pathlib import Path

import httpx

from config.settings import settings


MAX_BYTES = 50 * 1024 * 1024
DOWNLOAD_MAX_BYTES = 20 * 1024 * 1024

TOKEN = settings.telegram_bot_token

API = f"https://api.telegram.org/bot{TOKEN}"
FILES = f"https://api.telegram.org/file/bot{TOKEN}"


async def download_media(message):

    supported = {
        "photo": "image",
        "video": "video",
        "video_note": "video",
        "voice": "voice",
        "animation": "gif",
        "sticker": "sticker",
        "document": "document"
    }

    for key, media_type in supported.items():

        if key not in message:
            continue

        item = message[key]

        if key == "photo":
            item = item[-1]

        sticker_format = None

        if key == "sticker":

            if item.get("is_animated"):
                sticker_format = "tgs"

            elif item.get("is_video"):
                sticker_format = "webm"

            else:
                sticker_format = "webp"

        if item.get("file_size", 0) > DOWNLOAD_MAX_BYTES:
            raise ValueError("Media exceeds Telegram download limit")

        async with httpx.AsyncClient(timeout=60) as client:

            response = await client.post(
                f"{API}/getFile",
                json={"file_id": item["file_id"]}
            )

            response.raise_for_status()

            path = response.json()["result"]["file_path"]

            data = bytearray()

            async with client.stream(
                "GET", f"{FILES}/{path}"
            ) as download:

                download.raise_for_status()

                async for chunk in download.aiter_bytes():

                    data.extend(chunk)

                    if len(data) > DOWNLOAD_MAX_BYTES:
                        raise ValueError("Media too large")

        return {
            "type": media_type,
            "sticker_format": sticker_format,
            "filename": item.get("file_name", "attachment"),
            "data": base64.b64encode(data).decode(),
            "caption": message.get("caption", ""),
            "mimetype": item.get("mime_type", "")
        }

    return None


async def upload_media(chat_id, payload, reply_to=None, *, thread_id=None):

    media_type = payload["type"]

    methods = {
        "image": ("sendPhoto", "photo", "image.jpg"),
        "video": ("sendVideo", "video", "video.mp4"),
        "gif": ("sendAnimation", "animation", "animation.mp4"),
        "voice": ("sendVoice", "voice", "voice.ogg"),
        "sticker": ("sendSticker", "sticker", "sticker.webp"),
        "document": ("sendDocument", "document", "attachment")
    }

    if media_type not in methods:
        raise ValueError("Unsupported media type")

    method, field, filename = methods[media_type]

    data = base64.b64decode(
        payload["data"],
        validate=True
    )

    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid media size")

    form = {
        "chat_id": str(chat_id)
    }

    if thread_id is not None:
        form["message_thread_id"] = str(thread_id)

    if reply_to:
        import json

        form["reply_parameters"] = json.dumps({
            "message_id": int(reply_to),
            "allow_sending_without_reply": True
        })

    caption = payload.get("caption", "")

    if caption and media_type != "sticker":
        form["caption"] = caption[:1024]

    if media_type == "document":

        filename = Path(
            payload.get("filename") or "attachment"
        ).name

        filename = filename.replace("\\", "_")
        filename = filename.replace("\r", "_").replace("\n", "_")

    if media_type == "sticker":

        data, filename, mimetype = await asyncio.to_thread(
            convert_for_telegram,
            data
        )

        payload = dict(payload)
        payload["mimetype"] = mimetype

    files = {
        field: (
            filename,
            data,
            payload.get("mimetype")
            or "application/octet-stream"
        )
    }

    async with httpx.AsyncClient(timeout=90) as client:

        response = await client.post(
            f"{API}/{method}",
            data=form,
            files=files
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            raise RuntimeError("Telegram media upload failed")

        return result
