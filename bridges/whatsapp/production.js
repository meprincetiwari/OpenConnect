import makeWASocket, {
    DisconnectReason,
    useMultiFileAuthState,
    jidNormalizedUser,
    generateMessageIDV2,
    Browsers
} from '@whiskeysockets/baileys';

import qrcode from 'qrcode-terminal';

import {
    rememberMessage,
    getQuotedMessage,
    extractReplyId,
    clearReplyMessages
} from './replies.js';

import {
    rememberPoll,
    getStoredPoll,
    extractVotes,
    clearPolls
} from './polls.js';

import {
    buildStructuredContent,
    extractStructured
} from './structured.js';

import {
    buildMediaContent,
    extractMedia
} from './media.js';
import pino from 'pino';
import express from 'express';
import dotenv from 'dotenv';
import { timingSafeEqual, randomBytes } from 'node:crypto';

dotenv.config();

process.umask(0o077);

const PORT = Number(
    process.env.OPENCONNECT_WORKER_PORT || 8002
);

const SESSION_ID =
    process.env.OPENCONNECT_SESSION_ID || 'customer_a';

if (!/^[a-zA-Z0-9_-]{1,64}$/.test(SESSION_ID)) {
    throw new Error('Invalid session identifier');
}

if (
    !Number.isInteger(PORT) ||
    PORT < 1024 ||
    PORT > 65535
) {
    throw new Error('Invalid worker port');
}
const TOKEN = process.env.BRIDGE_TOKEN;

if (!TOKEN) {
    throw new Error('Bridge token missing');
}

let socket = null;
let connected = false;
let selfJid = null;
let lastDisconnectCode = null;
let sessionStartedAt = 0;
let chatActive = false;
let onboardingQR = null;
let forwardingApproved = false;
let approvalCode = null;
let approvalRevoked = false;
let sessionEpoch = 0;

const generatedIds = new Set();

async function sendInternal(text, replyTo = null) {
    return sendInternalContent({ text }, replyTo);
}

async function sendInternalContent(content, replyTo = null) {
    const id = generateMessageIDV2(socket.user?.id);

    generatedIds.add(id);

    const result = await socket.sendMessage(
        selfJid,
        content,
        {
            messageId: id,
            ...(getQuotedMessage(replyTo)
                ? { quoted: getQuotedMessage(replyTo) }
                : {})
        }
    );

    if (chatActive) {
        rememberMessage(result);
    }

    rememberPoll(result);

    return result;
}

const ownIdentities = new Set();
const seenMessages = new Set();
const incomingQueue = [];

const logger = pino({
    level: 'silent'
});

function normalize(jid) {

    if (!jid) return null;

    return jidNormalizedUser(jid);
}

async function connectCustomer() {

    const { state, saveCreds } =
        await useMultiFileAuthState(
            `${
        process.env.OPENCONNECT_AUTH_ROOT ||
        './customer_sessions'
    }/${SESSION_ID}`
        );

    const sock = makeWASocket({
        auth: state,
        getMessage: async key => getStoredPoll(key),
        logger,
        browser: Browsers.macOS('OpenConnect'),
        syncFullHistory: false,
        shouldSyncHistoryMessage: () => false,
        markOnlineOnConnect: false
    });

    socket = sock;

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', async update => {

        const {
            connection,
            lastDisconnect,
            qr
        } = update;

        if (qr) {
            onboardingQR = qr;

            console.log('\nCUSTOMER AUTHENTICATION');
            console.log('Scan using your own WhatsApp.');
            qrcode.generate(qr, { small: true });
        }

        if (connection === 'open') {

            selfJid = normalize(sock.user?.id);

            if (!selfJid) {
                console.error('Customer identity unavailable');
                return;
            }

            ownIdentities.clear();
            ownIdentities.add(selfJid);

            if (sock.user?.lid) {
                ownIdentities.add(
                    normalize(sock.user.lid)
                );
            }

            try {

                const mapping =
                    sock.signalRepository?.lidMapping;

                if (mapping?.getLIDForPN) {

                    const lid =
                        await mapping.getLIDForPN(selfJid);

                    if (lid) {
                        ownIdentities.add(normalize(lid));
                    }
                }

            } catch {
                console.log('Optional LID mapping unavailable');
            }

            sessionStartedAt =
                Math.floor(Date.now() / 1000);

            forwardingApproved = false;
            approvalRevoked = false;

            approvalCode = randomBytes(4)
                .toString('hex');

            onboardingQR = null;
            lastDisconnectCode = null;
            connected = true;

            console.log(
                'Customer approval command:',
                `/approve ${approvalCode}`
            );

            console.log('\nCUSTOMER CONNECTED');
            console.log('Self-chat identity initialized');
        }

        if (connection === 'close') {

            connected = false;
            forwardingApproved = false;
            approvalCode = null;
            clearPolls();
        clearReplyMessages();
            chatActive = false;
            sessionEpoch++;
            incomingQueue.length = 0;

            const code =
                lastDisconnect?.error?.output?.statusCode;

            lastDisconnectCode = code ?? null;
            console.log('Connection closed:', code);

            if (code === DisconnectReason.restartRequired) {

                setTimeout(() => {

                    connectCustomer().catch(() => {
                        console.error('Reconnect failed');
                    });

                }, 2000);

            } else {

                console.log(
                    'Session disconnected. Check linked devices.'
                );
            }
        }
    });


    const reactionStates = new Map();

    sock.ev.on('messages.reaction', reactions => {

        if (!connected || !chatActive) return;

        for (const { key, reaction } of reactions) {

            if (!reaction?.key?.fromMe) continue;

            const identities = [
                normalize(key.remoteJid),
                normalize(key.remoteJidAlt)
            ].filter(Boolean);

            if (!identities.some(
                id => ownIdentities.has(id)
            )) continue;

            const target = key.id;
            const emoji = reaction.text || '';

            if (!target) continue;

            const stateKey = `${sessionEpoch}:${target}`;

            if (reactionStates.get(stateKey) === emoji) {
                continue;
            }

            if (incomingQueue.length >= 100) continue;

            reactionStates.set(stateKey, emoji);

            if (reactionStates.size > 10000) {
                reactionStates.delete(
                    reactionStates.keys().next().value
                );
            }

            incomingQueue.push({
                id: `reaction:${target}:${Date.now()}`,
                type: 'reaction',
                target_id: target,
                emoji
            });

            console.log(
                '[SUCCESS] WhatsApp reaction detected'
            );
        }
    });

    sock.ev.on('messages.update', updates => {

        if (!connected || !chatActive) return;

        for (const { key, update } of updates) {

            if (!update.pollUpdates) continue;

            const identities = [
                normalize(key.remoteJid),
                normalize(key.remoteJidAlt)
            ].filter(Boolean);

            if (!identities.some(
                id => ownIdentities.has(id)
            )) continue;

            for (const vote of extractVotes(
                key,
                update.pollUpdates
            )) {

                if (!vote.id || incomingQueue.length >= 100) continue;

                incomingQueue.push(vote);

                console.log('[SUCCESS] WhatsApp poll vote detected');
            }
        }
    });

    sock.ev.on('messages.upsert', async ({ messages, type }) => {

        if (!connected || type !== 'notify') return;

        for (const message of messages) {

            if (!message.message) continue;

            const timestamp =
                Number(message.messageTimestamp || 0);

            if (timestamp < sessionStartedAt) continue;

            if (!message.key.fromMe) continue;

            const identities = [
                normalize(message.key.remoteJid),
                normalize(message.key.remoteJidAlt)
            ].filter(Boolean);

            const isSelfChat = identities.some(
                id => ownIdentities.has(id)
            );

            if (!isSelfChat) continue;

            const text =
                message.message.conversation ||
                message.message.extendedTextMessage?.text ||
                '';

            const id = message.key.id;

            if (
                !id ||
                generatedIds.has(id) ||
                seenMessages.has(id)
            ) continue;

            const command = text.trim();

            if (
                approvalCode &&
                !approvalRevoked &&
                command === `/approve ${approvalCode}`
            ) {

                seenMessages.add(id);

                forwardingApproved = true;
                approvalCode = null;

                await sendInternal(
                    '*OpenConnect — Approval successful* ✅\n\n' +
                    'Your WhatsApp connection has been authorized.\n\n' +
                    'Send */connect* to start chatting with your Telegram contact.\n\n' +
                    '*Available commands:*\n\n' +
                    '/connect — Start or resume chatting\n' +
                    '/stop — Pause conversation\n' +
                    '/revoke — Withdraw permission\n\n' +
                    'Please use this self-chat for your OpenConnect conversation.'
                );

                console.log(
                    '[SUCCESS] Customer explicitly approved forwarding'
                );

                continue;
            }

            if (command === '/revoke') {

                seenMessages.add(id);

                forwardingApproved = false;
                approvalRevoked = true;
                approvalCode = null;
                chatActive = false;

                sessionEpoch++;
                incomingQueue.length = 0;

                clearPolls();
                clearReplyMessages();

                await sendInternal(
                    'OpenConnect permission withdrawn.'
                );

                continue;
            }

            if (!forwardingApproved) continue;

            if (command === '/connect') {
                seenMessages.add(id);

                if (!chatActive) sessionEpoch++;
                chatActive = true;

                incomingQueue.push({
                    id,
                    type: 'connected'
                });

                try {
                    await sendInternal(
                        'Connected. Messages typed here will be shared with your Telegram contact. Send /stop to end.'
                    );
                } catch {
                    console.error('Status message failed');
                }

                continue;
            }

            if (text.trim() === '/stop') {
                seenMessages.add(id);

                chatActive = false;
                clearPolls();
        clearReplyMessages();
                sessionEpoch++;
                incomingQueue.length = 0;

                incomingQueue.push({
                    id,
                    type: 'disconnected'
                });

                try {
                    await sendInternal('Disconnected');
                } catch {
                    console.error('Status message failed');
                }

                continue;
            }

            if (!chatActive) continue;

            const epoch = sessionEpoch;

            const replyTo = extractReplyId(message);

            const structured = extractStructured(message);

            if (structured) {

                if (incomingQueue.length >= 100) continue;

                rememberMessage(message);

                if (structured.type === 'poll') {
                    rememberPoll(message);
                }

                seenMessages.add(id);

                incomingQueue.push({
                    id,
                    type: 'structured',
                    reply_to: replyTo,
                    payload: structured
                });

                console.log(
                    '[SUCCESS] Structured message received'
                );

                continue;
            }

            if (!text.trim()) {

                try {

                    const media = await extractMedia(message);

                    if (
                        media &&
                        connected &&
                        chatActive &&
                        epoch === sessionEpoch &&
                        !seenMessages.has(id) &&
                        incomingQueue.length < 5
                    ) {

                        seenMessages.add(id);
                        rememberMessage(message);

                        incomingQueue.push({
                            id,
                            type: 'media',
                            reply_to: replyTo,
                            media
                        });

                        console.log(
                            '[SUCCESS] Customer media received'
                        );
                    }

                } catch {
                    console.error(
                        '[ERROR] Media extraction failed'
                    );
                }

                continue;
            }

            const reply = text.trim();

            if (!reply || reply.length > 3000) continue;

            if (incomingQueue.length >= 100) continue;

            seenMessages.add(id);

            if (seenMessages.size > 1000) {
                seenMessages.delete(
                    seenMessages.values().next().value
                );
            }

            rememberMessage(message);

            incomingQueue.push({
                id,
                type: 'message',
                reply_to: replyTo,
                text: reply
            });

            console.log(
                '[SUCCESS] Customer self-chat reply detected'
            );
        }
    });
}

const app = express();

app.use(express.json({
    limit: '70mb'
}));

app.use((req, res, next) => {

    const supplied = Buffer.from(
        req.headers.authorization || ''
    );

    const expected = Buffer.from(`Bearer ${TOKEN}`);

    if (
        supplied.length !== expected.length ||
        !timingSafeEqual(supplied, expected)
    ) {
        return res.status(401).json({
            error: 'Unauthorized'
        });
    }

    next();
});

app.use((req, res, next) => {

    if (
        req.path !== '/health' &&
        req.path !== '/onboarding/qr' &&
        !forwardingApproved
    ) {
        return res.status(403).json({
            error: 'Customer approval required'
        });
    }

    next();
});

app.get('/onboarding/qr', (req, res) => {
    res.set('Cache-Control', 'no-store');

    res.json({
        session_id: SESSION_ID,
        qr: connected ? null : onboardingQR,
        connected,
        forwarding_approved: forwardingApproved,
        approval_command:
            connected && approvalCode
                ? `/approve ${approvalCode}`
                : null
    });
});

app.get('/health', (req, res) => {

    res.json({
        service: 'OpenConnect Customer Session',
        session_id: SESSION_ID,
        forwarding_approved: forwardingApproved,
        whatsapp_identity: connected ? selfJid : null,
        disconnect_code: lastDisconnectCode,
        connected,
        chat_active: chatActive,
        mode: 'self-chat-experiment',
        independent_gateway_account: false
    });
});

app.post('/send', async (req, res) => {

    if (!connected || !selfJid) {

        return res.status(503).json({
            error: 'Customer disconnected'
        });
    }

    if (!chatActive) {
        return res.status(409).json({
            error: 'Conversation not active'
        });
    }

    const text = req.body?.text;

    if (
        typeof text !== 'string' ||
        !text.trim() ||
        text.length > 3000
    ) {

        return res.status(400).json({
            error: 'Invalid message'
        });
    }

    try {

        const message = await sendInternal(
            text,
            req.body?.reply_to
        );

        res.json({
            accepted: true,
            message_id: message?.key?.id || null
        });

    } catch {

        res.status(502).json({
            error: 'Self-chat delivery request failed'
        });
    }
});

app.post('/send-media', async (req, res) => {

    if (!connected || !selfJid) {
        return res.status(503).json({
            error: 'Customer disconnected'
        });
    }

    if (!chatActive) {
        return res.status(409).json({
            error: 'Conversation not active'
        });
    }

    let content;

    try {
        content = buildMediaContent(req.body);
    } catch {
        return res.status(400).json({
            error: 'Invalid or unsupported media'
        });
    }

    try {

        const message = await sendInternalContent(
            content,
            req.body?.reply_to
        );

        res.json({
            accepted: true,
            message_id: message?.key?.id || null
        });

        console.log('[SUCCESS] Media accepted');

    } catch {

        res.status(502).json({
            error: 'Media delivery failed'
        });
    }
});

app.post('/send-structured', async (req, res) => {

    if (!connected || !selfJid) {
        return res.status(503).json({
            error: 'Customer disconnected'
        });
    }

    if (!chatActive) {
        return res.status(409).json({
            error: 'Conversation not active'
        });
    }

    let content;

    try {
        content = buildStructuredContent(req.body);
    } catch {
        return res.status(400).json({
            error: 'Invalid structured message'
        });
    }

    try {

        const result = await sendInternalContent(
            content,
            req.body?.reply_to
        );

        res.json({
            accepted: true,
            message_id: result?.key?.id || null
        });

    } catch {

        res.status(502).json({
            error: 'Structured message delivery failed'
        });
    }
});


app.post('/conversation/control', async (req, res) => {

    const action = req.body?.action;

    if (!['connect', 'disconnect'].includes(action)) {
        return res.status(400).json({
            error: 'Invalid action'
        });
    }

    if (!connected || !selfJid) {
        return res.status(503).json({
            error: 'Customer unavailable'
        });
    }

    const activate = action === 'connect';

    if (chatActive === activate) {
        return res.json({
            success: true,
            chat_active: chatActive,
            changed: false
        });
    }

    sessionEpoch++;
    chatActive = activate;

    if (!activate) {
        incomingQueue.length = 0;
        clearPolls();
        clearReplyMessages();
    }

    try {

        await sendInternal(
            activate
                ? 'Connected. Messages typed here will be shared with your Telegram contact. Send /stop to end.'
                : 'Disconnected'
        );

    } catch {

        chatActive = false;
        sessionEpoch++;
        incomingQueue.length = 0;

        return res.status(502).json({
            error: 'Connection notification failed'
        });
    }

    console.log(
        activate
            ? '[SUCCESS] Conversation initiated from Telegram'
            : '[SUCCESS] Conversation ended from Telegram'
    );

    return res.json({
        success: true,
        chat_active: chatActive,
        changed: true
    });
});

app.get('/incoming', (req, res) => {

    res.json({
        messages: incomingQueue.slice(0, 20)
    });
});

app.post('/incoming/ack', (req, res) => {

    const index = incomingQueue.findIndex(
        item => item.id === req.body?.id
    );

    if (index !== -1) {
        incomingQueue.splice(index, 1);
    }

    res.json({
        acknowledged: index !== -1
    });
});

app.listen(PORT, '127.0.0.1', () => {

    console.log(
        `Customer Session Bridge running on port ${PORT}`
    );

    connectCustomer().catch(() => {
        console.error('Customer initialization failed');
    });
});
