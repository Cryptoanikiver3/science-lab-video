function validateFeed(d,now=Date.now()){
 const langs=["ja","en","zh-Hans","es"],id=/^[A-Z0-9-]+-EP\d{2,3}$/;
 const date=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))&&/Z$|[+-]\d\d:\d\d$/.test(v);
 const loc=v=>v&&langs.every(l=>typeof v[l]==="string"&&v[l].trim()&&v[l].length<=1000);
 const seen=new Set(),videos=new Set();
 if(!d||d.schema!==1||!Number.isInteger(d.revision)||d.revision<1||!date(d.updatedAt)||Date.parse(d.updatedAt)>now||!Array.isArray(d.episodes)||!Array.isArray(d.papers))return false;
 for(const e of d.episodes){
 if(!e||!id.test(e.id)||seen.has(e.id)||!Number.isInteger(e.number)||e.number<1||!loc(e.title)||!loc(e.summary)||!["planned","in_progress","scheduled","published"].includes(e.state))return false;seen.add(e.id);
 if(e.state!=="published"){if("videos" in e||"publishedAt" in e||"verifiedAt" in e)return false;continue;}
 if(!date(e.publishedAt)||!date(e.verifiedAt)||Date.parse(e.publishedAt)>Date.parse(e.verifiedAt)||Date.parse(e.verifiedAt)>now||e.publicVerified!==true||e.playbackVerified!==true||!e.videos||Object.keys(e.videos).length!==4)return false;
 for(const l of langs){const v=e.videos[l];if(!v)return false;for(const kind of ["main","short"]){const x=v[kind];if(typeof x!=="string"||! /^[A-Za-z0-9_-]{11}$/.test(x)||videos.has(x))return false;videos.add(x);}}
 }
 for(const p of d.papers){if(!p||p.state!=="preprint"||p.publicApproved!==true||!loc(p.title)||!date(p.publishedAt)||Date.parse(p.publishedAt)>now||!p.files||!["ja","en"].every(l=>typeof p.files[l]==="string"&&/^papers\/[A-Za-z0-9._-]+\.pdf$/.test(p.files[l])))return false;}
 return true;
}
