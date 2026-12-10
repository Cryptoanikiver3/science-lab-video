// SCIENCE LAB: fail-closed pre-production rights manifest validator V1.
// Inventory must be independently derived from actual asset/evidence bytes, not copied from manifest.
// No legal or release clearance is implied by passing this check.
import fs from 'node:fs';
export function gate(manifest,inventory){
 const errors=[];const validString=x=>typeof x==="string"&&x.trim().length>0;const hash=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
 if(!manifest||manifest.schema!==1||!validString(manifest.episode)||!Array.isArray(manifest.assets)||!inventory||inventory.episode!==manifest.episode||!Array.isArray(inventory.assets)||!inventory.assets.length)return {pass:false,errors:["invalid_or_empty_inputs"]};
 const required=["script","voice","font","visual","data"];const kinds=["script","voice","font","visual","data","opening","music","sfx","model","thumbnail"];const seen=new Map();
 for(const a of manifest.assets){
  if(!a||!validString(a.id)||seen.has(a.id)){errors.push("invalid_or_duplicate_manifest_id");continue;}seen.set(a.id,a);
  if(!kinds.includes(a.kind)||!hash(a.sha256)||!validString(a.source)||!validString(a.version)||!validString(a.rights_basis)||!validString(a.evidence_ref)||!hash(a.evidence_sha256)||!validString(a.reviewed_by)||!validString(a.reviewed_at)||!Number.isFinite(Date.parse(a.reviewed_at)))errors.push(a.id+":missing_provenance");
  if(a.status!=="verified"||a.commercial_use!==true||a.intended_use_allowed!==true||a.third_party_checks!=="cleared"||a.conditions_met!==true||a.additional_cost_jpy!==0)errors.push(a.id+":rights_or_cost_not_cleared");
  if(!["required","not_required"].includes(a.attribution)||a.attribution==="required"&&!validString(a.credit))errors.push(a.id+":attribution_missing");
 }
 const used=new Set();const usedKinds=new Set();
 for(const i of inventory.assets){
  if(!i||!validString(i.id)||used.has(i.id)){errors.push("invalid_or_duplicate_inventory_id");continue;}used.add(i.id);
  const a=seen.get(i.id);if(!a||!hash(i.sha256)||i.sha256!==a.sha256||i.kind!==a.kind||i.evidence_sha256!==a.evidence_sha256)errors.push(i.id+":unregistered_or_hash_mismatch");else usedKinds.add(i.kind);
 }
 for(const k of required)if(!usedKinds.has(k))errors.push("missing_kind:"+k);
 for(const k of seen.keys())if(!used.has(k))errors.push(k+":not_in_render_inventory");
 return {pass:errors.length===0,errors,scope:"manifest/inventory consistency only; no independent legal determination or publication approval"};
}
export function selftest(){
 const kinds=["script","voice","font","visual","data","music"];const h="a".repeat(64),e="b".repeat(64);
 const m={schema:1,episode:"SYNTHETIC-TEST",assets:kinds.map(k=>({id:k,kind:k,sha256:h,source:"synthetic test only",version:"1",rights_basis:"fixture only",evidence_ref:"fixture only",evidence_sha256:e,reviewed_by:"fixture",reviewed_at:"2026-12-10T00:00:00+09:00",status:"verified",commercial_use:true,intended_use_allowed:true,third_party_checks:"cleared",conditions_met:true,additional_cost_jpy:0,attribution:"required",credit:"fixture credit"}))};
 const inv={episode:m.episode,assets:m.assets.map(({id,kind,sha256,evidence_sha256})=>({id,kind,sha256,evidence_sha256}))};let n=0;
 function check(ok,label){if(!ok)throw Error(label);n++;}
 check(gate(m,inv).pass,"valid fixture");
 for(const [key,val] of [["status","unknown"],["commercial_use",false],["intended_use_allowed",false],["third_party_checks","unknown"],["conditions_met",false],["additional_cost_jpy",1],["source",""],["evidence_ref",""],["evidence_sha256",""],["credit",""],["reviewed_by",""]]){const c=JSON.parse(JSON.stringify(m));c.assets[0][key]=val;check(!gate(c,inv).pass,key);}
 for(const key of ["sha256","evidence_sha256","kind","id"]){const i=JSON.parse(JSON.stringify(inv));i.assets[0][key]="changed";check(!gate(m,i).pass,key);}
 check(!gate(m,{...inv,assets:[]}).pass,"empty");
 check(!gate(m,{...inv,episode:"other"}).pass,"episode");
 check(!gate({...m,assets:m.assets.slice(1)},{...inv,assets:inv.assets.slice(1)}).pass,"missing script");
 check(!gate(m,{...inv,assets:[...inv.assets,inv.assets[0]]}).pass,"duplicate");
 check(!gate({...m,assets:[...m.assets,m.assets[0]]},inv).pass,"duplicate manifest");
 check(!gate(m,{...inv,assets:inv.assets.slice(0,-1)}).pass,"unused");
 return n;
}
const args=process.argv.slice(2);
if(args.length===1&&args[0]==='--selftest'){console.log(JSON.stringify({synthetic_checks:selftest(),publish:false}));}else if(args.length===2){const result=gate(JSON.parse(fs.readFileSync(args[0],'utf8')),JSON.parse(fs.readFileSync(args[1],'utf8')));console.log(JSON.stringify(result));if(!result.pass)process.exitCode=1;}else{console.error('Usage: node operations/preproduction-rights-gate-v1.mjs --selftest OR manifest.json independent-inventory.json');process.exitCode=2;}
