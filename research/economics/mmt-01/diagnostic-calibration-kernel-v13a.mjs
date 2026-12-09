// V13a: input-contract correction only. FY1994 deflator inflation is undefined in the pinned FY1994–2024 level series; no invented observation. FY1995–2024 exact; FY1996–2024 targets unchanged.
// MMT-01 V13 diagnostic regression kernel. Synthetic tests only in initial verification.
// No real-data execution or publication authorization. Caller must verify all pinned source/derived hashes and units before invoking.
export function calibrate(rows) {
 const keys=['gap','deflator','primary','debt'];
 if(!Array.isArray(rows)||rows.length!==31||rows.some((r,i)=>!r||r.year!==1994+i||keys.some(k=>i===0&&k==='deflator'?r[k]!==null:!Number.isFinite(r[k]))))throw Error('FY1994–2024 required; only FY1994 deflator growth must be null (not observed and never used)');
 const specs=[['gap',['gap']],['deflator',['deflator','gap']],['primary',['gap','debt']]];
 const mean=x=>x.reduce((a,b)=>a+b,0)/x.length;
 const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
 const fit=(data,cols,lambda)=>{
  const X=data.map(r=>r.x),Y=data.map(r=>r.y),mu=cols.map((_,i)=>mean(X.map(x=>x[i]))),sd=mu.map((m,i)=>Math.sqrt(mean(X.map(x=>(x[i]-m)**2)))),my=mean(Y);
  if(sd.some(x=>!(x>0)))throw Error('constant regressor');
  const Z=X.map(x=>x.map((v,i)=>(v-mu[i])/sd[i]));
  const A=cols.map((_,i)=>cols.map((__,j)=>Z.reduce((s,z)=>s+z[i]*z[j],0)+(i===j?lambda:0)));
  const b=cols.map((_,i)=>Z.reduce((s,z,j)=>s+z[i]*(Y[j]-my),0));
  for(let i=0;i<b.length;i++){let p=i;for(let j=i+1;j<b.length;j++)if(Math.abs(A[j][i])>Math.abs(A[p][i]))p=j;[A[p],A[i]]=[A[i],A[p]];[b[p],b[i]]=[b[i],b[p]];const d=A[i][i];if(Math.abs(d)<1e-12)throw Error('singular');for(let j=i;j<b.length;j++)A[i][j]/=d;b[i]/=d;for(let k=0;k<b.length;k++)if(k!==i){const v=A[k][i];for(let j=i;j<b.length;j++)A[k][j]-=v*A[i][j];b[k]-=v*b[i];}}
  const beta=b.map((v,i)=>v/sd[i]),intercept=my-dot(beta,mu);
  return {intercept,beta,predict:x=>intercept+dot(beta,x)};
 };
 const score=(data,predict)=>{const e=data.map(r=>r.y-predict(r));const m=mean(e);const d=e.reduce((s,v)=>s+(v-m)**2,0);return {n:e.length,mae:mean(e.map(Math.abs)),rmse:Math.sqrt(mean(e.map(v=>v*v))),residual_lag1:d?e.slice(1).reduce((s,v,i)=>s+(v-m)*(e[i]-m),0)/d:null}};
 return specs.map(([target,cols])=>{
  const data=rows.slice(2).map((r,i)=>({year:r.year,y:r[target],previous:rows[i+1][target],x:cols.map(k=>rows[i+1][k])}));
  const train=data.filter(r=>r.year<=2014),val=data.filter(r=>r.year>=2015&&r.year<=2019),test=data.filter(r=>r.year>=2020);
  const models=[{name:'persistence',factory:()=>({predict:r=>r.previous})},{name:'mean',factory:d=>{const m=mean(d.map(r=>r.y));return {predict:()=>m}}},...[0,1,10].map(l=>({name:l===0?'OLS':`ridge_${l}`,factory:d=>{const f=fit(d,cols,l);return {...f,predict:r=>f.predict(r.x)}}}))];
  const reports=models.map(({name,factory})=>{const f=factory(train);const loo=train.map((_,i)=>{const g=factory(train.filter((_,j)=>i!==j));return {year:train[i].year,error:train[i].y-g.predict(train[i]),beta:g.beta??null}});const rolling=data.filter(r=>r.year>=2006).map(r=>({year:r.year,error:r.y-factory(data.filter(z=>z.year<r.year)).predict(r)}));return {name,intercept:f.intercept??null,beta:f.beta??null,train:score(train,f.predict),validation:score(val,f.predict),test:score(test,f.predict),leave_one_out:loo,expanding_origin:rolling}});
  const best=reports.reduce((a,b)=>b.validation.rmse<a.validation.rmse-1e-12?b:a);
  return {target,lagged_regressors:cols,selected_by_validation:best.name,test_improvement_vs_persistence:reports[0].test.rmse-best.test.rmse,models:reports};
 });
}
