// Fail closed: a bound group must contain exactly the linked account.
export function soloGroup(meta, jid, identities, normalize) {
    if (!meta || meta.id !== jid || !/^\d+(?:-\d+)?@g\.us$/.test(jid) ||
        meta.isCommunity || meta.isCommunityAnnounce || meta.linkedParent || meta.suspended ||
        !Array.isArray(meta.participants) || meta.participants.length !== 1 ||
        (meta.size != null && Number(meta.size) !== 1)) return false;
    const p = meta.participants[0];
    return [p?.id, p?.lid, p?.phoneNumber].filter(x => typeof x === 'string')
        .some(x => identities.has(normalize(x)));
}
export function matchesChat(key, group, identities, normalize) {
    if (group) return key?.remoteJid === group &&
        (!key.remoteJidAlt || key.remoteJidAlt === group);
    return [key?.remoteJid, key?.remoteJidAlt].filter(Boolean)
        .some(x => identities.has(normalize(x)));
}
