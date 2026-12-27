import test from 'node:test';
import assert from 'node:assert/strict';
import { soloGroup, matchesChat } from './private_group.js';
const group = '123456789@g.us';
const own = new Set(['123@s.whatsapp.net', '456@lid']);
const norm = x => x;
const metadata = {id: group, size: 1, participants: [{id: '456@lid'}]};
test('only the linked account is permitted', () => {
    assert.equal(soloGroup(metadata, group, own, norm), true);
    assert.equal(soloGroup({...metadata, participants: [{id:'other@lid'}]}, group, own, norm), false);
    assert.equal(soloGroup({...metadata, participants: [...metadata.participants, {id:'other@lid'}]}, group, own, norm), false);
    assert.equal(soloGroup({...metadata, size: 2}, group, own, norm), false);
    assert.equal(soloGroup({...metadata, linkedParent:'999@g.us'}, group, own, norm), false);
    assert.equal(soloGroup({...metadata, id:'999@g.us'}, group, own, norm), false);
});
test('group route never falls back to self-chat or other groups', () => {
    assert.equal(matchesChat({remoteJid: group}, group, own, norm), true);
    assert.equal(matchesChat({remoteJid: '123@s.whatsapp.net'}, group, own, norm), false);
    assert.equal(matchesChat({remoteJid: '999@g.us'}, group, own, norm), false);
    assert.equal(matchesChat({remoteJid: '999@g.us', remoteJidAlt:group}, group, own, norm), false);
    assert.equal(matchesChat({remoteJid: '123@s.whatsapp.net'}, null, own, norm), true);
});
