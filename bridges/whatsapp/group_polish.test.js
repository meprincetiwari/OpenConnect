import test from 'node:test';
import assert from 'node:assert/strict';
import { polishGroup } from './group_polish.js';
test('settings target only bound group; no member add or removal', async () => {
 const calls=[]; const sock={};
 for(const m of ['groupMemberAddMode','groupJoinApprovalMode','groupSettingUpdate','groupUpdateDescription','groupRevokeInvite','updateProfilePicture']) sock[m]=async (...a)=>calls.push([m,...a]);
 await polishGroup(sock,'123@g.us',async()=>({}),()=>assert.fail('unexpected warning'),Buffer.from('image'));
 assert.equal(calls.length,6); assert.ok(calls.every(x=>x[1]==='123@g.us'));
 assert.deepEqual(calls[0],['groupMemberAddMode','123@g.us','admin_add']);
 assert.deepEqual(calls[1],['groupJoinApprovalMode','123@g.us','on']);
});
test('unsafe membership aborts before any mutation',async()=>{
 let calls=0; await assert.rejects(polishGroup({groupMemberAddMode:()=>calls++},'123@g.us',async()=>{throw Error('unsafe')},()=>{},Buffer.alloc(0))); assert.equal(calls,0);
});
test('optional unsupported settings warn without disabling safe group',async()=>{
 const warnings=[]; await polishGroup({},'123@g.us',async()=>({}),x=>warnings.push(x),Buffer.alloc(0)); assert.equal(warnings.length,6);
});
