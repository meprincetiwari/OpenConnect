import test from 'node:test';
import assert from 'node:assert/strict';
import { readGroupMetadata } from './group_read_retry.js';
import { polishGroup } from './group_polish.js';
const error = statusCode => Object.assign(new Error('test'), {output:{statusCode}});
const pause = async () => {};
test('temporary metadata failure recovers', async () => {
 let n=0; const meta={id:'123@g.us'};
 assert.equal(await readGroupMetadata({groupMetadata:async()=>{if(++n===1)throw error(500);return meta;}},meta.id,()=>true,pause),meta);
 assert.equal(n,2);
});
test('persistent failure has bounded attempts', async()=>{
 let n=0; await assert.rejects(readGroupMetadata({groupMetadata:async()=>{n++;throw error(500);}},'123@g.us',()=>true,pause)); assert.equal(n,3);
});
test('explicit missing group response preserved', async()=>{
 let n=0; await assert.rejects(readGroupMetadata({groupMetadata:async()=>{n++;throw error(404);}},'123@g.us',()=>true,pause),e=>e.output.statusCode===404); assert.equal(n,1);
});
test('connection change aborts retry', async()=>{
 let active=true,n=0; await assert.rejects(readGroupMetadata({groupMetadata:async()=>{n++;throw error(500);}},'123@g.us',()=>active,async()=>{active=false;})); assert.equal(n,1);
});
test('existing group does not reset invite or avatar',async()=>{
 const calls=[];const sock={groupRevokeInvite:async()=>calls.push('invite'),updateProfilePicture:async()=>calls.push('avatar')};
 await polishGroup(sock,'123@g.us',async()=>({memberAddMode:false,joinApprovalMode:true,restrict:true,desc:'Private OpenConnect conversation. Keep this chat just for you.'}),()=>assert.fail('warning'),Buffer.alloc(0),false);
 assert.deepEqual(calls,[]);
});
test('existing group still blocks unsafe membership',async()=>{
 await assert.rejects(polishGroup({},'123@g.us',async()=>{throw Error('unsafe');},()=>{},Buffer.alloc(0),false));
});
