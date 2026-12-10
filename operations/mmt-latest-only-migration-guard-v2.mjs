// MMT latest-only migration guard; pure read-only planner. No API calls or writes.
// Inputs must be independently verified from complete authorized inventory; no inferred gate values.
export function planLatestOnlyMigration(manifest, inventory, gates) {
  const fail=(reason)=>({eligible:false,reason,deleteIds:[],publishIds:[]});
  const languages=["ja","en","zh","es"], kinds=["main","short"];
  if(!gates||gates.ownerDeleteAuthorized!==true||gates.rights!==true||gates.technicalPlaybackVerified!==true||gates.actualListening!==true||gates.quotaVerified!==true||gates.finalAttribution!==true||gates.candidateAdopted!==true) return fail("required_gate");
  if(!Array.isArray(manifest)||manifest.length!==8||!inventory||inventory.complete!==true||!Array.isArray(inventory.videos))return fail("incomplete_inventory");
  const validId=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{11}$/.test(x);
  const validChannel=x=>typeof x==="string"&&/^UC[A-Za-z0-9_-]{22}$/.test(x);
  const validHash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const unique=x=>new Set(x).size===x.length;
  if(!unique(inventory.videos.map(x=>x.id))||inventory.videos.some(x=>!validId(x.id)||!validChannel(x.channelId)))return fail("bad_inventory_identity");
  if(!unique(manifest.map(x=>x.oldMarker))||!unique(manifest.map(x=>x.candidateMarker))||!unique(manifest.flatMap(x=>[x.oldMarker,x.candidateMarker])))return fail("duplicate_marker");
  if(!unique(manifest.flatMap(x=>[x.oldHash,x.candidateHash]))||manifest.some(x=>!validHash(x.oldHash)||!validHash(x.candidateHash)))return fail("bad_hash_identity");
  const matches=(v,m)=>typeof v.description==="string"&&v.description.split(/\r?\n/).some(line=>line.trim()===m);
  const ready=v=>v.privacy==="private"&&v.upload==="processed"&&v.processing==="succeeded"&&v.scheduled===false&&v.durationPresent===true;
  const oldIds=[],newIds=[],channels=[],targets=[];
  for(const l of languages){
    const channelRows=manifest.filter(x=>x.language===l);
    if(channelRows.length!==2||!validChannel(channelRows[0].channelId)||channelRows.some(x=>x.channelId!==channelRows[0].channelId))return fail("channel_mapping");
    channels.push(channelRows[0].channelId);
    for(const k of kinds){
      const rows=channelRows.filter(x=>x.kind===k);if(rows.length!==1)return fail("slot_mapping");
      const r=rows[0],prefix=`SCIENCE-LAB-MMT-EP01-${l}-${k}-`;
      if(r.oldMarker!==prefix+r.oldHash.slice(0,16)||r.candidateMarker!==prefix+r.candidateHash.slice(0,16))return fail("marker_hash_mismatch");
      const old=inventory.videos.filter(v=>matches(v,r.oldMarker)),latest=inventory.videos.filter(v=>matches(v,r.candidateMarker));
      if(old.length!==1||latest.length!==1)return fail("not_exactly_one_of_each");
      if(old[0].channelId!==r.channelId||latest[0].channelId!==r.channelId||old[0].id===latest[0].id)return fail("wrong_channel_or_same_id");
      if(!ready(old[0])||!ready(latest[0])||latest[0].attributionVerified!==true)return fail("not_private_processed_or_credit_missing");
      oldIds.push(old[0].id);newIds.push(latest[0].id);targets.push({oldId:old[0].id,candidateId:latest[0].id,channelId:r.channelId,oldMarker:r.oldMarker,candidateMarker:r.candidateMarker});
    }
  }
  if(!unique(channels)||!unique([...oldIds,...newIds]))return fail("nonunique_targets");
  return {eligible:true,reason:"predelete_checks_passed",deleteIds:oldIds,publishIds:[],candidateIds:newIds,targets,requiresFreshPostDeleteInventory:true,ownerDevicePlayback:"post_publication"};
}
export function verifyLatestOnlyAfterDeletion(plan, inventory){
 const fail=()=>({eligible:false,publishIds:[]});
 if(!plan?.eligible||!Array.isArray(plan.deleteIds)||!Array.isArray(plan.candidateIds)||!Array.isArray(plan.targets)||plan.targets.length!==8||plan.deleteIds.length!==8||plan.candidateIds.length!==8||new Set([...plan.deleteIds,...plan.candidateIds]).size!==16||inventory?.complete!==true||!Array.isArray(inventory.videos)||new Set(inventory.videos.map(v=>v.id)).size!==inventory.videos.length)return fail();
 const matches=(v,m)=>typeof v.description==="string"&&v.description.split(/\r?\n/).some(line=>line.trim()===m);
 for(let i=0;i<8;i++){
 const t=plan.targets[i];if(t.oldId!==plan.deleteIds[i]||t.candidateId!==plan.candidateIds[i])return fail();
 if(inventory.videos.some(v=>v.id===t.oldId||matches(v,t.oldMarker)))return fail();
 const rows=inventory.videos.filter(v=>v.id===t.candidateId||matches(v,t.candidateMarker));
 if(rows.length!==1)return fail();
 const v=rows[0];if(v.id!==t.candidateId||v.channelId!==t.channelId||!matches(v,t.candidateMarker)||v.privacy!=="private"||v.processing!=="succeeded"||v.upload!=="processed"||v.scheduled!==false||v.durationPresent!==true||v.attributionVerified!==true)return fail();
 }
 return {eligible:true,publishIds:[...plan.candidateIds]};
}
