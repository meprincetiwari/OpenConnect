# OpenConnect

OpenConnect is a self-hosted, open-source bridge between
Telegram and WhatsApp.

Use Telegram to chat with people on WhatsApp without
installing WhatsApp yourself or registering an additional
WhatsApp number.

## How it works

OpenConnect runs on your computer or server. Each connected
WhatsApp account gets a private OpenConnect conversation,
with a corresponding chat topic in Telegram.

Your contacts continue using WhatsApp normally.

## Requirements

- Python 3.12 or later
- Node.js 24
- FFmpeg and Cairo
- Git
- A Telegram bot

Linux and macOS are supported. No public IP address,
port forwarding or external web hosting is required.

## Installation

### 1. Install system dependencies

Ubuntu / Debian:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip \
  ffmpeg libcairo2 libcairo2-dev pkg-config \
  build-essential python3-dev
```

macOS:

```bash
brew install git python@3.12 node@24 ffmpeg cairo pkg-config
export PATH="$(brew --prefix node@24)/bin:$PATH"
```

On Linux, install Node.js 24 from https://nodejs.org/
if it is not already available.

Verify your installation:

```bash
python3 --version
node --version
npm --version
ffmpeg -version
```

### 2. Download OpenConnect

```bash
git clone https://github.com/meprincetiwari/OpenConnect.git
cd OpenConnect
```

### 3. Install application dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

cd bridges/whatsapp
npm ci
cd ../..
```

On macOS, use `python3.12` instead of `python3` when
creating the virtual environment if necessary.

### 4. Configure Telegram

Open @BotFather in Telegram.

- Create a bot using `/newbot`.
- Copy your bot token.
- Enable Threaded Mode for the bot.
- Open your new bot and send `/start`.

Obtain your numeric Telegram user ID and configure
OpenConnect:

```bash
umask 077
nano .env
```

Add the following values:

```env
TELEGRAM_BOT_TOKEN=YOUR_BOT_TOKEN
TELEGRAM_CHAT_ID=YOUR_TELEGRAM_ID
```

Save the file and protect it:

```bash
chmod 600 .env
```

Never share your bot token or commit your `.env` file.

### 5. Configure private storage

Choose a private directory for authentication credentials
and application data, preferably on an encrypted volume.

```bash
export OPENCONNECT_DATA="$HOME/.openconnect-data"

umask 077

mkdir -p "$OPENCONNECT_DATA/customer_sessions"
mkdir -p "$OPENCONNECT_DATA/database"

export OPENCONNECT_AUTH_ROOT="$OPENCONNECT_DATA/customer_sessions"
export OPENCONNECT_DATABASE="$OPENCONNECT_DATA/database/openconnect.db"
```

These commands restrict access to the stored files but do not
enable disk encryption automatically.

### 6. Start OpenConnect

From the project directory:

```bash
source .venv/bin/activate

python -m app.main --topics --owners "$(
python - <<'PY'
from config.settings import settings
print(settings.telegram_chat_id)
PY
)"
```

Keep OpenConnect running while using the bridge.

For continuous operation, run it on an always-on computer
or configure it as a system service.

## Connecting someone

Open your Telegram bot and send:

```text
/newcontact Alex +COUNTRYCODEPHONENUMBER
```

Replace the name and phone number with those of the
participating WhatsApp user.

OpenConnect will generate a temporary device-link code.

The WhatsApp user should:

1. Open WhatsApp and go to Linked Devices.
2. Select Link a Device, then Link with phone number instead.
3. Enter the supplied pairing code.
4. Open the new OpenConnect conversation.
5. Reply START to authorize messaging.

Once connected, a dedicated Telegram topic will be created.

You can now start chatting.

## Commands

| Telegram | Description |
|---|---|
| `/newcontact Name +number` | Connect someone |
| `/contacts` | View connected contacts |
| `/resume` | Restore an existing conversation |
| `/relink +number` | Reauthenticate from the existing contact topic |
| `/cancelonboarding` | Cancel pending onboarding |

Inside the WhatsApp OpenConnect conversation:

| Command | Description |
|---|---|
| `START` | Approve or resume messaging |
| `STOP` | Pause messaging |
| `/revoke` | Withdraw forwarding permission |

## Privacy

OpenConnect requires the participating WhatsApp user's consent.

Linked-device authentication grants broad access to the
WhatsApp account. OpenConnect is designed to forward only
the authorized conversation.

The private conversation is implemented as a one-person
WhatsApp group. Forwarding is blocked when unsafe membership
is detected.

Messages passing between Telegram and WhatsApp do not retain
end-to-end encryption across both platforms.

Keep your authentication files private and use encrypted
storage wherever possible.

To completely remove OpenConnect's account access, unlink
the device from WhatsApp's Linked Devices settings.

## Testing

```bash
python -m pytest -q
node --test bridges/whatsapp/*.test.js
```

The v0.3.0-beta.1 release passed 191 automated tests.

## Project status

OpenConnect is currently in beta.

OpenConnect is an independent integration. Platform changes
may affect reliability, and account restrictions are possible.

Report bugs and suggestions through GitHub Issues.
Do not include private messages, credentials or pairing codes
in public reports.

## License

MIT — see [LICENSE](LICENSE).
