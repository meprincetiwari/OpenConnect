import makeWASocket, {
    DisconnectReason,
    useMultiFileAuthState,
    Browsers
} from '@whiskeysockets/baileys';

import qrcode from 'qrcode-terminal';
import pino from 'pino';
import express from 'express';
import dotenv from 'dotenv';
import { timingSafeEqual } from 'node:crypto';

dotenv.config();

process.umask(0o077);

const PORT = Number(process.env.BRIDGE_PORT || 8001);
const TOKEN = process.env.BRIDGE_TOKEN;

if (!TOKEN) {
    throw new Error('BRIDGE_TOKEN is required');
}

let socket = null;
const incomingQueue = [];
const seenMessages = new Set();
let connected = false;
let reconnectTimer = null;

const logger = pino({
    level: 'silent'
});

async function connectWhatsApp() {

    const { state, saveCreds } =
        await useMultiFileAuthState('./auth');

    socket = makeWASocket({
        auth: state,
        logger,
        browser: Browsers.macOS('OpenConnect'),
        syncFullHistory: false,
        shouldSyncHistoryMessage: () => false,
        markOnlineOnConnect: false
    });

    socket.ev.on('creds.update', saveCreds);

    socket.ev.on('connection.update', (update) => {

        const {
            connection,
            lastDisconnect,
            qr
        } = update;

        if (qr) {
            console.log('\nScan this QR using WhatsApp.');
            qrcode.generate(qr, { small: true });
        }

        if (connection === 'open') {

            connected = true;

            console.log(
                '\nWHATSAPP CONNECTION ESTABLISHED'
            );
        }

        if (connection === 'close') {

            connected = false;

            const code =
                lastDisconnect?.error?.output?.statusCode;

            console.log('WhatsApp disconnected:', code);

            if (
                code === DisconnectReason.restartRequired
                && !reconnectTimer
            ) {
                reconnectTimer = setTimeout(() => {

                    reconnectTimer = null;

                    connectWhatsApp().catch(() => {
                        console.error('Reconnect failed');
                    });

                }, 3000);
            } else {
                console.log(
                    'Check the linked device and restart manually.'
                );
            }
        }
    });

    socket.ev.on('messages.upsert', async ({ messages, type }) => {

        if (type !== 'notify') return;

        const allowed = process.env.WHATSAPP_TEST_JID;

        for (const message of messages) {

            if (!message.message) continue;
            if (message.key.fromMe) continue;
            if (!allowed) continue;
            const remoteJid = message.key.remoteJid;

            if (!remoteJid) continue;

            if (
                !remoteJid.endsWith('@lid') &&
                !remoteJid.endsWith('@s.whatsapp.net')
            ) {
                continue;
            }

            const identities = [
                remoteJid,
                message.key.remoteJidAlt
            ].filter(Boolean);

            const mapping =
                socket.signalRepository?.lidMapping;

            if (
                !identities.includes(allowed) &&
                mapping
            ) {
                try {
                    if (remoteJid.endsWith('@lid')) {
                        const pn =
                            await mapping.getPNForLID(remoteJid);

                        if (pn) identities.push(pn);
                    }

                    if (typeof mapping.getLIDForPN === 'function') {
                        const allowedLid =
                            await mapping.getLIDForPN(allowed);

                        if (allowedLid === remoteJid) {
                            identities.push(allowed);
                        }
                    }

                } catch {
                    console.log(
                        '[DEBUG] Identity mapping unavailable'
                    );
                }
            }

            if (!identities.includes(allowed)) {
                console.log(
                    '[DEBUG] Unmatched sender blocked'
                );
                continue;
            }

            console.log(
                '[DEBUG] Authorized sender matched'
            );

            const text =
                message.message.conversation ||
                message.message.extendedTextMessage?.text;

            if (!text) continue;

            const id = message.key.id;

            if (!id || seenMessages.has(id)) continue;
            if (text.length > 3000) continue;

            if (incomingQueue.length >= 100) {
                console.log('Incoming test queue full');
                continue;
            }

            seenMessages.add(id);

            if (seenMessages.size > 1000) {
                seenMessages.delete(
                    seenMessages.values().next().value
                );
            }

            incomingQueue.push({
                id,
                sender: allowed,
                text
            });

            console.log(
                'INCOMING AUTHORIZED TEST MESSAGE RECEIVED'
            );
        }
    });
}

const app = express();

app.use(express.json({ limit: '16kb' }));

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

app.get('/health', (req, res) => {

    res.json({
        service: 'OpenConnect WhatsApp Bridge',
        connected,
        mode: 'private-test',
        platform: 'whatsapp'
    });
});

app.post('/send', async (req, res) => {

    if (!connected || !socket) {
        return res.status(503).json({
            error: 'WhatsApp is not connected'
        });
    }

    const { recipient, text } = req.body || {};

    const allowed = process.env.WHATSAPP_TEST_JID;

    if (
        !allowed ||
        typeof recipient !== 'string' ||
        recipient !== allowed
    ) {
        return res.status(403).json({
            error: 'Recipient not authorized'
        });
    }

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

        const result = await socket.sendMessage(
            recipient,
            { text }
        );

        res.json({
            accepted: true,
            message_id: result?.key?.id || null
        });

    } catch {

        res.status(502).json({
            error: 'WhatsApp delivery request failed'
        });
    }
});


app.get('/incoming', (req, res) => {

    res.json({
        messages: incomingQueue.slice(0, 20)
    });
});

app.post('/incoming/ack', (req, res) => {

    const id = req.body?.id;

    const index = incomingQueue.findIndex(
        message => message.id === id
    );

    if (index !== -1) {
        incomingQueue.splice(index, 1);
    }

    res.json({ acknowledged: index !== -1 });
});

app.listen(PORT, '127.0.0.1', () => {

    console.log(
        `OpenConnect WhatsApp Bridge: port ${PORT}`
    );

    connectWhatsApp().catch(() => {

        console.error('WhatsApp initialization failed');
    });
});
