// Route-only topology; no scheduled times or fares.
export const reviewedCorridors = [
  {
    "id": "wako-motomachi-local",
    "sections": [
      [
        "odpt.Railway:TokyoMetro.Fukutoshin",
        "和光市",
        "渋谷"
      ],
      [
        "odpt.Railway:Tokyu.Toyoko",
        "渋谷",
        "横浜"
      ],
      [
        "manual.Railway:YokohamaMinatomirai.Minatomirai",
        "横浜",
        "元町・中華街"
      ]
    ],
    "sources": [
      "https://www.city.wako.lg.jp/shisei/city/1001519/1001778/index.html",
      "https://www.mm21railway.co.jp/station/motomachi/motomachi_wy.html?mode=pc",
      "https://www.tokyu.co.jp/railway/ty/"
    ],
    "note": "各駅停車の直通運行系統。運行日・時間帯は保証しない。"
  },
  {
    "id": "chuo-rinkan-oshiage-local",
    "sections": [
      [
        "odpt.Railway:Tokyu.DenEnToshi",
        "中央林間",
        "渋谷"
      ],
      [
        "odpt.Railway:TokyoMetro.Hanzomon",
        "渋谷",
        "押上"
      ]
    ],
    "sources": [
      "https://www.tokyu.co.jp/railway/train-history/dt/",
      "https://www.tokyu.co.jp/railway/dt/",
      "https://rosen-zu.net/tokyu/tokyu_denentoshi-top/tokyu_denentoshi-rosenzu/"
    ],
    "note": "各駅停車の直通運行系統。運行日・時間帯は保証しない。"
  }
];
export function makeNetwork(sources, patterns=[]){
  const stations=new Map(),lines=new Map(), nodes=new Map(), adj=new Map(), member=new Map(), groups=new Map();
  const array=v=>Array.isArray(v)?v:v?[v]:[];
  const name=(o,k)=>o[k]?.ja||o['dc:title']||'';
  const pair=(a,b)=>JSON.stringify([a,b]);
  const dist=(a,b)=>{if(!a||!b||!Number.isFinite(a.lat)||!Number.isFinite(b.lat)||!Number.isFinite(a.lon)||!Number.isFinite(b.lon))return null;const q=Math.PI/180,dlat=(b.lat-a.lat)*q,dlon=(b.lon-a.lon)*q;return 6371*2*Math.asin(Math.min(1,Math.sqrt(Math.sin(dlat/2)**2+Math.cos(a.lat*q)*Math.cos(b.lat*q)*Math.sin(dlon/2)**2)))};
  for(const [op,source] of Object.entries(sources)){
    for(const s of source.Station||[]){const id=s['owl:sameAs'];if(id)stations.set(id,{id,name:name(s,'odpt:stationTitle'),lat:s['geo:lat'],lon:s['geo:long'],links:array(s['odpt:connectingStation']),lineLinks:array(s['odpt:connectingRailway'])});}
    for(const r of source.Railway||[]){const id=r['owl:sameAs'];if(!id)continue;const rows=(r['odpt:stationOrder']||[]).slice().sort((a,b)=>a['odpt:index']-b['odpt:index']);for(const s of rows){const sid=s['odpt:station'];if(sid&&!stations.has(sid))stations.set(sid,{id:sid,name:name(s,'odpt:stationTitle'),links:[],lineLinks:[]})}
      lines.set(id,{id,name:name(r,'odpt:railwayTitle')||id,op,color:r['odpt:color'],order:rows.map(s=>s['odpt:station']).filter(s=>stations.has(s))});}
  }
  const stationNameKey=s=>String(s||'').replace(/[〈（(].*$/,'').trim();
  const explicitPatterns=[];
  for(const corridor of reviewedCorridors){
    const full=[];let valid=true;
    for(const [line,from,to] of corridor.sections){
      const order=lines.get(line)?.order||[];
      const a=order.findIndex(s=>stationNameKey(stations.get(s)?.name)===from);
      const b=order.findIndex(s=>stationNameKey(stations.get(s)?.name)===to);
      if(a<0||b<0||a===b){valid=false;break}
      const section=(a<b?order.slice(a,b+1):order.slice(b,a+1).reverse()).map(s=>[s,line]);
      if(full.length&&stationNameKey(stations.get(full.at(-1)[0])?.name)!==stationNameKey(stations.get(section[0][0])?.name)){valid=false;break}
      full.push(...section);
    }
    if(valid){explicitPatterns.push({id:corridor.id+":forward",stops:full},{id:corridor.id+":reverse",stops:full.slice().reverse()})}
  }
  patterns=[...patterns,...explicitPatterns];
  const parent=new Map([...stations.keys()].map(s=>[s,s]));
  function find(x){while(parent.get(x)!==x){parent.set(x,parent.get(parent.get(x)));x=parent.get(x)}return x}
  function join(a,b){if(parent.has(a)&&parent.has(b)&&find(a)!==find(b))parent.set(find(b),find(a))}
  const transfers=[];
  for(const s of stations.values()){
    for(const b of s.links){if(!stations.has(b)||b===s.id)continue;transfers.push([s.id,b]);if(s.name===stations.get(b).name)join(s.id,b)}
    for(const l of s.lineLinks){const line=lines.get(l);if(!line)continue;const candidates=line.order.filter(b=>stations.get(b)?.name===s.name&&b!==s.id&&dist(s,stations.get(b))!==null&&dist(s,stations.get(b))<=0.55);if(candidates.length===1){transfers.push([s.id,candidates[0]]);join(s.id,candidates[0])}}
  }
  // Explicit station-complex transfer references, not nationwide same-name guessing.
  const complexes=[['北千住',['MIR.TsukubaExpress','TokyoMetro.Hibiya','TokyoMetro.Chiyoda','Tobu.Isesaki','JR-East.JobanRapid','JR-East.JobanLocal']],['秋葉原',['MIR.TsukubaExpress','TokyoMetro.Hibiya','JR-East.Yamanote','JR-East.KeihinTohokuNegishi','JR-East.ChuoSobuLocal']],['南千住',['MIR.TsukubaExpress','TokyoMetro.Hibiya','JR-East.JobanRapid']],['中目黒',['TokyoMetro.Hibiya','Tokyu.Toyoko']],['日吉',['Tokyu.Toyoko','Tokyu.Meguro','Tokyu.TokyuShinYokohama','YokohamaMunicipal.Green']],['横浜',['Tokyu.Toyoko','YokohamaMinatomirai.Minatomirai','JR-East.Tokaido','JR-East.Yokosuka','JR-East.KeihinTohokuNegishi','Keikyu.Main','Sotetsu.Main','YokohamaMunicipal.Blue']]];
  for(const [n,ids] of complexes){const members=[...lines.values()].filter(l=>ids.some(id=>l.id.endsWith(':'+id))).flatMap(l=>l.order.filter(s=>stations.get(s).name===n));for(const a of members)for(const b of members){join(a,b)}}
  for(const p of patterns){for(let i=1;i<(p.stops||[]).length;i++){const [a,la]=p.stops[i-1],[b,lb]=p.stops[i];if(la!==lb&&stations.has(a)&&stations.has(b)&&stationNameKey(stations.get(a).name)===stationNameKey(stations.get(b).name))join(a,b)}}
  for(const s of stations.values()){const g=find(s.id);if(!groups.has(g))groups.set(g,{id:g,name:s.name,stations:[],lines:new Set()});groups.get(g).stations.push(s.id);}
  const edge=(a,b,e)=>{if(a===b)return;adj.get(a).push({to:b,...e})};
  const addNode=(id,station,line,service)=>{if(nodes.has(id))return;nodes.set(id,{id,station,line,service,group:find(station)});adj.set(id,[]);const g=find(station);if(!member.has(g))member.set(g,[]);member.get(g).push(id);groups.get(g).lines.add(line)};
  function addPattern(id,stops,verified){
    const ids=[];for(let i=0;i<stops.length;i++){const [s,l]=stops[i];if(!stations.has(s)||!lines.has(l))return;ids.push(pair(id,i))}
    for(let i=0;i<stops.length;i++){const [s,l]=stops[i];addNode(ids[i],s,l,id)}
    for(let i=1;i<stops.length;i++){const [a,la]=stops[i-1],[b,lb]=stops[i];const km=dist(stations.get(a),stations.get(b));edge(ids[i-1],ids[i],{kind:la===lb?'ride':'through',km:km===null?null:Math.max(km,0.02),verified});}
  }
  const covered=new Map();for(const p of patterns){for(const [s,l] of p.stops||[]){if(!covered.has(l))covered.set(l,new Set());covered.get(l).add(s)}}
  // Fallback line connectivity does not claim an actual through service or specific train.
  for(const l of lines.values()){const stops=l.order.map(s=>[s,l.id]);if(stops.length<2||stops.every(([s,id])=>covered.get(id)?.has(s)))continue;addPattern('line:'+l.id+':forward',stops,false);addPattern('line:'+l.id+':reverse',stops.slice().reverse(),false)}
  for(const p of patterns){if(p.id&&Array.isArray(p.stops)&&p.stops.length>1)addPattern('verified:'+p.id,p.stops,true)}
  // One transfer via a station hub; origin/destination connect directly to platforms.
  for(const [g,ms] of member){const hub='hub:'+g;nodes.set(hub,{id:hub,group:g,hub:true});adj.set(hub,[]);for(const n of ms){edge(n,hub,{kind:'alight',km:0});edge(hub,n,{kind:'board',km:0})}}
  for(const [a,b] of transfers){const ga=find(a),gb=find(b);if(ga===gb||!member.has(ga)||!member.has(gb))continue;const km=dist(stations.get(a),stations.get(b));edge('hub:'+ga,'hub:'+gb,{kind:'walk',km});edge('hub:'+gb,'hub:'+ga,{kind:'walk',km})}
  return {stations,lines,nodes,adj,member,groups,reviewedPatternCount:explicitPatterns.length};
}
export function searchRoutes(net,from,to,options={}){
 const {nodes,adj,member,groups,stations,lines}=net;if(from===to||!member.has(from)||!member.has(to))return [];
 const modes=['balanced','transfers','distance'],exclude=new Set(options.exclude||[]);
 function shortest(mode,banned=new Set(),via=null){
   const weights=e=>e.kind==='board'?(mode==='transfers'?100000:mode==='distance'?1.5:5):e.kind==='alight'?0.00001:(e.km??1)+(e.kind==='walk'?0.25:0.0001);
   const heap=[],d=new Map(),prev=new Map();
   function push(x){let i=heap.length;heap.push(x);while(i){let p=(i-1)>>1;if(heap[p][0]<=x[0])break;heap[i]=heap[p];i=p;heap[i]=x}}
   function pop(){let r=heap[0],x=heap.pop();if(heap.length){let i=0;heap[0]=x;while(true){let j=i*2+1;if(j>=heap.length)break;if(j+1<heap.length&&heap[j+1][0]<heap[j][0])j++;if(heap[i][0]<=heap[j][0])break;[heap[i],heap[j]]=[heap[j],heap[i]];i=j}}return r}
   const goals=new Set(member.get(to));let dest=null;
   for(const n of member.get(from)){if(exclude.has(nodes.get(n).line))continue;const state=JSON.stringify([n,!via||from===via]);d.set(state,0);push([0,state])}
   while(heap.length){const [cost,state]=pop();if(cost!==d.get(state))continue;const [u,passed]=JSON.parse(state);if(goals.has(u)&&passed){dest=state;break}
      for(const e of adj.get(u)||[]){const v=nodes.get(e.to);if(exclude.has(v.line)||banned.has(JSON.stringify([u,e.to])))continue;const ns=JSON.stringify([e.to,passed||v.group===via]);const nc=cost+weights(e);if(nc<(d.get(ns)??Infinity)){d.set(ns,nc);prev.set(ns,{state,from:u,edge:e});push([nc,ns])}}
   }
   if(!dest)return null;const steps=[];for(let p=dest;prev.has(p);){const q=prev.get(p);steps.push(q);p=q.state}steps.reverse();
   const legs=[];let km=0,unknown=false,transfers=0,walks=[],last=null,visited=new Set([from]);let rideCount=0;
   for(const s of steps){const a=nodes.get(s.from),b=nodes.get(s.edge.to),e=s.edge;
     if(e.kind==='board'){transfers++;last=null;continue}if(e.kind==='alight'){last=null;continue}
     if(e.kind==='walk'){if(visited.has(b.group))return null;visited.add(b.group);walks.push({from:groups.get(a.group).name,to:groups.get(b.group).name});last=null;continue}
     if(a.group!==b.group){if(visited.has(b.group))return null;visited.add(b.group)}
     rideCount++;if(e.km===null)unknown=true;else km+=e.km;
     const line=lines.get(b.line),origin=stations.get(a.station)?.name,destination=stations.get(b.station)?.name;
     if(last&&last.line===b.line&&last.service===b.service){last.to=destination;last.toId=b.station;last.stops++}
     else{last={line:b.line,lineName:line.name,operator:line.op,color:line.color,service:b.service,from:origin,to:destination,fromId:a.station,toId:b.station,stops:1,through:e.kind==='through',verified:e.verified};legs.push(last)}
   }
   if(!rideCount)return null;
   const signature=JSON.stringify([legs.map(l=>[l.line,l.fromId,l.toId,l.through]),walks]);
   return {mode,legs,transfers,walks,km:unknown?null:km,signature,steps};
 }
 const out=new Map(),base=[];
 for(const m of modes){const r=shortest(m,new Set(),options.via);if(r){base.push(r);if(!out.has(r.signature))out.set(r.signature,r)}}
 // Alternative searches omit a single edge from a baseline path; not exhaustive k-shortest.
 for(const r of base.slice(0,1)){const candidates=r.steps.filter(s=>s.edge.kind==='board'||s.edge.kind==='ride'||s.edge.kind==='through');const stride=Math.max(1,Math.ceil(candidates.length/18));for(let i=0;i<candidates.length&&out.size<8;i+=stride){const s=candidates[i];const alt=shortest('balanced',new Set([JSON.stringify([s.from,s.edge.to])]),options.via);if(alt&&!out.has(alt.signature))out.set(alt.signature,alt)}}
 const candidates=[...out.values()];if(!candidates.length)return [];
 const minTransfers=Math.min(...candidates.map(r=>r.transfers));const kmValues=candidates.map(r=>r.km).filter(x=>x!==null);const minKm=kmValues.length?Math.min(...kmValues):null;
 return candidates.filter(r=>r.transfers<=minTransfers+2&&(r.km===null||minKm===null||r.km<=minKm*1.6+3)).sort((a,b)=>(a.km??a.legs.reduce((s,l)=>s+l.stops,0))+5*a.transfers-((b.km??b.legs.reduce((s,l)=>s+l.stops,0))+5*b.transfers)).slice(0,5).map(({steps,signature,...r})=>r);
}

/** Exact OD observations, separate from topology, never infer through-service.
 * Do not show these candidates for via/exclusion searches or ambiguous station names. */
export function observedRoutes(net, snapshot, from, to, options={}){
 if(snapshot?.version!==1||snapshot.source!=='yahoo-transit-third-party'||options.via||(options.exclude||[]).length)return [];
 const key=s=>typeof s==='string'?s.normalize('NFKC').replace(/[〈(<].*$/,'').replace(/\s+/g,''):'';
 const groups=[...net.groups.values()].filter(g=>net.member.has(g.id));
 const unique=id=>{const g=net.groups.get(id);if(!g)return '';const name=key(g.name);return name&&groups.filter(x=>key(x.name)===name).length===1?name:''};
 const a=unique(from),b=unique(to);if(!a||!b||a===b)return [];
 const valid=s=>typeof s==='string'&&s.length>0&&s.length<=240&&!/\d{1,2}:\d{2}|\d{1,2}時\d{1,2}分/.test(s);
 const found=new Map();
 for(const job of Object.values(snapshot.jobs||{})){
  if(!Array.isArray(job.pair)||key(job.pair[0])!==a||key(job.pair[1])!==b)continue;
  for(const r of Object.values(job.observations||{})){
   if(!Array.isArray(r.legs)||!r.legs.length||r.legs.length>30)continue;
   if(!r.legs.every(l=>l&&valid(l.from)&&valid(l.to)&&valid(l.line_display)))continue;
   if(key(r.legs[0].from)!==a||key(r.legs.at(-1).to)!==b)continue;
   const legs=r.legs.map(l=>({from:l.from,to:l.to,line_display:l.line_display}));
   const fare=r.fare&&Number.isSafeInteger(r.fare.yen)&&r.fare.yen>0&&r.fare.yen<=1000000&&['ic_priority','ticket_priority','unspecified'].includes(r.fare.kind)?{yen:r.fare.yen,kind:r.fare.kind}:null;
   const k=JSON.stringify([legs,fare?.kind||'unknown']);
   const candidate={legs,fare,fareCheckedOn:typeof r.fare_checked_on==='string'?r.fare_checked_on:null,checkedOn:typeof job.checked_on==='string'?job.checked_on:null};
   if(!found.has(k)||(candidate.fareCheckedOn||'')>(found.get(k).fareCheckedOn||''))found.set(k,candidate);
  }
 }
 return [...found.values()].sort((a,b)=>(a.fare?.yen??Infinity)-(b.fare?.yen??Infinity)).slice(0,10);
}
