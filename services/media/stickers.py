import subprocess
import tempfile
import shutil

from pathlib import Path
from PIL import Image, ImageSequence, ImageOps


MAX_STICKER_BYTES = 500_000


def run_command(command):

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=120
    )

    if result.returncode != 0:
        print(
            "[STICKER]", result.stderr[-1500:],
            flush=True
        )
        raise RuntimeError("Sticker rendering failed")


def reduce_frames(frames, durations, step):

    selected_frames = []
    selected_durations = []

    for i in range(0, len(frames), step):

        selected_frames.append(frames[i])

        selected_durations.append(
            sum(durations[i:i + step])
        )

    return selected_frames, selected_durations


def resize_frame(frame, resolution):

    frame = ImageOps.contain(
        frame,
        (resolution, resolution),
        Image.Resampling.LANCZOS
    )

    canvas = Image.new(
        "RGBA",
        (resolution, resolution),
        (0, 0, 0, 0)
    )

    canvas.alpha_composite(
        frame,
        (
            (resolution - frame.width) // 2,
            (resolution - frame.height) // 2
        )
    )

    return canvas.resize(
        (512, 512),
        Image.Resampling.NEAREST
    )


def convert_sticker(data, source_format):

    if source_format == "webp":
        return data

    if source_format not in ("tgs", "webm"):
        raise ValueError("Unsupported sticker format")

    with tempfile.TemporaryDirectory() as directory:

        root = Path(directory)

        source = root / f"input.{source_format}"

        intermediate = root / (
            "animation.gif"
            if source_format == "tgs"
            else "animation.webp"
        )

        output = root / "sticker.webp"

        source.write_bytes(data)

        if source_format == "tgs":

            renderer = shutil.which("lottie_convert.py")

            if not renderer:
                raise RuntimeError("Lottie renderer missing")

            run_command([
                renderer,
                str(source),
                str(intermediate)
            ])

        else:

            run_command([
                "ffmpeg",
                "-nostdin",
                "-loglevel", "error",
                "-y",
                "-i", str(source),
                "-vf", "fps=15",
                "-c:v", "libwebp_anim",
                "-quality", "70",
                "-loop", "0",
                "-an",
                str(intermediate)
            ])

        frames = []
        durations = []

        with Image.open(intermediate) as image:

            for frame in ImageSequence.Iterator(image):

                if len(frames) >= 300:
                    raise ValueError("Animation too long")

                frames.append(frame.convert("RGBA"))

                durations.append(
                    max(
                        20,
                        int(frame.info.get("duration", 67))
                    )
                )

        if len(frames) < 2:
            raise RuntimeError("Missing animation frames")

        profiles = [
            (512, 1, 75),
            (512, 2, 60),
            (384, 2, 50),
            (320, 3, 45),
            (256, 4, 35),
            (192, 5, 25),
            (128, 6, 20),
            (96, 8, 15)
        ]

        for resolution, step, quality in profiles:

            selected, timing = reduce_frames(
                frames,
                durations,
                step
            )

            if len(selected) < 2:
                continue

            optimized = [
                resize_frame(frame, resolution)
                for frame in selected
            ]

            optimized[0].save(
                output,
                format="WEBP",
                save_all=True,
                append_images=optimized[1:],
                duration=timing,
                loop=0,
                lossless=False,
                quality=quality,
                alpha_quality=60,
                method=4
            )

            size = output.stat().st_size

            print(
                f"[STICKER] Resolution={resolution} "
                f"Frames={len(optimized)} "
                f"Quality={quality} "
                f"Size={size}",
                flush=True
            )

            if size <= MAX_STICKER_BYTES:

                with Image.open(output) as result:

                    if not result.is_animated:
                        continue

                print(
                    "[SUCCESS] Animated sticker optimized",
                    flush=True
                )

                return output.read_bytes()

        raise RuntimeError(
            "Sticker exceeds native format capacity"
        )
