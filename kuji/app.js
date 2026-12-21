'use strict';
const $=sel=>document.querySelector(sel),page=$('#page'),dlg=$('#dialog'),storage='keio.kuji.arcade.v3';
const imgsrc=Object.fromEntries(['star','logo','box','disc','heart'].map(k=>[k,Art[k].toDataURL()]));
for(const kind of ['pin','key','stand','poster','ticket','sticker','book','photo','cheki'])imgsrc[kind]=Art.goods(kind).toDataURL();
function prizeSprite(label){
 const sprites=[[/バッジ/,'pin'],[/キーホルダー|チャーム/,'key'],[/アクスタ|スタンド|パネル/,'stand'],[/ポスター|タペストリー|タオル/,'poster'],[/撮影会|お見送り|交換会/,'ticket'],[/シール|ステッカー/,'sticker'],[/ファイル|メモ帳/,'book'],[/チェキ/,'cheki']];
 return img(sprites.find(([re])=>re.test(label))?.[1]||'photo')
}
const img=(key,alt='')=>`<img class="${key}" draggable="false" src="${imgsrc[key]}" alt="${alt}">`;
$('#favicon').href=imgsrc.star;
const icons={
 mute:'M3 9h4l5-5v16l-5-5H3z M16 10l5 5m0-5-5 5',
 on:'M3 9h4l5-5v16l-5-5H3z M16 9q3 3 0 6m3-9q6 6 0 12',
 help:'M8 8a4 4 0 1 1 6 3.5c-2 1-2 2-2 3.5 M12 19v.3',
 user:'M9 3h6v2h2v5h-2v2H9v-2H7V5h2z M3 21v-4h3v-2h12v2h3v4z',
 back:'M20 12H4m7-7-7 7 7 7',
 x:'M5 5l14 14M5 19 19 5', next:'M9 5l7 7-7 7',
 share:'M12 15V3M7 8l5-5 5 5M4 13v8h16v-8',
 reload:'M4 4v6h6M4 10a8 8 0 1 1 1 7',
 check:'M4 12l5 5 11-11'
};
const ico=k=>`<svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true" fill="${k==='user'?'currentColor':'none'}" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="${k==='user'?1:k==='help'?3.3:2.5}"><path d="${icons[k]}"/></svg>`;
const btn=(id,label,cls='',extras='')=>`<button type="button" data-go="${id}" class="${cls}" ${extras}>${label}</button>`;
const num=n=>n.toLocaleString('ja-JP'),yen=n=>'¥'+num(n),pct=n=>n===0?'0%':n<.01?'0.01%未満':n>99.99&&n<100?'99.99%超':parseFloat(n.toFixed(2))+'%';
const homeURL='../';
const empty=()=>({log:[],stocks:{},fav:{},paid:{},plays:0,money:0,hits:0,tries:0,album:{},sound:false,fast:false,last:0});
let db=empty(),saved=true;
try{Object.assign(db,JSON.parse(localStorage.getItem(storage)))}catch{saved=false}
let group=db.last,mode=false,index=0,day=0,count=1,c,stock,rec,screen='home',tab='history',recordView=false;
let audioCtx,timer;
window.addEventListener('storage',event=>{
 if(event.key!==storage)return;
 try{
  db=Object.assign(empty(),JSON.parse(event.newValue));header();
  if(screen==='setup'){
   const previousLimit=limit();
   setup(false);
   if(dlg.open&&$('#amount')){
    if(previousLimit===limit())estimate();
    else{
     const selected=selectedAmount();
     amount();
     if($('#amount')&&Number.isInteger(selected)&&selected>=1&&selected<=limit()){
      const field=$('#amount');
      field.value=[...field.options].some(o=>o.value===String(selected))?String(selected):'custom';
      $('#customfield').hidden=field.value!=='custom';$('#custom').value=selected;estimate()
     }
    }
   }else if(dlg.open&&$('#gradePicker'))updateGrades(currentGrade(),$('#gradePicker').dataset.member);
   else if(dlg.open&&$('.poolsummary'))rates()
  }
  if(screen==='profile')myPage(false);
 }catch{}
});
function toast(s){$('#toast').textContent=s;clearTimeout(timer);timer=setTimeout(()=>$('#toast').textContent='',3100)}
function persist(){
 try{localStorage.setItem(storage,JSON.stringify(db));saved=true}
 catch{saved=false;toast('保存できないため、この画面を閉じるまでの記録です')}
}
function sound(type){
 if(!db.sound)return;
 try{
 const a=audioCtx??=new (window.AudioContext||window.webkitAudioContext)();
 if(a.state==='suspended')a.resume();
 (type==='rare'?[523,659,784,1047,1318]:type==='win'?[523,784,1047]:type==='flip'?[440,659]:[554]).forEach((v,j)=>{
 const o=a.createOscillator(),gn=a.createGain(),t=a.currentTime+.082*j;o.type='square';o.frequency.value=v;o.connect(gn);gn.connect(a.destination);
 gn.gain.setValueAtTime(.028,t);gn.gain.exponentialRampToValueAtTime(.0001,t+.145);o.start(t);o.stop(t+.15)
 })
 }catch{}
}
function sky(){
 let el=$('#sky'),w=el.clientWidth,h=el.clientHeight,sm=w<680,k=sm?2:Math.max(2,Math.min(3,Math.round(w/480)));
 el.replaceChildren(Art.scene(Math.round(w/k),Math.max(140,Math.round(h/k)),sm))
}
let resize;window.addEventListener('resize',()=>{cancelAnimationFrame(resize);resize=requestAnimationFrame(sky)});sky();
function header(){
 $('header').innerHTML=`<div class="nav"><a href="${homeURL}" class="brand" aria-label="慶應カワラボ同好会のホームページへ">${img('star')}<span>慶應カワラボ同好会</span></a><div class="tools">
 ${btn('sound',ico(db.sound?'on':'mute'),'icon','aria-label="効果音" aria-pressed="'+db.sound+'" title="効果音"')}
 ${btn('help',ico('help'),'icon','aria-label="遊び方" title="遊び方"')}
 ${btn('mypage',ico('user')+'マイページ','account')}
 </div></div>`
}
function render(html,view,top=true){
 screen=view;page.className=view+(mode?' mint':' pink');page.innerHTML=html;
 if(top)window.scrollTo(0,0);
}
const nameOf=cd=>cd?'CDスクラッチ':'すきくじ';
function home(){
 const machine=(cd)=>btn(cd?'cd':'suki',`<span class="art">${img(cd?'disc':'box')}</span><span class="bar"><span>${nameOf(cd)}</span><i class="play"></i></span>`,'machine '+(cd?'mint':'pink'));
 render(`<div class="intro">
  <h1>${img('logo','カワラボ運試し')}</h1>
  <div class="ribbon">${img('heart')}<span>シミュレーター</span>${img('heart')}</div>
 </div>
 <div class="machines">${machine(false)}${machine(true)}</div>
 <div class="hint"><a class="guide club-link" href="${homeURL}">同好会サイトへ</a>${btn('help',`<b>?</b> あそびかた`,'guide')}</div>
 <footer>無料で遊べる非公式シミュレーターです。<br class="small">実際の購入や景品の発送はありません。</footer>`,'home')
}
function dialog(title,html){
 dlg.innerHTML=`<div class="dhead"><h2 id="dt">${title}</h2>${btn('close',ico('x'),'icon','aria-label="閉じる"')}</div><div class="dcontent">${html}</div>`;
 if(!dlg.open)dlg.showModal();dlg.scrollTop=0;
}
dlg.addEventListener('click',e=>{if(e.target===dlg&&e.clientX!==0){const b=dlg.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dlg.close()}})
function help(){
 dialog('あそびかた',`<section class="teach">${img('box')}<div><h3>すきくじ</h3><p>「くじ・推し」でグループと推しを選べます。「回数変更」では100連までの抽選や、推しが出るまでの自動抽選もできます。</p></div></section>
 <section class="teach">${img('disc')}<div><h3>CDスクラッチ</h3><p>「公演・推し」でグループや公演日を選んで、銀色の部分を指で削ろう。複数枚のときは、1枚削ると全枚数の結果が出ます。</p></div></section>
 <h3>賞が出るまで</h3><p>回数や枚数の変更画面で「賞が出るまで」を選びます。S賞は推しの指定に関係なく、最初のS賞で終了します。ほかの賞に戻すと、選んでいた推しの指定も戻ります。CDは対象の券がなくなった場合も終了します。</p>
 <h3>記録について</h3><p>マイページには、このブラウザでの成績と直近100回分の抽選履歴を保存。すべて架空の結果です。実際の購入、課金、景品の発送はありません。</p>
 <h3>確率について</h3><p>すきくじは販売ページに掲載された賞ごとの確率を使用。CDは配布総数を仮定して試算します。最初に券を削るかボタンを押した時点で全枚数を抽選し、途中で閉じても結果は履歴に残ります。条件と出典は各くじで確認できます。</p>
 <label class="toggle"><input type="checkbox" id="fast" ${db.fast?'checked':''}>開封演出をスキップする</label>
 <a href="${homeURL}">慶應カワラボ同好会のサイトへ</a>`)
}

const titles=c=>c.cd?c.title:c.title+'すきくじ';
const options=(arr,cur)=>arr.map(([k,v])=>`<option value="${k}" ${String(cur)===String(k)?'selected':''}>${v}</option>`).join('');
const select=(id,label,opts,cur,cl='')=>`<label class="field ${cl}"><span>${label}</span><select id="${id}">${options(opts,cur)}</select></label>`;
const groupField=()=>select('group','グループ',groups.map((v,i)=>[i,v]),group);
// A single inline list keeps member selection inside the existing sheet on mobile.
function memberField(id,names,selected,allowAny=true){
 const value=names.includes(selected)?selected:allowAny?'':names[0];
 const entries=allowAny?['',...names]:names;
 const choices=entries.map(m=>btn('choose',m||'指定なし','','data-name="'+m+'" aria-pressed="'+(m===value)+'"')).join('');
 return `<div id="${id}" class="member-field" data-value="${value}">
  <button type="button" class="member-line" data-go="members" aria-expanded="false" aria-controls="${id}List">
   <span>推しメン</span><b>${value||'指定なし'}</b>${ico('next')}
  </button>
  <div class="members" id="${id}List" role="group" aria-label="推しメンの選択" hidden>${choices}</div>
 </div>`
}
function toggleMembers(field,expanded){
 field.querySelector('.member-line').setAttribute('aria-expanded',expanded);
 field.querySelector('.members').hidden=!expanded
}
function lockMember(field,locked){
 const line=field.querySelector('.member-line');
 if(locked)toggleMembers(field,false);
 line.disabled=locked;
 line.querySelector('b').textContent=locked?'指定なし（S賞）':field.dataset.value||'指定なし'
}
function chooseMember(button,keyboard){
 const field=button.closest('.member-field'),value=button.dataset.name;
 field.dataset.value=value;
 field.querySelector('.member-line b').textContent=value||'指定なし';
 for(const opt of field.querySelectorAll('[data-name]'))opt.setAttribute('aria-pressed',opt===button);
 toggleMembers(field,false);
 if(field.id==='oshi')draft.oshi=value;
 if(field.id==='aim')refreshAim();
 if(field.id==='targetMember')updateGrades(currentGrade(),value);
 if(keyboard)$('#'+field.id+' .member-line')?.focus({preventScroll:true})
}
const panel=(title,content,back='home',pic='')=>`<article class="panel"><div class="mast">${btn(back,ico('back')+'戻る','back','aria-label="戻る"')}<h2>${pic?img(pic):''}${title}</h2></div><div class="body">${content}</div></article>`;
function loadConfig(){
 c=config(mode,group,index,day);
 stock=mode?(db.stocks[c.key]??=deck(c)):null;
 count=Math.max(1,Math.min(count,limit()))
}
function limit(){return mode?Math.min(c.cap,Math.floor(stock.left/c.multi)):c.cap}
const fav=()=>c.names.includes(db.fav[group])?db.fav[group]:'';
function active(e){
 return editionStatus(e)==='開催中'
}
const poolNote=(v,total)=>v.declaredPool===total?'（公表枚数）':'（仮定）';
const byAmount=cfg=>cfg?.cd&&(cfg.i===5||cfg.unit==='amount');
const unit=()=>mode?(byAmount(c)?'口':'枚'):'回';
let draft;
function playOptions(){
 const option=(action,pic,label)=>btn(action,img(pic)+label,'linker','aria-haspopup="dialog"');
 return `<div class="play-options" role="group" aria-label="オプション">
  ${option('edit','heart',mode?'公演・推し':'くじ・推し')}
  ${option('quantity','ticket',mode?(byAmount(c)?'口数変更':'枚数変更'):'回数変更')}
  ${option('rates','star','賞品・確率')}
 </div>`
}
function playHead(){
 return `<div class="play-head"><h3>${groups[group]}</h3><p>${c.title}${mode?'':'すきくじ'}</p>${mode?'<div class="note">'+c.date+'　'+c.hall+'</div>':''}</div>`
}
function setup(top=true){
 loadConfig();rec=null;recordView=false;
 if(mode)return scratch(top);
 render(panel('すきくじ',`${playHead()}
 <div class="box-stage">${btn('draw',img('box','くじ箱'),'boxbutton','aria-label="くじ箱をタップして引く"')}</div>
 ${btn('draw',count===1?'1回引く':count+'連を引く','primary')}${playOptions()}`,'home','box'),'setup',top)
}
function liveTitle(i){
 const e=liveAt(i);
 return (e.date?e.date+'　':'')+e.title+' ／ '+e.hall
}
function edit(){
 const {g,i,d,oshi}=draft,cfg=config(mode,g,i,d);
 const opts=series(mode,g).map(j=>[j,mode?liveTitle(j):editionStatus(editionAt(j))+'　'+editionAt(j).title]);
 dialog(mode?'公演・推しを変更':'くじ・推しを変更',`
 ${select('pickgroup','グループ',groups.map((m,k)=>[k,m]),g)}
 ${select('edition',mode?'公演':'すきくじ',opts,i)}
 ${mode?`<div class="field"><span>日付</span><div class="dates">${cfg.dates.map((date,k)=>btn('day-'+k,date,d===k?'chosen':'','aria-pressed="'+(d===k)+'"')).join('')}</div></div>`:''}
 ${memberField('oshi',cfg.names,oshi)}
 ${btn('apply','決定','primary')}`)
}
const quantityTitle=()=>mode?(byAmount(c)?'口数変更':'枚数変更'):'回数変更';
function drawTabs(current){
 const tabs=[['quantity',unit()+'数指定'],['target','賞が出るまで']];
 if(!mode)tabs.push(['until','推しが出るまで']);
 return `<div class="draw-tabs" role="group" aria-label="引き方">${tabs.map(([id,label])=>btn(id,label,'','aria-pressed="'+(id===current)+'"')).join('')}</div>`
}
function amount(){
 if(limit()<1)return settings();
 const menu=[...new Set([1,10,20,50,100,count,limit(),...Object.keys(c.bonus||{}).map(Number)])].filter(v=>v<=limit()).sort((a,b)=>a-b).map(n=>[n,n+unit()+(c.multi>1?'　／　スクラッチ'+n*c.multi+'枚':'')]);
 menu.push(['custom','自分で入力']);
 dialog(quantityTitle(),`${drawTabs('quantity')}
 ${select('amount',mode?(byAmount(c)?'抽選口数':'CDの枚数'):'回数',menu,count)}<label class="field" hidden id="customfield"><span>1〜${limit()}${unit()}</span><input type="number" inputmode="numeric" id="custom" min="1" max="${limit()}" required value="${count}"></label>
 <div id="estimate" aria-live="polite"></div>
 ${btn('setcount','決定','primary')}`);
 estimate()
}
const selectedAmount=()=>$('#amount').value==='custom'?+$('#custom').value:+$('#amount').value;
function estimate(){
 const n=selectedAmount(),prior=db.paid[c.key]||0;
 if(!Number.isInteger(n)||n<1||n>limit()){$('#estimate').textContent='';return}
 const fee=shipping(c,n,prior);
 $('#estimate').innerHTML=`${c.multi>1?'<p class="split">スクラッチ <b>'+n*c.multi+'枚</b></p>':''}<p class="split">${mode?'1本以上当たる確率（仮定）':topPrizes(c).map(p=>p.grade+'賞').join('か')+'が出る確率'} <b>${pct(chance(c,stock,n))}</b></p><p class="split">仮想合計 <b>${yen(n*c.price+fee)}</b></p>
 <p class="note">${mode?(c.sources?cdTerms(c)+'<br>':'')+'CDの送料は含みません。1回ごとに参加賞のポストカードが付きます。':'1回'+num(c.price)+'円。'+((c.shippingFee??990)?'累計'+(c.shippingEvery??20)+'個ごとに送料'+num(c.shippingFee??990)+'円を加算します。':'送料はかかりません。')}${!mode&&c.bonus[n]?'<br>'+n+'連特典　'+c.bonus[n]:''}</p>`
}
const link=(url,title)=>`<a href="${url}" target="_blank" rel="noopener noreferrer">${title}</a>`;
const badge=g=>`<span class="badge ${['SS','S','特別'].includes(g)?'gold':g==='A'||g==='B'?'rose':''}">${g}賞</span>`;
function cdTerms(v){
 const amount=v.unit==='amount', cap='declaredCap' in v?v.declaredCap:v.cap;
 const per=amount?yen(v.price)+'ごとに':'CD1枚（'+yen(v.price)+'）で';
 return per+'スクラッチ'+v.multi+'枚'+(cap?'。1会計'+(amount?'最大'+num(cap*v.multi)+'枚まで':'CD'+num(cap)+'枚まで'):'。ゲームでは1回100'+(amount?'口':'枚')+'まで')+'。'
}
function cdSources(v){
 const labels=['公演の公式案内','配布条件','関連告知','補足情報'];
 return '<div class="cd-sources">'+v.sources.map((url,i)=>link(url,labels[i])).join('')+'</div>'
}
function liveConditions(v){
 const pool=v.declaredPool?'公表された配布総数は'+num(v.declaredPool)+'枚です。':'配布総数は未公表のため、初期値の'+num(v.total)+'枚は仮定です。';
 return '<h3>配布条件</h3><p>'+cdTerms(v)+'参加賞は当選時もポストカード1枚。'+(v.note||'')+'</p>'+
  '<h3>確率の計算</h3><p>'+pool+'現在の設定は'+num(stock.total)+'枚。引いた券を戻さず、残りの当選本数と残り枚数から計算します。配分が不明な絵柄は均等と仮定し、参加資格や引換制限は再現していません。</p>'
}
function rates(){
 const special=mode&&index===3&&group===4;
 const tr=c.prizes.map((p,k)=>`<tr><td>${badge(p.grade)}</td><td>${canTarget(c,stock,k)?btn('pickgrade-'+k,p.label,'prize-link','aria-label="'+p.grade+'賞　'+p.label+'が出るまでの設定"'):p.label}${p.each?'<small>各 '+p.each+'本</small>':''}</td>${mode?`<td>${stock.counts[k]} / ${p.count}</td>`:''}<td>${mode?stock.left?pct(stock.counts[k]/stock.left*100):'—':p.rate.toFixed(2)+'%'}</td></tr>`).join('');
 dialog('賞品・確率',`<h3>${groups[group]}</h3><p>${titles(c)} ${mode?c.date+' '+c.hall:''}</p>${mode?`<div class="poolsummary">残り ${num(stock.left)} / ${num(stock.total)}枚${poolNote(c,stock.total)} ${btn('stock','枚数設定・リセット','subaction')}</div>`:''}
 ${c.prizes.some((_,k)=>canTarget(c,stock,k))?'<p class="note">青い賞品名から「賞が出るまで」を設定できます。</p>':''}
 <table><thead><tr><th>等級</th><th>賞品</th>${mode?'<th>残 / 初期</th>':''}<th>${mode?'次の1枚':'公表値'}</th></tr></thead><tbody>${tr}
 ${mode?`<tr><td colspan="2">参加賞のみ</td><td>${num(stock.left-sum(stock.counts))}</td><td>${stock.left?pct((1-sum(stock.counts)/stock.left)*100):'—'}</td></tr>`:''}</tbody></table>
 ${mode&&c.sources?liveConditions(c):mode?`<h3>配布総数は仮定です</h3><p>1グループ・1公演日につき ${num(stock.total)} 枚と仮定。${special?'この公演のMORE STARは本数も未確認のため、他グループと同じ配分を7人に適用した仮想版です。':'告知の当選本数を各日に適用しています。'}引いた券は戻さず、残りの当選本数と総数から次の確率を計算しています。</p>
 <p>${index===4?'初期値15,000枚は'+link('https://www.billboard-japan.com/d_news/detail/162591/2','全国の売上速報')+'30,823枚を2日で割った概数です。':index===2?'初期値17,315枚は'+link('https://ameblo.jp/710502/entry-12976090862.html','全国デイリー売上の二次資料')+'を参考にした試算用の値です。':'初期値15,000枚は比較用に置いた仮の枚数です。'}会場で配られた実数や実際の当選確率を示すものではありません。</p>
 <p>参加賞は当選時も1枚。メンバー別の枠がある賞はその本数で、配分が不明な絵柄は均等に抽選します。参加条件や重複当選時の交換は再現していません。${index===0&&group===1?'村川緋杏はS賞・B賞の対象外です。':''}</p>`:
 `<h3>連続くじの特典</h3>${Object.entries(c.bonus).map(([n,v])=>`<p>${n}連　${v}</p>`).join('')}
 <p>1回ごとに掲載確率で独立抽選します。販売時の設定を再現し、実際の残数・売り切れは反映しません。絵柄やメンバーは均等と仮定。選択特典は自引きの集計に含めません。連続特典は該当する回数を一度に引いたときのみ付きます。</p>`}
 ${mode&&c.sources?cdSources(c):link(c.url,special?'参考にした他グループの告知':mode?'公式の抽選会案内':'公式のすきくじページ')}`)
}
function settings(){
 const min=Math.max(wins(c),c.multi);
 dialog('スクラッチの枚数',`<h3>${groups[group]}　${c.date}</h3><p>${c.title} ／ ${c.hall}</p><label class="field"><span>仮の総配布枚数（${num(min)}〜1,000,000枚）</span><input type="number" id="pool" min="${min}" max="1000000" inputmode="numeric" value="${stock.total}"></label>
 <div class="inline">${[...new Set([5000,c.total,30000])].filter(n=>n>=min).map(n=>btn('pool-'+n,num(n)+(n===c.total?'（初期値）':''),'mini')).join('')}</div>
 <p>このグループ・公演日のくじを、当たり${wins(c)}本が入った状態に戻します。抽選履歴と成績は残ります。</p>
 ${btn('reset-stock','この枚数で最初から遊ぶ','primary')}`)
}
const gradeOnly=(cfg,k)=>cfg.prizes[k]?.grade==='S';
const effectiveMember=(cfg,k,member)=>gradeOnly(cfg,k)?'':member;
function autoConfirm(){
 dialog(quantityTitle(),`${drawTabs('until')}
 ${memberField('aim',c.names,fav()||c.names[0],false)}
 <div id="aimGrade"></div><div id="aimAction" aria-live="polite"></div>`);
 refreshAim()
}
function refreshAim(){
 const member=$('#aim').dataset.value,prev=$('#aimPrize')?.value;
 const list=c.prizes.flatMap((p,k)=>canTarget(c,stock,k,effectiveMember(c,k,member))?[[k,p.grade+'賞　'+p.label]]:[]);
 $('#aimGrade').innerHTML=select('aimPrize','狙う賞',[['','どの賞でも'],...list],prev??'');
 refreshAimAction()
}
function refreshAimAction(){
 const value=$('#aimPrize').value,member=$('#aim').dataset.value;
 lockMember($('#aim'),value!==''&&gradeOnly(c,+value));
 $('#aimAction').innerHTML=value===''
  ?'<p class="note">推しの個別賞が出るまで最大100回。連続特典は付きません。</p>'+btn('auto','スタート','primary')
  :targetAction(+value,effectiveMember(c,+value,member))
}
function targetAction(k,member){
 if(!canTarget(c,stock,k,member))return '';
 const p=c.prizes[k],grade=p.grade+'賞';
 const goal=(member?member+'の':'')+grade;
 const rule=mode
  ?(c.multi>1?'当たったCDの分は全'+c.multi+'枚開封。':'')+'対象の券がなくなった場合も終了します。'
  :'1回ずつ自動抽選。100回を超えても続けます。連続特典は付きません。';
 const pair=member&&p.variants.some(v=>v.includes('・')&&v.includes(member))?'推しを含むペアが対象です。':'';
 const odds=member?'<b>推定確率 '+pct(targetChance(c,stock,k,member)*100)+(mode?'（次の1枚）':'（1回）')+'</b> ':'';
 return `<p class="note">${odds}${pair}${rule}</p>${btn('chase-'+k,goal+'が出るまで'+(mode?'削る':'引く'),'primary chase')}`
}
function targetChoices(c,stock,selected,member){
 const grades=c.prizes.map((_,i)=>i).filter(i=>canTarget(c,stock,i,effectiveMember(c,i,member)));
 const membersFor=i=>gradeOnly(c,i)?[]:c.names.filter(m=>canTarget(c,stock,i,m));
 // Keep a stale selection unconfirmed if the last matching ticket was drawn elsewhere.
 const k=selected===undefined?(grades.find(i=>membersFor(i).length)??grades[0]):grades.includes(selected)?selected:null;
 const names=k==null?c.names.filter(m=>grades.some(i=>!gradeOnly(c,i)&&canTarget(c,stock,i,m))):membersFor(k);
 return {grades,k,names}
}
const currentGrade=()=>Number($('#gradePicker').dataset.selected);
function gradePicker(selected,member=''){
 dialog(quantityTitle(),`${drawTabs('target')}
 <div id="gradePicker"><div id="gradeMember"></div><div id="gradeOptions"></div><div id="gradeDetail" aria-live="polite"></div></div>`);
 updateGrades(selected,member)
}
function updateGrades(selected,member=''){
 const {grades,k,names}=targetChoices(c,stock,selected,member);
 const picker=$('#gradePicker'),options=$('#gradeOptions'),holder=$('#gradeMember');
 picker.dataset.selected=k??-1;
 picker.dataset.member=member;
 if(options.dataset.grades!==grades.join(',')){
  const choices=grades.map(i=>btn('pickgrade-'+i,c.prizes[i].grade+'賞')).join('');
  options.dataset.grades=grades.join(',');
  options.innerHTML=grades.length?`<h3>狙う賞</h3><div class="grade-choices" role="group" aria-label="狙う賞" style="--columns:${Math.min(5,grades.length)}">${choices}</div>`:''
 }
 for(const b of options.querySelectorAll('button'))b.setAttribute('aria-pressed',b.dataset.go==='pickgrade-'+k);
 const locked=gradeOnly(c,k);
 const lineup=locked?c.names:names;
 if(holder.dataset.names!==lineup.join(',')||$('#targetMember')?.dataset.value!==member){
  holder.dataset.names=lineup.join(',');
  holder.innerHTML=lineup.length?memberField('targetMember',lineup,member):''
 }
 if($('#targetMember'))lockMember($('#targetMember'),locked);
 let detail='';
 if(k!=null){
  const p=c.prizes[k];
  const odds=mode?p.grade+'賞 残り '+num(stock.counts[k])+'本 ／ '+num(stock.left)+'枚'+poolNote(c,stock.total):p.grade+'賞全体 '+pct(p.rate)+'　'+yen(c.price)+' / 回';
  detail=`<div class="target-prize">${prizeSprite(p.label)}<div><b>${p.label}</b><small>${odds}</small></div></div>${targetAction(k,effectiveMember(c,k,member))}`
 }else if(!grades.length){
  const other=member&&c.prizes.some((_,i)=>canTarget(c,stock,i));
  detail=`<p class="note">${other?member+'が当たる券は残っていません。':!limit()?'スクラッチが1口分残っていません。':'当たりの券は残っていません。'}</p>
  ${other?btn('gradeonly','賞だけで選ぶ','outline'):''}${btn('stock','枚数設定・リセット',other?'ghost':'outline')}`
 }
 $('#gradeDetail').innerHTML=detail
}

function addRecord(r){
 db.plays+=drawCount(r);db.money+=r.cost;
 db.last=r.g;
 if(!r.cd)db.paid[c.key]=(db.paid[c.key]||0)+r.n;
 db.log.unshift(r);db.log.length=Math.min(100,db.log.length);
 const album=db.album[c.key]??={};
 for(const t of r.tickets){
  const [k,v,post]=t,n=quantity(t);
  if(k>=0)album[k+'-'+v]=(album[k+'-'+v]||0)+n;
  if(post>=0)album['p-'+post]=(album['p-'+post]||0)+n;
  if(r.fav){db.tries+=n;if(isOshi(c,t,r.fav))db.hits+=n}
 }
 persist()
}
const favHits=(r,cfg=c)=>countWhere(r,t=>isOshi(cfg,t,r.fav));
const bingo=r=>countWhere(r,t=>t[0]>=0);
function draw(auto=false,target,member=''){
 if(screen!=='setup'||limit()<count)return;
 const chasing=target!==undefined,previous=db.paid[c.key]||0;
 rec=chasing?runToGrade(c,stock,target,gradeOnly(c,target)?'':fav(),previous,member):run(c,stock,auto?100:count,fav(),auto,previous);
 addRecord(rec);recordView=false;
 if(db.fast||((!mode||chasing)&&matchMedia('(prefers-reduced-motion: reduce)').matches))return result();
 if(mode&&!chasing){
   screen='scratch';placePrize();$('.play-options').hidden=true;
 }else{
 const message=chasing?(member?member+'の':'')+c.prizes[target].grade+'賞が出るまで抽選中…':auto?'推しを探しています…':rec.n+'回分のくじを抽選中';
 render(panel('抽選中…',`<div class="spin">${img(mode?'disc':'box')}<p>${message}</p></div>${btn('skip','結果をみる','ghost')}`,'home'),'opening');
 sound('flip');const r=rec;setTimeout(()=>{if(screen==='opening'&&r===rec)result()},900)
 }
}
const foilMarkup='<canvas id="foil" width="600" height="280" role="button" tabindex="0" aria-label="銀色の部分をこすって削る" aria-describedby="message"></canvas>';
function scratch(top=true){
 const n=count*c.multi,full=!limit();
 const first=full?btn('stock','スクラッチを補充','primary'):btn('open',n===1?'1枚開ける':n+'枚まとめて開ける','primary');
 render(panel('CDスクラッチ',`${playHead()}
 <div class="scratch-card">
  <div class="ticket-top">${img('star')} SCRATCH TICKET ${img('star')}</div>
  <div class="foil"><div class="under" aria-live="polite">${full?'配布終了':''}</div>${full?'':foilMarkup}</div>
  <div id="message">${full?'残りの券が1口分未満です':n>1?'1枚削ると'+n+'枚分の結果が出るよ':'銀色の部分をこすってね'}</div>
 </div>
 <div id="next">${first}</div>${playOptions()}
 <div id="more" hidden>${btn('nextcard','もう1枚削る','ghost')}</div>`,'home','disc'),'setup',top);
 if(!full){
  coat();
  const more=$('#more button');
  let touch;
  more.addEventListener('touchstart',e=>{
   touch=e.touches.length===1?e.touches[0]:null
  },{passive:true});
  more.addEventListener('touchcancel',()=>{touch=null});
  more.addEventListener('touchend',e=>{
   const start=touch,end=e.changedTouches[0];touch=null;
   if(!start||!end||start.identifier!==end.identifier||e.touches.length||!e.cancelable)return;
   if(Math.hypot(end.clientX-start.clientX,end.clientY-start.clientY)>12)return;
   // Suppress the compatibility click before exposing the options below.
   e.preventDefault();more.click()
  },{passive:false})
 }
}
function placePrize(){
 const el=$('.under');
 el.setAttribute('aria-hidden','true');
 if(rec.tickets.length>1){
  el.innerHTML=`<strong>当たり ${bingo(rec)}本</strong><b>全${rec.tickets.length}枚</b>`;
  return
 }
 const t=rec.tickets[0],p=c.prizes[t[0]];
 el.innerHTML=`<strong>${p?p.grade+'賞':'参加賞'}</strong><b>${p?p.label:'ポストカード'}</b><span>${p?variant(c,t):c.names[t[2]]}</span>`;
 el.classList.toggle('winner',!!p)
}
let foilTexture;
function makeFoil(){
 const texture=document.createElement('canvas');texture.width=600;texture.height=280;
 const a=texture.getContext('2d');
 const grad=a.createLinearGradient(30,0,570,280);
 ['#849bb7','#d7e1ef','#f5faff','#b4c4da','#e5f3ff','#a9bbd5'].forEach((color,j)=>grad.addColorStop(j/5,color));a.fillStyle=grad;a.fillRect(0,0,600,280);
 for(let j=0;j<12500;j++){a.fillStyle=Math.random()<.5?'#fff6':'#0c31551c';a.fillRect(Math.random()*600,Math.random()*280,2,2)}
 a.fillStyle='#5a6d89';a.textAlign='center';a.font='900 46px sans-serif';a.fillText('✦  SCRATCH  ✦',300,157);
 return texture
}
function coat(){
 const f=$('#foil'),a=f.getContext('2d',{willReadFrequently:true});
 a.drawImage(foilTexture??=makeFoil(),0,0);
 let last=null,steps=0,startPos;
 function erase(e){
  if(!f.isConnected||!f.hasPointerCapture(e.pointerId))return;
  const b=f.getBoundingClientRect(),x=(e.clientX-b.x)*600/b.width,y=(e.clientY-b.y)*280/b.height;
  a.globalCompositeOperation='destination-out';a.lineWidth=92;a.lineCap='round';a.beginPath();a.moveTo(...(last||[x+.1,y]));a.lineTo(x,y);a.stroke();last=[x,y];
  if(++steps%4===0)check()
 }
 function check(){
  if(!f.isConnected)return;
  const data=a.getImageData(0,0,600,280).data;let cleared=0;
  for(let y=5;y<280;y+=10)for(let x=5;x<600;x+=10)if(!data[(y*600+x)*4+3])cleared++;
  if(cleared>385)openOne()
 }
 f.onpointerdown=e=>{
  if(e.button!==0||!e.isPrimary)return;
  if(screen==='setup')draw();
  if(screen!=='scratch'||!f.isConnected)return;
  last=null;startPos=[e.clientX,e.clientY];f.setPointerCapture(e.pointerId);erase(e)
 };
 f.onpointermove=erase;
 f.onpointerup=e=>{
  if(!startPos||!e.isPrimary)return;
  if(Math.hypot(e.clientX-startPos[0],e.clientY-startPos[1])<=(e.pointerType==='touch'?12:7))openOne();
  else check();
  last=null;startPos=null
 };
 f.onpointercancel=()=>{last=null;startPos=null;check()};
 f.onclick=e=>{if(e.detail===0)openOne()};
 f.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();openOne()}}
}
function openOne(){
 if(screen==='setup')draw();
 const f=$('#foil');if(!f||screen!=='scratch')return;
 if(rec.tickets.length>1)return result();
 f.remove();$('.under').removeAttribute('aria-hidden');
 const [k,,post]=rec.tickets[0];
 sound(k<0?'flip':'rare');
 $('#message').textContent=k<0?'参加賞をゲット！':('参加賞　'+c.names[post]+' のポストカード');
 $('#next').innerHTML=btn('skip','結果を見る','primary');
 if(limit()>0)$('#more').hidden=false
}
function nextCard(keyboard){
 if(screen!=='scratch'||!rec||rec.tickets.length!==1||$('#foil')||$('#more').hidden)return;
 // Refresh stock in case another tab used the last ticket.
 loadConfig();
 if(!limit())return setup(false);
 rec=null;screen='setup';
 const under=$('.under');
 under.textContent='';under.classList.remove('winner');
 under.insertAdjacentHTML('afterend',foilMarkup);
 coat();
 $('#message').textContent='銀色の部分をこすってね';
 $('#next').innerHTML=btn('open','1枚開ける','primary');
 $('#more').hidden=true;
 $('.play-options').hidden=false;
 if(keyboard)$('#foil').focus({preventScroll:true})
}
function gradeTotals(r,cfg){
 const tally=new Map(cfg.prizes.map(p=>[p.grade+'賞',0]));
 for(const t of r.tickets){
  const k=t[0];
  const label=k<0?'参加賞のみ':cfg.prizes[k].grade+'賞';
  tally.set(label,(tally.get(label)||0)+quantity(t))
 }
 return [...tally].filter(([,n])=>n>0)
}
function gradeSummary(r){
 const rows=gradeTotals(r,c),largest=Math.max(...rows.map(([,n])=>n));
 const max=largest>=10000?2:largest>=100?3:r.cd?4:5;
 const width=Math.ceil(rows.length/Math.ceil(rows.length/max));
 return `<dl class="grade-counts" aria-label="賞ごとの内訳" style="--cols:${width}">${rows.map(([grade,n])=>
  `<div><dt>${grade}</dt><dd>${num(n)}<span>${r.cd?(grade==='参加賞のみ'?'枚':'本'):'個'}</span></dd></div>`
 ).join('')}</dl>`
}
function breakdown(r){
 const map=new Map;
 for(const t of r.tickets){
  if(t[0]<0)continue;
  const key=t.slice(0,2).join('-');
  if(!map.has(key))map.set(key,{t,n:0});map.get(key).n+=quantity(t)
 }
 return [...map.values()].sort((a,b)=>a.t[0]-b.t[0]).map(({t,n},i)=>{
 const prize=c.prizes[t[0]];
 return `<div class="prize ${isOshi(c,t,r.fav)?'favorite':''} ${['特別','SS','S'].includes(prize.grade)?'rare':''}" style="--delay:${Math.min(i,10)*42}ms">${badge(prize.grade)}${prizeSprite(prize.label)}<div><strong>${variant(c,t)||groups[r.g]} ${isOshi(c,t,r.fav)?img('heart','推し'):''}</strong><small>${prize.label}</small></div><b>×${num(n)}</b></div>`
 }).join('')
}
const targeted=r=>Number.isInteger(r.target);
const matchedTicket=(r,cfg=c)=>r.tickets.find(t=>matchesTarget(cfg,t,r.target,r.targetMember));
const goalName=(r,cfg=c)=>(r.targetMember?r.targetMember+'の':'')+cfg.prizes[r.target].grade+'賞';
function caption(r,cfg=c){
 if(targeted(r)){
  const grade=goalName(r,cfg);
  return r.targetAt?num(r.targetAt)+(r.cd?'枚':'回')+'目で'+grade+'！':grade+'が出る前に配布終了'
 }
 return r.cd?'当たり '+bingo(r)+'本 ／ '+drawCount(r)+'枚':r.until?favHits(r,cfg)?r.n+'回目で自引き！':'100回で自引きならず':r.n+'回の抽選結果'
}
function targetResult(r){
 const ticket=matchedTicket(r),name=ticket?variant(c,ticket):'';
 const detail=ticket?[name===r.targetMember?'':name,c.prizes[r.target].label].filter(Boolean).join('　')
  :r.left<c.multi?'残りの券が1口分に満たないため終了しました。':c.prizes[r.target].grade+'賞の残りが0本になったため終了しました。';
 return `<p class="target-detail">${detail}</p>${r.cd?'<p>スクラッチ '+num(drawCount(r))+'枚中　当たり '+num(bingo(r))+'本</p>':''}`
}
function result(){
 const r=rec,hit=favHits(r),rare=r.tickets.some(t=>t[0]>=0&&['特別','SS','S'].includes(c.prizes[t[0]].grade));
 const posts=c.names.map((m,j)=>[m,countWhere(r,t=>t[2]===j)]).filter(v=>v[1]>0);
 if(!recordView)sound(rare?'rare':hit||bingo(r)?'win':'flip');
 const headline=r.targetMember?`<p class="goal-name">${img('heart')} ${goalName(r)}</p><strong>${r.targetAt?num(r.targetAt)+(r.cd?'枚':'回')+'目で自引き！':'当たらず終了'}</strong>`:`<strong>${caption(r)}</strong>`;
 render(panel(recordView?'過去の結果':'抽選結果',`<div class="resulthead ${rare?'lucky':''}">${rare&&!targeted(r)?'<div class="jackpot">'+img('star')+' 上位賞ゲット！ '+img('star')+'</div>':''}<div class="eyebrow">${groups[r.g]}</div>${headline}
 ${targeted(r)?targetResult(r):''}
 <p>${titles(c)} ${r.cd?r.date||c.date:''}</p>
 ${r.fav?`<p>${r.targetMember?'全賞の自引き合計':img('heart')+' '+r.fav+' の自引き'}　${num(hit)}個</p>`:''}
 ${gradeSummary(r)}</div>
 <div class="split cost"><span>仮想合計 <small>${mode?(byAmount(c)?num(r.n)+'口':'CD '+num(r.n)+'枚'):'送料 '+yen(r.fee)+' 込み'}</small></span><b>${yen(r.cost)}</b></div>
 ${mode?`<p class="note center">抽選後の残り ${num(r.left)} / ${num(r.total)} 枚${poolNote(c,r.total)}</p>`:''}
 ${r.perk?`<div class="perk">${r.n}連特典　${r.perk}</div>`:''}
 <div class="list ${db.fast||recordView?'instant':''}">${breakdown(r)}</div>
 ${mode?`<h3 class="sub">参加賞のポストカード　${num(drawCount(r))}枚${bingo(r)?'<small>（当たり分を含む）</small>':''}</h3><div class="postcards">${posts.map(([m,n])=>`<span>${m} ×${num(n)}</span>`).join('')}</div>`:''}
 <div class="footacts">${btn('share',ico('share')+' 結果をシェア','outline')}${btn(targeted(r)?'retry':'again',ico('reload')+' もう一度','primary')}</div>
 ${btn(recordView?'mypage':'home',ico('back')+(recordView?'マイページに戻る':'トップに戻る'),'ghost bottom-back')}`,recordView?'mypage':'again'),'result')
}
function share(){
 const r=rec,canvas=Art.scene(480,400,false),b=canvas.getContext('2d');
 b.imageSmoothingEnabled=false;b.drawImage(Art.logo,73,12);
 b.fillStyle='#172655';b.fillRect(41,89,398,214);b.fillStyle='white';b.fillRect(44,92,392,205);
 b.fillStyle=mode?'#a4f5ec':'#ffc5de';b.fillRect(49,97,382,42);
 b.drawImage(mode?Art.disc:Art.box,49,151,136,102);
 const line=(s,x,y,z,w=355)=>{b.textAlign='center';b.font='900 '+z+'px sans-serif';b.fillStyle='#172655';b.fillText(s,x,y,w)};
 line(groups[group]+'   /   '+nameOf(mode),240,125,19);
 line(caption(r),302,185,23,240);
 const best=targeted(r)?matchedTicket(r):r.tickets.filter(t=>t[0]>=0).sort((a,b)=>a[0]-b[0])[0];
 const bestName=best?(r.targetMember?c.prizes[best[0]].label:c.prizes[best[0]].grade+'賞　'+(variant(c,best)||c.prizes[best[0]].label))
  :targeted(r)?'スクラッチ '+num(drawCount(r))+'枚':'参加賞 ポストカード';
 line(bestName,302,217,16,234);line(r.fav?r.fav+' 自引き '+favHits(r)+'個':'仮想合計 '+yen(r.cost),302,246,15,234);
 line(titles(c)+(mode?'　'+c.date:''),240,280,13);
 b.fillStyle='#172655';b.fillRect(77,309,326,28);b.font='bold 13px sans-serif';b.fillStyle='white';b.fillText('慶應カワラボ同好会 ｜ 非公式シミュレーター',240,328);
 const out=document.createElement('canvas');out.width=1440;out.height=1200;const a=out.getContext('2d');a.imageSmoothingEnabled=false;a.drawImage(canvas,0,0,1440,1200);
 const text=groups[group]+' '+titles(c)+(mode?' CDスクラッチ':'')+'をシミュレーション！\n'+caption(r)+'　'+bestName+(r.fav?'\n'+r.fav+' 自引き '+favHits(r)+'個':'')+'\n#カワラボ運試し #慶應カワラボ';
 dialog('結果をシェア',`<img class="sharepic" src="${out.toDataURL()}" alt="今回のシミュレーション結果"><p>長押しでも画像を保存できます。Xには文章だけが入るので、画像は投稿画面で追加してね。</p>
 <div class="footacts"><a class="outline" download="kawalab-result.png" href="${out.toDataURL()}">画像を保存</a><a class="primary" href="https://twitter.com/intent/tweet?text=${encodeURIComponent(text)}&url=${encodeURIComponent(document.querySelector('link[rel="canonical"]').href)}" target="_blank" rel="noopener noreferrer">Xでシェア</a></div>`)
}

function albumView(){
 const sets=[];
 for(const cd of [false,true])for(const i of series(cd,group)){
  const base=config(cd,group,i);
  for(let d=0;d<(cd?base.dates.length:1);d++){
   const cfg=config(cd,group,i,d),data=db.album[cfg.key];
   if(!data)continue;
   let rows=[...cfg.prizes];
   if(cd)rows.push({label:'ポストカード',grade:'参加',variants:cfg.names});
   const items=rows.map((p,j)=>{
    let parts=p.variants.map((m,v)=>[m||p.label,data[(j===cfg.prizes.length?'p':j)+'-'+v]||0]);
    return `<div class="albumline"><strong>${p.grade}賞　${p.label}</strong><div class="postcards">${parts.map(([m,a])=>`<span class="${a?'got':'missing'}">${m}${a?' ×'+a:''}</span>`).join('')}</div></div>`
   }).join('');
   sets.push(`<details><summary>${titles(cfg)} ${cd?' · '+cfg.date:''} <small>${Object.keys(data).length} / ${sum(rows.map(p=>p.variants.length))}種</small></summary>${items}</details>`)
  }
 }
 return groupField()+(sets.join('')||'<p class="empty">このグループの記録はまだありません。</p>')
}
function myPage(top=true){
 const recent=db.log.map((r,j)=>{
  const date=new Date(r.at).toLocaleString('ja-JP',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
  if(r.cd?!liveAt(r.i):!editionAt(r.i)){
   return '<div class="hist">'+img(r.cd?'disc':'box')+'<span><small>'+date+'　'+groups[r.g]+'</small>'+nameOf(r.cd)+'　'+num(drawCount(r))+'回 ／ '+yen(r.cost)+'<small>詳細を読み込めませんでした</small></span></div>'
  }
  const cfg=config(r.cd,r.g,r.i,r.d);
  return btn('history-'+j,`${img(r.cd?'disc':'box')}<span><small>${date}　${groups[r.g]}</small>${titles(cfg)} ${r.cd?cfg.date:''}<small>${targeted(r)?caption(r,cfg):drawCount(r)+'回'} ／ ${yen(r.cost)}${r.fav?' ／ 推し ×'+num(favHits(r,cfg)):''}</small></span>`,'hist')
 }).join('');
 render(panel('マイページ',`<div class="stats"><div>抽選回数<b>${num(db.plays)}回</b></div><div>仮想合計<b>${yen(db.money)}</b></div><div>自引き率<b>${db.tries?pct(db.hits/db.tries*100):'—'}</b></div></div>
 <p class="note">推しを指定した抽選 ${num(db.tries)}回のうち、推しが出たのは ${num(db.hits)}回。ペアは含み、参加賞・連続特典は除きます。</p>
 <div class="tabs">${btn('recent','抽選履歴',tab==='history'?'active':'')}${btn('album','コレクション',tab==='album'?'active':'')}</div>
 ${tab==='album'?albumView():recent||`<div class="empty">${img('star')}<p>まだくじを引いていません。</p>${btn('home','くじを選ぶ','primary')}</div>`}
 <p class="note center">${saved?'このブラウザに保存中。抽選履歴は直近100回分です。':'この画面を閉じると記録は残りません。'}</p>
 ${db.plays?btn('clear','すべての記録を消す','ghost danger'):''}`),'profile',top)
}
function start(cd){
 mode=cd;day=0;index=series(cd,group)[0];count=1;
 const last=db.recent?.[Number(cd)+'-'+group];
 if(last&&(last.latest===index||!(cd?extraLives:extraEditions).has(index))&&series(cd,group).includes(last.i)){index=last.i;day=last.d}
 setup()
}
document.addEventListener('change',e=>{
 const t=e.target;switch(t.id){
 case 'fast':db.fast=t.checked;persist();break;
 case 'group':group=+t.value;db.last=group;persist();myPage(false);break;
 case 'pickgroup':draft.g=+t.value;draft.i=series(mode,draft.g)[0];draft.d=0;draft.oshi=db.fav[draft.g];edit();break;
 case 'edition':draft.i=+t.value;draft.d=0;edit();break;
 case 'aimPrize':refreshAimAction();break;
 case 'amount':$('#customfield').hidden=t.value!=='custom';if(t.value==='custom'){$('#custom').focus();$('#custom').select()}estimate();break
 }
});
document.addEventListener('input',e=>{if(e.target.id==='custom')estimate()});
document.addEventListener('click',async e=>{
 const target=e.target.closest('[data-go]');if(!target||target.disabled)return;
 const [action,part]=target.dataset.go.split('-'),n=+part;
 const current=++navigation;
 if(['suki','cd','mypage'].includes(action)){
  await (action==='mypage'?Promise.all(feeds):feeds[Number(action==='cd')]);
  if(current!==navigation)return;
 }
 if(!['sound','open','draw','auto','chase'].includes(action))sound();
 if(dlg.open&&['home','suki','cd','mypage'].includes(action))dlg.close();
 switch(action){
 case 'home':home();break;
 case 'sound':db.sound=!db.sound;persist();header();sound('flip');toast('効果音 '+(db.sound?'ON':'OFF'));break;
 case 'help':help();break;
 case 'close':dlg.close();break;
 case 'mypage':tab='history';myPage();break;
 case 'recent':tab='history';myPage(false);break;
 case 'album':tab='album';myPage(false);break;
 case 'suki':start(false);break;
 case 'cd':start(true);break;
 case 'rates':rates();break;
 case 'edit':draft={g:group,i:index,d:day,oshi:fav()};edit();break;
 case 'members':toggleMembers(target.closest('.member-field'),target.getAttribute('aria-expanded')!=='true');break;
 case 'choose':chooseMember(target,e.detail===0);break;
 case 'day':draft.d=n;edit();break;
 case 'apply':
 group=draft.g;index=draft.i;day=draft.d;
 db.fav[group]=$('#oshi').dataset.value;db.last=group;
 (db.recent??={})[Number(mode)+'-'+group]={i:index,d:day,latest:series(mode,group)[0]};persist();dlg.close();setup(false);break;
 case 'quantity':amount();break;
 case 'target':if(!$('#gradePicker'))gradePicker(undefined,$('#aim')?.dataset.value??fav());break;
 case 'gradeonly':gradePicker();break;
 case 'pickgrade':if($('#gradePicker'))updateGrades(n,$('#gradePicker').dataset.member);else gradePicker(n);break;
 case 'chase':{
  if(screen!=='setup'||!dlg.open||!($('#gradePicker')||$('#aimPrize')))break;
  const member=effectiveMember(c,n,$('#gradePicker')?.dataset.member??$('#aim').dataset.value);
  if(!canTarget(c,stock,n,member)){gradePicker(n,member);break}
  if($('#aimPrize')&&member)db.fav[group]=member;
  dlg.close();draw(false,n,member);break
 }
 case 'setcount':if($('#amount').value==='custom'&&!$('#custom').reportValidity())break;count=selectedAmount();dlg.close();setup(false);break;
 case 'stock':settings();break;
 case 'pool':$('#pool').value=n;break;
 case 'reset':{
  const field=$('#pool');field.required=true;if(!field.reportValidity())break;
  db.stocks[c.key]=deck(c,+field.value);persist();dlg.close();setup(false);toast('スクラッチを補充しました');break
 }
 case 'until':autoConfirm();break;
 case 'auto':db.fav[group]=$('#aim').dataset.value;dlg.close();draw(true);break;
 case 'draw':draw();break;
 case 'open':openOne();break;
 case 'nextcard':nextCard(target.matches(':focus-visible'));break;
 case 'skip':if(screen==='opening'||screen==='scratch')result();break;
 case 'share':share();break;
 case 'again':if(recordView)count=targeted(rec)?1:rec.n;setup();break;
 case 'retry':{const {target:k,targetMember}=rec;if(recordView)count=1;setup();gradePicker(k,targetMember);break}
 case 'history':rec=db.log[n];group=rec.g;mode=rec.cd;index=rec.i;day=rec.d;loadConfig();recordView=true;result();break;
 case 'clear':dialog('記録を消しますか？','<p>履歴・成績・コレクション・推し設定と、すべてのくじの残数を初期化します。元には戻せません。</p>'+btn('erase','すべて消す','primary')+btn('close','キャンセル','ghost'));break;
 case 'erase':db=empty();group=0;tab='history';persist();dlg.close();header();myPage();break
 }
});
// The two feeds contain only newly published games. Keep the built-in games
// playable even when a request times out or an individual record is damaged.
function acceptsGame(v,cd){
 const int=(n,max)=>Number.isInteger(n)&&n>=1&&n<=max;
 const safe=(s,max)=>typeof s==='string'&&s.trim().length>0&&s.length<=max&&!/[<>&"'\x00-\x1f\x7f]/u.test(s);
 const list=(a,max)=>Array.isArray(a)&&int(a.length,max)&&new Set(a).size===a.length;
 const validDate=s=>{
  if(typeof s!=='string'||!/^20\d\d-\d\d-\d\d \d\d:\d\d$/.test(s))return false;
  const t=Date.parse(s.replace(' ','T')+'Z');
  return Number.isFinite(t)&&new Date(t).toISOString().slice(0,16).replace('T',' ')===s
 };
 if(!v||v.missing||v.state||!int(v.id,999999999)||!groups.includes(v.group)||!safe(v.title,75)||!int(v.price,100000)||
    !list(v.names,30)||!v.names.every(n=>safe(n,24)&&!/[\s・]/.test(n))||
    !Array.isArray(v.prizes)||!list(v.prizes.map(p=>p?.grade),30))return false;
 const allowed=['id','group','title','names','prizes','price',...(cd?
   ['hall','date','sources','unit','multi','cap','total','participation','note']:
   ['start','end','shippingFee','shippingEvery','bonus'])];
 if(Object.keys(v).some(k=>!allowed.includes(k)))return false;
 let total=0;
 for(const p of v.prizes){
  if(Object.keys(p).some(k=>!['grade','label','variants',...(cd?['count','each']:['rate'])].includes(k)))return false;
  if(!safe(p.grade,10)||!safe(p.label,64))return false;
  const a=p.variants;
  if(a!=='common'&&a!=='members'&&!(list(a,200)&&a.every(x=>safe(x,48))))return false;
  if(cd){
   if(!int(p.count,1000000)||p.each!==undefined&&(!int(p.each,1000000)||a==='common'||p.each*(a==='members'?v.names:a).length!==p.count))return false;
   total+=p.count
  }else{
   const r=Math.round(p.rate*100);
   if(typeof p.rate!=='number'||!int(r,10000)||Math.abs(p.rate*100-r)>1e-8)return false;
   total+=r
  }
 }
 if(cd)return typeof v.date==='string'&&validDate(v.date+' 00:00')&&v.date>='2026-12-14'&&safe(v.hall,60)&&
  (v.note===undefined||safe(v.note,100))&&v.participation==='postcard'&&['cd','amount'].includes(v.unit)&&
  int(v.multi,30)&&(v.cap===null||int(v.cap,500))&&(v.total===null||int(v.total,1000000)&&v.total>=v.multi)&&total<=(v.total??1000000)&&
  list(v.sources,4)&&v.sources.every(u=>typeof u==='string'&&/^https:\/\/(?:kawaiilab|fruitszipper|candytune|sweetsteady|cutiestreet|morestar)\.asobisystem\.com\/news\/detail\/[1-9]\d{0,9}\/?$/.test(u));
 return total===10000&&validDate(v.start)&&validDate(v.end)&&v.start<v.end&&int(v.shippingEvery,10000)&&
  (v.shippingFee===0||int(v.shippingFee,100000))&&v.bonus&&typeof v.bonus==='object'&&!Array.isArray(v.bonus)&&
  Object.entries(v.bonus).every(([k,s])=>/^(?:[1-9]\d?|100)$/.test(k)&&safe(s,64))
}
async function loadGames(cd){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),3500);
 try{
  const response=await fetch((cd?'cd':'kuji')+'.json',{cache:'no-cache',signal:controller.signal});
  if(!response.ok)return;
  const rows=await response.json();
  if(!Array.isArray(rows))return;
  const ids=new Set(cd?[]:editions.map(e=>Number(e.url.split('/').pop()))),events=new Set();
  for(const v of rows){
   if(!acceptsGame(v,cd)||ids.has(v.id))continue;
   if(cd){
    const key=v.group+'|'+v.date;
    if(events.has(key))continue;
    events.add(key);addLive(v)
   }else addEdition(v);
   ids.add(v.id)
  }
 }catch{ /* Offline: the original lineup remains available. */ }
 finally{clearTimeout(timeout)}
}
let navigation=0;
const feeds=[loadGames(false),loadGames(true)];
header();
home();
