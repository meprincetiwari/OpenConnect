import makeWASocket, {
    DisconnectReason,
    useMultiFileAuthState,
    jidNormalizedUser,
    generateMessageIDV2,
    Browsers
} from '@whiskeysockets/baileys';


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
import { readFileSync, writeFileSync, renameSync } from 'node:fs';
import { join } from 'node:path';
import { soloGroup, matchesChat } from './private_group.js';
import { polishGroup } from './group_polish.js';
import { readGroupMetadata } from './group_read_retry.js';
import { labelTelegramText, labelTelegramMedia } from './telegram_label.js';
const groupAvatar = Buffer.from('/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAQDAwMDAgQDAwMEBAQFBgoGBgUFBgwICQcKDgwPDg4MDQ0PERYTDxAVEQ0NExoTFRcYGRkZDxIbHRsYHRYYGRj/2wBDAQQEBAYFBgsGBgsYEA0QGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBgYGBj/wAARCAIAAgADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwD5fooor1j5UKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooq7pOkatr2rw6Toel3up3827yrSygaaWTapY7UUEnABJwOgJoApV6L8P/gX8UPiXBFe+GfDMx0t5EQ6peMLe2ALshdWfBlVSjbvLDkYxjJAP1L8F/2PdE0KC28R/FNIdZ1R445U0T/l2spA+7EjK2LhsBQVI8vlxiQFWH1VWE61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ffVFfIfg74v+LvCPlWv2r+1NMTC/YrwltijaMRv95MKuAOVGSdpr6N8I/Ezwj4z2w6XqPk3pz/oF2BFN/EflGSH4UsdpbAxnFc8qbifJ43KK+E95q8e6/XsdfRRRUHlhRRRQB8p/HLwj/wAI78Rn1S2TFlrG65Xn7swI81eWJPLB84A/eYH3a8xr7L+JnhH/AITP4c3mlwpuvYv9Js+cfvkBwv3gPmBZMk4G7PavjSuqnK6Pvskxn1jDqMvijo/0f9dgooorQ9gKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKACiiigAooooAKKKKAPTvCPxy8XeHdttqj/wBvWQz8l3IRMv3j8s2CTywzuDcKANte++EfiZ4R8Z7YdL1Hyb05/wBAuwIpv4j8oyQ/CljtLYGM4r40qSCee1uorm2mkhnicSRyxsVZGByGBHIIPOazlTTPGxuSYfEXlFcsvL9Ufe1FfMfg74+eIdG8qy8TRf21ZLhfPyEuY1+UZ3dJMAMcNhmJ5evdfDPxC8I+LYYf7I1m3NzLwLGdhHcBgu5hsPLYGclcrwcE4NYSg4nyeLyvEYXWcbrutv8AgHT18cfFiwTTvjPr9ugjAa4E/wC7VgMyIsh+8zHOXOecE5wFGFH1J4q8d+F/BtqZNc1OOOcpvjs4/nnl4bGEHIBKkbjhc8EivjjXNZvvEPiO91vUZN9zdytK+CSFz0VckkKowAM8AAdq0op3uevw3QqKcqrVo2t66mfRRRW59cFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQAUUUUAFFFFABRRRQB//Z', 'base64');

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
let pairingRequested = false;
let approvalNotice = null;
let sessionEpoch = 0;
const authDirectory = join(process.env.OPENCONNECT_AUTH_ROOT || './customer_sessions', SESSION_ID);
const groupFile = join(authDirectory, 'openconnect-private-group.json');
let groupJid = null;
let groupPending = false;
let groupBlocked = false;
let groupProvisioning = false;
try {
    const saved = JSON.parse(readFileSync(groupFile, 'utf8'));
    if (saved.pending === true) groupPending = true;
    else if (typeof saved.jid === 'string' && /^\d+(?:-\d+)?@g\.us$/.test(saved.jid)) groupJid = saved.jid;
    else throw new Error('Invalid private group binding');
} catch (error) {
    if (error.code !== 'ENOENT') throw error;
}
function blockGroup() {
    groupBlocked = true;
    forwardingApproved = false;
    approvalRevoked = true;
    approvalCode = null;
    chatActive = false;
    sessionEpoch++;
    incomingQueue.length = 0;
    clearPolls();
    clearReplyMessages();
}
async function checkedGroup(sock = socket) {
    if (!groupJid || groupPending || groupBlocked || !connected || sock !== socket)
        throw new Error('Private group unavailable');
    const epoch = sessionEpoch;
    try {
        const jid = groupJid;
        const current = () => sock === socket && epoch === sessionEpoch && !groupBlocked && connected && groupJid === jid;
        const meta = approvalCode && !forwardingApproved
            ? await readGroupMetadata(sock, jid, current)
            : await sock.groupMetadata(jid);
        if (sock !== socket || epoch !== sessionEpoch || groupBlocked || !connected ||
            !soloGroup(meta, groupJid, ownIdentities, normalize)) throw new Error('Unsafe private group');
        return meta;
    } catch (error) {
        if (sock === socket && epoch === sessionEpoch) blockGroup();
        throw error;
    }
}
async function provisionGroup() {
    if (groupPending || groupBlocked || groupProvisioning) throw new Error('Private group setup unavailable');
    groupProvisioning = true;
    const sock = socket;
    const epoch = sessionEpoch;
    const current = () => sock === socket && connected && !groupBlocked && sessionEpoch === epoch;
    try {
        if (!current()) throw new Error('Connection changed');
        if (groupJid) {
            const oldJid = groupJid;
            let meta;
            try {
                meta = await readGroupMetadata(sock, oldJid, current);
            } catch (error) {
                const status = Number(error?.output?.statusCode ?? error?.data?.statusCode ?? error?.statusCode);
                // Only explicit missing/access-denied responses can trigger replacement.
                if (![403, 404, 410, 500].includes(status)) {
                    console.warn('[GROUP] Metadata temporarily unavailable; binding retained');
                    throw error;
                }
                const groups = await sock.groupFetchAllParticipating();
                if (!current() || !groups || typeof groups !== 'object' || Array.isArray(groups) ||
                    Object.prototype.hasOwnProperty.call(groups, oldJid) ||
                    Object.values(groups).some(g => g?.id === oldJid)) {
                    throw new Error('Group membership loss not confirmed');
                }
                // Replace only the stored binding, never credentials or other chats.
                // Atomic intent prevents duplicate creation after an ambiguous response.
                const tmp = groupFile + '.new';
                writeFileSync(tmp, JSON.stringify({pending: true, previous: oldJid}), {flag: 'wx', mode: 0o600});
                renameSync(tmp, groupFile);
                groupPending = true;
                groupJid = null;
                console.log('[GROUP] Previous group unavailable and absent from participating groups; replacing');
            }
            if (groupJid) {
                if (!current() || !soloGroup(meta, oldJid, ownIdentities, normalize)) {
                    blockGroup();
                    throw new Error('Unsafe private group');
                }
                return meta;
            }
        }
        if (!current()) throw new Error('Connection changed');
        if (!groupPending) {
            writeFileSync(groupFile, JSON.stringify({pending: true}), {flag: 'wx', mode: 0o600});
            groupPending = true;
        }
        const result = await sock.groupCreate('OpenConnect', []);
        if (!current() || typeof result?.id !== 'string' ||
            !/^\d+(?:-\d+)?@g\.us$/.test(result.id)) throw new Error('Group creation not confirmed');
        const tmp = groupFile + '.new';
        writeFileSync(tmp, JSON.stringify({jid: result.id}), {flag: 'wx', mode: 0o600});
        renameSync(tmp, groupFile);
        groupJid = result.id;
        groupPending = false;
        return await checkedGroup(sock);
    } finally {
        groupProvisioning = false;
    }
}

async function permittedChat(key, sock) {
    if (groupPending || groupBlocked || groupProvisioning || !connected || sock !== socket ||
        !matchesChat(key, groupJid, ownIdentities, normalize)) return false;
    if (!groupJid) return true;
    try { await checkedGroup(sock); return true; } catch { return false; }
}

const generatedIds = new Set();

async function sendInternal(text, replyTo = null) {
    return sendInternalContent({ text }, replyTo);
}

async function sendInternalContent(content, replyTo = null) {
    const id = generateMessageIDV2(socket.user?.id);

    generatedIds.add(id);

    if (groupPending || groupBlocked || groupProvisioning) throw new Error('Group unavailable');
    const sock = socket;
    if (groupJid) await checkedGroup(sock);
    const result = await sock.sendMessage(
        groupJid || selfJid,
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
        markOnlineOnConnect: false,
        cachedGroupMetadata: async jid => {
            if (jid === groupJid) return checkedGroup(sock);
            return undefined;
        }
    });

    socket = sock;

    sock.ev.on('creds.update', saveCreds);
    sock.ev.on('group-participants.update', update => {
        if (sock === socket && update.id === groupJid) blockGroup();
    });

    sock.ev.on('connection.update', async update => {

        const {
            connection,
            lastDisconnect,
            qr
        } = update;

        if (qr) {
            onboardingQR = qr;

            console.log('[ONBOARDING] Authentication challenge available');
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

            approvalNotice = null;
            groupBlocked = false;
            console.log('[ONBOARDING] Waiting for customer consent');

            console.log('\nCUSTOMER CONNECTED');
            console.log('Self-chat identity initialized');
        }

        if (connection === 'close') {

            connected = false;
            onboardingQR = null;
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

    sock.ev.on('messages.reaction', async reactions => {

        if (!connected || !chatActive) return;

        for (const { key, reaction } of reactions) {

            if (!reaction?.key?.fromMe) continue;

            if (!await permittedChat(key, sock) || !chatActive) continue;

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

    sock.ev.on('messages.update', async updates => {

        if (!connected || !chatActive) return;

        for (const { key, update } of updates) {

            if (!update.pollUpdates) continue;

            if (!await permittedChat(key, sock) || !chatActive) continue;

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

            if (!await permittedChat(message.key, sock)) continue;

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
                ((!groupJid && command === `/approve ${approvalCode}`) ||
                 (approvalNotice === approvalCode && command === "START"))
            ) {

                seenMessages.add(id);

                forwardingApproved = true;
                approvalCode = null;

                if (approvalNotice === null) {
                    await sendInternal('Approved. Send /connect to start chatting.');
                }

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

            if (command === '/connect' || command === 'START') {
                seenMessages.add(id);

                if (!chatActive) sessionEpoch++;
                chatActive = true;

                incomingQueue.push({
                    id,
                    type: 'connected'
                });

                try {
                    await sendInternal(
                        'Connected! Send a message to chat. Reply STOP to pause.'
                    );
                } catch {
                    console.error('Status message failed');
                }

                continue;
            }

            if (command === '/stop' || command === 'STOP') {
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
        req.path !== '/onboarding/pairing' &&
        req.path !== '/onboarding/approval-notice' &&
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
            connected && approvalCode && !groupJid && !groupPending
                ? `/approve ${approvalCode}`
                : null
    });
});

// Both endpoints remain on the bearer-authenticated loopback worker.
app.post('/onboarding/pairing', async (req, res) => {
    res.set('Cache-Control', 'no-store');
    const phone = req.body?.phone;
    if (typeof phone !== 'string' || !/^[1-9][0-9]{7,14}$/.test(phone)) {
        return res.status(400).json({ error: 'Invalid international number' });
    }
    if (connected || !socket || !onboardingQR || pairingRequested ||
        socket.authState?.creds?.registered !== false) {
        return res.status(409).json({ error: 'Pairing unavailable' });
    }
    pairingRequested = true;
    const sock = socket;
    try {
        const code = await sock.requestPairingCode(phone);
        if (typeof code !== 'string' || !/^[A-Za-z0-9]{8}$/.test(code)) {
            return res.status(502).json({ error: 'Invalid pairing response' });
        }
        if (sock !== socket || connected) {
            return res.status(409).json({ error: 'Pairing state changed' });
        }
        res.json({ session_id: SESSION_ID, code });
    } catch {
        // Do not log phone numbers, codes or raw Baileys errors.
        res.status(502).json({ error: 'WhatsApp refused pairing' });
    }
});

app.post('/onboarding/approval-notice', async (req, res) => {
    res.set('Cache-Control', 'no-store');
    if (!connected || !selfJid || req.body?.identity !== selfJid) {
        return res.status(409).json({ error: 'Identity unavailable or changed' });
    }
    if (forwardingApproved && groupJid && !groupBlocked) return res.json({ session_id: SESSION_ID });
    if (forwardingApproved) return res.status(409).json({ error: 'Unexpected approval state' });
    if (!approvalCode || approvalRevoked) {
        return res.status(409).json({ error: 'No pending approval' });
    }
    const code = approvalCode;
    if (approvalNotice === code) return res.json({ session_id: SESSION_ID });
    approvalNotice = code;
    try {
        const previousGroup = groupJid;
        await provisionGroup();
        const newGroup = groupJid !== previousGroup;
        const groupSocket = socket;
        await polishGroup(groupSocket, groupJid, () => checkedGroup(groupSocket),
            label => console.warn('[GROUP] Optional setting unavailable:', label), groupAvatar, newGroup);
        if (approvalCode !== code || groupBlocked) throw new Error('Approval changed');
        await sendInternal(
            '*Welcome to OpenConnect* 👋\n\n' +
            'This linked device can access account data. Only this chat is relayed to Telegram.\n' +
            'Reply *START* to agree, *STOP* to pause, or /revoke to withdraw. Unlink in WhatsApp to end device access.'
        );
        res.json({ session_id: SESSION_ID });
    } catch (error) {
        const status = Number(error?.output?.statusCode ?? error?.statusCode);
        console.warn('[GROUP] Setup failed; status:', Number.isInteger(status) ? status : 'unknown',
            'pending:', groupPending, 'blocked:', groupBlocked);
        if (approvalNotice === code) approvalNotice = null;
        res.status(502).json({ error: 'Private group setup or notice failed' });
    }
});

app.get('/health', (req, res) => {

    res.json({
        service: 'OpenConnect Customer Session',
        session_id: SESSION_ID,
        forwarding_approved: forwardingApproved,
        whatsapp_identity: connected ? selfJid : null,
        disconnect_code: lastDisconnectCode,
        pairing_ready: !connected && Boolean(onboardingQR) && !pairingRequested,
        connected,
        chat_active: chatActive,
        mode: groupJid ? 'private-group' : 'self-chat-experiment',
        group_setup_blocked: groupPending || groupBlocked,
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
            labelTelegramText(text),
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
        content = labelTelegramMedia(buildMediaContent(req.body));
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
                ? 'Connected! Send a message to chat. Reply STOP to pause.'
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

app.get('/incoming', async (req, res) => {
    if (groupPending || groupBlocked) return res.status(403).json({error: 'Private group unavailable'});
    if (groupJid && incomingQueue.length) {
        try { await checkedGroup(); } catch { return res.status(403).json({error: 'Private group unavailable'}); }
    }
    if (!forwardingApproved) return res.status(403).json({error: 'Approval required'});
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
