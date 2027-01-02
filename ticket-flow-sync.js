(function(){
  "use strict";

  var cards=document.getElementById("cards");
  if(!cards)return;

  function clean(value){
    return String(value==null?"":value).normalize("NFKC").replace(/[\s　]+/g," ").trim();
  }

  function safeUrl(value){
    var text=clean(value);
    return /^https?:\/\//i.test(text)?text:"";
  }

  function hostOf(value){
    var text=safeUrl(value);
    if(!text)return"";
    try{return new URL(text,location.href).hostname.toLowerCase();}catch(_error){return"";}
  }

  function saleFamily(title,provider,url){
    // A generic official badge does not make a PPV, overseas seller or
    // ticket-board sale an FC draw. It is absent on the history step.
    var badge=clean(provider);
    var text=(clean(title)+" "+(badge==="公式/FC"?"":badge)).toLowerCase();
    var host=hostOf(url);

    if(/kawaii\s*lab\.?/.test(text)&&/(?:\bfc\b|fanclub|ファンクラブ)/i.test(text))return"kawaii-lab-fc";
    if(/チケットぴあ|\bpia\b/.test(text)||host==="t.pia.jp")return"pia";
    if(/イープラス|eplus/.test(text)||host==="eplus.jp"||host.endsWith(".eplus.jp"))return"eplus";
    if(/ローチケ|lawson/.test(text)||host==="l-tike.com"||host.endsWith(".l-tike.com"))return"lawson";
    // The schedule uses a generic 公式／FC badge for league ticketing.
    if(host==="ticket.bleague.jp"&&!/FC|ファンクラブ|fanclub/i.test(clean(title)))return host;
    if(/年会費|月会費|official fanclub|ファンクラブ|\bfc\b/i.test(text))return"group-fc";
    if(host)return host;
    return text.replace(/[\s　・|｜/]/g,"")||"unknown";
  }

  function periodKey(value){
    var text=clean(value);
    var tokens=[];
    var re=/(?:(20\d{2})[\/-])?(\d{1,2})[\/-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?/g;
    var match;
    while((match=re.exec(text))){
      var token=String(Number(match[2])).padStart(2,"0")+"-"+String(Number(match[3])).padStart(2,"0");
      if(match[4])token+="T"+String(Number(match[4])).padStart(2,"0")+":"+match[5];
      tokens.push(token);
    }
    if(tokens.length)return tokens.join("|");
    return text.replace(/[\s　]/g,"").replace(/[〜～]/g,"~");
  }

  function semanticKey(title,provider,period,url){
    // A matching sale family/date is not enough: separate signup URLs can
    // represent different membership tiers or separate playguide lots.
    // Joint landing pages can serve several different artist FC lotteries.
    var club=clean(title).match(/^(FRUITS ZIPPER|CANDY TUNE|SWEET STEADY|CUTIE STREET|MORE STAR) FC先行$/i);
    // TGC has two distinct vendors on one general-sale notice.
    var vendor=clean(title).match(/^(ticket board|d ticket) 一般販売\(先着\)$/i);
    // Shizuoka lists parallel member and vendor sales on one page.
    // Match the named phase as well as its source and period.
    // Compare only verified notice/booking pairs. Keep the evidence
    // link after sales end and the live booking link while available.
    // The two Korean draws share the same notice and application period.
    if(url==="https://apple01.jpg3.kr/EVENT/CUTIESTREET-1stSingle-SIGN20270117.jpg"){
      if(clean(title)==="第1部 15:00 メンバー別1対1ビデオ通話(Apple Music対象CD購入抽選)")
        url="https://jp.applemusic.co.kr/Search/Product/result/keyword/CUTIE+STREET";
      else if(clean(title)==="第2部 16:15 対面サイン会(Apple Music対象CD購入抽選)")
        url="https://jp.applemusic.co.kr/Product/Detail/view/pid/126935/cid/564";
    }
    if(url==="https://prtimes.jp/main/html/rd/p/000001082.000007466.html"&&
       clean(title)==="一般発売(先着・ticket board)")
      url="https://ticket.tickebo.jp/sn/kawacolle-shizuoka2027_ip";
    var source=sourceKey(url);
    var channel=club||vendor;
    // The spring show's venue, CARD and LINE draws share one page,
    // opening, closing and results time, but have different eligibility.
    var spring=source==="tgc.girlswalker.com/27ss/ticket";
    var label=(spring||source==="tgc.girlswalker.com/shizuoka/2027/ticket")?clean(title):(channel?channel[1]:"");
    return saleFamily(title,provider,url)+"|"+periodKey(period)+"|"+source+(label?"|"+label.toLowerCase():"");
  }

  function stepInfo(step){
    var titleNode=step.querySelector(".step-title");
    var periodNode=step.querySelector(".period");
    var source=step.querySelector(".flow-source[href]");
    var title=titleNode?clean(titleNode.textContent):"";
    var period=periodNode?clean(periodNode.textContent):"";
    var url=source?safeUrl(source.href):"";
    return{key:semanticKey(title,"",period,url),title:title,period:period,url:url};
  }

  function currentTitle(option){
    var node=option.querySelector(".ticket-copy b");
    if(!node)return"";
    var clone=node.cloneNode(true);
    Array.prototype.slice.call(clone.querySelectorAll(".sale-state")).forEach(function(item){item.remove();});
    return clean(clone.textContent);
  }

  function currentInfo(option){
    var providerNode=option.querySelector(".provider");
    var periodNode=option.querySelector(".ticket-copy small");
    var link=option.querySelector(".ticket-link[href]");
    // A detail-only lineup notice is not a ticket application.
    if(link&&link.getAttribute("data-action-mode")==="detail")return null;
    var state=option.querySelector(".sale-state");
    var provider=providerNode?clean(providerNode.textContent):"";
    var title=currentTitle(option)||provider||"現在の受付";
    var period=periodNode?clean(periodNode.textContent):"";
    var url=link?safeUrl(link.href):"";
    var stateLabel=state?clean(state.textContent):"受付中";
    return{
      key:semanticKey(title,provider,period,url),
      title:title,
      provider:provider,
      period:period,
      url:url,
      sourceText:link&&clean(link.textContent)==="発売情報を確認 →"?"発売情報を確認 ↗":"申込ページを確認 ↗",
      stateLabel:stateLabel
    };
  }

  function makeStep(info){
    var step=document.createElement("div");
    step.className="step"+(/受付中/.test(info.stateLabel)?" current":"");

    var dot=document.createElement("span");
    dot.className="dot";
    step.appendChild(dot);

    var head=document.createElement("div");
    head.className="step-head";

    var title=document.createElement("span");
    title.className="step-title";
    title.textContent=info.title;
    head.appendChild(title);

    var state=document.createElement("span");
    state.className="state";
    state.textContent=info.stateLabel||"受付中";
    head.appendChild(state);
    step.appendChild(head);

    var period=document.createElement("div");
    period.className="period";
    period.textContent=info.period||"受付期間は申込ページで確認";
    step.appendChild(period);

    if(info.url){
      var source=document.createElement("a");
      source.className="flow-source";
      source.href=info.url;
      source.target="_blank";
      source.rel="noopener";
      source.textContent=info.sourceText;
      step.appendChild(source);
    }

    step.setAttribute("data-ticket-flow-current","1");
    return step;
  }

  function ensureTimeline(flow){
    var timeline=flow.querySelector(".timeline");
    if(timeline)return timeline;
    timeline=document.createElement("div");
    timeline.className="timeline";
    var unknown=flow.querySelector(".unknown");
    if(unknown&&unknown.parentNode)unknown.parentNode.insertBefore(timeline,unknown);
    else{
      var inner=flow.querySelector(".flow-inner")||flow;
      inner.appendChild(timeline);
    }
    return timeline;
  }

  function updateExistingStep(step,info){
    if(/受付中/.test(info.stateLabel))step.classList.add("current");
    var state=step.querySelector(".state");
    if(state&&info.stateLabel&&state.textContent!==info.stateLabel)state.textContent=info.stateLabel;
    if(info.url){
      var source=step.querySelector(".flow-source");
      if(!source){
        source=document.createElement("a");
        source.className="flow-source";
        step.appendChild(source);
      }
      source.href=info.url;
      source.target="_blank";
      source.rel="noopener";
      var caption=/^リセール/.test(info.stateLabel)?"公式リセール案内を確認 ↗":info.sourceText;
      if(source.textContent!==caption)source.textContent=caption;
    }
  }

  function fcLabel(title){
    var value=clean(title);
    return /(?:FC|ファンクラブ).*?先行/i.test(value)&&!/アップグレード|リセール/.test(value)?value:"";
  }

  function genericFc(title){
    return /^(?:FC(?:会員)?先行|ファンクラブ(?:会員)?先行)$/i.test(title);
  }

  function sourceKey(url){
    if(!safeUrl(url))return"";
    try{
      var parsed=new URL(url,location.href);
      parsed.hash="";
      var unused=[];
      parsed.searchParams.forEach(function(_v,k){
        if(/^utm_/i.test(k)||/^(fbclid|gclid|yclid)$/i.test(k))unused.push(k);
      });
      unused.forEach(function(k){parsed.searchParams.delete(k);});
      // Compare only: archive_ticket_history strips P1, but the active
      // eplus link carries this referral. Keep lot IDs and signup URLs intact.
      if(parsed.hostname==="eplus.jp"&&/^\/sf\/detail\/\d+-P\d+P\d+\/?$/.test(parsed.pathname)
        &&parsed.searchParams.getAll("P1").length===1&&parsed.searchParams.get("P1")==="0175"){
        parsed.searchParams.delete("P1");
      }
      parsed.searchParams.sort();
      return parsed.hostname.toLowerCase()+parsed.pathname.replace(/\/+$/,"")+
        (parsed.searchParams.toString()?"?"+parsed.searchParams.toString():"");
    }catch(_error){return clean(url);}
  }

  function dedupeTimeline(timeline){
    var seen={},fcSeen={};
    Array.prototype.slice.call(timeline.querySelectorAll(".step")).forEach(function(step){
      var info=stepInfo(step);
      var label=fcLabel(info.title),src=sourceKey(info.url);
      var fcKey=label&&src&&info.period?periodKey(info.period)+"|"+src:"";
      var previous=fcKey?fcSeen[fcKey]:null;
      var priorLabel=previous?fcLabel(stepInfo(previous).title):"";
      // One actual application, two presentation names: FC先行 and
      // GROUP FC先行. Different named FCs must remain separate even if
      // their period and shared event landing URL happen to be identical.
      if(previous&&(label===priorLabel||genericFc(label)||genericFc(priorLabel))){
        if(genericFc(priorLabel)&&!genericFc(label)){
          if(previous.classList.contains("current"))step.classList.add("current");
          delete seen[stepInfo(previous).key];
          previous.remove();
          fcSeen[fcKey]=step;
        }else{
          if(step.classList.contains("current"))previous.classList.add("current");
          step.remove();
          return;
        }
      }
      if(!info.key)return;
      if(seen[info.key]&&seen[info.key]!==step){
        var kept=seen[info.key];
        if(step.classList.contains("current"))kept.classList.add("current");
        step.remove();
      }else{
        seen[info.key]=step;
      }
      if(fcKey&&!previous)fcSeen[fcKey]=step;
    });
    // Return an index of the DOM that actually survived alias replacement.
    var surviving={};
    Array.prototype.slice.call(timeline.querySelectorAll(".step")).forEach(function(step){
      surviving[stepInfo(step).key]=step;
    });
    return surviving;
  }

  function sortTimeline(timeline){
    var steps=Array.prototype.slice.call(timeline.querySelectorAll(".step"));
    // Display labels omit the year. Keep it for ordering, but not for
    // matching a short history label against a full current sale label.
    function order(step){
      var text=step.getAttribute("data-sale-order")||(step.querySelector(".period")||{}).textContent||"";
      var match=text.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[T ](\d{1,2}):(\d{2}))?/);
      if(!match)return "";
      return match.slice(1).map(function(n){return (n||"0").padStart(2,"0");}).join("");
    }
    // An older cached renderer may not supply a year. Don't guess one.
    if(!steps.every(order))return;
    var sorted=steps.slice().sort(function(a,b){return order(a).localeCompare(order(b));});
    // This list is watched by a subtree observer. Re-appending an already
    // sorted list would queue another render forever.
    if(sorted.some(function(step,i){return step!==steps[i];})){
      sorted.forEach(function(step){timeline.appendChild(step);});
    }
  }

  // When the closing time has not been announced, the archive links to
  // the notice and the live card may link to a different sale page.
  // Require a unique verified offer connecting both URLs on this card.
  var openingOffers=[];
  try{
    var snapshot=document.getElementById("snapshot-data");
    (JSON.parse(snapshot&&snapshot.textContent||"{}").events||[]).forEach(function(e){
      (e.offers||[]).forEach(function(o){
        if(o.applyStart&&!o.applyEnd&&o.applicationWindowVerified===true)
          openingOffers.push({group:e.group,day:e.eventDate,offer:o});
      });
    });
  }catch(_error){openingOffers=[];}

  function startAliasKey(card,info,entries){
    if(!/終了日時未発表/.test(info.period))return"";
    var day=clean(card.getAttribute("data-performance-key")).split("|")[1];
    var group=clean(card.getAttribute("data-group"));
    var matched=entries.filter(function(item){
      var o=item.offer,src=o.applicationWindowSource;
      if(item.group!==group||item.day!==day||!safeUrl(src)||!o.applyStart||o.applyEnd||
         o.applicationWindowVerified!==true||clean(o.ticketType)!==clean(info.title)||
         ["closed","ended","sold_out"].indexOf(o.applicationStatus)!==-1||
         !Array.isArray(o.urls)||o.urls.indexOf(src)===-1||o.urls.indexOf(info.url)===-1)return false;
      var start=o.applyStart.replace(/-/g,"/").replace("T"," ");
      if(clean(info.period).replace(/\/0(?=\d)/g,"/").split(/[〜~]/)[0].trim()!==
         start.replace(/\/0(?=\d)/g,"/"))return false;
      if(o.provider==="pia"&&o.ticketType==="一般発売"){
        return src===o.url&&src.startsWith("https://red-hot.ne.jp/play/detail.php?pid=")&&
          info.url==="https://t.pia.jp/";
      }
      return o.provider==="official"&&o.url===info.url&&src!==info.url&&
        /^(一般2次発売|(?:ticket board|d ticket) 一般販売\(先着\))$/.test(clean(o.ticketType));
    });
    if(matched.length!==1)return"";
    var offer=matched[0].offer;
    return semanticKey(offer.ticketType,offer.provider==="pia"?"pia":"",info.period,offer.applicationWindowSource);
  }

  function syncCard(card){
    var flow=card.querySelector(".ticket-flow");
    if(!flow)return;
    var timeline=ensureTimeline(flow);
    var seen=dedupeTimeline(timeline);
    var currentCount=0;

    Array.prototype.slice.call(card.querySelectorAll(".ticket-options .ticket-option")).forEach(function(option){
      var info=currentInfo(option);
      if(!info||!info.url)return;
      currentCount+=1;
      var alias=startAliasKey(card,info,openingOffers);
      if(seen[info.key]){
        updateExistingStep(seen[info.key],info);
      }else if(alias&&seen[alias]){
        // Keep the official evidence in the timeline, not a generic Pia
        // homepage. The actual application button remains untouched.
        updateExistingStep(seen[alias],Object.assign({},info,{url:""}));
      }else{
        var step=makeStep(info);
        timeline.appendChild(step);
        seen[info.key]=step;
      }
    });

    dedupeTimeline(timeline);
    sortTimeline(timeline);

    if(currentCount){
      var note=flow.querySelector(".flow-note");
      if(note&&/一部の情報源|収集状態/.test(note.textContent||"")){
        note.textContent="過去の履歴には抜けがある可能性があります。現在この公演に表示中の受付は、上の申込情報と同期しています。";
      }
    }
  }

  function run(){
    Array.prototype.slice.call(cards.querySelectorAll(".card")).forEach(syncCard);
  }

  var queued=false;
  new MutationObserver(function(){
    if(queued)return;
    queued=true;
    setTimeout(function(){queued=false;run();},0);
  }).observe(cards,{childList:true,subtree:true});

  run();
})();
