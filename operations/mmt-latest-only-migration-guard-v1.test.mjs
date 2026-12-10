import assert from 'node:assert/strict';
import { planLatestOnlyMigration, verifyLatestOnlyAfterDeletion } from './mmt-latest-only-migration-guard-v1.mjs';

const manifest=[], videos=[];
let seq=0;
for(const [i,language] of ['ja','en','zh','es'].entries()) {
 const channelId='UC'+String(i+1).padStart(22,'0');
 for(const kind of ['main','short']){
  const oldHash=(++seq).toString(16).padStart(16,'0')+'0'.repeat(48);
  const candidateHash=(++seq).toString(16).padStart(16,'0')+'1'.repeat(48);
  const prefix='SCIENCE-LAB-MMT-EP01-'+language+'-'+kind+'-';
  const oldMarker=prefix+oldHash.slice(0,16),candidateMarker=prefix+candidateHash.slice(0,16);
  manifest.push({language,kind,channelId,oldHash,candidateHash,oldMarker,candidateMarker});
  for(const [n,description] of [[seq-1,oldMarker],[seq,candidateMarker]]) videos.push({id:String(n).padStart(11,'0'),channelId,description,privacy:'private',upload:'processed',processing:'succeeded',scheduled:false,durationPresent:true,attributionVerified:true});
 }
}
const gates={ownerDeleteAuthorized:true,rights:true,devicePlayback:true,quotaVerified:true,finalAttribution:true,candidateAdopted:true};
const inv={complete:true,videos};
const clone=structuredClone;
let n=0;
function check(label,fn){assert.ok(fn(),label);n++;}
const p=planLatestOnlyMigration(manifest,inv,gates);
check('valid plan',()=>p.eligible&&p.deleteIds.length===8&&p.candidateIds.length===8&&p.publishIds.length===0);
for(const key of Object.keys(gates))check('gate '+key,()=>!planLatestOnlyMigration(manifest,inv,{...gates,[key]:false}).eligible);
check('incomplete',()=>!planLatestOnlyMigration(manifest,{...inv,complete:false},gates).eligible);
for(const [label,edit] of [
 ['missing candidate',v=>v.splice(1,1)],
 ['duplicate marker',v=>v.push({...v[1],id:'99999999999'})],
 ['duplicate ID',v=>v[1].id=v[0].id],
 ['wrong channel',v=>v[1].channelId=v[4].channelId],
 ['old public',v=>v[0].privacy='public'],
 ['scheduled',v=>v[1].scheduled=true],
 ['unprocessed',v=>v[1].processing='processing'],
 ['missing credit',v=>v[1].attributionVerified=false],
 ['substring',v=>v[1].description+='extra'],
 ['both markers',v=>v[1].description+='\n'+v[0].description]
]){
 const v=clone(videos);edit(v);check(label,()=>!planLatestOnlyMigration(manifest,{complete:true,videos:v},gates).eligible);
}
const latest={complete:true,videos:videos.filter(v=>p.candidateIds.includes(v.id))};
check('old present',()=>!verifyLatestOnlyAfterDeletion(p,inv).eligible);
check('all old absent',()=>verifyLatestOnlyAfterDeletion(p,latest).publishIds.length===8);
check('incomplete post',()=>!verifyLatestOnlyAfterDeletion(p,{...latest,complete:false}).eligible);
for(const [label,edit] of [
 ['old marker under new ID',v=>v.push({...v[0],id:'99999999999',description:p.targets[0].oldMarker})],
 ['wrong channel after',v=>v[0].channelId=v[2].channelId],
 ['duplicate candidate after',v=>v.push({...v[0],id:'99999999999'})],
 ['candidate changed marker',v=>v[0].description='wrong'],
 ['candidate already public',v=>v[0].privacy='public'],
 ['attribution changed',v=>v[0].attributionVerified=false],
 ['partial deletion',v=>v.push(videos[0])]
]){
 const v=clone(latest.videos);edit(v);check(label,()=>!verifyLatestOnlyAfterDeletion(p,{complete:true,videos:v}).eligible);
}
console.log(JSON.stringify({test_count:n,passed:n,fixture:'synthetic, no platform writes',publish:false}));
