'use strict';
const fs=require('fs'), vm=require('vm'), assert=require('assert');
let code=fs.readFileSync('ticket-flow.js','utf8');
code=code.slice(0,code.indexOf('  var permanentRows='))+`globalThis.flowTest={show(history,card,health){historyAvailable=!!history;healthAvailable=!!health;collectionHealth=health;flowRowsByGroupDate=buildIndex(history||{entries:[]});return flowHtml(safeRowsForCard(card));},state:collectionState,curate:curatedHistoryRows};})();`;
const context={URL,document:{getElementById(){return {};}}};
vm.runInNewContext(code,context);
const history=JSON.parse(fs.readFileSync('data/ticket-history.json','utf8'));
const card={getAttribute(name){return name==='data-group'?'CUTIE STREET':'CUTIE STREET|2026-09-23|17:00';},querySelector(selector){return selector==='h3'?{textContent:'🎤 【CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-】'}:null;}};
const html=context.flowTest.show(history,card);
assert(html.includes('一般発売（当日引換券）'),'Yokohama general sale missing from history without visible application options');
assert(html.includes('eventCd=2635331&amp;rlsCd=001'),'verified source missing');
assert(html.includes('予定枚数終了'),'sold out history shown as available');
assert(html.includes('9/12 10:00 〜 9/22 23:59'),'verified window missing');
console.log('Yokohama general-sale history renders independently of hidden application options');

// A transient health warning must not hide verified rows or add a redundant
// disclaimer to a populated timeline. Empty/unavailable history stays honest.
const degraded={checkedAt:new Date(Date.now()-1000).toISOString(),safeForTicketFlowPublication:false,status:'attention'};
const degradedHtml=context.flowTest.show(history,card,degraded);
assert.strictEqual(context.flowTest.state(),'degraded');
assert.strictEqual(degradedHtml,html,'degraded health changed verified history');
assert(!degradedHtml.includes('flow-note'),'populated history shows an unnecessary note');
for(const [input,label] of [[{entries:[]},'確認済みの販売履歴はありません'],[null,'販売履歴データを読み込めません']]){
  const empty=context.flowTest.show(input,card,degraded);
  assert(empty.includes(label),'missing state was not distinguished');
  assert(!empty.includes('class="step'),'unverified ticket sale was invented');
}


const oneoffs=JSON.parse(fs.readFileSync('data/ticket-history-backfill-oneoffs.json','utf8'));
const curated=context.flowTest.curate(oneoffs);
for(const day of ['2026-12-12','2026-12-13']){
  const christmasCard={
    getAttribute(name){return name==='data-group'?'KAWAII LAB.合同':'KAWAII LAB.合同|'+day+'|17:00';},
    querySelector(selector){return selector==='h3'?{textContent:'🎤 KAWAII LAB. Christmas SESSION 2026'}:null;}
  };
  const flow=context.flowTest.show({entries:curated},christmasCard);
  assert(flow.includes('プレリザーブ2次')&&flow.includes('9/4 18:00 〜 9/13 23:59'),'September presale missing: '+day);
  assert(flow.includes('プレリザーブ3次')&&flow.includes('10/21 18:00 〜 10/25 23:59'),'October presale missing: '+day);
  assert(flow.includes('7/11 19:30 〜 7/20 23:59'),'FC presale missing: '+day);
  assert(!flow.includes('プレリザーブ（初回）'),'unverified August sale unexpectedly published');
}
console.log('Christmas session fallback history: both dates validated');


// Generic general sale alias regression: an official announcement and its
// direct playguide application must be one row, without losing other offers.
function saleCard(){
  return {
    getAttribute(name){
      return name==='data-group'?'CUTIE STREET':'CUTIE STREET|2026-11-09|19:00';
    },
    querySelector(selector){
      return selector==='h3'?{textContent:'🎤 古澤里紗 生誕祭 2026'}:null;
    }
  };
}
const saleBase={
  publishable:true,flowEligible:true,windowCompleteness:'full',
  group:'CUTIE STREET',eventDate:'2026-11-09',eventTitle:'古澤里紗 生誕祭 2026',
  ticketType:'一般発売',applyStart:'2026-10-24T10:00',applyEnd:'2026-11-04T23:59'
};
const officialSale={...saleBase,ticketProvider:'pia',sourceUrl:'https://cutiestreet.asobisystem.com/news/detail/43664'};
const directPia={...saleBase,ticketProvider:'official',sourceUrl:'https://t.pia.jp/pia/event/event.do?eventCd=2635640'};
const secondGuide={...saleBase,ticketProvider:'eplus',sourceUrl:'https://eplus.jp/second-guide'};
const differentWindow={...directPia,applyEnd:'2026-11-05T23:59'};
const differentType={...directPia,ticketType:'一般発売（当日引換券）'};
function stepCount(rows){
  const output=context.flowTest.show({entries:rows},saleCard());
  return {count:(output.match(/class="step(?: current)?"/g)||[]).length,output};
}
const single=stepCount([officialSale,directPia]);
assert.strictEqual(single.count,1,'same pia general sale appeared twice');
assert(single.output.includes('eventCd=2635640'),'direct application URL lost');
assert(single.output.includes('チケットぴあ｜一般発売'),'provider label lost');
assert.strictEqual(stepCount([officialSale,directPia,secondGuide]).count,2,'other guide was hidden');
assert.strictEqual(stepCount([officialSale,differentWindow]).count,2,'different window was hidden');
assert.strictEqual(stepCount([officialSale,differentType]).count,2,'different ticket type was hidden');
assert.strictEqual(stepCount([officialSale,directPia,{...directPia,sourceUrl:'https://t.pia.jp/pia/event/event.do?eventCd=8765432'}]).count,3,'ambiguous lots were hidden');
console.log('Generic general sale alias regression: passed');

// The FC announcement in history and the direct annual application are one
// reception only when the card, dates, complete window and sources agree.
const news='https://fruitszipper.asobisystem.com/news/detail/99569';
const direct='https://fruitszipper.asobisystem.com/feature/099765f9198e774feb7f3e14e563d214?_normalbrowse_=1';
const annual='年会費コース会員先行（同行者も年会費コース）';
const windowDates={applyStart:'2026-12-24T18:00',applyEnd:'2027-01-07T23:59'};
const birthday={group:'FRUITS ZIPPER',eventDate:'2027-03-03',eventTitle:'FRUITS ZIPPER 櫻井優衣 生誕祭 2027'};
const original={...birthday,...windowDates,ticketType:'FC先行',sourceUrl:news,ticketProvider:'official',
  sourceLabel:'各グループ公式サイト',flowEligible:true,publishable:true,windowCompleteness:'full'};
const offer={...windowDates,provider:'official',ticketType:annual,url:direct,urls:[direct,news],
  applicationWindowSource:news,deadlineSource:news,applicationWindowVerified:true,deadlineVerified:true};
function birthdayFlow(offers, overrides={}, visible=true, extra=[]){
  const snapshot=JSON.stringify({events:[{...birthday,offers}]});
  const ctx={URL, document:{getElementById(id){return id==='snapshot-data'?{textContent:snapshot}:{};}}};
  vm.runInNewContext(code,ctx);
  const item={
    getAttribute(k){return k==='data-group'?birthday.group:birthday.group+'|'+birthday.eventDate+'|time|19:00';},
    querySelector(k){return k==='h3'?{textContent:birthday.eventTitle}:null;},
    querySelectorAll(){return visible?[{href:direct}]:[];}
  };
  return ctx.flowTest.show({entries:[{...original,...overrides},...extra]},item);
}
const refined=birthdayFlow([offer]);
assert(refined.includes(annual)&&refined.includes(direct),'verified FC history needs the same key as the active application');
assert(!refined.includes('>FC先行<'));
const alias=birthdayFlow([offer],{},true,[{...original,ticketType:'年会費コース会員先行'}]);
assert.strictEqual((alias.match(/class="step-title"/g)||[]).length,1,'generic and annual aliases share one step');
for(const unverified of [
  birthdayFlow([offer],{},false),birthdayFlow([{...offer,deadlineVerified:false}]),
  birthdayFlow([{...offer,applyEnd:'2027-01-08T23:59'}]),birthdayFlow([offer],{sourceUrl:news+'1'}),
  birthdayFlow([offer],{ticketType:'KAWAII LAB. FC先行'}),
  birthdayFlow([offer,{...offer,url:direct.replace('0997','1997')}]),
  birthdayFlow([{...offer,deadlineSource:news+'1'}])
]) assert(!unverified.includes(direct),'do not redirect ambiguous, hidden or unverified rounds');
console.log('Verified annual FC history and active application share one key');

// The early SCHEDULE notice and the annual-course announcement describe
// one lottery. Do not hide the notice without full source-matched evidence.
const forumCard={
  getAttribute(k){return k==='data-group'?'FRUITS ZIPPER':'EXTERNAL|2027-02-04|time|18:00';},
  querySelector(k){return k==='h3'?{textContent:'櫻井優衣 2nd ソロコンサート'}:null;}
};
const forumRound={group:'FRUITS ZIPPER',eventDate:'2027-02-04',eventTitle:'櫻井優衣 2nd ソロコンサート',
  ticketProvider:'official',ticketType:'FRUITS ZIPPER 年会費コース会員先行（同行者も年会費コース）',
  sourceUrl:'https://fruitszipper.asobisystem.com/news/detail/98611',publishable:true,flowEligible:true,
  applyStart:'2026-12-10T18:00',applyEnd:'2026-12-14T23:59',windowCompleteness:'full'};
const startOnly={...forumRound,ticketType:'FRUITS ZIPPER FC会員限定 最速先行',
  applyEnd:null,windowCompleteness:'start-only',sourceUrl:'https://fruitszipper.asobisystem.com/live_information/detail/48487'};
const laterFc={...forumRound,ticketType:'FC先行',sourceUrl:'https://fruitszipper.asobisystem.com/news/detail/99549',
  applyStart:'2026-12-17T12:00',applyEnd:'2026-12-21T23:59'};
const forumFlow=(...entries)=>context.flowTest.show({entries},forumCard);
const mergedForum=forumFlow(startOnly,forumRound,{...forumRound,ticketType:'FC先行'},laterFc);
assert(!mergedForum.includes('終了日時未取得'));
assert(mergedForum.includes(forumRound.ticketType)&&mergedForum.includes(laterFc.sourceUrl));
assert.strictEqual((mergedForum.match(/class="step-title"/g)||[]).length,2);
for(const alt of [laterFc,{...forumRound,applyEnd:null},{...forumRound,sourceUrl:forumRound.sourceUrl+'0'},
  {...forumRound,applyStart:'2026-12-10T19:00'},{...forumRound,flowEligible:false}]){
  assert(forumFlow(startOnly,alt).includes(startOnly.sourceUrl));
}
console.log('Sakurai Forum announcement, confirmed annual draw and later FC round passed');
