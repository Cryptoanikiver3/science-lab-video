// SCIENCE LAB bounded development helper; no network, secrets, publishing or scheduler.
// Queue candidates are advisory. Caller must recheck dependency, rights, budget and permissions.
// Usage: node operations/autonomy-dispatch-audit-v1.mjs queue.json state.json [attempts.json]
import fs from "node:fs";
import {pathToFileURL} from "node:url";
export function audit(queue,state,attempts=[]){
 if(!Array.isArray(queue.items)||!queue.items.length)throw Error("missing queue");
 const ids=queue.items.map(x=>x.id);
 if(new Set(ids).size!==ids.length)throw Error("duplicate task IDs");
 if(queue.items.some(x=>!Number.isFinite(x.priority)))throw Error("invalid priority");
 const known=new Set(["ready","running","verifying","failed","blocked","waiting","done"]);
 if(queue.items.some(x=>!known.has(String(x.status).toLowerCase())))throw Error("unknown status");
 const tried=new Set(attempts.map(x=>x.id));
 const eligible=queue.items.filter(x=>String(x.status).toLowerCase()==="ready"&&!tried.has(x.id)).sort((a,b)=>a.priority-b.priority||a.id.localeCompare(b.id)).map(x=>x.id);
 const substantive=attempts.filter(x=>["computation","artifact","code","verification","platform"].includes(x.kind)&&x.evidence&&x.readback===true&&x.newResult===true).map(x=>x.id);
 const stage=queue.items.find(x=>x.id==="Q01")?.staging_v2;
 const inconsistency=stage?.scheduled_pass===true&&state?.autonomous_queue?.scheduled_execution_verified===false;
 return {eligible,next:eligible[0]??null,substantive,readOnly:substantive.length===0,continueRequired:substantive.length===0&&eligible.length>0,stagingRecorded:stage?.scheduled_pass===true,stagingRepeatRequired:stage?.scheduled_pass!==true,ledgerInconsistency:inconsistency,publicationAuthorized:false};
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){const [q,s,a]=process.argv.slice(2);if(!q||!s)throw Error("queue and state required");console.log(JSON.stringify(audit(JSON.parse(fs.readFileSync(q,"utf8")),JSON.parse(fs.readFileSync(s,"utf8")),a?JSON.parse(fs.readFileSync(a,"utf8")):[]),null,2));}
