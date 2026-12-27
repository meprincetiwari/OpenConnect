## [0.3.0-beta.1] - 2026-12-28

### Added
- Remote WhatsApp phone-number pairing.
- Dedicated private WhatsApp conversations without an additional number.
- Automatic recovery of deleted private groups.
- Single-participant group isolation.
- Generic Telegram sender identification.
- Simplified customer consent and conversation activation.
- Group metadata verification retries.
- Group privacy configuration.

### Improved
- Linux self-hosted deployment compatibility.
- Session recovery and onboarding reliability.
- Animated sticker compatibility.
- Public dependency manifest.
- Customer privacy and conversation isolation.

### Fixed
- Repeated group invitation resets during recovery.
- Unnecessary group profile picture updates.
- Deleted-group recovery failures.
- Hardcoded personal sender branding.
- Missing multimedia dependencies.

### Validation
- 175 Python automated tests passed.
- 16 JavaScript automated tests passed.
- Live bidirectional messaging and animated sticker testing.

### Known limitations
- WhatsApp integration uses the unofficial Baileys library.
- Private conversations appear as WhatsApp groups.
- WhatsApp controls message alignment and native group controls.
- Linked-device authorization and explicit forwarding consent are required.
- Service recovery may require customer approval.
- Voice and video call bridging is not supported.
- Broader reliability and independent security testing remain pending.

# Changelog

## v0.2.0-beta.1 — 2026-12-25

### Added
- Independent Telegram topics for multiple WhatsApp customers.
- Dynamic customer onboarding through QR authentication.
- Persistent conversation mappings.
- Customer management and session recovery commands.
- Expired session relinking.
- Optional direct-media compatibility mode.
- Improved customer approval and connection instructions.

### Improved
- Onboarding failure handling.
- Duplicate account protection.
- Customer isolation and authorization.
- Unsupported reaction handling.
- Existing multimedia delivery.

### Known limitations
- QR onboarding requires access to the OpenConnect host.
- Telegram private-topic compatibility varies by client.
- Direct-media mode supports one active customer at a time.
- Large media conversions may delay subsequent messages.
- WhatsApp connectivity relies on the unofficial Baileys integration.
- This is experimental self-hosted beta software.

## v0.1.0-beta.1

- Initial beta release.
- Bidirectional Telegram and WhatsApp messaging.
- Photos, videos, documents, voice messages and stickers.
- Animated sticker conversion.
- Customer consent and session management.
