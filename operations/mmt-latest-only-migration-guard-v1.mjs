// MMT latest-only migration guard; pure read-only planner. No API calls or writes.
// Inputs must be independently verified from complete authorized inventory; no inferred gate values.
export function planLatestOnlyMigration(manifest, inventory, gates) {
  const fail=(reason)=>({eligible:false,reason,deleteIds:[],publishIds:[]});
  const languages=["ja","en","zh","es"], kinds=["main","short"];
  if(!gates||gates.ownerDeleteAuthorized!==true||gates.rights!==true||gates.devicePlayback!==true||gates.quotaVerified!==true||gates.finalAttribution!==true||gates.candidateAdopted!==true) return fail("required_gate");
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
  const oldIds=[],newIds=[],channels=[];
  for(const l of languages){
    const channelRows=manifest.filter(x=>x.language===l);
    if(channelRows.length!==2||!validChannel(channelRows[0].channelId)||channelRows.some(x=>x.channelId!==channelRows[0].channelId))return fail("channel_mapping");
    channels.push(channelRows[0].channelId);
    for(const k of kinds){
      const rows=channelRows.filter(x=>x.kind===k);if(rows.length!==1)return fail("slot_mapping");
      const r=rows[0],prefix=`SCIENCE-LAB-MMT-EP01-${l}-${k}-`;
      if(r.oldMarker!==prefix+r.oldHash||r.candidateMarker!==prefix+r.candidateHash)return fail("marker_hash_mismatch");
      const old=inventory.videos.filter(v=>matches(v,r.oldMarker)),latest=inventory.videos.filter(v=>matches(v,r.candidateMarker));
      if(old.length!==1||latest.length!==1)return fail("not_exactly_one_of_each");
      if(old[0].channelId!==r.channelId||latest[0].channelId!==r.channelId||old[0].id===latest[0].id)return fail("wrong_channel_or_same_id");
      if(!ready(old[0])||!ready(latest[0])||latest[0].attributionVerified!==true)return fail("not_private_processed_or_credit_missing");
      oldIds.push(old[0].id);newIds.push(latest[0].id);
    }
  }
  if(!unique(channels)||!unique([...oldIds,...newIds]))return fail("nonunique_targets");
  return {eligible:true,reason:"predelete_checks_passed",deleteIds:oldIds,publishIds:[],candidateIds:newIds,requiresFreshPostDeleteInventory:true};
}
export function verifyLatestOnlyAfterDeletion(plan, inventory){
  if(!plan?.eligible||!Array.isArray(plan.deleteIds)||!Array.isArray(plan.candidateIds)||plan.deleteIds.length!==8||plan.candidateIds.length!==8||new Set([...plan.deleteIds,...plan.candidateIds]).size!==16||inventory?.complete!==true||!Array.isArray(inventory.videos))return {eligible:false,publishIds:[]};
  if(plan.deleteIds.some(id=>inventory.videos.some(v=>v.id===id)))return {eligible:false,publishIds:[]};
  const rows=plan.candidateIds.map(id=>inventory.videos.filter(v=>v.id===id));
  if(rows.some(a=>a.length!==1||a[0].privacy!=="private"||a[0].processing!=="succeeded"||a[0].upload!=="processed"||a[0].scheduled!==false||a[0].durationPresent!==true||a[0].attributionVerified!==true))return {eligible:false,publishIds:[]};
  return {eligible:true,publishIds:[...plan.candidateIds]};
}
