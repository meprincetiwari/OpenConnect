import argparse
import asyncio

from app.context import ApplicationContext
from app.recovery import SessionRecovery
from app.multi_relay import MultiRelay
from app.web_onboarding import web_wait_for_approval as wait_for_approval
from app.worker_client import WorkerClient


async def main(owners):

    from adapters.telegram.client import TelegramAdapter
    bot = await TelegramAdapter().healthcheck()
    if bot["result"].get("has_topics_enabled") is True:
        raise RuntimeError("Topic mode enabled; start with --topics to avoid ambiguous routing")
    context = ApplicationContext()
    relay = MultiRelay(context)
    recovery = SessionRecovery(context)
    ready_sessions = set()

    created_sessions = []

    try:

        for owner in owners:

            session_id, restored = recovery.resolve(owner)

            context.consent.revoke(owner, session_id)

            print(
                "[SESSION]",
                "Restoring existing session"
                if restored else "Creating new session"
            )

            created_sessions.append(
                (owner, session_id)
            )

            print("=" * 50)
            print("OPENCONNECT CUSTOMER ONBOARDING")
            print("Telegram owner:", owner)
            print("Session:", session_id)
            print("=" * 50)

            worker = context.manager.start(session_id)

            client = WorkerClient(worker)

            health = await wait_for_approval(client)

            identity = health["whatsapp_identity"]

            if not recovery.bind_identity(
                owner, session_id, identity, restored
            ):
                raise RuntimeError(
                    "Authentication rejected"
                )

            if not context.consent.grant(
                owner, session_id, identity
            ):
                raise RuntimeError(
                    "Consent rejected"
                )

            await context.dispatcher.select(
                owner, session_id
            )

            relay.add_route(owner, session_id)
            ready_sessions.add(session_id)

            print("[SUCCESS] Customer route registered")
            print(
                "Ask the customer to send /connect "
                "in their WhatsApp self-chat."
            )

        print("=" * 50)
        print("OPENCONNECT MULTI-CUSTOMER RELAY")
        print("Authorized routes:", len(relay.routes))
        print("Telegram polling engines: 1")
        print("=" * 50)

        await relay.run()

    finally:

        for owner, session_id in created_sessions:

            try:

                recovery.suspend(owner, session_id)

                if session_id not in ready_sessions:

                    context.router.revoke_session(
                        owner, session_id
                    )

            except Exception as exc:

                print(
                    "[CLEANUP ERROR]",
                    type(exc).__name__
                )

        context.shutdown()

        print("OpenConnect stopped.")


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--owners",
        nargs="+",
        required=True,
        help="Authorized private Telegram chat IDs"
    )

    parser.add_argument("--topics", action="store_true", help="Use dedicated conversation topics")
    arguments = parser.parse_args()

    owners = arguments.owners

    if any(
        not owner.isdigit()
        or int(owner) <= 0
        for owner in owners
    ):
        parser.error("Invalid Telegram owner ID")

    if len(set(owners)) != len(owners):
        parser.error("Duplicate Telegram owners")

    if len(owners) > 10:
        parser.error("Maximum 10 customers for local pilot")

    try:

        if arguments.topics:
            from app.topic_main import main as topic_main
            asyncio.run(topic_main(owners))
        else:
            asyncio.run(main(owners))

    except KeyboardInterrupt:

        print("Stopped.")
