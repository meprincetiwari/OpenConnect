import asyncio
import base64
import hmac
import io
import json
import secrets
import threading
import time
import webbrowser

from http.server import (
    BaseHTTPRequestHandler,
    ThreadingHTTPServer
)
from pathlib import Path

import httpx
import qrcode


ROOT = Path(__file__).resolve().parents[1]


async def web_wait_for_approval(client, timeout=300):

    token = secrets.token_urlsafe(32)
    state = {}
    lock = threading.Lock()

    html = (ROOT / "web" / "index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):

        def log_message(self, *args):
            pass

        def respond(self, status, content, content_type):

            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; "
                "style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; "
                "img-src data:; connect-src 'self'; "
                "frame-ancestors 'none'"
            )
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):

            if self.path == "/":
                self.respond(
                    200, html, "text/html; charset=utf-8"
                )
                return

            if self.path != "/api/status":
                self.respond(404, b"", "text/plain")
                return

            authorization = self.headers.get(
                "Authorization", ""
            )

            if not hmac.compare_digest(
                authorization, f"Bearer {token}"
            ):
                self.respond(401, b"", "text/plain")
                return

            with lock:
                content = json.dumps(state).encode()

            self.respond(
                200, content, "application/json"
            )

    server = ThreadingHTTPServer(
        ("127.0.0.1", 0), Handler
    )

    thread = threading.Thread(
        target=server.serve_forever,
        daemon=True
    )

    thread.start()

    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/#{token}"

    print("[WEB] Private onboarding opened in browser")

    try:

        webbrowser.open(url)

        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:

            if not client.worker.running:
                raise RuntimeError("Worker stopped")

            try:

                async with client.client() as http:

                    response = await http.get(
                        "/onboarding/qr"
                    )

                    response.raise_for_status()
                    result = response.json()

                if (
                    result.get("session_id")
                    != client.worker.session_id
                ):
                    raise PermissionError(
                        "Session identity mismatch"
                    )

                qr_image = None

                if result.get("qr"):

                    image = qrcode.make(result["qr"])

                    buffer = io.BytesIO()
                    image.save(buffer, format="PNG")

                    qr_image = (
                        "data:image/png;base64,"
                        + base64.b64encode(
                            buffer.getvalue()
                        ).decode()
                    )

                with lock:

                    state.update({
                        "qr": qr_image,
                        "connected": result.get("connected"),
                        "forwarding_approved":
                            result.get("forwarding_approved"),
                        "approval_command":
                            result.get("approval_command")
                    })

                if (
                    result.get("connected")
                    and result.get("forwarding_approved") is True
                ):

                    health = await client.health()

                    if (
                        health.get("connected")
                        and health.get("whatsapp_identity")
                        and health.get(
                            "forwarding_approved"
                        ) is True
                    ):
                        await asyncio.sleep(3)
                        return health

            except httpx.RequestError:

                with lock:
                    state.clear()

            await asyncio.sleep(2)

        raise TimeoutError("Onboarding expired")

    finally:

        with lock:
            state.clear()

        await asyncio.to_thread(server.shutdown)
        server.server_close()
        thread.join()
