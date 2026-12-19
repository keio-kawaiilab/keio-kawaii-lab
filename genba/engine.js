// Start with equal priors. Keep every venue in the race unless the player
// actually rejected it. Costs are ranking weights, not success probabilities.
function rank(history,banned=[]){
 const log=new Float64Array(venues.length);
 for(const {q,a} of history){
  if(!a)continue;
  const impact=Math.abs(a)===2?1:.37;
  for(const i of q.yes)log[i]+=Math.sign(a)*impact;
  if(q.scope)for(const v of venues)if(!q.scope.has(v.i))log[v.i]+=Math.sign(a)*impact/2;
 }
 for(const i of banned)log[i]=-Infinity;
 const max=Math.max(...log);
 return venues.map(v=>{
  const cost=+(max-log[v.i]).toFixed(3);
  return {v,cost,w:Math.exp(-3.45*cost)};
 }).filter(e=>e.w>0).sort((a,b)=>a.cost-b.cost);
}

function choose(history,rows,checking){
 if(!history.length)return questions.find(q=>q.label.startsWith('アリーナやドーム'));
 const used=new Set(history.map(h=>h.q.id)),prev=history.at(-1)?.q.family;
 const near=rows.filter(e=>e.cost<.99);
 const pool=rows.filter(e=>e.cost<=(checking?1.38:1.01));
 const mass=pool.reduce((s,e)=>s+e.w,0);
 const candidates=checking?pool:near;
 if(candidates.length<2)return;
 let best=-1,selected;
 const historyTail=history.slice(-2);
 for(const q of questions){
  if(used.has(q.id))continue;
  if(q.scope&&(checking||!near.every(e=>q.scope.has(e.v.i))))continue;
  if(checking&&q.giveaway)continue;
  if(q.family==='tie'&&(checking||near.length>7))continue;
  let left=0, count=0;
  for(const e of candidates)if(q.yes.has(e.v.i)){left+=e.w;count++}
  if(!count||count===candidates.length)continue;
  if(!checking)for(let i=near.length;i<pool.length;i++)if(q.yes.has(pool[i].v.i))left+=pool[i].w;
  let p=left/mass,score=4*p*(1-p)*q.weight;
  if(q.family===prev)score*=historyTail.length===2&&historyTail[0].q.family===prev?.43:.80;
  if(q.family==='name')score*=.8;
  if(q.family==='scene')score*=1.14;
  if(q.family==='life'&&q.label.includes('その都道府県には、プロ野球')&&history[0].a>0)score*=.6;
  if(q.family==='scene'&&q.label.includes('球団が本拠地'))score*=1.26;
  if(q.label.includes('同じビル'))score*=.2;
  if(q.family==='trip'&&/新幹線|のぞみ/.test(q.label)&&history.at(-1).q.family==='trip')score*=.4;
  if(q.family==='route')score*=1.45;
  if(q.exactPlace)score*=.82;
  if(q.giveaway)score*=q.solo?.065:.4;
  if(q.family==='tie')score*=.5;
  if((q.family==='life'||q.family==='trip')&&near.length<=10)score*=1.19;
  if(q.family==='trip'&&history.filter(h=>h.q.family==='trip').length>=2)score*=.52;
  if(q.family==='route'&&history.filter(h=>h.q.family==='route').length>=2)score*=.47;
  if(q.family==='name'&&history.filter(h=>h.q.family==='name').length>=2)score*=.72;
  if(checking&&q.yes.has(rows[0].v.i))score*=1.8;
  if(checking&&q.family==='scene'&&q.yes.has(rows[0].v.i))score*=1.1;
  if(q.label.includes('海のない県')&&history.some(h=>h.a>0&&h.q.label.startsWith('プロ野球の球団')))score*=4;
  if(near.length<16&&historyTail.some(h=>h.a===0&&candidates.every(e=>q.yes.has(e.v.i)===h.q.yes.has(e.v.i))))score*=.5;
  if(score>best){best=score;selected=q}
 }
 return selected;
}

function decide(history,banned=[]){
 const rows=rank(history,banned);
 const matchCount=rows.filter(e=>e.cost<.99).length;
 const contradictions=history.filter(h=>h.a&&(!h.q.scope||h.q.scope.has(rows[0].v.i))&&h.q.yes.has(rows[0].v.i)!==(h.a>0)&&Math.abs(h.a)===2).length;
 const answered=history.filter(x=>x.a).length;
 const cap=18+(contradictions?2:0)+Math.min(4,history.filter(h=>!h.a).length)+Math.min(banned.length*3,4);
 const lastCheck=history.slice(-2).filter(h=>h.checking&&h.a).length;
 const checking=matchCount===1;
 const ok=answered>=4&&matchCount<=3;
 if(history.length>=cap||banned.length>=4||(answered===0&&history.length>=8))return {rows,guess:ok&&banned.length<4,matchCount,cap};
 const recent=history.at(-1);
 const routeFinish=recent?.q.scope&&rows[4].cost>1&&recent.q.yes.size>1&&history.length>=7&&!banned.length&&
   history.every(({q,a})=>Math.abs(a)===2&&(!q.scope||q.scope.has(rows[0].v.i))&&q.yes.has(rows[0].v.i)===(a>0));
 const enough=(checking&&(routeFinish||cleanPair(history,rows[0].v)||rows[1].cost>=1.37||lastCheck>=2));
 if(enough&&ok)return {rows,guess:true,matchCount,cap};
 const q=choose(history,rows,checking);
 return {rows,q,checking,matchCount,cap,guess:!q&&ok};
}

// Two independent, affirmative clues can end the round on the answer itself.
function cleanPair(history,v){
 if(history.length<5||history.some(({q,a})=>Math.abs(a)!==2||q.scope||q.yes.has(v.i)!==(a>0)))return false;
 const last=history.at(-1);
 const broad=h=>h.a===2&&h.q.yes.size>=4&&h.q.yes.size<=55&&['scene','life','trip'].includes(h.q.family);
 return broad(last)&&history.slice(0,-1).some(h=>broad(h)&&h.q.family!==last.q.family&&
  [...h.q.yes].every(i=>i===v.i||!last.q.yes.has(i)));
}

// Replay only matching replies. This is a compact explanation of the guess,
// not a claim that the ranking algorithm eliminated candidates irrevocably.
function evidence(v,history,excluded=[]){
 const pool=venues.filter(w=>!excluded.includes(w.i));
 const known=(q,i)=>!q.scope||q.scope.has(i);
 const fits=({q,a},w)=>!known(q,w.i)||q.yes.has(w.i)===(a>0);
 const clues=history.map(({q,a},i)=>({q,a,index:i+1})).filter(h=>h.a&&known(h.q,v.i)&&fits(h,v));
 // Each row records which matching replies distinguish that alternative.
 const masks=pool.map(w=>clues.reduce((bits,h,i)=>fits(h,w)?bits:bits|(1<<i),0)).filter(Boolean);
 if(!masks.length)return [];
 const cost=h=>(h.q.giveaway?30:0)+(Math.abs(h.a)===1?7:0)+(h.q.family==='name'?3:0)+(h.a<0?1:0);
 const bits=clues.map((h,i)=>1<<i);
 const weights=clues.map(cost);
 // Prefer ordinary clues. Remove redundant clues in two different orders
 // and keep the simpler replay. The game never asks more than 28 questions.
 let best=Infinity,chosen=0;
 function simplify(order){
  let mask=(1<<clues.length)-1;
  for(const i of order){
   const less=mask&~bits[i];
   if(masks.every(m=>m&less))mask=less;
  }
  const score=bits.reduce((total,b,i)=>total+((mask&b)?weights[i]+6:0),0);
  if(score<best){chosen=mask;best=score}
 }
 const order=clues.map((_,i)=>i);
 const utility=bits.map(b=>masks.filter(m=>m&b).length);
 simplify(order.sort((i,j)=>weights[j]-weights[i]||utility[i]-utility[j]));
 simplify(order.sort((i,j)=>weights[j]-weights[i]||j-i));
 for(let i=0;i<bits.length;i++)for(let j=0;j<i;j++){
  const mask=bits[i]|bits[j],score=weights[i]+weights[j]+12;
  if(score<best&&masks.every(m=>m&mask)){chosen=mask;best=score}
 }
 let remaining=pool;
 return clues.filter((_,i)=>chosen&bits[i]).map(h=>{
  remaining=remaining.filter(w=>fits(h,w));
  return {...h,count:remaining.length};
 });
}
