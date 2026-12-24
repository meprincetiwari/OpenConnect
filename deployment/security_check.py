import os
import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

failures = []

protected = [
    ROOT / ".env",
    ROOT / "bridges/whatsapp/.env",
    ROOT / "bridges/whatsapp/customer_sessions",
    ROOT / "data"
]


def inspect(path):

    if not path.exists():
        return

    if path.is_symlink():
        failures.append(
            f"Unexpected symbolic link: {path}"
        )
        return

    mode = stat.S_IMODE(path.stat().st_mode)

    if mode & 0o077:
        failures.append(
            f"Insecure permissions: {path}"
        )

    if path.is_dir():

        for child in path.iterdir():
            inspect(child)


for path in protected:
    inspect(path)


tracked = subprocess.check_output(
    ["git", "ls-files"],
    cwd=ROOT,
    text=True
).splitlines()


for path in tracked:

    name = Path(path).name

    if (
        name == ".env"
        or name == "creds.json"
        or "customer_sessions/" in path
        or path.endswith((".db", ".db-wal", ".db-shm"))
    ):

        failures.append(
            f"Sensitive tracked file: {path}"
        )


if failures:

    for failure in failures:
        print("[FAIL]", failure)

    raise SystemExit(1)


print("[PASS] Credential file permissions")
print("[PASS] Customer authentication isolation")
print("[PASS] Sensitive files excluded from Git")
print("[SUCCESS] Filesystem security audit passed")
