// Bounded SCIENCE LAB queue audit. No network, secrets, publishing, or job execution.
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';
export function audit(queue,state,attempts=[]){
 const items=queue.items;
 if(!Array.isArray(items)||!items.length||new Set(items.map(x=>x.id)).size!==items.length)throw Error('invalid queue IDs');
 const known=new Set(['ready','running','verifying','failed','blocked','waiting','done']);
 if(items.some(x=>!Number.isFinite(x.priority)||!known.has(x.status)))throw Error('invalid queue status or priority');
 if(!Array.isArray(attempts))throw Error('invalid attempts');
 const tried=new Set(attempts.map(x=>x.id));
 const eligible=items.filter(x=>x.status==='ready'&&!tried.has(x.id)).sort((a,b)=>a.priority-b.priority||a.id.localeCompare(b.id)).map(x=>({id:x.id,action:x.action}));
 const stage=items.find(x=>x.id==='Q01')?.staging_v2;
 const a=stage?.scheduled_evidence,b=state.publication?.staging_v2_scheduled;
 const stagingRecorded=stage?.scheduled_pass===true&&state.publication?.private_drive_staging?.scheduled_pass===true&&!!a?.id&&a.id===b?.id&&a.receipt_sha256===b?.receipt_sha256&&a.receipt_sha256===stage.receipt_sha256&&a.receipt_byte_match===true;
 const substantive=attempts.filter(x=>['computation','artifact','code','verification','platform'].includes(x.kind)&&typeof x.evidence==='string'&&x.evidence.trim()&&x.readback===true&&x.newResult===true&&x.kind!=='verification_only_read').map(x=>x.id);
 return {eligible,next:eligible[0]?.id??null,substantive,readOnly:substantive.length===0,continueRequired:substantive.length===0&&eligible.length>0,stagingRecorded,stagingRepeatRequired:!stagingRecorded,stagingIndependentProof:stagingRecorded&&state.autonomous_queue?.scheduled_execution_verified===true,ledgerInconsistency:stage?.scheduled_pass===true&&!stagingRecorded,publicationAuthorized:false};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){const [q,s,a]=process.argv.slice(2);if(!q||!s)throw Error('queue and state required');console.log(JSON.stringify(audit(JSON.parse(fs.readFileSync(q,'utf8')),JSON.parse(fs.readFileSync(s,'utf8')),a?JSON.parse(fs.readFileSync(a,'utf8')):[]),null,2));}
