'use strict';
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('ticket-flow-sync.js', 'utf8');
const code = source.slice(0, source.indexOf('  function run(){')) +
  'globalThis.testFlowSync={dedupeTimeline,semanticKey,currentInfo,startAliasKey,sortTimeline};})();';
const context = {
  URL,
  location:{href:'https://keio-kawaiilab.github.io/keio-kawaii-lab/schedule.html'},
  document:{getElementById(){return {};}}
};
vm.runInNewContext(code,context);

function step(title,period,url,isCurrent=false) {
  const classes = new Set(isCurrent?['current']:[]);
  return {
    title,period,url,removed:false,
    classList:{contains(name){return classes.has(name);},add(name){classes.add(name);}},
    querySelector(selector){
      if(selector==='.step-title')return{textContent:title};
      if(selector==='.period')return{textContent:period};
      if(selector==='.flow-source[href]')return url?{href:url}:null;
      return null;
    },
    remove(){this.removed=true;}
  };
}
function dedupe(rows){
  const timeline={querySelectorAll(selector){
    assert.strictEqual(selector,'.step');
    return rows.filter(row=>!row.removed);
  }};
  context.testFlowSync.dedupeTimeline(timeline);
  return rows.filter(row=>!row.removed);
}
const period='10/20 12:00 〜 10/27 23:59';
const link='https://fruitszipper.asobisystem.com/news/detail/201';
let generic=step('FC先行',period,link,true);
let named=step('FRUITS ZIPPER FC先行',period,link);
let out=dedupe([generic,named]);
assert.strictEqual(out.length,1);
assert.strictEqual(out[0],named);
assert(named.classList.contains('current'),'preserve live application state when replacing alias');

out=dedupe([
  step('FRUITS ZIPPER FC先行',period,link),
  step('KAWAII LAB. FC先行',period,link)
]);
assert.strictEqual(out.length,2,'distinct named fanclubs must not disappear');

out=dedupe([
  step('FC先行',period,link),
  step('FC先行',period,'https://fruitszipper.asobisystem.com/news/detail/202')
]);
assert.strictEqual(out.length,2,'different application URLs must survive');

out=dedupe([
  step('FC先行',period,link),
  step('FRUITS ZIPPER FC先行','10/28 12:00 〜 11/1 23:59',link)
]);
assert.strictEqual(out.length,2,'different reception rounds must survive');

out=dedupe([
  step('FC先行',period,link),
  step('FRUITS ZIPPER FC先行',period,link+'?utm_source=x')
]);
assert.strictEqual(out.length,1,'tracking parameters must not duplicate one signup');

console.log('FC signup alias dedupe, distinct fanclubs, URLs, rounds and active state passed');

// CENTRAL 2027: the archive strips the eplus referral code. Preserve the
// exact lot path, other query parameters and the original application href.
const dayPass='https://eplus.jp/sf/detail/4265910005-P0030010P021001';
const weekend='https://eplus.jp/sf/detail/4265910005-P0030010P021003';
const archived='12/15 10:00 〜 1/11 23:59',live='2026/12/15 10:00 〜 2027/1/11 23:59';
const key=context.testFlowSync.semanticKey;
assert.strictEqual(key('イープラス｜1DAY PASS','',archived,dayPass),
  key('1DAY PASS','イープラス',live,dayPass+'?P1=0175'));
out=dedupe([
  step('イープラス｜1DAY PASS',archived,dayPass),
  step('イープラス｜大人2日通し券',archived,weekend),
  step('1DAY PASS',live,dayPass+'?P1=0175',true),
  step('大人2日通し券',live,weekend+'?P1=0175',true),
  step('NURO・So-net会員限定',live,'https://central-fest.com/s/cnt2027/news/detail/c27n1208')
]);
assert.strictEqual(out.length,3,'each CENTRAL pass once, plus the separate sponsor round');
assert(out[0].classList.contains('current')&&out[1].classList.contains('current'));
for(const other of [weekend,dayPass+'?P1=9999',dayPass+'?P1=0175&lot=2',dayPass+'?P1=0175&P1=9999']){
  assert.notStrictEqual(key('先行','',live,dayPass),key('先行','',live,other));
}
for(const url of ['https://eplus.jp/sf/word/0000163600',dayPass.replace('eplus.jp','example.com')]){
  assert.notStrictEqual(key('先行','',live,url),key('先行','',live,url+'?P1=0175'));
}
assert.notStrictEqual(key('先行','',live,dayPass),key('先行','',period,dayPass+'?P1=0175'));
console.log('Eplus direct referral, separate lots, windows, parameters and sellers passed');

// DAY2 at IG Arena: general and resale share one event page. The calendar's
// generic 公式／FC badge is not evidence of an artist fan-club sale.
const dayTwo='https://ticket.bleague.jp/clubs/bl/events/zimKhgBF9leQiBNBn6As';
const windows=['19:15','20:00'].map((at,i)=>{
  const name=i?'公式リセール（DAY2・出品時のみ購入可）':'B.LEAGUEチケット 一般販売（DAY2）';
  const current=key(name,'CANDY TUNE / 公式／FC','2026/12/2 '+at+' 〜 終了日時未発表',dayTwo);
  assert.strictEqual(current,key(name,'','12/2 '+at+'開始 ／ 終了日時未取得',dayTwo));
  assert.notStrictEqual(current,key('FC先行','','12/2 '+at+'開始 ／ 終了日時未取得',dayTwo));
  return current;
});
assert.notStrictEqual(windows[0],windows[1]);
console.log('B.LEAGUE DAY2 general admission and resale history keys passed');

// Kobe lineup and Hawaii explanatory notices have detail-only links,
// not a reception that should default to 受付中.
function fromOption(mode){
  const link={href:'https://kawaiilab.asobisystem.com/live_information/detail/46243',
    getAttribute(name){return name==='data-action-mode'?mode:null;}};
  return context.testFlowSync.currentInfo({querySelector(k){
    return k==='.ticket-link[href]'?link:null;
  }});
}
assert.strictEqual(fromOption('detail'),null);
assert(fromOption('apply').url);
for(const [button,expected] of [['発売情報を確認 →','発売情報を確認 ↗'],['申込ページ →','申込ページを確認 ↗']]){
  const info=context.testFlowSync.currentInfo({querySelector(k){
    return k==='.ticket-link[href]'?{textContent:button,href:'https://red-hot.ne.jp/play/detail.php?pid=py28909',
      getAttribute:()=> 'apply'}:null;
  }});
  assert.strictEqual(info.sourceText,expected);
}
console.log('Notice-only references do not create active ticket history steps');

// Five different group FC lotteries at Shizuoka shared a single landing page.
const shizuoka='https://kawaiilab.asobisystem.com/news/detail/95751';
const clubWindow='11/26 10:00 〜 11/29 23:59';
const clubs=['FRUITS ZIPPER','CANDY TUNE','SWEET STEADY','CUTIE STREET','MORE STAR'];
const parallel=clubs.map(g=>step(g+' FC先行',clubWindow,shizuoka));
parallel.push(step('CANDY TUNE FC先行',clubWindow,shizuoka,true));
parallel.push(step('TGC Premium会員先行',clubWindow,shizuoka));
assert.strictEqual(dedupe(parallel).length,6,'keep all five memberships and the Premium round');
assert(parallel[1].classList.contains('current'));

// Different TGC purchase channels share an organizer notice and start.
const tgcNotice='https://tgc.girlswalker.com/27ss/ticket/';
const tgcPeriod='1/23 10:00開始 ／ 終了日時未取得';
assert.strictEqual(dedupe(['ticket board','d ticket'].map(v=>step(v+' 一般販売（先着）',tgcPeriod,tgcNotice))).length,2);

function startAlias(group,day,offer,link,overrides={},extra=[]){
  const card={getAttribute:k=>k==='data-group'?group:'EXTERNAL|'+day+'|time|18:00'};
  const info={title:offer.ticketType,period:offer.applyStart.replaceAll('-','/').replace('T',' ')+' 〜 終了日時未発表',url:link,...overrides};
  const entries=[offer,...extra].map(o=>({group,day,offer:o}));
  return context.testFlowSync.startAliasKey(card,info,entries);
}
const heartSource='https://hearts-as-one.jp/news/77/',heartTicket='https://hearts-as-one.jp/#ticket';
const heart={ticketType:'一般2次発売',applyStart:'2027-01-06T10:00',url:heartTicket,
  applicationWindowVerified:true,applicationWindowSource:heartSource,urls:[heartSource,heartTicket],provider:'official'};
const joint='KAWAII LAB.合同';
const heartKey=startAlias(joint,'2027-01-19',heart,heartTicket);
assert.strictEqual(heartKey,key('一般2次発売','','1/6 10:00開始 ／ 終了日時未取得',heartSource));
for(const changes of [{applicationWindowVerified:false},{urls:[heartTicket]},{applyEnd:'2027-01-18T23:59'},{applicationStatus:'sold_out'}]){
  assert.strictEqual(startAlias(joint,'2027-01-19',{...heart,...changes},heartTicket),'');
}
for(const changes of [{title:'3次特別受付'},{period:'2027/1/6 12:00 〜 終了日時未発表'},
                      {period:'2027/1/6 10:00 〜 2027/1/18 23:59'},{url:'https://hearts-as-one.jp/other/'}]){
  assert.strictEqual(startAlias(joint,'2027-01-19',heart,heartTicket,changes),'');
}
assert.strictEqual(startAlias(joint,'2027-01-19',heart,heartTicket,{},[heart]),'');
for(const [group,day,pid] of [['CUTIE STREET','2027-01-29','py28909'],['SWEET STEADY','2027-02-28','py29004']]){
  const source='https://red-hot.ne.jp/play/detail.php?pid='+pid,home='https://t.pia.jp/';
  const o={...heart,ticketType:'一般発売',provider:'pia',url:source,applicationWindowSource:source,
    urls:[source,home],applyStart:'2027-01-21T20:00'};
  assert.strictEqual(startAlias(group,day,o,home),key('チケットぴあ｜一般発売','','1/21 20:00開始 ／ 終了日時未取得',source));
  assert.strictEqual(startAlias(group,day,o,home+'pia/ticketInformation.do?lotRlsCd=1'),'');
}
for(const [channel,u] of [['d ticket','https://dticket.docomo.ne.jp/event/venue/270306TGCT01'],
  ['ticket board','https://ticket.tickebo.jp/sn/tgc27ss-ip']]){
  const o={...heart,ticketType:channel+' 一般販売（先着）',applyStart:'2027-01-23T10:00',
    applicationWindowSource:tgcNotice,url:u,urls:[u,tgcNotice]};
  assert.strictEqual(startAlias(joint,'2027-03-06',o,u),key(o.ticketType,'',tgcPeriod,tgcNotice));
}
console.log('Verified opening-only sales keep one timeline entry per channel');

// One organizer page lists separate vendors, lotteries and memberships.
{
  const src='https://tgc.girlswalker.com/shizuoka/2027/ticket/';
  for(const [a,b,window] of [
    ['静岡市民先行（抽選）','TGC Premium会員先行（先着）','8/22 10:00 〜 8/28 23:59'],
    ['TGC CARD先行（先着）','d ticket先行（先着）','8/29 10:00 〜 10/23 23:59'],
    ['一般販売（先着・ticket board）','一般販売（先着・d ticket）','10/24 10:00 〜 1/8 23:59'],
    ['第1弾アップグレード抽選（ticket board）','第1弾アップグレード抽選（d ticket）','10/24 10:00 〜 11/1 23:59']
  ]){
    const kept=dedupe([step(a,window,src),step(b,window,src),step(a,window,src)]);
    assert.strictEqual(kept.length,2,a);
  }
}

// Mar 6 TGC: three simultaneous Sep 20 draws, not one FC alias.
{
  const sep='9/20 10:00 〜 9/21 23:59';
  const titles=['会場限定 特別先行（抽選）','TGC CARD特別先行（抽選）','一般特別先行（抽選）'];
  const rounds=dedupe([...titles,titles[2]].map(name=>step(name,sep,tgcNotice)));
  assert.deepStrictEqual(rounds.map(r=>r.title),titles);
  assert.strictEqual(key('ticket board 一般販売（先着）','公式／FC','2027/1/23 10:00 〜 終了日時未発表',tgcNotice),
                     key('ticket board 一般販売（先着）','',tgcPeriod,tgcNotice));
  // History omits the year visually; a live-only offer includes it.
  const dated=(period,iso)=>Object.assign(step('一般発売',period,tgcNotice),{
    getAttribute:k=>k==='data-sale-order'?iso:null
  });
  const jan=dated('1/6 10:00開始','2027-01-06T10:00');
  const dec=dated('12/25 10:00 〜 1/4 23:59','2026-12-25T10:00');
  const active=dated('2027/1/23 10:00 〜 終了日時未発表',null);
  let items=[jan,active,dec],mutations=0;
  const list={querySelectorAll:()=>items,appendChild:s=>{
    items=items.filter(x=>x!==s).concat(s);mutations++;
  }};
  context.testFlowSync.sortTimeline(list);
  assert.deepStrictEqual(items,[dec,jan,active]);
  mutations=0;
  context.testFlowSync.sortTimeline(list);
  assert.strictEqual(mutations,0,'stable timeline should not reschedule itself');
  const cached=dated('12/28 10:00開始',null);
  items=[cached,jan];context.testFlowSync.sortTimeline(list);
  assert.deepStrictEqual(items,[cached,jan]);
}
console.log('TGC parallel lotteries and year-aware, stable sale ordering passed');
for(const [title,href] of [
  ['一般発売（先着・ticket board）','https://ticket.tickebo.jp/sn/kawacolle-shizuoka2027_ip'],
  ['PPV視聴券','https://www.mellow-fan.com/ppv/fukuyamarino2026'],
  ['第1部 15:00 メンバー別1対1ビデオ通話','https://jp.applemusic.co.kr/Search/Product/result/keyword/CUTIE+STREET']
]){
  assert.strictEqual(key(title,'公式／FC',period,href),key(title,'',period,href),
    'an official badge must not cause the step to be removed and added forever');
}

// A notice and its application link describe one window, but the two
// member/video and in-person lotteries on the same notice remain distinct.
{
  const notice='https://apple01.jpg3.kr/EVENT/CUTIESTREET-1stSingle-SIGN20270117.jpg';
  const video='https://jp.applemusic.co.kr/Search/Product/result/keyword/CUTIE+STREET';
  const sign='https://jp.applemusic.co.kr/Product/Detail/view/pid/126935/cid/564';
  const one='第1部 15:00 メンバー別1対1ビデオ通話（Apple Music対象CD購入抽選）';
  const two='第2部 16:15 対面サイン会（Apple Music対象CD購入抽選）';
  const dates='12/28 11:00 〜 1/9 23:59';
  const active='2026/12/28 11:00 〜 2027/1/9 23:59';
  assert.strictEqual(dedupe([step(one,dates,notice),step(two,dates,notice)]).length,2);
  assert.strictEqual(dedupe([step(one,dates,notice),step(two,dates,notice),
    step(one,active,video,true),step(two,active,sign,true)]).length,2);
  assert.notStrictEqual(key(one,'',dates,notice),key(one,'',dates,sign));
  assert.notStrictEqual(key(one,'',dates,notice),key(one,'',period,video));

  const press='https://prtimes.jp/main/html/rd/p/000001082.000007466.html';
  const seller='https://ticket.tickebo.jp/sn/kawacolle-shizuoka2027_ip';
  const sale='一般発売（先着・ticket board）', window='12/9 18:00 〜 1/9 23:59';
  assert.strictEqual(key(sale,'',window,press),key(sale,'公式／FC',window,seller));
  assert.notStrictEqual(key(sale,'',window,press),key(sale,'公式／FC',window,seller+'2'));
}
