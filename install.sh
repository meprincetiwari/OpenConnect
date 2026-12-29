#!/usr/bin/env bash
# OpenConnect guided setup and local launcher (v0.3.x).
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
ROOT="$PWD"
MODE="${1:-install}"
case "$MODE" in install|--setup-only|--start) ;; *) echo 'Usage: ./install.sh [--setup-only|--start]' >&2; exit 2;; esac
[ "$#" -le 1 ] || exit 2
fail() { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }
step() { printf '\n==> %s\n' "$*"; }
[ "$(id -u)" != 0 ] || fail 'Run as your normal user, not root.'
[ -f app/main.py ] && [ -f bridges/whatsapp/package-lock.json ] && [ -f requirements.txt ] || fail 'Run this script from the complete OpenConnect checkout.'
OS=$(uname -s)
case "$OS" in Linux|Darwin) ;; *) fail 'Use Linux or macOS.';; esac
DATA="${OPENCONNECT_DATA:-$HOME/.openconnect-data}"
AUTH="${OPENCONNECT_AUTH_ROOT:-$DATA/customer_sessions}"
DB="${OPENCONNECT_DATABASE:-$DATA/database/openconnect.db}"
case "$DATA:$AUTH:$DB" in /*:/*:/*) ;; *) fail 'Storage paths must be absolute.';; esac
# Do not silently move a legacy installation into a new empty database.
if [ ! -e "$DB" ]; then
  for legacy in "$ROOT/data/openconnect.db" "$ROOT/database/openconnect.db" "$ROOT/bridges/whatsapp/customer_sessions"; do
    [ ! -e "$legacy" ] || fail 'Existing runtime data detected. Set OPENCONNECT_AUTH_ROOT and OPENCONNECT_DATABASE to the existing storage before continuing.'
  done
fi
NODE_HOME="$DATA/tools/node-v24.13.1"
export PATH="$ROOT/.venv/bin:$NODE_HOME/bin:$PATH"
if [ "$OS" = Darwin ] && command -v brew >/dev/null 2>&1; then
  BREW_PREFIX=$(brew --prefix)
  export PATH="$BREW_PREFIX/opt/node@24/bin:$PATH"
  export PKG_CONFIG_PATH="$BREW_PREFIX/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
  export DYLD_FALLBACK_LIBRARY_PATH="$BREW_PREFIX/lib${DYLD_FALLBACK_LIBRARY_PATH:+:$DYLD_FALLBACK_LIBRARY_PATH}"
fi
export OPENCONNECT_AUTH_ROOT="$AUTH" OPENCONNECT_DATABASE="$DB"
# Never create a directory through a symlink or modify an existing mounted vault.
[ ! -L "$DATA" ] && [ ! -L "$AUTH" ] && [ ! -L "$DB" ] || fail 'Storage paths must not be symlinks.'
prepare_storage() {
  mkdir -p -- "$DATA" "$AUTH" "$(dirname -- "$DB")"
  # Existing external paths are not modified; require private permissions.
  for directory in "$DATA" "$AUTH" "$(dirname -- "$DB")"; do
    [ -O "$directory" ] || fail "Storage directory is not owned by this user: $directory"
    if [ "$OS" = Darwin ]; then mode=$(stat -f '%Lp' "$directory"); else mode=$(stat -c '%a' "$directory"); fi
    case "$mode" in 700) ;; *) fail "Storage directory must have private permissions (700): $directory";; esac
  done
  [ ! -e "$DB" ] || [ -O "$DB" ] || fail 'Existing database is not owned by this user.' 
}
node_ok() { command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1 && [ "$(node -p 'process.versions.node.split(".")[0]')" = 24 ]; }
python_ok() { "$1" -c 'import sys; raise SystemExit(not ((3,12) <= sys.version_info[:2] <= (3,14)))' >/dev/null 2>&1; }
find_python() {
  for candidate in python3.12 python3.13 python3.14 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && python_ok "$candidate"; then PYTHON=$(command -v "$candidate"); return; fi
  done
  fail 'Python 3.12–3.14 is required. Install a supported Python version and rerun.'
}
if [ "$MODE" != --start ]; then
  [ ! -L .env ] || fail "Existing .env is a symlink; continue using your existing deployment launcher."
  step 'Checking system dependencies'
  if [ "$OS" = Linux ]; then
    command -v apt-get >/dev/null 2>&1 || fail 'Automatic Linux dependency installation requires Ubuntu/Debian with apt.'
    packages=(git python3 python3-venv python3-pip python3-dev build-essential pkg-config ffmpeg libcairo2 libcairo2-dev libffi-dev libpango-1.0-0 libpangocairo-1.0-0 libwebp-dev libjpeg-dev zlib1g-dev curl ca-certificates xz-utils)
    missing=()
    for package in "${packages[@]}"; do
      if ! dpkg-query -W -f='${Status}' "$package" 2>/dev/null | grep -qx 'install ok installed'; then missing+=("$package"); fi
    done
    if [ "${#missing[@]}" -gt 0 ]; then
      printf 'Installing missing system packages with sudo: %s\n' "${missing[*]}"
      sudo apt-get update
      sudo apt-get install -y "${missing[@]}"
    fi
  else
    command -v brew >/dev/null 2>&1 || fail 'Install Homebrew from https://brew.sh/ once, then rerun this installer.'
    for package in python@3.12 node@24 ffmpeg cairo pkg-config; do
      brew list --versions "$package" >/dev/null 2>&1 || brew install "$package"
    done
    export PATH="$(brew --prefix python@3.12)/bin:$(brew --prefix node@24)/bin:$PATH"
  fi
  prepare_storage
  if ! node_ok; then
    [ "$OS" = Linux ] || fail 'Node.js 24 is unavailable; check Homebrew installation.'
    step 'Installing Node.js 24 into private user storage'
    case "$(uname -m)" in x86_64) arch=x64;; aarch64|arm64) arch=arm64;; *) fail 'Unsupported Node.js CPU architecture.';; esac
    version=v24.13.1
    archive="node-$version-linux-$arch.tar.xz"
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    (
      cd "$work"
      curl -fL --retry 2 --connect-timeout 15 --max-time 300 -O "https://nodejs.org/dist/$version/$archive"
      curl -fL --retry 2 --connect-timeout 15 --max-time 60 -O "https://nodejs.org/dist/$version/SHASUMS256.txt"
      grep "  ${archive}$" SHASUMS256.txt | sha256sum -c -
      tar -xJf "$archive"
      mkdir -p -- "$DATA/tools"
      [ ! -e "$NODE_HOME" ] || fail 'Existing local Node installation is invalid; inspect it before replacing.'
      mv "node-$version-linux-$arch" "$NODE_HOME"
    )
    rm -rf -- "$work"
    trap - EXIT
  fi
  node_ok || fail 'Node.js 24 and npm are required.'
  find_python
  step 'Preparing Python environment'
  if [ ! -x .venv/bin/python ]; then "$PYTHON" -m venv .venv; fi
  python_ok .venv/bin/python || fail 'Existing virtual environment uses an unsupported Python version.'
  # Also support the original beta manifest, which omitted these packages.
  .venv/bin/python -m pip install -r requirements.txt 'Pillow==13.0.0' 'lottie==0.7.2' 'CairoSVG==2.9.1' 'qrcode==8.3.1'
  .venv/bin/python -m pip check
  step 'Installing WhatsApp dependencies'
  (cd bridges/whatsapp && npm ci --no-audit --no-fund)
  step 'Checking media support'
  command -v ffmpeg >/dev/null || fail 'FFmpeg not found.'
  command -v lottie_convert.py >/dev/null || fail 'Lottie renderer not found in virtual environment.'
  .venv/bin/python - <<'PY'
from PIL import features
import cairosvg, lottie, qrcode
if not features.check('webp'):
    raise SystemExit('Pillow WebP support is missing.')
PY
  node --check bridges/whatsapp/production.js
  step 'Configure Telegram'
  printf '%s\n' 'Create a bot with @BotFather, enable Threaded Mode, and open the bot and send /start.'
  .venv/bin/python - <<'PY'
import getpass, os, re, secrets, sys, warnings
from pathlib import Path
import httpx
from config.settings import Settings
p = Path('.env')
if p.is_symlink() or (p.exists() and not p.is_file()):
    raise SystemExit('Existing .env is not a regular file; use the existing deployment launcher.')
existing = p.exists()
if not existing and any(k.lower() in ('telegram_bot_token', 'telegram_chat_id') for k in os.environ):
    raise SystemExit('Unset existing Telegram configuration environment variables before creating a new .env.')
if existing:
    p.chmod(0o600)
    s = Settings()
    token, owner = s.telegram_bot_token, s.telegram_chat_id
    print('Keeping existing .env; validating its Telegram configuration.')
else:
    try:
        with open('/dev/tty', 'r') as tty:
            warnings.simplefilter('error', getpass.GetPassWarning)
            token = getpass.getpass('Telegram bot token (hidden): ').strip()
            print('Your numeric Telegram user ID (Enter to detect automatically): ', end='', file=sys.stderr, flush=True)
            owner = tty.readline().strip()
    except (OSError, getpass.GetPassWarning):
        raise SystemExit('Interactive terminal required for initial setup.') from None
if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]+', token) or ((existing or owner) and not re.fullmatch(r'[1-9][0-9]*', owner)):
    raise SystemExit('Invalid bot token or numeric user ID. Existing configuration was not overwritten.')
try:
    with httpx.Client(timeout=20, trust_env=False) as client:
        def call(method, payload):
            r = client.post(f'https://api.telegram.org/bot{token}/{method}', json=payload)
            r.raise_for_status()
            result = r.json()
            if result.get('ok') is not True:
                raise ValueError('Rejected')
            return result['result']
        bot = call('getMe', {})
        if bot.get('has_topics_enabled') is not True:
            raise SystemExit('Enable Threaded Mode in BotFather, then rerun.')
        if not owner:
            # Only a fresh installation may poll for a unique setup challenge.
            challenge = '/start setup_' + secrets.token_hex(8)
            print(f'Open https://t.me/{bot["username"]} and send this exact message:', flush=True)
            print(challenge, flush=True)
            with open('/dev/tty', 'r') as tty:
                for _ in range(3):
                    print('Press Enter after sending the message: ', end='', file=sys.stderr, flush=True)
                    if not tty.readline():
                        raise SystemExit('Setup cancelled.')
                    updates = call('getUpdates', {'limit': 100, 'timeout': 0})
                    matches = set()
                    for update in updates:
                        msg = update.get('message', {})
                        sender, chat = msg.get('from', {}), msg.get('chat', {})
                        if (msg.get('text') == challenge and chat.get('type') == 'private'
                                and sender.get('id') == chat.get('id') and sender.get('id', 0) > 0):
                            matches.add(str(sender['id']))
                    if len(matches) == 1:
                        owner = matches.pop()
                        print(f'Detected Telegram user ID: {owner}. Confirm this is your account [y/N]: ', end='', file=sys.stderr, flush=True)
                        if tty.readline().strip().lower() != 'y':
                            raise SystemExit('Setup cancelled; no configuration written.')
                        break
                else:
                    raise SystemExit('Setup message not found. Rerun and enter your numeric ID manually.')
        chat = call('getChat', {'chat_id': owner})
        if chat.get('type') != 'private' or str(chat.get('id')) != owner:
            raise SystemExit('The configured ID is not the expected private Telegram chat.')
except (httpx.HTTPError, ValueError, KeyError, OSError):
    raise SystemExit('Telegram verification failed. Check your token, user ID, internet connection and /start message. No secrets were printed.') from None
if not existing:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(f'TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_CHAT_ID={owner}\n')
print('Telegram configuration verified.')
PY
  printf '\nSetup complete. Private storage: %s\n' "$DATA"
  printf '%s\n' 'Storage permissions are restricted; disk encryption is not automatically enabled.'
  if [ "$MODE" = --setup-only ]; then printf '%s\n' 'Run ./install.sh --start when ready.'; exit 0; fi
fi
[ -x .venv/bin/python ] && [ -f .env ] || fail 'Run ./install.sh first.'
node_ok || fail 'Node.js 24 is unavailable; rerun setup.'
[ -d "$AUTH" ] && [ -d "$(dirname -- "$DB")" ] || fail 'Configured storage is unavailable. Mount existing encrypted storage if applicable; do not create replacement data.'
step 'Starting OpenConnect (keep this terminal running; Ctrl+C to stop)'
# The process lock prevents two launcher instances using the same database.
exec .venv/bin/python - <<'PY'
import fcntl, os, sys
from pathlib import Path
from config.settings import settings
owner = settings.telegram_chat_id
if not owner.isdigit() or int(owner) <= 0 or not settings.telegram_bot_token:
    raise SystemExit('Invalid Telegram configuration.')
lock = Path(os.environ['OPENCONNECT_DATABASE']).parent / '.openconnect-run.lock'
fd = os.open(lock, os.O_CREAT | os.O_RDWR, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit('OpenConnect is already running for this storage.') from None
os.set_inheritable(fd, True)
os.execv(sys.executable, [sys.executable, '-m', 'app.main', '--topics', '--owners', owner])
PY
