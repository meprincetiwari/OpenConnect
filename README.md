# OpenConnect

An experimental, open-source communication bridge
between Telegram and WhatsApp.

OpenConnect allows participating users to exchange
messages across their preferred messaging platforms
using independently authenticated WhatsApp sessions.

## Features

- Bidirectional text messaging
- Images, videos and voice messages
- GIFs and documents
- Static and animated stickers
- Locations and contacts
- Polls and poll response forwarding
- Native quoted replies
- WhatsApp-to-Telegram reactions
- Independent customer sessions
- Browser-based QR authentication
- Explicit forwarding consent
- Persistent message mappings
- Session restoration
- Worker supervision
- Duplicate delivery protection
- Encrypted local storage

## Architecture

- Python application and routing engine
- Node.js WhatsApp workers
- Baileys WhatsApp integration
- Telegram Bot API
- SQLite persistent storage
- HTML, CSS and JavaScript onboarding interface
- FFmpeg and Cairo media processing
- Docker packaging

## Requirements

- Python 3.14
- Node.js 24
- FFmpeg
- Cairo
- Telegram bot token
- Participating WhatsApp account
- macOS for the encrypted local launcher

## Installation

Create and activate a Python virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.lock.txt

Install WhatsApp worker dependencies:

    cd bridges/whatsapp
    npm ci
    cd ../..

Configure the environment using the supplied example
configuration. Never commit real credentials.

## Running OpenConnect

Mount the configured encrypted storage volume.

Start the application:

    ./deployment/start-local.sh --owners YOUR_TELEGRAM_ID

Complete QR authentication and explicitly approve
message forwarding.

Send /connect in the authorized WhatsApp self-chat
to begin communication.

## Commands

- /connect: Start an authorized conversation
- /stop: Stop message forwarding
- /revoke: Withdraw WhatsApp forwarding approval

To fully remove account access, unlink the OpenConnect
device from WhatsApp's Linked Devices settings.

## Testing

    python -m pytest -q

Run the consolidated validation suite:

    ./deployment/validate.sh

## Privacy and Security

OpenConnect uses customer-specific authentication
credentials, authorization checks and isolated workers.

Linking a WhatsApp account grants broad account access.
While forwarding is active, messages and personal notes
in the authorized WhatsApp self-chat may be forwarded.

Only participate with informed, explicit consent.

The local onboarding interface is not designed for
unrestricted public internet exposure.

## Limitations

- Experimental self-hosted software
- Unofficial WhatsApp integration using Baileys
- Not affiliated with WhatsApp, Meta or Telegram
- Not official platform-level interoperability
- Potential WhatsApp account restrictions
- No guaranteed exactly-once message delivery
- Fresh approval required after session restoration
- Public hosting and remote onboarding are not included
- Multi-customer production scalability is unverified

## Project Status

Experimental beta.

Development is currently focused on stability,
security and reliability rather than new features.

## License

MIT License. See [LICENSE](LICENSE).

## Multi-conversation support (v0.2.0)

OpenConnect supports multiple independent WhatsApp conversations
through native Telegram bot topics.

### Start topic mode

    ./deployment/start-local.sh --topics --owners YOUR_TELEGRAM_CHAT_ID

Enable Threaded Mode in BotFather before starting.

### Telegram commands

| Command | Description |
|---|---|
| /newcontact Name | Add a WhatsApp customer |
| /contacts | List registered customers |
| /resume | Resume an existing customer |
| /relink | Reauthenticate an existing customer |
| /cancelonboarding | Cancel onboarding |
| /directmedia | Enable single-customer media compatibility |
| /directmediaoff | Disable direct media |

### WhatsApp commands

| Command | Description |
|---|---|
| /approve CODE | Authorize forwarding |
| /connect | Start or resume messaging |
| /stop | Pause messaging |
| /revoke | Withdraw consent |

### Compatibility

Use an updated Telegram client supporting private bot topics.
Always select the intended customer topic before sending messages.

QR onboarding currently runs locally on the OpenConnect host.
OpenConnect is an unofficial, experimental integration and is
not affiliated with Telegram, WhatsApp or Meta.

### Feedback

Report bugs and suggestions through GitHub Issues.
Never include authentication credentials, approval codes,
private messages or session files in public reports.


## OpenConnect v0.3.0-beta.1

OpenConnect is a self-hosted messaging bridge connecting
Telegram and WhatsApp without requiring an additional
WhatsApp number or public inbound server ports.

### Features

- Remote phone-number pairing
- Independent Telegram contact topics
- Private WhatsApp conversation groups
- Bidirectional text and multimedia messaging
- Animated sticker conversion
- Replies, reactions and polls
- Generic Telegram sender labels
- Deleted-group recovery
- Single-participant privacy enforcement

### Security and limitations

OpenConnect uses unofficial WhatsApp linked-device integration
through Baileys. It is not affiliated with WhatsApp, Meta,
or Telegram.

Linked-device authorization grants account-level access.
OpenConnect is designed to relay only explicitly authorized
conversations.

Messages crossing the bridge do not retain end-to-end
encryption across both platforms.

This is beta software. WhatsApp protocol changes may affect
availability and compatibility.

### Testing

- Python: 175 passing tests
- JavaScript: 16 passing tests
- Total: 191 passing automated tests

