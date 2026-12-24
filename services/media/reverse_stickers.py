import io
import subprocess
import tempfile

from pathlib import Path
from PIL import Image, ImageSequence, ImageOps


def convert_for_telegram(data):

    with Image.open(io.BytesIO(data)) as image:

        # Preserve ordinary static stickers.
        if not getattr(image, "is_animated", False):
            return data, "sticker.webp", "image/webp"

        frames = []
        durations = []

        for frame in ImageSequence.Iterator(image):

            rgba = ImageOps.contain(
                frame.convert("RGBA"),
                (512, 512)
            )

            canvas = Image.new(
                "RGBA",
                (512, 512),
                (0, 0, 0, 0)
            )

            canvas.alpha_composite(
                rgba,
                (
                    (512 - rgba.width) // 2,
                    (512 - rgba.height) // 2
                )
            )

            frames.append(canvas)

            durations.append(
                max(20, int(frame.info.get("duration", 67)))
            )

    total_duration = sum(durations)
    output_duration = min(total_duration, 3000)

    with tempfile.TemporaryDirectory() as directory:

        output = Path(directory) / "sticker.webm"

        profiles = [
            (20, 30),
            (15, 38),
            (12, 45),
            (10, 50),
            (8, 58),
            (5, 63)
        ]

        for fps, quality in profiles:

            count = max(
                2,
                int(output_duration * fps / 1000)
            )

            raw = bytearray()

            for i in range(count):

                timestamp = i * total_duration / count

                index = 0
                elapsed = durations[0]

                while (
                    timestamp >= elapsed
                    and index < len(frames) - 1
                ):
                    index += 1
                    elapsed += durations[index]

                raw.extend(frames[index].tobytes())

            result = subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-loglevel", "error",
                    "-y",
                    "-f", "rawvideo",
                    "-pixel_format", "rgba",
                    "-video_size", "512x512",
                    "-framerate", str(fps),
                    "-i", "pipe:0",
                    "-an",
                    "-c:v", "libvpx-vp9",
                    "-pix_fmt", "yuva420p",
                    "-auto-alt-ref", "0",
                    "-b:v", "0",
                    "-crf", str(quality),
                    "-deadline", "good",
                    "-cpu-used", "4",
                    str(output)
                ],
                input=bytes(raw),
                capture_output=True,
                timeout=120
            )

            if result.returncode != 0:

                print(
                    "[REVERSE STICKER]",
                    result.stderr.decode(
                        errors="replace"
                    )[-1000:],
                    flush=True
                )

                continue

            size = output.stat().st_size

            print(
                f"[REVERSE STICKER] FPS={fps} "
                f"Quality={quality} Size={size}",
                flush=True
            )

            if size <= 256_000:

                print(
                    "[SUCCESS] Telegram animated sticker ready",
                    flush=True
                )

                return (
                    output.read_bytes(),
                    "sticker.webm",
                    "video/webm"
                )

    raise RuntimeError(
        "Animated sticker exceeds Telegram format capacity"
    )
