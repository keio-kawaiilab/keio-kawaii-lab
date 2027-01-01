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

// Same closing times but different eligibility and source pages. Permanent
// records and the small fallback must not double the six ended lotteries.
{
  const hawaii={
    getAttribute(name){return name==='data-group'?'KAWAII LAB.合同':'EXTERNAL|2027-03-08|time|17:30';},
    querySelector(s){return s==='h3'?{textContent:'🎤 ASOBIEXPO HAWAII 2027 - Japanese Pop Culture Experience'}:null;}
  };
  const packages=rows=>rows.filter(r=>r.sourceUrl&&r.sourceUrl.includes('/tour/2027/asobiexpo27'));
  for(const entries of [packages(curated),packages(history.entries.concat(curated))]){
    const flow=context.flowTest.show({entries},hawaii);
    for(const suffix of ['', '_kr']){
      for(const phase of ['first','second','third']){
        const source='asobiexpo27'+suffix+'/'+phase+'.php';
        assert.strictEqual(flow.split(source).length-1,1,'missing or duplicated JTB history: '+source);
      }
    }
    assert.strictEqual((flow.match(/受付終了/g)||[]).length,6);
    assert(!flow.includes('受付中')&&!flow.includes('受付予定'));
  }
}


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

// The live button may use a direct lot even when the archived observation
// used its promoter's announcement. Reconcile only one verified offer.
function projected(offers,rows,links=[]){
  const event={...rows[0],offers};
  const ctx={URL,document:{getElementById(k){return k==='snapshot-data'?{textContent:JSON.stringify({events:[event]})}:{};}}};
  vm.runInNewContext(code,ctx);
  const item={
    getAttribute(k){return k==='data-group'?event.group:event.group+'|'+event.eventDate+'|time|19:00';},
    querySelector(k){return k==='h3'?{textContent:event.eventTitle}:null;},
    querySelectorAll(){return links.map(href=>({href}));}
  };
  return ctx.flowTest.show({entries:rows},item);
}
const promoter='https://red-hot.ne.jp/play/detail.php?pid=py28907';
const okudaUrl='https://t.pia.jp/pia/ticketInformation.do?eventCd=2643526&rlsCd=002';
const okuda={...saleBase,group:'SWEET STEADY',eventTitle:'奥田彩友 BIRTHDAY LIVE 2027',
  eventDate:'2027-01-07',ticketProvider:'pia',sourceUrl:promoter,
  applyStart:'2026-12-19T10:00',applyEnd:'2027-01-06T23:59'};
const okudaOffer={...okuda,provider:'pia',url:okudaUrl,urls:[okudaUrl,promoter],
  applicationWindowVerified:true,deadlineVerified:true};
const directRow={...okuda,sourceUrl:okudaUrl};
const countSteps=s=>(s.match(/class="step-title"/g)||[]).length;
const merged=projected([okudaOffer],[okuda,directRow],[okudaUrl]);
assert.strictEqual(countSteps(merged),1);
assert(merged.includes('rlsCd=002')&&!merged.includes('py28907'));
for(const options of [[],[{...okudaOffer,applyEnd:'2026-12-24T23:59'}],
  [{...okudaOffer,deadlineVerified:false}],[{...okudaOffer,urls:[okudaUrl]}],
  [okudaOffer,{...okudaOffer,url:okudaUrl+'1'}]]){
  assert(projected(options,[okuda],[okudaUrl]).includes(promoter));
}
assert(projected([okudaOffer],[okuda],[]).includes(promoter));
const otherLot={...directRow,sourceUrl:okudaUrl.replace('002','001')};
assert.strictEqual(countSteps(projected([okudaOffer],[okuda,directRow,otherLot],[okudaUrl])),2);

const usjNews='https://cutiestreet.asobisystem.com/news/detail/98077';
const usjFeature='https://cutiestreet.asobisystem.com/feature/71f1414b746ab6cdfcbc948993ad78cd?_normalbrowse_=1';
const usj={...saleBase,eventTitle:'ユニ春！ライブ 2027 CUTIE STREET',eventDate:'2027-02-27',
  ticketType:'FC先行',ticketProvider:'lawson',sourceUrl:usjNews,
  applyStart:'2026-12-23T18:00',applyEnd:'2027-01-19T23:59'};
const usjOffer={...usj,provider:'official',url:usjFeature,urls:[usjFeature,usjNews],applicationWindowSource:usjNews};
const usjFlow=projected([usjOffer],[usj,{...usj,ticketProvider:'official'}],[usjFeature]);
assert.strictEqual(countSteps(usjFlow),1);
assert(usjFlow.includes(usjFeature)&&!usjFlow.includes(usjNews));
assert(projected([usjOffer],[{...usj,ticketType:'KAWAII LAB. FC先行'}],[usjFeature]).includes(usjNews));
const closedRow={...saleBase,group:'KAWAII LAB.合同',eventTitle:'災害支援基金コンサート',
  eventDate:'2027-01-19',applyStart:'2026-11-21T10:00',applyEnd:'2027-01-07T23:59',
  sourceUrl:'https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791',ticketProvider:'pia',applicationStatus:'open'};
const closedOffer={...closedRow,provider:'pia',url:closedRow.sourceUrl,applicationStatus:'closed',
  applicationWindowVerified:true,deadlineVerified:true};
assert(projected([closedOffer],[closedRow]).includes('受付終了'));
assert(projected([{...closedOffer,applicationStatus:'sold_out'}],[closedRow]).includes('予定枚数終了'));
assert(!projected([{...closedOffer,applicationStatus:'sold_out',applyStart:'2026-12-25T10:00'}],[closedRow]).includes('予定枚数終了'));
console.log('Linked promoter and FC sources, distinct lots and terminal history states passed');

const ep='https://eplus.jp/sf/detail/4639060001-P0030001P021001';
const epSale={...closedRow,sourceUrl:ep,ticketProvider:'eplus',applyEnd:'2027-01-15T18:00'};
const epOffer={...closedOffer,ticketType:'先着 ★<1/19公演>一般発売',applyEnd:epSale.applyEnd,
  provider:'eplus',url:ep+'?P1=0175',applicationStatus:'sold_out'};
const third={...epSale,ticketType:'先着 <1/19公演>3次特別受付',applyStart:'2026-12-25T10:00',applyEnd:'2027-01-04T23:59'};
const both=projected([epOffer],[epSale,{...epSale,ticketType:epOffer.ticketType},third],[ep]);
assert.strictEqual(countSteps(both),2);
assert.strictEqual((both.match(/予定枚数終了/g)||[]).length,1);
assert(both.includes('3次特別受付'));
const lawson='https://l-tike.com/order/?gLcode=70378&gScheduleNo=3&gPfName=Hearts As One';
const lawsonHistory={...third,ticketType:'先着受付',ticketProvider:'lawson',sourceUrl:lawson.replaceAll(' ','%E3%80%80')};
const lawsonOffer={...lawsonHistory,applicationWindowVerified:true,deadlineVerified:true,provider:'lawson',url:lawson};
const lawsonHtml=o=>projected([o],[lawsonHistory],[new URL(o.url).href]);
assert(lawsonHtml(lawsonOffer).includes('Hearts%20As%20One'));
assert(!lawsonHtml({...lawsonOffer,url:lawson.replace('No=3','No=1')}).includes('Hearts%20As%20One'));
const hbcUrl='https://l-tike.com/order/?gLcode=11338';
const hbc={...saleBase,group:'MORE STAR',eventTitle:'HBCアイドル祭り',eventDate:'2027-02-11',
  ticketType:'一般発売',ticketProvider:'lawson',sourceUrl:hbcUrl+'&gPfKey=20261026000002321383&gScheduleNo=1'};
const hbcOffer={...hbc,provider:'lawson',url:hbcUrl,applicationWindowVerified:true,deadlineVerified:true};
assert(!projected([hbcOffer],[hbc],[hbcUrl]).includes('gPfKey'));
assert(projected([hbcOffer],[{...hbc,sourceUrl:hbc.sourceUrl.replace('No=1','No=2')}],[hbcUrl]).includes('gPfKey'));
console.log('Hearts As One general vs third round and Lawson identity checks passed');

// HOT STUFF's start-only teaser can precede the confirmed Pia end date.
// Do not discard it for an unrelated source, a missing button or multiple lots.
const teaserRow={...okuda,applyEnd:null,windowCompleteness:'start-only'};
const confirmed={...okudaOffer,applicationWindowSource:promoter};
const teaserHtml=projected([confirmed],[teaserRow,directRow],[okudaUrl]);
assert.strictEqual(countSteps(teaserHtml),1);
assert(teaserHtml.includes('1/6 23:59')&&!teaserHtml.includes(promoter));
assert(projected([confirmed],[teaserRow],[]).includes(promoter));
assert(projected([okudaOffer],[teaserRow],[okudaUrl]).includes(promoter));
assert(projected([confirmed,{...confirmed,url:otherLot.sourceUrl}],[teaserRow],[okudaUrl]).includes(promoter));
assert.strictEqual(countSteps(projected([confirmed],[teaserRow,directRow,otherLot],[okudaUrl])),2);
console.log('Promoter teaser joins only its unique verified current application');

// Historical NEWS and SCHEDULE references describe the same application,
// even when there is no longer a matching active application button.
function pastSteps(group,day,title,phases){
  const c={getAttribute:n=>n==='data-group'?group:group+'|'+day+'|time',
    querySelector:n=>n==='h3'?{textContent:title}:null,querySelectorAll:()=>[]};
  return context.flowTest.show({entries:phases.map(([ticketType,url,applyStart,applyEnd,ticketProvider])=>({
    group,eventDate:day,eventTitle:title,ticketType,sourceUrl:url,applyStart,applyEnd,
    ticketProvider:ticketProvider||'official',publishable:true,flowEligible:true,windowCompleteness:'full'
  }))},c);
}
{
  const news='https://fruitszipper.asobisystem.com/news/detail/';
  const schedule='https://fruitszipper.asobisystem.com/live_information/detail/';
  const paid=['2026-12-21T12:00','2026-12-23T23:59'];
  for(const day of ['2027-01-16','2027-01-17']){
    const show=rows=>pastSteps('FRUITS ZIPPER',day,'お正月ZIPPER！2027',rows);
    const refs=[['FC先行',news+'99831',...paid,'group-official'],
      ['FRUITS ZIPPER FC先行',news+'99831',...paid],
      ['チケット受付',schedule+'48900',...paid],['FC有料会員先行（年会費・月会費）',schedule+'48901',...paid]];
    const rendered=show([['FC先行',news+'99774','2026-12-19T12:00','2026-12-20T23:59'],...refs]);
    assert.strictEqual(countSteps(rendered),2);
    assert(rendered.includes('年会費コース会員先行')&&rendered.includes('FC有料会員先行（年会費・月会費）')&&rendered.includes(news+'99831'));
    // The artist's special page lists a separate premium Pia draw on
    // exactly the paid FC window. Keep it once, including on fallback.
    const premium=curated.filter(r=>r.group==='FRUITS ZIPPER'&&r.eventDate===day&&r.ticketType==='いち早プレリザーブ');
    assert.strictEqual(premium.length,1,'missing premium draw: '+day);
    const entry=premium[0], lot=[entry.ticketType,entry.sourceUrl,entry.applyStart,entry.applyEnd,entry.ticketProvider];
    const combined=show([...refs,lot,lot]);
    assert.strictEqual(countSteps(combined),2);
    assert(combined.includes('チケットぴあ｜いち早プレリザーブ')&&combined.includes('FC有料会員先行（年会費・月会費）'));
    assert.strictEqual(combined.split('受付終了').length-1,2);
    assert.strictEqual(countSteps(show([...refs,['別枠',news+'99831',...paid],['チケット受付',schedule+'99999',...paid],
      ['FC先行',news+'99831',paid[0],'2026-12-24T23:59']])),4);
  }
  const kl='https://kawaiilab.asobisystem.com/news/detail/';
  const first=['2026-12-05T18:00','2026-12-11T23:59'],second=['2026-12-18T18:00','2026-12-20T23:59'];
  const club=['2026-11-26T10:00','2026-11-29T23:59'];
  const t=pastSteps('KAWAII LAB.合同','2027-01-10','KAWAII LAB. COLLECTION SHIZUOKA 2027',[
    ['CANDY TUNE FC先行',kl+'95751',...club],['FC先行','https://candytune.asobisystem.com/news/detail/96329',...club,'group-official'],
    ['FRUITS ZIPPER FC先行',kl+'95751',...club],['TGC Premium会員先行',kl+'95751',...club],
    ['アップグレード抽選',kl+'98314',...first,'kawaii-lab-fc'],
    ['アップグレード抽選（KAWAII LAB. OFFICIAL FANCLUB先行購入者限定）',kl+'95751',...first],
    ['アップグレード抽選',kl+'99565',...second,'kawaii-lab-fc'],
    ['アップグレード抽選 第2弾（KAWAII LAB. FC先行購入者・未取得者限定）',kl+'99565',...second]]);
  assert.strictEqual(countSteps(t),5);
  assert(t.includes(kl+'98314')&&t.includes(kl+'99565')&&t.includes('96329')&&t.includes('96316'));
  const ss='https://sweetsteady.asobisystem.com/news/detail/';
  const res=['2026-12-16T10:00','2026-12-17T23:59'];
  const resale=pastSteps('SWEET STEADY','2026-12-18','Snow Sparkle',[
    ['リセール',kl+'93156',...res,'kawaii-lab-fc'],['公式リセール',ss+'92636',...res,'resale'],
    ['リセール',ss+'92636',...res],['リセール',ss+'92636','2026-12-15T10:00',res[1]]]);
  assert.strictEqual(countSteps(resale),2);
}
{
  const group='SWEET STEADY',show=rows=>pastSteps(group,'2026-12-18','Snow Sparkle',rows);
  const teaser='https://red-hot.ne.jp/play/detail.php?pid=py28632';
  const direct='https://t.pia.jp/pia/ticketInformation.do?eventCd=2640590&rlsCd=002';
  const general=(url,end='2026-12-13T23:59')=>['一般発売',url,'2026-11-21T10:00',end,'pia'];
  const merged=show([general(teaser,null),general(teaser),general(direct)]);
  assert.strictEqual(countSteps(merged),1);
  assert(merged.includes('2640590')&&!merged.includes(teaser));
  assert(show([general(teaser,null)]).includes(teaser));
  assert.strictEqual(countSteps(show([general(teaser,'2026-12-11T23:59'),general(direct)])),2);
  const newTime=show([['FC2次先行','https://sweetsteady.asobisystem.com/news/detail/89498',
    '2026-09-19T20:00','2026-09-28T23:59','group-official']]);
  assert(newTime.includes('FC2次先行')&&newTime.includes('9/19 20:00'));
  const upgrade=['2026-07-31T18:00','2026-08-03T23:59'];
  const secret=pastSteps('FRUITS ZIPPER','2026-11-15','Secret Code',[
    ['アップグレード抽選','https://fruitszipper.asobisystem.com/news/detail/85854',...upgrade],
    ['アップグレード抽選受付','https://fruitszipper.asobisystem.com/feature/2026tour_autumn',...upgrade]]);
  assert.strictEqual(countSteps(secret),1);
}
console.log('Historical FC, upgrade, general sale and tour resale sources verified');

// The general-sale summaries are not additional allocations. Retain them
// unless the precise matching seller row is available on the same card.
{
  const pia='https://t.pia.jp/pia/ticketInformation.do?eventCd=';
  const korea='https://cutiestreet.asobisystem.com/news/detail/86456';
  const checks=[
    ['MORE STAR','2026-12-14','MORE and MORE','2026-12-07T18:00','2026-12-13T23:59',
      'https://t.pia.jp/pia/event/event.do?eventCd=2643345',pia+'2643345&rlsCd=001'],
    ['CANDY TUNE','2026-12-16','福山梨乃 生誕祭','2026-11-15T10:00','2026-12-10T23:59',
      'https://red-hot.ne.jp/play/detail.php?pid=py28763',pia+'2637488&rlsCd=001'],
    ['CUTIE STREET','2027-01-23','Live in Korea','2026-08-24T20:00','2027-01-22T11:00',korea,korea]
  ];
  for(const [group,day,title,start,end,url,full] of checks){
    const show=rows=>pastSteps(group,day,title,rows);
    const teaser=['一般発売',url,start,null,url===korea?'group-official':'pia'];
    const direct=[url===korea?'一般発売（先着）':'一般発売',full,start,end,url===korea?'Melon Ticket':'pia'];
    assert.strictEqual(countSteps(show([teaser,direct])),1,group);
    assert(show([teaser,direct]).includes(full.replace('&','&amp;')));
    assert.strictEqual(countSteps(show([teaser])),1);
    assert.strictEqual(countSteps(show([teaser,[direct[0],full+'9',...direct.slice(2)]])),2);
    assert.strictEqual(countSteps(show([teaser,[...direct.slice(0,3),'2027-01-21T23:59',direct[4]]])),2);
    if(group==='CANDY TUNE'){
      const later=['一般発売（12/15締切分）',pia+'2637488&rlsCd=002',start,'2026-12-15T23:59','pia'];
      assert.strictEqual(countSteps(show([teaser,direct,later])),2);
      assert(show([teaser,direct,later]).includes('12/15 23:59'));
    }
  }
  const sale=kind=>pastSteps('MORE STAR','2026-12-14','MORE and MORE',[
    [kind,'https://morestar.asobisystem.com/news/detail/99495','2026-12-14T17:30',null]]);
  assert(sale('当日券').includes('受付終了')&&sale('当日券').includes('終了日時未取得'));
  assert(sale('配信券').includes('受付状況未確認'));
}

// The source article, day and exact closed window identify the allocation.
// A different FC round, seller or offer on the same show must survive.
{
  const news='https://candytune.asobisystem.com/news/detail/98744';
  const annual=['2026-12-09T20:00','2026-12-21T23:59'];
  const aliases=['年会費コース会員先行','FC先行','CANDY TUNE FC先行','年会費コース会員先行（同行者も年会費コース）']
    .map(label=>[label,news,...annual]);
  for(const day of ['2027-06-26','2027-06-27']){
    const show=rows=>pastSteps('CANDY TUNE',day,'CANDY TUNE 4th ANNIVERSARY LIVE 2027',rows);
    const single=show(aliases);
    assert.strictEqual(countSteps(single),1);
    assert(single.includes('年会費コース会員先行（同行者も年会費コース）')&&single.includes(news));
    assert.strictEqual(countSteps(show([...aliases,
      ['CANDY TUNE FC先行',news.replace('98744','100379'),'2026-12-26T18:00','2027-01-07T23:59'],
      ['KAWAII LAB. FC先行','https://kawaiilab.asobisystem.com/news/detail/100385','2026-12-26T18:00','2027-01-14T23:59'],
      ['アップグレード',news,...annual]])),4);
  }
}
{
  const url='https://fruitszipper.asobisystem.com/news/detail/93365';
  const phases=['official','pia'].map(provider=>['チケット受付',url,'2026-10-19T20:00','2026-11-01T23:59',provider]);
  const show=rows=>pastSteps('KAWAII LAB.合同','2027-01-19','災害支援基金コンサート',rows);
  const one=show(phases);
  assert.strictEqual(countSteps(one),1);
  assert(one.includes('オフィシャル先行')&&one.includes(url));
  assert.strictEqual(countSteps(show([...phases,[...phases[1].slice(0,4),'eplus'],
    ['別枠',url,...phases[0].slice(2)]])),3);
}
{
  const feed='https://idolrunwaycollection.jp/assets/data/tickets.json';
  const html=pastSteps('KAWAII LAB.合同','2027-03-07','第5回 IDOL RUNWAY COLLECTION 2027 SPRING/SUMMER Supported by TGC',[
    ['YOAKE SPACE会員先行（抽選）',feed,'2026-12-14T17:00','2026-12-31T23:59','pia']]);
  assert(html.includes('https://idolrunwaycollection.jp/#tickets')&&!html.includes(feed));
}

// The lot covers two dates, but only the 1/19 lineup contains target groups.
{
  const show=day=>context.flowTest.show({entries:curated},{
    getAttribute:n=>n==='data-group'?'KAWAII LAB.合同':'KAWAII LAB.合同|'+day+'|18:00',
    querySelector:n=>n==='h3'?{textContent:'災害支援基金コンサート'}:null,
    querySelectorAll:()=>[]
  });
  const lot='https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=35855';
  const charity=show('2027-01-19');
  assert(charity.includes(lot)&&charity.includes('オフィシャル2次先行（抽選）'));
  assert(charity.includes('11/7 20:00 〜 11/15 23:59'));
  assert(!show('2027-01-20').includes(lot));
}

// The 1/23 general sale links to Melon, while NEWS 86456 also describes
// separate closed FC rounds. Only join the full, verified public-sale pair.
{
  const src='https://cutiestreet.asobisystem.com/news/detail/86456';
  const melon='https://ticket.melon.com/performance/index.htm?prodId=213705';
  const past={...saleBase,group:'CUTIE STREET',eventDate:'2027-01-23',eventTitle:'CUTIE STREET Live in Korea 2027 WINTER',
    sourceUrl:src,ticketType:'一般発売（先着）',ticketProvider:'Melon Ticket',
    applyStart:'2026-08-24T20:00',applyEnd:'2027-01-22T11:00'};
  const current={...past,provider:'official',url:melon,urls:[melon,src],deadlineSource:melon,
    applicationWindowSource:src,applicationWindowVerified:true,deadlineVerified:true};
  const fc={...past,ticketType:'グローバルFC先行販売',applyStart:'2026-08-21T20:00',applyEnd:'2026-08-23T23:59'};
  const merged=projected([current],[past,fc],[melon]);
  assert.strictEqual(countSteps(merged),2);
  assert(merged.includes(melon)&&merged.includes(src));
  for(const v of [{deadlineSource:src},{deadlineVerified:false},{urls:[melon]},{applyEnd:'2027-01-22T12:00'}]){
    assert(!projected([{...current,...v}],[past],[melon]).includes(melon));
  }
}

{
  const seller='https://ticket.bleague.jp/clubs/bl/events/zimKhgBF9leQiBNBn6As';
  const priority={...saleBase,eventDate:'2027-01-16',group:'CANDY TUNE',
    eventTitle:'りそなグループ B.LEAGUE ALL-STAR GAME WEEKEND 2027 IN AICHI-NAGOYA DAY2',
    ticketProvider:'official',ticketType:'名古屋ダイヤモンドドルフィンズFC会員先行販売（DAY2）',
    applyStart:'2026-12-01T19:15',applyEnd:null,applicationStatus:'presale_held',
    windowCompleteness:'start-only',sourceUrl:seller};
  const html=projected([], [priority]);
  assert(html.includes('data-sale-order="2026-12-01T19:15"'));
  assert(html.includes('先行実施済み')&&html.includes('12/1 19:15開始 ／ 終了日時未取得'));
  assert(!html.includes('受付中')&&!html.includes('受付終了'));
}
