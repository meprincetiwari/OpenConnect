// Only operate on the already bound, verified solo group.
export async function polishGroup(sock, jid, verify, warn, avatar, newGroup = true) {
    const steps = [
        ['member permissions', 'groupMemberAddMode', ['admin_add'], m => m.memberAddMode !== false],
        ['join approval', 'groupJoinApprovalMode', ['on'], m => m.joinApprovalMode !== true],
        ['edit permissions', 'groupSettingUpdate', ['locked'], m => m.restrict !== true],
        ['description', 'groupUpdateDescription', ['Private OpenConnect conversation. Keep this chat just for you.'], m => m.desc !== 'Private OpenConnect conversation. Keep this chat just for you.'],
        ['old invite link', 'groupRevokeInvite', [], () => newGroup],
        ['profile picture', 'updateProfilePicture', [avatar], () => newGroup],
    ];
    let meta = await verify(); // membership failures must propagate
    for (const [label, method, args, needed] of steps) {
        if (!needed(meta)) continue;
        try {
            if (typeof sock[method] !== 'function') throw new Error('Unavailable');
            await sock[method](jid, ...args);
        } catch { warn(label); } // optional WhatsApp settings must not break working chat
        meta = await verify();
    }
}
