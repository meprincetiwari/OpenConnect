"""Remote onboarding over authenticated loopback; no external listener."""
import asyncio
import re
import time
import httpx


class RemoteOnboardingError(RuntimeError):
    pass


def split_phone(argument):
    parts = argument.strip().rsplit(maxsplit=1)
    if not parts or not parts[-1].startswith("+"):
        return argument.strip(), None
    phone = parts[-1][1:]
    if not re.fullmatch(r"[1-9][0-9]{7,14}", phone):
        raise ValueError("Invalid international number")
    return (parts[0] if len(parts) == 2 else ""), phone


def phone_identity(phone, identity):
    # Fail closed for unknown LID-only identities rather than guessing.
    return identity == phone + "@s.whatsapp.net"


async def remote_approval(client, *, phone=None, expected_identity=None,
                          deliver_pairing=None, timeout=300):
    if phone is None and not expected_identity:
        raise RemoteOnboardingError("Recovery requires an existing identity.")
    deadline = time.monotonic() + timeout
    requested = False
    while time.monotonic() < deadline:
        if not client.worker.running:
            raise RemoteOnboardingError("Worker stopped before approval.")
        try:
            health = await client.health()
        except httpx.RequestError:
            await asyncio.sleep(1)
            continue
        if health.get("disconnect_code") == 401:
            raise RemoteOnboardingError("WhatsApp logged out. Use /relink with the account number.")
        if health.get("connected"):
            identity = health.get("whatsapp_identity")
            if (not identity or (expected_identity and identity != expected_identity)
                    or (phone and not phone_identity(phone, identity))):
                raise RemoteOnboardingError("Authenticated account did not match the requested contact. Unlink the unexpected device in WhatsApp.")
            if health.get("group_setup_blocked"):
                raise RemoteOnboardingError("Private group setup is blocked. Do not add members; check the server before retrying.")
            if health.get("forwarding_approved") is True:
                if health.get("mode") != "private-group":
                    raise RemoteOnboardingError("Private group approval required.")
                return health
            try:
                async with client.client() as http:
                    response = await http.post("/onboarding/approval-notice", json={"identity": identity})
                    response.raise_for_status()
                    if response.json().get("session_id") != client.worker.session_id:
                        raise RemoteOnboardingError("Worker identity mismatch.")
            except httpx.HTTPStatusError:
                raise RemoteOnboardingError("WhatsApp could not create or verify a one-person OpenConnect group. No messages were forwarded.") from None
            except httpx.RequestError:
                # A connection interruption can be retried; the notice is idempotent.
                pass
        elif phone and not requested and health.get("pairing_ready"):
            requested = True
            try:
                async with client.client() as http:
                    response = await http.post("/onboarding/pairing", json={"phone": phone})
                    response.raise_for_status()
                    result = response.json()
                code = result.get("code")
                if (result.get("session_id") != client.worker.session_id or
                        not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9]{8}", code)):
                    raise RemoteOnboardingError("Invalid pairing response.")
                await deliver_pairing(code)
            except httpx.HTTPError:
                raise RemoteOnboardingError("Pairing request failed or was refused. Cancel and try again later; do not repeatedly request codes.") from None
        await asyncio.sleep(1)
    raise RemoteOnboardingError("Remote onboarding expired. If you linked a device but did not approve, remove it in WhatsApp Linked Devices.")
