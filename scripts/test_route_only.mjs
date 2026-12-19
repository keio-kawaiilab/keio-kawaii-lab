import assert from 'node:assert/strict';
import fs from 'node:fs';
import {makeNetwork,searchRoutes,observedRoutes} from '../route-only-engine.mjs';
const st=(id,n,lon,links=[])=>({'owl:sameAs':id,'dc:title':n,'geo:lat':35,'geo:long':lon,'odpt:connectingStation':links});
const ln=(id,n,ids)=>({'owl:sameAs':id,'dc:title':n,'odpt:stationOrder':ids.map((s,i)=>({'odpt:index':i,'odpt:station':s}))});
const s={test:{Station:[st('a','A',139),st('b','B',139.01,['b2']),st('b2','B',139.01),st('c','C',139.02),st('same','A',135)],Railway:[ln('L1','線1',['a','b']),ln('L2','線2',['b2','c']),ln('L3','線3',['same'])]}};
let g=makeNetwork(s);let route=searchRoutes(g,'a','c');
assert.equal(route[0].transfers,1);
assert.equal(route[0].legs.length,2);
assert.equal(searchRoutes(g,'a','c',{exclude:['L2']}).length,0);
assert.equal(searchRoutes(g,'same','c').length,0);
assert.equal(searchRoutes(g,'a','c',{via:g.nodes.get(g.member.get('a')[0]).group}).length>0,true);
g=makeNetwork(s,[{id:'direct',stops:[['a','L1'],['b','L1'],['b2','L2'],['c','L2']]}]);
route=searchRoutes(g,'a','c');assert.equal(route[0].transfers,0);assert.equal(route[0].legs[1].through,true);
console.log('Synthetic tests passed');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const manifest=read('data/transit/manifest.json');
const sources=Object.fromEntries(Object.keys(manifest.operators).map(op=>[op,read('data/transit/'+op+'/entities.json')]));
const patterns=read('data/route-only/patterns.json');
assert.ok(patterns.audit.throughPatterns>0);
g=makeNetwork(sources,patterns.patterns);
const pick=(name,line)=>[...g.groups.values()].find(x=>x.name===name&&[...x.lines].some(l=>l.includes(line)))?.id;
const cases=[['八潮','MIR','日吉','Tokyu.Toyoko'],['新宿','JR-East','東京','JR-East'],['和光市','TokyoMetro','横浜','Tokyu.Toyoko']];
for(const [a,al,b,bl] of cases){const from=pick(a,al),to=pick(b,bl);assert.ok(from&&to,'stations missing: '+a+' '+b);const routes=searchRoutes(g,from,to);assert.ok(routes.length,'no route: '+a+' '+b);assert.ok(routes[0].transfers<=3,'too many transfers: '+a+' '+b);if(a==='和光市')assert.ok(routes.some(r=>r.transfers===0),'missing direct service Wako to Yokohama');console.log(JSON.stringify({from:a,to:b,routes:routes.map(r=>({transfers:r.transfers,legs:r.legs.map(l=>[l.from,l.lineName,l.to,l.through])}))}));}
console.log(JSON.stringify({groups:g.member.size,lines:g.lines.size,patterns:patterns.audit}));

for(const [a,al,b,bl] of [['横浜','Tokyu.Toyoko','和光市','TokyoMetro.Fukutoshin'],['中央林間','Tokyu.DenEnToshi','押上','TokyoMetro.Hanzomon']]){
 const findStation=(name,line)=>[...g.groups.values()].find(x=>x.name.replace(/[〈（(].*$/,'')===name&&[...x.lines].some(l=>l.includes(line)))?.id;
 const from=findStation(a,al),to=findStation(b,bl);assert.ok(from&&to);const routes=searchRoutes(g,from,to);assert.ok(routes.some(r=>r.transfers===0),a+' to '+b+' must include direct option');
}

const snapshot={version:1,source:'yahoo-transit-third-party',jobs:{j:{pair:['A','C'],observations:{r:{legs:[{from:'A',to:'B',line_display:'線1'},{from:'B',to:'C',line_display:'線2'}]},dup:{legs:[{from:'A',to:'B',line_display:'線1'},{from:'B',to:'C',line_display:'線2'}]},bad:{legs:[{from:'A',to:'C',line_display:'10:00 線1'}]}}}}};
let small=makeNetwork({test:{Station:[...s.test.Station,st('other','Other',135.01)],Railway:s.test.Railway.map(l=>l['owl:sameAs']==='L3'?ln('L3','線3',['same','other']):l)}});
assert.equal(observedRoutes(small,snapshot,'a','c').length,0,'ambiguous station names must not match');
const uniqueSource={test:{Station:s.test.Station.filter(x=>x['owl:sameAs']!=='same'),Railway:s.test.Railway.filter(x=>x['owl:sameAs']!=='L3')}};
small=makeNetwork(uniqueSource);
assert.equal(observedRoutes(small,snapshot,'a','c').length,1,'duplicate and invalid results removed');
assert.equal(observedRoutes(small,snapshot,'a','c',{via:'b'}).length,0);
assert.equal(observedRoutes(small,snapshot,'a','c',{exclude:['L1']}).length,0);
assert.equal(observedRoutes(small,snapshot,'c','a').length,0);
assert.equal(observedRoutes(small,{...snapshot,source:'unknown'},'a','c').length,0);
console.log('Collected-route display tests passed');

if(fs.existsSync('data/route-only-review/observations.json')){
 const actual=read('data/route-only-review/observations.json');
 const from=pick('八潮','MIR'),to=pick('日吉','Tokyu.Toyoko');
 const known=Object.values(actual.jobs||{}).find(j=>j.pair?.join('|')==='八潮|日吉');
 if(known){assert.ok(observedRoutes(g,actual,from,to).length>0,'real Yashio-Hiyoshi observations must be selectable');}
 console.log('Stored observation integration checked');
}

const priced=structuredClone(snapshot);
priced.jobs.j.observations.r.fare={yen:720,kind:'ic_priority'};
priced.jobs.j.observations.dup.fare={yen:720,kind:'ic_priority'};
priced.jobs.j.observations.r.fare_checked_on='2026-12-08';
priced.jobs.j.observations.expensive={legs:[{from:'A',to:'C',line_display:'線3'}],fare:{yen:900,kind:'ic_priority'}};
const pricedResults=observedRoutes(small,priced,'a','c');
assert.deepEqual(pricedResults.map(r=>r.fare?.yen),[720,900]);
assert.equal(pricedResults[0].fareCheckedOn,'2026-12-08');
