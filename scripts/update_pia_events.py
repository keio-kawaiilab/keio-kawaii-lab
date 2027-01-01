#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit

import requests
from bs4 import BeautifulSoup

from apply_known_schedule_corrections import ANNX_EARLY_PIA

DATA_PATH = Path("data/live-events.json")
PIA_BASE = "https://t.pia.jp"
ARTIST_URLS = {
    "FRUITS ZIPPER": "https://t.pia.jp/pia/artist/artists.do?artistsCd=M4140001",
    "CANDY TUNE": "https://t.pia.jp/pia/artist/artists.do?artistsCd=N1260021",
    "SWEET STEADY": "https://t.pia.jp/pia/artist/artists.do?artistsCd=O1150071",
    "CUTIE STREET": "https://t.pia.jp/pia/artist/artists.do?artistsCd=O7260002",
    "MORE STAR": "https://t.pia.jp/pia/artist/artists.do?artistsCd=PC180040",
}

# Artist pages occasionally omit or defer individual bundle links. Keep high-confidence
# public event bundles as seeds, then merge them with the normal discovery result.
DISASTER_RELIEF_BUNDLE = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791"
DISASTER_RELIEF_TITLE = "災害支援基金コンサート"
# 2/4 is listed under the solo artist, not reliably on the group's Pia page.
# HOT STUFF py29027 links here via w.pia.jp/t/sakuraiyui-t/.
SAKURAI_SOLO_PIA = "https://t.pia.jp/pia/event/event.do?eventCd=2691027"
SAKURAI_SOLO_TITLE = "櫻井優衣 2nd ソロコンサート"
ANNX_YOKOHAMA_PIA = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2670825"
ANNX_YOKOHAMA_TITLE = "FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ"
OKUDA_BIRTHDAY_PIA = "https://t.pia.jp/pia/event/event.do?eventCd=2643526"
OKUDA_BIRTHDAY_TITLE = "SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027"
OTOI_BIRTHDAY_PIA = "https://t.pia.jp/pia/event/event.do?eventCd=2643527"
OTOI_BIRTHDAY_TITLE = "SWEET STEADY 音井結衣 BIRTHDAY LIVE 2027"
SWEET_BUDOKAN_PIA = "https://t.pia.jp/pia/event/event.do?eventCd=2640601"
SWEET_BUDOKAN_TITLE = "SWEET STEADY 3rd ANNIVERSARY LIVE"
SAKINA_BIRTHDAY_PIA = "https://t.pia.jp/pia/event/event.do?eventCd=2690200"
SAKINA_BIRTHDAY_TITLE = "SWEET STEADY 山内咲奈 BIRTHDAY LIVE 2027"
SEEDED_EVENT_PAGES = {
    "SWEET STEADY": [
        (OKUDA_BIRTHDAY_PIA, OKUDA_BIRTHDAY_TITLE),
        (OTOI_BIRTHDAY_PIA, OTOI_BIRTHDAY_TITLE),
        (SWEET_BUDOKAN_PIA, SWEET_BUDOKAN_TITLE),
        (SAKINA_BIRTHDAY_PIA, SAKINA_BIRTHDAY_TITLE),
        ("https://t.pia.jp/pia/event/event.do?eventCd=2638738", "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026"),
        ("https://t.pia.jp/pia/event/event.do?eventBundleCd=b2670866", "SWEET STEADY 単独公演 お花見会"),
    ],
    "CUTIE STREET": [("https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669981", "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-")],
    "CANDY TUNE": [
        ("https://t.pia.jp/pia/event/event.do?eventCd=2691045", "CANDY TUNE 4th ANNIVERSARY LIVE 2027"),
        ("https://t.pia.jp/pia/event/event.do?eventCd=2643878", "AGESTOCK2027 in 国立代々木競技場 第一体育館 supported by TGC CAMPUS"),
        ("https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669827", "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -"),
        ("https://t.pia.jp/pia/event/event.do?eventCd=2628180", "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -"),
    ],
    "FRUITS ZIPPER": [
        (SAKURAI_SOLO_PIA, SAKURAI_SOLO_TITLE),
        (ANNX_YOKOHAMA_PIA, ANNX_YOKOHAMA_TITLE),
        # One seed for the joint show; the other day has none of our acts.
        (DISASTER_RELIEF_BUNDLE, DISASTER_RELIEF_TITLE),
        ("https://t.pia.jp/pia/event/event.do?eventCd=2639364", "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026"),
        ("https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669209", "FRUITS ZIPPER"),
        (
            "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028",
            "KAWAII LAB. 5th ANNIVERSARY TOUR",
        ),
    ],
    "MORE STAR": [
        (
            "https://t.pia.jp/pia/event/event.do?eventCd=2643345",
            "MORE STAR 1st ANNIVERSARY LIVE",
        ),
    ],
}

VERIFIED_EVENT_PAGE_OVERRIDES = {
    "2691045": {
        "title": "CANDY TUNE 4th ANNIVERSARY LIVE 2027",
        "detailOffers": {
            # Official CANDY TUNE X announced this Pia premium draw.
            # The exact detail page separately identifies both performances,
            # the complete acceptance period and result announcement.
            "24656": {
                "ticketType": "いち早プレリザーブ", "applyStart": "2026-12-26T12:00",
                "applyEnd": "2027-01-24T23:59", "resultDate": "2027-01-29T20:00",
                "windowEvidenceUrl": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=24656",
                "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "b2670825": {
        "title": ANNX_YOKOHAMA_TITLE,
        "detailOffers": {
            # Pia's bundle and the broadcaster independently give the same
            # window (the broadcaster writes 12/7 24:00–12/21 25:00).
            "46654": {
                "ticketType": "最終先行", "applyStart": "2026-12-08T00:00",
                "applyEnd": "2026-12-22T01:00", "windowEvidenceUrl": ANNX_YOKOHAMA_PIA,
                "preferredDetailUrl": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=46654&bundleCd=b2670825",
                "resultDate": "2026-12-25T18:00", "resultDeliveryNotice": "18:00頃から順次",
            },
            "36115": {
                "verifiedDetail": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=36115",
                "verifiedDay": "2027-01-23",
                "ticketType": "3次先行", "applyStart": "2026-11-10T00:00",
                "applyEnd": "2026-11-24T01:00", "resultDate": "2026-11-27T18:00",
                "resultDeliveryNotice": "18:00頃から順次",
            },
        },
    },
    "2640601": {
        "title": SWEET_BUDOKAN_TITLE,
        "detailOffers": {
            # Pia's exact detail and the official anniversary feature agree.
            "25190": {
                "verifiedDetail": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=25190",
                "verifiedDay": "2027-03-04",
                "ticketType": "2次プレリザーブ", "applyStart": "2026-12-28T18:00",
                "applyEnd": "2027-01-12T23:59", "windowEvidenceUrl": SWEET_BUDOKAN_PIA,
                "resultDate": "2027-01-15T20:00", "resultDeliveryNotice": "20:00頃から順次",
            },
            "53546": {
                "verifiedDetail": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546",
                "verifiedDay": "2027-03-04",
                "ticketType": "プレリザーブ", "applyStart": "2026-12-12T18:00",
                "applyEnd": "2026-12-21T23:59", "windowEvidenceUrl": SWEET_BUDOKAN_PIA,
                "resultDate": "2026-12-24T20:00", "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "2690200": {
        "title": SAKINA_BIRTHDAY_TITLE,
        "detailOffers": {
            # The artist's public post links to this event page; only its
            # exact seller lot supplies the opening time and results notice.
            "49183": {
                "verifiedDetail": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=49183",
                "verifiedDay": "2027-02-28",
                "ticketType": "プレリザーブ", "applyStart": "2026-12-13T12:00",
                "applyEnd": "2026-12-17T23:59", "resultDate": "2026-12-23T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "2643526": {
        "title": OKUDA_BIRTHDAY_TITLE,
        "detailOffers": {
            "42817": {
                "ticketType": "プレリザーブ", "applyStart": "2026-11-22T12:00",
                "applyEnd": "2026-11-30T23:59", "resultDate": "2026-12-04T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
            "46031": {
                "ticketType": "プレリザーブ2次", "applyStart": "2026-12-05T12:00",
                "applyEnd": "2026-12-09T23:59", "resultDate": "2026-12-12T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "2643527": {
        "title": OTOI_BIRTHDAY_TITLE,
        "detailOffers": {
            "42825": {
                "ticketType": "プレリザーブ", "applyStart": "2026-11-24T12:00",
                "applyEnd": "2026-12-01T23:59", "resultDate": "2026-12-05T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
            "46076": {
                "ticketType": "プレリザーブ2次", "applyStart": "2026-12-06T12:00",
                "applyEnd": "2026-12-14T23:59", "resultDate": "2026-12-18T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "b2672028": {
        "title": "KAWAII LAB. 5th ANNIVERSARY TOUR",
        "detailOffers": {
            "38202": {
                "ticketType": "プレイガイド最速先行", "applyStart": "2026-11-19T12:00",
                "applyEnd": "2026-11-29T23:59", "resultDate": "2026-12-04T18:00",
            },
            "44981": {
                "ticketType": "プレリザーブ", "applyStart": "2026-12-02T12:00",
                "applyEnd": "2026-12-17T23:59", "resultDate": "2026-12-24T18:00",
            },
            "58655": {
                "ticketType": "2次プレリザーブ", "applyStart": "2026-12-21T12:00",
                "applyEnd": "2027-01-05T23:59", "resultDate": "2027-01-13T18:00",
                "windowEvidenceUrl": "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028",
                "resultDeliveryNotice": "18:00頃から順次",
            },
        },
    },
    "2639364": {
        "title": "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026",
        "detailOffers": {
            "39527": {
                "ticketType": "プレリザーブ", "applyStart": "2026-11-21T12:00",
                "applyEnd": "2026-11-29T23:59", "resultDate": "2026-12-04T20:00",
                "resultDeliveryNotice": "20:00頃から順次",
            },
        },
    },
    "2643345": {
        "title": "MORE STAR 1st ANNIVERSARY LIVE",
        "detailOffers": {
            "46878": {
                "ticketType": "プレイガイド最速先行", "applyStart": "2026-11-28T18:00",
                "applyEnd": "2026-12-01T23:59", "resultDate": "2026-12-03T18:00",
                "resultDeliveryNotice": "18:00頃から順次",
            },
        },
    },
}

SALE_HINTS = (
    "当日引換券発売", "当日引換券販売", "一般発売", "一般販売", "プレリザーブ", "プレイガイド", "プリセール",
    "先行", "発売前", "販売期間中", "抽選受付中", "ぴあNICOS",
    "まもなく抽選受付", "近日抽選受付", "まもなく受付", "まもなく発売", "本日発売初日",
)
ACTIVE_HINTS = ("抽選受付中", "販売期間中", "受付中", "本日発売初日")
UPCOMING_HINTS = ("発売前", "まもなく抽選受付", "近日抽選受付", "まもなく受付", "まもなく発売")
ENDED_HINTS = (
    "抽選受付終了", "販売終了", "予定枚数終了",
    "抽選結果発表前", "抽選結果発表中", "抽選結果発表済",
)
STATUS_HINTS = (*ACTIVE_HINTS, *UPCOMING_HINTS, *ENDED_HINTS)

DATE_RE = re.compile(
    r"(20\d{2})/(\d{1,2})/(\d{1,2})"
    r"(?:\([^)]*\))?"
    r"(?:\s*昼?\s*(\d{1,2}):(\d{2}))?"
)


def norm(value: object) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value or ""))).strip()


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def verified_event_page_override(url: str) -> dict | None:
    normalized = canonical_url(url)
    parts = urlsplit(normalized)
    if (parts.hostname == "t.pia.jp" and parts.path == "/pia/event/event.do"
            and parse_qs(parts.query).get("eventCd") == ["2691027"]):
        return {
            "title": SAKURAI_SOLO_TITLE, "performanceDay": "2027-02-04",
            "detailOffers": {
                "13793": {
                    "ticketType": "プレイガイド最速先行（抽選）",
                    "applyStart": "2026-12-25T12:00", "applyEnd": "2027-01-06T23:59",
                    "resultDate": "2027-01-14T20:00", "resultDeliveryNotice": "20:00頃から順次",
                    "windowEvidenceUrl": SAKURAI_SOLO_PIA,
                    "verifiedDetail": "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=13793",
                },
            },
        }
    if (parts.hostname == "t.pia.jp" and parts.path == "/pia/event/event.do"
            and parse_qs(parts.query).get("eventBundleCd") == ["b2671791"]):
        # The quoted English subtitle alone loses the Japanese event identity.
        # The two days share an event code but have distinct sale codes.
        return {
            "title": DISASTER_RELIEF_TITLE, "performanceDay": "2027-01-19",
            "detailOffers": {
                ("2640190", "005"): {
                    "ticketType": "3次特別受付（1/19公演・先着）",
                    "applyStart": "2026-12-23T18:00", "applyEnd": "2027-01-04T23:59",
                    "windowEvidenceUrl": DISASTER_RELIEF_BUNDLE,
                },
            },
        }
    for event_id, override in VERIFIED_EVENT_PAGE_OVERRIDES.items():
        if f"eventBundleCd={event_id}" in normalized or f"eventCd={event_id}" in normalized:
            return dict(override)
    return None


def verified_offer_override(event_override: dict | None, url: str) -> dict | None:
    if not event_override:
        return None
    by_lot = event_override.get("detailOffers")
    if by_lot is None:
        return event_override
    parts = urlsplit(url)
    if parts.hostname != "t.pia.jp" or parts.path != "/pia/ticketInformation.do":
        return None
    params = parse_qs(parts.query)
    lot_ids = params.get("lotRlsCd", [])
    event_codes, sale_codes = params.get("eventCd", []), params.get("rlsCd", [])
    if not lot_ids and len(event_codes) == len(sale_codes) == 1:
        return by_lot.get((event_codes[0], sale_codes[0]))
    return by_lot.get(lot_ids[0]) if len(lot_ids) == 1 else None


def verified_bundle_window(event: dict) -> dict | None:
    """Accept only a reviewed bundle window for this exact sale-detail URL."""
    # Pia keeps only the opening and 販売終了 on the archived detail. Use
    # the organizer's two dated notices only for this exact closed 1/19 lot.
    evidence = "https://hearts-as-one.jp/news/67/"
    if (event.get("url") == "https://w.pia.jp/t/cc2027-soluna/"
            and event.get("eventDate") == "2027-01-19"
            and event.get("applicationStatus") in {"ended", "closed", "sold_out"}
            and {evidence, "https://hearts-as-one.jp/news/77/",
                 "https://t.pia.jp/pia/ticketInformation.do?eventCd=2690954&rlsCd=002"}
            .issubset(event.get("urls") or [])):
        return {"applyStart": "2026-12-12T10:00", "applyEnd": "2026-12-20T23:59",
                "windowEvidenceUrl": evidence}
    for source in event.get("urls") or ():
        override = verified_event_page_override(str(source))
        match = verified_offer_override(override, str(event.get("url") or ""))
        if match and match.get("windowEvidenceUrl") == source:
            return match
    return None


def to_iso(match: re.Match) -> str:
    year, month, day, hour, minute = match.groups()
    base = f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return base if hour is None else f"{base}T{int(hour):02d}:{int(minute or 0):02d}"


def stable_id(*parts: object) -> str:
    raw = "\x1f".join(str(x or "") for x in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def ticket_type(text: str) -> str:
    text = norm(text)
    patterns = (
        (r"当日引換券(?:発売|販売)", "当日引換券"),
        (r"3次プレリザーブ", "3次プレリザーブ"),
        (r"2次プレリザーブ", "2次プレリザーブ"),
        (r"プレリザーブ2次", "2次プレリザーブ"),
        (r"いち早プレリザーブ", "いち早プレリザーブ"),
        (r"プレリザーブ", "プレリザーブ"),
        (r"プレイガイド最速(?:先行)?", "プレイガイド最速先行"),
        (r"最速プレイガイド(?:先行)?", "プレイガイド最速先行"),
        (r"ぴあNICOSカード限定", "ぴあNICOSカード限定先行"),
        (r"プレミアム", "ぴあプレミアム先行"),
        (r"一般発売|一般販売", "一般発売"),
        (r"先行", "ぴあ先行"),
    )
    for pattern, label in patterns:
        if re.search(pattern, text, re.I):
            return label
    return "チケットぴあ受付"


def extract_live_title(page_text: str, fallback: str) -> str:
    fallback = norm(fallback)
    head = page_text[:3600]
    quoted = re.findall(r"「([^」]{3,140})」", head)
    # Pia includes links to its streaming service in the bundle header even
    # for in-person shows. Do not let that navigation label replace a tour.
    bad_ui = re.compile(
        r"行きたい|アラート|お気に入り|通知|入場券|特典|チケット|メール|^PIA LIVE STREAM$",
        re.IGNORECASE,
    )

    if any(word.lower() in fallback.lower() for word in ("live", "tour", "session", "fest")) or any(
        word in fallback for word in ("フェス", "生誕", "祭")
    ):
        preferred_fallback = fallback
    else:
        preferred_fallback = ""

    for value in quoted:
        value = norm(value)
        if bad_ui.search(value):
            continue
        if any(word.lower() in value.lower() for word in ("live", "tour", "session", "fest")) or any(
            word in value for word in ("フェス", "祭", "生誕", "公演")
        ):
            return value
    if preferred_fallback:
        return preferred_fallback
    for value in quoted:
        value = norm(value)
        if not bad_ui.search(value):
            return value
    return fallback


def context_for_detail(anchor) -> str:
    own = norm(anchor.get_text(" ", strip=True))
    if any(hint in own for hint in SALE_HINTS) and DATE_RE.search(own):
        return own

    node = anchor
    best = own
    for _ in range(8):
        node = getattr(node, "parent", None)
        if node is None:
            break
        text = norm(node.get_text(" ", strip=True))
        if any(hint in text for hint in SALE_HINTS) and DATE_RE.search(text):
            best = text
            if len(text) <= 1200:
                return text
    return best


def availability_status(context: str) -> str | None:
    if any(hint in context for hint in ACTIVE_HINTS):
        return "open"
    if any(hint in context for hint in UPCOMING_HINTS):
        return "upcoming"
    if any(hint in context for hint in ENDED_HINTS):
        return None
    return None


def event_window(context: str) -> tuple[str | None, str | None]:
    status_positions = [context.find(h) for h in STATUS_HINTS if context.find(h) >= 0]
    before_status = context[:min(status_positions)] if status_positions else context
    matches = list(DATE_RE.finditer(before_status))
    if not matches:
        return None, None
    start = to_iso(matches[0])[:10]
    end = None
    if len(matches) >= 2:
        between = before_status[matches[0].end():matches[1].start()]
        if re.search(r"[～〜~-]", between):
            end = to_iso(matches[1])[:10]
    return start, end


def _range_from_tail(tail: str) -> tuple[str | None, str | None]:
    matches = list(DATE_RE.finditer(tail))
    if not matches:
        return None, None
    first = to_iso(matches[0])
    if len(matches) >= 2:
        between = tail[matches[0].end():matches[1].start()]
        if re.search(r"[～〜~-]", between):
            return first, to_iso(matches[1])
    return first, None


RESULT_SECTION_RE = re.compile(
    r"抽選結果発表|結果発表|当落発表|当選発表"
)


def before_result_section(text: str) -> str:
    # Pia lottery pages can put the result timestamp immediately after the
    # application period. It is never evidence for an application deadline.
    return RESULT_SECTION_RE.split(text, maxsplit=1)[0]


def sale_window(context: str) -> tuple[str | None, str | None]:
    context = before_result_section(context)
    for token in ("まもなく抽選受付", "近日抽選受付", "まもなく受付", "まもなく発売"):
        pos = context.find(token)
        if pos >= 0:
            start, end = _range_from_tail(context[pos:pos + 320])
            return start, end

    if "発売前" in context:
        pos = context.find("発売前")
        match = DATE_RE.search(context[pos:pos + 220])
        return (to_iso(match) if match else None), None

    for token in ("抽選受付中", "販売期間中", "受付中", "本日発売初日"):
        pos = context.find(token)
        if pos < 0:
            continue
        tail = context[pos:pos + 280]
        matches = list(DATE_RE.finditer(tail))
        if matches:
            return None, to_iso(matches[-1])

    return None, None


def detail_sale_window_from_text(value: str) -> tuple[str | None, str | None]:
    text = before_result_section(norm(value))

    # Prefer an explicitly labeled two-ended application window over status
    # snippets. The snippets may show a deadline before a separate opening.
    for token in ("受付期間", "申込期間", "販売期間", "発売期間"):
        for label in re.finditer(token, text):
            tail = text[label.end():label.end() + 520].lstrip(" :")
            first = DATE_RE.match(tail)
            if not first or first.group(4) is None:
                continue
            separator = re.match(r"\s*[~〜～–—-]\s*", tail[first.end():])
            second = DATE_RE.match(tail, first.end() + separator.end()) if separator else None
            if second and second.group(4) is not None:
                start, end = to_iso(first), to_iso(second)
                if start <= end:
                    return start, end

    first_day = text.find("本日発売初日")
    if first_day >= 0:
        # The list only shows the deadline; the detail spells out the opening
        # immediately after it. Never use a later performance/calendar date.
        sale_head = text[first_day + len("本日発売初日"):first_day + 220]
        end_part, label, start_part = sale_head.partition("発売開始")
        ends = list(DATE_RE.finditer(end_part))
        start_match = DATE_RE.search(start_part) if label else None
        if (ends and ends[-1].group(4) is not None
                and start_match and start_match.group(4) is not None):
            start, end = to_iso(start_match), to_iso(ends[-1])
            if start <= end:
                return start, end

    # Current Pia detail pages put the deadline before the opening time:
    #   販売期間中 ～2026/11/9(月) 23:59 発売開始 2026/10/3(土) 10:00～
    # Treating the first date as the start reverses the window and can make a
    # valid provider offer disappear during publication.
    for status_token in ("販売期間中", "受付期間中", "抽選受付中"):
        pos = text.find(status_token)
        if pos < 0:
            continue
        tail = text[pos:pos + 700]
        # When the status itself shows a tilde-prefixed deadline, its
        # explicit timestamp is authoritative. Later shipping/service
        # suspension dates and issuance notices are not sale endpoints.
        status_head = tail[len(status_token):].lstrip()
        tilde = re.match(r"[~〜～]\s*", status_head)
        explicit_end = DATE_RE.match(status_head, tilde.end()) if tilde else None
        explicit_start_label = re.search(r"発売開始\s*", status_head[:180])
        explicit_start = (DATE_RE.match(status_head, explicit_start_label.end())
                          if explicit_start_label else None)
        if (explicit_end and explicit_end.group(4) is not None
                and explicit_start and explicit_start.group(4) is not None):
            start, end = to_iso(explicit_start), to_iso(explicit_end)
            if start <= end:
                return start, end
        date_matches = list(DATE_RE.finditer(tail[len(status_token):]))
        start_pos = tail.find("発売開始")
        start_match = DATE_RE.search(tail[start_pos + len("発売開始"):]) if start_pos >= 0 else None
        start = to_iso(start_match) if start_match else None
        # Pia has emitted both ``deadline -> 発売開始 start`` and
        # ``発売開始 start -> deadline`` text orders.  The explicit
        # 発売開始 date is the start; the other dated endpoint is the
        # deadline regardless of its position.
        candidates = [to_iso(match) for match in date_matches]
        deadline = next((value for value in reversed(candidates) if value != start), None)
        if deadline is None and not start and candidates:
            deadline = candidates[-1]
        if start or deadline:
            return start, deadline

    for token in ("受付期間", "申込期間", "販売期間", "発売期間", "抽選受付期間"):
        pos = text.find(token)
        if pos < 0:
            continue
        start, end = _range_from_tail(text[pos:pos + 520])
        # A lone date after a generic period heading is ambiguous: on current
        # Pia pages it can be either the opening time or the deadline.  Keep
        # the more reliable list-page value unless the detail page exposes an
        # explicit two-ended range.
        if start and end:
            return start, end
    return None, None


def detail_sale_window(session: requests.Session, detail_url: str) -> tuple[str | None, str | None]:
    try:
        response = session.get(detail_url, timeout=8)
        response.raise_for_status()
    except Exception:
        return None, None

    text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)
    return detail_sale_window_from_text(text)


def official_schedule(existing: list[dict], group: str, title: str, start: str, end: str | None) -> list[dict]:
    from resolve_source_priority import canonical_title

    probe = {"group": group, "title": title, "eventDate": start}
    wanted = canonical_title(probe)
    if not wanted:
        return []
    finish = end or start
    candidates: list[dict] = []
    for event in existing:
        if event.get("group") != group or event.get("sourceType") == "pia":
            continue
        candidate_title = canonical_title(event)
        if not candidate_title or not (
            candidate_title == wanted or candidate_title in wanted or wanted in candidate_title
        ):
            continue
        schedule = event.get("schedule")
        if isinstance(schedule, list):
            for item in schedule:
                if not isinstance(item, dict):
                    continue
                day = str(item.get("date") or "")[:10]
                if start <= day <= finish:
                    candidates.append({
                        "date": day,
                        "venue": item.get("venue"),
                        "openTime": item.get("openTime") or event.get("openTime"),
                        "startTime": item.get("startTime") or event.get("startTime"),
                    })
        elif event.get("eventDate"):
            day = str(event.get("eventDate"))[:10]
            if start <= day <= finish:
                candidates.append({
                    "date": day,
                    "venue": event.get("venue"),
                    "openTime": event.get("openTime"),
                    "startTime": event.get("startTime"),
                })

    by_day: dict[str, dict] = {}
    for item in sorted(candidates, key=lambda x: x["date"]):
        current = by_day.setdefault(item["date"], {"date": item["date"]})
        for field in ("venue", "openTime", "startTime"):
            if item.get(field) and not current.get(field):
                current[field] = item[field]
    return list(by_day.values())


def candidate_anchors(soup: BeautifulSoup):
    result = []
    seen = set()
    for anchor in soup.find_all("a", href=True):
        text = norm(anchor.get_text(" ", strip=True))
        context = context_for_detail(anchor)
        if not DATE_RE.search(context):
            continue
        if not any(hint in context for hint in SALE_HINTS):
            continue
        if "詳細" not in text and "ticketInformation.do" not in str(anchor.get("href") or ""):
            continue
        marker = (str(anchor.get("href") or ""), context[:500])
        if marker in seen:
            continue
        seen.add(marker)
        result.append(anchor)
    return result


def parse_event_page(
    session: requests.Session,
    group: str,
    event_url: str,
    fallback_title: str,
    existing: list[dict],
    today,
) -> list[dict]:
    response = session.get(event_url, timeout=25)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    page_text = norm(soup.get_text(" ", strip=True))
    verified_override = verified_event_page_override(event_url)
    live_title = (
        verified_override["title"]
        if verified_override
        else extract_live_title(page_text, fallback_title)
    )
    out: list[dict] = []
    seen = set()
    detail_windows: dict[str, tuple[str | None, str | None]] = {}

    for anchor in candidate_anchors(soup):
        context = context_for_detail(anchor)
        href = canonical_url(urljoin(event_url, str(anchor.get("href") or "")))
        offer_override = verified_offer_override(verified_override, href)
        if (href in ANNX_EARLY_PIA and group == "FRUITS ZIPPER"
                and canonical_url(event_url) == ANNX_YOKOHAMA_PIA):
            day, last = event_window(context)
            if day == "2027-01-23" and (not last or last == day):
                offer_override = dict(ANNX_EARLY_PIA[href], verifiedDetail=href, verifiedDay=day)
        application_status = availability_status(context)
        if (application_status is None and offer_override and verified_override.get("detailOffers")
                and any(hint in context for hint in ENDED_HINTS)):
            application_status = "ended"
        if application_status is None:
            continue

        start, end = event_window(context)
        target_day = (verified_override or {}).get("performanceDay")
        if target_day and (start != target_day or (end and end != target_day)):
            continue
        if not start:
            continue
        try:
            if datetime.strptime(end or start, "%Y-%m-%d").date() < today:
                continue
        except ValueError:
            continue

        kind = ticket_type(context)
        apply_start, apply_end = sale_window(context)

        detail_start, detail_end = (None, None)
        if href and (apply_start is None or apply_end is None) and not offer_override:
            if href not in detail_windows:
                detail_windows[href] = detail_sale_window(session, href)
            detail_start, detail_end = detail_windows[href]
        apply_start = detail_start or apply_start
        apply_end = detail_end or apply_end

        # This exact public event bundle was cross-checked against the
        # organizer announcement and Pia's listing. Avoid mistaking unrelated
        # detail-page UI dates (for example result/display deadlines) for the
        # application window.
        if offer_override:
            kind = offer_override["ticketType"]
            apply_start = offer_override["applyStart"]
            apply_end = offer_override["applyEnd"]

        schedule = official_schedule(existing, group, live_title, start, end)
        if not schedule:
            schedule = [{"date": start, "venue": None}]
            if end and end != start:
                schedule.append({"date": end, "venue": None})

        event_dates = [x["date"] for x in schedule]
        venues = [x.get("venue") for x in schedule if x.get("venue")]
        venue = (
            venues[0]
            if len(set(venues)) == 1 and venues
            else (f"複数会場（全{len(event_dates)}公演）" if len(event_dates) > 1 else None)
        )

        key = (kind, tuple(event_dates), apply_start, apply_end, href)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "id": stable_id("pia", group, live_title, kind, *event_dates, apply_start, apply_end, href),
            "group": group,
            "title": live_title,
            "ticketType": kind,
            "applyStart": apply_start,
            "applyEnd": apply_end,
            "resultDate": offer_override.get("resultDate") if offer_override else None,
            **({"resultDateSource": href, "resultDeliveryNotice": offer_override["resultDeliveryNotice"]}
               if offer_override and offer_override.get("resultDeliveryNotice") else {}),
            "paymentEnd": None,
            "eventDate": event_dates[0],
            "eventEndDate": event_dates[-1] if len(event_dates) > 1 else None,
            "eventDates": event_dates if len(event_dates) > 1 else None,
            "schedule": schedule if len(schedule) > 1 else None,
            "eventCount": len(event_dates) if len(event_dates) > 1 else None,
            "venue": venue,
            "openTime": schedule[0].get("openTime") if len(schedule) == 1 else None,
            "startTime": schedule[0].get("startTime") if len(schedule) == 1 else None,
            "url": href or event_url,
            "urls": [href or event_url, event_url] if href and href != event_url else [event_url],
            "sourceType": "pia",
            "sourcePublishedAt": None,
            "applicationStatus": application_status,
            # The independent history job does not run the hardener.
            # Preserve only this reviewed detail's evidence; never promote
            # dates inferred from an artist index or another lottery.
            **({"applicationWindowVerified": True, "deadlineVerified": True,
                "applicationWindowSource": href, "deadlineSource": href}
               if offer_override and href and offer_override.get("verifiedDetail") == href
               and (not offer_override.get("verifiedDay") or event_dates == [offer_override["verifiedDay"]])
               else {}),
        })
    return out


def discover_event_pages(session: requests.Session, group: str, artist_url: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {
        canonical_url(url): fallback for url, fallback in SEEDED_EVENT_PAGES.get(group, [])
    }
    response = session.get(artist_url, timeout=25)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href") or "")
        if "/pia/event/event.do" not in href:
            continue
        url = canonical_url(urljoin(artist_url, href))
        heading = anchor.find_previous(["h2", "h3", "h4"])
        fallback = norm(
            heading.get_text(" ", strip=True)
            if heading
            else anchor.get_text(" ", strip=True)
        )
        seeded_fallback = found.get(url)
        if seeded_fallback and len(seeded_fallback) > len(fallback):
            found[url] = seeded_fallback
        else:
            found[url] = fallback or seeded_fallback or group
    return list(found.items())


def linked_pia_event_pages(existing: list[dict], today) -> dict[str, list[tuple[str, str]]]:
    """Follow explicit Pia event links on incomplete upcoming promoter offers.

    Artist index pages omit some member solo shows. Look at already-linked
    exact event pages first; do not crawl provider home pages or fan links.
    The bounded list keeps the scheduled collector within its time budget.
    """
    out: dict[str, list[tuple[str, str]]] = {}
    seen: set[str] = set()
    for event in sorted(existing, key=lambda row: str(row.get("eventDate") or "")):
        group = str(event.get("group") or "")
        day = str(event.get("eventDate") or "")[:10]
        title = norm(event.get("eventTitle") or event.get("title"))
        if (group not in ARTIST_URLS or not day or day < today.isoformat() or not title
                or event.get("sourceChannel") != "promoter-general-sale"
                or event.get("ticketProvider") != "pia" or "一般" not in str(event.get("ticketType") or "")
                or not event.get("applyStart") or event.get("applyEnd")
                or event.get("soldOutObserved") or event.get("applicationStatus") in {"ended", "closed", "sold_out"}):
            continue
        for value in [event.get("url"), *(event.get("urls") or [])]:
            url = canonical_url(str(value or ""))
            parts = urlsplit(url)
            if parts.scheme != "https" or parts.netloc != "t.pia.jp" or parts.path != "/pia/event/event.do":
                continue
            params = parse_qs(parts.query)
            element = params.get("eventCd") or params.get("eventBundleCd") or []
            if len(element) != 1 or not re.fullmatch(r"(?:b)?[0-9]{7}", element[0]):
                continue
            key = "eventCd" if "eventCd" in params else "eventBundleCd"
            target_url = f"{PIA_BASE}/pia/event/event.do?{key}={element[0]}"
            if target_url in seen:
                continue
            out.setdefault(group, []).append((target_url, title))
            seen.add(target_url)
            break
        if len(seen) >= 5:
            break
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge active public Ticket Pia sales into the calendar.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    existing_payload = (
        json.loads(DATA_PATH.read_text(encoding="utf-8"))
        if DATA_PATH.exists()
        else {"events": []}
    )
    existing = [x for x in existing_payload.get("events", []) if isinstance(x, dict)]
    today = datetime.now().date()
    session = requests.Session()
    session.headers.update({
        "User-Agent": "KeioKawaiiLabCalendarBot/1.8 (+https://keio-kawaiilab.github.io/keio-kawaii-lab/)"
    })

    parsed: list[dict] = []
    succeeded: set[str] = set()
    failures: list[str] = []
    discovered = 0
    linked_pages = linked_pia_event_pages(existing, today)

    for group, artist_url in ARTIST_URLS.items():
        pages: list[tuple[str, str]] = list(SEEDED_EVENT_PAGES.get(group, []))
        artist_ok = False
        try:
            pages = discover_event_pages(session, group, artist_url)
            artist_ok = True
        except Exception as exc:
            failures.append(f"{group} artist page: {exc}")

        if pages:
            succeeded.add(group)
        elif artist_ok:
            succeeded.add(group)

        unique_pages = []
        page_seen = set()
        for event_url, fallback in [*linked_pages.get(group, []), *pages]:
            event_url = canonical_url(event_url)
            if event_url in page_seen:
                continue
            page_seen.add(event_url)
            unique_pages.append((event_url, fallback))
        discovered += len(unique_pages)

        for event_url, fallback in unique_pages[:40]:
            try:
                parsed.extend(
                    parse_event_page(session, group, event_url, fallback or group, existing, today)
                )
            except Exception as exc:
                failures.append(f"{group} {event_url}: {exc}")

    print(json.dumps({
        "groupsRead": sorted(succeeded),
        "eventPagesDiscovered": discovered,
        "activePiaSales": len(parsed),
        "activePiaSalesByGroup": {
            group: sum(1 for event in parsed if event.get("group") == group)
            for group in ARTIST_URLS
        },
        "failures": failures,
    }, ensure_ascii=False, indent=2))

    if args.check or not DATA_PATH.exists():
        return 0
    if not succeeded:
        print("Ticket Pia could not be read; existing Pia data left untouched.")
        return 0

    kept = [
        event for event in existing
        if event.get("sourceType") != "pia" or event.get("group") not in succeeded
    ]
    ids = {str(event.get("id") or "") for event in kept}
    for event in parsed:
        if event["id"] not in ids:
            kept.append(event)
            ids.add(event["id"])

    existing_payload["events"] = kept
    DATA_PATH.write_text(
        json.dumps(existing_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Merged {len(parsed)} active Ticket Pia sale(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
