'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const page = fs.readFileSync(process.argv[2] || 'schedule.html', 'utf8');
const payload = JSON.parse(fs.readFileSync(process.argv[3] || 'data/live-events.json', 'utf8'));
const snapshot = JSON.parse(page.match(/<script id="snapshot-data"[^>]*>([\s\S]*?)<\/script>/)[1]);
const inline = [...page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]).find(s => s.includes('function prepare(raw)'));
const exported = inline.replace(/\}\)\(\);\s*$/, `globalThis.api={prepare,providerId,effectiveBand,performanceModels,renderCards,
  scope:function(scope){selectedScope=scope},
  show:function(raw,day,group){events=prepare(raw);start=p(day);selected=group;render();return performanceModels(events.filter(e=>match(e,selected)&&scopeMatch(e)))},
  clock:function(value){var s=String(value||'');now=moment(s.indexOf('T')>=0?s:s+'T12:00',false);today=p(s.slice(0,10));initial=today;start=today}};})();`);
function element() {
  return {children:[],appendChild(x){this.children.push(x)},setAttribute(){},
    classList:{add(){},remove(){},toggle(){}},style:{},innerHTML:'',textContent:''};
}
async function harness(failFetch) {
  const nodes = new Map();
  const get = id => {if(!nodes.has(id))nodes.set(id,element());return nodes.get(id)};
  get('snapshot-data').textContent=JSON.stringify(snapshot);
  const context={console,Date,encodeURIComponent,setTimeout(){},
    document:{getElementById:get,createElement:element,querySelector(){return null},querySelectorAll(){return []}},
    window:Object.assign(new EventTarget(),{matchMedia(){return {matches:false}}}),
    fetch(){return failFetch?Promise.reject(new Error('offline')):Promise.resolve({ok:true,json:()=>Promise.resolve(payload)})}};
  vm.runInNewContext(exported,context);
  await new Promise(resolve=>setImmediate(resolve));
  return {api:context.api,get};
}

async function main(){
 const targets=JSON.parse(fs.readFileSync('data/verified-general-sales.json','utf8')).observations.filter(r=>r.eventDate>=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Tokyo'}));
 for(const offline of [false,true]){
  const h=await harness(offline);
  for(const raw of [snapshot.events,payload.publicEvents]){
   for(const row of targets){
    const observedMoment=String(row.offer.sourceObservedAt||row.offer.applyStart||'2026-09-14T12:00');
    h.api.clock(observedMoment);
    if(row.eventScope==='external'){
      h.api.scope('kawaii-lab');
      const hosted=h.api.show(raw,row.eventDate,row.group);
      assert(!hosted.some(m=>m.date===row.eventDate&&m.offers.some(o=>o.url===row.offer.url)), 'external sale leaked into hosted scope '+row.id);
    }
    h.api.scope(row.eventScope==='external'?'all':'kawaii-lab');
    const models=h.api.show(raw,row.eventDate,row.group);
    const matches=models.filter(m=>m.group===row.group&&m.date===row.eventDate&&m.startTime===row.startTime);
    assert.equal(matches.length,1,'exactly one performance '+row.id);
    const sale=matches[0].offers.find(o=>o.url===row.offer.url&&o.applyStart===row.offer.applyStart);
    assert(sale,'missing sale '+row.id);
    const html=h.get('cards').innerHTML;
    const cards=html.match(/<article[\s\S]*?<\/article>/g)||[];
    if(['sold_out','ended','closed'].includes((sale.event||sale).applicationStatus)){
      assert.equal(h.api.effectiveBand(sale.event||sale),null,'closed general sale band remains '+row.id);
      assert(!html.includes(row.offer.url.replace(/&/g,'&amp;')), 'closed application still visible '+row.id);
      continue;
    }
    const card=cards.find(c=>c.includes(row.offer.url.replace(/&/g,'&amp;'))&&c.includes('開演 '+row.startTime));
    assert(card,'missing rendered sale '+row.id);
    // The calendar's clock and applyStart are JST wall times. An observation
    // made before the advertised start must still show the published link as upcoming.
    const observedJst=observedMoment.slice(0,16);
    const startJst=String(sale.applyStart||'').slice(0,16);
    const expected=startJst&&observedJst<startJst?'受付予定':'受付中';
    assert(card.includes(expected),'wrong sale status for '+row.id+' at '+observedJst+': '+expected);
   }
  }
 }
 console.log('Verified general sales: exact performances, snapshot/latest/offline, open/closed display passed');
}
main().catch(e=>{console.error(e);process.exitCode=1});
