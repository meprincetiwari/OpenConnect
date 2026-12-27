import asyncio
import os
import sqlite3
from pathlib import Path
from uuid import UUID, uuid4

from app.context import ApplicationContext
from app.topic_relay import TopicRelay
from app.recovery import SessionRecovery
from app.web_onboarding import web_wait_for_approval
from app.worker_client import WorkerClient
from app.remote_onboarding import (remote_approval, split_phone, phone_identity, RemoteOnboardingError)


class OnboardingFailure(RuntimeError):
    pass


def existing_identity(context, owner, identity):
    return next((s for s in context.sessions.list_sessions(owner)
                 if s["status"] == "authenticated"
                 and s["whatsapp_identity"] == identity), None)


def quarantine_auth(session_id):
    # Only an explicitly requested relink can move its own credentials.
    if UUID(session_id).hex != session_id:
        raise OnboardingFailure("Invalid session ID")
    root_value = os.environ.get("OPENCONNECT_AUTH_ROOT")
    if not root_value:
        raise OnboardingFailure("Start using deployment/start-local.sh")
    root = Path(root_value).resolve(strict=True)
    source = root / session_id
    if source.is_symlink() or (source.exists() and not source.is_dir()):
        raise OnboardingFailure("Unexpected authentication directory")
    if not source.exists():
        return None
    target = root / ("quarantine-" + session_id + "-" + uuid4().hex)
    source.rename(target)
    return target


async def await_approval(worker, client, approval=web_wait_for_approval):
    async def watch():
        while True:
            if not worker.running:
                raise OnboardingFailure("Worker stopped before approval")
            try:
                health = await asyncio.wait_for(client.health(), timeout=5)
            except Exception:
                await asyncio.sleep(1)
                continue
            if health.get("disconnect_code") == 401:
                raise OnboardingFailure("WhatsApp logged out. Use /relink for this contact.")
            await asyncio.sleep(1)

    tasks = [asyncio.create_task(approval(client)), asyncio.create_task(watch())]
    try:
        done, _ = await asyncio.wait(tasks, timeout=310,
                                     return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise OnboardingFailure("Onboarding expired. Please try again.")
        if tasks[1] in done:
            return tasks[1].result()
        return tasks[0].result()
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def main(owners):
    context = ApplicationContext()
    relay = TopicRelay(context, owners)
    recovery = SessionRecovery(context)
    started = set()
    lock = asyncio.Lock()

    async def notify(owner, text, thread=None):
        try:
            await relay.notify(owner, text, thread)
        except Exception as exc:
            print("[TOPIC NOTICE ERROR]", type(exc).__name__, flush=True)

    async def detach(owner, session):
        recovery.suspend(owner, session)
        await relay.remove_route(owner, session)

    async def onboard(owner, name, session_id=None, relink=False, phone=None, origin_thread=None):
        async with lock:
            restored = session_id is not None
            ready = False
            stage = "prepare"
            thread = None
            created_thread = None
            relink_prepared = False
            pairing_message = None
            expected_identity = None
            try:
                if restored:
                    row = context.router.get_authorized_session(owner, session_id)
                    expected_identity = row["whatsapp_identity"]
                    if phone and not phone_identity(phone, expected_identity):
                        raise OnboardingFailure("Phone number does not match the existing contact. No credentials changed.")
                    thread = context.topics.thread(owner, session_id)
                    if session_id in relay.routes.values():
                        raise OnboardingFailure("Contact already active. Use its existing topic.")
                else:
                    session_id = context.sessions.create(owner)
                started.add((owner, session_id))
                context.consent.revoke(owner, session_id)
                if relink:
                    context.manager.stop(session_id)
                    previous = quarantine_auth(session_id)
                    relink_prepared = True
                    if previous:
                        print("[RECOVERY] Previous credentials quarantined", flush=True)
                stage = "worker startup"
                worker = context.manager.start(session_id)
                stage = "approval"
                client = WorkerClient(worker)
                if phone or (restored and not relink):
                    async def deliver_pairing(code):
                        nonlocal pairing_message
                        result = await relay.notify(owner,
                            "OpenConnect device-link code: " + code +
                            "\nShare privately with the account owner. WhatsApp > Linked Devices > Link a Device > Link with phone number instead. "
                            "Enter the code, then open the new OpenConnect group and reply START.", origin_thread)
                        pairing_message = result["result"]["message_id"]
                    async def remote(c):
                        return await remote_approval(c, phone=phone,
                            expected_identity=expected_identity, deliver_pairing=deliver_pairing)
                    health = await await_approval(worker, client, approval=remote)
                else:
                    health = await await_approval(worker, client)
                identity = health.get("whatsapp_identity")
                if not identity:
                    raise OnboardingFailure("Missing authenticated WhatsApp identity")
                stage = "identity binding"
                if not restored:
                    duplicate = existing_identity(context, owner, identity)
                    if duplicate:
                        old_thread = context.topics.thread(owner, duplicate["session_id"])
                        if old_thread is not None:
                            await notify(owner, "This WhatsApp account is already linked. Use /resume or /relink in its existing topic.", old_thread)
                        raise OnboardingFailure("Account already registered. Use /contacts to find its recovery command.")
                if not recovery.bind_identity(owner, session_id, identity, restored):
                    raise OnboardingFailure("Identity binding rejected")
                stage = "consent"
                if not context.consent.grant(owner, session_id, identity):
                    raise OnboardingFailure("Consent rejected")
                await context.customers.verified_client(owner, session_id)
                stage = "topic registration"
                if thread is None:
                    result = await relay.telegram.request("createForumTopic", {"chat_id": owner, "name": name[:80]})
                    created_thread = result["result"]["message_thread_id"]
                    context.topics.register(owner, session_id, created_thread, name[:80])
                    thread = created_thread
                    created_thread = None
                stage = "route registration"
                relay.add_route(owner, session_id)
                ready = True
                if phone or (restored and not relink):
                    try:
                        await client.request("POST", "/conversation/control", {"action": "connect"})
                    except Exception:
                        await notify(owner, "Contact linked. Automatic activation failed; ask them to reply START again.", thread)
                    else:
                        await notify(owner, "Connected. You can start chatting.", thread)
                else:
                    await notify(owner, "Contact linked. Ask the WhatsApp participant to send /connect in their self-chat.", thread)
            except (OnboardingFailure, RemoteOnboardingError) as exc:
                print("[TOPIC ONBOARDING]", stage, str(exc), flush=True)
                await notify(owner, str(exc), thread)
            except sqlite3.IntegrityError as exc:
                print("[TOPIC ONBOARDING ERROR]", stage, getattr(exc, "sqlite_errorname", "IntegrityError"), flush=True)
                await notify(owner, "Account or topic registration conflicts with existing data. Use /contacts; do not create another duplicate contact.", thread)
            except Exception as exc:
                print("[TOPIC ONBOARDING ERROR]", stage, type(exc).__name__, flush=True)
                await notify(owner, "Onboarding did not finish at " + stage + ". Check the host console and use /contacts to recover.", thread)
            finally:
                if pairing_message is not None:
                    try:
                        await relay.telegram.request("deleteMessage", {"chat_id": owner, "message_id": pairing_message})
                    except Exception:
                        pass
                if not ready and session_id is not None:
                    # Never revoke an existing customer on an unsuccessful resume.
                    # A request for an already active contact must not stop it.
                    if session_id not in relay.routes.values():
                        if (owner, session_id) in started:
                            try:
                                recovery.suspend(owner, session_id)
                                if not restored:
                                    context.router.revoke_session(owner, session_id)
                                elif relink_prepared:
                                    # A failed relink may have scanned a different account.
                                    # Do not leave its credentials in the original session.
                                    quarantine_auth(session_id)
                            except Exception as exc:
                                print("[TOPIC CLEANUP ERROR]", type(exc).__name__, flush=True)
                    if created_thread is not None:
                        try:
                            await relay.telegram.request("deleteForumTopic", {"chat_id": owner, "message_thread_id": created_thread})
                        except Exception:
                            print("[TOPIC CLEANUP] Unmapped topic could not be removed", flush=True)

    async def manage(owner, thread, command, argument):
        rows = [s for s in context.sessions.list_sessions(owner) if s["status"] == "authenticated"]
        if command == "/contacts":
            if not rows:
                await notify(owner, "No linked contacts. Use /newcontact Name.", thread)
                return
            for row in rows:
                sid = row["session_id"]
                tid = context.topics.thread(owner, sid)
                status = "active" if sid in relay.routes.values() else "offline"
                # Full random session ID is not an authentication secret; owner
                # validation is still mandatory for every recovery command.
                await notify(owner, f"Contact {sid[:8]} ({status})\nTopic: {tid or 'not created'}\n/resume {sid}\n/relink {sid}", thread)
            return
        if command not in ("/resume", "/relink", "/newcontact"):
            return
        if relay.onboarding_task and not relay.onboarding_task.done():
            await notify(owner, "Another onboarding is in progress. Finish it or use /cancelonboarding.", thread)
            return
        try:
            argument, phone = split_phone(argument)
        except ValueError:
            await notify(owner, "Use an international number with +countrycode and no spaces, after the contact name or recovery ID.", thread)
            return
        if command == "/resume" and phone:
            await notify(owner, "Use /resume without a phone number, or /relink to link again.", thread)
            return
        if command == "/newcontact":
            if not argument:
                await notify(owner, "Use /newcontact Name", thread)
                return
            relay.onboarding_task = asyncio.create_task(onboard(owner, argument[:80], phone=phone, origin_thread=thread))
        else:
            sid = context.topics.resolve(owner, thread)
            if argument:
                if sid and sid != argument:
                    await notify(owner, "Recovery ID does not match this topic.", thread)
                    return
                sid = argument
            row = next((r for r in rows if r["session_id"] == sid), None)
            if not row:
                await notify(owner, "No authorized contact selected. Use /contacts.", thread)
                return
            if sid in relay.routes.values():
                await notify(owner, "Contact is already active.", thread)
                return
            relay.onboarding_task = asyncio.create_task(onboard(owner, "WhatsApp " + sid[:8], sid, command == "/relink", phone=phone, origin_thread=thread))
        if phone:
            await notify(owner, "Preparing device-link code…", thread)
        elif command == "/resume":
            await notify(owner, "Waiting for START in the private OpenConnect group.", thread)
        else:
            await notify(owner, "Complete QR onboarding in the browser on the OpenConnect host. For remote linking include +countrycode-number with no separators.", thread)

    async def monitor():
        failures = {}
        while True:
            await asyncio.sleep(5)
            for owner, session in relay.route_pairs():
                thread = context.topics.thread(owner, session)
                worker = context.manager.get(session)
                failed = not worker or not worker.running
                reason = "Worker stopped"
                if not failed:
                    try:
                        health = await asyncio.wait_for(WorkerClient(worker).health(), timeout=5)
                        if health.get("disconnect_code") == 401:
                            failed = True
                            reason = "WhatsApp logged out"
                        elif health.get("connected") and health.get("forwarding_approved") is not True:
                            failed = True
                            reason = "Customer approval withdrawn or reset"
                        elif not health.get("connected"):
                            failures[session] = failures.get(session, 0) + 1
                            failed = failures[session] >= 6
                            reason = "WhatsApp connection unavailable"
                        else:
                            failures.pop(session, None)
                    except Exception:
                        failures[session] = failures.get(session, 0) + 1
                        failed = failures[session] >= 3
                        reason = "Worker health unavailable"
                if failed:
                    failures.pop(session, None)
                    try:
                        await detach(owner, session)
                        await notify(owner, reason + ". Use /resume or /relink to recover.", thread)
                    except Exception as exc:
                        print("[TOPIC MONITOR ERROR]", type(exc).__name__, flush=True)

    monitor_task = None
    try:
        bot = await relay.telegram.healthcheck()
        if bot["result"].get("has_topics_enabled") is not True:
            raise RuntimeError("Enable bot topic mode first")
        # No interactive restore at startup: old sessions cannot hold the QR lock.
        for owner in owners:
            for row in context.sessions.list_sessions(owner):
                if row["status"] == "authenticated":
                    context.consent.revoke(owner, row["session_id"])
        relay.manage = manage
        monitor_task = asyncio.create_task(monitor())
        print("[READY] Topic mode. /newcontact Name, /contacts, /resume, /relink. Remote pairing: /newcontact Name +number. QR remains local.", flush=True)
        await relay.run()
    finally:
        if monitor_task:
            monitor_task.cancel()
            await asyncio.gather(monitor_task, return_exceptions=True)
        for owner, session in started:
            try:
                recovery.suspend(owner, session)
            except Exception as exc:
                print("[TOPIC SHUTDOWN ERROR]", type(exc).__name__, flush=True)
        context.shutdown()
