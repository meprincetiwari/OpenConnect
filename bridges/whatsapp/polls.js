import { createHash } from 'node:crypto';

const polls = new Map();
const lastVotes = new Map();

export function rememberPoll(message) {

    const content = message?.message;

    const poll =
        content?.pollCreationMessage ||
        content?.pollCreationMessageV2 ||
        content?.pollCreationMessageV3;

    const id = message?.key?.id;

    if (!poll || !id) return;

    polls.set(id, {
        content,
        question: poll.name,
        options: (poll.options || []).map(
            option => option.optionName
        )
    });
}

export function getStoredPoll(key) {
    return polls.get(key?.id)?.content;
}

export function clearPolls() {
    polls.clear();
    lastVotes.clear();
}

export function extractVotes(key, updates) {

    const poll = polls.get(key?.id);

    if (!poll) return [];

    const results = [];

    for (const update of updates || []) {

        // Only the authenticated customer's own votes.
        if (!update.pollUpdateMessageKey?.fromMe) continue;

        const selected = update.vote?.selectedOptions;

        if (!Array.isArray(selected)) continue;

        const hashes = selected.map(
            value => Buffer.from(value).toString('hex')
        );

        const options = poll.options.filter(option => {

            const hash = createHash('sha256')
                .update(option)
                .digest('hex');

            return hashes.includes(hash);
        });

        if (selected.length && !options.length) continue;

        const voteKey = key.id;

        const signature = JSON.stringify(options);

        if (lastVotes.get(voteKey) === signature) continue;

        lastVotes.set(voteKey, signature);

        results.push({
            id: update.pollUpdateMessageKey.id,
            type: 'poll_vote',
            question: poll.question,
            options
        });
    }

    return results;
}
