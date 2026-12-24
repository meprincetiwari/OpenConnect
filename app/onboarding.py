import asyncio
import time

import httpx

from app.context import ApplicationContext
from app.worker_client import WorkerClient
from config.settings import settings


async def wait_for_approval(client, timeout=300):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        if not client.worker.running:
            raise RuntimeError("Customer worker stopped")

        try:

            health = await client.health()

            if (
                health.get("connected")
                and health.get("whatsapp_identity")
                and health.get("forwarding_approved") is True
            ):
                return health

        except httpx.RequestError:
            pass

        await asyncio.sleep(2)

    raise TimeoutError("Customer approval expired")


async def main():

    owner = str(
        settings.telegram_chat_id or ""
    ).strip()

    if not owner:
        raise RuntimeError("Telegram owner unavailable")

    context = ApplicationContext()
    session_id = None

    try:

        session_id = context.sessions.create(owner)

        print("=" * 50)
        print("OPENCONNECT CUSTOMER ONBOARDING")
        print("=" * 50)
        print("Session:", session_id)

        worker = context.manager.start(session_id)

        print("Independent worker started.")
        print("Awaiting customer QR authentication.")

        client = WorkerClient(worker)

        health = await wait_for_approval(client)

        identity = health["whatsapp_identity"]

        authenticated = context.sessions.authenticate(
            session_id,
            owner,
            identity
        )

        if not authenticated:
            raise RuntimeError(
                "Customer authentication rejected"
            )

        granted = context.consent.grant(
            owner,
            session_id,
            identity
        )

        if not granted:
            raise RuntimeError(
                "Customer consent rejected"
            )

        await context.dispatcher.select(
            owner,
            session_id
        )

        print("[SUCCESS] Customer identity verified")
        print("[SUCCESS] Persistent consent recorded")
        print("[SUCCESS] Authorized customer selected")

        await context.customers.control(
            owner,
            "connect"
        )

        result = await context.dispatcher.dispatch(
            owner,
            "/send",
            {
                "text": (
                    "OpenConnect onboarding test successful. "
                    "Your independent session is connected."
                )
            }
        )

        if not result.get("accepted"):
            raise RuntimeError("Test delivery not accepted")

        print("[SUCCESS] Live dispatcher delivery accepted")
        print("Customer onboarding test completed.")
        print("Press Ctrl+C to finish this private test.")

        while True:

            health = await client.health()

            if (
                health.get("forwarding_approved") is not True
                or not health.get("connected")
                or health.get("whatsapp_identity") != identity
            ):

                print("Customer authorization ended.")
                break

            await asyncio.sleep(2)

    finally:

        if session_id:

            context.consent.revoke(owner, session_id)

            context.router.revoke_session(
                owner,
                session_id
            )

        context.shutdown()

        print("Onboarding test ended.")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("Stopped.")
