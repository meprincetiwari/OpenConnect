#!/usr/bin/env bash

set -euo pipefail
umask 077

cd "$(dirname "$0")/.."

VAULT="/Volumes/OpenConnectVault"

if ! /sbin/mount | grep -Fq " on $VAULT ("; then
    echo "[ERROR] Encrypted OpenConnect vault is not mounted."
    exit 1
fi

if [ ! -d "$VAULT/customer_sessions" ] ||
   [ ! -d "$VAULT/data" ]; then
    echo "[ERROR] Vault directories unavailable."
    exit 1
fi

export OPENCONNECT_AUTH_ROOT="$VAULT/customer_sessions"
export OPENCONNECT_DATABASE="$VAULT/data/openconnect.db"

source .venv/bin/activate

export DYLD_FALLBACK_LIBRARY_PATH="$(brew --prefix cairo)/lib:$(brew --prefix)/lib:${DYLD_FALLBACK_LIBRARY_PATH:-}"

exec python -m app.main "$@"
