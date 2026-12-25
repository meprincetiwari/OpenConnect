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
