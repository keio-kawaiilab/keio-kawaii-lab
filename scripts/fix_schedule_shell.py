#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import build_schedule_snapshot
import guard_performance_runtime
from apply_known_schedule_corrections import (
    _attach_arai_online_benefit_viewing,
    _attach_dec17_fruits_online_benefit_viewing, _attach_dec18_fruits_online_benefit_viewing,
    _attach_dec15_online_benefit_viewing,
)
from normalize_special_event_entities import normalize_payload, validate
from strip_schedule_explanations_core import (
    ARCHIVE_OCCURRENCE_RENDERER,
    CURRENT_OCCURRENCE_RENDERER,
    ensure_past_performances_hidden,
)
from special_event_occurrence_details import (
    apply_known_occurrence_corrections,
    expand_occurrence_views,
)

PAGE = Path("schedule.html")
DATA = Path("data/live-events.json")

# Public schedule identity is the physical performance itself. Source article,
# ticket type, FC/upgrade status and eventKind must never split one performance
# into multiple public rows. A verified start time remains part of the identity
# so genuine matinee/evening performances on the same day stay separate.
PERFORMANCE_KEY_JS = (
    "function performanceVenueKey(e,o){var v=String((o&&o.venue)||e.venue||'').toLowerCase();"
    "v=v.replace(/^(?:北海道|東京都|京都府|大阪府|.{2,3}県)\\s*/,'').replace(/\\s+/g,'').replace(/[!！・|｜\\-–—_\\[\\]()（）『』「」]/g,'');return v}"
    "function performanceKey(e,o){var day=String((o&&o.date)||e.eventDate||'').slice(0,10),"
    "time=String((o&&o.startTime)||e.startTime||'').replace(/\\s+/g,''),venue=performanceVenueKey(e,o),titleKey=performanceTitleKey(e),group=String(e.group||'').trim();"
    "if(fifthTour(e))return ['KAWAII-LAB-5TH-TOUR',day].join('|');"
    "if(e.eventCategory==='release-event'||e.eventCategory==='large-benefit')return [group,day,'special'].join('|');"
    "if(scopeOf(e)==='external')return ['EXTERNAL',day,time?'time':'fallback',time||'',venue,titleKey].join('|');"
    "if(day&&time)return [group,day,'time',time].join('|');"
    "return [group,day,'fallback',venue,titleKey].join('|')}"
)

CANONICAL_OFFER_JS = (
    "function expandSpecialOccurrences(raw){var out=[];(raw||[]).forEach(function(e){"
    "if(!e||e.displayByOccurrence!==true||!e.occurrenceDetails||!Array.isArray(e.schedule)){out.push(e);return}"
    "e.schedule.forEach(function(o,i){if(!o||!o.date)return;var day=String(o.date).slice(0,10),d=e.occurrenceDetails[day]||{},x=Object.assign({},e,o,d),us=[];"
    "x.id=String(e.id||'special-event')+'--'+day+(i?'-'+i:'');x.seriesId=e.id||null;x.eventDate=day;x.eventDates=[day];x.eventEndDate=day;x.eventCount=1;x.schedule=[Object.assign({},o)];"
    "if(o.venue)x.venue=o.venue;if(d.sourceUrl){x.url=d.sourceUrl;[d.sourceUrl].concat(e.urls||[]).forEach(function(u){if(u&&us.indexOf(u)<0)us.push(u)});x.urls=us}"
    "delete x.sourceUrl;delete x.occurrenceDetails;delete x.displayByOccurrence;out.push(x)})});return out}"
    "function expandCanonicalOffers(raw){raw=expandSpecialOccurrences(raw);var out=[];(raw||[]).forEach(function(e){"
    "if(!e||!Array.isArray(e.offers)||(e.entityType!=='special-event'&&e.entityType!=='performance'&&e.applicationDisplayMode!=='offers')){out.push(e);return}"
    "var base=Object.assign({},e);delete base.offers;out.push(base);"
    "e.offers.forEach(function(o,i){if(!o||typeof o!=='object')return;var x=Object.assign({},base,o),us=[];"
    # Preserve the minute identity in stored data; hand the clock an
    # explicit final second only for an exact, verified matching deadline.
    "if(o.deadlineVerified===true&&String(o.applyEnd).length===16&&"
    "o.applyEndExact===o.applyEnd+':59')x.applyEnd=o.applyEndExact;"
    "x.id=o.sourceRowId||String(base.id||'special')+'-offer-'+i;"
    "x.ticketProvider=o.provider||o.ticketProvider||x.ticketProvider||'official';"
    "if(x.ticketProvider!=='official')x.primarySource=x.ticketProvider;"
    "[o.url].concat(o.urls||[]).concat(base.urls||[]).forEach(function(u){if(u&&us.indexOf(u)<0)us.push(u)});"
    "x.urls=us;if(o.url)x.url=o.url;delete x.sourceRowId;delete x.provider;out.push(x)})});return out}"
)

PREPARE_OLD = "function prepare(raw){var fixed=raw.map(function(e){return repair(e,raw)});fixed=mergePiaDuplicates(fixed);return fixed.filter(function(e){if(playguide(e)&&(family(e)==='fc'||family(e)==='upgrade'))return false;return currentEnough(e)})}"
PREPARE_NEW = "function prepare(raw){raw=expandCanonicalOffers(raw);var fixed=raw.map(function(e){return repair(e,raw)});fixed=mergePiaDuplicates(fixed);return fixed.filter(function(e){if(playguide(e)&&(family(e)==='fc'||family(e)==='upgrade'))return false;return currentEnough(e)})}"
STATUS_LEGACY = "document.getElementById('status').textContent='最終データ更新: '+(data.updatedAt||'不明');render()"
STATUS_DOUBLE = "document.getElementById('status').textContent='最終確認: '+(data.checkedAt||'不明')+' ／ 最終データ更新: '+(data.updatedAt||'不明');render()"
STATUS_NEW = "document.getElementById('status').textContent='最終更新: '+(data.checkedAt||data.updatedAt||'不明');render()"

# Ticket timestamps without an explicit offset are published in Japan time.
# Parsing them with the browser's local timezone makes an already-open sale
# appear "scheduled" for users west of Japan (and can close it early east of
# Japan). Keep calendar-only dates local, but interpret ticket moments as JST.
MOMENT_LOCAL_JS = "function moment(v,endOfDay){var m=String(v||'').match(/^(\\d{4})-(\\d{2})-(\\d{2})(?:T(\\d{2}):(\\d{2}))?/);if(!m)return null;return new Date(+m[1],+m[2]-1,+m[3],m[4]?+m[4]:(endOfDay?23:0),m[5]?+m[5]:(endOfDay?59:0),endOfDay&&!m[4]?59:0,0)}"
MOMENT_JST_MINUTE_JS = "function moment(v,endOfDay){var m=String(v||'').match(/^(\\d{4})-(\\d{2})-(\\d{2})(?:T(\\d{2}):(\\d{2}))?/);if(!m)return null;var h=m[4]?+m[4]:(endOfDay?23:0),min=m[5]?+m[5]:(endOfDay?59:0),sec=endOfDay&&!m[4]?59:0;return new Date(Date.UTC(+m[1],+m[2]-1,+m[3],h-9,min,sec,0))}"
MOMENT_JST_JS = MOMENT_JST_MINUTE_JS.replace(
    "return new Date(Date.UTC",
    r"if(endOfDay&&/T[0-9]{2}:[0-9]{2}:59$/.test(String(v)))"
    "return new Date(Date.UTC(+m[1],+m[2]-1,+m[3],h-9,min,59,999));return new Date(Date.UTC",
)

APPLICATION_BAND_KEY_LEGACY = "function applicationBandKey(e,index){if(!playguide(e))return'event|'+index;return[String(e.group||''),parts(e).slice().sort().join(','),providerId(e),String(e.ticketType||''),String(e.applyStart||''),String(e.applyEnd||''),performanceTitleKey(e)].join('|')}"
APPLICATION_BAND_KEY_NEW = "function applicationBandSubjectKey(e){var u=String(e.officialTourUrl||'').trim();if(u)return'tour:'+u.toLowerCase().replace(/[?#].*$/,'').replace(/\\/$/,'');var t=String(title(e)||'').toLowerCase().replace(/^\\s*20\\d{2}[.\\/-]\\d{1,2}[.\\/-]\\d{1,2}\\s*/,'').replace(/\\s+/g,'').replace(/[!！・|｜\\-–—_\\[\\]()（）『』「」]/g,'');return'title:'+t}function applicationBandKey(e,index){var tour=String(e.officialTourUrl||'').trim();if(playguide(e))return['playguide-offer',providerId(e),String(e.ticketType||''),String(e.applyStart||''),String(e.applyEnd||''),applicationBandSubjectKey(e)].join('|');if(!tour){if(e.canonicalRuntimeRole==='offer'&&providerUrl(e))return['canonical-offer',String(e.group||''),parts(e).slice().sort().join(','),providerId(e),String(e.ticketType||''),String(e.applyStart||''),String(e.applyEnd||''),applicationBandSubjectKey(e),providerUrl(e)].join('|');return'event|'+index;}return[String(e.group||''),parts(e).slice().sort().join(','),providerId(e),String(e.ticketType||''),String(e.applyStart||''),String(e.applyEnd||''),applicationBandSubjectKey(e)].join('|')}"

OPEN_ENDED_EFFECTIVE_BAND_JS = "function effectiveBand(e){if(/^(sold_out|ended|closed)$/.test(e.applicationStatus||''))return null;var z=p(e.applyEnd),exactEnd=moment(e.applyEnd,true),openEnded=false;if(!z&&e.applyStart&&e.applicationWindowVerified===true){var ds=days(e).map(function(v){return p(v)}).filter(function(v){return!!v});if(ds.length===1){z=ds[0];openEnded=true}}if(!z||z<today||(!openEnded&&exactEnd&&exactEnd<now))return null;var a=null,synthetic=false;if(playguide(e)&&family(e)==='ticket'){if(e.applicationWindowVerified===true&&e.applyStart)a=p(e.applyStart);else{a=today;synthetic=true}}else if(e.applyStart)a=p(e.applyStart);if(!a)return null;if(a<today)a=today;if(z<a)return null;return{start:a,end:z,synthetic:synthetic,openEnded:openEnded}}"
OPEN_ENDED_OFFER_HTML_JS = "function offerHtml(o){var missingStart=!!o.synthetic||!o.applyStart,period=missingStart?('申込開始：日時未取得'+(o.applyEnd?' ／ 締切 '+fmt(o.applyEnd):'')):(fmt(o.applyStart)+(o.applyEnd?' 〜 '+fmt(o.applyEnd):' 〜 終了日時未発表')),start=moment(o.applyStart,false),end=moment(o.applyEnd,true),soldOut=(o.event||o).applicationStatus==='sold_out',ended=soldOut||(!!end&&end<now)||/^(ended|closed)$/.test((o.event||o).applicationStatus||''),scheduled=!missingStart&&!!start&&start>now,open=!missingStart&&!ended&&!scheduled,state=soldOut?'予定枚数終了':ended?'受付終了':missingStart?'開始日時未取得':scheduled?'受付予定':'受付中',detailOnly=ended||missingStart,action=detailOnly?'受付詳細を確認 →':o.provider==='kawaii-store'?'整理券ページ →':/^(rakuten|hmv|tower)$/.test(o.provider)?'対象商品ページ →':'申込ページ →',mode=detailOnly?' detail-only':'',stateClass=open?' open':scheduled?' scheduled':ended?' ended':'';if(ended)return '';return'<div class=\"ticket-option\"><span class=\"provider '+esc(o.provider)+'\">'+esc(o.label)+'</span><span class=\"ticket-copy\"><b>'+esc(o.ticketType)+'<span class=\"sale-state'+stateClass+'\">'+state+'</span></b><small>'+esc(period)+'</small></span><a class=\"ticket-link'+mode+'\" data-action-mode=\"'+(detailOnly?'detail':'apply')+'\" href=\"'+esc(o.url)+'\" target=\"_blank\" rel=\"noopener\">'+action+'</a></div>'}"
OPEN_ENDED_BAND_COPY_OLD = "b.innerHTML='<strong>'+esc((loc?loc+'｜':'')+shortTitle(e))+'</strong><span>'+esc(providerName(e)+'｜'+(e.ticketType||'申込')+'｜'+fmt(e.applyEnd)+'まで')+'</span>'"
OPEN_ENDED_BAND_COPY_NEW = "b.innerHTML='<strong>'+esc((loc?loc+'｜':'')+shortTitle(e))+'</strong><span>'+esc(providerName(e)+'｜'+(e.ticketType||'申込')+'｜'+(r.openEnded?'終了日時未発表':fmt(e.applyEnd)+'まで'))+'</span>'"

TITLE_BOUNDARY_OLD = r"FC\s*(?:会員)?先行|ファンクラブ|OFFICIAL FANCLUB"
TITLE_BOUNDARY_NEW = r"FC\s*(?:会員)?先行|ファンクラブ(?:会員)?(?:先行|受付|チケット)|OFFICIAL FANCLUB"

TITLE_DISPLAY_OLD = "function title(e){var t=String(e.eventTitle||e.title||'').trim()"
TITLE_DISPLAY_NEW = "function title(e){var t=String(e.displayTitle||e.eventTitle||e.title||'').trim()"
OFFER_LABEL_OLD = "label:providerName(e),url:u,ticketType:e.ticketType||'受付'"
OFFER_LABEL_NEW = "label:(e.sourceGroup&&e.sourceGroup!=='KAWAII LAB.合同'?e.sourceGroup+' / ':'')+providerName(e),url:u,ticketType:e.ticketType||'受付'"
EXTERNAL_PARTICIPANTS_OLD = "}else{if(!playguide(e)&&!online(e)){m.event=e;m.title=title(e);m.venue=o.venue||m.venue}"
EXTERNAL_PARTICIPANTS_LEGACY = "}else{parts(e).forEach(function(g){if(m.participants.indexOf(g)<0)m.participants.push(g)});if(m.participants.length>1)m.group='KAWAII LAB.合同';if(!playguide(e)&&!online(e)){m.event=e;m.title=title(e);m.venue=o.venue||m.venue}"
EXTERNAL_PARTICIPANTS_NEW = "}else{parts(e).forEach(function(g){if(m.participants.indexOf(g)<0)m.participants.push(g)});var kawaiiParticipants=m.participants.filter(function(g){return['FRUITS ZIPPER','CANDY TUNE','SWEET STEADY','CUTIE STREET','MORE STAR'].indexOf(g)>=0});if(kawaiiParticipants.length>1)m.group='KAWAII LAB.合同';if(!playguide(e)&&!online(e)){m.event=e;m.title=title(e);m.venue=o.venue||m.venue}"

# A playguide row may share its group/date with more than one official event.
# In that case, date overlap alone is not enough to borrow the official venue:
# it can attach a concert ticket to an unrelated release/benefit event held on
# the same day.  Prefer an exact tour/title or venue identity; only use the old
# date-only fallback when the playguide title is generic and exactly one
# official candidate exists.
OFFICIAL_CANDIDATES_JS = (
    "function officialCandidateIdentity(e){var u=String(e.officialTourUrl||'').trim().toLowerCase().replace(/[?#].*$/,'').replace(/\\/$/,'');"
    "if(u)return'tour:'+u;var t=performanceTitleKey(e);return t?'title:'+t:''}"
    "function officialCandidates(all,e){if(!playguide(e))return[];var ed=days(e),id=officialCandidateIdentity(e),venue=performanceVenueKey(e,{}),candidates=all.filter(function(x){return!playguide(x)&&x.group===e.group&&overlap(ed,days(x))>0&&!generic(x)}),exact=candidates.filter(function(x){var xid=officialCandidateIdentity(x),xvenue=performanceVenueKey(x,{});return(id&&xid&&id===xid)||(venue&&xvenue&&venue===xvenue)});"
    "if(exact.length)candidates=exact;else if(!generic(e)||candidates.length!==1)return[];"
    "return candidates.sort(function(a,b){var ad=days(a),bd=days(b);return(overlap(ed,bd)+(ed.every(function(x){return bd.indexOf(x)>=0})?100:0))-(overlap(ed,ad)+(ed.every(function(x){return ad.indexOf(x)>=0})?100:0))})}"
)

PERFORMANCE_RECONCILE_JS = (
    "function performanceTimeMatchKeys(e,o){var day=String((o&&o.date)||e.eventDate||'').slice(0,10),venue=performanceVenueKey(e,o),base=[String(e.group||''),day,venue].join('|'),out=[],tour=String(e.officialTourUrl||'').trim().toLowerCase().replace(/[?#].*$/,'').replace(/\\/$/,'');if(tour)out.push(base+'|tour:'+tour);var t=performanceTitleKey(e);if(t)out.push(base+'|title:'+t);return out}"
    "function reconcilePerformanceTimes(all){var tm={},om={};function add(map,k,v){if(!v)return;(map[k]||(map[k]={}))[String(v).replace(/\\s+/g,'')]=1}function vals(map,ks){var x={};ks.forEach(function(k){Object.keys(map[k]||{}).forEach(function(v){x[v]=1})});return Object.keys(x)};"
    "(all||[]).forEach(function(e){occ(e).forEach(function(o){var ks=performanceTimeMatchKeys(e,o),st=String(o.startTime||e.startTime||'').replace(/\\s+/g,''),ot=String(o.openTime||e.openTime||'').replace(/\\s+/g,'');ks.forEach(function(k){add(tm,k,st);add(om,k,ot)})})});"
    "return(all||[]).map(function(e){var c=Object.assign({},e),sched=Array.isArray(e.schedule)?e.schedule:null,suppressed=false;if(sched){var ns=[];sched.forEach(function(o){if(!o||!o.date)return;var x=Object.assign({},o),ks=performanceTimeMatchKeys(e,x),ts=vals(tm,ks),os=vals(om,ks),st=String(x.startTime||e.startTime||'').replace(/\\s+/g,''),ot=String(x.openTime||e.openTime||'').replace(/\\s+/g,'');if(!st&&ts.length===1)x.startTime=ts[0];if(st&&ot&&st===ot){var credible=ts.filter(function(v){return v!==ot});if(credible.length===1)x.startTime=credible[0]}if(!ot&&os.length===1)x.openTime=os[0];if(!String(x.startTime||e.startTime||'').replace(/\\s+/g,'')&&ts.length>1&&family(e)==='schedule'){suppressed=true;return}ns.push(x)});c.schedule=ns;if(sched.length&&ns.length!==sched.length){c.eventDates=ns.map(function(x){return String(x.date).slice(0,10)});c.eventDate=c.eventDates[0]||null;c.eventEndDate=c.eventDates.length?c.eventDates[c.eventDates.length-1]:null}}else if(e.eventDate){var pseudo={date:e.eventDate,venue:e.venue||'',startTime:e.startTime||'',openTime:e.openTime||''},ks=performanceTimeMatchKeys(e,pseudo),ts=vals(tm,ks),os=vals(om,ks),st=String(c.startTime||'').replace(/\\s+/g,''),ot=String(c.openTime||'').replace(/\\s+/g,'');if(!st&&ts.length===1)c.startTime=ts[0];if(st&&ot&&st===ot){var credible=ts.filter(function(v){return v!==ot});if(credible.length===1)c.startTime=credible[0]}if(!ot&&os.length===1)c.openTime=os[0];if(!String(c.startTime||'').replace(/\\s+/g,'')&&ts.length>1&&family(e)==='schedule'){c.eventDate=null;c.eventDates=[];c.eventEndDate=null;suppressed=true}}if(suppressed)c.performanceDuplicateSuppressed=true;return c})}"
)

PREPARE_RECONCILE_OLD = "function prepare(raw){raw=expandCanonicalOffers(raw);var fixed=raw.map(function(e){return repair(e,raw)});fixed=mergePiaDuplicates(fixed);return fixed.filter(function(e){if(playguide(e)&&(family(e)==='fc'||family(e)==='upgrade'))return false;return currentEnough(e)})}"
PREPARE_RECONCILE_NEW = "function prepare(raw){raw=expandCanonicalOffers(raw);var fixed=raw.map(function(e){return repair(e,raw)});fixed=reconcilePerformanceTimes(fixed);fixed=mergePiaDuplicates(fixed);return fixed.filter(function(e){if(playguide(e)&&(family(e)==='fc'||family(e)==='upgrade'))return false;return currentEnough(e)})}"


def canonicalize_public_data() -> dict:
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    normalized, normalization_report = normalize_payload(payload)
    corrected, occurrence_report = apply_known_occurrence_corrections(normalized)
    # Legacy publisher passes can rebuild the same online event from its
    # seller and schedule rows. Restore viewing on the canonical entity here,
    # after normalization, before either JSON or the inline snapshot is built.
    # The shell must not synthesize a missing performance after release audit.
    viewing_keys = {
        ("special-5afa12d09f25d3da", "FRUITS ZIPPER", "2026-12-17", "16:00"),
        ("special-e2d229e2134b641b", "MORE STAR", "2026-12-18", "18:00"),
        ("special-2892ad0c6577ac6f", "FRUITS ZIPPER", "2026-12-18", "12:00"),
        ("special-2a22a8b4080de09e", "SWEET STEADY", "2026-12-15", "15:00"),
        ("special-2a22a8b4080de09e-schedule", "SWEET STEADY", "2026-12-15", "15:00"),
    }
    for row in corrected.get("events", []):
        if tuple(row.get(k) for k in ("id", "group", "eventDate", "startTime")) not in viewing_keys:
            continue
        clock = datetime.now(timezone.utc)
        # No clock for the two-spec helper: it must not synthesize the other event.
        if row.get("group") == "SWEET STEADY":
            if clock.isoformat()[:16] <= "2026-12-22T14:59":
                _attach_dec15_online_benefit_viewing([row])
        elif row.get("group") == "MORE STAR":
            _attach_arai_online_benefit_viewing([row], clock)
        elif row.get("eventDate") == "2026-12-17":
            _attach_dec17_fruits_online_benefit_viewing([row], clock)
        else:
            _attach_dec18_fruits_online_benefit_viewing([row], clock)
    errors = validate(corrected)
    if errors:
        raise RuntimeError("canonical special-event normalization failed: " + "; ".join(errors))
    DATA.write_text(json.dumps(corrected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "normalization": normalization_report,
        "occurrenceCorrections": occurrence_report,
    }


def build_public_snapshot() -> None:
    """Render marked multi-date entities as date-scoped cards without splitting canonical data on disk."""
    canonical_text = DATA.read_text(encoding="utf-8")
    payload = json.loads(canonical_text)
    display_payload = dict(payload)
    display_payload["events"] = expand_occurrence_views(payload.get("events") or [])
    DATA.write_text(json.dumps(display_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        if build_schedule_snapshot.main() != 0:
            raise RuntimeError("failed to rebuild schedule after canonical special-event normalization")
    finally:
        DATA.write_text(canonical_text, encoding="utf-8")


def replace_identity_block(page: str) -> str:
    current_start = page.find("function performanceVenueKey(e,o)")
    legacy_start = page.find("function performanceKey(e,o)")
    if current_start >= 0:
        start = current_start
    elif legacy_start >= 0:
        start = legacy_start
    else:
        raise RuntimeError("could not locate performanceKey() in schedule.html")

    end = page.find("function performanceKeyForEvent", start)
    if end < 0:
        raise RuntimeError("could not locate performanceKeyForEvent() in schedule.html")
    return page[:start] + PERFORMANCE_KEY_JS + page[end:]


def install_offer_adapter(page: str) -> str:
    current_start = page.find("function expandSpecialOccurrences(raw)")
    legacy_start = page.find("function expandCanonicalOffers(raw)")
    if current_start >= 0:
        end = page.find("function prepare(raw)", current_start)
        if end < 0:
            raise RuntimeError("could not locate prepare() after occurrence adapter")
        page = page[:current_start] + CANONICAL_OFFER_JS + page[end:]
    elif legacy_start >= 0:
        end = page.find("function prepare(raw)", legacy_start)
        if end < 0:
            raise RuntimeError("could not locate prepare() after canonical offer adapter")
        page = page[:legacy_start] + CANONICAL_OFFER_JS + page[end:]
    else:
        anchor = page.find("function prepare(raw)")
        if anchor < 0:
            raise RuntimeError("could not locate prepare() for canonical special-event adapter")
        page = page[:anchor] + CANONICAL_OFFER_JS + page[anchor:]

    if "raw=expandCanonicalOffers(raw)" in page:
        return page
    if PREPARE_OLD not in page:
        raise RuntimeError("schedule prepare() changed; canonical special-event offers could not be installed")
    return page.replace(PREPARE_OLD, PREPARE_NEW, 1)


def install_performance_reconcile(page: str) -> str:
    # Always replace the generated reconcile block when present so an old
    # release shell can never preserve obsolete eventKind-based matching.
    start = page.find("function performanceTimeMatchKeys(e,o)")
    if start >= 0:
        end = page.find("function prepare(raw)", start)
        if end < 0:
            raise RuntimeError("could not locate prepare() after performance reconciliation")
        page = page[:start] + PERFORMANCE_RECONCILE_JS + page[end:]
    else:
        anchor = page.find("function prepare(raw)")
        if anchor < 0:
            raise RuntimeError("could not locate prepare() for performance reconciliation")
        page = page[:anchor] + PERFORMANCE_RECONCILE_JS + page[anchor:]

    if "fixed=reconcilePerformanceTimes(fixed)" in page:
        return page
    if PREPARE_RECONCILE_OLD not in page:
        raise RuntimeError("schedule prepare() changed; performance reconciliation could not be installed")
    return page.replace(PREPARE_RECONCILE_OLD, PREPARE_RECONCILE_NEW, 1)


def install_application_band_identity(page: str) -> str:
    start = page.find("function applicationBandSubjectKey(e)")
    end = page.find("function groupedApplicationBands", start)
    if start >= 0 and end >= 0:
        return page[:start] + APPLICATION_BAND_KEY_NEW + page[end:]
    if APPLICATION_BAND_KEY_LEGACY not in page:
        raise RuntimeError("schedule applicationBandKey() changed; stable tour identity could not be installed")
    return page.replace(APPLICATION_BAND_KEY_LEGACY, APPLICATION_BAND_KEY_NEW, 1)


def install_fifth_tour_presale_grouping(page: str) -> str:
    """One visible FC window per round, with all group-specific offers retained in event details."""
    replacements = (
        ("function applicationBandKey(e,index){var tour=", "function applicationBandKey(e,index){if(fifthTour(e)&&e.canonicalRuntimeRole==='offer'&&/FC先行/.test(String(e.ticketType||''))&&providerId(e)==='official'&&e.applyStart&&e.applyEnd)return['kawaii-lab-5th-tour-fc',String(e.applyStart),String(e.applyEnd)].join('|');var tour="),
        ("out.forEach(function(m){m.location=locationLabel(m.events);var sorted=", "out.forEach(function(m){m.location=locationLabel(m.events);if(fifthTour(m.event)&&m.event.canonicalRuntimeRole==='offer'&&/FC先行/.test(String(m.event.ticketType||''))){var fc={};m.events.forEach(function(e){var k=String(e.ticketType||'').replace(/\\s*FC先行$/,'');if(k)fc[k]=1});m.ticketDisplay='FC先行（'+Object.keys(fc).length+'グループ）';m.location='全公演'}var sorted="),
        ("band:r,location:item.location,performanceKey:item.performanceKey", "band:r,location:item.location,ticketDisplay:item.ticketDisplay,performanceKey:item.performanceKey"),
        ("providerName(e)+'｜'+(e.ticketType||'申込')+'｜'", "providerName(e)+'｜'+(item.ticketDisplay||e.ticketType||'申込')+'｜'"),
    )
    for old, new in replacements:
        if new in page:
            continue
        if page.count(old) != 1:
            raise RuntimeError("5th tour presale grouping cannot be installed safely")
        page = page.replace(old, new, 1)

    # Older shells rendered a second, overflow-only band list. That renderer
    # was removed when every reception was moved into its date-aligned week,
    # so neither its old nor patched expression is expected in current pages.
    # Keep upgrading it when found in a historical shell, without requiring
    # obsolete markup to remain present in every newly generated page.
    old = "providerName(x.event)+'｜'+(x.event.ticketType||'申込')+'｜'"
    new = "providerName(x.event)+'｜'+(x.ticketDisplay||x.event.ticketType||'申込')+'｜'"
    if old in page and new not in page:
        if page.count(old) != 1:
            raise RuntimeError("5th tour legacy band grouping cannot be installed safely")
        page = page.replace(old, new, 1)
    return page


def install_open_ended_general_sales(page: str) -> str:
    start = page.find("function effectiveBand(e){")
    end = page.find("function applicationBandSubjectKey", start)
    if start < 0 or end < 0:
        raise RuntimeError("schedule effectiveBand() block not found")
    page = page[:start] + OPEN_ENDED_EFFECTIVE_BAND_JS + page[end:]

    start = page.find("function offerHtml(o){")
    end = page.find("function detailList", start)
    if start < 0 or end < 0:
        raise RuntimeError("schedule offerHtml() block not found")
    page = page[:start] + OPEN_ENDED_OFFER_HTML_JS + page[end:]

    if OPEN_ENDED_BAND_COPY_NEW not in page and "item.ticketDisplay||e.ticketType||'申込'" not in page:
        if OPEN_ENDED_BAND_COPY_OLD not in page:
            raise RuntimeError("schedule band label renderer changed")
        page = page.replace(OPEN_ENDED_BAND_COPY_OLD, OPEN_ENDED_BAND_COPY_NEW, 1)
    return page


def install_title_boundaries(page: str) -> str:
    """Do not truncate verified event names containing ファンクラブ限定."""
    if TITLE_BOUNDARY_NEW in page:
        return page
    if TITLE_BOUNDARY_OLD not in page:
        raise RuntimeError("schedule title boundary parser changed")
    return page.replace(TITLE_BOUNDARY_OLD, TITLE_BOUNDARY_NEW, 1)


def install_joint_offer_labels(page: str) -> str:
    if TITLE_DISPLAY_NEW not in page:
        if TITLE_DISPLAY_OLD not in page:
            raise RuntimeError("schedule title renderer changed; displayTitle could not be installed")
        page = page.replace(TITLE_DISPLAY_OLD, TITLE_DISPLAY_NEW, 1)
    if OFFER_LABEL_NEW not in page:
        if OFFER_LABEL_OLD not in page:
            raise RuntimeError("schedule offer renderer changed; joint offer labels could not be installed")
        page = page.replace(OFFER_LABEL_OLD, OFFER_LABEL_NEW, 1)
    return page


def install_external_participant_merge(page: str) -> str:
    if EXTERNAL_PARTICIPANTS_NEW in page:
        return page
    if EXTERNAL_PARTICIPANTS_LEGACY in page:
        return page.replace(EXTERNAL_PARTICIPANTS_LEGACY, EXTERNAL_PARTICIPANTS_NEW, 1)
    if EXTERNAL_PARTICIPANTS_OLD not in page:
        raise RuntimeError("schedule performance model merger changed")
    return page.replace(EXTERNAL_PARTICIPANTS_OLD, EXTERNAL_PARTICIPANTS_NEW, 1)


def install_official_candidate_identity(page: str) -> str:
    current_start = page.find("function officialCandidateIdentity(e){")
    legacy_start = page.find("function officialCandidates(all,e){")
    start = current_start if current_start >= 0 else legacy_start
    end = page.find("function repair(e,all){", start)
    if start < 0 or end < 0:
        raise RuntimeError("schedule official candidate matcher changed")
    return page[:start] + OFFICIAL_CANDIDATES_JS + page[end:]


def install_truthful_status(page: str) -> str:
    if STATUS_NEW in page:
        return page
    if STATUS_DOUBLE in page:
        return page.replace(STATUS_DOUBLE, STATUS_NEW, 1)
    if STATUS_LEGACY in page:
        return page.replace(STATUS_LEGACY, STATUS_NEW, 1)
    raise RuntimeError("schedule status renderer changed; public update timestamp could not be installed")


def install_jst_ticket_moments(page: str) -> str:
    """Parse offset-less application windows as JST in every browser."""
    if MOMENT_JST_JS in page:
        return page
    if MOMENT_JST_MINUTE_JS in page:
        return page.replace(MOMENT_JST_MINUTE_JS, MOMENT_JST_JS, 1)
    if MOMENT_LOCAL_JS not in page:
        raise RuntimeError("schedule moment parser changed; JST ticket windows could not be installed")
    return page.replace(MOMENT_LOCAL_JS, MOMENT_JST_JS, 1)


def install_archive_purchase_visibility(page: str) -> str:
    """Let a verified paid archive retain its original performance as a link target."""
    patch = guard_performance_runtime.replace_once
    helper = (
        "function hasArchivePurchase(e){if(!e.archiveViewEnd||!e.applyEnd"
        "||e.applicationWindowVerified!==true||!providerUrl(e))return false;"
        "var end=moment(e.applyEnd,true),view=moment(e.archiveViewEnd,true);"
        "return !!(end&&view&&end<=view&&now<=end&&effectiveBand(e))}"
    )
    if "function hasArchivePurchase(e){" not in page:
        page = patch(page, "function currentEnough(e){", helper + "function currentEnough(e){")
    public_view = (
        "function publicViewingArchiveUrl(e){var a=e.publicViewingArchive||{},u=String(a.url||''),"
        "start=moment(a.since,false),end=moment(a.until,true);return e.canonicalRuntimeRole==='performance'&&"
        "a.source&&a.announcement&&start&&end&&start<=now&&now<=end&&"
        r"/^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/.test(u)?u:''}"
    )
    prefix = "function hasArchivePurchase(e){"
    page = patch(page, prefix, public_view + prefix + "if(publicViewingArchiveUrl(e))return true;")
    archive_reader = "models.map(function(m){var e=m.event,archiveView=m.publicViewingUrl||publicViewingArchiveUrl(e),time="
    archive_reader_prior = "models.map(function(m){var e=m.event,archiveView=publicViewingArchiveUrl(e),time="
    page = patch(page, archive_reader_prior if archive_reader_prior in page else
                 "models.map(function(m){var e=m.event,time=", archive_reader)
    archive_link_prior = """((source||archiveView)?'<a class="src" href="'+esc(archiveView||source)+'" target="_blank" rel="noopener">'+(archiveView?'アーカイブを視聴（配信から1週間） →':'公式の詳細・注意事項を確認 →')+'</a>':'')"""
    archive_link = archive_link_prior.replace("アーカイブを視聴", "公式配信を視聴")
    previous_link = """(source?'<a class="src" href="'+esc(source)+'" target="_blank" rel="noopener">公式の詳細・注意事項を確認 →</a>':'')"""
    page = patch(page, archive_link_prior if archive_link_prior in page else previous_link, archive_link)
    page = patch(
        page, "if(e.canonicalRuntimeRole)return !(last&&last<today);",
        "if(e.canonicalRuntimeRole)return !(last&&last<today)||hasArchivePurchase(e);",
    )
    page = patch(
        ensure_past_performances_hidden(page), CURRENT_OCCURRENCE_RENDERER, ARCHIVE_OCCURRENCE_RENDERER,
    )
    # An older schedule row can seed the merged card before the verified
    # canonical entity arrives. Keep the viewer link on the merged card
    # without replacing its title, time, or independently sourced offers.
    offer_start = "var u=providerUrl(e),band=effectiveBand(e),isOffer="
    page = patch(page, offer_start,
                 "var viewing=publicViewingArchiveUrl(e);"
                 "if(viewing&&!m.publicViewingUrl)m.publicViewingUrl=viewing;" + offer_start)
    return page


def install_online_benefit_visibility(page: str) -> str:
    """Share the online-benefit rules between live data and the embedded fallback."""
    names = json.dumps(build_schedule_snapshot.ONLINE_BENEFIT_TITLE, ensure_ascii=False)
    ends = json.dumps(build_schedule_snapshot.ONLINE_BENEFIT_ENDS, ensure_ascii=False)
    helpers = (
        "function isOnlineBenefit(e){return e.eventCategory==='online-benefit'||new RegExp("
        + names + ").test(String(e.eventTitle||e.title||''))}"
        "function onlineBenefitEnded(e,o){if(!isOnlineBenefit(e))return false;"
        "var day=o.date,start=String(o.startTime||''),next=moment(day,true);"
        "if(next&&now>next)return true;"
        "var match=" + ends + ".find(function(x){return x[0]===e.group&&x[1]===day&&"
        "String(e.eventTitle||e.title||'').indexOf(x[2])>=0});"
        "var end=match&&match[3];if(!end){"
        "var rows=(Array.isArray(e.schedule)?e.schedule:[]).filter(function(x){return x&&"
        "String(x.date||'').slice(0,10)===day&&String(x.startTime||e.startTime||'')===start});"
        "var time=rows.length===1&&rows[0].endTime;"
        "if(!time&&new Set(rawOccurrences(e).map(function(x){return x.date})).size===1)time=e.endTime;"
        r"if(/^[0-2][0-9]:[0-5][0-9](?::[0-5][0-9])?$/.test(String(time||''))"
        "&&(!start||String(time).slice(0,5)>start.slice(0,5)))end=day+'T'+time;}"
        "var cutoff=end&&moment(end,false);var seconds=String(end||\x27\x27).match(/T[0-9]{2}:[0-9]{2}:([0-9]{2})$/);"
        "return !!(cutoff&&now.getTime()>=cutoff.getTime()+(seconds?+seconds[1]*1000:0))}"
        "function occ(e){return rawOccurrences(e).filter(function(o){return !onlineBenefitEnded(e,o)})}"
    )
    # An already published schedule has the wrapper installed. Refresh its
    # exact data table without replacing the wrapper or growing another copy.
    if "function onlineBenefitEnded(e,o)" in page:
        prefix = "var match="
        suffix = ".find(function(x){return x[0]===e.group&&x[1]===day&&"
        tables = list(re.finditer(re.escape(prefix) + r"(\[[^\n;]*?\])" + re.escape(suffix), page))
        if len(tables) != 1 or not isinstance(json.loads(tables[0][1]), list):
            raise RuntimeError("Expected one existing online benefit end table")
        return page[:tables[0].start(1)] + ends + page[tables[0].end(1):]

    patch = guard_performance_runtime.replace_once
    page = patch(page, "function occ(e){var r=[];", helpers + "function rawOccurrences(e){var r=[];")
    return patch(page, "function currentEnough(e){var last=", "function currentEnough(e){"
                 "if(isOnlineBenefit(e)&&rawOccurrences(e).length&&!occ(e).length)return false;var last=")


def main() -> int:
    # This is the final release boundary. Collectors/audits may temporarily work
    # with one row per source, but no source row may change physical performance
    # identity. Rebuild the page from canonical data, then install the one-event
    # identity and reconciliation code as the final shell step.
    report = canonicalize_public_data()
    build_public_snapshot()

    page = PAGE.read_text(encoding="utf-8")
    page = replace_identity_block(page)
    page = install_offer_adapter(page)
    page = install_performance_reconcile(page)
    page = install_application_band_identity(page)
    page = install_fifth_tour_presale_grouping(page)
    page = install_open_ended_general_sales(page)
    page = install_title_boundaries(page)
    # Strip the possessive along with the artist in the compact radio title.
    # Keep the full title, performance keys and artist-free names unchanged.
    page = page.replace(r"t=t.replace(/^(FRUITS ZIPPER|CANDY TUNE|",
                        r"t=t.replace(/^(FRUITS ZIPPER(?:の(?=オールナイトニッポン))?|CANDY TUNE|", 1)
    page = install_joint_offer_labels(page)
    page = install_external_participant_merge(page)
    page = install_official_candidate_identity(page)
    page = install_truthful_status(page)
    page = install_jst_ticket_moments(page)
    page = guard_performance_runtime.transform(page)
    page = install_archive_purchase_visibility(page)
    page = install_online_benefit_visibility(page)

    required = (
        "function performanceTitleKey(e)",
        "function performanceVenueKey(e,o)",
        "function performanceKey(e,o)",
        "if(day&&time)return [group,day,'time',time].join('|')",
        "function expandSpecialOccurrences(raw)",
        "e.displayByOccurrence!==true",
        "function expandCanonicalOffers(raw)",
        "raw=expandSpecialOccurrences(raw)",
        "raw=expandCanonicalOffers(raw)",
        "function reconcilePerformanceTimes(all)",
        "fixed=reconcilePerformanceTimes(fixed)",
        "function applicationBandSubjectKey(e)",
        "openEnded",
        "終了日時未発表",
        "ファンクラブ(?:会員)?(?:先行|受付|チケット)",
        "e.officialTourUrl",
        "function performanceModels(vis)",
        "perfSeen[pk]",
        "data-performance-key",
        "最終更新:",
        "data.checkedAt",
        "return new Date(Date.UTC(+m[1],+m[2]-1,+m[3],h-9,min,sec,0))",
        "function officialCandidateIdentity(e)",
        "if(scopeOf(e)==='external')return ['EXTERNAL'",
        "if(kawaiiParticipants.length>1)m.group='KAWAII LAB.合同'",
    )
    missing = [token for token in required if token not in page]
    if missing:
        raise RuntimeError(f"schedule performance identity invariant missing: {missing}")
    if page.count("function officialCandidateIdentity(e){") != 1:
        raise RuntimeError("schedule official candidate matcher was installed more than once")

    performance_block = page[page.find("function performanceKey(e,o)"):page.find("function performanceKeyForEvent")]
    if "eventKind(e)" in performance_block:
        raise RuntimeError("release shell reintroduced eventKind into physical performance identity")

    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", page, re.S)
    executable = [script for script in scripts if "(function(){'use strict';" in script]
    if len(executable) != 1:
        raise RuntimeError(f"expected one executable inline script, found {len(executable)}")

    Path("/tmp/schedule-inline.js").write_text(executable[0], encoding="utf-8")
    PAGE.write_text(page, encoding="utf-8")
    print("Schedule renders one physical performance per group/date/start time")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
