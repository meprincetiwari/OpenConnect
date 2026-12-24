import base64
import json
import math
import subprocess
import tempfile

from pathlib import Path


def generate_preview(data):

    with tempfile.TemporaryDirectory() as directory:

        root = Path(directory)
        source = root / "video.mp4"
        thumbnail = root / "preview.jpg"

        source.write_bytes(data)

        result = subprocess.run(
            [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-show_streams",
                "-show_format",
                "-of", "json",
                str(source)
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30
        )

        metadata = json.loads(result.stdout)
        stream = metadata["streams"][0]

        width = int(stream["width"])
        height = int(stream["height"])

        duration = float(
            metadata.get("format", {}).get("duration")
            or 0
        )

        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel", "error",
                "-y",
                "-ss", str(min(0.5, duration / 3)),
                "-i", str(source),
                "-frames:v", "1",
                "-vf",
                "scale=640:640:"
                "force_original_aspect_ratio=decrease,"
                "setsar=1",
                "-q:v", "3",
                str(thumbnail)
            ],
            check=True,
            capture_output=True,
            timeout=30
        )

        return {
            "width": width,
            "height": height,
            "seconds": max(0, math.ceil(duration)),
            "jpeg_thumbnail": base64.b64encode(
                thumbnail.read_bytes()
            ).decode()
        }
