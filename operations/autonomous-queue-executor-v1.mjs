import fs from 'node:fs';
import assert from 'node:assert/strict';
export function select(queue, now) {
 if(!Number.isFinite(Date.parse(now))) throw Error('invalid time');
 const ids=new Set();
 for(const x of queue.items) {
  if(ids.has(x.id)||!Number.isFinite(x.priority)||!['ready','blocked','waiting','done','running'].includes(x.status)) throw Error('invalid queue');
  ids.add(x.id);
  if(x.status==='waiting'&&!Number.isFinite(Date.parse(x.not_before_jst))) throw Error('invalid waiting condition');
 }
 return [...queue.items].sort((a,b)=>a.priority-b.priority||a.id.localeCompare(b.id)).find(x=>(x.status==='ready'||(x.status==='waiting'&&Date.parse(x.not_before_jst)<=Date.parse(now)))&&(!x.depends_on||x.depends_on.every(id=>queue.items.find(y=>y.id===id)?.status==='done')))||null;
}
export function captionPlan(report) {
 if(report.run_id!==48038814404||report.observed_boundaries!==59||!report.all_languages_complete||report.results.length!==4)throw Error('incomplete V10 evidence');
 const rows=report.results.flatMap(r=>r.rows.map(x=>({language:r.language,...x})));
 if(rows.length!==59||new Set(report.results.map(r=>r.language)).size!==4)throw Error('invalid boundary inventory');
 const eligible=[],held=[];
 for(const r of rows){
  const e=r.existing, key={language:r.language,format:r.format,scene:r.scene,cue_start_ms:r.cue_start_ms,cue_end_ms:r.cue_end_ms,old_ms:r.existing_boundary_ms};
  if(e.status==='screen_outside_150ms'&&r.score>=.97&&Number.isFinite(e.candidate_mid_ms)&&e.candidate_mid_ms>=r.cue_start_ms+1000&&e.candidate_mid_ms<=r.cue_end_ms-1000&&!(r.alternatives||[]).length)eligible.push({...key,proposed_ms:e.candidate_mid_ms,delta_ms:e.candidate_mid_ms-r.existing_boundary_ms,asr_score:r.score});
  else held.push({...key,reason:e.status==='screen_within_150ms'?'unchanged_within_screen':e.status==='unresolved_anchor'?'unresolved_anchor':'not_high_confidence_or_guarded'});
 }
 return {schema:1,run_id:report.run_id,source_count:rows.length,proposed_count:eligible.length,held_count:held.length,eligible,held,scope:'Source-scene-relative candidate timestamps only. Exact final SRT mapping, reading speed, text preservation, overlap checks and human listening remain required.',actual_listening:false,lexical_alignment_verified:false,publish:false};
}
export function selftest(){
 const q={items:[{id:'A',priority:1,status:'blocked'},{id:'B',priority:2,status:'waiting',not_before_jst:'2026-12-09T11:18:00+09:00'},{id:'C',priority:3,status:'ready'}]};
 assert.equal(select(q,'2026-12-08T20:00:00+09:00').id,'C');
 assert.equal(select(q,'2026-12-09T11:18:00+09:00').id,'B');
 assert.equal(select({items:[{id:'A',priority:1,status:'done'},{id:'B',priority:2,status:'ready',depends_on:['A']}]},'2026-12-08T20:00:00+09:00').id,'B');
 assert.equal(select({items:[{id:'A',priority:1,status:'running'},{id:'B',priority:2,status:'ready',depends_on:['A']}]},'2026-12-08T20:00:00+09:00'),null);
 assert.throws(()=>select({items:[{id:'A',priority:1,status:'waiting'}]},'2026-12-08T20:00:00+09:00'));
 assert.throws(()=>select({items:[q.items[0],q.items[0]]},'2026-12-08T20:00:00+09:00'));
 assert.throws(()=>captionPlan({run_id:48038814404,observed_boundaries:58}));
 return 7;
}
const tests=selftest();
const q=JSON.parse(fs.readFileSync('operations/autonomous-work-queue.json','utf8'));
const chosen=select(q,process.argv[2]||new Date().toISOString());
const result={tests,selected:chosen?.id??null,action:chosen?.action??null,handled:false,publish:false};
if(chosen?.id==='Q01'){
 const r=JSON.parse(fs.readFileSync(chosen.input,'utf8'));
 result.candidate_plan=captionPlan(r);
 result.handled=true;
}
console.log('QUEUE_EXECUTOR_V1 '+JSON.stringify(result));
