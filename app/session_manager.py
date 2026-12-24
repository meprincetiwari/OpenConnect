import os
import secrets
import re
import subprocess
import threading

from dataclasses import dataclass, field
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BRIDGE_DIRECTORY = ROOT / "bridges" / "whatsapp"


@dataclass
class Worker:

    session_id: str
    port: int
    process: subprocess.Popen
    token: str = field(repr=False)

    @property
    def headers(self):
        return {
            "Authorization": f"Bearer {self.token}"
        }

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    @property
    def running(self):
        return self.process.poll() is None


class SessionManager:

    def __init__(
        self,
        base_port=8100,
        max_workers=10,
        process_factory=subprocess.Popen
    ):

        if max_workers < 1:
            raise ValueError("Invalid worker limit")

        if (
            base_port < 1024
            or base_port + max_workers - 1 > 65535
        ):
            raise ValueError("Invalid port range")

        self.base_port = base_port
        self.max_workers = max_workers
        self.process_factory = process_factory

        self.workers = {}
        self.lock = threading.RLock()

    def validate_session(self, session_id):

        if not isinstance(session_id, str):
            raise ValueError("Invalid session ID")

        if not re.fullmatch(
            r"[a-f0-9]{32}",
            session_id
        ):
            raise ValueError("Invalid session ID")

    def allocate_port(self):

        used = {
            worker.port
            for worker in self.workers.values()
            if worker.running
        }

        for port in range(
            self.base_port,
            self.base_port + self.max_workers
        ):

            if port not in used:
                return port

        raise RuntimeError("Worker capacity reached")

    def start(self, session_id):

        self.validate_session(session_id)

        with self.lock:

            existing = self.workers.get(session_id)

            if existing and existing.running:
                return existing

            port = self.allocate_port()

            token = secrets.token_urlsafe(48)

            environment = os.environ.copy()

            environment.update({
                "OPENCONNECT_SESSION_ID": session_id,
                "OPENCONNECT_WORKER_PORT": str(port),
                "BRIDGE_TOKEN": token
            })

            process = self.process_factory(
                ["node", "production.js"],
                cwd=str(BRIDGE_DIRECTORY),
                umask=0o077,
                env=environment
            )

            worker = Worker(
                session_id=session_id,
                port=port,
                process=process,
                token=token
            )

            self.workers[session_id] = worker

            return worker

    def get(self, session_id):

        with self.lock:

            worker = self.workers.get(session_id)

            if worker and worker.running:
                return worker

            return None

    def stop(self, session_id):

        with self.lock:

            worker = self.workers.get(session_id)

            if not worker:
                return False

            if worker.running:

                worker.process.terminate()

                try:

                    worker.process.wait(timeout=10)

                except subprocess.TimeoutExpired:

                    worker.process.kill()
                    worker.process.wait(timeout=5)

            self.workers.pop(session_id, None)

            return True

    def status(self):

        with self.lock:

            return [
                {
                    "session_id": worker.session_id,
                    "port": worker.port,
                    "running": worker.running
                }
                for worker in self.workers.values()
            ]

    def shutdown(self):

        with self.lock:

            for session_id in list(self.workers):
                self.stop(session_id)
