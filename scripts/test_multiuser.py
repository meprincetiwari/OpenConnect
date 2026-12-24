import asyncio
import tempfile
from pathlib import Path

from database import conversations as db
from services.messaging import MessagingService


class TestAdapter:

    def __init__(self, name):
        self.name = name

    async def send_message(self, message):

        print(f"\n[{self.name}]")
        print("FROM:", message.sender.identifier)
        print("TO:", message.recipient.identifier)
        print("MESSAGE:", message.content)

        return {"simulated": True}


async def main():

    with tempfile.TemporaryDirectory() as directory:

        db.DB_PATH = Path(directory) / "simulation.db"
        db.initialize()

        db.register_user("10001", "Customer A")
        db.register_user("10002", "Customer B")

        first = db.request_connection(
            "10001",
            "919000000001"
        )

        second = db.request_connection(
            "10002",
            "919000000002"
        )

        assert db.approve_connection(
            first["whatsapp_jid"],
            first["approval_code"]
        )

        assert db.approve_connection(
            second["whatsapp_jid"],
            second["approval_code"]
        )

        service = MessagingService(
            TestAdapter("SIMULATED TELEGRAM"),
            TestAdapter("SIMULATED WHATSAPP")
        )

        await service.from_telegram(
            "10001",
            "Hello from Customer A"
        )

        await service.from_telegram(
            "10002",
            "Hello from Customer B"
        )

        await service.from_whatsapp(
            first["whatsapp_jid"],
            "Reply to Customer A"
        )

        await service.from_whatsapp(
            second["whatsapp_jid"],
            "Reply to Customer B"
        )

        print("\n" + "=" * 45)
        print("MULTI-USER ROUTING SIMULATION PASSED")
        print("No real messages sent")
        print("=" * 45)


if __name__ == "__main__":
    asyncio.run(main())
