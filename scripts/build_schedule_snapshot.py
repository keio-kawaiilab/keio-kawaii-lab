#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import re
from urllib.parse import quote, urlsplit
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from schedule_scope import HOSTED, infer_event_scope

DATA_PATH = Path("data/live-events.json")
PAGE_PATH = Path("schedule.html")
JST = ZoneInfo("Asia/Tokyo")
SHORT_SCHEDULE_VENUE_LIMIT = 6

GROUP_VAR = {
    "FRUITS ZIPPER": "--fruits",
    "CANDY TUNE": "--candy",
    "SWEET STEADY": "--sweet",
    "CUTIE STREET": "--cutie",
    "MORE STAR": "--more",
    "KAWAII LAB.合同": "--lab",
}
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
BAD_UI_TITLE_RE = re.compile(r"行きたい\s*[!！]?\s*公演アラート|お気に入り(?:登録)?|メールで通知", re.I)
OFFICIAL_ONLY_RE = re.compile(r"アップグレード|(?:^|\s)FC(?:\s|$)|ファンクラブ|年会費コース", re.I)

SCHEDULE_NAV_STYLE = """
/* schedule-site-nav-style */
.head{position:sticky;top:0;z-index:60;background:rgba(255,255,255,.96);backdrop-filter:blur(10px);box-shadow:0 5px 18px rgba(34,51,95,.08)}
.schedule-home-link{display:inline-flex;align-items:center;gap:7px;margin:0 0 10px;padding:8px 13px;border-radius:999px;background:#22335f;color:#fff;text-decoration:none;font-weight:800;font-size:12px;box-shadow:0 3px 10px rgba(34,51,95,.18)}
.schedule-home-link:hover{filter:brightness(1.08)}
.schedule-home-link:focus-visible{outline:3px solid #c19b46;outline-offset:3px}
.schedule-head-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
.schedule-home-link.schedule-venue-link{background:#a93b4f}
.venue-link{display:inline;font-weight:800;color:var(--navy);text-decoration:underline;text-decoration-color:#a93b4f66;text-decoration-thickness:2px;text-underline-offset:3px}
.venue-link:hover{color:#a93b4f}
.venue-schedule summary{cursor:pointer;color:var(--navy);font-weight:800}
.venue-schedule ul{display:grid;gap:6px;margin:8px 0 0;padding:0;list-style:none}
.venue-schedule li{display:grid;grid-template-columns:4.5em 1fr;gap:7px}
.venue-schedule time{color:var(--muted);font-size:12px;font-weight:700}
/* special-event-polka-style */
.special-event{background-image:radial-gradient(circle at 2px 2px,rgba(255,255,255,.88) 0 1.7px,transparent 1.9px)!important;background-size:9px 9px!important}
.card.release-card,.card.benefit-card{background-color:#fffdf9;background-image:radial-gradient(circle at 2px 2px,rgba(34,51,95,.13) 0 1.7px,transparent 1.9px);background-size:12px 12px}
.card.benefit-card{background-color:#fff9fc}
.card.release-card .special-info,.card.benefit-card .special-info{background:rgba(246,247,251,.96)}
"""
SCHEDULE_NAV_HTML = '<div class="schedule-head-actions"><a class="schedule-home-link schedule-venue-link" href="./venues.html">📍 会場ガイド</a><a class="schedule-home-link" href="./index.html" aria-label="慶應横浜KAWAII LAB.同好会公式サイトへ戻る">← 同好会公式サイトへ戻る</a></div>'


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def parse_day(value: object):
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not match:
        return None
    return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)), tzinfo=JST).date()


def parse_moment(value: object, *, end_of_day: bool = False):
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?", str(value or ""))
    if not match:
        return None
    hour = int(match.group(4)) if match.group(4) is not None else (23 if end_of_day else 0)
    minute = int(match.group(5)) if match.group(5) is not None else (59 if end_of_day else 0)
    second = 59 if end_of_day and match.group(4) is None else 0
    try:
        return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3)), hour, minute, second, tzinfo=JST)
    except ValueError:
        return None


def fmt(value: object) -> str:
    match = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}):(\d{2}))?", str(value or ""))
    if not match:
        return "—"
    text = f"{int(match.group(1))}/{int(match.group(2))}/{int(match.group(3))}"
    if match.group(4):
        text += f" {match.group(4)}:{match.group(5)}"
    return text


def fmt_md(value: object) -> str:
    match = re.match(r"^\d{4}-(\d{2})-(\d{2})", str(value or ""))
    if not match:
        return "?/?"
    return f"{int(match.group(1))}/{int(match.group(2))}"


def urls(event: dict) -> list[str]:
    result = []
    if event.get("url"):
        result.append(str(event["url"]))
    for url in event.get("urls") or []:
        if url and str(url) not in result:
            result.append(str(url))
    return result


def is_pia(event: dict) -> bool:
    return (
        str(event.get("sourceType") or "").lower() == "pia"
        or str(event.get("primarySource") or "").lower() == "pia"
        or any("t.pia.jp" in url for url in urls(event))
    )


def is_online(event: dict) -> bool:
    return event.get("eventCategory") == "online-benefit" or bool(
        re.search(r"オンライン(?:特典会|サイン会)", str(event.get("title") or ""))
    )


def event_kind(event: dict) -> str:
    if event.get("eventCategory") == "large-benefit":
        return "benefit"
    if event.get("eventCategory") == "release-event":
        return "release"
    return "online" if is_online(event) else "live"


def event_icon(event: dict) -> str:
    return {"benefit": "🎁", "release": "💿", "online": "📱", "live": "🎤"}[event_kind(event)]


def official_only(event: dict) -> bool:
    text = f"{event.get('ticketType', '')} {event.get('title', '')}"
    return bool(OFFICIAL_ONLY_RE.search(text))


def event_dates(event: dict) -> list[str]:
    result: list[str] = []
    if isinstance(event.get("schedule"), list):
        for item in event["schedule"]:
            if isinstance(item, dict) and item.get("date"):
                result.append(str(item["date"])[:10])
    if not result and isinstance(event.get("eventDates"), list):
        result.extend(str(value)[:10] for value in event["eventDates"] if value)
    if not result and event.get("eventDate"):
        result.append(str(event["eventDate"])[:10])
    return list(dict.fromkeys(result))


def schedule_rows(event: dict) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen = set()
    if isinstance(event.get("schedule"), list):
        for item in event["schedule"]:
            if not isinstance(item, dict) or not item.get("date"):
                continue
            day = str(item.get("date"))[:10]
            venue = str(item.get("venue") or "").strip()
            marker = (day, venue)
            if marker in seen:
                continue
            seen.add(marker)
            rows.append(marker)
    return rows


def venue_text(event: dict, online: bool = False) -> str:
    if online:
        return str(event.get("venue") or "オンライン（SUKISUKI）")
    rows = schedule_rows(event)
    if len(rows) == 1:
        return rows[0][1] or str(event.get("venue") or "未定")
    if 2 <= len(rows) <= SHORT_SCHEDULE_VENUE_LIMIT:
        return " ／ ".join(f"{fmt_md(day)} {venue or '会場未定'}" for day, venue in rows)
    if len(rows) > SHORT_SCHEDULE_VENUE_LIMIT:
        return str(event.get("venue") or f"複数会場（全{len(rows)}公演）")
    return str(event.get("venue") or "未定")


# Shared by the static cards and the embedded JS renderer. Keep the
# announcement text, but don't send a placeholder to a map search.
UNMAPPABLE_VENUE = (
    r"オンライン|未定|某所|会場(?:は)?(?:後日発表|未発表|非公開)|"
    r"出演ステージ未発表|当選者(?:のみ|に個別案内)"
)


def ensure_venue_link_guard(page: str) -> str:
    return re.sub(
        r"(function venueLink\(name,label\)\{if\(!name\|\|/)[^/\n]+(/\.test\(name\))",
        lambda m: m[1] + UNMAPPABLE_VENUE + m[2], page, count=1,
    )


def venue_link(name: str, label: str | None = None) -> str:
    text = label or name or "未定"
    if not name or re.search(UNMAPPABLE_VENUE, name):
        return esc(text)
    return f'<a class="venue-link" href="venue.html?name={quote(name, safe="")}">{esc(text)}</a>'


def venue_html(event: dict, online: bool = False) -> str:
    if online:
        return esc(event.get("venue") or "オンライン（SUKISUKI）")
    rows = schedule_rows(event)
    if len(rows) == 1:
        return venue_link(rows[0][1] or str(event.get("venue") or "未定"))
    if 2 <= len(rows) <= SHORT_SCHEDULE_VENUE_LIMIT:
        return " ／ ".join(f'{esc(fmt_md(day) + " ")}{venue_link(venue or "会場未定")}' for day, venue in rows)
    if len(rows) > SHORT_SCHEDULE_VENUE_LIMIT:
        items = "".join(
            f'<li><time datetime="{esc(day)}">{esc(fmt_md(day))}</time><span>{venue_link(venue or "会場未定")}</span></li>'
            for day, venue in rows
        )
        return f'<details class="venue-schedule"><summary>複数会場（全{len(rows)}公演）を表示</summary><ul>{items}</ul></details>'
    return venue_link(str(event.get("venue") or "未定"))


def display_title(event: dict) -> str:
    text = str(event.get("displayTitle") or event.get("eventTitle") or event.get("title") or "").strip()
    if not text or BAD_UI_TITLE_RE.search(text):
        return f"{event.get('group') or 'KAWAII LAB.'} 公演"
    quoted = re.search(r"「([^」]+)」", text)
    if quoted:
        return quoted.group(1).strip()
    text = re.sub(r"^(?:20\d{2}年)?\d{1,2}月\d{1,2}日(?:\([^)]*\)|（[^）]*）)?\s*", "", text)
    event_group = str(event.get("group") or "").strip()
    groups = (
        ("KAWAII LAB.合同", "KAWAII LAB.")
        if event_group in {"KAWAII LAB.合同", "KAWAII LAB."}
        else (event_group, "KAWAII LAB.")
    )
    for group in groups:
        if not group:
            continue
        text = re.sub(rf"^{re.escape(group)}\s*", "", text, flags=re.I)
    return text.strip(" !！-|｜–—") or f"{event.get('group') or 'KAWAII LAB.'} 公演"


def source_url(event: dict) -> str:
    values = urls(event)
    return values[0] if values else ""


def last_event_day(event: dict):
    dates = [day for value in event_dates(event) if (day := parse_day(value))]
    return max(dates, default=parse_day(event.get("eventEndDate") or event.get("eventDate")))


def has_archive_purchase(offer: dict, now) -> bool:
    if offer.get("applicationWindowVerified") is not True or not urls(offer):
        return False
    if str(offer.get("applicationStatus") or "").lower() in {"sold_out", "ended", "closed"}:
        return False
    start = parse_moment(offer.get("applyStart"))
    end = parse_moment(offer.get("applyEnd"), end_of_day=True)
    view_end = parse_moment(offer.get("archiveViewEnd"), end_of_day=True)
    return bool(start and end and view_end and start <= end and now <= end <= view_end)


def public_viewing_archive_url(event: dict, now) -> str:
    archive = event.get("publicViewingArchive")
    if not isinstance(archive, dict) or not archive.get("source") or not archive.get("announcement"):
        return ""
    url = str(archive.get("url") or "")
    start = parse_moment(archive.get("since"))
    end = parse_moment(archive.get("until"), end_of_day=True)
    return url if (start and end and start <= now <= end and
                   re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", url)) else ""


# End timestamps from the official players' liveBroadcastDetails.endTimestamp.
# Keep these narrowly scoped to exact artist/date/title; do not infer end
# times from ticket, payment or archive deadlines.
ONLINE_BENEFIT_ENDS = (
    ("FRUITS ZIPPER", "2026-12-18", "クリスマス", "2026-12-18T17:36:38"),
    ("MORE STAR", "2026-12-18", "新井心菜", "2026-12-18T21:02:58"),
    # Official CANDY TUNE stream (both halves): youtube.com/watch?v=mgo7qXnd3yM.
    ("CANDY TUNE", "2026-12-19", "CANDY TUNE クリスマス オンライン特典会", "2026-12-19T21:46:35"),
    # CUTIE STREET official end post 2135306796554461203 and df-E-0V5bwQ
    # liveBroadcastDetails: actual stream ended 09:27:41 UTC on December 22.
    ("CUTIE STREET", "2026-12-22", "佐野愛花", "2026-12-22T18:27:41"),
    # Official CUTIE STREET end post 2135336080392204752 links 78-L-E69_A8.
    # The verified stream endTimestamp is 11:24:20 UTC (20:24:20 JST).
    ("CUTIE STREET", "2026-12-22", "板倉可奈", "2026-12-22T20:24:20"),
)
ONLINE_BENEFIT_TITLE = "オンライン[ 　]*(?:特典会|サイン会|サイン配信)|オン特"


def is_online_benefit(event: dict) -> bool:
    return event.get("eventCategory") == "online-benefit" or bool(re.search(
        ONLINE_BENEFIT_TITLE, str(event.get("eventTitle") or event.get("title") or "")
    ))


def online_benefit_ended(event: dict, day: str, start: str, now) -> bool:
    if not is_online_benefit(event):
        return False
    next_day = parse_day(day)
    if next_day and next_day < now.astimezone(JST).date():
        return True
    name = str(event.get("eventTitle") or event.get("title") or "")
    end = next((value for group, date, marker, value in ONLINE_BENEFIT_ENDS
                if group == event.get("group") and day == date and marker in name), "")
    if not end:
        rows = [row for row in event.get("schedule") or [] if isinstance(row, dict)
                and str(row.get("date") or "")[:10] == day
                and str(row.get("startTime") or event.get("startTime") or "") == start]
        clock = rows[0].get("endTime") if len(rows) == 1 else None
        if not clock and len(event_dates(event)) == 1:
            clock = event.get("endTime")
        if re.fullmatch(r"[0-2][0-9]:[0-5][0-9](?::[0-5][0-9])?", str(clock or "")) and (
            not start or str(clock)[:5] > start[:5]
        ):
            end = day + "T" + str(clock)
    if not end:
        return False
    try:
        return now >= datetime.fromisoformat(end).replace(tzinfo=JST)
    except ValueError:
        return False


def upcoming_online_benefit(event: dict, now):
    """Trim only the display copy; keep source and ticket history intact."""
    if not is_online_benefit(event):
        return event
    days = event_dates(event)
    if not days:
        return event
    rows = [row for row in event.get("schedule") or [] if isinstance(row, dict) and row.get("date")]
    if not rows:
        rows = [{"date": day} for day in days]
    kept = [row for row in rows if not online_benefit_ended(
        event, str(row["date"])[:10], str(row.get("startTime") or event.get("startTime") or ""), now
    )]
    if not kept:
        return None
    if len(kept) == len(rows):
        return event
    kept_days = list(dict.fromkeys(str(row["date"])[:10] for row in kept))
    return dict(event, schedule=kept, eventDate=kept_days[0], eventDates=kept_days,
                eventEndDate=kept_days[-1], eventCount=len(kept),
                startTime=kept[0].get("startTime") or event.get("startTime"))


def visible_event(event: dict, today, now=None) -> bool:
    # The Pia+FC suppression is a raw-row guard. A canonical performance can
    # aggregate official/FC and playguide provenance into one physical show;
    # hiding that entity would remove the performance itself from the calendar.
    if event.get("entityType") != "performance" and is_pia(event) and official_only(event):
        return False
    last = last_event_day(event)
    deadline = parse_day(event.get("applyEnd"))
    deadline_moment = parse_moment(event.get("applyEnd"), end_of_day=True)
    if last and last < today and (not deadline or deadline < today):
        checked = now or datetime.combine(today, datetime.min.time(), tzinfo=JST)
        return bool(public_viewing_archive_url(event, checked)) or any(
            isinstance(offer, dict) and has_archive_purchase(offer, checked)
            for offer in event.get("offers") or [])
    if is_pia(event) and event.get("ticketType") != "現在受付なし" and (
        (deadline and deadline < today) or (now and deadline_moment and deadline_moment < now)
    ):
        return False
    return True


def current_offer_rows(event: dict, now=None) -> list[tuple[dict, str]]:
    now = now or datetime.now(JST)
    result: list[tuple[dict, str]] = []
    last = last_event_day(event)
    offers = [offer for offer in event.get("offers") or [] if isinstance(offer, dict)]
    if last and last < now.date() and any(offer.get("archiveViewEnd") for offer in offers):
        # The past performance is retained as the purchase destination, not as
        # an advertisement for venue admission or other historical offers.
        offers = [offer for offer in offers if has_archive_purchase(offer, now)]
    for raw in offers:
        offer = dict(raw)
        # A notice can accompany a sale but has no independent enrollment.
        if offer.get("applicationDisplayMode") == "notice-only":
            continue
        if str(offer.get("applicationStatus") or "").lower() in {"sold_out", "ended", "closed"}:
            continue
        start = parse_moment(offer.get("applyStart"))
        end = parse_moment(offer.get("applyEnd"), end_of_day=True)
        if (end and offer.get("deadlineVerified") is True
                and offer.get("applyEndExact") == end.strftime("%Y-%m-%dT%H:%M:59")
                and offer.get("applyEnd") == end.strftime("%Y-%m-%dT%H:%M")):
            end = end.replace(second=59, microsecond=999999)
        if end and end < now:
            continue
        state = "受付予定" if start and start > now else "受付中"
        result.append((offer, state))
    return sorted(result, key=lambda item: (
        str(item[0].get("applyEnd") or "9999-12-31"),
        str(item[0].get("applyStart") or ""),
        str(item[0].get("ticketType") or ""),
    ))


def offer_options_html(rows: list[tuple[dict, str]]) -> str:
    if not rows:
        return ""
    parts = ['<div class="ticket-options">']
    for offer, state in rows:
        provider = str(offer.get("provider") or offer.get("ticketProvider") or "official").lower()
        label = PROVIDER_LABELS.get(provider, provider or "公式")
        source_hint = " ".join(str(offer.get(field) or "") for field in (
            "applicationWindowSource", "deadlineSource",
        )).lower()
        source_group = str(offer.get("sourceGroup") or "").strip()
        if "cutiestreet.asobisystem.com" in source_hint:
            source_group = "CUTIE STREET"
        elif "morestar.asobisystem.com" in source_hint:
            source_group = "MORE STAR"
        if source_group and source_group != "KAWAII LAB.合同":
            label = f"{source_group} / {label}"
        start = fmt(offer.get("applyStart"))
        end = fmt(offer.get("applyEnd"))
        period = f"{start}〜{end}" if start != "—" and end != "—" else (
            f"{start}〜" if start != "—" else (f"〜{end}" if end != "—" else "受付期間未取得")
        )
        status_class = "scheduled" if state == "受付予定" else "open"
        url = str(offer.get("url") or next((value for value in offer.get("urls") or [] if value), ""))
        if offer.get("applicationDisplayMode") == "notice-only":
            detail = offer.get("ticketNotice") or "詳細は公式案内をご確認ください。"
            link = (f'<a class="ticket-link detail-only" data-action-mode="detail" href="{esc(url)}" '
                    'target="_blank" rel="noopener">公式案内を確認 →</a>') if url else ""
            parts.append(
                '<div class="ticket-option" data-ticket-notice="true"><span class="ticket-copy">'
                f'<b>{esc(offer.get("ticketType") or "公式案内")}</b><small>{esc(detail)}</small></span>{link}</div>'
            )
            continue
        promoter_info = (provider == "pia" and not offer.get("applyEnd") and offer.get("ticketType") == "一般発売"
                         and url.startswith("https://red-hot.ne.jp/play/detail.php?pid="))
        # The organizer's ticket board URL currently lands on a pre-sale
        # 404. Use its verified schedule until this specific window opens.
        if (state == "受付予定" and url == "https://ticket.tickebo.jp/sn/tgc27ss-ip"
                and offer.get("ticketType") == "ticket board 一般販売（先着）"
                and offer.get("applicationWindowSource") == "https://tgc.girlswalker.com/27ss/ticket/"
                and offer.get("applicationWindowVerified") is True):
            url = offer["applicationWindowSource"]
            promoter_info = True
        action = "発売情報を確認" if promoter_info else "申込先"
        link = (
            f'<a class="ticket-link" data-action-mode="apply" href="{esc(url)}" target="_blank" rel="noopener">{action} →</a>'
            if url else '<span class="ticket-link" aria-disabled="true">リンク未取得</span>'
        )
        parts.append(
            f'<div class="ticket-option" data-sale-status="{esc(offer.get("applicationStatus") or "")}">'
            f'<span class="provider {esc(provider)}">{esc(label)}</span>'
            f'<span class="ticket-copy"><b>{esc(offer.get("ticketType") or "チケット受付")}'
            f'<span class="sale-state {status_class}">{state}</span></b><small>{esc(period)}</small></span>'
            f'{link}</div>'
        )
    parts.append("</div>")
    return "".join(parts)


def artist_appearances_html(event: dict) -> str:
    slots = event.get("artistAppearances")
    if not isinstance(slots, list):
        return ""
    items = [
        f'<li>{esc(slot["group"])} {esc(slot["time"])}（{esc(slot["stage"])}）</li>'
        for slot in slots if isinstance(slot, dict) and all(slot.get(k) for k in ("group", "time", "stage"))
    ]
    if not items:
        return ""
    source = str(event.get("festivalTimetableUrl") or "")
    link = (f'<a href="{esc(source)}" target="_blank" rel="noopener">公式タイムテーブル →</a>'
            if source.startswith("https://") else "")
    return '<div class="special-method"><b>出演時刻（予定）</b><ul class="detail-list">' + "".join(items) + '</ul>' + link + '</div>'


def build_card(event: dict, now=None) -> str:
    now = now or datetime.now(JST)
    online = is_online(event)
    kind = event_kind(event)
    pia = is_pia(event)
    dates = event_dates(event)
    date_text = "・".join(fmt(value) for value in dates) if dates else "未定"
    date_label = "配信日" if online else "開催日"
    if online and event.get("startTime"):
        date_label = "配信日時"
        date_text = f"{date_text} ／ 開始 {event['startTime']}"
    if event.get("festivalDateTimesSourceUrl") and event.get("entityType") != "performance":
        times = " ／ ".join(label + " " + str(event[key]) for key, label in
                            (("openTime", "開場"), ("startTime", "開演"), ("endTime", "終演"))
                            if event.get(key))
        if times:
            date_label = "開催日時"
            date_text += " ／ " + times + "（予定）"
    group = str(event.get("group") or "KAWAII LAB.")
    color = GROUP_VAR.get(group, "--lab")
    url = source_url(event)
    offer_rows = current_offer_rows(event, now)
    synthetic = pia and bool(event.get("applyEnd")) and not event.get("applyStart")
    if offer_rows:
        ticket_text = f"{'受付中' if any(state == '受付中' for _, state in offer_rows) else '受付予定'}（{len(offer_rows)}件）"
        start_text = fmt(offer_rows[0][0].get("applyStart")) if len(offer_rows) == 1 else "各受付欄を確認"
        end_text = fmt(offer_rows[0][0].get("applyEnd")) if len(offer_rows) == 1 else "各受付欄を確認"
    else:
        ticket_text = str(event.get("ticketType") or "未定")
        start_text = "開始日時未取得" if synthetic else fmt(event.get("applyStart"))
        end_text = fmt(event.get("applyEnd"))
    icon = event_icon(event)
    css = "card online-card" if online else ("card release-card" if kind == "release" else ("card benefit-card" if kind == "benefit" else "card"))
    parts = [
        f'<article class="{css}" data-group="{esc(group)}" data-scope="{esc(infer_event_scope(event))}" data-event-id="{esc(event.get("id") or "")}" style="--gc:var({color})">',
        '<span class="scope-badge">外部出演</span>' if infer_event_scope(event) != HOSTED else '',
        f'<h3>{icon} {esc(display_title(event))}</h3>',
        '<div class="meta">',
        f'<div><b>グループ</b>{esc(group)}</div>',
        f'<div><b>{date_label}</b>{esc(date_text)}</div>',
        f'<div><b>会場</b>{venue_html(event, online)}</div>',
        f'<div><b>受付</b>{esc(ticket_text)}</div>',
        f'<div><b>申込開始</b>{esc(start_text)}</div>',
        f'<div><b>申込締切</b>{esc(end_text)}</div>',
        '</div>',
    ]
    parts.append(artist_appearances_html(event))
    if synthetic:
        parts.append('<div class="deadline-note">開始日時は未取得です。カレンダーの帯は今日から締切まで表示しています。</div>')
    if kind in {"benefit", "release"}:
        detail = [
            '<section class="special-info"><h4>参加方法・整理券</h4><div class="special-grid">',
        ]
        if event.get("salesStartTime"):
            detail.append(f'<div><b>会場販売開始</b>{esc(event["salesStartTime"])}</div>')
        if event.get("gatheringTime"):
            detail.append(f'<div><b>集合</b>{esc(event["gatheringTime"])}</div>')
        if event.get("startTime"):
            detail.append(f'<div><b>イベント開始</b>{esc(event["startTime"])}</div>')
        if event.get("ticketName"):
            detail.append(f'<div><b>必要な整理券・参加券</b>{esc(event["ticketName"])}</div>')
        detail.append('</div>')
        if event.get("specialDetailsStatus") == "awaiting-details" and not offer_rows:
            # The release guard may keep a schedule-only record after verified
            # purchase windows are archived. Don't claim its published
            # participation details are still unannounced.
            if event.get("deadlineVerified") is True and event.get("purchaseMethod") and event.get("ticketIssueMethod"):
                reception_note = "現在、掲載中の新規受付はありません。参加方法は下記をご確認ください。"
            else:
                reception_note = "新規受付の詳細は公式発表をご確認ください。"
            detail.append(f'<p class="special-method"><b>受付情報：</b>{reception_note}</p>')
        if event.get("purchaseMethod"):
            detail.append(f'<p class="special-method"><b>参加方法：</b>{esc(event["purchaseMethod"])}</p>')
        if event.get("ticketIssueMethod"):
            detail.append(f'<p class="special-method"><b>発券・付与：</b>{esc(event["ticketIssueMethod"])}</p>')
        if event.get("product"):
            detail.append(f'<p class="special-method"><b>対象商品：</b>{esc(event["product"])}</p>')
        benefits = event.get("ticketBenefits") or []
        if isinstance(benefits, list) and benefits:
            detail.append('<h4>参加券・特典</h4><ul class="detail-list">')
            detail.extend(f'<li>{esc(item)}</li>' for item in benefits if item)
            detail.append('</ul>')
        calls = event.get("numberedCallTimes") or []
        if isinstance(calls, list) and calls:
            detail.append('<h4>整理番号別の集合・呼び出し目安</h4><div class="call-times">')
            for item in calls:
                if not isinstance(item, dict):
                    continue
                numbers = item.get("numbers") or "整理番号"
                time = item.get("time") or "時刻未定"
                detail.append(f'<span class="time-chip">{esc(numbers)}｜{esc(time)}</span>')
            detail.append('</div>')
        event_parts = event.get("parts") or []
        if isinstance(event_parts, list) and event_parts:
            detail.append('<h4>各部の時間・受付</h4><div class="part-times">')
            for item in event_parts:
                if not isinstance(item, dict):
                    continue
                part = esc(item.get("part") or "部")
                content = str(item.get("content") or "").strip()
                start = str(item.get("start") or "—")
                end = str(item.get("end") or "—")
                reception_start = str(item.get("receptionStart") or "—")
                reception_end = str(item.get("receptionEnd") or "—")
                label = (content + "｜" if content else "") + f"{start}〜{end}（受付 {reception_start}〜{reception_end}）"
                detail.append(f'<div class="part-row"><b>{part}</b><span>{esc(label)}</span></div>')
            detail.append('</div>')
        detail.append('</section>')
        parts.extend(detail)
    notice_rows = [(offer, "") for offer in event.get("offers") or []
                   if isinstance(offer, dict) and offer.get("applicationDisplayMode") == "notice-only"]
    if offer_rows or notice_rows:
        parts.append(offer_options_html(offer_rows + notice_rows))
    archive_url = public_viewing_archive_url(event, now or datetime.now(JST))
    if archive_url:
        parts.append(f'<a class="src" href="{esc(archive_url)}" target="_blank" rel="noopener">アーカイブを視聴（配信から1週間） →</a>')
    elif url:
        source_host = (urlsplit(url).hostname or "").lower()
        label = ("チケットぴあを確認 →" if source_host == "pia.jp" or source_host.endswith(".pia.jp")
                 else "SUKISUKIを確認 →" if source_host == "sukisuki-shop.com" or source_host.endswith(".sukisuki-shop.com")
                 else "情報源を確認 →")
        parts.append(f'<a class="src" href="{esc(url)}" target="_blank" rel="noopener">{label}</a>')
    parts.append('</article>')
    return "".join(parts)


def ensure_site_navigation(page: str) -> str:
    if "schedule-site-nav-style" not in page:
        page = page.replace("</style>", SCHEDULE_NAV_STYLE + "\n</style>", 1)
    if 'class="schedule-home-link"' not in page:
        page = page.replace('<header class="head">', '<header class="head">' + SCHEDULE_NAV_HTML, 1)
    return page



def ensure_renewal_design(page: str) -> str:
    """Keep the production visual layer when refreshing the existing schedule."""
    design_link = '<link rel="stylesheet" href="./schedule-renewal.css?v=20261207">'
    heading = '<div class="page-heading"><h1>LIVE &amp; TICKET</h1><p>ライブ・公演・チケット受付情報</p></div>'
    if design_link not in page:
        if page.count("</head>") != 1:
            raise RuntimeError("schedule head is missing or ambiguous")
        page = page.replace("</head>", design_link + "\n</head>", 1)
    if '<body class="schedule-renewal">' not in page:
        if page.count("<body>") != 1:
            raise RuntimeError("schedule body is missing or ambiguous")
        page = page.replace("<body>", '<body class="schedule-renewal">', 1)
    if heading not in page:
        if page.count("<main>") != 1:
            raise RuntimeError("schedule main is missing or ambiguous")
        page = page.replace("<main>", "<main>\n" + heading, 1)
    page = page.replace('<small>慶應義塾大学登録学生団体｜LIVE & TICKET</small>', '<small>慶應義塾大学登録学生団体</small>', 1)
    return page


def ensure_verified_stream_offer_links(page: str) -> str:
    """Do not let the official-domain URL preference replace a PPV checkout."""
    anchor = "function providerUrl(e){"
    prefix = (
        "var verifiedStream=e.applicationWindowSource;"
        "if(e.archiveViewEnd&&e.applicationWindowVerified===true&&e.deadlineVerified===true"
        "&&urls(e).indexOf(verifiedStream)>=0"
        r"&&/^https:\/\/(?:(?:www\.)?(?:mellow-fan\.com|openrec\.tv)\/ppv\/[^/?#]+"
        r"|(?:www\.)?showroom-live\.com\/premium_live\/[^/?#]+\/[^/?#]+)\/?(?:[?#].*)?$/.test(verifiedStream))"
        "return verifiedStream;"
    )
    if page.count(anchor) == 1 and anchor + prefix not in page:
        return page.replace(anchor, anchor + prefix, 1)
    return page


def ensure_verified_venue_member_link(page: str) -> str:
    """Keep the confirmed venue member offer from pointing to unrelated artist FC."""
    anchor = "return verifiedStream;"
    addition = (
        "var venueMember='https://members.k-arena-club.com/sitenews_det.php?id=22263';"
        "if(e.applicationWindowVerified===true&&e.deadlineVerified===true"
        "&&e.applicationWindowSource==='https://members.k-arena-club.com/sitenews_det.php?id=22262'"
        "&&urls(e).indexOf(venueMember)>=0)return venueMember;"
    )
    if page.count(anchor) == 1 and anchor + addition not in page:
        return page.replace(anchor, anchor + addition, 1)
    return page


def ensure_verified_offer_destinations(page: str) -> str:
    """Keep a verified event-specific destination ahead of a generic host match."""
    anchor = "var id=providerId(e),re=id==='pia'?"
    route = (
        "if(e.canonicalRuntimeRole==='offer'&&e.applicationWindowVerified===true){"
        "if(e.id==='cutie-korea-20270123-melon-general'&&e.deadlineVerified===true"
        "&&e.url===e.deadlineSource&&e.url==='https://ticket.melon.com/performance/index.htm?prodId=213705'"
        "&&e.applicationWindowSource==='https://cutiestreet.asobisystem.com/news/detail/86456')return e.url;"
        # The promoter currently links only to the Pia homepage. Prefer a
        # later direct sale URL as soon as it appears on this same offer.
        "if(e.ticketProvider==='pia'&&e.ticketType==='一般発売'&&e.applyStart&&!e.applyEnd"
        "&&e.url===e.applicationWindowSource&&['py28909','py29004'].some(function(pid){"
        "return e.url==='https://red-hot.ne.jp/play/detail.php?pid='+pid;})){"
        "var direct=urls(e).find(function(u){return u.indexOf('https://t.pia.jp/pia/')===0;});"
        "return direct||e.url;}}"
    )
    if page.count(anchor) == 1 and route + anchor not in page:
        return page.replace(anchor, route + anchor, 1)
    return page


def ensure_ticket_flow_loader(page: str) -> str:
    # Keep the direct loader ahead of indirect scripts, including cached pages.
    current = "./ticket-flow.js?v=20270101-tgc-phases"
    for old in ("20270101-sale-destinations", "20270101-closed-rounds", "20270101-general-history", "20261103-general-sale-dedupe", "20261231-annual-source", "20270101-verified-flow", "20270101-verified-window", "20270101-phase-aliases"):
        page = page.replace("./ticket-flow.js?v=" + old, current)
    if 'data-ticket-flow' not in page:
        page = page.replace('</body>', f'<script src="{current}" data-ticket-flow defer></script>\n</body>', 1)
    return page


def main() -> int:
    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    page = PAGE_PATH.read_text(encoding="utf-8")

    if 'id="snapshot-data"' not in page:
        print("schedule.html has no snapshot-data block yet; leaving page untouched")
        return 0

    page = ensure_site_navigation(page)
    page = ensure_renewal_design(page)
    page = ensure_verified_stream_offer_links(page)
    page = ensure_verified_venue_member_link(page)
    page = ensure_verified_offer_destinations(page)
    page = ensure_venue_link_guard(page)
    if 'href="./train-status.css?v=20260914-event"' not in page:
        page = page.replace("<style>", '<link rel="stylesheet" href="./train-status.css?v=20260914-event">\n<style>', 1)
    page = re.sub(r'<script src="\./train-status\.js(?:\?v=[^"]*)?"></script>\s*', "", page)
    page = page.replace("</body>", '<script src="./train-status.js?v=202610252200-event"></script>\n</body>', 1)

    page = ensure_ticket_flow_loader(page)

    now = datetime.now(JST)
    today = now.date()
    # The public club calendar covers the five primary groups and joint shows;
    # MATES-only events are intentionally outside its editorial scope.
    events = [dict(x) for x in payload.get("events", [])
              if isinstance(x, dict) and x.get("group") != "KAWAII LAB. MATES"]
    visible = [display for event in events if (display := upcoming_online_benefit(event, now)) is not None
               and visible_event(display, today, now)]
    visible.sort(key=lambda event: min([parse_day(x) for x in event_dates(event) if parse_day(x)] or [today]))
    default_visible = [event for event in visible if infer_event_scope(event) == HOSTED]

    snapshot = json.dumps({"updatedAt": payload.get("updatedAt"), "events": visible}, ensure_ascii=False, separators=(",", ":"))
    snapshot = snapshot.replace("</", "<\\/")
    page = re.sub(
        r'(<script id="snapshot-data" type="application/json">).*?(</script>)',
        lambda m: m.group(1) + snapshot + m.group(2),
        page,
        count=1,
        flags=re.S,
    )

    cards = "\n".join(build_card(event, now) for event in default_visible)
    page = re.sub(
        r'(<div class="cards" id="cards">).*?(</div>\s*<script id="snapshot-data")',
        lambda m: m.group(1) + "\n" + cards + "\n" + m.group(2),
        page,
        count=1,
        flags=re.S,
    )

    days_since_sunday = (today.weekday() + 1) % 7
    grid_end = today - timedelta(days=days_since_sunday) + timedelta(days=34)
    page = re.sub(r'<div id="range">.*?</div>', f'<div id="range">{today.month}/{today.day}〜{grid_end.month}/{grid_end.day}（5週間）</div>', page, count=1)
    page = re.sub(r'<div class="summary" id="summary">.*?</div>', f'<div class="summary" id="summary">{len(default_visible)}イベントを掲載中（KAWAII LAB.主催のみ）</div>', page, count=1, flags=re.S)

    PAGE_PATH.write_text(page, encoding="utf-8")
    print(f"Built layout-safe schedule snapshot: {len(default_visible)} hosted / {len(visible)} total ({payload.get('updatedAt') or ''})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

