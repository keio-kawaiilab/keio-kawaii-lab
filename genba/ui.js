const $=id=>document.getElementById(id),stage=$('stage'),modal=$('modal');
const club=new URL('../',location.href).href;
const book='<svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M2 3h6l2 2 2-2h6v13h-6l-2 1-2-1H2zM10 5v12" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>';
const cat=mode=>'<div class="mascot"><canvas class="cat" width="96" height="76" data-mode="'+mode+'" aria-hidden="true"></canvas></div>';
const listButton=()=>'<button class="mini" data-act="list">'+book+' 対応会場一覧 <b>'+venues.length+'会場</b></button>';
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const link=(url,name,cls='')=>'<a class="'+cls+'" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+name+'</a>';
let steps=[],banned=[],current,screen='home',sound=false,ac,timer;
function soundUI(){
 $('sound').innerHTML='<svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path fill="currentColor" d="M2 9H6L12 4V20L6 15H2Z"/><path stroke="currentColor" stroke-width="2.3" d="'+(sound?'M15 8Q19 12 15 16 M18 5Q25 12 18 19':'M15 9L21 15M21 9L15 15')+'"/></svg>';
 $('sound').setAttribute('aria-pressed',sound);$('sound').ariaLabel='効果音を'+(sound?'オフ':'オン')+'にする';
}
function beep(notes=[620]){
 if(!sound)return;
 try{
  ac??=new (window.AudioContext||window.webkitAudioContext)();
  if(ac.state==='suspended')ac.resume();
  notes.forEach((n,i)=>{const o=ac.createOscillator(),g=ac.createGain(),t=ac.currentTime+i*.086;o.type='square';o.frequency.value=n;g.gain.setValueAtTime(.03,t);g.gain.exponentialRampToValueAtTime(.0001,t+.12);o.connect(g);g.connect(ac.destination);o.start(t);o.stop(t+.14)})
 }catch{}
}
function render(name,html){
 screen=name;
 stage.innerHTML='<section class="'+name+'">'+html+'</section>';cats();window.scrollTo(0,0);stage.setAttribute('aria-label',stage.querySelector('h2,h1')?.innerText||'会場アキネーター');stage.focus({preventScroll:true});
}
function home(){
 steps=[];banned=[];current=null;saveRound();
 render('home','<div class="tag">ライブ会場当てゲーム</div><h1 aria-label="会場アキネーター" class="logo" data-text="会場アキネーター"><i class="spark l"></i><span>会場</span><b>アキネーター</b><i class="spark r"></i></h1>'+cat('home')+'<p class="intro">ライブ会場をひとつ思い浮かべてね。<br>キミの<strong>「現場」</strong>、当ててみせるよ！</p><button class="start" data-act="start">捜査スタート</button>'+listButton());
}
const answerOptions=[[2,'はい','yes'],[-2,'いいえ','no'],[1,'たぶんそう','likely'],[-1,'たぶん違う','unlikely'],[0,'わからない','unknown']];
const answerName=a=>answerOptions.find(o=>o[0]===a)[1];
const storageKey='genba.r3.game';
const musicKey='genba.r2.sound';
let recentClick=-Infinity;
try{sound=localStorage.getItem(musicKey)==='on'}catch{}
function saveRound(){
 try{
  if(!steps.length&&!banned.length){sessionStorage.removeItem(storageKey);return}
  sessionStorage.setItem(storageKey,JSON.stringify({steps:steps.map(s=>[s.q.id,s.a,!!s.checking,s.q.label]),banned,win:screen==='won'}));
 }catch{}
}
function restoreRound(){
 try{
  const s=JSON.parse(sessionStorage.getItem(storageKey));
  if(!s||!Array.isArray(s.steps)||!Array.isArray(s.banned)||s.steps.length>28||s.banned.length>4)return false;
  if(!s.steps.every(([id,a,,label])=>questions[id]?.label===label&&[-2,-1,0,1,2].includes(a)))return false;
  if(!s.banned.every(b=>Number.isInteger(b.i)&&venues[b.i]&&Number.isInteger(b.at)&&b.at<=s.steps.length))return false;
  steps=s.steps.map(([id,a,checking])=>({q:questions[id],a,checking}));banned=s.banned;
  update(s.win);return true;
 }catch{return false}
}
function controls(){
 return '<div class="tools">'+(steps.length||banned.length?'<button class="link" data-act="back">戻る</button><button class="link" data-act="record">回答履歴</button>':'')+'<button class="link" data-act="'+(steps.length?'quit':'home')+'">タイトルへ</button></div>';
}
function update(won=false){
 current=decide(steps,banned.map(x=>x.i));
 const q=current.q;
 if(!q){
  if(!current.guess||banned.length>=4)lost();
  else result(won);
  saveRound();return
 }
 const count=current.matchCount;
 const number=String(steps.length+1).padStart(2,'0');
 const hidden=count<=20;
 const progress=hidden?55:Math.round(100*(1-Math.log(count)/Math.log(venues.length)));
 const check=banned.at(-1)?.at===steps.length?'再捜査！':hidden?'推理中…':count<=100?'ふむふむ…':'捜査中';
 const meter='<div class="radar"><span class="qcount">Q.'+number+'</span><div class="scan"><div><span>'+check+'</span><b>'+(hidden?'有力候補 <em aria-label="ひみつ">???</em> 会場':'有力候補 <em>'+count+'</em> 会場')+'</b></div><div class="bar '+(hidden?'secret':'')+'"><div style="width:'+Math.max(2,progress)+'%"></div></div></div></div>';
 let label=esc(q.label).replace("ドーム、スタジアム","ドーム、<wbr><span style='white-space:nowrap'>スタジアム</span>");
 const hint=q.hint||(q.family==='name'?'略称や旧名で迷ったら「わからない」でOK。':'');
 const answers=answerOptions.map(([a,n,c])=>'<button class="answer '+c+'" data-value="'+a+'">'+(Math.abs(a)===2?'<i class="mark" aria-hidden="true"></i>':'')+n+'</button>').join('');
 render('play',meter+cat('question')+'<div class="panel question"><h2>'+label+'</h2>'+(hint?'<p class="hint">'+esc(hint)+'</p>':'')+'</div><div class="answers">'+answers+'</div>'+controls());
 saveRound();
}
function showLog(){
 const log=steps.map(({q,a},i)=>'<button class="recordItem" data-review="'+i+'"><small>Q.'+String(i+1).padStart(2,'0')+'</small><span>'+esc(q.label)+'</span><b>'+answerName(a)+'</b></button>').join('');
 openInfo('回答履歴','<p class="hint">直したい質問を選んでね。その質問から答え直せるよ。</p><div class="record">'+log+'</div>');
}
function review(i){
 const step=steps[i];
 if(!step)return;
 openInfo('Q.'+(i+1)+' に戻る？','<p>'+esc(step.q.label)+'</p><p class="hint">ここから先の回答は取り消されます。</p><button class="flat gold" data-rewind="'+i+'">この質問からやり直す</button><button class="flat" data-act="record">履歴に戻る</button>')
}
function showReason(){
 const v=current.rows[0].v;
 const proof=evidence(v,steps,banned.map(b=>b.i));
 const left=proof.at(-1)?.count??venues.length-banned.length;
 const start=venues.length-banned.length;
 const weak=proof.some(h=>Math.abs(h.a)===1);
 const caveat=banned.length?'一度「違うよ」と言われた会場を除いて、':'';
 const intro=left===1?(proof.length===1?'この答えが決め手！':steps.length+'問のうち、この'+proof.length+'つで特定！'):'この答えがヒントになったよ。';
 const rows=proof.map(h=>'<li><div class="caseTag"><b>Q.'+String(h.index).padStart(2,'0')+'</b><strong class="'+(h.a>0?'positive':'negative')+'">'+answerName(h.a)+'</strong><span>残り <b>'+h.count+'</b> 会場</span></div>'+esc(h.q.label)+'</li>').join('');
 const foot=(weak?'「たぶん」もその方向で数えたよ。':'')+(left===1?'':(proof.length?'条件に合うのは'+left+'会場。最後は回答全体から予想したよ。':'ぴったり合う手がかりが少なくて、最後は勘も頼りにしたよ。'));
 openInfo('なんでわかったの？','<div class="replay"><strong>'+intro+'</strong><p>'+caveat+start+'会場から振り返ってみよう。</p><ol>'+rows+'</ol><div class="found">'+esc(v.n)+'</div>'+(foot?'<p class="hint">'+foot+'</p>':'')+'</div>');
}
function result(win){
 const v=current.rows[0].v;
 const venue='<h2>'+esc(v.n)+'</h2><p class="hint">'+esc(v.p)+'・'+esc(v.a)+' ／ '+kinds[v.t]+'</p>';
 if(!win){
  render('result',cat('guess')+'<div class="panel guess"><div class="subtitle">'+(banned.length?'今度こそ…ここだ！':'キミが思い浮かべた現場は…')+'</div>'+venue+'<div class="row"><button class="flat gold" data-act="win">正解！</button><button class="flat" data-act="wrong">違うよ</button></div></div>'+controls());
  return
 }
 const guide=link(club+(v.id?'venue.html?id='+encodeURIComponent(v.id):'venues.html'),book+(v.id?'この会場のガイド':'同好会の会場ガイド'),'guideText');
 const share=link('https://twitter.com/intent/tweet?text='+encodeURIComponent(shareText(v)),'𝕏 でシェア','flat share');
 const score='<div class="receipt"><span>全国 <b>'+venues.length+'</b> 会場</span><span><b>'+steps.length+'</b> 問で特定</span><span>'+(banned.length?'<b>'+(banned.length+1)+'</b> 回目の予想':'一発的中！')+'</span></div>';
 render('result won',cat('win')+'<div class="panel souvenir"><div class="stamp">現場特定！</div>'+venue+score+'<button class="flat reason" data-act="reason">なんでわかったの？ <span aria-hidden="true">›</span></button><button class="flat gold make" data-act="ticket">'+book+' 記念チケットをつくる</button><div class="row">'+share+'<button class="flat" data-act="copy">結果をコピー</button></div>'+guide+'</div><div class="tools"><button class="link" data-act="home">タイトルへ</button><button class="link again" data-act="start">もう一度遊ぶ</button></div>');
 screen='won';saveRound();
 if(!matchMedia('(prefers-reduced-motion: reduce)').matches)confetti()
}
function confetti(){
 const bits=document.createElement('div');bits.className='bits';bits.ariaHidden='true';stage.append(bits);
 for(let i=0;i<44;i++){
  const b=document.createElement('i');
  b.style.cssText='left:'+Math.random()*100+'%;animation-duration:'+(1.3+Math.random()*1.4)+'s;animation-delay:'+Math.random()*.4+'s;background:'+['#ffe266','#6dfacb','#fa8dcb','#f9f7ff'][i%4];
  bits.append(b)
 }
 setTimeout(()=>bits.remove(),3300)
}
function shareText(v){
 const url=location.hostname.endsWith('.chatgpt.site')||location.hostname==='127.0.0.1'||location.hostname==='localhost'||location.protocol==='file:'?'':'\n'+new URL('./',location.href).href;
 return '慶應カワラボの会場アキネーターに「'+v.n+'」を'+steps.length+'問で'+(banned.length?'当てられた！':'一発で当てられた！')+'\n全国'+venues.length+'会場に対応'+'\n#会場アキネーター #慶應カワラボ同好会'+url;
}
function lost(){
 const near=current.rows.filter(r=>r.cost<.99);
 const tip=near.length<=6&&steps.some(h=>h.a)?'<div class="shortlist"><p>最後まで迷ったのは…</p>'+near.map(e=>'<b>'+esc(e.v.n)+'</b>').join('')+'</div>':'<p>ヒントが足りなかったみたい。<br>思い浮かべた会場は一覧にあるかな？</p>';
 render('result',cat('question')+'<div class="panel"><h2>今回はお手上げ…！</h2>'+tip+listButton()+'</div><button class="start" data-act="start">もう一度遊ぶ</button>'+controls())
}
function back(){
 if(banned.length&&banned.at(-1).at===steps.length)banned.pop();else steps.pop();
 update()
}
function openInfo(title,html){
 $('modalTitle').textContent=title;$('info').innerHTML=html;modal.showModal();modal.scrollTop=0;
}
function venueList(){
 openInfo('対応会場一覧','<input type="search" id="search" autocomplete="off" aria-label="会場名・都道府県・エリアを検索" placeholder="会場名・都道府県・エリア"><div class="filters"><select id="region" aria-label="地方を選択"><option value="">全国</option>'+regions.map((n,i)=>'<option value="'+i+'">'+n+'</option>').join('')+'</select><select id="kind" aria-label="会場の種類"><option value="">全ジャンル</option>'+Object.entries(kinds).map(([i,n])=>'<option value="'+i+'">'+n+'</option>').join('')+'</select></div><div id="matches"  aria-live="polite"></div><div id="list" tabindex="0"></div><p class="hint">一部の旧名や通称でも検索できます。過去の会場も含みます。公演予定は主催者の案内を確認してね。</p>');
 const norm=t=>t.normalize('NFKC').toLowerCase().replace(/[ァ-ヶ]/g,k=>String.fromCharCode(k.charCodeAt(0)-96)).replace(/[^a-z0-9ぁ-ん一-龥ー]/g,'');
 for(const v of venues){
   let alt=v.n.replace(/Sapporo|Namba|Shinjuku|Haneda|DiverCity|Yokohama|Nagoya|Osaka Bayside|Fukuoka/g,c=>({Sapporo:'札幌',Namba:'難波',Shinjuku:'新宿',Haneda:'羽田',DiverCity:'ダイバーシティ',Yokohama:'横浜',Nagoya:'名古屋','Osaka Bayside':'大阪ベイサイド',Fukuoka:'福岡'}[c]));
   v.key=norm([v.n,v.p,v.a,v.s,kinds[v.t],regions[v.r],alt,alt.replace(/Zepp/gi,'ゼップ'),v.n.replace(/arena/gi,'アリーナ').replace(/hall/gi,'ホール'),v.n.replace(/Spotify /,'')].join(' '))
  }
 function search(){
  const terms=$('search').value.trim().split(/\s+/).map(norm);
  const filtered=venues.filter(v=>(!$('region').value||v.r===Number($('region').value))&&(!$('kind').value||v.t===$('kind').value)&&terms.every(w=>v.key.includes(w)));
  $('matches').textContent='全'+venues.length+'会場中 '+filtered.length+'件';
  $('list').innerHTML=filtered.map(v=>'<div class="item">'+esc(v.n)+'<small>'+esc(v.p)+'・'+esc(v.a)+' ／ '+kinds[v.t]+'</small></div>').join('')||'該当する会場がありません。';
  $('list').scrollTop=0
 }
 $('region').onchange=$('kind').onchange=$('search').oninput=search;search()
}
function help(){
 openInfo('遊び方','<p>全国'+venues.length+'会場から、好きな現場をひとつ思い浮かべてね。会場名を入力する必要はないよ。</p><p>探偵ねこの質問に5択で答えよう。迷ったら「たぶんそう」や「わからない」でOK。答えに合わせて次の質問が変わるよ。</p><p>予想が外れたら「違うよ」で再捜査。正解したら「なんでわかったの？」で答え合わせ。記念チケットも作れるよ！</p><p>「有力候補」は今の回答によく合う会場数。途中から数はひみつ。押し間違えたら「回答履歴」で戻れます。</p><button data-act="list" class="flat gold">対応会場を確認</button><p class="hint">制作　'+link(club,'慶應 横浜KAWAII LAB.同好会')+'<br>非公式のファン企画です。会場の分類・表記はゲーム用です。各グループや会場との公式な関係はありません。<br>回答はこのタブで一時保存します。効果音の設定は端末に残ります。シェアや外部サイトを開く操作で、各サービスに移動します。<br>参考　'+link(club+'venues.html','会場ガイド')+' ／ '+link('https://live-ensei.com/venues/','ライブ宿ノート')+'</p>');
}
function notify(msg){$('notice').textContent=msg;clearTimeout(timer);timer=setTimeout(()=>$('notice').textContent='',2200)}
$('help').onclick=help;$('close').onclick=()=>modal.close();
$('sound').onclick=()=>{sound=!sound;try{localStorage.setItem(musicKey,sound?'on':'off')}catch{}soundUI();beep([523,784])};
modal.onclick=e=>{const b=modal.getBoundingClientRect();if(e.target===modal&&(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom))modal.close()};
document.addEventListener('click',async e=>{
 const el=e.target.closest('button');
 if(!el||el.disabled)return;
 if(el.dataset.review!==undefined){modal.close();review(+el.dataset.review);return}
 if(el.dataset.rewind!==undefined){
  const index=+el.dataset.rewind;modal.close();steps=steps.slice(0,index);banned=banned.filter(b=>b.at<=index);update();return
 }
 const act=el.dataset.act;
 if(el.dataset.value!==undefined&&current?.q){
  if(e.detail>0&&performance.now()-recentClick<150)return;
  recentClick=performance.now();
  const a=Number(el.dataset.value);
  steps.push({q:current.q,a,checking:current.checking});beep([a>0?740:a<0?440:540]);update();return
 }
 if(!act)return;
 if((act==='win'||act==='wrong')&&e.detail>0&&performance.now()-recentClick<200)return;
 if(modal.open)modal.close();
 if(act==='start'){steps=[];banned=[];beep([392,523,659]);update()}
 if(act==='back'){beep([392]);back()}
 if(act==='quit')openInfo('捜査をやめる？','<p>これまでの回答を消して、タイトルに戻ります。</p><button class="flat gold" data-act="home">タイトルに戻る</button><button class="flat" data-act="resume">捜査を続ける</button>');
 if(act==='home')home();
 if(act==='reason'&&screen==='won')showReason();
 if(act==='list')venueList();if(act==='record')showLog();if(act==='ticket')trophy(current.rows[0].v);
 if(act==='win'){beep([523,659,784,1047]);result(true)}
 if(act==='wrong'){banned.push({i:current.rows[0].v.i,at:steps.length});beep([392,330]);update()}
 if(act==='copy'){
  const text=shareText(current.rows[0].v);
  try{await navigator.clipboard.writeText(text);notify('結果をコピーしたよ！')}
  catch{openInfo('結果をコピー','<p style="white-space:pre-line;user-select:all">'+esc(text)+'</p><p class="hint">上の文章を選択してコピーしてね。</p>')}
 }
});
soundUI();if(!restoreRound())home();
