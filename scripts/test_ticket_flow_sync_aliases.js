'use strict';
const fs = require('fs'), vm = require('vm'), assert = require('assert');
const source = fs.readFileSync('ticket-flow-sync.js', 'utf8');
const code = source.slice(0, source.indexOf('  function run(){')) +
  'globalThis.testFlowSync={dedupeTimeline,semanticKey,currentInfo};})();';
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
