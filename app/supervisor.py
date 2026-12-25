import asyncio
import time


class WorkerSupervisor:

    def __init__(
        self,
        context,
        relay,
        interval=5,
        retry_delay=30,
        max_retries=3
    ):

        self.context = context
        self.relay = relay
        self.interval = interval
        self.retry_delay = retry_delay
        self.max_retries = max_retries

        self.attempts = {}
        self.last_attempt = {}

    async def check_workers(self):

        pairs = (self.relay.route_pairs() if hasattr(self.relay, "route_pairs")
                 else list(self.relay.routes.items()))
        for owner, session_id in pairs:

            session = self.context.sessions.get(
                session_id, owner
            )

            if (
                not session
                or session["status"] != "authenticated"
            ):
                self.context.manager.stop(session_id)
                continue

            worker = self.context.manager.get(
                session_id
            )

            if worker and worker.running:
                continue

            # A crash must invalidate forwarding permission.
            self.context.consent.revoke(
                owner, session_id
            )

            attempts = self.attempts.get(
                session_id, 0
            )

            if attempts >= self.max_retries:
                continue

            now = time.monotonic()

            previous = self.last_attempt.get(
                session_id
            )

            if (
                previous is not None
                and now - previous < self.retry_delay
            ):
                continue

            self.last_attempt[session_id] = now
            self.attempts[session_id] = attempts + 1

            try:

                self.context.manager.start(session_id)

                print(
                    "[RECOVERY] Worker restarted:",
                    session_id[:8],
                    flush=True
                )

                print(
                    "[SECURITY] Forwarding remains suspended. "
                    "Fresh customer approval required.",
                    flush=True
                )

            except Exception as exc:

                print(
                    "[RECOVERY ERROR]",
                    type(exc).__name__,
                    flush=True
                )

    async def run(self):

        while True:

            try:
                await self.check_workers()

            except Exception as exc:

                print(
                    "[SUPERVISOR ERROR]",
                    type(exc).__name__,
                    flush=True
                )

            await asyncio.sleep(self.interval)
