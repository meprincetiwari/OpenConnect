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

- Python 3.12–3.14
- Node.js 24
- FFmpeg and Cairo
- Git
- A Telegram bot

Linux and macOS are supported. No public IP address,
port forwarding or external web hosting is required.

## Installation

```bash
git clone https://github.com/meprincetiwari/OpenConnect.git
cd OpenConnect
./install.sh
```

Follow the interactive setup instructions.

The installer prepares dependencies, private storage
and Telegram configuration automatically.

To start OpenConnect again:

```bash
./install.sh --start
```

Supported platforms: Ubuntu/Debian with Python 3.12–3.14,
and macOS with Homebrew.

Keep OpenConnect running while using it. For continuous
availability, run it on an always-on computer or server.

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
