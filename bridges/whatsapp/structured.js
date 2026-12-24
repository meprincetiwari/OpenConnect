function clean(value) {
    return String(value || '')
        .replace(/[\r\n]/g, ' ')
        .slice(0, 256);
}

function escapeVCard(value) {
    return clean(value)
        .replace(/\\/g, '\\\\')
        .replace(/;/g, '\\;')
        .replace(/,/g, '\\,');
}

export function buildStructuredContent(payload) {

    switch (payload.type) {

        case 'location': {

            const latitude = Number(payload.latitude);
            const longitude = Number(payload.longitude);

            if (
                !Number.isFinite(latitude) ||
                !Number.isFinite(longitude) ||
                Math.abs(latitude) > 90 ||
                Math.abs(longitude) > 180
            ) {
                throw new Error('Invalid location');
            }

            return {
                location: {
                    degreesLatitude: latitude,
                    degreesLongitude: longitude,
                    name: clean(payload.name),
                    address: clean(payload.address)
                }
            };
        }

        case 'contact': {

            const name = clean(payload.name);
            const phone = clean(payload.phone);

            if (!name || !/^\+?[0-9]{7,15}$/.test(phone)) {
                throw new Error('Invalid contact');
            }

            const vcard = [
                'BEGIN:VCARD',
                'VERSION:3.0',
                `FN:${escapeVCard(name)}`,
                `TEL;TYPE=CELL:${phone}`,
                'END:VCARD'
            ].join('\r\n');

            return {
                contacts: {
                    displayName: name,
                    contacts: [{ vcard }]
                }
            };
        }

        case 'poll': {

            const question = clean(payload.question);
            const options = payload.options;

            if (
                !question ||
                !Array.isArray(options) ||
                options.length < 2 ||
                options.length > 10 ||
                options.some(
                    option => typeof option !== 'string' ||
                    !option.trim()
                )
            ) {
                throw new Error('Invalid poll');
            }

            const values = options.map(clean);

            if (new Set(values).size !== values.length) {
                throw new Error('Duplicate poll options');
            }

            return {
                poll: {
                    name: question,
                    values,
                    selectableCount: payload.multiple
                        ? 0
                        : 1
                }
            };
        }

        default:
            throw new Error('Unsupported structured message');
    }
}

export function extractStructured(message) {

    const content = message.message || {};

    if (content.locationMessage) {

        const location = content.locationMessage;

        return {
            type: 'location',
            latitude: location.degreesLatitude,
            longitude: location.degreesLongitude,
            name: location.name || '',
            address: location.address || ''
        };
    }

    const cards = content.contactsArrayMessage?.contacts ||
        (
            content.contactMessage
                ? [content.contactMessage]
                : []
        );

    if (cards.length) {

        return {
            type: 'contacts',
            cards: cards.map(card => ({
                name: card.displayName || 'Contact',
                vcard: card.vcard || ''
            }))
        };
    }

    const poll =
        content.pollCreationMessage ||
        content.pollCreationMessageV2 ||
        content.pollCreationMessageV3;

    if (poll) {

        return {
            type: 'poll',
            question: poll.name,
            options: (poll.options || []).map(
                option => option.optionName
            ),
            multiple: poll.selectableOptionsCount !== 1
        };
    }

    return null;
}
