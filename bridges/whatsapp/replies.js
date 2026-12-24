const messages = new Map();

const MAX_MESSAGES = 1000;

export function rememberMessage(message) {

    const id = message?.key?.id;

    if (!id || !message?.message) return;

    messages.set(id, message);

    while (messages.size > MAX_MESSAGES) {

        messages.delete(
            messages.keys().next().value
        );
    }
}


export function getQuotedMessage(id) {

    if (!id) return undefined;

    return messages.get(id);
}


export function extractReplyId(message) {

    const content = message?.message || {};

    for (const item of Object.values(content)) {

        if (!item || typeof item !== 'object') {
            continue;
        }

        const context = item.contextInfo;

        if (context?.stanzaId) {
            return context.stanzaId;
        }
    }

    return null;
}


export function clearReplyMessages() {

    messages.clear();
}
