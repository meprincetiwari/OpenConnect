// Retry reads only. Never retry group creation or permission mutations.
export async function readGroupMetadata(sock, jid, current, pause = ms => new Promise(r => setTimeout(r, ms))) {
    for (let attempt = 0; attempt < 3; attempt++) {
        if (!current()) throw new Error('Group connection changed');
        try {
            const meta = await sock.groupMetadata(jid);
            if (!current()) throw new Error('Group connection changed');
            return meta;
        } catch (error) {
            const status = Number(error?.output?.statusCode ?? error?.data?.statusCode ?? error?.statusCode);
            if (!current() || attempt === 2 || [401,403,404,410].includes(status)) throw error;
            await pause(500 * (attempt + 1));
        }
    }
}
