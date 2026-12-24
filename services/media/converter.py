from services.media.video_preview import generate_preview
import subprocess
import tempfile
import base64
from services.media.stickers import convert_sticker

from pathlib import Path


MAX_BYTES = 50 * 1024 * 1024


def convert(data, extension, arguments):

    with tempfile.TemporaryDirectory() as directory:

        source = Path(directory) / "input"
        target = Path(directory) / f"output.{extension}"

        source.write_bytes(data)

        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel", "error",
                "-y",
                "-i", str(source),
                *arguments,
                str(target)
            ],
            capture_output=True,
            timeout=90
        )

        if result.returncode != 0:
            raise ValueError("Media conversion failed")

        if target.stat().st_size > MAX_BYTES:
            raise ValueError("Converted media exceeds transfer limit")

        return target.read_bytes()


def convert_voice(data):

    return convert(
        data,
        "ogg",
        [
            "-vn",
            "-c:a", "libopus",
            "-ac", "1",
            "-ar", "48000",
            "-b:a", "32k"
        ]
    )


def convert_video(data, silent=False):

    arguments = [
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-movflags", "+faststart",
        "-preset", "fast",
        "-crf", "25"
    ]

    if silent:
        arguments += ["-an"]
    else:
        arguments += ["-c:a", "aac"]

    return convert(data, "mp4", arguments)


def prepare_media(payload):

    result = dict(payload)

    data = base64.b64decode(
        result["data"],
        validate=True
    )

    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid media size")

    media_type = result["type"]

    if media_type == "sticker":

        source_format = result.get("sticker_format") or "webp"

        try:
            data = convert_sticker(data, source_format)

            result["mimetype"] = "image/webp"
            result["sticker_format"] = "webp"

        except RuntimeError:

            if source_format not in ("tgs", "webm"):
                raise

            import shutil

            with tempfile.TemporaryDirectory() as directory:

                root = Path(directory)
                source = root / f"sticker.{source_format}"
                source.write_bytes(data)

                if source_format == "tgs":

                    renderer = shutil.which("lottie_convert.py")

                    if not renderer:
                        raise

                    animation = root / "animation.gif"

                    subprocess.run(
                        [
                            renderer,
                            str(source),
                            str(animation)
                        ],
                        check=True,
                        capture_output=True,
                        timeout=120
                    )

                    source = animation

                data = convert_video(
                    source.read_bytes(),
                    silent=True
                )

            result["type"] = "gif"
            result["mimetype"] = "video/mp4"

            print(
                "[STICKER] Delivered using animation fallback",
                flush=True
            )

    elif media_type == "voice":

        data = convert_voice(data)

        result["mimetype"] = "audio/ogg"

    elif media_type in ("video", "gif"):

        data = convert_video(
            data,
            silent=media_type == "gif"
        )

        result["mimetype"] = "video/mp4"

    if media_type in ("video", "gif"):

        try:
            result.update(generate_preview(data))

        except Exception as exc:
            print(
                "[PREVIEW] Automatic fallback:",
                type(exc).__name__,
                flush=True
            )

    result["data"] = base64.b64encode(data).decode()

    return result
