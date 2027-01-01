(function(){
  "use strict";

  var cards=document.getElementById("cards");
  if(!cards)return;

  var healthUrl="./data/ticket-collection-health.json";
  var historyUrl="./data/ticket-history.json";
  var flowRowsByGroupDate={};
  var collectionHealth=null;
  var healthAvailable=false;
  var historyAvailable=false;
  var historyReadFailed=false;
  var mounted=false;
  var MAX_HEALTH_AGE_MS=3*60*60*1000;

  function esc(value){
    return String(value==null?"":value)
      .replace(/&/g,"&amp;")
      .replace(/</g,"&lt;")
      .replace(/>/g,"&gt;")
      .replace(/"/g,"&quot;");
  }

  function clean(value){return String(value==null?"":value).trim();}

  function titleKey(value,group){
    var text=clean(value).normalize("NFKC").toLowerCase();
    text=text.replace(/^[🎤🎁💿📱]\s*/,"");
    text=text.replace(/^(?:20\d{2}年)?\d{1,2}月\d{1,2}日(?:\([^)]*\)|（[^）]*）)?\s*/,"");
    ["fruits zipper","candy tune","sweet steady","cutie street","more star","kawaii lab.合同","kawaii lab."].forEach(function(name){
      if(text.indexOf(name)===0)text=text.slice(name.length).trim();
    });
    if(group){
      var lower=clean(group).toLowerCase();
      if(text.indexOf(lower)===0)text=text.slice(lower.length).trim();
    }
    text=text.split(/\s*@|開催決定|出演決定|アップグレード抽選受付|一般(?:発売|販売|先行)|fc\s*(?:会員)?先行|ファンクラブ|official fanclub|プレリザーブ|プレイガイド|先行受付|チケット受付|受付のお知らせ/i)[0];
    return text.replace(/[\s　!！・|｜\-–—_\[\]()（）『』「」:：./]/g,"");
  }

  function moment(value,endOfDay){
    var text=clean(value);
    if(!text)return null;
    var match=text.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/);
    if(!match)return null;
    var time=match[4]?(match[4]+":"+match[5]+":00"):(endOfDay?"23:59:59":"00:00:00");
    var date=new Date(match[1]+"-"+match[2]+"-"+match[3]+"T"+time+"+09:00");
    return isNaN(date.getTime())?null:date;
  }

  function fmt(value){
    var text=clean(value);
    var match=text.match(/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?/);
    if(!match)return "—";
    var out=Number(match[2])+"/"+Number(match[3]);
    if(match[4])out+=" "+match[4]+":"+match[5];
    return out;
  }

  function collectionState(){
    if(!healthAvailable||!collectionHealth)return "unknown";
    var checked=new Date(clean(collectionHealth.checkedAt));
    var age=isNaN(checked.getTime())?Infinity:Date.now()-checked.getTime();
    var fresh=age>=0&&age<=MAX_HEALTH_AGE_MS;
    if(collectionHealth.safeForTicketFlowPublication===true&&collectionHealth.status==="healthy"&&fresh)return "healthy";
    if(!fresh)return "stale";
    return "degraded";
  }

  function safeSourceUrl(value){
    var url=clean(value);
    return /^https?:\/\//i.test(url)?url:"";
  }

  function buildIndex(history){
    var map={};
    (history.entries||[]).forEach(function(row){
      if(!row||row.publishable!==true||row.flowEligible!==true)return;
      if(clean(row.windowCompleteness)==="missing")return;
      if(!safeSourceUrl(row.sourceUrl))return;
      var group=clean(row.group),day=clean(row.eventDate).slice(0,10);
      if(!group||!day)return;
      var key=group+"|"+day;
      if(!map[key])map[key]=[];
      map[key].push(row);
    });
    Object.keys(map).forEach(function(key){
      map[key].sort(function(a,b){
        var aa=clean(a.applyStart)||clean(a.applyEnd)||"9999";
        var bb=clean(b.applyStart)||clean(b.applyEnd)||"9999";
        return aa.localeCompare(bb)||clean(a.ticketType).localeCompare(clean(b.ticketType));
      });
    });
    return map;
  }

  // Curated verified receptions are a fallback when the large history cannot load.
  function curatedHistoryRows(payload){
    var rows=[];
    (payload.series||[]).forEach(function(series){
      if(!series||!series.group||!series.eventTitle)return;
      (series.phases||[]).forEach(function(phase){
        if(!phase||!phase.ticketType||!phase.applyEnd||!safeSourceUrl(phase.sourceUrl))return;
        (series.events||[]).forEach(function(event){
          if(!event||!event.date)return;
          if(Array.isArray(phase.dates)&&phase.dates.indexOf(event.date)===-1)return;
          rows.push({
            group:series.group,eventTitle:series.eventTitle,eventDate:event.date,
            ticketType:phase.ticketType,ticketProvider:phase.ticketProvider||"official",
            applyStart:phase.applyStart||null,applyEnd:phase.applyEnd,
            resultDate:phase.resultDate||null,paymentEnd:phase.paymentEnd||null,
            sourceUrl:phase.sourceUrl,sourceLabel:phase.sourceLabel||"公式受付情報",
            windowCompleteness:phase.applyStart?"full":"end-only",
            publishable:true,flowEligible:true
          });
        });
      });
    });
    return rows;
  }

  function cardIdentity(card){
    var key=clean(card.getAttribute("data-performance-key"));
    var pieces=key.split("|");
    var group=clean(card.getAttribute("data-group"))||clean(pieces[0]);
    var day=pieces.length>=2?clean(pieces[1]).slice(0,10):"";
    var heading=card.querySelector("h3");
    var title=heading?clean(heading.textContent).replace(/^[🎤🎁💿📱]\s*/,""):"";
    return{group:group,day:day,title:title,titleKey:titleKey(title,group)};
  }

  // A generic general sale from a group's official announcement may also
  // appear as a direct playguide listing. Keep the actionable direct URL,
  // but do not combine distinct guides, allocations or incomplete windows.
  function plainGeneralSaleRow(row){
    var title=clean(row.ticketType).normalize("NFKC")
      .replace(/^(?:チケットぴあ|ぴあ|ローチケ|イープラス|eplus)\s*[｜|:：\s]*/i,"");
    return /^一般(?:発売|販売)$/.test(title);
  }

  function guideOfUrl(value){
    var url=safeSourceUrl(value);
    if(!url)return "";
    try{
      var host=new URL(url).hostname.toLowerCase();
      if(host==="t.pia.jp")return "pia";
      if(host==="eplus.jp"||host.endsWith(".eplus.jp"))return "eplus";
      if(host==="l-tike.com"||host.endsWith(".l-tike.com"))return "lawson";
    }catch(_error){}
    return "";
  }

  function officialAnnouncementUrl(value){
    var url=safeSourceUrl(value);
    if(!url)return false;
    try{
      var host=new URL(url).hostname.toLowerCase();
      return host==="asobisystem.com"||host.endsWith(".asobisystem.com");
    }catch(_error){return false;}
  }

  function guideOfHistoryRow(row){
    var provider=clean(row.ticketProvider).toLowerCase();
    if(provider==="pia"||provider==="eplus"||provider==="lawson")return provider;
    var label=clean(row.ticketType);
    if(/チケットぴあ|ぴあ/.test(label))return "pia";
    if(/イープラス|eplus/i.test(label))return "eplus";
    if(/ローチケ/.test(label))return "lawson";
    return guideOfUrl(row.sourceUrl);
  }

  function sameCompleteWindow(a,b){
    var start=clean(a.applyStart),end=clean(a.applyEnd);
    return !!(start&&end&&start===clean(b.applyStart)&&end===clean(b.applyEnd));
  }

  function mergeGeneralSaleAnnouncementAliases(rows){
    var direct=rows.filter(function(row){
      return plainGeneralSaleRow(row)&&!!guideOfUrl(row.sourceUrl);
    });
    var removed=new Set();
    rows.forEach(function(announcement){
      if(!plainGeneralSaleRow(announcement)||!officialAnnouncementUrl(announcement.sourceUrl))return;
      var statedGuide=guideOfHistoryRow(announcement);
      var matches=direct.filter(function(candidate){
        var directGuide=guideOfUrl(candidate.sourceUrl);
        return candidate!==announcement&&sameCompleteWindow(announcement,candidate)&&
          (!statedGuide||statedGuide===directGuide);
      });
      // Do not guess if multiple direct sales might be distinct.
      if(matches.length===1)removed.add(announcement);
    });
    return rows.filter(function(row){return !removed.has(row);}).map(function(row){
      var directGuide=plainGeneralSaleRow(row)?guideOfUrl(row.sourceUrl):"";
      return directGuide?Object.assign({},row,{ticketProvider:directGuide}):row;
    });
  }

  // The history archive keeps the public NEWS URL; the current button uses
  // the members' application URL. Reconcile only explicitly verified pairs
  // before ticket-flow-sync compares the timeline with the visible buttons.
  var annualOffers=[],linkedOffers=[];
  try{
    var snapshot=document.getElementById("snapshot-data");
    var events=JSON.parse(snapshot&&snapshot.textContent||"{}").events||[];
    events.forEach(function(event){
      (event.offers||[]).forEach(function(offer){
        if(offer.applyStart&&offer.applyEnd&&safeSourceUrl(offer.url)){
          linkedOffers.push({group:event.group,day:event.eventDate,offer:offer});
        }
        if(offer.provider!=="official"||offer.applicationWindowVerified!==true||
           offer.deadlineVerified!==true||!offer.applyStart||!offer.applyEnd||
           offer.applicationWindowSource!==offer.deadlineSource||
           offer.ticketType!=="年会費コース会員先行（同行者も年会費コース）")return;
        var source=/^(https:\/\/(?:fruitszipper|candytune|sweetsteady|cutiestreet|morestar)\.asobisystem\.com)\/news\/detail\/\d+$/.exec(offer.applicationWindowSource||"");
        if(!source||!clean(offer.url).startsWith(source[1]+"/feature/"))return;
        annualOffers.push({group:event.group,day:event.eventDate,offer:offer});
      });
    });
  }catch(_error){annualOffers=[];linkedOffers=[];}

  function verifiedAnnualRow(row,card){
    if(!annualOffers.length||!/^(?:FC先行|年会費コース会員先行)$/.test(row.ticketType))return row;
    var matches=annualOffers.filter(function(item){
      var o=item.offer;
      return row.group===item.group&&row.eventDate===item.day&&row.sourceUrl===o.applicationWindowSource&&
        row.applyStart===o.applyStart&&row.applyEnd===o.applyEnd;
    });
    if(matches.length!==1)return row;
    var offer=matches[0].offer;
    var visible=Array.prototype.some.call(card.querySelectorAll(".ticket-options .ticket-link[href]"),
      function(link){return link.href===offer.url;});
    if(!visible)return row;
    return Object.assign({},row,{ticketType:offer.ticketType,sourceUrl:offer.url,sourceLabel:"申込ページ"});
  }

  // An archived reference is not another sale when the dated offer itself
  // connects it to the active lot. Never merge by period or provider alone.
  function linkedSource(row,o){
    var src=clean(row.sourceUrl),linked=Array.isArray(o.urls)&&o.urls.indexOf(src)!==-1;
    if(o.provider==="official"&&row.ticketProvider==="Melon Ticket"&&o.ticketType==="一般発売（先着）"&&
       linked&&o.applicationWindowVerified===true&&o.deadlineVerified===true&&src===o.applicationWindowSource&&
       src==="https://cutiestreet.asobisystem.com/news/detail/86456"&&o.url===o.deadlineSource&&
       o.url==="https://ticket.melon.com/performance/index.htm?prodId=213705")return true;
    if(o.provider==="official"&&o.ticketType==="FC先行"&&linked&&src===o.applicationWindowSource){
      // Both USJ announcements link directly to their respective FC forms.
      return (src==="https://cutiestreet.asobisystem.com/news/detail/98077"&&
              o.url==="https://cutiestreet.asobisystem.com/feature/71f1414b746ab6cdfcbc948993ad78cd?_normalbrowse_=1")||
             (src==="https://candytune.asobisystem.com/news/detail/98076"&&
              o.url==="https://candytune.asobisystem.com/feature/e986a23a46f91c62bb3141596256945f?_normalbrowse_=1");
    }
    if(row.ticketProvider!==o.provider||!o.applicationWindowVerified||!o.deadlineVerified)return false;
    if(src===o.url)return true;
    if(o.provider==="pia"&&linked&&o.url.startsWith("https://t.pia.jp/pia/ticketInformation.do?")){
      return /^https:\/\/(?:t\.pia\.jp\/pia\/event\/event\.do|(?:www\.)?red-hot\.ne\.jp\/play\/detail\.php)\?/.test(src);
    }
    if(o.provider==="lawson"&&src.startsWith("https://l-tike.com/order/?")&&o.url.startsWith("https://l-tike.com/order/?")){
      var a=new URL(src),b=new URL(o.url);
      // HBC's single general sale uses the short L-code on the public card.
      if(o.url==="https://l-tike.com/order/?gLcode=11338"&&row.eventDate==="2027-02-11"){
        return a.searchParams.get("gLcode")==="11338"&&a.searchParams.get("gPfKey")==="20261026000002321383"&&
          a.searchParams.get("gScheduleNo")==="1"&&o.ticketType==="一般発売";
      }
      // Whitespace in the display name is not a different allocation.
      [a,b].forEach(function(u){
        if(u.searchParams.has("gPfName"))u.searchParams.set("gPfName",u.searchParams.get("gPfName").normalize("NFKC").replace(/\s+/g," "));
        u.searchParams.sort();
      });
      return a.href===b.href;
    }
    return o.provider==="eplus"&&o.url===src+"?P1=0175"&&src.startsWith("https://eplus.jp/sf/detail/");
  }

  function linkedHistoryRow(row,card){
    var matches=linkedOffers.filter(function(item){
      var o=item.offer;
      if(item.group!==row.group||item.day!==row.eventDate)return false;
      // HOT STUFF may first publish just the sale start. Only its own
      // source-backed, complete Pia window can supersede that teaser.
      var teaser=!row.applyEnd&&row.applyStart===o.applyStart&&row.ticketType==="一般発売"&&
        o.provider==="pia"&&o.applicationWindowSource===row.sourceUrl&&
        row.sourceUrl.startsWith("https://red-hot.ne.jp/play/detail.php?pid=");
      if(!sameCompleteWindow(o,row)&&!teaser)return false;
      // Eplus also archives the 1/19 charity concert's first allocation
      // under the generic sale name; the third round has a different window.
      var general=row.ticketType==="一般発売"&&o.ticketType==="先着 ★<1/19公演>一般発売"&&
        o.url==="https://eplus.jp/sf/detail/4639060001-P0030001P021001?P1=0175";
      return (o.ticketType===row.ticketType||general)&&linkedSource(row,o);
    });
    if(matches.length!==1)return row;
    var o=matches[0].offer;
    if(["sold_out","ended","closed"].indexOf(o.applicationStatus)!==-1){
      return row.applyEnd?Object.assign({},row,{ticketType:o.ticketType,applicationStatus:o.applicationStatus}):row;
    }
    if(row.sourceUrl===o.url)return row;
    var destination;
    try{destination=new URL(o.url).href;}catch(_error){return row;}
    if(!card.querySelectorAll)return row;
    var links=Array.prototype.filter.call(card.querySelectorAll(".ticket-options .ticket-link[href]"),
      function(link){return link.href===destination||
        (o.provider==="lawson"&&linkedSource(Object.assign({},row,{sourceUrl:link.href}),o));});
    if(links.length!==1)return row;
    return Object.assign({},row,{ticketProvider:o.provider,applyEnd:o.applyEnd,sourceUrl:links[0].href,sourceLabel:"申込ページ"});
  }

  // A closed sale no longer has a button linking its NEWS, SCHEDULE and
  // tour-page references. Use only confirmed source/label/window combinations
  // on the matching performance. The original observations stay in history.
  function verifiedPastPhase(row){
    var fz="https://fruitszipper.asobisystem.com/",ss="https://sweetsteady.asobisystem.com/";
    var kl="https://kawaiilab.asobisystem.com/news/detail/";
    var fzNews=fz+"news/detail/",ssNews=ss+"news/detail/";
    var day=row.eventDate,windowKey=row.applyStart+"|"+row.applyEnd;
    function phase(sources,labels){
      if(sources.indexOf(row.sourceUrl)===-1||labels.indexOf(row.ticketType)===-1)return row;
      return Object.assign({},row,{sourceUrl:sources[0],ticketType:labels[0],ticketProvider:"official",
        sourceLabel:sources[0].startsWith(kl)?"KAWAII LAB.公式":"グループ公式サイト"});
    }
    if(row.group==="CANDY TUNE"&&(day==="2027-06-26"||day==="2027-06-27")&&
       windowKey==="2026-12-09T20:00|2026-12-21T23:59"&&row.ticketProvider==="official")
      return phase(["https://candytune.asobisystem.com/news/detail/98744"],
        ["年会費コース会員先行（同行者も年会費コース）","年会費コース会員先行","CANDY TUNE FC先行","FC先行"]);
    // NEWS 93365 links to a single Pia official presale, not two vendors.
    if(row.group==="KAWAII LAB.合同"&&day==="2027-01-19"&&
       windowKey==="2026-10-19T20:00|2026-11-01T23:59"&&["pia","official"].includes(row.ticketProvider))
      return phase([fzNews+"93365"],["オフィシャル先行（チケットぴあ）","チケット受付"]);
    // Keep the structured evidence in history, but link to its public ticket section.
    if(row.group==="KAWAII LAB.合同"&&day==="2027-03-07"&&
       row.sourceUrl==="https://idolrunwaycollection.jp/assets/data/tickets.json")
      return Object.assign({},row,{sourceUrl:"https://idolrunwaycollection.jp/#tickets"});
    if(row.group==="FRUITS ZIPPER"&&(day==="2027-01-16"||day==="2027-01-17")){
      if(windowKey==="2026-12-19T12:00|2026-12-20T23:59")
        return phase([fzNews+"99774"],["年会費コース会員先行","FC先行"]);
      if(windowKey==="2026-12-21T12:00|2026-12-23T23:59")
        return phase([fzNews+"99831",fz+"live_information/detail/48900",fz+"live_information/detail/48901"],
          ["FC有料会員先行（年会費・月会費）","FRUITS ZIPPER FC先行","FC先行","チケット受付"]);
    }
    if(row.group==="KAWAII LAB.合同"&&day==="2027-01-10"){
      var joint=kl+"95751";
      if(windowKey==="2026-11-17T18:00|2026-11-22T23:59")
        return phase([joint],["KAWAII LAB. OFFICIAL FANCLUB先行","KAWAII LAB. FC先行","FC先行"]);
      if(windowKey==="2026-11-26T10:00|2026-11-29T23:59"){
        // The group-specific notices are distinct lotteries even though
        // their archived references all link to the joint announcement.
        var clubs=[
          ["FRUITS ZIPPER",fzNews+"96316"],["CANDY TUNE","https://candytune.asobisystem.com/news/detail/96329"],
          ["SWEET STEADY",ssNews+"96502"],["CUTIE STREET","https://cutiestreet.asobisystem.com/news/detail/96506"],
          ["MORE STAR","https://morestar.asobisystem.com/news/detail/96508"]
        ];
        for(var pair of clubs){
          var name=pair[0]+" FC先行";
          if(row.ticketType===name||row.sourceUrl===pair[1])return phase([pair[1],joint],[name,"FC先行"]);
        }
      }
      if(windowKey==="2026-12-05T18:00|2026-12-11T23:59")
        return phase([kl+"98314",joint],["アップグレード抽選（KAWAII LAB. OFFICIAL FANCLUB先行購入者限定）","アップグレード抽選"]);
      if(windowKey==="2026-12-18T18:00|2026-12-20T23:59")
        return phase([kl+"99565"],["アップグレード抽選 第2弾（KAWAII LAB. FC先行購入者・未取得者限定）","アップグレード抽選"]);
    }
    if(row.group==="FRUITS ZIPPER"&&day==="2026-11-15"){
      var autumn=fz+"feature/2026tour_autumn";
      if(windowKey==="2026-06-09T18:00|2026-06-15T23:59")
        return phase([kl+"81419",autumn],["KAWAII LAB. OFFICIAL FANCLUB会員先行","KAWAII LAB. FC先行","チケット受付"]);
      if(windowKey==="2026-07-31T18:00|2026-08-03T23:59")
        return phase([fzNews+"85854",autumn],["アップグレード抽選","アップグレード抽選受付"]);
      if(windowKey==="2026-11-13T10:00|2026-11-14T23:59")
        return phase([fzNews+"88139",kl+"88140"],["公式リセール","リセール"]);
    }
    if(row.group==="SWEET STEADY"&&day==="2026-12-18"){
      var winter=ss+"feature/sweetsteady_japanhalltour2026";
      if(windowKey==="2026-08-23T20:00|2026-09-13T23:59")
        return phase([ssNews+"87795",winter],["SWEET STEADY FC先行","SWEET STEADY OFFICIAL FANCLUB有料会員先行","FC先行"]);
      if(windowKey==="2026-09-19T20:00|2026-09-28T23:59")
        return phase([ssNews+"89498",winter],["SWEET STEADY FC2次先行","SWEET STEADY FC先行","FC2次先行"]);
      if(windowKey==="2026-10-07T12:00|2026-10-12T23:59")
        return phase([kl+"92173",winter],["KAWAII LAB. FC先行","FC先行"]);
      if(windowKey==="2026-12-16T10:00|2026-12-17T23:59")
        return phase([ssNews+"92636",kl+"93156"],["公式リセール","リセール"]);
    }
    return row;
  }

  function safeRowsForCard(card){
    var id=cardIdentity(card);
    if(!id.group||!id.day||!id.titleKey)return[];
    var rows=(flowRowsByGroupDate[id.group+"|"+id.day]||[]).filter(function(row){
      var rowKey=titleKey(row.eventTitle,id.group);
      if(!rowKey)return false;
      return rowKey===id.titleKey||(Math.min(rowKey.length,id.titleKey.length)>=8&&(rowKey.indexOf(id.titleKey)>=0||id.titleKey.indexOf(rowKey)>=0));
    });
    // A summary and a complete allocation are one phase only for these
    // verified source pairs. Keep other lots (notably 2637488/002) intact.
    var pia="https://t.pia.jp/pia/ticketInformation.do?eventCd=";
    var hot="https://red-hot.ne.jp/play/detail.php?pid=";
    var korea="https://cutiestreet.asobisystem.com/news/detail/86456";
    var pair={
      "MORE STAR|2026-12-14":["2026-12-07T18:00","2026-12-13T23:59",
        "https://t.pia.jp/pia/event/event.do?eventCd=2643345",pia+"2643345&rlsCd=001"],
      "CANDY TUNE|2026-12-16":["2026-11-15T10:00","2026-12-10T23:59",hot+"py28763",pia+"2637488&rlsCd=001"],
      "SWEET STEADY|2026-12-18":["2026-11-21T10:00","2026-12-13T23:59",hot+"py28632",pia+"2640590&rlsCd=002"],
      "CUTIE STREET|2027-01-23":["2026-08-24T20:00","2027-01-22T11:00",korea,korea]
    }[id.group+"|"+id.day];
    if(pair&&rows.some(function(r){
      return r.sourceUrl===pair[3]&&r.applyStart===pair[0]&&r.applyEnd===pair[1]&&
        (pair[3]===korea?r.ticketProvider==="Melon Ticket"&&r.ticketType==="一般発売（先着）":
          r.ticketProvider==="pia"&&r.ticketType==="一般発売");
    })){
      rows=rows.filter(function(r){
        var teaser=pair[2]===korea?["official","group-official"].includes(r.ticketProvider):r.ticketProvider==="pia";
        return !(teaser&&r.sourceUrl===pair[2]&&r.ticketType==="一般発売"&&r.applyStart===pair[0]&&
          (!r.applyEnd||(pair[2]===hot+"py28632"&&r.applyEnd===pair[1])));
      });
    }
    // The 2/4 Forum SCHEDULE teaser announced the 12/10 start only.
    // Once NEWS 98611 supplies the full annual window, do not present the
    // teaser as an additional sale with unknown status. Retain later rounds.
    if(id.group==="FRUITS ZIPPER"&&id.day==="2027-02-04"){
      var annualNews="https://fruitszipper.asobisystem.com/news/detail/98611";
      var teaser="https://fruitszipper.asobisystem.com/live_information/detail/48487";
      var first="2026-12-10T18:00",last="2026-12-14T23:59";
      if(rows.some(function(r){
        return r.sourceUrl===annualNews&&r.applyStart===first&&r.applyEnd===last&&
          r.ticketType==="FRUITS ZIPPER 年会費コース会員先行（同行者も年会費コース）";
      })){
        rows=rows.filter(function(r){
          return !(r.applyStart===first&&(
            (r.sourceUrl===teaser&&!r.applyEnd&&r.ticketType==="FRUITS ZIPPER FC会員限定 最速先行")||
            (r.sourceUrl===annualNews&&r.applyEnd===last&&r.ticketType==="FC先行")));
        });
      }
    }
    var seen={};
    var unique=rows.map(function(row){return linkedHistoryRow(verifiedPastPhase(row),card);}).filter(function(row){
      // Separate direct playguide allocations can share a type and window.
      var directUrl=plainGeneralSaleRow(row)&&guideOfUrl(row.sourceUrl)?clean(row.sourceUrl):"";
      var signature=[row.ticketProvider,row.ticketType,row.applyStart,row.applyEnd,directUrl].map(clean).join("|");
      if(seen[signature])return false;
      seen[signature]=true;
      return true;
    });
    var verified=new Set();
    return mergeGeneralSaleAnnouncementAliases(unique).map(function(row){
      var refined=verifiedAnnualRow(row,card);
      if(refined===row)return row;
      var key=[refined.sourceUrl,refined.applyStart,refined.applyEnd].join("|");
      if(verified.has(key))return null;
      verified.add(key);
      return refined;
    }).filter(Boolean);
  }

  function providerLabel(row){
    var provider=clean(row.ticketProvider).toLowerCase();
    var names={pia:"チケットぴあ",eplus:"イープラス",lawson:"ローチケ"};
    var ticket=clean(row.ticketType)||"チケット受付";
    return names[provider]?names[provider]+"｜"+ticket:ticket;
  }

  function stateFor(row){
    if(row&&row.applicationStatus==="presale_held"&&!row.applyEnd){
      return{label:"先行実施済み",current:false,ended:true};
    }
    if(clean(row&&row.applicationStatus).toLowerCase()==="sold_out"){
      return{label:"予定枚数終了",current:false,ended:true};
    }
    if(/^(?:ended|closed)$/i.test(clean(row&&row.applicationStatus))){
      return{label:"受付終了",current:false,ended:true};
    }
    var now=new Date();
    var start=moment(row.applyStart,false);
    var end=moment(row.applyEnd,true);
    if(end&&end<now)return{label:"受付終了",current:false,ended:true};
    if(start&&start>now)return{label:"受付予定",current:false,ended:false};
    if(start&&end&&start<=now&&end>=now)return{label:"受付中",current:true,ended:false};
    if(!start&&end&&end>=now)return{label:"受付中・予定",current:true,ended:false};
    // A door sale cannot continue beyond its own show day, even when
    // the card stays visible for a PPV. Do not invent a closing time.
    if(!end&&start&&row.ticketType==="当日券"&&clean(row.applyStart).slice(0,10)===row.eventDate){
      var last=moment(row.eventDate,true);
      if(last&&now>last)return{label:"受付終了",current:false,ended:true};
    }
    return{label:"受付状況未確認",current:false,ended:false};
  }

  function periodFor(row,state){
    var hasStart=!!clean(row.applyStart),hasEnd=!!clean(row.applyEnd);
    if(state&&state.ended&&!hasStart&&hasEnd)return fmt(row.applyEnd)+" 受付終了";
    if(hasStart&&hasEnd)return fmt(row.applyStart)+" 〜 "+fmt(row.applyEnd);
    if(!hasStart&&hasEnd)return "開始日時未取得 ／ "+fmt(row.applyEnd)+"まで";
    if(hasStart&&!hasEnd)return fmt(row.applyStart)+"開始 ／ 終了日時未取得";
    return "受付期間未取得";
  }

  function coverageHtml(rows){
    if(!historyAvailable){
      return '<div class="flow-note caution">現在、販売履歴データを読み込めません。確認できない情報を推測して表示することはありません。</div>';
    }
    if(!rows.length){
      return '<div class="flow-note caution">現在の履歴データに確認済みの販売履歴はありません。販売がなかったことを意味するものではありません。</div>';
    }
    return "";
  }

  function flowHtml(rows){
    var steps=rows.map(function(row){
      var state=stateFor(row);
      var url=safeSourceUrl(row.sourceUrl);
      var source=url?'<a class="flow-source" href="'+esc(url)+'" target="_blank" rel="noopener">'+esc(row.sourceLabel||"情報源")+'を確認 ↗</a>':"";
      var order=clean(row.applyStart)||clean(row.applyEnd);
      return '<div class="step'+(state.current?' current':'')+'" data-sale-order="'+esc(order)+'"><span class="dot"></span><div class="step-head"><span class="step-title">'+esc(providerLabel(row))+'</span><span class="state">'+esc(state.label)+'</span></div><div class="period">'+esc(periodFor(row,state))+'</div>'+source+'</div>';
    }).join("");
    var timeline=steps?'<div class="timeline">'+steps+'</div>':"";
    return '<details class="ticket-flow"><summary>🎫 チケット販売の流れを見る</summary><div class="flow-inner">'+coverageHtml(rows)+timeline+'</div></details>';
  }

  function isNormalLiveCard(card){
    return !card.classList.contains("release-card")&&!card.classList.contains("benefit-card")&&!card.classList.contains("online-card");
  }

  function decorateCard(card){
    if(!isNormalLiveCard(card)||card.querySelector(".ticket-flow"))return;
    var anchor=card.querySelector(".ticket-options")||card.querySelector(".no-ticket");
    if(!anchor)return;
    anchor.insertAdjacentHTML("afterend",flowHtml(safeRowsForCard(card)));
  }

  function decorateAll(){
    [].slice.call(cards.querySelectorAll(".card[data-performance-key]")).forEach(decorateCard);
  }

  function observe(){
    if(mounted)return;
    mounted=true;
    var queued=false;
    new MutationObserver(function(){
      if(queued)return;
      queued=true;
      window.setTimeout(function(){queued=false;decorateAll();},0);
    }).observe(cards,{childList:true});
  }

  function noStoreJson(url){
    var sep=url.indexOf("?")>=0?"&":"?";
    return fetch(url+sep+"ts="+Date.now(),{cache:"no-store"}).then(function(response){
      if(!response.ok)throw new Error("HTTP "+response.status);
      return response.json();
    });
  }

  var permanentRows=[];
  var curatedRows=[];
  var historyRequest=noStoreJson(historyUrl).then(function(history){
    if(!history||!Array.isArray(history.entries))throw new Error("Invalid history");
    permanentRows=history.entries;
  }).catch(function(){
    historyReadFailed=true;
  });

  var curatedRequest=noStoreJson("./data/ticket-history-backfill-oneoffs.json").then(function(payload){
    curatedRows=curatedHistoryRows(payload);
  }).catch(function(){
    curatedRows=[];
  });

  var healthRequest=noStoreJson(healthUrl).then(function(health){
    healthAvailable=true;
    collectionHealth=health;
  }).catch(function(){
    healthAvailable=false;
    collectionHealth=null;
  });

  Promise.all([historyRequest,curatedRequest,healthRequest]).then(function(){
    historyAvailable=!historyReadFailed||curatedRows.length>0;
    flowRowsByGroupDate=buildIndex({entries:permanentRows.concat(curatedRows)});
    observe();
    decorateAll();
  });
})();