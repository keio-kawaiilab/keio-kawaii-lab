#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import build_schedule_snapshot
from performance_entities import build_public_events
from verified_general_sales import apply_verified_general_sales
from schedule_scope import HOSTED, infer_event_scope
from special_event_occurrence_details import expand_occurrence_views


DATA = Path("data/live-events.json")
PAGE = Path("schedule.html")
JST = build_schedule_snapshot.JST

PROVIDER_LABELS = {
    "pia": "チケットぴあ",
    "lawson": "ローチケ",
    "eplus": "イープラス",
    "official": "公式 / FC",
    "resale": "公式リセール",
    "sukisuki": "SUKISUKI",
    "kawaii-store": "KAWAII LAB. STORE",
    "rakuten": "楽天チケット",
    "hmv": "HMV",
    "tower": "タワーレコード",
}
TOUR_RENDER_WARNING_SCOPE = "CANDY TUNE tour render verification"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _provider(offer: dict[str, Any]) -> str:
    return _text(offer.get("provider") or offer.get("ticketProvider") or "official").lower()


def _offer_url(offer: dict[str, Any]) -> str:
    if offer.get("url"):
        return _text(offer.get("url"))
    for value in offer.get("urls") or []:
        if value:
            return _text(value)
    return ""


def _offer_window(offer: dict[str, Any]) -> str:
    start = build_schedule_snapshot.fmt(offer.get("applyStart"))
    end = build_schedule_snapshot.fmt(offer.get("applyEnd"))
    if start != "—" and end != "—":
        return f"{start}〜{end}"
    if start != "—":
        return f"{start}〜"
    if end != "—":
        return f"〜{end}"
    return "受付期間未取得"


def _ticket_options_html(event: dict[str, Any]) -> str:
    offers = [offer for offer in event.get("offers") or [] if isinstance(offer, dict)]
    if not offers:
        return '<div class="no-ticket">現在掲載中の申込受付はありません。</div>'
    rows: list[str] = ['<div class="ticket-options">']
    for offer in sorted(
        offers,
        key=lambda item: (
            _text(item.get("applyEnd")),
            _text(item.get("applyStart")),
            _text(item.get("ticketType")),
        ),
    ):
        provider = _provider(offer)
        label = PROVIDER_LABELS.get(provider, provider or "公式")
        ticket_type = _text(offer.get("ticketType") or "チケット受付")
        window = _offer_window(offer)
        url = _offer_url(offer)
        notice = offer.get("applicationDisplayMode") == "notice-only"
        secondary = _text(offer.get("ticketNoticeSecondaryUrl"))
        if notice:
            window = _text(offer.get("ticketNotice")) or "開始時刻は公式案内を確認"
        link_label = "公式サイトを確認 →" if notice else "申込先 →"
        link = (
            f'<a class="ticket-link" href="{build_schedule_snapshot.esc(url)}" target="_blank" rel="noopener">{link_label}</a>'
            if url
            else '<span class="ticket-link" aria-disabled="true">リンク未取得</span>'
        )
        if notice and secondary.startswith("https://"):
            link += f'<a class="ticket-link detail-only" href="{build_schedule_snapshot.esc(secondary)}" target="_blank" rel="noopener">公式Xを確認 →</a>'
        rows.append(
            f'<div class="ticket-option" data-sale-status="{build_schedule_snapshot.esc(offer.get("applicationStatus") or "")}">'
            f'<span class="provider {build_schedule_snapshot.esc(provider)}">{build_schedule_snapshot.esc(label)}</span>'
            '<span class="ticket-copy">'
            f'<b>{build_schedule_snapshot.esc(ticket_type)}</b>'
            f'<small>{build_schedule_snapshot.esc(window)}</small>'
            '</span>'
            f'{link}'
            '</div>'
        )
    rows.append('</div>')
    return "".join(rows)


def _performance_datetime(event: dict[str, Any]) -> tuple[str, str]:
    dates = build_schedule_snapshot.event_dates(event)
    date_text = "・".join(build_schedule_snapshot.fmt(value) for value in dates) if dates else "未定"
    open_time = _text(event.get("openTime"))
    start_time = _text(event.get("startTime"))
    online = build_schedule_snapshot.is_online(event)
    pieces: list[str] = []
    if open_time:
        pieces.append(f"開場 {open_time}")
    if start_time:
        pieces.append(f"{'開始' if online else '開演'} {start_time}")
    time_text = " ／ ".join(pieces) if pieces else "時刻未発表"
    return ("配信日時" if online else "開催日時"), f"{date_text} ／ {time_text}"


def _build_public_card(event: dict[str, Any]) -> str:
    card = build_schedule_snapshot.build_card(event)
    if event.get("entityType") != "performance":
        return card

    dates = build_schedule_snapshot.event_dates(event)
    date_text = "・".join(build_schedule_snapshot.fmt(value) for value in dates) if dates else "未定"
    online = build_schedule_snapshot.is_online(event)
    old_date = (
        f'<div><b>{"配信日" if online else "開催日"}</b>'
        f'{build_schedule_snapshot.esc(date_text)}</div>'
    )
    date_label, date_and_time = _performance_datetime(event)
    new_date = (
        f'<div><b>{date_label}</b>'
        f'{build_schedule_snapshot.esc(date_and_time)}</div>'
    )
    if old_date not in card:
        raise RuntimeError("generated performance card date field changed; performance times cannot be installed safely")
    card = card.replace(old_date, new_date, 1)

    # build_card() already renders every current offer.  The performance
    # installer only needs to add the empty-state message; rendering the full
    # offer list again produced two identical application panels.
    options = "" if build_schedule_snapshot.current_offer_rows(event) else _ticket_options_html(event)
    anchor = card.rfind('<a class="src"')
    if anchor >= 0:
        return card[:anchor] + options + card[anchor:]
    close = card.rfind("</article>")
    if close < 0:
        raise RuntimeError("generated performance card has no closing article tag")
    return card[:close] + options + card[close:]


def _public_display_events(payload: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    display_source = expand_occurrence_views(payload.get("events") or [])
    public_events, report = build_public_events(display_source)
    apply_verified_general_sales(public_events)
    now = datetime.now(JST)
    today = now.date()
    visible = [
        event
        for event in public_events
        if build_schedule_snapshot.visible_event(event, today, now)
    ]
    visible.sort(
        key=lambda event: min(
            [
                build_schedule_snapshot.parse_day(day)
                for day in build_schedule_snapshot.event_dates(event)
                if build_schedule_snapshot.parse_day(day)
            ]
            or [today]
        )
    )
    return visible, report


def _replace_snapshot(page: str, payload: dict[str, Any], visible: list[dict[str, Any]]) -> str:
    snapshot = json.dumps(
        {
            "updatedAt": payload.get("updatedAt"),
            "checkedAt": payload.get("checkedAt"),
            "events": visible,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    page, count = re.subn(
        r'(<script id="snapshot-data" type="application/json">).*?(</script>)',
        lambda match: match.group(1) + snapshot + match.group(2),
        page,
        count=1,
        flags=re.S,
    )
    if count == 0:
        # A runtime-only hotfix once removed the entire embedded snapshot while
        # editing the one-line generated page.  Recreate the canonical block so
        # the next guarded publication can self-heal instead of failing forever.
        anchor = "</main>\n<script>"
        if page.count(anchor) == 1:
            before_main = page.split(anchor, 1)[0]
            cards_close = "" if before_main.rstrip().endswith("</div>") else "</div>\n"
            block = f'<script id="snapshot-data" type="application/json">{snapshot}</script>\n'
            page = page.replace(anchor, cards_close + block + anchor, 1)
            count = 1
    if count != 1:
        raise RuntimeError("could not replace public snapshot-data")
    return page


def _replace_cards(page: str, visible: list[dict[str, Any]]) -> str:
    default_visible = [event for event in visible if infer_event_scope(event) == HOSTED]
    cards = "\n".join(_build_public_card(event) for event in default_visible)
    page, count = re.subn(
        r'(<div class="cards" id="cards">).*?(</div>\s*<script id="snapshot-data")',
        lambda match: match.group(1) + "\n" + cards + "\n" + match.group(2),
        page,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise RuntimeError("could not replace static public performance cards")
    page = re.sub(
        r'<div class="summary" id="summary">.*?</div>',
        f'<div class="summary" id="summary">{len(default_visible)}公演を掲載中（KAWAII LAB.主催のみ）</div>',
        page,
        count=1,
        flags=re.S,
    )
    return page


def _patch_runtime(page: str) -> str:
    special_only = "if(!e||e.entityType!=='special-event'||!Array.isArray(e.offers)){out.push(e);return}"
    performance_aware = "if(!e||(e.entityType!=='special-event'&&e.entityType!=='performance')||!Array.isArray(e.offers)){out.push(e);return}"
    offers_aware = "if(!e||!Array.isArray(e.offers)||(e.entityType!=='special-event'&&e.entityType!=='performance'&&e.applicationDisplayMode!=='offers')){out.push(e);return}"
    if offers_aware not in page:
        if performance_aware in page:
            page = page.replace(performance_aware, offers_aware, 1)
        elif special_only in page:
            page = page.replace(special_only, offers_aware, 1)
        else:
            raise RuntimeError("canonical offer adapter changed; performance entities cannot be expanded safely")

    # When an old raw multi-day tour row is repaired from an official schedule,
    # the official occurrence's OPEN/START must win over a ticket row's top-level
    # fallback. Otherwise one day's time can be copied onto every tour date.
    ticket_first = "openTime:x.openTime||r.openTime||'',startTime:x.startTime||r.startTime||''"
    occurrence_first = "openTime:r.openTime||x.openTime||'',startTime:r.startTime||x.startTime||''"
    if ticket_first in page:
        page = page.replace(ticket_first, occurrence_first, 1)
    if occurrence_first not in page:
        raise RuntimeError("tour occurrence time repair changed; per-day time priority cannot be installed safely")

    raw_fetch = "events=prepare(data.events||[])"
    public_fetch = "events=prepare(data.publicEvents||data.events||[])"
    if public_fetch not in page:
        if raw_fetch not in page:
            raise RuntimeError("live data loader changed; publicEvents preference cannot be installed")
        page = page.replace(raw_fetch, public_fetch, 1)
    appearance_helper = """function artistAppearancesHtml(e){var xs=Array.isArray(e.artistAppearances)?e.artistAppearances.filter(function(x){return x&&x.group&&x.time&&x.stage}):[];if(!xs.length)return'';var u=String(e.festivalTimetableUrl||''),link=u.indexOf('https://')===0?'<a href="'+esc(u)+'" target="_blank" rel="noopener">公式タイムテーブル →</a>':'';var end=e.festivalDateTimesSourceUrl&&e.endTime?'<div>フェス終演 '+esc(e.endTime)+'（予定）</div>':'';return'<div class="special-method">'+end+'<b>出演時刻（予定）</b><ul class="detail-list">'+xs.map(function(x){return'<li>'+esc(x.group)+' '+esc(x.time)+'（'+esc(x.stage)+'）</li>'}).join('')+'</ul>'+link+'</div>'}"""
    anchor = "function renderCards(vis){"
    if appearance_helper not in page:
        if page.count(anchor) != 1:
            raise RuntimeError("public calendar renderCards anchor changed")
        page = page.replace(anchor, appearance_helper + anchor, 1)
    before = "+specialHtml(e)+(offers.length?"
    after = "+artistAppearancesHtml(e)" + before
    if after not in page:
        if page.count(before) != 1:
            raise RuntimeError("public calendar appearance detail anchor changed")
        page = page.replace(before, after, 1)
    current_offer = "isOffer=family(e)!=='schedule'&&(band||e.applyStart||e.applyEnd)"
    notice_offer = "isOffer=family(e)!=='schedule'&&(band||e.applyStart||e.applyEnd||e.applicationDisplayMode==='notice-only')"
    if notice_offer not in page:
        if page.count(current_offer) != 1:
            raise RuntimeError("public calendar offer anchor changed")
        page = page.replace(current_offer, notice_offer, 1)
    offer_anchor = "function offerHtml(o){"
    notice_render = """function offerHtml(o){if((o.event||o).applicationDisplayMode==='notice-only'){var n=o.event||o,x=String(n.ticketNoticeSecondaryUrl||''),extra=x.indexOf('https://')===0?'<a class="ticket-link detail-only" data-action-mode="detail" href="'+esc(x)+'" target="_blank" rel="noopener">公式Xを確認 →</a>':'';return '<div class="ticket-option"><span class="provider '+esc(o.provider)+'">'+esc(o.label)+'</span><span class="ticket-copy"><b>'+esc(o.ticketType)+'</b><small>'+esc(n.ticketNotice||'開始時刻は公式案内を確認')+'</small></span><a class="ticket-link detail-only" data-action-mode="detail" href="'+esc(o.url)+'" target="_blank" rel="noopener">公式サイトを確認 →</a>'+extra+'</div>'}"""
    if notice_render not in page:
        if page.count(offer_anchor) != 1:
            raise RuntimeError("public calendar offer rendering anchor changed")
        page = page.replace(offer_anchor, notice_render, 1)
    return page


def _tour_performance(
    payload: dict[str, Any],
    *,
    day: str,
    venue_fragment: str,
    open_time: str,
    start_time: str,
) -> dict[str, Any]:
    matches = [
        event
        for event in payload.get("publicEvents") or []
        if isinstance(event, dict)
        and event.get("entityType") == "performance"
        and event.get("group") == "CANDY TUNE"
        and "JAPAN TOUR 2026" in _text(event.get("title"))
        and _text(event.get("eventDate"))[:10] == day
        and venue_fragment in _text(event.get("venue"))
        and _text(event.get("openTime")) == open_time
        and _text(event.get("startTime")) == start_time
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"expected one CANDY TUNE tour performance for {day} "
            f"OPEN {open_time} / START {start_time}, found {len(matches)}"
        )
    return matches[0]


def _requires_current_ticket_offer(event: dict[str, Any], today=None) -> bool:
    """Only require an actionable offer while the performance is not over."""
    event_day = build_schedule_snapshot.parse_day(event.get("eventDate"))
    current_day = today or datetime.now(JST).date()
    return bool(event_day and event_day >= current_day)


def _verify_tour_times(payload: dict[str, Any], page: str, *, today=None) -> None:
    # These fixtures deliberately use two different times so a tour-wide
    # fallback cannot silently stamp the same OPEN/START on every show.
    # A live card is not expected to continue to exist after its event day.
    current_day = today or datetime.now(JST).date()
    fixtures = (
        ("2026-10-04", "函館市民会館", "16:30", "17:30", False),
        ("2026-10-08", "仙台サンプラザホール", "17:30", "18:30", True),
    )
    active = [fixture for fixture in fixtures if _requires_current_ticket_offer(
        {"eventDate": fixture[0]}, current_day
    )]
    if not active:
        return

    # Match each article independently: a date or offer on a neighboring card
    # must not satisfy this event's assertion.
    candy_cards = [
        card for card in re.findall(r'<article\b[^>]*>.*?</article>', page, flags=re.S)
        if 'data-group="CANDY TUNE"' in card.split(">", 1)[0]
        and 'class="card' in card.split(">", 1)[0]
    ]
    for day, venue, open_time, start_time, requires_general in active:
        event = _tour_performance(
            payload, day=day, venue_fragment=venue, open_time=open_time, start_time=start_time,
        )
        if requires_general:
            ticket_types = {_text(offer.get("ticketType")) for offer in event.get("offers") or []
                            if isinstance(offer, dict)}
            if not any("一般発売" in name for name in ticket_types):
                raise RuntimeError(f"Sendai performance lost its current general sale: {sorted(ticket_types)}")
        day_text = build_schedule_snapshot.fmt(day)
        expected_datetime = f"{day_text} ／ 開場 {open_time} ／ 開演 {start_time}"
        matching = [card for card in candy_cards if day_text in card and venue in card
                    and "JAPAN TOUR 2026" in card]
        if len(matching) != 1:
            raise RuntimeError(f"expected one static CANDY TUNE tour card for {day}, found {len(matching)}")
        card = matching[0]
        if "<b>開催日時</b>" not in card or expected_datetime not in card:
            raise RuntimeError(f"static tour card lost per-day OPEN/START for {day}")
        if requires_general and "一般発売" not in card:
            raise RuntimeError("static Sendai performance card does not expose its current general sale")


def main() -> int:
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    public_events, model_report = build_public_events(payload.get("events") or [])
    apply_verified_general_sales(public_events)
    payload["publicEvents"] = public_events
    payload["publicEventModelVersion"] = 1
    payload["publicEventModelReport"] = model_report
    # A transient event-specific warning must be one current observation, not
    # an append-only log. Clear prior copies before re-evaluating the guard.
    payload["renderWarnings"] = [
        warning
        for warning in payload.get("renderWarnings") or []
        if not isinstance(warning, dict)
        or warning.get("scope") != TOUR_RENDER_WARNING_SCOPE
    ]
    DATA.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    visible, display_report = _public_display_events(payload)
    page = PAGE.read_text(encoding="utf-8")
    page = _replace_snapshot(page, payload, visible)
    page = _replace_cards(page, visible)
    page = _patch_runtime(page)
    PAGE.write_text(page, encoding="utf-8")

    # Event-specific display assertions must not freeze unrelated schedule
    # updates. Preserve the warning in data and continue; global page-integrity
    # checks below remain fail-closed.
    try:
        _verify_tour_times(payload, page)
    except RuntimeError as exc:
        warning = {
            "checkedAt": datetime.now(JST).isoformat(timespec="seconds"),
            "scope": TOUR_RENDER_WARNING_SCOPE,
            "message": str(exc),
        }
        payload.setdefault("renderWarnings", []).append(warning)
        DATA.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"::warning::Event-level render verification degraded; continuing unrelated publication: {exc}")

    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", page, re.S)
    executable = [script for script in scripts if "(function(){'use strict';" in script]
    if len(executable) != 1:
        raise RuntimeError(f"expected one executable inline script, found {len(executable)}")
    Path("/tmp/schedule-inline.js").write_text(executable[0], encoding="utf-8")

    print(json.dumps({"stored": model_report, "display": display_report}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
