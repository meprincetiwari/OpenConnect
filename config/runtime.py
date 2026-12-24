import os

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RuntimeConfig:

    app_name: str = "OpenConnect"
    environment: str = "development"

    bridge_host: str = "127.0.0.1"
    bridge_port: int = 8002

    database_path: Path = Path(
        "data/openconnect.db"
    )

    @property
    def bridge_url(self):
        return (
            f"http://{self.bridge_host}:"
            f"{self.bridge_port}"
        )

    @classmethod
    def from_env(cls):

        return cls(
            environment=os.getenv(
                "OPENCONNECT_ENV",
                "development"
            ),
            bridge_host=os.getenv(
                "OPENCONNECT_BRIDGE_HOST",
                "127.0.0.1"
            ),
            bridge_port=int(
                os.getenv(
                    "OPENCONNECT_BRIDGE_PORT",
                    "8002"
                )
            ),
            database_path=Path(
                os.getenv(
                    "OPENCONNECT_DATABASE",
                    "data/openconnect.db"
                )
            )
        )


runtime = RuntimeConfig.from_env()
