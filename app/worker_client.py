import httpx


class WorkerIdentityError(PermissionError):
    pass


class WorkerUnavailableError(ConnectionError):
    pass


class WorkerClient:

    def __init__(self, worker, transport=None):

        self.worker = worker
        self.transport = transport

    def client(self):

        return httpx.AsyncClient(
            base_url=self.worker.url,
            headers=self.worker.headers,
            timeout=30,
            transport=self.transport,
            trust_env=False
        )

    async def health(self):

        if not self.worker.running:
            raise WorkerUnavailableError(
                "Worker is not running"
            )

        async with self.client() as client:

            response = await client.get("/health")

            response.raise_for_status()

            result = response.json()

        if result.get("session_id") != self.worker.session_id:

            raise WorkerIdentityError(
                "Worker session identity mismatch"
            )

        return result

    async def ready(self):

        result = await self.health()

        if not result.get("connected"):

            raise WorkerUnavailableError(
                "WhatsApp session disconnected"
            )

        return result

    async def request(
        self,
        method,
        endpoint,
        payload=None
    ):

        allowed = {
            ("POST", "/send"),
            ("POST", "/send-media"),
            ("POST", "/send-structured"),
            ("POST", "/conversation/control"),
            ("GET", "/incoming"),
            ("POST", "/incoming/ack")
        }

        method = method.upper()

        if (method, endpoint) not in allowed:
            raise ValueError("Unsupported worker operation")

        await self.ready()

        async with self.client() as client:

            response = await client.request(
                method,
                endpoint,
                json=payload,
                timeout=120
            )

            response.raise_for_status()

            return response.json()
