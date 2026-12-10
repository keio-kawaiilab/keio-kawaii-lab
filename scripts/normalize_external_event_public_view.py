#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path
from typing import Any

import install_performance_public_view as _view
from performance_entities import TOP_LEVEL_TICKET_FIELDS, _offer_from_event
from schedule_scope import HOSTED, infer_event_scope


DATA = Path("data/live-events.json")
PAGE = Path("schedule.html")

KAWACOLLE_FAMILY = "kawacolle-tgc"
LIVE_OR_TREAT_FAMILY = "fm-osaka-live-or-treat-2026"
TGC_TOYAMA_FAMILY = "tgc-toyama-2026"
CHIKAPPA_2026_FAMILY = "chikappa-2026"
GIFT_2026_FAMILY = "gift-idol-2026"
SSUGGOI_2026_FAMILY = "ssuggoi-8th-2026"
SSUGGOI_TIMETABLE = "https://x.com/ssuggoi_live/status/2128459240415322301"
SSUGGOI_ARTIST_TIMETABLE = "https://x.com/MORE_STAR_/status/2128840493874475357"
SSUGGOI_TICKET = "https://ticketdive.com/event/1210_ssuggoi_8th_lovez"
DISASTER_RELIEF_2027_FAMILY = "disaster-relief-concert-2027"
HIROSHIMA_2026_FAMILY = "hiroshima-continew-fes-2026"
HIROSHIMA_KAWAIILAB_DAY = "2026-12-05"
ANNX_YOKOHAMA_2027_FAMILY = "fruits-zipper-annx-yokohama-2027"
ANNX_YOKOHAMA_2027_TITLE = "FRUITS ZIPPERのオールナイトニッポンX in 横浜アリーナ"
HBC_WINTER_2027_FAMILY = "hbc-idolfes-winter-2027"
HBC_WINTER_2027_TITLE = "Pococha presents HBCアイドル祭り2027 なまら推ささるアイドルWinter in Zepp Sapporo"
HBC_WINTER_2027_ARTIST = "https://morestar.asobisystem.com/live_information/detail/47090"
HBC_WINTER_2027_LAWSON = "https://l-tike.com/order/?gLcode=11338"
PIAFES_OKINAWA_FAMILY = "piafes-okinawa-2027-day-one"
PIAFES_OKINAWA_DAY = "2027-04-17"
PIAFES_OKINAWA_ARTIST = "https://fruitszipper.asobisystem.com/live_information/detail/48551"
PIAFES_OKINAWA_PIA = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=56544"
PIAFES_OKINAWA_TITLE = "ぴあふぇす in OKINAWA 2027 ～琉球海遊祭～"
UNIHARU_2027_FAMILY = "uniharu-live-2027"
UNIHARU_2027_DAYS = {"2027-02-27": "CUTIE STREET", "2027-02-28": "CANDY TUNE"}

KAWACOLLE_RE = re.compile(r"(?:KAWAII\s*LAB\.?\s*)?COLLECTION\s+produced\s+by\s+TGC", re.I)
LIVE_OR_TREAT_RE = re.compile(r"FM(?:大阪|\s*OSAKA).*Live\s*or\s*Treat\s*2026", re.I)
TGC_TOYAMA_RE = re.compile(
    r"(?:TGC\s+TOYAMA\s+2026|TOKYO\s+GIRLS\s+COLLECTION\s+富山\s+2026)", re.I
)
CHIKAPPA_2026_RE = re.compile(r"ちかっぱ祭\s*2026", re.I)
GIFT_2026_RE = re.compile(r"GIFT\s*[〜~～-]*\s*Girls\s+Idol\s+Festival\s+Tokyo", re.I)
SSUGGOI_2026_RE = re.compile(r"ッスッゴイライブ\s*-?\s*8th\s+Anniv(?:ersary|arsry)\s+SP", re.I)
DISASTER_RELIEF_2027_RE = re.compile(r"(?:日本)?災害支援基金\s*コンサート", re.I)
ANNOUNCEMENT_RE = re.compile(r"開催決定|出演決定|受付開始|抽選受付|お知らせ", re.I)
HIROSHIMA_2026_RE = re.compile(r"HIROSHIMA\s+CONTI[\s‐‑–—-]*NEW\s+FES\s*2026", re.I)

UNIHARU_2027_RE = re.compile(r"ユニ春[!！]?\s*ライブ\s*2027")
FAMILY_PROVENANCE = {
    PIAFES_OKINAWA_FAMILY: {
        "correctionId": "external-piafes-okinawa-2027-day-one",
        "sourceUrl": "https://www.piafes.com/okinawa/",
        "organizer": "ぴあふぇす実行委員会",
    },
    HBC_WINTER_2027_FAMILY: {
        "correctionId": "external-hbc-winter-2027-lawson-11338",
        "sourceUrl": "https://www.hbc.co.jp/event/idolfes/",
        "organizer": "HBC北海道放送",
    },
    ANNX_YOKOHAMA_2027_FAMILY: {
        "correctionId": "external-annx-yokohama-2027-organizer",
        "sourceUrl": "https://event.1242.com/events/fzannx/",
        "organizer": "ニッポン放送",
    },
    UNIHARU_2027_FAMILY: {
        "correctionId": "external-uniharu-live-2027-lawson-performances",
        "sourceUrl": "https://l-tike.com/leisure/mevent/?mid=770073",
        "organizer": "ユニバーサル・スタジオ・ジャパン",
    },
    HIROSHIMA_2026_FAMILY: {
        "correctionId": "external-hiroshima-continew-fes-2026-performer-day",
        "sourceUrl": "https://hiroshima-continew.com/music/",
        "organizer": "HIROSHIMA CONTI-NeW FeS実行委員会",
    },
    KAWACOLLE_FAMILY: {
        "correctionId": "P2-external-kawacolle-tgc",
        "sourceUrl": "https://tgc.girlswalker.com/kawacolle/",
        "organizer": "KAWAII LAB. COLLECTION実行委員会",
    },
    LIVE_OR_TREAT_FAMILY: {
        "correctionId": "P2-external-fm-osaka-live-or-treat-2026",
        "sourceUrl": "https://morestar.asobisystem.com/news/detail/89194",
        "organizer": "FM大阪",
    },
    TGC_TOYAMA_FAMILY: {
        "correctionId": "P2-external-tgc-toyama-2026",
        "sourceUrl": "https://tgc.girlswalker.com/toyama/2026/ticket/",
        "organizer": "株式会社W TOKYO",
    },
    CHIKAPPA_2026_FAMILY: {
        "correctionId": "P2-external-chikappa-2026",
        "sourceUrl": "https://morestar.asobisystem.com/live_information/detail/45676",
        "organizer": "株式会社おはなみ",
    },
    GIFT_2026_FAMILY: {
        "correctionId": "P2-external-gift-idol-2026",
        "sourceUrl": "https://www.gift-idol.jp/outline.html",
        "organizer": "テレビ朝日",
    },
    SSUGGOI_2026_FAMILY: {
        "correctionId": "P2-external-ssuggoi-8th-2026",
        "sourceUrl": SSUGGOI_TIMETABLE,
        "organizer": "ッスッゴイ株式会社",
    },
    DISASTER_RELIEF_2027_FAMILY: {
        "correctionId": "P2-external-disaster-relief-concert-2027",
        "sourceUrl": "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791",
        "organizer": "災害支援基金 実行委員会",
    },
}

PARTICIPANT_ORDER = [
    "FRUITS ZIPPER",
    "CANDY TUNE",
    "SWEET STEADY",
    "CUTIE STREET",
    "MORE STAR",
    "KAWAII LAB. SOUTH",
]


def _text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _title_text(event: dict[str, Any]) -> str:
    return " ".join(
        _text(event.get(field))
        for field in ("eventTitle", "displayTitle", "title")
        if _text(event.get(field))
    )


def _family(event: dict[str, Any]) -> str:
    text = _title_text(event)
    if (_day(event) == PIAFES_OKINAWA_DAY
            and event.get("group") in {"FRUITS ZIPPER", "CUTIE STREET", "KAWAII LAB.合同"}
            and re.search(r"ぴあふぇす\s*in\s*OKINAWA\s*2027", unicodedata.normalize("NFKC", text), re.I)):
        return PIAFES_OKINAWA_FAMILY
    if (event.get("group") == "FRUITS ZIPPER" and _day(event) == "2027-01-23"
            and re.search(r"オールナイトニッポン[XＸ].{0,28}横浜アリーナ", text, re.I)):
        return ANNX_YOKOHAMA_2027_FAMILY
    if (event.get("group") == "MORE STAR" and _day(event) == "2027-02-11"
            and "なまら推ささるアイドルWinter" in text
            and any(url == HBC_WINTER_2027_ARTIST or url == FAMILY_PROVENANCE[HBC_WINTER_2027_FAMILY]["sourceUrl"]
                    or url.startswith(HBC_WINTER_2027_LAWSON) for url in _event_urls(event))):
        return HBC_WINTER_2027_FAMILY
    uniharu_group = UNIHARU_2027_DAYS.get(_day(event)) if UNIHARU_2027_RE.search(text) else None
    if uniharu_group and event.get("group") == uniharu_group:
        return UNIHARU_2027_FAMILY
    if HIROSHIMA_2026_RE.search(text):
        return HIROSHIMA_2026_FAMILY
    if KAWACOLLE_RE.search(text):
        return KAWACOLLE_FAMILY
    if LIVE_OR_TREAT_RE.search(text):
        return LIVE_OR_TREAT_FAMILY
    if TGC_TOYAMA_RE.search(text):
        return TGC_TOYAMA_FAMILY
    if CHIKAPPA_2026_RE.search(text):
        return CHIKAPPA_2026_FAMILY
    if GIFT_2026_RE.search(text):
        return GIFT_2026_FAMILY
    if SSUGGOI_2026_RE.search(text):
        return SSUGGOI_2026_FAMILY
    if DISASTER_RELIEF_2027_RE.search(text):
        return DISASTER_RELIEF_2027_FAMILY
    return ""


def _day(event: dict[str, Any]) -> str:
    if event.get("eventDate"):
        return str(event.get("eventDate"))[:10]
    for row in event.get("schedule") or []:
        if isinstance(row, dict) and row.get("date"):
            return str(row.get("date"))[:10]
    for value in event.get("eventDates") or []:
        if value:
            return str(value)[:10]
    return ""


def _venue_key(value: Any) -> str:
    text = _text(value).casefold()
    text = re.sub(r"^(?:北海道|東京都|京都府|大阪府|.{2,3}県)\s*", "", text)
    return re.sub(r"[\s　!！・･|｜\-–—_\[\]()（）『』「」,，.。〒]", "", text)


def _event_urls(event: dict[str, Any]) -> list[str]:
    result: list[str] = []
    for value in [event.get("url"), *(event.get("urls") or [])]:
        text = _text(value)
        if text and text not in result:
            result.append(text)
    return result


def _merge_unique(values: list[Any]) -> list[str]:
    result: list[str] = []
    for value in values:
        text = _text(value)
        if text and text not in result:
            result.append(text)
    return result


def _candidate_titles(rows: list[dict[str, Any]], family: str) -> list[str]:
    candidates: list[str] = []
    matcher = {
        UNIHARU_2027_FAMILY: UNIHARU_2027_RE,
        HIROSHIMA_2026_FAMILY: HIROSHIMA_2026_RE,
        KAWACOLLE_FAMILY: KAWACOLLE_RE,
        LIVE_OR_TREAT_FAMILY: LIVE_OR_TREAT_RE,
        TGC_TOYAMA_FAMILY: TGC_TOYAMA_RE,
        CHIKAPPA_2026_FAMILY: CHIKAPPA_2026_RE,
        GIFT_2026_FAMILY: GIFT_2026_RE,
        SSUGGOI_2026_FAMILY: SSUGGOI_2026_RE,
        DISASTER_RELIEF_2027_FAMILY: DISASTER_RELIEF_2027_RE,
    }[family]
    for row in rows:
        for field in ("eventTitle", "displayTitle", "title"):
            value = _text(row.get(field))
            if value and matcher.search(value) and value not in candidates:
                candidates.append(value)
    return candidates


def _canonical_title(rows: list[dict[str, Any]], family: str) -> str:
    if family == PIAFES_OKINAWA_FAMILY:
        return PIAFES_OKINAWA_TITLE
    if family == HBC_WINTER_2027_FAMILY:
        return HBC_WINTER_2027_TITLE
    if family == ANNX_YOKOHAMA_2027_FAMILY:
        return ANNX_YOKOHAMA_2027_TITLE
    if family == UNIHARU_2027_FAMILY:
        return "ユニ春！ライブ 2027 " + UNIHARU_2027_DAYS[_day(rows[0])]
    if family == HIROSHIMA_2026_FAMILY:
        return "HIROSHIMA CONTI-NeW FeS 2026"
    candidates = _candidate_titles(rows, family)
    if not candidates:
        return _text(rows[0].get("eventTitle") or rows[0].get("displayTitle") or rows[0].get("title"))
    if family == TGC_TOYAMA_FAMILY:
        return "TGC TOYAMA 2026 by TOKYO GIRLS COLLECTION"
    if family == CHIKAPPA_2026_FAMILY:
        return "ちかっぱ祭2026"
    if family == GIFT_2026_FAMILY:
        return "GIFT ～Girls Idol Festival Tokyo～ supported by ABEMA"
    if family == SSUGGOI_2026_FAMILY:
        return "ッスッゴイライブ -8th Anniversary SP-"
    if family == DISASTER_RELIEF_2027_FAMILY:
        return "災害支援基金コンサート"

    def score(value: str) -> tuple[int, int, int]:
        full_name = 0
        if family == KAWACOLLE_FAMILY and re.search(r"KAWAII\s*LAB\.?\s*COLLECTION", value, re.I):
            full_name = 1
        if family == LIVE_OR_TREAT_FAMILY and re.search(r"FM(?:大阪|\s*OSAKA)", value, re.I):
            full_name = 1
        if family == CHIKAPPA_2026_FAMILY and value == "ちかっぱ祭2026":
            full_name = 1
        clean = int(not ANNOUNCEMENT_RE.search(value) and not re.match(r"^20\d{2}[.年/-]", value))
        return full_name, clean, -len(value)

    return max(candidates, key=score)


def _offer_marker(offer: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        _text(offer.get(field)).casefold() if field == "provider" else _text(offer.get(field))
        for field in ("provider", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd")
    )


def _prefer_offer_url(current: str, candidate: str, family: str) -> str:
    if not current:
        return candidate
    if not candidate:
        return current
    if family in {KAWACOLLE_FAMILY, CHIKAPPA_2026_FAMILY}:
        current_central = "kawaiilab.asobisystem.com" in current
        candidate_central = "kawaiilab.asobisystem.com" in candidate
        if candidate_central and not current_central:
            return candidate
    return current


def _hiroshima_second_day_url(value: Any) -> bool:
    # The Lawson event-series link includes both dates, but this purchase
    # deep link selects the Sunday-only performance with none of our acts.
    url = _text(value)
    return "l-tike.com/order/" in url and re.search(r"[?&]gScheduleNo=2(?:&|$)", url) is not None


def _piafest_year_inferred_shadow(offer: dict[str, Any]) -> bool:
    return (
        offer.get("url") == PIAFES_OKINAWA_ARTIST
        and offer.get("ticketType") == "チケット受付"
        and offer.get("applyStart") == "2027-12-10T18:00"
        and offer.get("applyEnd") == "2027-12-21T23:59"
    )


def _piafest_has_verified_replacement(rows: list[dict[str, Any]]) -> bool:
    return any(
        offer.get("url") == PIAFES_OKINAWA_PIA
        and offer.get("applyStart") == "2026-12-10T18:00"
        and offer.get("applyEnd") == "2026-12-21T23:59"
        and offer.get("applicationWindowVerified") is True
        for row in rows for offer in [row, *(row.get("offers") or [])] if isinstance(offer, dict)
    )


def _merged_offers(rows: list[dict[str, Any]], family: str) -> list[dict[str, Any]]:
    def wrong_hiroshima_day(offer: dict[str, Any]) -> bool:
        return family == HIROSHIMA_2026_FAMILY and _hiroshima_second_day_url(offer.get("url"))

    verified_piafest = family == PIAFES_OKINAWA_FAMILY and _piafest_has_verified_replacement(rows)
    merged: dict[tuple[str, ...], dict[str, Any]] = {}
    order: list[tuple[str, ...]] = []
    for row in rows:
        offers = [deepcopy(item) for item in row.get("offers") or [] if isinstance(item, dict)]
        if not offers:
            generated = _offer_from_event(row)
            if generated is not None:
                offers.append(generated)
        for offer in offers:
            if wrong_hiroshima_day(offer) or (verified_piafest and _piafest_year_inferred_shadow(offer)):
                continue
            marker = _offer_marker(offer)
            if marker not in merged:
                merged[marker] = offer
                order.append(marker)
                continue
            target = merged[marker]
            urls = _merge_unique(
                [target.get("url"), *(target.get("urls") or []), offer.get("url"), *(offer.get("urls") or [])]
            )
            if urls:
                target["urls"] = urls
            chosen = _prefer_offer_url(_text(target.get("url")), _text(offer.get("url")), family)
            if chosen:
                target["url"] = chosen
    return [merged[marker] for marker in order]


def _participants(rows: list[dict[str, Any]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        for value in row.get("participants") or []:
            text = _text(value)
            if text and text not in values:
                values.append(text)
        group = _text(row.get("group"))
        if group and group not in {"KAWAII LAB.合同", "KAWAII LAB."} and group not in values:
            values.append(group)
    ordered = [group for group in PARTICIPANT_ORDER if group in values]
    ordered.extend(sorted(group for group in values if group not in ordered))
    return ordered


def _best_base(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def score(row: dict[str, Any]) -> tuple[int, int, int, int]:
        title = _text(row.get("eventTitle") or row.get("displayTitle") or row.get("title"))
        return (
            int(bool(_text(row.get("venue")))),
            int(bool(_text(row.get("startTime")))),
            len(row.get("offers") or []),
            int(not ANNOUNCEMENT_RE.search(title)),
        )

    return deepcopy(max(rows, key=score))


def _merge_family_rows(rows: list[dict[str, Any]], family: str) -> dict[str, Any]:
    base = _best_base(rows)
    provenance = FAMILY_PROVENANCE[family]
    title = _canonical_title(rows, family)
    participants = _participants(rows)
    offers = _merged_offers(rows, family)
    day = _day(base) or next((_day(row) for row in rows if _day(row)), "")
    start = _text(base.get("startTime")) or next((_text(row.get("startTime")) for row in rows if _text(row.get("startTime"))), "")
    opened = _text(base.get("openTime")) or next((_text(row.get("openTime")) for row in rows if _text(row.get("openTime"))), "")
    venue = _text(base.get("venue")) or next((_text(row.get("venue")) for row in rows if _text(row.get("venue"))), "")

    if family == PIAFES_OKINAWA_FAMILY:
        opened, start, venue = "13:00", "14:00", "沖縄県 AECオープンエアーシアターぎのわん"
        participants = ["FRUITS ZIPPER", "CUTIE STREET"]
    if family == HBC_WINTER_2027_FAMILY:
        opened, start, venue = "16:15", "17:00", "北海道 Zepp Sapporo"
        participants = ["MORE STAR"]
        periods = (
            ("presale-1", "プレリク先行（1次・抽選）", "2026-11-10T10:00", "2026-11-19T23:59"),
            ("presale-2", "プレリク先行（2次・抽選）", "2026-11-21T10:00", "2026-12-01T23:59"),
            ("general", "一般発売", "2026-12-08T10:00", "2027-02-10T23:59"),
        )
        for stage, label, begin, end in periods:
            peers = [o for o in offers if _text(o.get("provider")).casefold() == "lawson"
                     and o.get("applyStart") == begin and o.get("applyEnd") == end]
            offer = deepcopy(peers[0]) if peers else {
                "sourceRowId": f"known-hbc-winter-2027-{stage}",
                "sourceType": "lawson", "primarySource": "lawson",
                "sourceChannel": "known-official-correction",
            }
            offers = [o for o in offers if o not in peers]
            offer.update(provider="lawson", ticketProvider="lawson", ticketType=label,
                         url=HBC_WINTER_2027_LAWSON, urls=[HBC_WINTER_2027_LAWSON],
                         applyStart=begin, applyEnd=end, applicationWindowVerified=True,
                         deadlineVerified=True, applicationWindowSource=HBC_WINTER_2027_LAWSON,
                         deadlineSource=HBC_WINTER_2027_LAWSON)
            offers.append(offer)
    elif family == ANNX_YOKOHAMA_2027_FAMILY:
        opened, start, venue = "15:00", "16:30", "神奈川県 横浜アリーナ"
        participants = ["FRUITS ZIPPER"]
    elif family == UNIHARU_2027_FAMILY:
        opened, start, venue = "10:00", "11:15", "大阪府 ユニバーサル・スタジオ・ジャパン グラマシーパーク特設会場"
        participants = [UNIHARU_2027_DAYS[day]]
        stages = {"2027-01-20T18:00": "プレリクエスト1次先行（抽選）",
                  "2027-01-27T18:00": "プレリクエスト2次先行（抽選）"}
        for offer in offers:
            if _text(offer.get("provider")).casefold() == "lawson" and "プレリク" in _text(offer.get("ticketType")):
                label = stages.get(offer.get("applyStart"))
                if label:
                    offer["ticketType"] = label
    elif family == HIROSHIMA_2026_FAMILY:
        day, opened, start, venue = HIROSHIMA_KAWAIILAB_DAY, "09:30", "11:00", "広島県 広島グリーンアリーナ"
        participants = ["FRUITS ZIPPER", "CUTIE STREET", "MORE STAR"]
        # The organizer announced day tickets for the arena music stage.
        # The three target acts are on Saturday; the notice did not specify
        # sales hours, so retain only the day and link to the announcement.
        notice = "https://x.com/conti_new_fes/status/2128685736626921605"
        offer_id = "hiroshima-continew-20261205-arena-door"
        if not any(offer.get("sourceRowId") == offer_id for offer in offers):
            offers.append({
                "sourceRowId": offer_id, "provider": "official", "ticketProvider": "official",
                "ticketType": "当日券（アリーナ音楽ライブ・販売時刻未確認）",
                "url": notice, "urls": [notice, provenance["sourceUrl"]],
                "applyStart": day, "applicationWindowSource": notice,
                "sourceType": "official", "primarySource": "official",
                "sourceChannel": "known-official-correction",
            })

    if family == TGC_TOYAMA_FAMILY:
        day = "2026-11-21"
        opened = "12:30"
        start = "14:00"
        venue = venue or "富山県 YKK AP ARENA"
        source_url = FAMILY_PROVENANCE[TGC_TOYAMA_FAMILY]["sourceUrl"]
        source_row_id = "known-tgc-toyama-eplus-extra-sale-20261121"
        if not any(offer.get("sourceRowId") == source_row_id for offer in offers):
            offers.append({
                "sourceRowId": source_row_id,
                "provider": "eplus",
                "ticketProvider": "eplus",
                "ticketType": "追加販売（先着）",
                "url": source_url,
                "urls": [source_url, "https://eplus.jp/sf/detail/0132130034"],
                "applyStart": "2026-11-07T10:00",
                "applicationWindowVerified": True,
                "applicationWindowSource": source_url,
                "sourceType": "official",
                "primarySource": "official",
                "sourceChannel": "known-official-correction",
            })
    elif family == GIFT_2026_FAMILY:
        facts = {
            "2026-11-27": ("17:00", "18:00", "東京都 SGCホール有明"),
            "2026-11-28": ("11:30", "13:00", "複数会場（SGCホール有明・TOYOTA ARENA TOKYO）"),
            "2026-11-29": ("11:30", "13:00", "複数会場（SGCホール有明・TOYOTA ARENA TOKYO）"),
        }
        if day in facts:
            opened, start, venue = facts[day]
    elif family == SSUGGOI_2026_FAMILY:
        # The organizer's later timetable explicitly changes doors from
        # TicketDive's original 11:30 without changing its application window.
        day = "2026-12-10"
        opened = "11:15"
        start = "12:15"
        venue = "東京都 渋谷LOVEZ"
        participants = ["MORE STAR"]
        base["performanceTime"] = "18:10"
        base["performanceEndTime"] = "18:35"
        base["performanceTimeSourceUrl"] = SSUGGOI_ARTIST_TIMETABLE
        base["artistBenefitTime"] = {"startTime": "18:45", "endTime": "19:45", "area": "A"}
        for offer in offers:
            if (offer.get("applyStart"), offer.get("applyEnd")) == ("2026-11-09T21:00", "2026-12-09T23:59"):
                offer.update(url=SSUGGOI_TICKET, provider="ticketdive", ticketProvider="ticketdive")
                offer["urls"] = _merge_unique([SSUGGOI_TICKET, *(offer.get("urls") or [])])
    elif family == DISASTER_RELIEF_2027_FAMILY:
        day = "2027-01-19"
        opened = "17:00"
        start = "18:00"
        venue = "東京都 日本武道館"
        participants = ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"]

    source_ids = _merge_unique(
        [
            value
            for row in rows
            for value in (row.get("sourceRowIds") or ([row.get("id")] if row.get("id") else []))
        ]
    )
    public_ids = _merge_unique([row.get("id") for row in rows])
    urls = _merge_unique([value for row in rows for value in _event_urls(row)])
    if family == UNIHARU_2027_FAMILY:
        urls = _merge_unique([provenance["sourceUrl"], *urls])
    elif family == HIROSHIMA_2026_FAMILY:
        urls = _merge_unique([provenance["sourceUrl"], *[url for url in urls if not _hiroshima_second_day_url(url)]])
    elif family == SSUGGOI_2026_FAMILY:
        urls = _merge_unique([SSUGGOI_TIMETABLE, SSUGGOI_ARTIST_TIMETABLE, *urls])

    for field in TOP_LEVEL_TICKET_FIELDS:
        base.pop(field, None)

    base["eventScope"] = "external"
    base["eventScopeCorrectionId"] = provenance["correctionId"]
    base["eventScopeSource"] = "verified-organizer"
    base["eventScopeSourceUrl"] = provenance["sourceUrl"]
    base["organizer"] = provenance["organizer"]
    base["externalEventFamily"] = family
    base["entityType"] = "performance"
    base["performanceEntityVersion"] = 1
    base["eventDate"] = day or None
    base["eventEndDate"] = day or None
    base["eventDates"] = [day] if day else []
    base["eventCount"] = 1
    base["venue"] = venue or None
    if opened:
        base["openTime"] = opened
    else:
        base.pop("openTime", None)
    if start:
        base["startTime"] = start
    else:
        base.pop("startTime", None)
    if day:
        base["schedule"] = [{
            "date": day,
            "venue": venue or None,
            **({"openTime": opened} if opened else {}),
            **({"startTime": start} if start else {}),
        }]
    base["offers"] = offers
    base["ticketType"] = "複数受付" if len(offers) > 1 else (_text(offers[0].get("ticketType")) if offers else "現在受付なし")
    base["applicationDisplayMode"] = "offers" if offers else "schedule-only"
    base["applicationStatus"] = "offers" if offers else "none"
    base["sourceRowIds"] = source_ids
    base["mergedPublicEventIds"] = public_ids
    if family == HBC_WINTER_2027_FAMILY:
        urls = _merge_unique([provenance["sourceUrl"], HBC_WINTER_2027_ARTIST, HBC_WINTER_2027_LAWSON,
                              *(url for url in urls if not url.startswith(HBC_WINTER_2027_LAWSON))])
    if urls:
        base["urls"] = urls
        preferred = next((url for url in urls if family in {KAWACOLLE_FAMILY, CHIKAPPA_2026_FAMILY} and "kawaiilab.asobisystem.com" in url), "")
        if not preferred and family == LIVE_OR_TREAT_FAMILY:
            preferred = next((url for url in urls if "morestar.asobisystem.com" in url), "")
        if family == TGC_TOYAMA_FAMILY:
            preferred = provenance["sourceUrl"]
            if preferred not in urls:
                urls.append(preferred)
                base["urls"] = urls
        if family in {GIFT_2026_FAMILY, SSUGGOI_2026_FAMILY, DISASTER_RELIEF_2027_FAMILY, ANNX_YOKOHAMA_2027_FAMILY, PIAFES_OKINAWA_FAMILY}:
            preferred = provenance["sourceUrl"]
            if preferred not in urls:
                urls.append(preferred)
                base["urls"] = urls
        base["url"] = preferred or urls[0]

    if title:
        base["title"] = title
        base["eventTitle"] = title
        base["displayTitle"] = title

    if family in {KAWACOLLE_FAMILY, TGC_TOYAMA_FAMILY, CHIKAPPA_2026_FAMILY, GIFT_2026_FAMILY, DISASTER_RELIEF_2027_FAMILY, HIROSHIMA_2026_FAMILY, PIAFES_OKINAWA_FAMILY}:
        base["group"] = "KAWAII LAB.合同"
        base["participants"] = participants
    elif family == UNIHARU_2027_FAMILY:
        base["group"] = participants[0]
        base["participants"] = participants
    elif family == SSUGGOI_2026_FAMILY:
        base["group"] = "MORE STAR"
        base["participants"] = participants
    elif participants:
        base["participants"] = participants

    key = "|".join(("external", family, day, start, _venue_key(venue)))
    base["performanceKey"] = key
    base["id"] = "performance-" + re.sub(r"[^0-9A-Za-z]+", "-", key).strip("-")[:120]
    return base


def _mark_raw_external(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    result: list[dict[str, Any]] = []
    changed = 0
    verified_piafest = _piafest_has_verified_replacement([r for r in events if _family(r) == PIAFES_OKINAWA_FAMILY])
    for event in events:
        row = deepcopy(event)
        family = _family(row)
        if family == PIAFES_OKINAWA_FAMILY and verified_piafest and _piafest_year_inferred_shadow(row):
            for field in TOP_LEVEL_TICKET_FIELDS:
                row.pop(field, None)
            row.update(ticketType="現在受付なし", applicationDisplayMode="schedule-only", applicationStatus="none")
        if family:
            provenance = FAMILY_PROVENANCE[family]
            if row.get("eventScope") != "external":
                changed += 1
            row["eventScope"] = "external"
            row["eventScopeCorrectionId"] = provenance["correctionId"]
            row["eventScopeSource"] = "verified-organizer"
            row["eventScopeSourceUrl"] = provenance["sourceUrl"]
            row["organizer"] = provenance["organizer"]
        result.append(row)
    return result, changed


def normalize_public_events(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    rows = [deepcopy(event) for event in events if isinstance(event, dict)]
    # A festival-wide sales listing is not evidence that all billed artists
    # appear on both dates. Keep 2-day passes on the verified appearance day.
    rows = [row for row in rows if not (_family(row) == HIROSHIMA_2026_FAMILY and _day(row) == "2026-12-06")]
    buckets: dict[tuple[str, str], list[int]] = {}
    for index, row in enumerate(rows):
        family = _family(row)
        if not family:
            continue
        buckets.setdefault((family, _day(row)), []).append(index)

    replacements: dict[int, dict[str, Any]] = {}
    removed: set[int] = set()
    collapsed = 0
    corrected = 0
    for (family, _), indices in buckets.items():
        family_rows = [rows[index] for index in indices]
        merged = _merge_family_rows(family_rows, family)
        replacements[indices[0]] = merged
        removed.update(indices[1:])
        collapsed += max(0, len(indices) - 1)
        corrected += 1

    normalized: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if index in removed:
            continue
        normalized.append(replacements.get(index, row))
    return normalized, {"familiesCorrected": corrected, "publicRowsCollapsed": collapsed}


def _replace_snapshot(page: str, events: list[dict[str, Any]]) -> str:
    snapshot_match = re.search(
        r'<script id="snapshot-data" type="application/json">([\s\S]*?)</script>',
        page,
    )
    if not snapshot_match:
        raise RuntimeError("schedule snapshot-data is missing")
    snapshot = json.loads(snapshot_match.group(1))
    normalized, _ = normalize_public_events(snapshot.get("events") or [])
    snapshot["events"] = normalized
    encoded = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return page[: snapshot_match.start(1)] + encoded + page[snapshot_match.end(1) :]


def _replace_static_cards(page: str) -> str:
    snapshot_match = re.search(
        r'<script id="snapshot-data" type="application/json">([\s\S]*?)</script>',
        page,
    )
    if not snapshot_match:
        raise RuntimeError("schedule snapshot-data is missing after external normalization")
    snapshot = json.loads(snapshot_match.group(1))
    default_visible = [
        event
        for event in snapshot.get("events") or []
        if isinstance(event, dict) and infer_event_scope(event) == HOSTED
    ]
    cards = "\n".join(_view._build_public_card(event) for event in default_visible)
    page, count = re.subn(
        r'(<div class="cards" id="cards">).*?(</div>\s*<script id="snapshot-data")',
        lambda match: match.group(1) + "\n" + cards + "\n" + match.group(2),
        page,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise RuntimeError("could not rebuild default cards after external event normalization")
    page = re.sub(
        r'<div class="summary" id="summary">.*?</div>',
        f'<div class="summary" id="summary">{len(default_visible)}公演を掲載中（KAWAII LAB.主催のみ）</div>',
        page,
        count=1,
        flags=re.S,
    )
    return page


def _display_artist_timetable(page: str) -> str:
    # Keep performance and benefit times in the existing date/time field,
    # independent of door and overall show times, with no layout change.
    old = "dateAndTime=performanceDate(m.date)+' ／ '+time,venue="
    new = ("dateAndTime=performanceDate(m.date)+' ／ '+time"
           "+(e.artistBenefitTime&&e.performanceTime?"
           "' ／ 出演 '+e.performanceTime+'〜'+e.performanceEndTime"
           "+' ／ 特典会 '+e.artistBenefitTime.startTime+'〜'+e.artistBenefitTime.endTime"
           "+'（'+e.artistBenefitTime.area+'）':''),venue=")
    for before, after in (
        (old, new),
        ("source=m.sources[0]||'',cardClass=",
         "source=(e.artistBenefitTime&&e.eventScopeSourceUrl)||m.sources[0]||'',cardClass="),
    ):
        if after in page:
            continue
        if before not in page:
            raise RuntimeError("could not locate the public card's timetable fields")
        page = page.replace(before, after, 1)
    return page


def _validate_known_public_events(events: list[dict[str, Any]]) -> None:
    for day, group in UNIHARU_2027_DAYS.items():
        rows = [event for event in events if _family(event) == UNIHARU_2027_FAMILY and _day(event) == day]
        if rows and (len(rows) != 1 or rows[0].get("group") != group
                     or rows[0].get("openTime") != "10:00" or rows[0].get("startTime") != "11:15"):
            raise RuntimeError(f"Uniharu Live 2027 {day} does not match the verified group and times")
    hiroshima = [event for event in events if _family(event) == HIROSHIMA_2026_FAMILY]
    if hiroshima:
        expected = {"FRUITS ZIPPER", "CUTIE STREET", "MORE STAR"}
        if len(hiroshima) != 1 or _day(hiroshima[0]) != HIROSHIMA_KAWAIILAB_DAY:
            raise RuntimeError("Hiroshima CONTI-NeW FeS must have one card on the verified artist day")
        if set(hiroshima[0].get("participants") or []) != expected:
            raise RuntimeError("Hiroshima CONTI-NeW FeS has incorrect KAWAII LAB. participants")
        if any(_hiroshima_second_day_url(offer.get("url")) for offer in hiroshima[0].get("offers") or []):
            raise RuntimeError("Hiroshima CONTI-NeW FeS links to the wrong ticket date")

    kawacolle = [
        event for event in events
        if _family(event) == KAWACOLLE_FAMILY and _day(event) == "2026-10-12"
    ]
    if kawacolle:
        if len(kawacolle) != 1:
            raise RuntimeError(f"Kawacolle 2026-10-12 must be one public event, got {len(kawacolle)}")
        if kawacolle[0].get("eventScope") != "external":
            raise RuntimeError("Kawacolle 2026-10-12 is not external in the public model")

    tgc_toyama = [
        event for event in events
        if _family(event) == TGC_TOYAMA_FAMILY and _day(event) == "2026-11-21"
    ]
    if tgc_toyama:
        if len(tgc_toyama) != 1:
            raise RuntimeError(f"TGC Toyama 2026-11-21 must be one public event, got {len(tgc_toyama)}")
        event = tgc_toyama[0]
        if event.get("eventScope") != "external" or event.get("group") != "KAWAII LAB.合同":
            raise RuntimeError("TGC Toyama 2026-11-21 is not one external joint event")
        if event.get("openTime") != "12:30" or event.get("startTime") != "14:00":
            raise RuntimeError("TGC Toyama 2026-11-21 has incorrect official times")
        if not {"CANDY TUNE", "SWEET STEADY", "MORE STAR"}.issubset(set(event.get("participants") or [])):
            raise RuntimeError("TGC Toyama 2026-11-21 is missing confirmed KAWAII LAB. participants")
        if not any(offer.get("applyStart") == "2026-11-07T10:00" for offer in event.get("offers") or []):
            raise RuntimeError("TGC Toyama 2026-11-21 is missing the verified eplus extra sale")

    live_or_treat = [
        event for event in events
        if _family(event) == LIVE_OR_TREAT_FAMILY and _day(event) == "2026-10-17"
    ]
    if live_or_treat:
        if len(live_or_treat) != 1:
            raise RuntimeError(f"Live or Treat 2026-10-17 must be one public event, got {len(live_or_treat)}")
        if live_or_treat[0].get("eventScope") != "external":
            raise RuntimeError("Live or Treat 2026-10-17 is not external in the public model")

    chikappa = [
        event for event in events
        if _family(event) == CHIKAPPA_2026_FAMILY and _day(event) == "2026-11-23"
    ]
    if chikappa:
        if len(chikappa) != 1:
            raise RuntimeError(f"Chikappa 2026-11-23 must be one public event, got {len(chikappa)}")
        event = chikappa[0]
        if event.get("eventScope") != "external" or event.get("group") != "KAWAII LAB.合同":
            raise RuntimeError("Chikappa 2026-11-23 is not one external joint event")
        if event.get("openTime") != "10:00" or event.get("startTime") != "11:00":
            raise RuntimeError("Chikappa 2026-11-23 has incorrect official times")


def main() -> int:
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    raw_events, raw_changed = _mark_raw_external(
        [event for event in payload.get("events") or [] if isinstance(event, dict)]
    )
    public_events, report = normalize_public_events(
        [event for event in payload.get("publicEvents") or [] if isinstance(event, dict)]
    )
    _validate_known_public_events(public_events)

    payload["events"] = raw_events
    payload["publicEvents"] = public_events
    DATA.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    page = PAGE.read_text(encoding="utf-8")
    page = _replace_snapshot(page, public_events)
    page = _replace_static_cards(page)
    page = _display_artist_timetable(page)
    PAGE.write_text(page, encoding="utf-8")

    print(json.dumps({"externalRawScopesCorrected": raw_changed, **report}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
