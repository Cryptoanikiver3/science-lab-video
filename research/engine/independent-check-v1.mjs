import fs from 'node:fs';
const actual=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const profiles={equal:Array(10).fill(40),moderate:[10,15,20,25,30,40,50,60,80,100],unequal:[0,5,10,15,20,30,50,70,100,200]};
let max=0,count=0;
for(const [profile,x] of Object.entries(profiles))for(const transfer of [0,5,10,15]){
 const n=x.length,total=x.reduce((a,b)=>a+b,0),tax_rate=transfer/(total/n);
 // Integer rational numerators avoid floating-point ambiguity at the poverty boundary.
 const y=x.map(a=>a*(total-n*transfer)+transfer*total).sort((a,b)=>a-b),sum=y.reduce((a,b)=>a+b,0);
 const gini=y.reduce((a,b,i)=>a+(2*i-n+1)*b,0)/(n*sum);
 const expected={tax_rate,gini,poverty:y.filter(a=>a<20*total).length/n,mean_net:sum/(n*total),budget_residual:sum/total-total};
 const row=actual.rows.find(a=>a.profile===profile&&a.transfer===transfer);if(!row)throw Error('missing row');
 for(const [k,v] of Object.entries(expected)){const d=Math.abs(v-row[k]);if(!Number.isFinite(d)||d>1e-12)throw Error(k);max=Math.max(max,d);count++;}
}
if(actual.rows.length!==12||actual.publish!==false)throw Error('scope mismatch');
console.log(JSON.stringify({implementation:'Node sorted-rank Gini and integer numerators',rows:12,metrics:count,max_abs_diff:max,tolerance:1e-12,pass:true}));
