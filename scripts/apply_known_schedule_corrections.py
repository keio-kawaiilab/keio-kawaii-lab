#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urlencode, urlsplit

DATA_PATH = Path("data/live-events.json")

# The promoter explicitly gives BOTH 最速先行 and FC先行 as
# 8/31 24:25–9/14 25:00. The artist article repeats only the cutoffs.
ANNX_FC_ARTICLE = "https://fruitszipper.asobisystem.com/news/detail/88520"
ANNX_FC_EVIDENCE = "https://event.1242.com/events/fzannx/"
ANNX_FC_WINDOW = ("2026-09-01T00:25", "2026-09-15T01:00")

# Closed draws may vanish from the Pia bundle. Match the actual sale URL,
# not the time alone (the first draw overlaps the FC受付). Times are JST;
# ANN X uses 24:25/25:00, Pia uses the following calendar day.
ANNX_EARLY_PIA = {
    "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=" + lot: {
        "ticketType": label, "applyStart": start, "applyEnd": end,
        "resultDate": result, "resultDeliveryNotice": "18:00頃から順次",
    }
    for lot, label, start, end, result in (
        ("28163", "最速先行", *ANNX_FC_WINDOW, "2026-09-19T18:00"),
        ("55349", "プレミアム会員限定プレリザーブ", "2026-09-22T00:00", "2026-09-27T23:59", "2026-09-30T18:00"),
        ("74809", "2次先行", "2026-10-06T00:00", "2026-10-20T01:00", "2026-10-23T18:00"),
    )
}

# These official articles sell or reserve merchandise at MIYASHITA PARK,
# not admission to a show. Their leading date was mistaken for the nearby
# Fukuyama birthday show, and its venue and time were inherited from that row.
MERRY_KAWAII_RETAIL_ARTICLES = frozenset({
    "https://candytune.asobisystem.com/news/detail/99683",
    "https://fruitszipper.asobisystem.com/news/detail/99688",
    "https://kawaiilab.asobisystem.com/news/detail/99661",
})

CUTIE_HAKATA_DAY = "2026-09-27"
CUTIE_HAKATA_OFFICIAL = "https://cutiestreet.asobisystem.com/news/detail/89828"
CUTIE_HAKATA_GOODS = "https://cutiestreet.asobisystem.com/news/detail/90299"
CUTIE_IG_DAYS = ("2026-11-28", "2026-11-29")
CUTIE_IG_1128 = "https://cutiestreet.asobisystem.com/live_information/detail/40368"
CUTIE_IG_1129 = "https://cutiestreet.asobisystem.com/live_information/detail/40369"
CUTIE_ASIA_TOUR_NEWS = "https://cutiestreet.asobisystem.com/news/detail/98036"
CUTIE_GENERATIONS_DAY = "2027-03-17"
CUTIE_GENERATIONS_NEWS = "https://cutiestreet.asobisystem.com/news/detail/95754"
CUTIE_GENERATIONS_SCHEDULE = "https://cutiestreet.asobisystem.com/live_information/detail/47809"
CUTIE_GENERATIONS_PROMOTER = "https://www.ldh-liveschedule.jp/sys/tour/47684/"
CUTIE_GENERATIONS_TICKETBOOK = "https://e-ticketbook.com/gene27-offwego/2611-tb/"
CUTIE_GENERATIONS_TICKETBOOK_DAY = "https://e-ticketbook.com/event/detail/30366/2611016-002/"
CUTIE_GENERATIONS_LAWSON_KEYS = "20261207000002356035,20261207000002356034"
CUTIE_ASIA_TOUR_PERFORMANCES = {
    "2027-04-24": ("神奈川県 ぴあアリーナMM", "https://cutiestreet.asobisystem.com/live_information/detail/48079"),
    "2027-05-09": ("台湾 Zepp New Taipei", "https://cutiestreet.asobisystem.com/live_information/detail/48080"),
    "2027-05-22": ("香港（会場後日発表）", "https://cutiestreet.asobisystem.com/live_information/detail/48081"),
}
SWEET_FC_SECOND_ARTICLE = "https://sweetsteady.asobisystem.com/news/detail/89498"
SWEETEST_STORY_DECEMBER_NEWS = "https://sweetsteady.asobisystem.com/news/detail/96557"
SWEETEST_STORY_DECEMBER_SCHEDULE = "https://sweetsteady.asobisystem.com/live_information/detail/47682"
SWEETEST_STORY_DECEMBER_PROMOTER = "https://sweeteststory.jp/"
SWEETEST_STORY_DECEMBER_PARTS = {
    "15:30": {"part": 1, "openTime": "14:30", "feature": "c096a1bd2a9d62d9f69bffa83187e511"},
    "18:30": {"part": 2, "openTime": "17:30", "feature": "c5e90b25a00125a27f203ce0ea10ffa3"},
}
# This source-driven correction is exercised by the full collector publish path,
# so both performances remain independent after every automated refresh.
FM_AICHI_OFFICIAL = "https://fma.co.jp/f/event/?id=6g2EwJVP"
GIFT_OFFICIAL = "https://www.gift-idol.jp/"
GIFT_MULTI_VENUE = "複数会場（SGCホール有明・TOYOTA ARENA TOKYO）"
GIFT_LOCATIONS = ["東京都 SGC HALL ARIAKE", "東京都 TOYOTA ARENA TOKYO"]
MORE_STAR_7TH_DAY = "2026-11-25"
MORE_STAR_7TH_SCHEDULE = "https://morestar.asobisystem.com/live_information/detail/45677"
MORE_STAR_7TH_NEWS = "https://morestar.asobisystem.com/news/detail/92107"
MORE_STAR_7TH_FC = "https://kawaiilab.asobisystem.com/news/detail/93036"
MORE_STAR_8TH_DAY = "2026-12-22"
MORE_STAR_8TH_NEWS = "https://morestar.asobisystem.com/news/detail/97020"
MORE_STAR_8TH_FC = "https://kawaiilab.asobisystem.com/news/detail/98122"
CANDY_ONLINE_RESCHEDULE_DAY = "2026-12-07"
CANDY_ONLINE_RESCHEDULE_NEWS = "https://candytune.asobisystem.com/news/detail/98402"
CANDY_ONLINE_RESCHEDULE_ID = "known-candy-online-reschedule-20261207"
CANDY_ONLINE_RESCHEDULE_ABSENCE = "https://x.com/CANDY_TUNE_/status/2129757817422881169"
CANDY_ONLINE_RESCHEDULE_BROADCAST = "https://www.youtube.com/live/lWon8UrPJOE"
CANDY_ONLINE_RESCHEDULE_BROADCAST_NOTICE = "https://x.com/CANDY_TUNE_/status/2129868144886067544"
CANDY_ONLINE_RESCHEDULE_TITLE = "CANDY TUNE オンライン特典会 振替実施（桐原美月／村川緋杏の再振替は未定）"
MORE_STAR_DREAMY_ONLINE_DAY = "2026-11-16"
MORE_STAR_DREAMY_ONLINE_SCHEDULE = "https://morestar.asobisystem.com/live_information/detail/47369"
MORE_STAR_DREAMY_ONLINE_TITLE = "☀️Dreamy衣装💫 オンライン特典会"
MORE_STAR_DREAMY_RESCHEDULE_ID = "known-more-star-dreamy-reschedule-20261207"
MORE_STAR_DREAMY_RESCHEDULE_DAY = "2026-12-07"
MORE_STAR_DREAMY_RESCHEDULE_NOTICE = "https://x.com/MORE_STAR_/status/2129201379101250019"
MORE_STAR_DREAMY_BROADCAST_NOTICE = "https://x.com/MORE_STAR_/status/2129805827297132786"
FRUITS_ROLLING_TICKET_SUMMARY = "https://fruitszipper.asobisystem.com/news/detail/43696"
# One annual-course lottery, four separately dated official SCHEDULE pages.
FRUITS_STADIUM_NEWS = "https://fruitszipper.asobisystem.com/news/detail/100377"
FRUITS_STADIUM_WINDOW = ("2026-12-25T12:00", "2027-02-01T23:59")
FRUITS_STADIUM_SHOWS = {
    "2027-06-12": ("https://fruitszipper.asobisystem.com/live_information/detail/47569", "ノエビアスタジアム神戸", "18:00"),
    "2027-06-13": ("https://fruitszipper.asobisystem.com/live_information/detail/47570", "ノエビアスタジアム神戸", "17:30"),
    "2027-07-10": ("https://fruitszipper.asobisystem.com/live_information/detail/47571", "MUFGスタジアム(国立競技場)", "18:00"),
    "2027-07-11": ("https://fruitszipper.asobisystem.com/live_information/detail/47572", "MUFGスタジアム(国立競技場)", "18:00"),
}
FRUITS_STADIUM_SCHEDULE_URLS = {show[0] for show in FRUITS_STADIUM_SHOWS.values()}
FRUITS_CHRISTMAS_SESSION_SHADOW = {
    "eventDate": "2026-12-13",
    "venue": "有明アリーナ",
    "openTime": "14:00",
    "startTime": "16:00",
}
DISASTER_RELIEF_NEWS = "https://fruitszipper.asobisystem.com/news/detail/93365"
DISASTER_RELIEF_PIA = "https://w.pia.jp/t/charityconcert2027/"
DISASTER_RELIEF_ORGANIZER = "https://hearts-as-one.jp/"
DISASTER_RELIEF_PIA_GENERAL = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2671791"
DISASTER_RELIEF_EPLUS_GENERAL = "https://eplus.jp/sf/detail/4639060001-P0030001P021001"
CANDY_ONLINE_20261020_DAY = "2026-10-20"
CANDY_ONLINE_20261020_OFFICIAL = "https://candytune.asobisystem.com/live_information/detail/46277"
CANDY_ONLINE_20261020_GOODS = {
    "https://sukisuki-shop.com/goods/6500000004622",
    "https://sukisuki-shop.com/goods/6500000004623",
}
CANDY_NIIGATA_DAY = "2026-11-17"
CANDY_NIIGATA_VENUE = "新潟県 新潟県民会館 大ホール"
CUTIE_PACIFICO_FC_ARTICLE = "https://cutiestreet.asobisystem.com/news/detail/93831"
FRUITS_SYNERGY_DAY = "2026-11-01"
FRUITS_SYNERGY_OFFICIAL = "https://fruitszipper.asobisystem.com/live_information/detail/44318"
FRUITS_SYNERGY_GOODS = {
    "https://sukisuki-shop.com/goods/6500000004023",
    "https://sukisuki-shop.com/goods/6500000004943",
}
CHRISTMAS_SESSION_OFFICIAL = "https://kawaiilab.asobisystem.com/news/detail/84218"
CHRISTMAS_SESSION_PIA_PRESALE3 = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=30327"
CHRISTMAS_SESSION_PIA_PRESALE4 = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=45715"
CHRISTMAS_SESSION_DAYS = {"2026-12-12", "2026-12-13"}
KAWACOLLE_SHIZUOKA_DAY = "2027-01-10"
KAWACOLLE_SHIZUOKA_NEWS = "https://kawaiilab.asobisystem.com/news/detail/95751"
KAWACOLLE_SHIZUOKA_UPGRADE_NEWS = "https://kawaiilab.asobisystem.com/news/detail/98314"
KAWACOLLE_SHIZUOKA_ORGANIZER = "https://tgc.girlswalker.com/kawacolle/"
KAWACOLLE_SHIZUOKA_GENERAL_NOTICE = "https://prtimes.jp/main/html/rd/p/000001082.000007466.html"
KAWACOLLE_SHIZUOKA_GENERAL_SELLER = "https://ticket.tickebo.jp/sn/kawacolle-shizuoka2027_ip"
KAWACOLLE_SHIZUOKA_SCHEDULES = {
    "https://kawaiilab.asobisystem.com/live_information/detail/47618",
    "https://cutiestreet.asobisystem.com/live_information/detail/47607",
    "https://fruitszipper.asobisystem.com/live_information/detail/47619",
}
CANDY_KYUSHU_LAWSON_SALES = {
    "2026-11-30": {
        "venue": "福岡県 福岡サンパレス",
        "openTime": "17:30", "startTime": "18:30",
        "url": "https://cdn.l-tike.com/order/?gBaseVenueCd=84423&gCarrierCd=01&gEntryMthd=02&gLcode=81986&gPfKey=20260814000002271718&gPfName=%EF%BC%A3%EF%BC%A1%EF%BC%AE%EF%BC%A4%EF%BC%B9%E3%80%80%EF%BC%B4%EF%BC%B5%EF%BC%AE%EF%BC%A5&gScheduleNo=1",
        "applicationStatus": "sold_out",
    },
    "2026-12-01": {
        "venue": "大分県 大分iichikoグランシアタ",
        "openTime": "17:30", "startTime": "18:30",
        "url": "https://l-tike.com/order/?gBaseVenueCd=88097&gCarrierCd=08&gEntryMthd=02&gLcode=81987&gPfKey=20260814000002271719&gPfName=%EF%BC%A3%EF%BC%A1%EF%BC%AE%EF%BC%A4%EF%BC%B9%E3%80%80%EF%BC%B4%EF%BC%B5%EF%BC%AE%EF%BC%A5&gScheduleNo=1",
        "applicationStatus": "observed",
    },
}
SWEET_IDOL_HALLOWEEN_DAY = "2026-10-30"
SWEET_IDOL_HALLOWEEN_SCHEDULE = "https://sweetsteady.asobisystem.com/live_information/detail/46633"
SWEET_IDOL_HALLOWEEN_OFFICIAL = "https://idolhalloweenjapan.com/"
SWEET_IDOL_HALLOWEEN_TICKET = "https://ticketdive.com/event/IHJ2026"
MORE_STAR_PACIFICO_DAY = "2026-11-03"
MORE_STAR_PACIFICO_SCHEDULE = "https://morestar.asobisystem.com/live_information/detail/46447"
MORE_STAR_PACIFICO_NEWS = "https://morestar.asobisystem.com/news/detail/93714"
MORE_STAR_PACIFICO_HMV = "https://img.hmv.co.jp/cont/online/morestarevent_lp/"
CUTIE_MORE_PACIFICO_NEWS = "https://cutiestreet.asobisystem.com/news/detail/93713"
CUTIE_PACIFICO_SCHEDULE = "https://cutiestreet.asobisystem.com/live_information/detail/45469"
CUTIE_PACIFICO_HMV = "https://img.hmv.co.jp/cont/online/cutielandevent_lp/"
CUTIE_PACIFICO_LOTTERY_NEWS = "https://cutiestreet.asobisystem.com/news/detail/94146"
MORE_STAR_PACIFICO_SECOND_NEWS = "https://morestar.asobisystem.com/news/detail/94386"
MORE_STAR_PACIFICO_SECOND_HMV = "https://img.hmv.co.jp/cont/online/morestar17354910/"
CANDY_AICHI_SAME_DAY_NEWS = "https://candytune.asobisystem.com/news/detail/94161"
CANDY_AICHI_SCHEDULE = "https://candytune.asobisystem.com/live_information/detail/40733"
CANDY_FUKUOKA_SAME_DAY_NEWS = "https://candytune.asobisystem.com/news/detail/98093"
CANDY_FUKUOKA_SCHEDULE = "https://candytune.asobisystem.com/live_information/detail/40740"
CANDY_TOKYO_GOODS_NEWS = "https://candytune.asobisystem.com/news/detail/98099"
CANDY_TOKYO_GOODS_RESERVATIONS = {
    "2026-12-08": {
        "applyStart": "2026-12-04T12:00",
        "useStart": "13:30", "useEnd": "15:30",
        "openTime": "17:30", "startTime": "19:00",
    },
    "2026-12-09": {
        "applyStart": "2026-12-04T20:00",
        "useStart": "13:00", "useEnd": "15:00",
        "openTime": "17:00", "startTime": "18:30",
    },
}
CUTIE_FUKUOKA_TOUR = "https://cutiestreet.asobisystem.com/feature/autumntour"
CUTIE_FUKUOKA_PIA = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669981"
CUTIE_FUKUOKA_DAYS = {
    "2026-10-28": {
        "schedule": "https://cutiestreet.asobisystem.com/live_information/detail/40362",
        "openTime": "16:00", "startTime": "18:00", "applyEnd": "2026-10-27T23:59",
    },
    "2026-10-29": {
        "schedule": "https://cutiestreet.asobisystem.com/live_information/detail/40363",
        "openTime": "15:00", "startTime": "17:00", "applyEnd": "2026-10-28T23:59",
    },
}

MORE_STAR_PACIFICO_PARTS = [
    {"part": "第1部", "content": "個別2ショットチェキ撮影会", "start": "10:00", "end": "11:00", "receptionStart": "09:45", "receptionEnd": "10:40"},
    {"part": "第2部", "content": "個別2ショットチェキ撮影会", "start": "11:20", "end": "12:20", "receptionStart": "11:05", "receptionEnd": "12:00"},
    {"part": "第3部", "content": "個別2ショットチェキ撮影会", "start": "12:50", "end": "13:50", "receptionStart": "12:35", "receptionEnd": "13:30"},
    {"part": "第4部", "content": "個別2ショットチェキ撮影会", "start": "15:00", "end": "16:00", "receptionStart": "14:45", "receptionEnd": "15:40"},
    {"part": "第5部", "content": "個別2ショットチェキ撮影会", "start": "16:30", "end": "17:30", "receptionStart": "16:15", "receptionEnd": "17:10"},
    {"part": "第6部", "content": "個別2ショットチェキ撮影会", "start": "17:50", "end": "18:50", "receptionStart": "17:35", "receptionEnd": "18:30"},
]

HAKATA_PARTS = [
    {"part": "第1部", "content": "2ショットチェキ撮影会（FC限定）", "start": "10:00", "end": "11:00", "receptionStart": "09:40", "receptionEnd": "10:40"},
    {"part": "第2部", "content": "プリントチェキお渡し会", "start": "11:20", "end": "12:20", "receptionStart": "11:00", "receptionEnd": "12:00"},
    {"part": "第3部", "content": "2ショットチェキ撮影会（FC限定）", "start": "13:20", "end": "14:20", "receptionStart": "13:00", "receptionEnd": "14:00"},
    {"part": "第4部", "content": "プリントチェキお渡し会", "start": "14:40", "end": "15:40", "receptionStart": "14:20", "receptionEnd": "15:20"},
    {"part": "第5部", "content": "プリントチェキお渡し会", "start": "16:40", "end": "17:40", "receptionStart": "16:20", "receptionEnd": "17:20"},
    {"part": "第6部", "content": "2ショットチェキ撮影会（FC限定）", "start": "18:00", "end": "19:00", "receptionStart": "17:40", "receptionEnd": "18:40"},
]

IG_SCHEDULE = [
    {"date": "2026-11-28", "venue": "愛知県 IGアリーナ", "openTime": "16:00", "startTime": "18:00"},
    {"date": "2026-11-29", "venue": "愛知県 IGアリーナ", "openTime": "14:30", "startTime": "16:30"},
]


def _urls(event: dict) -> list[str]:
    values: list[str] = []
    for value in [event.get("url"), *(event.get("urls") or [])]:
        text = str(value or "").strip()
        if text and text not in values:
            values.append(text)
    return values


def _day(event: dict) -> str:
    return str(event.get("eventDate") or "")[:10]


def _reconcile_tgc_shizuoka_main_cast(events: list[dict]) -> int:
    """Distinguish the Jan 9 live acts from individual runway appearances."""
    artist = "https://tgc.girlswalker.com/shizuoka/2027/artist/"
    models = "https://tgc.girlswalker.com/shizuoka/2027/model/"
    organizer = "https://tgc.girlswalker.com/shizuoka/2027/"
    anchor = "https://fruitszipper.asobisystem.com/live_information/detail/47463"
    canonical = "SDGs推進 TGC しずおか 2027 by TOKYO GIRLS COLLECTION"
    changed = 0
    for row in events:
        if not (_day(row) == "2027-01-09" and row.get("group") == "KAWAII LAB.合同"
                and "TGC しずおか 2027" in str(row.get("eventTitle") or row.get("title") or "")
                and {organizer, anchor}.intersection(_urls(row))):
            continue
        before = deepcopy(row)
        row.update(
            title=canonical, eventTitle=canonical,
            displayTitle="SDGs推進 TGC しずおか 2027（ライブ：CUTIE STREET・櫻井優衣／モデル出演あり）",
            participants=["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET"],
            eventScope="external",
            urls=list(dict.fromkeys([*_urls(row), organizer, artist, models])),
            performanceFactSources=list(dict.fromkeys([organizer, artist, models, *(row.get("performanceFactSources") or [])])),
        )
        changed += row != before
    return changed


def _add_tgc_shizuoka_second_upgrades(events: list[dict]) -> int:
    """Only Jan 9: organizer ticket sections are separate from Jan 10's FC upgrade."""
    organizer = "https://tgc.girlswalker.com/shizuoka/2027/"
    details = organizer + "ticket/"
    group_schedule = "https://fruitszipper.asobisystem.com/live_information/detail/47463"
    dticket = "https://dticket.docomo.ne.jp/event/venue/270109TGCS01"
    board = "https://ticket.tickebo.jp/show/event.html?info=17238"
    # The seller and organizer disagree on the base ticket's purchase
    # eligibility cutoff, not on when this upgrade lottery closes.
    rounds = [
        ("board", "ticket-board", board, board, "18:00", None,
         "第2弾アップグレード抽選（ticket board／購入条件は販売元を確認）",
         "指定席購入済みの方が対象。元の指定席購入期限は販売元に12/13、主催案内に12/20と記載。販売元の条件を確認してください。"),
        ("d", "d-ticket", "https://dticket.docomo.ne.jp/lottery/7HJVhnPs4T_YIVz94nMy7LLga3gw9V40K2n6Rae2Uo4=",
         dticket, "15:00", "2026-12-24T22:00",
         "第2弾アップグレード抽選（d ticket／対象の指定席購入者限定）",
         "12/20 23:59までに対象の指定席を購入済みで、アップグレードチケットをお持ちでない方。"),
    ]
    changed = 0
    for row in events:
        if not (_day(row) == "2027-01-09" and row.get("group") == "KAWAII LAB.合同"
                and row.get("eventScope") == "external" and row.get("startTime") == "14:00"
                and "TGC しずおか 2027" in str(row.get("eventTitle") or row.get("title") or "")
                and {organizer, group_schedule}.intersection(_urls(row))):
            continue
        before = deepcopy(row)
        offers = list(row.get("offers") or [])
        for slug, provider, url, seller, start, payment, label, notice in rounds:
            ident = "tgc-shizuoka-20270109-upgrade2-" + slug
            existing = next((o for o in offers if isinstance(o, dict) and
                             (o.get("sourceRowId") == ident or o.get("url") == url)), None)
            if existing is not None:
                continue
            offers.append(dict(
                sourceRowId=ident, ticketType=label, ticketNotice=notice,
                url=url, urls=list(dict.fromkeys([url, seller, details])),
                provider=provider, ticketProvider=provider,
                sourceType="official-ticket", primarySource="official",
                sourceChannel="known-official-correction", sourcePublishedAt="2026-12-09",
                applyStart="2026-12-11T" + start, applyEnd="2026-12-20T23:59",
                resultDate="2026-12-23T15:00", resultDateSource=seller,
                applicationStartVerified=True, applicationWindowVerified=True,
                applicationWindowSource=details, deadlineVerified=True, deadlineSource=seller,
                **({"paymentEnd": payment} if payment else {}),
            ))
        row.update(offers=offers, applicationDisplayMode="offers", applicationStatus="offers")
        changed += row != before
    return changed


def _reconcile_tgc_spring_runway(events: list[dict], *, as_of: str | None = None) -> int:
    """Unify the March 6 five-group stage and runway roles on one external card."""
    anchor = "https://candytune.asobisystem.com/live_information/detail/47659"
    organizer = "https://tgc.girlswalker.com/27ss/"
    details = organizer + "ticket/"
    models = organizer + "model/"
    artists = organizer + "artist/"
    lineup = "https://x.com/CUTIE_STREET_/status/2133049481436278814"
    groups = ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"]
    card = "https://www.aeon.co.jp/campaign/lp/tgc/ticket_presale/"
    # The issuer's March 6 price panel marks the card allotment Sold Out,
    # not the other vendors. The observation is not a sale cutoff.
    checked = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    card_panel = ("https://www.aeon.co.jp/-/media/AeonCard/campaign/lp/tgc/"
                  "ticket_presale/20261225/images/price_event-01_sp.png")
    dticket = "https://dticket.docomo.ne.jp/event/venue/270306TGCT01"
    tickebo = "https://ticket.tickebo.jp/sn/tgc27ss-ip"
    rounds = [
        ("premium-special", "TGC Premium会員特別先行（抽選）", details, "2026-09-19T22:00", "2026-09-21T23:59", "2026-09-30T10:00", None),
        ("venue-special", "会場限定 特別先行（抽選）", details, "2026-09-20T10:00", "2026-09-21T23:59", "2026-09-30T10:00", None),
        ("card-special", "TGC CARD特別先行（抽選）", details, "2026-09-20T10:00", "2026-09-21T23:59", "2026-09-30T10:00", None),
        ("general-special", "一般特別先行（抽選）", details, "2026-09-20T10:00", "2026-09-21T23:59", "2026-09-30T10:00", None),
        ("premium", "TGC Premium会員先行（抽選）", details, "2026-11-19T10:00", "2026-11-22T23:59", "2026-11-28T18:00", None),
        ("card", "TGC CARD先行（先着）", card, "2026-11-28T10:00", None, None, "TGC CARD会員限定。AEON Payアプリ内の案内から購入。予定枚数に達し次第終了。"),
        ("d-presale", "d ticket先行（抽選）", dticket, "2026-11-28T10:00", "2026-12-06T23:59", "2026-12-12T18:00", None),
        ("line1", "TGC公式LINE先行第一弾（抽選）", details, "2026-12-11T10:00", "2026-12-19T23:59", "2026-12-26T18:00", "TGC公式LINEの友だち限定。受付方法は主催者の案内を確認。"),
        ("line2", "TGC公式LINE先行第二弾（抽選）", details, "2027-01-06T10:00", "2027-01-11T23:59", "2027-01-16T18:00", "TGC公式LINEの友だち限定。受付方法は主催者の案内を確認。"),
        ("premium-upgrade", "TGC Premiumアップグレード（抽選・＋5,000円／先行購入済みで申込期間と公演当日とも有効会員の方）",
         details, "2027-01-06T10:00", "2027-01-17T23:59", "2027-01-23T10:00",
         "先行販売でチケットを購入済みの方限定。申込期間と開催当日の両方でTGC Premiumの有効会員であること。"),
        ("board-general", "ticket board 一般販売（先着）", tickebo, "2027-01-23T10:00", None, None, None),
        ("d-general", "d ticket 一般販売（先着）", dticket, "2027-01-23T10:00", None, None, None),
    ]
    changed = 0
    for row in events:
        if not (_day(row) == "2027-03-06" and row.get("group") in {"CANDY TUNE", "KAWAII LAB.合同"}
                and "TGC 2027 S/S" in str(row.get("eventTitle") or row.get("title") or "")
                and anchor in _urls(row)):
            continue
        before = deepcopy(row)
        row.update(
            group="KAWAII LAB.合同",
            eventTitle="マイナビ TGC 2027 S/S",
            displayTitle="マイナビ TGC 2027 S/S（カワラボ5組スペシャルライブ／モデル出演：立花琴未・櫻井優衣・鎮西寿々歌）",
            participants=groups,
            eventScope="external",
            urls=list(dict.fromkeys([*_urls(row), organizer, models, artists, details, lineup])),
            performanceFactSources=list(dict.fromkeys([organizer, models, artists, lineup, anchor, *(row.get("performanceFactSources") or [])])),
        )
        # The merged record can inherit an untimed FRUITS ZIPPER article.
        # Preserve the organizer's doors/show times when dropping artist twins.
        if row.get("openTime") in (None, "", "12:00") and row.get("startTime") in (None, "", "14:00"):
            row.update(openTime="12:00", startTime="14:00")
        existing = list(row.get("offers") or [])
        signatures = {(o.get("url"), o.get("applyStart"), o.get("applyEnd"), o.get("ticketType"))
                      for o in existing if isinstance(o, dict)}
        for slug, label, url, start, end, result, method in rounds:
            if (url, start, end, label) in signatures:
                continue
            offer = dict(
                sourceRowId="tgc-spring-20270306-" + slug,
                ticketType=label, url=url, urls=list(dict.fromkeys([url, details])),
                provider="official", primarySource="official", sourceType="official-ticket",
                sourceChannel="known-official-correction",
                applyStart=start, applyEnd=end, applicationWindowVerified=True,
                applicationWindowSource=details, applicationStartVerified=True,
            )
            if end:
                offer.update(deadlineVerified=True, deadlineSource=details)
            else:
                offer["windowCompleteness"] = "start-only"
            if result:
                offer.update(resultDate=result, resultDateSource=details)
            if method:
                offer["purchaseMethod"] = method
            existing.append(offer)
        # Refresh carried-over offers too: a matching signature skips insertion.
        if checked[:16] >= "2027-01-01T03:55":
            for i, offer in enumerate(existing):
                if (isinstance(offer, dict) and offer.get("url") == card
                        and offer.get("ticketType") == "TGC CARD先行（先着）"
                        and offer.get("applyStart") == "2026-11-28T10:00"):
                    existing[i] = dict(
                        offer, applicationStatus="sold_out", soldOutObserved=True,
                        purchaseMethod="TGC CARD会員限定の先行販売は予定枚数終了。",
                        urls=list(dict.fromkeys([card, details, *(offer.get("urls") or []), card_panel])),
                    )
        row.update(offers=existing, applicationDisplayMode="offers", applicationStatus="offers")
        changed += row != before
    # A later group schedule can repeat this exact festival, but is not a
    # second performance. Preserve its source; do not swallow independent sales.
    canonical = next((r for r in events if _day(r) == "2027-03-06"
                      and r.get("group") == "KAWAII LAB.合同"
                      and anchor in _urls(r) and artists in _urls(r)), None)
    if canonical is not None:
        twins = []
        for r in events:
            if r is canonical or _day(r) != "2027-03-06" or r.get("group") not in [*groups, "KAWAII LAB.合同"]:
                continue
            title = unicodedata.normalize("NFKC", str(r.get("eventTitle") or r.get("title") or ""))
            if not ("マイナビ" in title and re.search(r"(?:TGC|東京ガールズコレクション)\s*2027\s*(?:S\s*/\s*S|SPRING\s*/\s*SUMMER)", title, re.I)
                    and "代々木競技場" in str(r.get("venue") or "")
                    and any(u in _urls(r) for u in (organizer, artists, models))
                    and r.get("sourceType") == "official-schedule" and not r.get("offers")
                    and not r.get("applyStart") and not r.get("applyEnd")
                    and r.get("startTime") in {None, "", "14:00"}):
                continue
            twins.append(r)
        if twins:
            urls = [u for r in twins for u in _urls(r)]
            canonical["urls"] = list(dict.fromkeys([*_urls(canonical), *urls]))
            canonical["performanceFactSources"] = list(dict.fromkeys([*canonical["performanceFactSources"], *urls]))
            events[:] = [r for r in events if not any(r is twin for twin in twins)]
            changed += len(twins)
    return changed


def _reconcile_super_live_audience(events: list[dict]) -> tuple[list[dict], int]:
    """A single joint live performance with six verified FC audience routes."""
    day = "2026-12-25"
    venue = "千葉県 幕張メッセ イベントホール"
    ident = "music-station-super-live-20261225-kawaiilab"
    organizer = "https://www.tv-asahi.co.jp/music/superlive2026/"
    facts = [
        ("kawaii-lab", "KAWAII LAB.合同", "カワラボFC", "kawaiilab", "98556"),
        ("fruits-zipper", "FRUITS ZIPPER", "FRUITS ZIPPER FC", "fruitszipper", "98738"),
        ("candy-tune", "CANDY TUNE", "CANDY TUNE FC", "candytune", "98740"),
        ("sweet-steady", "SWEET STEADY", "SWEET STEADY FC", "sweetsteady", "98741"),
        ("cutie-street", "CUTIE STREET", "CUTIE STREET FC", "cutiestreet", "98742"),
        ("more-star", "MORE STAR", "MORE STAR FC", "morestar", "98743"),
    ]
    sources = [f"https://{host}.asobisystem.com/news/detail/{article}"
               for _, _, _, host, article in facts]
    source_set = set(sources)
    matches = [
        row for row in events
        if _day(row) == day and (
            row.get("id") == ident or (
                (row.get("group") in {v[1] for v in facts})
                and any("SUPER LIVE 2026" in str(row.get(k) or "") for k in ("title", "eventTitle"))
                and source_set.intersection(_urls(row))
            )
        )
    ]
    if not matches:
        return events, 0
    offers = []
    for (slug, group, label, _, _), url in zip(facts, sources):
        offers.append({
            "sourceRowId": f"{ident}-{slug}", "sourceGroup": group,
            "ticketType": f"{label} 番組観覧抽選（有料会員本人・18歳以上）",
            "provider": "official", "url": url, "urls": [url],
            # Each notice gives the deadline, but not an exact start date/time.
            "applyEnd": "2026-12-13T23:59", "deadlineVerified": True,
            "deadlineSource": url, "applicationWindowVerified": True,
            "applicationWindowSource": url, "windowCompleteness": "end-only",
            "sourceType": "official-ticket", "primarySource": "official",
            "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-12-08",
        })
    existing = {offer["sourceRowId"] for offer in offers}
    for row in matches:
        for offer in row.get("offers") or []:
            if (isinstance(offer, dict) and offer.get("url")
                    and offer.get("url") not in source_set
                    and offer not in offers
                    and offer.get("sourceRowId") not in existing):
                offers.append(deepcopy(offer))
    title = "ミュージックステーション SUPER LIVE 2026"
    row = {
        "id": ident, "group": "KAWAII LAB.合同", "participants": [v[1] for v in facts[1:]],
        "title": title, "eventTitle": title, "eventDate": day, "venue": venue,
        "openTime": "15:00", "startTime": "16:30", "endTime": "23:10",
        "schedule": [{"date": day, "venue": venue, "openTime": "15:00", "startTime": "16:30"}],
        "eventScope": "external", "url": sources[0], "urls": [*sources, organizer],
        "performanceFactSources": [organizer, sources[0]], "organizer": "テレビ朝日",
        "ticketType": "現在受付なし", "applicationStatus": "none",
        "applicationDisplayMode": "offers", "offers": offers,
        "sourceType": "official", "primarySource": "official",
        "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-12-08",
    }
    if matches == [row]:
        return events, 0
    return [e for e in events if e not in matches] + [row], 1


def _reconcile_record_awards_audience(events: list[dict]) -> tuple[list[dict], int]:
    """Publish the broadcaster's physical audience lottery, not the TV listing."""
    day = "2026-12-30"
    ident = "japan-record-awards-68-20261230"
    booking = "https://www.tbs.co.jp/kanran/check/26_68th_recordaward.html"
    official = "https://www.tbs.co.jp/recordaward/"
    awards = "https://www.jacompa.or.jp/record/68.php"
    artists = [
        "https://fruitszipper.asobisystem.com/news/detail/97197",
        "https://cutiestreet.asobisystem.com/news/detail/98224",
        "https://x.com/KAWAII__LAB/status/2128000537245466731",
    ]
    groups = ["FRUITS ZIPPER", "SWEET STEADY", "CUTIE STREET"]
    verified_urls = {booking, official, awards, *artists}
    matches = [
        row for row in events if _day(row) == day and (
            row.get("id") == ident or (
                row.get("group") in {"KAWAII LAB.合同", *groups}
                and any("第68回" in str(row.get(k) or "") and "日本レコード大賞" in str(row.get(k) or "")
                        for k in ("title", "eventTitle"))
                and verified_urls.intersection(_urls(row))
            )
        )
    ]
    offer = {
        "sourceRowId": f"{ident}-tbs", "sourceGroup": "KAWAII LAB.合同",
        "ticketType": "TBS 番組観覧抽選（小1以上・小中学生は保護者同伴）",
        "provider": "official", "url": booking, "urls": [booking],
        # TBS publishes a noon deadline, not an exact opening timestamp.
        "applyEnd": "2026-12-14T12:00", "deadlineVerified": True, "deadlineSource": booking,
        "applicationWindowVerified": True, "applicationWindowSource": booking,
        "windowCompleteness": "end-only", "sourceType": "official-ticket",
        "primarySource": "official", "sourceChannel": "known-official-correction",
    }
    offers = [offer]
    for row in matches:
        for existing in row.get("offers") or []:
            if (isinstance(existing, dict) and existing.get("url")
                    and existing["url"] != booking
                    and existing.get("sourceRowId") != offer["sourceRowId"] and existing not in offers):
                offers.append(deepcopy(existing))
    venue = "東京都 新国立劇場 中劇場"
    title = "第68回 輝く！日本レコード大賞"
    result = {
        "id": ident, "group": "KAWAII LAB.合同", "participants": groups,
        "title": title, "eventTitle": title, "eventDate": day, "venue": venue,
        "openTime": "16:30", "startTime": "17:30", "endTime": "22:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "16:30", "startTime": "17:30"}],
        "eventScope": "external", "organizer": "TBS・日本作曲家協会",
        "url": official, "urls": [official, booking, awards, *artists],
        "performanceFactSources": [booking, awards],
        "ticketType": "現在受付なし", "applicationStatus": "none",
        "applicationDisplayMode": "offers", "offers": offers,
        "sourceType": "official", "primarySource": "official", "sourceChannel": "known-official-correction",
    }
    if matches == [result]:
        return events, 0
    return [row for row in events if row not in matches] + [result], 1


def _reconcile_candy_external_admission(events: list[dict]) -> tuple[list[dict], int]:
    """Attach admission from the actual host, not the artist's appearance notice."""
    group = "CANDY TUNE"
    specs = (
        (
            "known-candy-nhk-takasaki-20270124", "2027-01-24", "NHKのど自慢（群馬県高崎市）",
            "群馬県 群馬音楽センター", "11:00", "11:50",
            "https://www.event.nhk.or.jp/e-portal/detail.html?id=4756",
            "https://www.event.nhk.or.jp/e-portal/detail.html?id=4759",
            "https://www.city.takasaki.gunma.jp/page/98221.html",
            "https://x.com/CANDY_TUNE_/status/2132694639740162244",
            "NHK 番組観覧（無料・抽選）", None, "2026-12-15T23:59",
        ),
        (
            "known-candy-bleague-day2-20270116", "2027-01-16",
            "りそなグループ B.LEAGUE ALL-STAR GAME WEEKEND 2027 IN AICHI-NAGOYA DAY2",
            "愛知県 IGアリーナ", "12:30", "14:00",
            "https://www.bleague.jp/news_detail/id=668958",
            "https://ticket.bleague.jp/events/special-events/E8tmWIF81VV0CB7lsatD",
            "https://www.bleague.jp/all-stargame2027/ticket/",
            "https://candytune.asobisystem.com/live_information/detail/48756",
            "B.LEAGUEチケット 一般販売（DAY2）", "2026-12-02T19:15", None,
        ),
    )
    out = list(events)
    changed = 0
    for ident, day, title, venue, doors, starts, host, apply, terms, artist, label, begin, end in specs:
        day2 = ident == "known-candy-bleague-day2-20270116"
        # Keep the old multi-day selector as provenance, but link directly to
        # the correct day instead of offering DAY1/3 and the press conference.
        destination = "https://ticket.bleague.jp/clubs/bl/events/zimKhgBF9leQiBNBn6As" if day2 else apply
        identity_sources = {host, terms, artist, apply, destination}
        old = [r for r in out if _day(r) == day and r.get("group") == group
               and not any(date != day for date in (r.get("eventDates") or []))
               and (r.get("id") == ident or bool(identity_sources.intersection(_urls(r))))]
        ref = ident + "-admission"
        offer = {
            "sourceRowId": ref, "sourceGroup": group, "ticketType": label,
            "provider": "official", "url": apply, "urls": [apply, terms],
            "sourceType": "official-ticket", "primarySource": "official",
            "sourceChannel": "known-official-correction",
            "applicationWindowVerified": True, "applicationWindowSource": terms,
        }
        if begin:
            offer.update(applyStart=begin, applicationStartVerified=True, windowCompleteness="start-only")
        if end:
            offer.update(applyEnd=end, deadlineVerified=True, deadlineSource=terms, windowCompleteness="end-only")
        offers = [offer]
        if day2:
            offer.update(url=destination, urls=[destination, terms, apply])
            # The league explicitly opens resale purchases 45 minutes after
            # the public sale (not the Dolphins FC sale). Listings vary.
            resale = dict(offer, sourceRowId=ident + "-resale", applyStart="2026-12-02T20:00",
                          ticketType="公式リセール（DAY2・出品時のみ購入可）")
            offers.append(resale)
        elif ident == "known-candy-nhk-takasaki-20270124":
            # NHK 4759: winning passes are mailed around Jan 6, not a
            # uniform draw announcement. Only rejection emails have a
            # lower time bound. Never turn either into a sale/result band.
            delivery = "当選者には1/6頃に入場整理券を発送。落選者には1/7 15:00以降にメールで通知。"
            offer["resultDeliveryNotice"] = delivery
            offers.append({
                "sourceRowId": ident + "-delivery", "ticketType": "観覧抽選の結果通知",
                "provider": "official", "url": apply, "urls": [apply],
                "sourceType": "official", "primarySource": "official",
                "sourceChannel": "known-official-correction",
                "applicationDisplayMode": "notice-only", "applicationStatus": "observed",
                "ticketNotice": delivery,
            })
        for r in old:
            for entry in (r.get("offers") or ([r] if r.get("applyStart") or r.get("applyEnd") else [])):
                if not isinstance(entry, dict) or not entry.get("url"):
                    continue
                if entry.get("sourceRowId") == ident + "-delivery" and not day2:
                    continue  # Same NHK URL, but this is information only.
                target = None
                if day2 and entry.get("sourceRowId") == resale["sourceRowId"]:
                    target = resale
                elif entry.get("sourceRowId") == ref:
                    target = offer
                elif entry.get("url") in {apply, destination}:
                    # A single seat map serves both windows. Do not propagate
                    # a closure across them or swallow a later allocation.
                    if not day2 or entry.get("applyStart") == begin:
                        target = offer
                    elif entry.get("applyStart") == resale["applyStart"]:
                        target = resale
                if target is not None:
                    for field in ("applicationStatus", "resultDate", "resultDateSource", "paymentEnd"):
                        if entry.get(field) and (field != "applicationStatus" or
                                                entry[field] in {"sold_out", "ended", "closed"}):
                            target.setdefault(field, entry[field])
                    if (day2 and entry.get("deadlineVerified") and entry.get("deadlineSource")
                            and str(entry.get("applyEnd") or "") > target["applyStart"]):
                        target.update(applyEnd=entry["applyEnd"], deadlineVerified=True,
                                      deadlineSource=entry["deadlineSource"], windowCompleteness="full")
                elif entry not in offers:
                    offers.append(deepcopy(entry))
        # The official index restores its original source row if its
        # representedBy ID goes missing, even when the replacement has the
        # same URL. Preserve that exact artist-schedule identity for DAY2.
        event_id = "0bdecace01391a7b" if day2 else ident
        row = {
            "id": event_id, "group": group, "title": title, "eventTitle": title,
            "eventDate": day, "eventDates": [day], "eventCount": 1, "venue": venue,
            "openTime": doors, "startTime": starts,
            "schedule": [{"date": day, "venue": venue, "openTime": doors, "startTime": starts}],
            "eventScope": "external", "eventScopeSourceUrl": host, "sourceType": "official-schedule",
            "primarySource": "official", "sourceChannel": "known-official-correction",
            "url": host, "urls": [host, artist, terms, apply], "performanceFactSources": [host, terms],
            "entityType": "performance", "performanceEntityVersion": 1,
            "ticketType": "現在受付なし", "applicationDisplayMode": "offers", "offers": offers,
        }
        if day2:
            row["urls"].append(destination)
            # The league gives a halftime slot, not a wall-clock time for the artist.
            row["festivalTimetableUrl"] = host
            row["artistAppearances"] = [{
                "group": group, "time": "ハーフタイム",
                "stage": "U18オールスター戦・試合開始17:10予定",
            }]
        if old != [row]:
            out = [r for r in out if r not in old] + [row]
            changed += 1
    return (out, changed) if changed else (events, 0)


def _is_kawacolle_shizuoka(event: dict) -> bool:
    """Identify only the verified 2027-01-10 joint Shizuoka performance."""
    if _day(event) != KAWACOLLE_SHIZUOKA_DAY:
        return False
    title = str(event.get("eventTitle") or event.get("title") or "")
    urls = set(_urls(event))
    return (
        "ツインメッセ静岡" in str(event.get("venue") or "")
        and (
            "COLLECTION SHIZUOKA 2027" in title
            or "カワコレTGC静岡" in title
            or KAWACOLLE_SHIZUOKA_NEWS in urls
            or bool(urls.intersection(KAWACOLLE_SHIZUOKA_SCHEDULES))
        )
    )


def _kawacolle_shizuoka_offers() -> list[dict]:
    """Return the organizer-verified ticket rounds without guessing payment dates."""
    rows = [
        ("KAWAII LAB.合同", "KAWAII LAB. OFFICIAL FANCLUB先行", "2026-11-17T18:00", "2026-11-22T23:59", "2026-11-26T18:00"),
        ("FRUITS ZIPPER", "FRUITS ZIPPER FC先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("CANDY TUNE", "CANDY TUNE FC先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("SWEET STEADY", "SWEET STEADY FC先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("CUTIE STREET", "CUTIE STREET FC先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("MORE STAR", "MORE STAR FC先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("TGC Premium", "TGC Premium会員先行", "2026-11-26T10:00", "2026-11-29T23:59", "2026-12-03T18:00"),
        ("TGC公式LINE", "TGC公式LINE先行", "2026-12-03T10:00", "2026-12-06T23:59", "2026-12-09T18:00"),
        ("KAWAII LAB. upgrade", "アップグレード抽選（KAWAII LAB. OFFICIAL FANCLUB先行購入者限定）", "2026-12-05T18:00", "2026-12-11T23:59", "2026-12-16T18:00"),
    ]
    offers = []
    for source_group, ticket_type, apply_start, apply_end, result_date in rows:
        slug = re.sub(r"[^a-z0-9]+", "-", source_group.casefold()).strip("-") or "joint"
        offers.append({
            "sourceRowId": f"known-kawacolle-shizuoka-20270110-{slug}",
            "sourceGroup": "KAWAII LAB.合同" if source_group == "KAWAII LAB. upgrade" else source_group,
            "provider": "official",
            "ticketType": ticket_type,
            "url": KAWACOLLE_SHIZUOKA_UPGRADE_NEWS if source_group == "KAWAII LAB. upgrade" else KAWACOLLE_SHIZUOKA_ORGANIZER,
            "urls": ([KAWACOLLE_SHIZUOKA_UPGRADE_NEWS, KAWACOLLE_SHIZUOKA_ORGANIZER]
                     if source_group == "KAWAII LAB. upgrade" else [KAWACOLLE_SHIZUOKA_ORGANIZER, KAWACOLLE_SHIZUOKA_NEWS]),
            "applyStart": apply_start,
            "applyEnd": apply_end,
            "resultDate": result_date,
            "applicationWindowVerified": True,
            "applicationWindowSource": KAWACOLLE_SHIZUOKA_ORGANIZER,
            "deadlineVerified": True,
            "deadlineSource": KAWACOLLE_SHIZUOKA_ORGANIZER,
            "resultDateSource": KAWACOLLE_SHIZUOKA_ORGANIZER,
            "sourceType": "official-organizer",
            "primarySource": "official",
            "sourceChannel": "known-official-correction",
            **({"sourcePublishedAt": "2026-11-17"} if source_group != "KAWAII LAB. upgrade" else {}),
        })
    # The official FC notice links the members-only form for this same round.
    second_upgrade = "https://kawaiilab.asobisystem.com/feature/a97f221cbd9315c5922ebd72334186da?_normalbrowse_=1"
    second_notice = "https://kawaiilab.asobisystem.com/news/detail/99565"
    offers.append({
        "sourceRowId": "known-kawacolle-shizuoka-20270110-upgrade-round-2",
        "sourceGroup": "KAWAII LAB.合同",
        "provider": "official",
        "ticketType": "アップグレード抽選 第2弾（KAWAII LAB. FC先行購入者・未取得者限定）",
        "url": second_upgrade,
        "urls": [second_upgrade, second_notice, KAWACOLLE_SHIZUOKA_ORGANIZER + "#sec_ticket"],
        "applyStart": "2026-12-18T18:00",
        "applyEnd": "2026-12-20T23:59",
        "resultDate": "2026-12-23T15:00",
        "applicationWindowVerified": True,
        "deadlineVerified": True,
        "applicationWindowSource": second_notice,
        "deadlineSource": second_notice,
        "resultDateSource": second_notice,
        "sourceType": "official-fc",
        "primarySource": "official",
        "sourceChannel": "known-official-correction",
    })
    # The organizer links this exact ticket board sale; seller event 17186 /
    # round 21434 independently confirms Jan 10, venue, and both timestamps.
    offers.append({
        "sourceRowId": "known-kawacolle-shizuoka-20270110-ticket-board-general",
        "sourceGroup": "KAWAII LAB.合同",
        "provider": "official", "ticketType": "一般発売（先着・ticket board）",
        "url": KAWACOLLE_SHIZUOKA_GENERAL_SELLER,
        "urls": [KAWACOLLE_SHIZUOKA_GENERAL_SELLER, KAWACOLLE_SHIZUOKA_ORGANIZER, KAWACOLLE_SHIZUOKA_GENERAL_NOTICE],
        "applyStart": "2026-12-09T18:00", "applyEnd": "2027-01-09T23:59",
        "applicationWindowVerified": True, "deadlineVerified": True,
        "applicationWindowSource": KAWACOLLE_SHIZUOKA_GENERAL_NOTICE,
        "deadlineSource": KAWACOLLE_SHIZUOKA_GENERAL_NOTICE,
        "sourceType": "official-organizer", "primarySource": "official",
        "sourceChannel": "known-official-correction",
    })
    return offers


def _collapse_kawacolle_shizuoka(events: list[dict]) -> tuple[list[dict], int]:
    """Publish one joint performance for the one physical Shizuoka event.

    The central NEWS collector emitted one row per participant, while group
    schedule collectors emitted additional rows with a missing time and, for
    CUTIE STREET, mistook OPEN 12:00 for START 12:00. The organizer page proves
    these are one performance: OPEN 12:00 / START 14:00.
    """
    matches = [event for event in events if _is_kawacolle_shizuoka(event)]
    if not matches:
        return events, 0

    all_urls: list[str] = []
    for value in [KAWACOLLE_SHIZUOKA_NEWS, KAWACOLLE_SHIZUOKA_ORGANIZER, *sorted(KAWACOLLE_SHIZUOKA_SCHEDULES)]:
        if value not in all_urls:
            all_urls.append(value)
    for event in matches:
        for value in _urls(event):
            if value not in all_urls:
                all_urls.append(value)

    canonical = {
        "id": "known-kawacolle-shizuoka-20270110",
        "group": "KAWAII LAB.合同",
        "participants": [
            "FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR",
            "KAWAII LAB. MATES", "KAWAII LAB. SOUTH",
        ],
        "title": "KAWAII LAB. COLLECTION SHIZUOKA 2027 produced by TGC",
        "eventTitle": "KAWAII LAB. COLLECTION SHIZUOKA 2027 produced by TGC",
        "eventDate": KAWACOLLE_SHIZUOKA_DAY,
        "eventEndDate": KAWACOLLE_SHIZUOKA_DAY,
        "eventDates": [KAWACOLLE_SHIZUOKA_DAY],
        "eventCount": 1,
        "venue": "静岡県 ツインメッセ静岡 北館大展示場",
        "openTime": "12:00",
        "startTime": "14:00",
        "schedule": [{
            "date": KAWACOLLE_SHIZUOKA_DAY,
            "venue": "静岡県 ツインメッセ静岡 北館大展示場",
            "openTime": "12:00",
            "startTime": "14:00",
        }],
        "url": KAWACOLLE_SHIZUOKA_NEWS,
        "urls": all_urls,
        "offers": _kawacolle_shizuoka_offers(),
        # This row is the performance parent; the nested rows are the actual
        # application offers.  Otherwise the performance builder invents a
        # ninth non-actionable "複数受付" offer from the parent itself.
        "ticketType": "現在受付なし",
        "applicationStatus": "none",
        "applicationDisplayMode": "offers",
        "sourceType": "official",
        "primarySource": "official",
        "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-11-17",
        "eventScope": "kawaii-lab",
        "performanceFactSources": [KAWACOLLE_SHIZUOKA_ORGANIZER],
        "officialScheduleUrl": "https://kawaiilab.asobisystem.com/live_information/detail/47618",
    }
    result: list[dict] = []
    inserted = False
    for event in events:
        if _is_kawacolle_shizuoka(event):
            if not inserted:
                result.append(canonical)
                inserted = True
            continue
        result.append(event)
    return result, max(0, len(matches) - 1)


def _add_candy_kyushu_lawson_sales(events: list[dict]) -> tuple[list[dict], int]:
    """Backfill exact Lawson general sales while the artist endpoint times out."""
    result = [deepcopy(event) for event in events]
    changed = 0
    for day, details in CANDY_KYUSHU_LAWSON_SALES.items():
        existing = next((event for event in result if details["url"] in _urls(event)), None)
        if existing is not None:
            before = deepcopy(existing)
            existing.update({
                "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN",
                "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN",
                "venue": details["venue"],
                "openTime": details["openTime"],
                "startTime": details["startTime"],
                "schedule": [{
                    "date": day, "venue": details["venue"],
                    "openTime": details["openTime"], "startTime": details["startTime"],
                }],
                "applicationStatus": details["applicationStatus"],
            })
            changed += int(existing != before)
            continue
        represented = any(
            event.get("group") == "CANDY TUNE"
            and _day(event) == day
            and (
                str(event.get("startTime") or "") == details["startTime"]
                or any(
                    isinstance(row, dict)
                    and str(row.get("date") or "")[:10] == day
                    and str(row.get("startTime") or "") == details["startTime"]
                    for row in (event.get("schedule") or [])
                )
            )
            for event in result
        )
        if not represented:
            continue
        result.append({
            "id": f"known-candy-lawson-general-{day.replace('-', '')}",
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN",
            "eventDate": day,
            "eventEndDate": day,
            "eventDates": [day],
            "eventCount": 1,
            "venue": details["venue"],
            "openTime": details["openTime"],
            "startTime": details["startTime"],
            "schedule": [{
                "date": day, "venue": details["venue"],
                "openTime": details["openTime"], "startTime": details["startTime"],
            }],
            "ticketType": "一般発売",
            "ticketProvider": "lawson",
            "applyStart": "2026-09-26T10:00",
            "applyEnd": "2026-11-23T22:00",
            "applicationStatus": details["applicationStatus"],
            "applicationWindowVerified": True,
            "applicationWindowSource": details["url"],
            "deadlineVerified": True,
            "deadlineSource": details["url"],
            "url": details["url"],
            "urls": [details["url"]],
            "sourceType": "lawson",
            "primarySource": "lawson",
            "sourceChannel": "known-official-correction",
            "eventScope": "kawaii-lab",
        })
        changed += 1
    return result, changed


def _is_polluted_fruits_ticket_summary(event: dict) -> bool:
    """Drop rolling ticket-summary rows that absorb unrelated performances.

    NEWS 43696 is a long-lived ticket-summary page, not an occurrence source.
    On 2026-11-16 its rolling body was joined to the newly published stadium
    SCHEDULE rows and, through an older KAWAII LAB. tour mapping, produced one
    synthetic 15-date FRUITS ZIPPER event.  The same source later also joined
    three unrelated birthday/arena performances into one multi-venue card.
    A single dated offer from the summary is normally left alone.  The exception
    is the known 2026-12-13 shadow row whose date, venue and times exactly match
    KAWAII LAB. Christmas SESSION 2026 but has no event title or occurrence
    source.  Cross-event aggregates and the known stadium contamination are also
    rejected.  The four real
    stadium occurrences remain represented by SCHEDULE 47569-47572; ticket
    details are explicitly still unannounced in NEWS 96457.
    """
    if event.get("group") != "FRUITS ZIPPER":
        return False
    urls = set(_urls(event))
    if FRUITS_ROLLING_TICKET_SUMMARY not in urls:
        return False
    days = {
        str(value or "")[:10]
        for value in [event.get("eventDate"), *(event.get("eventDates") or [])]
        if value
    }
    multi_event_aggregate = len(days) > 1
    stadium_contamination = bool(urls.intersection(FRUITS_STADIUM_SCHEDULE_URLS)) and bool(
        days.intersection({"2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"})
    )
    christmas_session_shadow = (
        not str(event.get("eventTitle") or "").strip()
        and all(str(event.get(key) or "").strip() == value for key, value in FRUITS_CHRISTMAS_SESSION_SHADOW.items())
    )
    return multi_event_aggregate or stadium_contamination or christmas_session_shadow


def _repair_more_star_dreamy_online_title(event: dict) -> dict:
    """Restore the official heading after a clipped retailer title wins merge."""
    if not (
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_DREAMY_ONLINE_DAY
        and event.get("eventCategory") == "online-benefit"
        and (
            event.get("officialScheduleUrl") == MORE_STAR_DREAMY_ONLINE_SCHEDULE
            or MORE_STAR_DREAMY_ONLINE_SCHEDULE in _urls(event)
        )
    ):
        return deepcopy(event)
    out = deepcopy(event)
    out["title"] = MORE_STAR_DREAMY_ONLINE_TITLE
    out["eventTitle"] = MORE_STAR_DREAMY_ONLINE_TITLE
    return out


def _repair_sweet_idol_halloween_sale(event: dict) -> dict:
    """Replace a festival-date range misread as a ticket window.

    SWEET STEADY's schedule detail prints the festival span (10/30-11/1)
    beside its ticket link. That span is not a reception period. The
    organizer's official page instead states general sale from 9/25 17:00
    until the day before each performance, making 10/29 23:59 the verified
    deadline for SWEET STEADY's 10/30 appearance.
    """
    urls = _urls(event)
    title = str(event.get("eventTitle") or event.get("title") or "")
    if not (
        event.get("group") == "SWEET STEADY"
        and _day(event) == SWEET_IDOL_HALLOWEEN_DAY
        and (SWEET_IDOL_HALLOWEEN_SCHEDULE in urls or "IDOL HALLOWEEN JAPAN 2026" in title)
        and str(event.get("applyStart") or "")[:10] == "2026-10-30"
        and str(event.get("applyEnd") or "")[:10] == "2026-11-01"
    ):
        return deepcopy(event)
    out = deepcopy(event)
    out.update({
        "id": "known-sweet-idol-halloween-20261030-general",
        "ticketType": "一般発売",
        "ticketProvider": "ticketdive",
        "applyStart": "2026-09-25T17:00",
        "applyEnd": "2026-10-29T23:59",
        "url": SWEET_IDOL_HALLOWEEN_TICKET,
        "urls": list(dict.fromkeys([
            SWEET_IDOL_HALLOWEEN_TICKET,
            SWEET_IDOL_HALLOWEEN_SCHEDULE,
            SWEET_IDOL_HALLOWEEN_OFFICIAL,
            *urls,
        ])),
        "sourceType": "official-organizer",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official", "ticketdive"],
        "applicationStatus": "open",
        "applicationWindowVerified": True,
        "applicationWindowSource": SWEET_IDOL_HALLOWEEN_OFFICIAL,
        "deadlineVerified": True,
        "deadlineSource": SWEET_IDOL_HALLOWEEN_OFFICIAL,
        "eventScope": "external",
    })
    return out


def _build_sweet_idol_halloween_sale(schedule_event: dict) -> dict:
    """Build the verified sale row when refresh kept only the schedule row."""
    out = deepcopy(schedule_event)
    out.update({
        "id": "known-sweet-idol-halloween-20261030-general",
        "ticketType": "一般発売",
        "ticketProvider": "ticketdive",
        "applyStart": "2026-09-25T17:00",
        "applyEnd": "2026-10-29T23:59",
        "url": SWEET_IDOL_HALLOWEEN_TICKET,
        "urls": [
            SWEET_IDOL_HALLOWEEN_TICKET,
            SWEET_IDOL_HALLOWEEN_SCHEDULE,
            SWEET_IDOL_HALLOWEEN_OFFICIAL,
        ],
        "sourceType": "official-organizer",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official", "ticketdive"],
        "applicationStatus": "open",
        "applicationDisplayMode": "offers",
        "applicationWindowVerified": True,
        "applicationWindowSource": SWEET_IDOL_HALLOWEEN_OFFICIAL,
        "deadlineVerified": True,
        "deadlineSource": SWEET_IDOL_HALLOWEEN_OFFICIAL,
        "eventScope": "external",
    })
    for key in ("offers", "canonicalRuntimeRole"):
        out.pop(key, None)
    return out


def _build_more_star_pacifico_hmv_sale(schedule_event: dict) -> dict:
    """Restore the verified HMV reservation omitted by the schedule feed."""
    out = deepcopy(schedule_event)
    out.update({
        "id": "known-more-star-pacifico-20261103-hmv",
        "title": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
        "eventTitle": "MORE STAR 大特典@パシフィコ横浜展示ホールD",
        "eventDate": MORE_STAR_PACIFICO_DAY,
        "venue": "神奈川県 パシフィコ横浜展示ホールD",
        "eventCategory": "large-benefit",
        "ticketType": "対象商品予約（参加権付き・先着）",
        "ticketProvider": "hmv",
        "ticketName": "個別2ショットチェキ撮影券",
        "product": "MORE STAR 1stシングル 通常盤 2枚（1セット）",
        "purchaseMethod": "HMV&BOOKS onlineで対象商品を先着予約（1セットにつき撮影券1枚）",
        "parts": deepcopy(MORE_STAR_PACIFICO_PARTS),
        "applyStart": "2026-10-23T21:00",
        "applyEnd": "2026-10-27T23:59",
        "url": MORE_STAR_PACIFICO_HMV,
        "urls": [MORE_STAR_PACIFICO_HMV, MORE_STAR_PACIFICO_NEWS, MORE_STAR_PACIFICO_SCHEDULE],
        "sourceType": "official-special",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official", "hmv"],
        "applicationStatus": "open",
        "applicationDisplayMode": "offers",
        "applicationWindowVerified": True,
        "applicationWindowSource": MORE_STAR_PACIFICO_NEWS,
        "deadlineVerified": True,
        "deadlineSource": MORE_STAR_PACIFICO_NEWS,
        "eventScope": "kawaii-lab",
        "specialDetailsStatus": "verified",
    })
    for key in ("offers", "canonicalRuntimeRole", "entityType", "specialEventEntityVersion", "sourceRowIds"):
        out.pop(key, None)
    return out


def _collapse_cutie_more_pacifico(events: list[dict]) -> tuple[list[dict], int]:
    """Keep the officially announced 11/3 joint benefit event as one entity."""
    def is_match(event: dict) -> bool:
        if _day(event) != MORE_STAR_PACIFICO_DAY or event.get("eventCategory") != "large-benefit":
            return False
        groups = {event.get("group"), *(event.get("participants") or [])}
        if not groups.intersection({"CUTIE STREET", "MORE STAR"}):
            return False
        joined = " ".join([str(event.get("title") or event.get("eventTitle") or ""),
                           str(event.get("venue") or ""), " ".join(_urls(event))])
        return "パシフィコ横浜" in joined or event.get("id") == "known-cutie-more-pacifico-20261103"

    matches = [event for event in events if is_match(event)]
    participant_set = {group for event in matches
                       for group in [event.get("group"), *(event.get("participants") or [])]
                       if group in {"CUTIE STREET", "MORE STAR"}}
    if participant_set != {"CUTIE STREET", "MORE STAR"}:
        return events, 0
    existing_joint = next((event for event in matches if event.get("id") == "known-cutie-more-pacifico-20261103"), None)
    if len(matches) == 1 and existing_joint is not None and any(
        offer.get("url") == MORE_STAR_PACIFICO_SECOND_HMV
        and offer.get("applyStart") == "2026-10-29T21:00"
        and offer.get("applyEnd") == "2026-10-30T23:59"
        for offer in existing_joint.get("offers") or []
    ) and all(
        "sukisuki-shop.com/goods/65000000047" not in str(offer.get("url") or "")
        or (offer.get("applyStart") == "2026-10-27T20:00" and offer.get("applyEnd") == "2026-10-28T23:59")
        for offer in existing_joint.get("offers") or []
    ):
        return events, 0

    base = deepcopy(existing_joint or max(matches, key=lambda event: len(event.get("parts") or [])))
    offers: list[dict] = []
    for event in matches:
        if event.get("offers"):
            offers.extend(deepcopy(event["offers"]))
        elif event.get("ticketType") != "現在受付なし" and (
            event.get("applyStart") or event.get("applyEnd") or event.get("ticketProvider")
        ):
            offer = {key: deepcopy(event[key]) for key in (
                "ticketProvider", "ticketType", "applyStart", "applyEnd", "applicationStatus",
                "applicationWindowVerified", "applicationWindowSource", "deadlineVerified",
                "deadlineSource", "purchaseMethod", "ticketName", "product", "url", "urls",
            ) if event.get(key) not in (None, "", [], {})}
            offer["sourceRowId"] = event.get("id")
            offer["sourceGroup"] = event.get("group")
            offer["provider"] = event.get("ticketProvider") or "official"
            offers.append(offer)

    for offer in offers:
        if "sukisuki-shop.com/goods/65000000047" in str(offer.get("url") or ""):
            offer.update({
                "ticketType": "事前抽選会対象商品予約",
                "applyStart": "2026-10-27T20:00",
                "applyEnd": "2026-10-28T23:59",
                "applicationWindowVerified": True,
                "applicationWindowSource": CUTIE_PACIFICO_LOTTERY_NEWS,
                "deadlineVerified": True,
                "deadlineSource": CUTIE_PACIFICO_LOTTERY_NEWS,
            })

    offers.extend([
        {
            "sourceRowId": "known-cutie-pacifico-20261103-hmv", "sourceGroup": "CUTIE STREET",
            "provider": "hmv", "ticketProvider": "hmv", "ticketType": "対象商品予約（参加権付き・先着）",
            "applyStart": "2026-10-23T21:00", "applyEnd": "2026-10-27T23:59", "url": CUTIE_PACIFICO_HMV,
            "urls": [CUTIE_PACIFICO_HMV, CUTIE_MORE_PACIFICO_NEWS, CUTIE_PACIFICO_SCHEDULE],
            "applicationWindowVerified": True, "applicationWindowSource": CUTIE_MORE_PACIFICO_NEWS,
            "deadlineVerified": True, "deadlineSource": CUTIE_MORE_PACIFICO_NEWS,
        },
        {
            "sourceRowId": "known-more-star-pacifico-20261103-second-hmv", "sourceGroup": "MORE STAR",
            "provider": "hmv", "ticketProvider": "hmv", "ticketType": "対象商品予約（参加権付き・先着・2次販売）",
            "applyStart": "2026-10-29T21:00", "applyEnd": "2026-10-30T23:59", "url": MORE_STAR_PACIFICO_SECOND_HMV,
            "urls": [MORE_STAR_PACIFICO_SECOND_HMV, MORE_STAR_PACIFICO_SECOND_NEWS, CUTIE_MORE_PACIFICO_NEWS],
            "applicationWindowVerified": True, "applicationWindowSource": MORE_STAR_PACIFICO_SECOND_NEWS,
            "deadlineVerified": True, "deadlineSource": MORE_STAR_PACIFICO_SECOND_NEWS,
        },
    ])
    deduped: list[dict] = []
    seen = set()
    for offer in offers:
        key = (offer.get("sourceGroup"), offer.get("url"), offer.get("applyStart"), offer.get("applyEnd"))
        if key not in seen:
            seen.add(key)
            deduped.append(offer)

    all_source_urls = list(dict.fromkeys([
        CUTIE_MORE_PACIFICO_NEWS, MORE_STAR_PACIFICO_SECOND_NEWS,
        CUTIE_PACIFICO_SCHEDULE, MORE_STAR_PACIFICO_SCHEDULE, CUTIE_PACIFICO_LOTTERY_NEWS,
        *(url for event in matches for url in _urls(event)),
    ]))
    base.update({
        "id": "known-cutie-more-pacifico-20261103", "entityType": "special-event",
        "group": "KAWAII LAB.合同", "participants": ["CUTIE STREET", "MORE STAR"],
        "title": "CUTIE STREET／MORE STAR 大特典会", "eventTitle": "CUTIE STREET／MORE STAR 大特典会",
        "displayTitle": "CUTIE STREET／MORE STAR 大特典会", "eventDate": MORE_STAR_PACIFICO_DAY,
        "eventEndDate": MORE_STAR_PACIFICO_DAY, "eventDates": [MORE_STAR_PACIFICO_DAY], "eventCount": 1,
        "venue": "神奈川県 パシフィコ横浜 展示ホールD", "startTime": "10:00",
        "schedule": [{"date": MORE_STAR_PACIFICO_DAY, "venue": "神奈川県 パシフィコ横浜 展示ホールD", "startTime": "10:00"}],
        "url": CUTIE_MORE_PACIFICO_NEWS, "urls": all_source_urls, "offers": deduped,
        "ticketType": "現在受付なし", "applicationStatus": "none", "applicationDisplayMode": "offers",
        "sourceType": "official-special", "sourceChannel": "known-official-correction", "primarySource": "official",
        "sourceCandidates": ["official", "hmv", "sukisuki"], "eventScope": "kawaii-lab",
        "specialDetailsStatus": "verified",
    })
    base["parts"] = [{key: value for key, value in part.items() if key != "content"}
                     for part in MORE_STAR_PACIFICO_PARTS]
    result = [event for event in events if event not in matches]
    result.append(base)
    return result, max(0, len(matches) - 1)


def _build_candy_aichi_same_day_sale(schedule_event: dict) -> dict:
    """Publish the official venue-counter same-day sale for the Aichi date."""
    out = deepcopy(schedule_event)
    out.update({
        "id": "known-candy-aichi-20261027-same-day",
        "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - 愛知公演 当日券",
        "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
        "eventDate": "2026-10-27",
        "eventEndDate": "2026-10-27",
        "eventDates": ["2026-10-27"],
        "eventCount": 1,
        "venue": "愛知県 愛知県芸術劇場 大ホール",
        "venues": ["愛知県 愛知県芸術劇場 大ホール"],
        "openTime": "17:30", "startTime": "18:30",
        "schedule": [{
            "date": "2026-10-27", "venue": "愛知県 愛知県芸術劇場 大ホール",
            "openTime": "17:30", "startTime": "18:30",
        }],
        "ticketType": "当日券（注釈付き指定席・会場販売）",
        "ticketProvider": "official",
        "applyStart": "2026-10-27T17:30", "applyEnd": None,
        "url": CANDY_AICHI_SAME_DAY_NEWS,
        "urls": [CANDY_AICHI_SAME_DAY_NEWS, CANDY_AICHI_SCHEDULE],
        "sourceType": "official-ticket",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official"],
        "sourcePublishedAt": "2026-10-27",
        "applicationStatus": "observed",
        "applicationDisplayMode": "offers",
        "applicationStartVerified": True,
        "applicationWindowVerified": True,
        "applicationWindowSource": CANDY_AICHI_SAME_DAY_NEWS,
        "windowCompleteness": "start-only",
        "eventScope": "kawaii-lab",
    })
    for key in ("offers", "canonicalRuntimeRole", "entityType", "specialEventEntityVersion", "sourceRowIds"):
        out.pop(key, None)
    return out


def _repair_candy_aichi_same_day_sale(event: dict) -> dict:
    """Upgrade the collector's generic same-day row to the verified offer."""
    if not (
        event.get("group") == "CANDY TUNE"
        and _day(event) == "2026-10-27"
        and CANDY_AICHI_SAME_DAY_NEWS in _urls(event)
    ):
        return deepcopy(event)
    if (
        event.get("ticketType") == "当日券（注釈付き指定席・会場販売）"
        and event.get("applyStart") == "2026-10-27T17:30"
        and event.get("applyEnd") is None
        and event.get("applicationWindowVerified") is True
        and event.get("applicationWindowSource") == CANDY_AICHI_SAME_DAY_NEWS
    ):
        return deepcopy(event)
    return _build_candy_aichi_same_day_sale(event)


def _build_candy_fukuoka_same_day_sale(schedule_event: dict) -> dict:
    """Publish the official Fukuoka venue-counter same-day sale."""
    out = deepcopy(schedule_event)
    out.update({
        "id": "known-candy-fukuoka-20261130-same-day",
        "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - 福岡公演 当日券",
        "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN -",
        "eventDate": "2026-11-30",
        "eventEndDate": "2026-11-30",
        "eventDates": ["2026-11-30"],
        "eventCount": 1,
        "venue": "福岡県 福岡サンパレス",
        "venues": ["福岡県 福岡サンパレス"],
        "openTime": "17:30", "startTime": "18:30",
        "schedule": [{
            "date": "2026-11-30", "venue": "福岡県 福岡サンパレス",
            "openTime": "17:30", "startTime": "18:30",
        }],
        "ticketType": "当日券（17:00整列開始・17:30販売開始）",
        "ticketProvider": "official",
        # Discovery records the first actionable time. The actual sale starts
        # at 17:30, and the official article publishes no ending time.
        "applyStart": "2026-11-30T17:00", "applyEnd": None,
        "saleStart": "2026-11-30T17:30",
        "url": CANDY_FUKUOKA_SAME_DAY_NEWS,
        "urls": [CANDY_FUKUOKA_SAME_DAY_NEWS, CANDY_FUKUOKA_SCHEDULE],
        "sourceType": "official-ticket",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official"],
        "sourcePublishedAt": "2026-11-30",
        "applicationStatus": "observed",
        "applicationDisplayMode": "offers",
        "applicationStartVerified": True,
        "applicationWindowVerified": True,
        "applicationWindowSource": CANDY_FUKUOKA_SAME_DAY_NEWS,
        "windowCompleteness": "start-only",
        "eventScope": "kawaii-lab",
    })
    for key in ("offers", "canonicalRuntimeRole", "entityType", "specialEventEntityVersion", "sourceRowIds"):
        out.pop(key, None)
    return out


def _repair_candy_fukuoka_same_day_sale(event: dict) -> dict:
    """Upgrade a collector row for NEWS 98093 without creating a duplicate."""
    if not (
        event.get("group") == "CANDY TUNE"
        and _day(event) == "2026-11-30"
        and CANDY_FUKUOKA_SAME_DAY_NEWS in _urls(event)
    ):
        return deepcopy(event)
    if (
        event.get("ticketType") == "当日券（17:00整列開始・17:30販売開始）"
        and event.get("applyStart") == "2026-11-30T17:00"
        and event.get("saleStart") == "2026-11-30T17:30"
        and event.get("applyEnd") is None
        and event.get("applicationWindowSource") == CANDY_FUKUOKA_SAME_DAY_NEWS
    ):
        return deepcopy(event)
    return _build_candy_fukuoka_same_day_sale(event)


def _build_cutie_fukuoka_door_exchange_sale(schedule_event: dict, day: str) -> dict:
    """Restore the official Fukuoka door-exchange sale for one performance."""
    details = CUTIE_FUKUOKA_DAYS[day]
    out = deepcopy(schedule_event)
    out.update({
        "id": f"known-cutie-fukuoka-{day.replace('-', '')}-door-exchange",
        "title": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN- 福岡公演 当日引換券",
        "eventTitle": "CUTIE STREET JAPAN ARENA TOUR 2026 -AUTUMN-",
        "eventDate": day,
        "eventEndDate": day,
        "eventDates": [day],
        "eventCount": 1,
        "venue": "福岡県 マリンメッセ福岡A館",
        "venues": ["福岡県 マリンメッセ福岡A館"],
        "openTime": details["openTime"], "startTime": details["startTime"],
        "schedule": [{
            "date": day, "venue": "福岡県 マリンメッセ福岡A館",
            "openTime": details["openTime"], "startTime": details["startTime"],
        }],
        "ticketType": "当日引換券",
        "ticketProvider": "pia",
        "applyStart": "2026-10-21T10:00",
        "applyEnd": details["applyEnd"],
        "url": CUTIE_FUKUOKA_PIA,
        "urls": [CUTIE_FUKUOKA_PIA, CUTIE_FUKUOKA_TOUR, details["schedule"]],
        "sourceType": "official-ticket",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official", "pia"],
        "applicationStatus": "open",
        "applicationDisplayMode": "offers",
        "applicationWindowVerified": True,
        "applicationWindowSource": CUTIE_FUKUOKA_TOUR,
        "deadlineVerified": True,
        "deadlineSource": CUTIE_FUKUOKA_TOUR,
        "eventScope": "kawaii-lab",
    })
    for key in ("offers", "canonicalRuntimeRole", "entityType", "specialEventEntityVersion", "sourceRowIds"):
        out.pop(key, None)
    return out


def repair_cutie_upgrade_reception(event: dict) -> dict:
    """NEWS 92733's annual-FC wording is eligibility, not another sale.

    Keep occurrence identity, times, windows and provenance untouched. Restrict
    this verified correction to this article's four dates and exact window;
    other FC receptions (including ones mentioning upgrades) remain separate.
    """
    article = "https://cutiestreet.asobisystem.com/news/detail/92733"
    urls = [*_urls(event), event.get("discoverySourceUrl")]
    if not (
        event.get("group") == "CUTIE STREET"
        and article in urls
        and _day(event) in {"2026-11-14", "2026-11-15", "2026-11-28", "2026-11-29"}
        and event.get("ticketType") == "年会費コース会員先行"
        and event.get("applyStart") == "2026-10-15T12:00"
        and event.get("applyEnd") == "2026-10-20T23:59"
    ):
        return event
    out = deepcopy(event)
    out["ticketType"] = "アップグレード抽選"
    return out


def repair_candy_fourth_annual_presale(event: dict) -> dict:
    """Normalize old collector artifacts before they can overwrite the refined round."""
    article = "https://candytune.asobisystem.com/news/detail/98744"
    name = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
    if (event.get("group") != "CANDY TUNE"
            or _day(event) not in {"2027-06-26", "2027-06-27"}
            or article not in _urls(event)
            or name not in str(event.get("eventTitle") or event.get("title") or "")):
        return event

    out = deepcopy(event)
    verified = False
    for offer in [out, *(out.get("offers") or [])]:
        if (isinstance(offer, dict)
                and offer.get("url") == article
                and offer.get("applyStart") == "2026-12-09T20:00"
                and offer.get("applyEnd") == "2026-12-21T23:59"
                and offer.get("applicationWindowVerified") is True
                and offer.get("ticketType") in {"FC先行", "CANDY TUNE FC先行", "年会費コース会員先行"}):
            offer["ticketType"] = "年会費コース会員先行"
            verified = True
    if not verified:
        return event
    out["eventTitle"] = name
    return out


def repair_title_declared_upgrade_reception(event: dict) -> dict:
    """Prefer an official NEWS title that explicitly declares an upgrade lottery.

    The generic article parser can mistake annual-course eligibility text in
    the article body for the sale type.  When the official title itself says
    ``アップグレード抽選``, that label is the authoritative reception type.
    Restrict the repair to official-origin rows so playguide labels and
    unrelated text are never rewritten.
    """
    title = str(event.get("title") or "")
    source = str(event.get("primarySource") or event.get("sourceType") or "").lower()
    if not (
        "アップグレード抽選" in title
        and event.get("ticketType") == "年会費コース会員先行"
        and source in {"official", "auto", "official-schedule"}
    ):
        return event
    out = deepcopy(event)
    out["ticketType"] = "アップグレード抽選"
    return out


def repair_cutie_sano_upgrade_reception(event: dict) -> dict:
    """Restore the verified NEWS 93573 upgrade window and performance time.

    The official SCHEDULE row originally exposed START 17:30.  NEWS 93573
    identifies that value as OPEN and confirms START 19:00.  A stale earlier
    birthday-news enrichment can also leave the same window labelled as an
    annual-FC presale, so correct only this exact article/day/window tuple.
    """
    article = "https://cutiestreet.asobisystem.com/news/detail/93573"
    if not (
        event.get("group") == "CUTIE STREET"
        and article in [*_urls(event), event.get("discoverySourceUrl")]
        and _day(event) == "2026-11-26"
        and event.get("applyStart") == "2026-10-26T12:00"
        and event.get("applyEnd") == "2026-10-29T23:59"
    ):
        return event
    out = deepcopy(event)
    out["ticketType"] = "アップグレード抽選"
    out["openTime"] = "17:30"
    out["startTime"] = "19:00"
    return out


def repair_cutie_sano_schedule_time(event: dict) -> dict:
    """Correct SCHEDULE 46341's stale START value from verified NEWS 93573."""
    schedule = "https://cutiestreet.asobisystem.com/live_information/detail/46341"
    if not (
        event.get("group") == "CUTIE STREET"
        and schedule in _urls(event)
        and _day(event) == "2026-11-26"
        and event.get("startTime") == "17:30"
        and "佐野愛花" in str(event.get("eventTitle") or event.get("title") or "")
    ):
        return event
    out = deepcopy(event)
    out["openTime"] = "17:30"
    out["startTime"] = "19:00"
    return out


def repair_sweet_shiraishi_central_fc(event: dict) -> dict:
    """NEWS 92282 is the central FC sale, not a second group-FC sale."""
    article = "https://kawaiilab.asobisystem.com/news/detail/92282"
    if not (
        event.get("group") == "SWEET STEADY"
        and article in [*_urls(event), event.get("discoverySourceUrl")]
        and _day(event) == "2026-12-08"
        and event.get("startTime") == "19:00"
        and event.get("ticketType") == "FC先行"
        and event.get("applyStart") == "2026-10-14T12:00"
        and event.get("applyEnd") == "2026-10-20T23:59"
    ):
        return event
    out = deepcopy(event)
    out["ticketType"] = "KAWAII LAB. FC先行"
    return out


def repair_pia_result_notice(event: dict) -> dict:
    """Attach the verified Pia result time and outage notice to exact offers.

    KAWAII LAB. NEWS 93888 is a delivery notice, not a new reception.  It
    explicitly identifies these already collected offers and their result
    times, so enrich only exact event/window matches and never create a band.
    """
    # A retained Pia listing can carry the result announcement as its
    # deadline. Correct only this exact reviewed sale and the bad timestamp;
    # a future genuine seller change must not be overwritten.
    fifth_lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=58655"
    fifth_bundle = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672028"
    if (event.get("url") == fifth_lot and fifth_bundle in _urls(event)
            and event.get("title") == "KAWAII LAB. 5th ANNIVERSARY TOUR"
            and event.get("applyStart") == "2026-12-21T12:00"
            and event.get("applyEnd") == event.get("resultDate") == "2027-01-13T18:00"):
        return {**event, "applyEnd": "2027-01-05T23:59",
                "deadlineVerified": True, "applicationWindowVerified": True,
                "deadlineSource": fifth_lot, "applicationWindowSource": fifth_lot,
                "resultDateSource": fifth_lot, "resultDeliveryNotice": "18:00頃から順次"}
    notice = "https://kawaiilab.asobisystem.com/news/detail/93888"
    facts = (
        ("FRUITS ZIPPER", "2026-12-17", "2026-10-09T12:00", "2026-10-15T23:59", "2026-10-22T20:00"),
        ("FRUITS ZIPPER", "2026-11-24", "2026-10-14T12:00", "2026-10-20T23:59", "2026-10-24T20:00"),
        ("SWEET STEADY", "2026-12-08", "2026-10-14T12:00", "2026-10-20T23:59", "2026-10-24T20:00"),
    )
    matched = next((result for group, day, start, end, result in facts if (
        event.get("group") == group and _day(event) == day
        and event.get("applyStart") == start and event.get("applyEnd") == end
    )), None)
    if not matched:
        title = str(event.get("eventTitle") or event.get("title") or "")
        if (
            event.get("group") == "KAWAII LAB.合同"
            and "5th ANNIVERSARY TOUR" in title
            and event.get("applyStart") == "2026-10-12T18:30"
            and event.get("applyEnd") == "2026-10-18T23:59"
        ):
            matched = "2026-10-23T18:00"
        else:
            return event
    out = deepcopy(event)
    out["resultDate"] = matched
    out["urls"] = list(dict.fromkeys([*_urls(out), notice]))
    out["resultDateSource"] = notice
    out["resultDeliveryNotice"] = "チケットぴあの結果案内メールが届かない可能性あり。マイページで確認"
    return out


def repair_cutie_pacifico_fc_lottery(event: dict) -> dict:
    """Keep the FC lottery on the existing 11/3 Pacifico Hall D event.

    The official article styles ``パシフィコ横浜`` and ``展示ホールD`` as
    separate text nodes.  Older collector output therefore used only the base
    facility and escaped physical-event consolidation.  The same article also
    states the exact post-result purchase deadline.
    """
    if not (
        event.get("group") == "CUTIE STREET"
        and _day(event) == "2026-11-03"
        and CUTIE_PACIFICO_FC_ARTICLE in _urls(event)
    ):
        return event
    out = deepcopy(event)
    out["venue"] = "神奈川県 パシフィコ横浜 展示ホールD"
    if isinstance(out.get("schedule"), list):
        for row in out["schedule"]:
            if isinstance(row, dict) and str(row.get("date") or "")[:10] == "2026-11-03":
                row["venue"] = out["venue"]
    if out.get("resultDate") == "2026-10-27" and out.get("paymentEnd") == "2026-12-02":
        out["paymentEnd"] = "2026-10-28T23:59"
    for offer in out.get("offers") or []:
        if not isinstance(offer, dict):
            continue
        if offer.get("resultDate") == "2026-10-27" and offer.get("paymentEnd") == "2026-12-02":
            offer["paymentEnd"] = "2026-10-28T23:59"
    return out


def repair_candy_oita_eplus_link(offer: dict, group: str, day: str, start_time: str) -> dict:
    """The Fukuoka eplus page is not an application page for Oita.

    Legacy bundled rows can survive as nested offers on both occurrences.
    Correct only this verified general-sale window after occurrence expansion.
    """
    wrong = "https://eplus.jp/sf/detail/3923750001-P0030012P021001"
    correct = "https://eplus.jp/sf/detail/3923750001-P0030013P021001"
    if not (
        group == "CANDY TUNE" and day == "2026-12-01" and start_time == "18:30"
        and str(offer.get("url") or "").split("?")[0] == wrong
        and offer.get("ticketType") == "先着 ★一般発売"
        and offer.get("applyStart") == "2026-09-26T10:00"
        and offer.get("applyEnd") == "2026-11-29T20:00"
        and "eplus" in {offer.get("provider"), offer.get("ticketProvider"), offer.get("primarySource")}
    ):
        return offer
    out = deepcopy(offer)
    out["url"] = correct
    out["urls"] = list(dict.fromkeys([
        correct, *(url for url in (offer.get("urls") or []) if str(url).split("?")[0] != wrong),
    ]))
    for field in ("applicationWindowSource", "deadlineSource"):
        if str(out.get(field) or "").split("?")[0] == wrong:
            out[field] = correct
    out["linkCorrection"] = {"originalUrl": wrong, "sourceUrl": correct,
                             "reason": "2026-12-01 Oita is a separate occurrence from 2026-11-30 Fukuoka"}
    return out


def repair_candy_niigata_venue(event: dict) -> dict:
    """Use one canonical venue for the 11/17 Niigata tour occurrence.

    The official schedule shortens the venue to ``新潟県民会館`` while Pia,
    Lawson and eplus all identify the booked room as ``大ホール``.  Without
    this exact occurrence correction the official row and playguide offers
    become two public cards even though their date and times are identical.
    """
    aliases = {
        "新潟県 新潟県民会館",
        "新潟県民会館",
        "新潟県 新潟県民会館 大ホール",
        "新潟県民会館 大ホール",
    }
    if event.get("group") != "CANDY TUNE":
        return event
    top_match = (
        _day(event) == CANDY_NIIGATA_DAY
        and str(event.get("startTime") or "") in {"", "18:30"}
        and str(event.get("venue") or "") in aliases
    )
    schedule_matches = [
        occurrence for occurrence in event.get("schedule") or []
        if (
            isinstance(occurrence, dict)
            and str(occurrence.get("date") or "")[:10] == CANDY_NIIGATA_DAY
            and str(occurrence.get("startTime") or event.get("startTime") or "") in {"", "18:30"}
            and str(occurrence.get("venue") or "") in aliases
        )
    ]
    if not top_match and not schedule_matches:
        return event
    out = deepcopy(event)
    if top_match:
        out["venue"] = CANDY_NIIGATA_VENUE
    for occurrence in out.get("schedule") or []:
        if (
            isinstance(occurrence, dict)
            and str(occurrence.get("date") or "")[:10] == CANDY_NIIGATA_DAY
            and str(occurrence.get("startTime") or out.get("startTime") or "") in {"", "18:30"}
            and str(occurrence.get("venue") or "") in aliases
        ):
            occurrence["venue"] = CANDY_NIIGATA_VENUE
    if isinstance(out.get("venues"), list):
        out["venues"] = [
            CANDY_NIIGATA_VENUE if venue in aliases else venue
            for venue in out["venues"]
        ]
    return out


def _is_hakata_special(event: dict) -> bool:
    return (
        event.get("group") == "CUTIE STREET"
        and _day(event) == CUTIE_HAKATA_DAY
        and event.get("eventCategory") == "large-benefit"
        and ("博多" in str(event.get("title") or "") or "大特典会" in str(event.get("title") or ""))
    )


def _repair_hakata(event: dict) -> dict:
    out = deepcopy(event)
    title = "CUTIE STREET大特典会＠博多国際展示場"
    venue = "福岡県 博多国際展示場＆カンファレンスセンター 3F"
    out.update({
        "title": title,
        "eventTitle": title,
        "eventDate": CUTIE_HAKATA_DAY,
        "eventEndDate": CUTIE_HAKATA_DAY,
        "eventDates": [CUTIE_HAKATA_DAY],
        "eventCount": 1,
        "venue": venue,
        "openTime": None,
        "startTime": "10:00",
        "schedule": [{"date": CUTIE_HAKATA_DAY, "venue": venue, "startTime": "10:00"}],
        "eventScope": "kawaii-lab",
        "sourceType": "official-special",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "url": CUTIE_HAKATA_OFFICIAL,
        "urls": [CUTIE_HAKATA_OFFICIAL, CUTIE_HAKATA_GOODS],
        "ticketType": "現在受付なし",
        "applicationStatus": "none",
        "applicationDisplayMode": "schedule-only",
        "specialDetailsStatus": "ticket-details-found",
        "partsStatus": "complete",
        "parts": deepcopy(HAKATA_PARTS),
        "offers": [],
    })
    for key in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "ticketProvider"):
        out.pop(key, None)
    return out


def _is_cutie_wrong_bundle(event: dict) -> bool:
    return event.get("group") == "CUTIE STREET" and any("eventCd=2635331" in value for value in _urls(event))


def _is_cutie_obsolete_tour_sale(event: dict) -> bool:
    if event.get("group") != "CUTIE STREET":
        return False
    if str(event.get("sourceChannel") or "") != "pia-ended-sale":
        return False
    values = _urls(event)
    return any(
        marker in value
        for value in values
        for marker in ("lotRlsCd=95188", "lotRlsCd=23843")
    )


def _is_cutie_ig_offer(event: dict) -> bool:
    if event.get("group") != "CUTIE STREET":
        return False
    values = _urls(event)
    days = {str(row.get("date") or "")[:10] for row in event.get("schedule") or [] if isinstance(row, dict)}
    return (
        any("lotRlsCd=52216" in value for value in values)
        # Pia's current general-sale row (rlsCd=001) spans both IG Arena
        # dates but exposes only the first day's top-level time.  Without the
        # official per-occurrence schedule, 16:00/18:00 leaks onto 11/29 and
        # creates a false second performance beside the official 14:30/16:30
        # occurrence.  Match the exact event code so unrelated tour listings
        # are never rewritten by title/date alone.
        or any("eventCd=2635016&rlsCd=001" in value for value in values)
        or ("IGアリーナ" in str(event.get("title") or "") and bool(days.intersection(CUTIE_IG_DAYS)))
    )


def _repair_cutie_ig(event: dict) -> dict:
    out = deepcopy(event)
    out.update({
        "eventDate": "2026-11-28",
        "eventEndDate": "2026-11-29",
        "eventDates": list(CUTIE_IG_DAYS),
        "eventCount": 2,
        "venue": "愛知県 IGアリーナ",
        "openTime": "16:00",
        "startTime": "18:00",
        "schedule": deepcopy(IG_SCHEDULE),
        "officialScheduleUrl": CUTIE_IG_1128,
    })
    values = _urls(out)
    for value in (CUTIE_IG_1128, CUTIE_IG_1129):
        if value not in values:
            values.append(value)
    out["urls"] = values
    return out


def _is_joint_christmas(event: dict) -> bool:
    return (
        str(event.get("group") or "") in {"KAWAII LAB.合同", "KAWAII LAB."}
        and "CHRISTMAS SESSION 2026" in str(event.get("title") or event.get("eventTitle") or "").upper()
    )


def _repair_cutie_hiroshima_pia(event: dict) -> dict:
    """Repair only the verified Hiroshima lot; never merge by title/day alone.

    Official facts: /live_information/detail/40366 and /40367, also
    /news/detail/92733. The old retained lot copied 16:00 to both days and
    lost its per-occurrence venue, creating two extra public performances.
    Keep the acquisition row, ticket history, and original sale URLs intact.
    """
    if event.get("group") != "CUTIE STREET" or not any(
        re.search(r"[?&]lotRlsCd=88970(?:&|$)", value) for value in _urls(event)
    ):
        return event
    facts = {
        "2026-11-14": ("16:00", "18:00", "40366"),
        "2026-11-15": ("14:30", "16:30", "40367"),
    }
    rows = event.get("schedule") or []
    days = [str(row.get("date") or "")[:10] for row in rows if isinstance(row, dict)]
    if not days:
        days = [str(day)[:10] for day in event.get("eventDates") or [event.get("eventDate")]]
    if not days or any(day not in facts for day in days):
        return event
    out = deepcopy(event)
    venue = "広島県 広島グリーンアリーナ"
    out["schedule"] = [{"date": day, "venue": venue,
                        "openTime": facts[day][0], "startTime": facts[day][1]} for day in days]
    out.update({"venue": venue, "venues": [venue],
                "openTime": facts[days[0]][0], "startTime": facts[days[0]][1],
                "officialScheduleUrl": "https://cutiestreet.asobisystem.com/live_information/detail/" + facts[days[0]][2]})
    sources = ["https://cutiestreet.asobisystem.com/live_information/detail/" + facts[day][2] for day in days]
    out["performanceFactSources"] = list(dict.fromkeys([*(out.get("performanceFactSources") or []), *sources]))
    out["urls"] = list(dict.fromkeys([*_urls(out), *sources]))
    return out


def _is_redundant_more_star_christmas(event: dict, has_joint: bool) -> bool:
    return (
        has_joint
        and event.get("group") == "MORE STAR"
        and event.get("sourceStale") is True
        and "CHRISTMAS SESSION 2026" in str(event.get("title") or event.get("eventTitle") or "").upper()
    )


def _repair_fm_aichi(event: dict) -> dict:
    out = deepcopy(event)
    if (
        event.get("group") == "SWEET STEADY"
        and _day(event) == "2026-10-18"
        and "FM AICHI" in str(event.get("title") or event.get("eventTitle") or "")
    ):
        out["openTime"] = "12:00"
        out["startTime"] = "13:00"
        out["eventScope"] = "external"
        out["eventScopeCorrectionId"] = "verified-fm-aichi-public-recording"
        out["eventScopeSource"] = "verified-organizer"
        out["eventScopeSourceUrl"] = FM_AICHI_OFFICIAL
        out["organizer"] = "FM AICHI"
        rows = out.get("schedule")
        if isinstance(rows, list) and rows:
            fixed = []
            for row in rows:
                item = dict(row) if isinstance(row, dict) else {}
                if str(item.get("date") or "")[:10] == "2026-10-18":
                    item["openTime"] = "12:00"
                    item["startTime"] = "13:00"
                fixed.append(item)
            out["schedule"] = fixed
    return out


def _repair_gift_multi_venue(event: dict) -> dict:
    out = deepcopy(event)
    if "GIFT" not in str(event.get("title") or event.get("eventTitle") or "").upper():
        return out
    day = _day(event)
    if day not in {"2026-11-28", "2026-11-29"}:
        return out
    if day == "2026-11-28" and event.get("group") not in {"CANDY TUNE", "MORE STAR"}:
        return out
    if day == "2026-11-29" and event.get("group") != "SWEET STEADY":
        return out
    out["venue"] = GIFT_MULTI_VENUE
    out["venueLocations"] = list(GIFT_LOCATIONS)
    out["schedule"] = [{
        "date": day,
        "venue": GIFT_MULTI_VENUE,
        "venueLocations": list(GIFT_LOCATIONS),
        "openTime": out.get("openTime") or "11:30",
        "startTime": out.get("startTime") or "13:00",
    }]
    out["eventDate"] = day
    out["eventEndDate"] = day
    out["eventDates"] = [day]
    out["eventCount"] = 1
    values = _urls(out)
    if GIFT_OFFICIAL not in values:
        values.append(GIFT_OFFICIAL)
    out["urls"] = values
    out.setdefault("officialScheduleUrl", GIFT_OFFICIAL)
    return out


def _missing_more_star_gift(events: Iterable[dict]) -> dict | None:
    events = list(events)
    if any(
        event.get("group") == "MORE STAR"
        and _day(event) == "2026-11-28"
        and "GIFT" in str(event.get("title") or event.get("eventTitle") or "").upper()
        for event in events
    ):
        return None
    # This correction is an enrichment of a discovered GIFT event, not a
    # stand-alone event source.  Requiring the verified organizer-backed
    # CANDY TUNE row prevents this helper from injecting GIFT into unrelated
    # or partial payloads.
    if not any(
        event.get("group") == "CANDY TUNE"
        and _day(event) == "2026-11-28"
        and "GIFT" in str(event.get("title") or event.get("eventTitle") or "").upper()
        and GIFT_OFFICIAL in _urls(event)
        for event in events
    ):
        return None
    title = "GIFT 〜Girls Idol Festival Tokyo〜"
    return {
        "id": "known-gift-more-star-20261128",
        "group": "MORE STAR",
        "title": title,
        "eventTitle": title,
        "displayTitle": title,
        "eventDate": "2026-11-28",
        "eventEndDate": "2026-11-28",
        "eventDates": ["2026-11-28"],
        "eventCount": 1,
        "venue": GIFT_MULTI_VENUE,
        "venueLocations": list(GIFT_LOCATIONS),
        "openTime": "11:30",
        "startTime": "13:00",
        "schedule": [{
            "date": "2026-11-28",
            "venue": GIFT_MULTI_VENUE,
            "venueLocations": list(GIFT_LOCATIONS),
            "openTime": "11:30",
            "startTime": "13:00",
        }],
        "url": GIFT_OFFICIAL,
        "urls": [GIFT_OFFICIAL],
        "officialScheduleUrl": GIFT_OFFICIAL,
        "sourceType": "official-organizer",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official"],
        "eventScope": "external",
        "ticketType": "現在受付なし",
        "applicationStatus": "none",
        "applicationDisplayMode": "schedule-only",
    }


def _repair_sweet_second_fc(event: dict) -> dict:
    out = deepcopy(event)
    if (
        event.get("group") == "SWEET STEADY"
        and str(event.get("applyEnd") or "") == "2026-09-28T23:59"
        and str(event.get("ticketType") or "") == "FC先行"
        and ("FC2次" in str(event.get("title") or "") or SWEET_FC_SECOND_ARTICLE in _urls(event))
        and str(event.get("applyStart") or "") == "2026-09-19T12:00"
    ):
        out["applyStart"] = "2026-09-19T20:00"
        out["applicationWindowVerified"] = True
        out["applicationWindowSource"] = SWEET_FC_SECOND_ARTICLE
        out["deadlineSource"] = SWEET_FC_SECOND_ARTICLE
    return out


def _repair_candy_birthday_facts(event: dict) -> dict:
    """Fill missing occurrence facts only for six verified birthday articles.

    Rechecked 2026-10-20: CANDY NEWS 91529/92278 and 91454/92279.
    A null venue/time must not produce a second concert next to its known
    schedule row. Explicit conflicting facts, other dates and all sale windows
    remain untouched for review instead of being guessed or merged.
    """
    out = deepcopy(event)
    if event.get("group") != "CANDY TUNE":
        return out
    verified = {
        "2026-12-03": ("村川緋杏", ("91529", "92278"), "92965"),
        "2026-12-16": ("福山梨乃", ("91454", "92279"), "92964"),
    }
    day = _day(event)
    if day not in verified:
        return out
    person, articles, central = verified[day]
    source_urls = {"https://candytune.asobisystem.com/news/detail/" + article for article in articles}
    source_urls.add("https://kawaiilab.asobisystem.com/news/detail/" + central)
    actual_urls = {re.sub(r"[?#].*$", "", value).rstrip("/") for value in _urls(event)}
    title = str(event.get("title") or event.get("eventTitle") or "")
    if not (source_urls & actual_urls) or person not in title or "生誕祭" not in title:
        return out
    dates = {str(value)[:10] for value in event.get("eventDates") or []}
    schedule = event.get("schedule") or []
    dates.update(str(row.get("date") or "")[:10] for row in schedule if isinstance(row, dict))
    if dates - {day}:
        return out
    rows = [out, *(row for row in schedule if isinstance(row, dict))]
    for row in rows:
        if row.get("openTime") not in (None, "", "17:30") or row.get("startTime") not in (None, "", "19:00"):
            return out
        venue = str(row.get("venue") or "")
        if venue and not ("SGCホール有明" in venue or "SGC HALL ARIAKE" in venue):
            return out
    facts = {"venue": "東京都 SGCホール有明", "openTime": "17:30", "startTime": "19:00"}
    changed = False
    for row in [out, *(row for row in out.get("schedule") or [] if isinstance(row, dict))]:
        for field, value in facts.items():
            if not row.get(field):
                row[field] = value
                changed = True
    if not changed:
        return out
    out["performanceFactSources"] = list(dict.fromkeys([
        *(out.get("performanceFactSources") or []),
        *("https://candytune.asobisystem.com/news/detail/" + article for article in articles),
    ]))
    return out


def _repair_more_star_seventh(event: dict) -> dict:
    out = deepcopy(event)
    title = str(event.get("title") or event.get("eventTitle") or "")
    if event.get("group") != "MORE STAR" or "単独ライブ 7th STAR" not in title:
        return out
    is_original_fc_reception = (
        event.get("applyStart") == "2026-10-07T18:00"
        or event.get("applyEnd") == "2026-10-12T23:59"
        or event.get("applicationWindowSource") == MORE_STAR_7TH_NEWS
        or (
            event.get("sourcePublishedAt") == "2026-10-07"
            and event.get("discoverySourceUrl") == MORE_STAR_7TH_NEWS
        )
        or title.startswith("2026.10.07")
    )
    out.update({
        "eventDate": MORE_STAR_7TH_DAY,
        "eventEndDate": MORE_STAR_7TH_DAY,
        "eventDates": [MORE_STAR_7TH_DAY],
        "eventCount": 1,
        "venue": "東京都 ヒューリックホール東京",
        "openTime": "17:00",
        "startTime": "18:00",
        "schedule": [{
            "date": MORE_STAR_7TH_DAY,
            "venue": "東京都 ヒューリックホール東京",
            "openTime": "17:00",
            "startTime": "18:00",
        }],
        "officialScheduleUrl": MORE_STAR_7TH_SCHEDULE,
        "sourceType": "official-schedule",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official"],
    })
    if is_original_fc_reception:
        out.update({
            "ticketType": "FC先行",
            "applyStart": "2026-10-07T18:00",
            "applyEnd": "2026-10-12T23:59",
            "applicationWindowSource": MORE_STAR_7TH_NEWS,
            "url": MORE_STAR_7TH_NEWS,
        })
    else:
        out.update({
            "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-25T23:59",
            "applicationWindowSource": MORE_STAR_7TH_FC,
            "url": MORE_STAR_7TH_FC,
        })
    values = [
        value for value in _urls(out)
        if not (is_original_fc_reception and value == MORE_STAR_7TH_FC)
    ]
    supporting_urls = (
        (MORE_STAR_7TH_NEWS, MORE_STAR_7TH_SCHEDULE)
        if is_original_fc_reception
        else (MORE_STAR_7TH_NEWS, MORE_STAR_7TH_FC, MORE_STAR_7TH_SCHEDULE)
    )
    for value in supporting_urls:
        if value not in values:
            values.append(value)
    out["urls"] = values
    for key in ("sourceStale", "sourceStaleSince", "releaseRetentionReason"):
        out.pop(key, None)
    return out


def _is_disaster_relief_concert(event: dict) -> bool:
    title = str(event.get("title") or event.get("eventTitle") or "")
    title_key = re.sub(r"[\s　『』「」]", "", title)
    return _day(event) == "2027-01-19" and "災害支援基金コンサート" in title_key


def _repair_disaster_relief_concert(event: dict) -> dict:
    out = deepcopy(event)
    if not _is_disaster_relief_concert(event):
        return out
    original_urls = _urls(out)
    out.update({
        "group": "KAWAII LAB.合同",
        "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
        "venue": "東京都 日本武道館",
        "openTime": "17:00",
        "startTime": "18:00",
    })
    is_general_sale = (
        str(out.get("applyStart") or "") >= "2026-11-21"
        or "一般発売" in str(out.get("ticketType") or "")
    )
    if not is_general_sale:
        out.update({
            "ticketType": "チケット受付",
            "applyStart": "2026-10-19T20:00",
            "applyEnd": "2026-11-01T23:59",
            "applicationWindowVerified": True,
            "url": DISASTER_RELIEF_PIA,
            "applicationWindowSource": DISASTER_RELIEF_NEWS,
            "deadlineVerified": True,
            "deadlineSource": DISASTER_RELIEF_NEWS,
            "sourceType": "auto",
            "primarySource": "official",
            "ticketProvider": "pia",
            "sourceCandidates": ["official", "pia"],
        })
    values = list(dict.fromkeys([*original_urls, *_urls(out)]))
    for value in (DISASTER_RELIEF_ORGANIZER, DISASTER_RELIEF_PIA, DISASTER_RELIEF_NEWS):
        if value not in values:
            values.append(value)
    out["urls"] = values
    return out


def _collapse_disaster_relief_concert(events: list[dict]) -> tuple[list[dict], int]:
    matches = [
        event for event in events
        if _is_disaster_relief_concert(event)
        and str(event.get("applyStart") or "") < "2026-11-21"
        and "一般発売" not in str(event.get("ticketType") or "")
    ]
    if len(matches) < 2:
        return events, 0
    winner = max(matches, key=lambda event: (bool(event.get("sourcePublishedAt")), len(_urls(event))))
    combined_urls = list(dict.fromkeys(url for event in matches for url in _urls(event)))
    winner["urls"] = combined_urls
    result = [event for event in events if event not in matches]
    result.append(winner)
    return result, len(matches) - 1


def _is_invalid_disaster_relief_day2_target_row(event: dict) -> bool:
    title_key = re.sub(r"[\s　『』「」]", "", str(event.get("title") or event.get("eventTitle") or ""))
    return (
        _day(event) == "2027-01-20"
        and "災害支援基金コンサート" in title_key
        and str(event.get("group") or "") in {
            "FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "KAWAII LAB.合同"
        }
    )


def _disaster_relief_general_sales() -> list[dict]:
    common = {
        "group": "KAWAII LAB.合同",
        "title": "災害支援基金コンサート",
        "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
        "ticketType": "一般発売",
        "applyStart": "2026-11-21T10:00",
        "resultDate": None,
        "paymentEnd": None,
        "eventDate": "2027-01-19",
        "venue": "東京都 日本武道館",
        "openTime": "17:00",
        "startTime": "18:00",
        "applicationStatus": "open",
        "applicationWindowVerified": True,
        "deadlineVerified": True,
        "applicationDisplayMode": "band",
        "eventScope": "external",
        "sourceChannel": "known-official-correction",
    }
    rows = []
    for provider, url, apply_end in (
        ("pia", DISASTER_RELIEF_PIA_GENERAL, "2027-01-07T23:59"),
        ("eplus", DISASTER_RELIEF_EPLUS_GENERAL, "2027-01-15T18:00"),
    ):
        rows.append({
            **common,
            "id": f"known-disaster-relief-20270119-{provider}-general",
            "ticketProvider": provider,
            "applyEnd": apply_end,
            "url": url,
            "urls": [url, DISASTER_RELIEF_ORGANIZER, DISASTER_RELIEF_NEWS],
            "sourceType": provider,
            "primarySource": provider,
            "sourceCandidates": ["official", provider],
            "applicationWindowSource": url,
            "deadlineSource": url,
        })
    return rows


def _upsert_disaster_relief_general_sales(events: list[dict]) -> tuple[list[dict], int]:
    if not any(_is_disaster_relief_concert(event) for event in events):
        return events, 0
    out = list(events)
    added = 0
    for expected in _disaster_relief_general_sales():
        provider = expected["ticketProvider"]
        matches = [
            event for event in out
            if _is_disaster_relief_concert(event)
            and event.get("ticketProvider") == provider
            and "一般発売" in str(event.get("ticketType") or "")
        ]
        equivalent_discovered = [
            event for event in matches
            if event.get("id") != expected["id"]
            and event.get("applyStart") == expected["applyStart"]
            and event.get("applyEnd") == expected["applyEnd"]
        ]
        if equivalent_discovered:
            # The known row is only a fallback for a temporarily missed
            # playguide result.  Once the collector has the same provider and
            # window, keep one richer collected row and remove both a fallback
            # persisted by a previous generation and repeated collector rows.
            winner = max(
                equivalent_discovered,
                key=lambda event: (len(_urls(event)), bool(event.get("sourceObservedAt"))),
            )
            equivalent = [
                event for event in matches
                if event.get("applyStart") == expected["applyStart"]
                and event.get("applyEnd") == expected["applyEnd"]
            ]
            winner["urls"] = list(dict.fromkeys(
                url for event in equivalent for url in _urls(event)
            ))
            duplicate_ids = {
                event.get("id") for event in equivalent
                if event is not winner
            }
            out = [event for event in out if event.get("id") not in duplicate_ids]
            continue
        if matches:
            continue
        out.append(expected)
        added += 1
    return out, added


def _reconcile_disaster_relief_pia_second_sale(events: list[dict]) -> tuple[list[dict], int]:
    """Organizer retired general phase one; Pia offers a separate first-come lot."""
    day = "2027-01-19"
    begin, end = "2026-12-12T10:00", "2026-12-20T23:59"
    announcement = "https://hearts-as-one.jp/news/67/"
    closure = "https://hearts-as-one.jp/news/66/"
    portal = "https://w.pia.jp/t/cc2027-soluna/"
    seller_event = "https://t.pia.jp/pia/event/event.do?eventCd=2690954"
    # Keep the original portal. The restored Pia detail confirms the 1/19
    # allocation and end state; NEWS 67/77 give the exact historical window.
    exact = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2690954&rlsCd=002"
    old_general = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2640190&rlsCd=001"
    ident = "known-disaster-relief-20270119-pia-second-special"
    if not any(_is_disaster_relief_concert(r) for r in events):
        return events, 0
    out = []
    previous = []
    for row in events:
        if not _is_disaster_relief_concert(row):
            out.append(row)
            continue
        url = str(row.get("url") or "").replace("&amp;", "&")
        typ = str(row.get("ticketType") or "")
        windows = (row.get("applyStart"), row.get("applyEnd"))
        provider = row.get("ticketProvider") or row.get("sourceType")
        if row.get("id") == ident or (provider == "pia" and (
            url == exact or (url in {portal, seller_event} and windows == (begin, end))
        )):
            previous.append(row)
            continue
        if (provider == "pia" and "一般発売" in typ
                and (url == old_general or (url == DISASTER_RELIEF_PIA_GENERAL
                     and row.get("applyStart") == "2026-11-21T10:00"))):
            # Keep the advertised window for history; don't turn the stale
            # vendor landing-card schedule into a live CTA after termination.
            status = row.get("applicationStatus")
            row = {**row, "applicationStatus": status if status in {"sold_out", "sold-out", "ended"} else "closed",
                   "applicationClosedAt": "2026-12-10T18:00", "applicationCloseSource": closure,
                   "urls": list(dict.fromkeys([*_urls(row), closure]))}
        out.append(row)
    closed = next((r.get("applicationStatus") for r in previous if r.get("applicationStatus")
                   in {"sold_out", "sold-out", "ended", "closed"}), None)
    ticket = {
        "id": ident, "group": "KAWAII LAB.合同", "title": "災害支援基金コンサート",
        "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
        "eventDate": day, "venue": "東京都 日本武道館", "openTime": "17:00", "startTime": "18:00",
        "ticketType": "2次特別受付（1/19公演・先着）",
        "ticketProvider": "pia", "url": portal,
        "urls": [portal, seller_event, announcement, exact, "https://hearts-as-one.jp/news/77/"],
        "applyStart": begin, "applyEnd": end,
        "applicationStatus": closed or "ended",
        "applicationStartVerified": True, "applicationWindowVerified": True,
        "applicationWindowSource": announcement, "deadlineVerified": True, "deadlineSource": announcement,
        "applicationDisplayMode": "offers", "eventScope": "external",
        "sourceChannel": "known-official-correction", "sourceType": "pia", "primarySource": "pia",
    }
    out.append(ticket)
    return out, int(out != events)


def _reconcile_disaster_relief_dec23_sales(
    events: list[dict], *, as_of: str | None = None,
) -> tuple[list[dict], int]:
    """NEWS 77: Pia opened two days before Lawson/eplus; the next general sale has no end yet."""
    day1 = [r for r in events if _is_disaster_relief_concert(r)]
    if not day1:
        return events, 0
    notice = DISASTER_RELIEF_ORGANIZER + "news/77/"
    detail = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2640190&rlsCd=005"
    pia_id = "known-disaster-relief-20270119-pia-third-special"
    general_id = "known-disaster-relief-20270119-general-2"
    begin, end = "2026-12-23T18:00", "2027-01-04T23:59"
    general_start = "2027-01-06T10:00"
    now = (as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes"))[:16]

    def is_third(row):
        if row.get("id") == pia_id:
            return True
        if (row.get("ticketProvider") or row.get("sourceType")) != "pia":
            return False
        url = str(row.get("url") or "").replace("&amp;", "&")
        parts = urlsplit(url)
        params = parse_qs(parts.query)
        return (parts.hostname == "t.pia.jp" and parts.path == "/pia/ticketInformation.do"
                and params.get("eventCd") == ["2640190"] and params.get("rlsCd") == ["005"]) or (
            url in {DISASTER_RELIEF_PIA_GENERAL, DISASTER_RELIEF_PIA}
            and (row.get("applyStart"), row.get("applyEnd")) == (begin, end))

    third = [r for r in day1 if is_third(r)]
    general = [r for r in day1 if r.get("id") == general_id]
    out = [r for r in events if r not in third and r not in general]
    common = {
        "group": "KAWAII LAB.合同", "title": "災害支援基金コンサート",
        "participants": ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY"],
        "eventDate": "2027-01-19", "venue": "東京都 日本武道館", "openTime": "17:00", "startTime": "18:00",
        "eventScope": "external", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-23", "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationDisplayMode": "band",
    }
    closed = next((status for status in ("sold_out", "sold-out", "ended", "closed")
                   if any(r.get("applicationStatus") == status for r in third)), None)
    if not closed and now > end:
        closed = "ended"
    out.append({
        **common, "id": pia_id, "ticketType": "3次特別受付（1/19公演・先着）",
        "ticketProvider": "pia", "sourceType": "pia", "primarySource": "pia",
        "url": detail, "urls": list(dict.fromkeys([detail, DISASTER_RELIEF_PIA_GENERAL, notice,
                                                    *[u for r in third for u in _urls(r)]])),
        "applyStart": begin, "applyEnd": end, "applicationWindowSource": detail,
        "deadlineVerified": True, "deadlineSource": detail,
        "applicationStatus": "sold_out" if closed == "sold-out" else closed or ("upcoming" if now < begin else "open"),
        **({"applicationDisplayMode": "offers"} if closed else {}),
    })
    # Keep each real seller rather than duplicating them with a start-only
    # organizer entry. Never infer its deadline from November's general sale.
    if not any(r.get("id") != general_id and r.get("applyStart") == general_start
               and "一般" in str(r.get("ticketType") or "") and r.get("url") for r in day1):
        url = DISASTER_RELIEF_ORGANIZER + "#ticket"
        out.append({
            **common, "id": general_id, "ticketType": "一般2次発売",
            "ticketProvider": "official", "sourceType": "official-ticket", "primarySource": "official",
            "url": url, "urls": [url, notice], "applyStart": general_start,
            "applicationWindowSource": notice, "windowCompleteness": "start-only",
            "applicationStatus": next((r["applicationStatus"] for r in general
                                       if r.get("applicationStatus") in {"ended", "closed", "sold_out"}), "observed"),
        })
    return out, int(out != events)


def _add_k_arena_club_tour_lottery(events: list[dict]) -> int:
    """The venue's separate members' draw covers only the two Yokohama shows."""
    notice = "https://members.k-arena-club.com/sitenews_det.php?id=22262"
    members_entry = "https://members.k-arena-club.com/sitenews_det.php?id=22263"
    venue_schedule = "https://k-arena.com/schedule/20270213-1/"
    dates = {"2027-02-13": ("15:00", "17:00"), "2027-02-14": ("14:00", "16:00")}
    title = "KAWAII LAB. 5th ANNIVERSARY TOUR"
    participants = ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"]
    count = 0
    for day, (doors, start) in dates.items():
        shows = [r for r in events if r.get("group") == "KAWAII LAB.合同"
                 and "5TH ANNIVERSARY TOUR" in str(r.get("title") or r.get("eventTitle") or "").upper()
                 and "Kアリーナ横浜" in str(r.get("venue") or "").replace("Ｋ", "K")
                 and (_day(r) == day or any(slot.get("date") == day
                                            and slot.get("startTime") == start
                                            for slot in r.get("schedule") or []))]
        if not shows or any(o.get("url") == members_entry
                           for r in shows for o in [r, *(r.get("offers") or [])]):
            continue
        events.append({
            "id": f"known-k-arena-club-tour-lottery-{day}",
            "group": "KAWAII LAB.合同", "participants": participants.copy(),
            "title": title, "eventDate": day, "venue": "Kアリーナ横浜",
            "openTime": doors, "startTime": start, "eventScope": "kawaii-lab",
            "url": members_entry, "urls": [members_entry, notice, venue_schedule],
            "ticketProvider": "official", "ticketType": "Ｋアリーナクラブ会員限定抽選",
            "ticketNotice": "Ｋアリーナクラブ会員向け。詳細は会場公式のお知らせをご確認ください。",
            "applyStart": "2026-12-12T12:00", "applyEnd": "2026-12-17T23:59",
            "applicationStartVerified": True, "applicationWindowVerified": True,
            "applicationWindowSource": notice, "deadlineVerified": True, "deadlineSource": notice,
            "applicationStatus": "observed", "applicationDisplayMode": "band",
            "sourceChannel": "known-official-correction", "sourceType": "official-ticket",
            "primarySource": "official",
        })
        count += 1
    return count


def _add_sweet_budokan_prereserve(events: list[dict]) -> int:
    """Recover the new round announced on the fixed show microsite, not NEWS."""
    event_day = "2027-03-04"
    begin, end = "2026-12-12T18:00", "2026-12-21T23:59"
    source = "https://sweetsteady.asobisystem.com/feature/sweetsteady_3rdanniversarylive_NipponBudokan"
    seller = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546"
    listing = "https://t.pia.jp/pia/event/event.do?eventCd=2640601"
    portal = "https://w.pia.jp/t/sweetsteady-3rdanniversary/"
    ident = "known-sweet-steady-20270304-budokan-pia-prereserve"

    def same_show(row):
        title = str(row.get("title") or row.get("eventTitle") or "").upper()
        return (row.get("group") == "SWEET STEADY" and _day(row) == event_day
                and "日本武道館" in str(row.get("venue") or "")
                and "3RD ANNIVERSARY LIVE" in title)

    rows = [row for row in events if same_show(row)]
    if not rows:
        return 0
    rounds = [offer for row in rows for offer in [row, *(row.get("offers") or [])]
              if (offer.get("ticketProvider") or offer.get("provider") or offer.get("sourceType")) == "pia"
              and (offer.get("url") == seller or (offer.get("applyStart"), offer.get("applyEnd")) == (begin, end))
              and "プレリザーブ" in str(offer.get("ticketType") or "")]
    window = {
        "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": seller,
        "deadlineVerified": True, "deadlineSource": seller,
    }
    result = {"resultDate": "2026-12-24T20:00", "resultDateSource": seller,
              "resultDeliveryNotice": "20:00頃から順次"}
    if rounds:
        for offer in rounds:
            if offer.get("url") != seller:
                continue
            offer.update(window)
            if not offer.get("resultDate"):
                offer.update(result)
            offer["urls"] = list(dict.fromkeys([*_urls(offer), seller, listing, source, portal]))
            if str(offer.get("applicationStatus", "")).lower() not in {"closed", "ended", "sold_out", "sold-out"}:
                offer["applicationDisplayMode"] = "band"
        # Let a directly collected seller offer own the live state/CTA.
        if any(offer.get("id", offer.get("sourceRowId")) != ident for offer in rounds):
            events[:] = [row for row in events if row.get("id") != ident]
        return 0
    events.append({
        "id": ident, "group": "SWEET STEADY", "title": "SWEET STEADY 3rd ANNIVERSARY LIVE",
        "eventDate": event_day, "venue": "東京都 日本武道館", "openTime": "17:00", "startTime": "18:30",
        "ticketProvider": "pia", "ticketType": "プレリザーブ", "applicationStatus": "open",
        **window, **result, "applicationDisplayMode": "band",
        "url": seller, "urls": [seller, listing, source, portal], "eventScope": "kawaii-lab",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction", "primarySource": "official",
    })
    return 1


def _add_sweet_sakina_prereserve(events: list[dict]) -> int:
    """Anchor the X-announced Pia round to the existing birthday performance."""
    day = "2027-02-28"
    listing = "https://t.pia.jp/pia/event/event.do?eventCd=2690200"
    seller = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=49183"
    official = "https://x.com/SWEET_STEADY/status/2131947218646990896"
    ident = "sweet-sakina-pia-49183-20270228"

    def same_show(row):
        venue = str(row.get("venue") or "").upper()
        return (row.get("group") == "SWEET STEADY" and _day(row) == day
                and "山内咲奈" in str(row.get("eventTitle") or row.get("title") or "")
                and ("SGC HALL ARIAKE" in venue or "SGCホール有明" in venue))

    rows = [row for row in events if same_show(row)]
    if not rows:
        return 0
    offers = [offer for row in rows for offer in (row, *(row.get("offers") or []))
              if offer.get("url") == seller]
    if any(offer.get("id", offer.get("sourceRowId")) != ident for offer in offers):
        # The exact seller's own row wins, including closures and later edits.
        events[:] = [row for row in events if row.get("id") != ident]
        return 0
    if offers:
        return 0
    title = "SWEET STEADY 山内咲奈 BIRTHDAY LIVE 2027"
    venue = "東京都 SGCホール有明"
    events.append({
        "id": ident, "group": "SWEET STEADY", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:30", "startTime": "19:00",
        "eventScope": "kawaii-lab", "sourceType": "official-ticket",
        "sourceChannel": "known-official-correction", "primarySource": "official",
        "url": seller, "urls": [seller, listing, official], "ticketProvider": "pia",
        "ticketType": "プレリザーブ", "applicationStatus": "open", "applicationDisplayMode": "band",
        "applyStart": "2026-12-13T12:00", "applyEnd": "2026-12-17T23:59",
        "applicationStartVerified": True, "applicationWindowVerified": True,
        "applicationWindowSource": seller, "deadlineVerified": True, "deadlineSource": seller,
        "resultDate": "2026-12-23T20:00", "resultDateSource": seller,
        "resultDeliveryNotice": "20:00頃から順次",
    })
    return 1


def _is_candy_online_20261020(event: dict) -> bool:
    return (
        event.get("group") == "CANDY TUNE"
        and _day(event) == CANDY_ONLINE_20261020_DAY
        and event.get("eventCategory") == "online-benefit"
        and "オンライン特典会" in str(event.get("title") or event.get("eventTitle") or "")
    )


def _merge_fruits_christmas_online_schedule_aliases(events: list[dict]) -> tuple[list[dict], int]:
    """The official day pages point to the same two-day SUKISUKI lottery."""
    product = "https://sukisuki-shop.com/goods/6500000005940"
    official = {
        "2026-12-17": "https://fruitszipper.asobisystem.com/live_information/detail/48370",
        "2026-12-18": "https://fruitszipper.asobisystem.com/live_information/detail/48371",
    }

    def is_online(row):
        return row.get("group") == "FRUITS ZIPPER" and row.get("eventCategory") == "online-benefit"

    canonical = [row for row in events if is_online(row) and row.get("url") == product
                 and set(official).issubset({str(part.get("date")) for part in row.get("schedule") or []
                                           if isinstance(part, dict) and (part.get("startTime") == "15:00"
                                               or (part.get("date") == "2026-12-18"
                                                   and part.get("startTime") == "12:00"))})]
    if len(canonical) != 1:
        # Keep the official schedule entries if the shared record is not available.
        return events, 0
    aliases = [row for row in events if is_online(row) and row.get("sourceType") == "official-schedule"
               and _day(row) in official and row.get("url") == official[_day(row)]
               and not (row.get("applyStart") or row.get("applyEnd") or row.get("offers"))]
    winner = canonical[0]
    # Retailer refreshes replace the row and can drop provenance after the
    # schedule aliases were already folded away in an earlier pipeline stage.
    merged = {**winner, "urls": list(dict.fromkeys([product, *(winner.get("urls") or []),
                                                   *official.values()]))}
    return [merged if row is winner else row for row in events
            if not any(row is alias for alias in aliases)], len(aliases)


# The seller's member-specific terms extend Dec 17 only. The start
# notices are published separately by the artist; they do not change the sales.
FRUITS_CHRISTMAS_BINGO_DEADLINES = {
    "2026-12-17": "2026-12-17T17:00",
    "2026-12-18": "2026-12-18T13:30",
}
FRUITS_CHRISTMAS_STREAM_CHANGES = {
    "2026-12-17": ("16:00", "https://x.com/FRUITS_ZIPPER/status/2133441895464632379"),
    "2026-12-18": ("12:00", "https://x.com/FRUITS_ZIPPER/status/2133775333396480458"),
}


def _reconcile_fruits_christmas_bingo_deadlines(events: list[dict]) -> tuple[list[dict], int]:
    """SUKISUKI 5941 uses one listing but separate session deadlines."""
    product = "https://sukisuki-shop.com/goods/6500000005941"
    schedule_sources = {
        "2026-12-17": "https://fruitszipper.asobisystem.com/live_information/detail/48370",
        "2026-12-18": "https://fruitszipper.asobisystem.com/live_information/detail/48371",
    }
    found = [r for r in events if r.get("group") == "FRUITS ZIPPER"
             and r.get("eventCategory") == "online-benefit" and str(r.get("url") or "").split("?")[0] == product
             and any(day in schedule_sources for day in [_day(r), *(r.get("eventDates") or [])])]
    if not found:
        return events, 0
    canonical = []
    for day, source in schedule_sources.items():
        relevant = [r for r in found if _day(r) == day or day in (r.get("eventDates") or []) or any(
            p.get("date") == day for p in r.get("schedule") or [] if isinstance(p, dict))]
        if not relevant:
            continue
        base = next((r for r in relevant if r.get("id") == "fruits-xmas-bingo-" + day), relevant[0])
        venue = "オンライン（SUKISUKI）"
        rescheduled_start, _ = FRUITS_CHRISTMAS_STREAM_CHANGES[day]
        starts = rescheduled_start if base.get("startTime") == rescheduled_start else "15:00"
        row = {**base, "id": "fruits-xmas-bingo-" + day, "eventDate": day, "eventEndDate": day,
               "eventDates": [day], "eventCount": 1, "schedule": [{"date": day, "startTime": starts, "venue": venue}],
               "venue": venue, "startTime": starts, "url": product,
               "urls": list(dict.fromkeys([product, source, *(base.get("urls") or [])]))
                   if base.get("id") == "fruits-xmas-bingo-" + day else [product, source],
               "ticketType": "オンライン特典会・ビンゴ先着販売",
               "applyStart": "2026-12-10T20:00", "applyEnd": FRUITS_CHRISTMAS_BINGO_DEADLINES[day],
               "applicationStartVerified": True, "applicationWindowVerified": True,
               "applicationWindowSource": product, "deadlineVerified": True, "deadlineSource": product}
        if row.get("applicationStatus") in {"closed", "ended", "sold_out"} and len(relevant) > 0:
            # A listing-wide seller status is trustworthy for both sessions
            # only if the exact listing was withdrawn/sold out, not merely a day expired.
            if row["applicationStatus"] != "sold_out" and _day(base) != day:
                row.pop("applicationStatus", None)
        canonical.append(row)
    if found == canonical:
        return events, 0
    return [r for r in events if r not in found] + canonical, len(canonical)


def _attach_fruits_christmas_stream_change(
    events: list[dict], *, day: str, start: str, post: str, artist: str, notice_text: str,
) -> tuple[list[dict], int]:
    """Apply only the verified session's start change; never reopen sales."""
    products = {f"https://sukisuki-shop.com/goods/650000000{id_}" for id_ in (5940, 5941)}
    ident = "fruits-xmas-" + day.replace("-", "") + "-stream-change"
    out, changed, anchor = [], 0, None
    for row in events:
        current = row
        if (row.get("group") == "FRUITS ZIPPER" and row.get("eventCategory") == "online-benefit"
                and row.get("url") in products and artist in _urls(row)
                and (_day(row) == day or any(p.get("date") == day
                     for p in row.get("schedule") or [] if isinstance(p, dict)))):
            current = {**row, "urls": list(dict.fromkeys([*(row.get("urls") or []), post]))}
            if row.get("schedule"):
                current["schedule"] = [
                    {**p, "startTime": start} if isinstance(p, dict) and p.get("date") == day else p
                    for p in row["schedule"]]
            if _day(row) == day:
                current["startTime"] = start
            anchor = current
        changed += current != row
        out.append(current)
    if anchor is not None:
        title = "FRUITS ZIPPER クリスマス オンライン特典会"
        notice = dict(
            id=ident, group="FRUITS ZIPPER", title=title, eventTitle=title, eventDate=day,
            venue="オンライン（SUKISUKI）", startTime=start,
            eventCategory="online-benefit", eventScope="kawaii-lab",
            ticketType="配信時間変更のお知らせ", ticketProvider="official",
            sourceType="official", primarySource="official", url=post, urls=[post],
            applicationDisplayMode="notice-only", applicationStatus="observed",
            ticketNotice=notice_text,
        )
        index = next((i for i, r in enumerate(out) if r.get("id") == ident), len(out))
        if index == len(out):
            out.append(notice)
            changed += 1
        elif out[index] != notice:
            out[index] = notice
            changed += 1
    return out, changed


def _attach_fruits_christmas_day1_stream_change(events: list[dict]) -> tuple[list[dict], int]:
    day = "2026-12-17"
    start, post = FRUITS_CHRISTMAS_STREAM_CHANGES[day]
    return _attach_fruits_christmas_stream_change(
        events, day=day, start=start, post=post,
        artist="https://fruitszipper.asobisystem.com/live_information/detail/48370",
        notice_text="12/17の配信開始は15:00から16:00に変更されました。",
    )


def _attach_fruits_christmas_day2_stream_change(events: list[dict]) -> tuple[list[dict], int]:
    day = "2026-12-18"
    start, post = FRUITS_CHRISTMAS_STREAM_CHANGES[day]
    return _attach_fruits_christmas_stream_change(
        events, day=day, start=start, post=post,
        artist="https://fruitszipper.asobisystem.com/live_information/detail/48371",
        notice_text="12/18は櫻井優衣 12:00〜、鎮西寿々歌 15:00〜（予定）、早瀬ノエル 14:00〜に変更。ビンゴ付き商品の販売は13:30まで。",
    )


def _upsert_notice_row(events: list[dict], row: dict) -> int:
    index = next((i for i, r in enumerate(events) if r.get("id") == row["id"]), len(events))
    if index == len(events):
        events.append(row)
    elif events[index] != row:
        events[index] = row
    else:
        return 0
    return 1


def _attach_japan_jam_first_round(events: list[dict]) -> int:
    artist = "https://cutiestreet.asobisystem.com/live_information/detail/48842"
    seller = "https://japanjam.jp/2027/ticket/"
    day = "2027-05-01"
    anchor = next((r for r in events if r.get("group") == "CUTIE STREET"
                   and _day(r) == day and r.get("url") == artist
                   and "JAPAN JAM 2027" in str(r.get("title") or "")
                   and "蘇我スポーツ公園" in str(r.get("venue") or "")), None)
    if anchor is None:
        return 0
    offer = dict(
        sourceRowId="cutie-japan-jam-20270501-first-lottery", sourceGroup="CUTIE STREET",
        provider="official", url=seller, urls=[seller, artist], ticketType="第1次抽選先行",
        applyStart="2026-12-18T15:00", applyEnd="2026-12-21T16:00",
        resultDate="2026-12-24T16:00", paymentStart="2026-12-24T16:00", paymentEnd="2026-12-28T16:00",
        applicationWindowVerified=True, applicationWindowSource=seller,
        deadlineVerified=True, deadlineSource=seller,
    )
    # The organizer uses one ticket page for successive draws. Replace
    # only this first round; a shared URL does not identify a reception.
    offers = [o for o in (anchor.get("offers") or []) if not (
        o.get("sourceRowId") == offer["sourceRowId"]
        or (o.get("url") == seller and o.get("ticketType") == offer["ticketType"]
            and o.get("applyStart") == offer["applyStart"] and o.get("applyEnd") == offer["applyEnd"])
    )] + [offer]
    fields = {"offers": offers, "applicationDisplayMode": "offers", "applicationStatus": "offers",
              "urls": list(dict.fromkeys([artist, *(anchor.get("urls") or []), seller]))}
    if all(anchor.get(k) == v for k, v in fields.items()):
        return 0
    anchor.update(fields)
    return 1


def _attach_sweet_tokyo_counter_20261218(events: list[dict]) -> int:
    url = "https://sweetsteady.asobisystem.com/news/detail/99907"
    day = "2026-12-18"
    if not any(r.get("group") == "SWEET STEADY" and _day(r) == day
               and "Snow Sparkle" in str(r.get("title") or "")
               and r.get("startTime") == "18:30" and "SGC HALL ARIAKE" in str(r.get("venue") or "")
               for r in events):
        return 0
    row = dict(
        id="71c71989257f6c470095ce", group="SWEET STEADY",
        title="SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
        eventDate=day, venue="東京都 SGC HALL ARIAKE", openTime="17:00", startTime="18:30",
        eventScope="kawaii-lab", url=url, urls=[url], ticketType="会場当日券（注釈付き指定席）",
        sourceType="official-ticket", primarySource="official",
        applicationDisplayMode="notice-only", applicationStatus="observed",
        ticketNotice="17:00整列開始。注釈付き指定席7,500円、現金のみ・1人1枚。販売状況と本人確認書類は公式案内をご確認ください。",
    )
    return _upsert_notice_row(events, row)


def _attach_agestock_first_round_notice(events: list[dict]) -> int:
    """Fill the organizer's performance times and the exact verified first Pia sale."""
    artist = "https://candytune.asobisystem.com/live_information/detail/48449"
    organizer = "https://2027.agestock.jp/"
    post = "https://x.com/_AGESTOCK/status/2130981031557877937"
    more_star_post = "https://x.com/MORE_STAR_/status/2136779063985402178"
    redirect = "https://w.pia.jp/t/agestock2027/"
    seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=002"
    listing = "https://t.pia.jp/pia/event/event.do?eventCd=2643878"
    ident = "known-agestock-first-sale-20261212"
    day = "2027-03-07"
    begin, end = "2026-12-12T12:00", "2026-12-20T23:59"
    matches = [r for r in events if r.get("group") in {"CANDY TUNE", "SWEET STEADY", "MORE STAR", "KAWAII LAB.合同"} and _day(r) == day
               and (artist in _urls(r) or "AGESTOCK2027" in re.sub(
                   r"\s+", "", unicodedata.normalize("NFKC", str(r.get("eventTitle") or r.get("title") or ""))).upper())]
    def same_round(offer):
        url = str(offer.get("url") or "").replace("&amp;", "&")
        # The event landing page is shared with later phases: require the
        # first sale's window on ambiguous links, or the exact round URL.
        exact = (url.startswith("https://t.pia.jp/pia/ticketInformation.do?")
                 and re.search(r"[?&]eventCd=2643878(?:[&#]|$)", url)
                 and re.search(r"[?&]rlsCd=0*2(?:[&#]|$)", url))
        old_link = url in {redirect, listing}
        verified_window = (offer.get("applyStart"), offer.get("applyEnd")) == (begin, end)
        terminal = offer.get("applicationStatus") in {"sold_out", "sold-out", "closed", "ended"}
        return bool((exact or old_link) and (verified_window or (exact and terminal)))

    has_native = any(isinstance(o, dict) and o.get("sourceRowId") != ident and same_round(o)
                     for r in matches for o in [r, *(r.get("offers") or [])])
    target = next((r for r in matches if r.get("url") == artist), matches[0] if matches else None)
    changed = 0
    for row in matches:
        before = deepcopy(row)
        # Organizer confirmed SWEET STEADY and then MORE STAR for the same
        # evening performance. Keep the three target groups separate from IRC.
        row["group"] = "KAWAII LAB.合同"
        row["participants"] = ["CANDY TUNE", "SWEET STEADY", "MORE STAR"]
        row["eventScope"] = "external"
        row["urls"] = list(dict.fromkeys([*_urls(row), organizer, more_star_post]))
        # A newly discovered Pia row has no artist schedule after the group
        # identity becomes joint; fill verified occurrence facts before merge.
        for key, value in (("venue", "東京都 国立代々木競技場 第一体育館"),
                           ("openTime", "17:00"), ("startTime", "18:00")):
            if not row.get(key):
                row[key] = value
        offers = [o for o in row.get("offers") or [] if not isinstance(o, dict) or o.get("sourceRowId") != ident]
        if row is target:
            # Fill missing values, rather than overwriting any future artist update.
            for key, value in (("openTime", "17:00"), ("startTime", "18:00")):
                if not row.get(key):
                    row[key] = value
            slots = row.get("schedule") or [{"date": day, "venue": row.get("venue")}]
            row["schedule"] = [
                {**slot, **{key: row[key] for key in ("openTime", "startTime") if not slot.get(key)}}
                if isinstance(slot, dict) and slot.get("date") == day else slot
                for slot in slots
            ]
            row["urls"] = list(dict.fromkeys([*_urls(row), organizer, more_star_post]))
            if not has_native:
                prior = next((o for o in row.get("offers") or [] if isinstance(o, dict)
                              and o.get("sourceRowId") == ident and same_round(o)), {})
                offer = {"sourceRowId": ident, "provider": "pia", "ticketProvider": "pia",
                         "ticketType": "一次先行販売（先着・3,000円）", "url": seller,
                         "urls": [seller, redirect, organizer, post],
                         "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
                         "applicationWindowVerified": True, "applicationWindowSource": organizer,
                         "deadlineVerified": True, "deadlineSource": seller,
                         "sourceType": "pia", "primarySource": "pia"}
                if prior.get("applicationStatus") in {"sold_out", "sold-out", "closed", "ended"}:
                    offer["applicationStatus"] = prior["applicationStatus"]
                offers.append(offer)
        if offers != (row.get("offers") or []):
            row["offers"] = offers
            if offers:
                row.update(entityType="performance", applicationDisplayMode="offers", performanceEntityVersion=1)
        changed += row != before
    return changed


def _attach_agestock_second_round(events: list[dict]) -> int:
    """Organizer and exact Pia sales page agree on the second first-come round."""
    day = "2027-03-07"
    artist = "https://candytune.asobisystem.com/live_information/detail/48449"
    organizer = "https://2027.agestock.jp/"
    redirect = "https://w.pia.jp/t/agestock2027/"
    seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=003"
    listing = "https://t.pia.jp/pia/event/event.do?eventCd=2643878"
    ident = "known-agestock-second-sale-20261225"
    begin, end = "2026-12-25T20:00", "2027-01-31T23:59"
    matches = [r for r in events if _day(r) == day and r.get("group") == "KAWAII LAB.合同"
               and r.get("participants") == ["CANDY TUNE", "SWEET STEADY", "MORE STAR"]
               and (artist in _urls(r) or organizer in _urls(r))]
    if not matches:
        return 0
    target = next((r for r in matches if r.get("url") == artist), matches[0])
    def same_round(offer):
        url = str(offer.get("url") or "").replace("&amp;", "&")
        return (url == seller or url in {redirect, listing}
                and (offer.get("applyStart"), offer.get("applyEnd")) == (begin, end))
    facts = dict(provider="pia", ticketProvider="pia", ticketType="二次先行販売（先着・3,000円）",
                 url=seller, applyStart=begin, applyEnd=end, applicationStartVerified=True,
                 applicationWindowVerified=True, applicationWindowSource=organizer,
                 deadlineVerified=True, deadlineSource=seller, sourceType="pia", primarySource="pia")
    before = deepcopy(matches)
    native = []
    for r in matches:
        for o in [r, *(r.get("offers") or [])]:
            if isinstance(o, dict) and same_round(o):
                native.append(o)
                o.update(facts)
                o["urls"] = list(dict.fromkeys([seller, redirect, organizer, *_urls(o)]))
    if not native:
        target["offers"] = [*(target.get("offers") or []), dict(
            facts, sourceRowId=ident, urls=[seller, redirect, organizer])]
        target.update(entityType="performance", applicationDisplayMode="offers", performanceEntityVersion=1)
    # Native Pia discovery can emit a flat sales row beside the already
    # formed official performance card. The public model treats formed
    # cards as authoritative, so fold the exact flat release into its
    # offers first, rather than leaving two same-occurrence cards.
    from performance_entities import _offer_from_event, TOP_LEVEL_TICKET_FIELDS
    flat = [r for r in matches if r.get("url") in {
        seller, "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=002"}]
    removed = 0
    for r in flat:
        offer = _offer_from_event(r)
        if not offer:
            continue
        offer["applicationStartVerified"] = bool(r.get("applicationStartVerified"))
        prior = next((o for o in target.get("offers") or [] if isinstance(o, dict)
                      and o.get("url") == offer["url"]), None)
        if prior is None:
            target["offers"] = [*(target.get("offers") or []), offer]
        else:
            prior.update(offer)
        if r is not target:
            for extra in r.get("offers") or []:
                if extra not in target["offers"]:
                    target["offers"].append(deepcopy(extra))
            events.remove(r)
            removed += 1
        else:
            for field in TOP_LEVEL_TICKET_FIELDS | {"provider", "applicationStartVerified",
                                                    "resultDateSource", "resultDeliveryNotice"}:
                r.pop(field, None)
            r.update(url=organizer, sourceType="official-schedule", primarySource="official",
                     ticketType="現在受付なし", applicationStatus="none")
        target.update(entityType="performance", applicationDisplayMode="offers", performanceEntityVersion=1)
    # A subsequent artist announcement may appear as a separate schedule-only
    # row. Fold verified same-evening mirrors, but preserve any actual sale
    # row (including unknown rounds) for the normal reconciliation flow.
    for r in list(matches):
        if r is target or r not in events:
            continue
        if (r.get("startTime") != "18:00"
                or _offer_from_event(r) is not None
                or r.get("sourceType") != "official-schedule"):
            continue
        if r.get("offers"):
            continue
        target["urls"] = list(dict.fromkeys([*_urls(target), *_urls(r)]))
        events.remove(r)
        removed += 1
    # Rebuilding the first-round fallback may move it behind the second.
    # Keep generated rounds in stable chronological order on repeated runs.
    for r in matches:
        offers = r.get("offers") or []
        indices = [i for i, o in enumerate(offers) if isinstance(o, dict)
                   and o.get("url") in {seller, "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643878&rlsCd=002"}]
        if len(indices) == 2:
            ordered = sorted((offers[i] for i in indices), key=lambda o: o["applyStart"])
            for i, offer in zip(indices, ordered):
                offers[i] = offer
    return removed + sum(old != new for old, new in zip(before, matches))


def _attach_hawaii_2027_and_ponta_notices(events: list[dict]) -> tuple[int, int]:
    """Fill organizer-only details missing from the two artist schedule entries."""
    hawaii = "https://asobiexpo.com/hawaii2027/"
    hawaii_announcement = "https://asobiexpo.com/hawaii2027/archives/769"
    hawaii_artist = {
        "https://fruitszipper.asobisystem.com/live_information/detail/44008",
        "https://cutiestreet.asobisystem.com/live_information/detail/43881",
    }
    artist = "https://sweetsteady.asobisystem.com/live_information/detail/48542"
    stream = "https://au.utapass.auone.jp/lp/pontapass-listen-with-sweet-steady/index.html"
    seller_collection = "https://eventhawaii.com/collections/asobiexpo-hawaii"
    seller_guide = "https://eventhawaii.com/pages/ticket-2027"
    local_short = "https://www.ticketmaster.com/event/0A00657EE24D9E6F"
    local_seller = "https://www.ticketmaster.com/asobiexpo-hawaii-2027-honolulu-hawaii-03-08-2027/event/0A00657EE24D9E6F"
    hawaii_count = ponta_count = 0
    for row in events:
        day, urls = _day(row), set(_urls(row))
        title = str(row.get("title") or row.get("eventTitle") or "")
        before = deepcopy(row)
        if day == "2027-03-08" and "ASOBIEXPO HAWAII 2027" in title.upper() and urls.intersection(hawaii_artist):
            row.update(group="KAWAII LAB.合同", participants=["FRUITS ZIPPER", "CANDY TUNE", "CUTIE STREET"],
                       eventScope="external", urls=list(dict.fromkeys([*_urls(row), hawaii, hawaii_announcement])))
            # The date and performance times in the organizer's release are local.
            # Do not substitute a JST date or overwrite independently collected times.
            time_fields = {"openTime": "16:30", "startTime": "17:30"}
            for field, value in time_fields.items():
                if not row.get(field):
                    row[field] = value
            for slot in row.get("schedule") or []:
                if isinstance(slot, dict) and slot.get("date") == day:
                    for field, value in time_fields.items():
                        if not slot.get(field):
                            slot[field] = row[field]
            local_ident = "asobiexpo-hawaii-2027-ticketmaster-general"
            guide_ident = "asobiexpo-hawaii-2027-jtb-ticket-guide"
            package_ident = "asobiexpo-hawaii-2027-jtb-plan03-notice"
            package = "https://www.oliolihawaii.com/asobiexpo_hawaii_2027tour"
            existing = row.get("offers") or []
            # The EventHawaii ticket guide links to the same Ticketmaster
            # event ID. Keep one general sale; the two published opening
            # times are source information, not two purchase channels.
            def same_general(offer: dict) -> bool:
                return (
                    offer.get("sourceRowId") == local_ident
                    or ("一般" in str(offer.get("ticketType") or "")
                        and any(u.split("?", 1)[0] in {local_seller, local_short}
                                for u in _urls(offer)))
                )

            offers = [o for o in existing if (
                o.get("sourceRowId") not in {"asobiexpo-hawaii-2027-jtb-general", guide_ident, package_ident}
                and not same_general(o)
                and not ("一般" in str(o.get("ticketType") or "")
                         and o.get("url") in {hawaii, hawaii_announcement, seller_collection, seller_guide})
            )]
            matches = [o for o in existing if same_general(o)]
            general = dict(max(matches, key=lambda o: (
                str(o.get("sourceObservedAt") or ""),
                o.get("applicationStatus") in {"sold_out", "ended", "closed"},
                len(o),
            ), default={}))
            general.pop("ticketNotice", None)
            general.update(
                sourceRowId=local_ident, provider="official", ticketProvider="official",
                ticketType="一般発売（Ticketmaster）", url=local_seller,
                urls=list(dict.fromkeys([local_seller, *_urls(general), seller_guide, hawaii_announcement])),
                applyStart="2026-12-12T05:00", applyEnd="2027-03-09T15:30",
                applicationStartVerified=True, applicationWindowVerified=True, applicationWindowSource=local_seller,
                deadlineVerified=True, deadlineSource=local_seller, applicationDisplayMode="offers",
                sourceType="official", primarySource="official",
            )
            offers.extend([general, dict(
                sourceRowId=guide_ident, provider="official", ticketProvider="official",
                ticketType="公演・販売の案内", url=seller_guide, urls=[seller_guide, hawaii_announcement, seller_collection],
                applicationDisplayMode="notice-only", sourceType="official", primarySource="official",
                ticketNotice="開場・開演はハワイ現地時間（予定）。主催者案内では日本時間12/12(土)10:00、Ticketmasterでは05:00。チケット単体の購入先は同じTicketmasterです。",
            )])
            # PLAN 03 is a separate public package, not the two closed member
            # lotteries or another standalone ticket. No verified window.
            if not any(package in _urls(o) for o in offers):
                offers.append(dict(
                    sourceRowId=package_ident, provider="official", ticketProvider="official",
                    ticketType="JTBチケット付きツアー（一般向け）", url=hawaii, urls=[hawaii, package],
                    applicationDisplayMode="notice-only", sourceType="official", primarySource="official",
                    ticketNotice="航空券と公演チケット付き。FC会員以外も対象です。申込条件と空き状況は公式サイトの「PLAN 03」からご確認ください。",
                ))
            row.update(offers=offers, entityType="performance", performanceEntityVersion=1,
                       applicationDisplayMode="offers")
            hawaii_count += row != before
        elif day == "2026-12-11" and row.get("group") == "SWEET STEADY" and artist in urls and "Listen with #2" in title:
            ident = "sweet-steady-ponta-listen-with-20261211-audio"
            offers = [o for o in row.get("offers") or [] if o.get("sourceRowId") != ident]
            if not any(o.get("url") == stream and "音声" in str(o.get("ticketType") or "") for o in offers):
                offers.append(dict(
                    sourceRowId=ident, provider="official", ticketProvider="official", ticketType="音声生配信（有料会員向け）",
                    url=stream, urls=[stream], applicationStatus="observed",
                    applicationDisplayMode="notice-only", sourceType="official", primarySource="official",
                    ticketNotice="12/11(金)19:00。Pontaパスまたはauミュージックパス Unlimitedの有料会員は、auミュージックパスアプリで追加料金なし。会場の募集とは別です。",
                ))
            row.update(offers=offers, entityType="performance", performanceEntityVersion=1,
                       applicationDisplayMode="offers")
            ponta_count += row != before
    return hawaii_count, ponta_count


def _has_impossible_birthday_year(event: dict) -> bool:
    title = str(event.get("title") or event.get("eventTitle") or "")
    match = re.search(r"生誕祭\s*(20\d{2})", title)
    return bool(match and _day(event)[:4] and _day(event)[:4] != match.group(1))


def _collapse_candy_online_20261020(events: list[dict]) -> tuple[list[dict], int]:
    matches = [event for event in events if _is_candy_online_20261020(event)]
    if len(matches) < 2:
        return events, 0
    all_source_urls = list(dict.fromkeys(url for event in matches for url in _urls(event)))
    if CANDY_ONLINE_20261020_OFFICIAL not in all_source_urls:
        return events, 0
    if not CANDY_ONLINE_20261020_GOODS.intersection(all_source_urls):
        return events, 0

    official_rows = [
        event for event in matches
        if CANDY_ONLINE_20261020_OFFICIAL in _urls(event)
    ]
    base = deepcopy(official_rows[0])
    title = "CANDY TUNE オンライン特典会"
    base.update({
        "id": "known-candy-tune-online-20261020",
        "title": title,
        "eventTitle": title,
        "displayTitle": title,
        "eventDate": CANDY_ONLINE_20261020_DAY,
        "eventEndDate": CANDY_ONLINE_20261020_DAY,
        "eventDates": [CANDY_ONLINE_20261020_DAY],
        "eventCount": 1,
        "startTime": "17:00",
        "venue": "オンライン（SUKISUKI）",
        "url": CANDY_ONLINE_20261020_OFFICIAL,
        "urls": all_source_urls,
        "officialScheduleUrl": CANDY_ONLINE_20261020_OFFICIAL,
        "sourceType": "official-schedule",
        "sourceChannel": "known-official-correction",
        "primarySource": "official",
        "sourceCandidates": ["official", "sukisuki"],
        "sourceRowIds": [str(event.get("id") or "") for event in matches if event.get("id")],
    })

    offers = []
    seen = set()
    for event in matches:
        ticket_type = str(event.get("ticketType") or "").strip()
        goods_urls = [url for url in _urls(event) if url in CANDY_ONLINE_20261020_GOODS]
        if not goods_urls or not ticket_type or ticket_type == "現在受付なし":
            continue
        marker = (
            goods_urls[0],
            ticket_type,
            str(event.get("applyStart") or ""),
            str(event.get("applyEnd") or ""),
        )
        if marker in seen:
            continue
        seen.add(marker)
        offer = {
            "sourceRowId": event.get("id"),
            "provider": "sukisuki",
            "url": goods_urls[0],
            "urls": goods_urls,
            "ticketType": ticket_type,
            "sourceType": event.get("sourceType") or "sukisuki",
            "primarySource": event.get("primarySource") or "sukisuki",
        }
        for field in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "sourcePublishedAt"):
            if event.get(field) is not None:
                offer[field] = deepcopy(event[field])
        offers.append(offer)

    for field in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "ticketProvider"):
        base.pop(field, None)
    base["offers"] = offers
    base["ticketType"] = "複数受付" if len(offers) > 1 else (
        str(offers[0].get("ticketType") or "現在受付なし") if offers else "現在受付なし"
    )
    base["applicationDisplayMode"] = "offers" if offers else "schedule-only"
    base["applicationStatus"] = "offers" if offers else "none"

    first_index = min(index for index, event in enumerate(events) if _is_candy_online_20261020(event))
    output = [event for event in events if not _is_candy_online_20261020(event)]
    output.insert(first_index, base)
    return output, len(matches) - 1


def _collapse_fruits_synergy_20261101(events: list[dict]) -> tuple[list[dict], int]:
    """Keep the initial and additional SYNERGY sales on one online event.

    The official schedule detail fixes one November 1, 18:00 stream. SUKISUKI
    goods 4023 and 4943 are two reception rounds for that stream, not two
    performances. Preserve both windows as offers and require every exact
    identity/source fact so unrelated online benefits stay separate.
    """
    def matches(row: dict) -> bool:
        if row.get("group") != "FRUITS ZIPPER" or _day(row) != FRUITS_SYNERGY_DAY:
            return False
        urls = set(_urls(row))
        if FRUITS_SYNERGY_OFFICIAL in urls:
            # The official SCHEDULE row is intentionally sparse: it currently
            # carries neither the 18:00 start nor SUKISUKI's normalized venue.
            # Its exact stable detail URL is the verified performance identity.
            title = str(row.get("title") or row.get("eventTitle") or "")
            return "4th Anniversary写真集" in title and "オンライン特典会" in title
        return (
            row.get("startTime") == "18:00"
            and row.get("venue") == "オンライン（SUKISUKI）"
            and row.get("eventCategory") == "online-benefit"
            and "SYNERGY" in str(row.get("title") or row.get("eventTitle") or "")
            and bool(FRUITS_SYNERGY_GOODS.intersection(urls))
        )

    rows = [row for row in events if matches(row)]
    all_urls = list(dict.fromkeys(url for row in rows for url in _urls(row)))
    if (len(rows) < 2 or FRUITS_SYNERGY_OFFICIAL not in all_urls
            or not FRUITS_SYNERGY_GOODS.issubset(set(all_urls))):
        return events, 0

    base = deepcopy(next(row for row in rows if FRUITS_SYNERGY_OFFICIAL in _urls(row)))
    offers, seen = [], set()
    for row in rows:
        for receipt in row.get("offers") or [row]:
            goods_urls = [url for url in _urls(receipt) if url in FRUITS_SYNERGY_GOODS]
            if not goods_urls:
                continue
            offer = deepcopy(receipt) if row.get("offers") else {
                "sourceRowId": row.get("id"), "provider": "sukisuki",
                "url": goods_urls[0], "urls": goods_urls,
                "ticketType": row.get("ticketType"),
                "sourceType": row.get("sourceType") or "sukisuki",
                "primarySource": row.get("primarySource") or "sukisuki",
                **{key: deepcopy(row[key]) for key in
                   ("applyStart", "applyEnd", "resultDate", "paymentEnd") if key in row},
            }
            marker = tuple(str(offer.get(key) or "") for key in
                           ("url", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd"))
            if marker not in seen:
                seen.add(marker)
                offers.append(offer)

    title = "FRUITS ZIPPER 4th Anniversary 写真集 『SYNERGY』オンライン特典会"
    base.update({
        "id": "known-fruits-synergy-online-20261101",
        "title": title, "eventTitle": title, "displayTitle": title,
        "eventDate": FRUITS_SYNERGY_DAY, "eventEndDate": FRUITS_SYNERGY_DAY,
        "eventDates": [FRUITS_SYNERGY_DAY], "eventCount": 1,
        "startTime": "18:00", "venue": "オンライン（SUKISUKI）",
        "url": FRUITS_SYNERGY_OFFICIAL, "urls": all_urls,
        "officialScheduleUrl": FRUITS_SYNERGY_OFFICIAL,
        "sourceType": "official-schedule", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourceCandidates": ["official", "sukisuki"],
        "sourceRowIds": list(dict.fromkeys(str(value) for row in rows for value in
            (row.get("sourceRowIds") or [row.get("id")]) if value)),
        "offers": offers,
        "ticketType": "複数受付" if len(offers) > 1 else offers[0]["ticketType"],
        "applicationDisplayMode": "offers", "applicationStatus": "offers",
    })
    for key in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "ticketProvider"):
        base.pop(key, None)
    first = next(index for index, row in enumerate(events) if matches(row))
    out = [row for row in events if not matches(row)]
    out.insert(first, base)
    return out, len(rows) - 1


def _collapse_sweet_online_20261023(events: list[dict]) -> tuple[list[dict], int]:
    # SUKISUKI 4624/4625 bodies, rechecked 2026-10-20: same October 23
    # 15:00 stream, same seven members and ちょーだいHAPPY！ MV costume.
    # They are the initial and second reception, not two performances. Never
    # generalize this evidence to other goods, dates, groups or start times.
    goods = {"https://sukisuki-shop.com/goods/6500000004624",
             "https://sukisuki-shop.com/goods/6500000004625"}

    def matches(event: dict) -> bool:
        source_goods = {url for url in _urls(event) if "sukisuki-shop.com/goods/" in url}
        return (event.get("group") == "SWEET STEADY" and _day(event) == "2026-10-23"
                and event.get("startTime") == "15:00"
                and event.get("eventCategory") == "online-benefit"
                and bool(source_goods) and source_goods.issubset(goods))

    rows = [event for event in events if matches(event)]
    if len(rows) < 2 or not goods.issubset({url for event in rows for url in _urls(event)}):
        return events, 0
    base = deepcopy(rows[0])
    source_ids = list(dict.fromkeys(str(value) for row in rows for value in
        (row.get("sourceRowIds") or [row.get("id")]) if value))
    offers, seen = [], set()
    for row in rows:
        for receipt in row.get("offers") or [row]:
            receipt_goods = [url for url in _urls(receipt) if url in goods]
            if not receipt_goods:
                continue
            offer = deepcopy(receipt) if row.get("offers") else {
                "sourceRowId": row.get("id"), "provider": "sukisuki",
                "url": receipt_goods[0], "urls": receipt_goods,
                "ticketType": row.get("ticketType"), "sourceType": "sukisuki",
                "primarySource": "sukisuki",
                **{key: deepcopy(row[key]) for key in
                   ("applyStart", "applyEnd", "resultDate", "paymentEnd") if key in row},
            }
            marker = tuple(str(offer.get(key) or "") for key in
                           ("url", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd"))
            if marker not in seen:
                seen.add(marker)
                offers.append(offer)
    base.update({"id": "known-sweet-steady-online-20261023",
                 "eventEndDate": "2026-10-23", "eventDates": ["2026-10-23"], "eventCount": 1,
                 "urls": list(dict.fromkeys(url for row in rows for url in _urls(row))),
                 "sourceRowIds": source_ids, "offers": offers,
                 "sourceChannel": "known-official-correction", "ticketType": "複数受付",
                 "applicationDisplayMode": "offers", "applicationStatus": "offers"})
    for key in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "ticketProvider"):
        base.pop(key, None)
    first = next(index for index, row in enumerate(events) if matches(row))
    out = [row for row in events if not matches(row)]
    out.insert(first, base)
    return out, len(rows) - 1


def _collapse_sweet_ebichu_20261116(events: list[dict]) -> tuple[list[dict], int]:
    # NEWS 91244 confirms one external appearance, not another event for its
    # ended FC reception. Keep the external scope and preserve receipt history.
    article = "https://sweetsteady.asobisystem.com/news/detail/91244"

    def matches(row: dict) -> bool:
        return (row.get("group") == "SWEET STEADY" and _day(row) == "2026-11-16"
                and row.get("startTime") == "18:30" and article in _urls(row))

    rows = [row for row in events if matches(row)]
    if len(rows) < 2:
        return events, 0
    base = deepcopy(next((row for row in rows if row.get("ticketType") == "現在受付なし"), rows[0]))
    offers, seen = [], set()
    for row in rows:
        for receipt in row.get("offers") or [row]:
            if receipt.get("ticketType") in (None, "", "現在受付なし"):
                continue
            offer = deepcopy(receipt) if row.get("offers") else {
                "sourceRowId": row.get("id"), "provider": "official", "url": article, "urls": [article],
                "ticketType": row.get("ticketType"), "primarySource": "official",
                **{key: deepcopy(row[key]) for key in
                   ("applyStart", "applyEnd", "resultDate", "paymentEnd") if key in row},
            }
            marker = tuple(str(offer.get(key) or "") for key in
                           ("url", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd"))
            if marker not in seen:
                seen.add(marker)
                offers.append(offer)
    base.update({"id": "known-sweet-ebichu-20261116", "offers": offers,
                 "sourceRowIds": list(dict.fromkeys(str(value) for row in rows for value in
                     (row.get("sourceRowIds") or [row.get("id")]) if value)),
                 "urls": list(dict.fromkeys(url for row in rows for url in _urls(row))),
                 "sourceChannel": "known-official-correction", "ticketType": "複数受付",
                 "applicationStatus": "offers", "applicationDisplayMode": "offers"})
    for key in ("applyStart", "applyEnd", "resultDate", "paymentEnd", "ticketProvider"):
        base.pop(key, None)
    first = next(index for index, row in enumerate(events) if matches(row))
    out = [row for row in events if not matches(row)]
    out.insert(first, base)
    return out, len(rows) - 1


def _sale_url(event: dict) -> str:
    value = str(event.get("url") or "").strip().lower()
    return re.sub(r"[?#].*$", "", value).rstrip("/")


def _dedupe_ticket_rows(events: Iterable[dict]) -> tuple[list[dict], int, list[str]]:
    result: list[dict] = []
    positions: dict[tuple, int] = {}
    removed_ids: list[str] = []

    def key(event: dict) -> tuple | None:
        ticket_type = str(event.get("ticketType") or "")
        is_resale = "リセール" in ticket_type
        is_sweet_second = (
            event.get("group") == "SWEET STEADY"
            and str(event.get("applyEnd") or "") == "2026-09-28T23:59"
            and str(event.get("applyStart") or "") == "2026-09-19T20:00"
            and ticket_type == "FC先行"
            and ("FC2次" in str(event.get("title") or "") or SWEET_FC_SECOND_ARTICLE in _urls(event))
        )
        is_more_star_seventh_current = (
            event.get("group") == "MORE STAR"
            and "単独ライブ 7th STAR" in str(event.get("title") or event.get("eventTitle") or "")
            and _day(event) == MORE_STAR_7TH_DAY
            and event.get("ticketType") == "KAWAII LAB. FC先行"
            and event.get("applyStart") == "2026-10-17T18:00"
            and event.get("applyEnd") == "2026-10-25T23:59"
            and event.get("applicationWindowSource") == MORE_STAR_7TH_FC
        )
        if not (is_resale or is_sweet_second or is_more_star_seventh_current):
            return None
        family = (
            "resale" if is_resale
            else "sweet-fc2" if is_sweet_second
            else "more-star-7th-current"
        )
        return (
            family,
            str(event.get("group") or ""),
            _day(event),
            str(event.get("startTime") or ""),
            str(event.get("applyStart") or ""),
            str(event.get("applyEnd") or ""),
            _sale_url(event),
        )

    def score(event: dict) -> tuple:
        source = str(event.get("sourceType") or "")
        channel = str(event.get("sourceChannel") or "")
        return (
            int(source == "resale-official"),
            int(channel == "kawaii-lab-resale"),
            int(event.get("applicationWindowVerified") is True),
            len(_urls(event)),
            int(bool(event.get("sourcePublishedAt"))),
            len(str(event.get("title") or "")),
        )

    for event in events:
        k = key(event)
        if k is None:
            result.append(event)
            continue
        if k not in positions:
            positions[k] = len(result)
            result.append(event)
            continue
        old_index = positions[k]
        old = result[old_index]
        if score(event) > score(old):
            removed_ids.append(str(old.get("id") or ""))
            result[old_index] = event
        else:
            removed_ids.append(str(event.get("id") or ""))
    return result, len(removed_ids), removed_ids



def _upsert_cutie_asia_tour(events: list[dict]) -> tuple[list[dict], int]:
    """Keep every officially announced Asia-tour occurrence without inventing times."""
    original = [deepcopy(event) for event in events]
    title = "CUTIE STREET 1st ASIA TOUR 2027"
    anchor_exists = any(
        event.get("group") == "CUTIE STREET"
        and (
            CUTIE_ASIA_TOUR_NEWS in _urls(event)
            or "ASIA TOUR 2027" in str(event.get("eventTitle") or event.get("title") or "")
        )
        for event in original
    )
    if not anchor_exists:
        return original, 0
    by_day: dict[str, list[dict]] = {day: [] for day in CUTIE_ASIA_TOUR_PERFORMANCES}
    untouched: list[dict] = []

    for event in original:
        day = _day(event)
        event_title = str(event.get("eventTitle") or event.get("title") or "")
        is_match = (
            event.get("group") == "CUTIE STREET"
            and day in by_day
            and (
                CUTIE_ASIA_TOUR_NEWS in _urls(event)
                or "ASIA TOUR 2027" in event_title
            )
        )
        if is_match:
            by_day[day].append(event)
        else:
            untouched.append(event)

    rebuilt = untouched
    # The shared news page covers three cities, but each SCHEDULE URL
    # describes one date. Do not carry the bundled row's last stop forward.
    stops = {url for _, url in CUTIE_ASIA_TOUR_PERFORMANCES.values()}
    for day, (venue, detail) in CUTIE_ASIA_TOUR_PERFORMANCES.items():
        matches = by_day[day]
        event = deepcopy(matches[0]) if matches else {}
        other_urls = [u for u in _urls(event) if u not in stops]
        if "venues" in event:
            event["venues"] = [venue]
        event.update({
            "id": f"known-cutie-asia-tour-{day.replace('-', '')}",
            "group": "CUTIE STREET",
            "title": title,
            "eventTitle": title,
            "displayTitle": title,
            "eventDate": day,
            "eventEndDate": day,
            "eventDates": [day],
            "eventCount": 1,
            "venue": venue,
            "url": CUTIE_ASIA_TOUR_NEWS,
            "sourcePublishedAt": "2026-11-29",
            "eventScope": "kawaii-lab",
            "discoverySourceUrl": CUTIE_ASIA_TOUR_NEWS,
            "officialScheduleUrl": detail,
            "performanceFactSources": [CUTIE_ASIA_TOUR_NEWS, detail],
            "urls": list(dict.fromkeys([CUTIE_ASIA_TOUR_NEWS, detail, *other_urls])),
        })
        schedule_row = {"date": day, "venue": venue}
        if event.get("openTime"):
            schedule_row["openTime"] = event["openTime"]
        if event.get("startTime"):
            schedule_row["startTime"] = event["startTime"]
        event["schedule"] = [schedule_row]
        event.setdefault("sourceType", "official")
        event.setdefault("primarySource", "official")
        event.setdefault("sourceCandidates", ["official"])
        event.setdefault("sourceChannel", "known-official-correction")
        if not event.get("offers") and not event.get("applyStart"):
            event["ticketType"] = "受付情報未発表"
            event["applicationStatus"] = "none"
            event["applicationDisplayMode"] = "schedule-only"
        rebuilt.append(event)

    return (original, 0) if rebuilt == original else (rebuilt, len(CUTIE_ASIA_TOUR_PERFORMANCES))


def _collapse_cutie_generations_two_man(
    events: list[dict], *, upsert_missing: bool = False
) -> tuple[list[dict], int]:
    """Collapse matching rows and optionally upsert the verified performance."""
    title = "GENERATIONS TWO MAN LIVE 2027 “OFF WE GO!!” @ Zepp Haneda"

    def lawson_round(url: str) -> str | None:
        parts = urlsplit(url)
        if parts.hostname not in {"l-tike.com", "img.l-tike.com"} or parts.path.rstrip("/") != "/order":
            return None
        query = parse_qs(parts.query)
        if set(",".join(query.get("gPfKey", [])).split(",")) != set(CUTIE_GENERATIONS_LAWSON_KEYS.split(",")):
            return None
        round_no = (query.get("gScheduleNo") or [""])[0]
        if query.get("gLcode") == ["92313"] and round_no in {"1", "2"}:
            return round_no
        # LDH confirms 3/16 Saucy Dog, 3/17 CUTIE STREET, and the
        # 12/30 general presale covers both. The exact new Lawson package
        # is likewise a multi-date offer, not a separate 3/16 appearance.
        if query.get("gLcode") == ["70484"] and round_no == "1":
            return "general"
        return None

    def is_bundle_row(event: dict) -> bool:
        # The seller lists multiple guests. The parser took the first date
        # (Saucy Dog) even though the CUTIE STREET appearance is on March 17.
        # Treat these exact package links as offers, never as performances.
        return event.get("group") == "CUTIE STREET" and bool(lawson_round(str(event.get("url") or "")))

    def is_match(event: dict) -> bool:
        if event.get("group") != "CUTIE STREET" or _day(event) != CUTIE_GENERATIONS_DAY:
            return False
        urls = set(_urls(event))
        event_title = str(event.get("eventTitle") or event.get("title") or "")
        return (
            CUTIE_GENERATIONS_NEWS in urls
            or CUTIE_GENERATIONS_SCHEDULE in urls
            or "GENERATIONS TWO MAN LIVE 2027" in event_title
        )

    matches = [deepcopy(event) for event in events if is_match(event)]

    all_urls = [CUTIE_GENERATIONS_NEWS, CUTIE_GENERATIONS_SCHEDULE, CUTIE_GENERATIONS_PROMOTER]
    for event in matches:
        for value in _urls(event):
            if value not in all_urls:
                all_urls.append(value)

    canonical = {
        "id": "known-cutie-generations-two-man-20270317",
        "group": "CUTIE STREET",
        "participants": ["CUTIE STREET", "GENERATIONS"],
        "title": title,
        "eventTitle": title,
        "displayTitle": title,
        "eventDate": CUTIE_GENERATIONS_DAY,
        "eventEndDate": CUTIE_GENERATIONS_DAY,
        "eventDates": [CUTIE_GENERATIONS_DAY],
        "eventCount": 1,
        "venue": "東京都 Zepp Haneda",
        "openTime": "17:30",
        "startTime": "18:30",
        "schedule": [{
            "date": CUTIE_GENERATIONS_DAY,
            "venue": "東京都 Zepp Haneda",
            "openTime": "17:30",
            "startTime": "18:30",
        }],
        "url": CUTIE_GENERATIONS_NEWS,
        "urls": all_urls,
        "offers": [{
            "sourceRowId": "known-cutie-generations-two-man-fc-20270317",
            "sourceGroup": "CUTIE STREET",
            "provider": "ticketbook",
            "ticketProvider": "ticketbook",
            "ticketType": "FC先行",
            "url": CUTIE_GENERATIONS_NEWS,
            "urls": [CUTIE_GENERATIONS_NEWS, CUTIE_GENERATIONS_SCHEDULE],
            "applyStart": "2026-11-30T15:00",
            "applyEnd": "2026-12-06T23:00",
            "applicationWindowVerified": True,
            "applicationWindowSource": CUTIE_GENERATIONS_NEWS,
            "deadlineVerified": True,
            "deadlineSource": CUTIE_GENERATIONS_NEWS,
            "applicationStatus": "open",
            "sourceType": "official",
            "primarySource": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-11-30",
        }],
        "ticketType": "現在受付なし",
        "applicationStatus": "none",
        "applicationDisplayMode": "offers",
        "sourceType": "official",
        "primarySource": "official",
        "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-11-30",
        "eventScope": "external",
        "performanceFactSources": [CUTIE_GENERATIONS_SCHEDULE, CUTIE_GENERATIONS_NEWS],
        "officialScheduleUrl": CUTIE_GENERATIONS_SCHEDULE,
        "discoverySourceUrl": CUTIE_GENERATIONS_NEWS,
    }

    rounds = []
    for number, label in (("1", "ローチケ LEncore先行"), ("2", "ローチケ プレリク先行")):
        url = "https://l-tike.com/order/?" + urlencode({
            "gLcode": "92313", "gPfKey": CUTIE_GENERATIONS_LAWSON_KEYS, "gEntryMthd": "03",
            "gScheduleNo": number, "gCarrierCd": "08",
            "gPfName": "ＧＥＮＥＲＡＴＩＯＮＳ　ｆｒｏｍ　ＥＸＩＬＥ　ＴＲＩＢＥ", "gBaseVenueCd": "33026",
        })
        rounds.append((f"lawson-{number}", "lawson", label, url, [url, CUTIE_GENERATIONS_PROMOTER]))
    rounds.append(("ticketbook", "ticketbook", "ticketbook先行（抽選）", CUTIE_GENERATIONS_TICKETBOOK,
                   [CUTIE_GENERATIONS_TICKETBOOK, CUTIE_GENERATIONS_TICKETBOOK_DAY, CUTIE_GENERATIONS_PROMOTER]))
    for key, provider, label, url, links in rounds:
        canonical["offers"].append({
            "sourceRowId": "known-cutie-generations-20270317-" + key,
            "sourceGroup": "CUTIE STREET", "provider": provider, "ticketProvider": provider,
            "ticketType": label, "url": url, "urls": links,
            "applyStart": "2026-12-16T15:00", "applyEnd": "2026-12-20T23:00",
            "applicationWindowVerified": True, "applicationWindowSource": url,
            "deadlineVerified": True, "deadlineSource": url,
            "resultDate": "2026-12-25", "resultDateSource": url, "resultDeliveryNotice": "15:00頃",
            "applicationStatus": "open", "sourceType": provider, "primarySource": provider,
            "sourceChannel": "known-official-correction",
        })

    # The tour page still displays 申込 through 2/8. The March 17
    # application itself (30416, not the earlier 30366 draw) says
    # 受付予定枚数終了. Keep the history without reopening either lottery.
    canonical["offers"].append({
        "sourceRowId": "known-cutie-generations-20270317-ticketbook-2",
        "sourceGroup": "CUTIE STREET", "provider": "ticketbook", "ticketProvider": "ticketbook",
        "ticketType": "ticketbook2次先行（先着）", "url": CUTIE_GENERATIONS_TICKETBOOK,
        "urls": [CUTIE_GENERATIONS_TICKETBOOK,
                 "https://e-ticketbook.com/event/detail/30416/2611016-002/?tcktvwid=44q7frk28G7&lang=ja"],
        "applyStart": "2026-12-30T15:00", "applyEnd": "2027-02-08T23:00",
        "applicationWindowVerified": True, "applicationWindowSource": CUTIE_GENERATIONS_TICKETBOOK,
        "deadlineVerified": True, "deadlineSource": CUTIE_GENERATIONS_TICKETBOOK,
        "applicationStatus": "sold_out", "sourceType": "ticketbook", "primarySource": "ticketbook",
        "sourceChannel": "known-official-correction",
    })

    # Preserve the new general presale from the verified collector row or
    # its already-normalized offer on a subsequent generation. Do not
    # manufacture the seller's closing time when no observation exists.
    general_candidates = [
        row for row in events
        if is_bundle_row(row) and lawson_round(str(row.get("url") or "")) == "general"
    ]
    general_candidates.extend(
        offer for event in matches for offer in event.get("offers", [])
        if lawson_round(str(offer.get("url") or "")) == "general"
    )
    verified_general = [
        offer for offer in general_candidates
        if offer.get("applicationWindowVerified") and offer.get("deadlineVerified")
        and str(offer.get("applyStart") or "").startswith("2026-12-30T")
        and offer.get("applyEnd") and offer["applyEnd"] > offer["applyStart"]
    ]
    if verified_general:
        # Explicit seller closure outranks an older open snapshot.
        chosen = max(verified_general, key=lambda offer: (
            offer.get("applicationStatus") in {"ended", "closed", "sold_out"},
            str(offer.get("sourceObservedAt") or ""),
        ))
        url = str(chosen["url"])
        normalized = {
            key: deepcopy(chosen[key]) for key in (
                "applyStart", "applyEnd", "applicationWindowVerified",
                "deadlineVerified", "resultDate", "paymentEnd",
                "applicationStatus", "sourceObservedAt", "sourceStale",
                "resultDateSource", "resultDeliveryNotice", "paymentEndSource",
            ) if key in chosen
        }
        normalized.update({
            "sourceRowId": "known-cutie-generations-20270317-lawson-general",
            "sourceGroup": "CUTIE STREET", "provider": "lawson",
            "ticketProvider": "lawson", "ticketType": "ローチケ プレリク先行（一般先行）",
            "url": url, "urls": [url, CUTIE_GENERATIONS_PROMOTER],
            "applicationWindowSource": url, "deadlineSource": url,
            "sourceType": "lawson", "primarySource": "lawson",
            "sourceChannel": "known-official-correction",
        })
        # L-code 70484, schedule 1: the lottery announcement is not
        # a payment deadline. Keep any newer explicit seller result.
        if (normalized["applyStart"] == "2026-12-30T15:00"
                and normalized["applyEnd"] == "2027-01-17T23:59"
                and not normalized.get("resultDate")):
            normalized.update(resultDate="2027-01-20T15:00",
                              resultDateSource="https://l-tike.com/order/?gLcode=70484",
                              resultDeliveryNotice="15:00頃")
        canonical["offers"].append(normalized)
        canonical["ticketType"] = "複数受付"
        canonical["applicationStatus"] = "offers"

    if not matches:
        if upsert_missing:
            return [*[event for event in events if not is_bundle_row(event)], canonical], 1
        return events, 0

    result: list[dict] = []
    inserted = False
    for event in events:
        if is_bundle_row(event):
            continue
        if is_match(event):
            if not inserted:
                result.append(canonical)
                inserted = True
            continue
        result.append(event)
    if result == events:
        return events, 0
    return result, max(1, len(matches) - 1)


def _upsert_candy_tokyo_goods_reservations(events: list[dict]) -> tuple[list[dict], int]:
    """Keep the two official Tokyo merchandise queue receptions separate.

    NEWS 98099 publishes different application and use times for each show.
    The closing condition is capacity, not a clock time, so applyEnd stays null.
    """
    has_anchor = any(
        event.get("group") == "CANDY TUNE"
        and (
            CANDY_TOKYO_GOODS_NEWS in _urls(event)
            or (
                "CANDY TUNE JAPAN TOUR 2026" in str(event.get("eventTitle") or event.get("title") or "")
                and "東京ガーデンシアター" in str(event.get("venue") or "")
                and bool({str(day)[:10] for day in (event.get("eventDates") or [_day(event)])}
                         & set(CANDY_TOKYO_GOODS_RESERVATIONS))
            )
        )
        for event in events
    )
    if not has_anchor:
        return events, 0

    ids = {f"known-candy-tokyo-goods-reservation-{day.replace('-', '')}"
           for day in CANDY_TOKYO_GOODS_RESERVATIONS}
    canonical_rows = []
    for day, details in CANDY_TOKYO_GOODS_RESERVATIONS.items():
        row_id = f"known-candy-tokyo-goods-reservation-{day.replace('-', '')}"
        label = f"会場物販整理券（{details['useStart']}〜{details['useEnd']}利用分）"
        canonical = {
            "id": row_id,
            "group": "CANDY TUNE",
            "title": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "eventTitle": "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
            "eventDate": day,
            "eventEndDate": day,
            "eventDates": [day],
            "eventCount": 1,
            "venue": "東京都 東京ガーデンシアター",
            "venues": ["東京都 東京ガーデンシアター"],
            "openTime": details["openTime"],
            "startTime": details["startTime"],
            "schedule": [{
                "date": day,
                "venue": "東京都 東京ガーデンシアター",
                "openTime": details["openTime"],
                "startTime": details["startTime"],
            }],
            "ticketType": label,
            "ticketProvider": "KAWAII LAB. STORE",
            "applyStart": details["applyStart"],
            "applyEnd": None,
            "useStart": f"{day}T{details['useStart']}",
            "useEnd": f"{day}T{details['useEnd']}",
            "url": CANDY_TOKYO_GOODS_NEWS,
            "urls": [CANDY_TOKYO_GOODS_NEWS],
            "sourceType": "official-ticket",
            "sourceChannel": "known-official-correction",
            "primarySource": "official",
            "sourceCandidates": ["official"],
            "sourcePublishedAt": "2026-11-30",
            "applicationStatus": "observed",
            "applicationDisplayMode": "offers",
            "applicationStartVerified": True,
            "applicationWindowVerified": True,
            "applicationWindowSource": CANDY_TOKYO_GOODS_NEWS,
            "windowCompleteness": "start-only-capacity-limited",
            "eventScope": "kawaii-lab",
        }
        canonical_rows.append(canonical)
    existing_by_id = {event.get("id"): event for event in events if event.get("id") in ids}
    if len(existing_by_id) == len(canonical_rows) and all(
        existing_by_id.get(row["id"]) == row for row in canonical_rows
    ):
        return events, 0
    out = [deepcopy(event) for event in events if event.get("id") not in ids]
    out.extend(canonical_rows)
    return out, len(CANDY_TOKYO_GOODS_RESERVATIONS)


def _upsert_christmas_session_goods(events: list[dict]) -> tuple[list[dict], int]:
    """Use the central organizer's four distinct venue merchandise windows.

    Group reposts repeat the same app intake. Do not use the performance
    admission offer or the pickup hours as an application window. The
    organizer says app intake lasts until same-day numbered-ticket distribution
    closes and publishes its last time separately for each day (capacity may
    close an earlier slot).
    """
    official = "https://kawaiilab.asobisystem.com/news/detail/98855"
    title = "Christmas SESSION 2026 @有明アリーナ"
    venue = "東京都 有明アリーナ"
    data = (
        ("2026-12-12", "15:00", "17:00", "20:00", "12:00", "11:00", "13:30"),
        ("2026-12-13", "14:00", "16:00", "22:00", "20:00", "10:30", "13:00"),
    )
    rows = []
    for day, opened, starts, pickup_start, queue_start, use_start, use_end in data:
        if not any(
            row.get("group") == "KAWAII LAB.合同" and day in (_day(row), *(row.get("eventDates") or []))
            and "Christmas SESSION 2026" in str(row.get("eventTitle") or row.get("title") or "")
            and "有明アリーナ" in str(row.get("venue") or "")
            for row in events
        ):
            continue
        for phase, label, begin, end in (
            ("pickup", "会場物販・事前決済（会場受取）", f"2026-12-08T{pickup_start}", "2026-12-10T23:59"),
            ("queue", f"会場物販整理券（{use_start}〜{use_end}利用分）", f"2026-12-09T{queue_start}", f"{day}T{use_end}"),
        ):
            row = {
                "id": f"christmas-session-goods-{day}-{phase}", "group": "KAWAII LAB.合同",
                "title": title, "eventTitle": title, "eventDate": day, "eventScope": "kawaii-lab",
                "venue": venue, "openTime": opened, "startTime": starts,
                "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": starts}],
                "ticketType": label, "ticketProvider": "KAWAII LAB. STORE",
                "url": official, "urls": [official], "applyStart": begin, "applyEnd": end,
                "sourceType": "official-ticket", "primarySource": "official",
                "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-12-08",
                "applicationStatus": "observed", "applicationDisplayMode": "offers",
                "applicationStartVerified": True, "applicationWindowVerified": True,
                "applicationWindowSource": official,
            }
            row.update(deadlineVerified=True, deadlineSource=official)
            if phase == "queue":
                row.update(useStart=f"{day}T{use_start}", useEnd=f"{day}T{use_end}")
            rows.append(row)
    existing = {row.get("id"): row for row in events}
    updates = {row["id"]: row for row in rows if existing.get(row["id"]) != row}
    if not updates:
        return events, 0
    return [row for row in events if row.get("id") not in updates] + list(updates.values()), len(updates)


def _upsert_december9_pia_admissions(events: list[dict], *, as_of: str | None = None) -> tuple[list[dict], int]:
    """Independently verified public Pia rounds; never replace FC/merch offers."""
    general = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
    # The live sales page (not the prelaunch notice) gives one closing time
    # above the two performances. Individual dates can sell out earlier.
    general_end = "2026-12-12T23:59"
    # At 10:53 JST, both the exact Pia round and its event page marked
    # the shared lot sold out; each of the two date rows had no allotment.
    exact_sold_out_observed = "2026-12-12T10:53"
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    more_presale = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=47219"
    notices = [
        ("known-christmas-session-20261212-pia-general", "KAWAII LAB.合同", "Christmas SESSION 2026",
         "2026-12-12", "東京都 有明アリーナ", "15:00", "17:00", general, "一般発売（先着）",
         "2026-12-09T20:00", general_end, None, "https://x.com/MORE_STAR_/status/2130618474296922423"),
        ("known-christmas-session-20261213-pia-general", "KAWAII LAB.合同", "Christmas SESSION 2026",
         "2026-12-13", "東京都 有明アリーナ", "14:00", "16:00", general, "一般発売（先着）",
         "2026-12-09T20:00", general_end, None, "https://x.com/MORE_STAR_/status/2130618474296922423"),
        ("known-more-star-8th-20261222-pia-presale", "MORE STAR", "単独ライブ 8th STAR",
         "2026-12-22", "東京都 ヒューリックホール東京", "17:00", "18:00", more_presale, "プレイガイド最速先行",
         "2026-12-09T18:00", "2026-12-14T23:59", "2026-12-16T18:00",
         "https://x.com/MORE_STAR_/status/2130588272141476054"),
    ]
    observed_bundle = next((row for row in events if (
        checked_at[:16] >= exact_sold_out_observed
        and row.get("url") == general and row.get("group") == "KAWAII LAB.合同"
        and set(row.get("eventDates") or []) == CHRISTMAS_SESSION_DAYS
        and row.get("applyEnd") == general_end
    )), None)
    if observed_bundle:
        # Keep the actual shared sale as one acquisition lot. Its occurrence
        # schedule renders on both cards; its nested historical offers stay.
        # Drop only the two generated per-day copies of this same sale.
        retained = {"known-christmas-session-20261212-pia-general",
                    "known-christmas-session-20261213-pia-general"}
        repaired = {**observed_bundle, "applicationStatus": "sold_out"}
        prepared = [repaired if row is observed_bundle else row for row in events
                    if row.get("id") not in retained]
        notices = [n for n in notices if n[7] != general]
    else:
        prepared = events
    out, count = list(prepared), int(prepared != events)
    closed_status = {"sold-out", "sold_out", "ended", "closed"}
    for ident, group, hint, day, venue, opened, start, url, label, begin, end, result, announcement in notices:
        def same_round(value):
            value = str(value or "").replace("&amp;", "&")
            return (re.search(r"[?&]lotRlsCd=47219(?:[&#]|$)", value) is not None
                    if url == more_presale else
                    re.search(r"[?&]eventCd=2631397(?:[&#]|$)", value) is not None
                    and re.search(r"[?&]rlsCd=0*1(?:[&#]|$)", value) is not None)

        anchors = [
            row for row in events if row.get("group") == group
            and (day == _day(row) or day in (row.get("eventDates") or []))
            and hint in str(row.get("eventTitle") or row.get("title") or "")
        ]
        if not anchors:
            continue
        old = [row for row in anchors if row.get("id") == ident or (
            _day(row) == day and same_round(row.get("url"))
            and row.get("ticketType") not in (None, "現在受付なし")
            and not row.get("offers") and (row.get("eventEndDate") or day) <= day
            and len(row.get("eventDates") or []) <= 1
        )]
        observed = None
        for row in anchors:
            if _day(row) != day:
                continue
            for offer in [row, *(row.get("offers") or [])]:
                if (isinstance(offer, dict) and same_round(offer.get("url"))
                        and (row.get("eventEndDate") or day) <= day
                        and len(row.get("eventDates") or []) <= 1
                        and offer.get("applicationStatus") in closed_status):
                    observed = offer["applicationStatus"].replace("-", "_")
        if url == general and checked_at[:16] >= exact_sold_out_observed:
            observed = "sold_out"
        # Match the exact round, not all Pia or all general-sale offers. The
        # bundle shared by the two Christmas dates is materialized below once
        # per occurrence, as is any copy nested on a performance parent.
        stripped = []
        for row in out:
            dates = {_day(row), *(str(x)[:10] for x in (row.get("eventDates") or []))}
            covered = CHRISTMAS_SESSION_DAYS if url == general else {day}
            if (row.get("group") == group and dates <= covered
                    and hint in str(row.get("eventTitle") or row.get("title") or "")):
                original = row.get("offers") or []
                other = [o for o in original if not isinstance(o, dict) or not same_round(o.get("url"))]
                if other != original:
                    row = {**row, "offers": other}
                if (url == general and len(dates) > 1 and not other
                        and row.get("ticketType") not in (None, "現在受付なし")
                        and same_round(row.get("url"))):
                    continue
            stripped.append(row)
        did_strip = stripped != out
        out = stripped
        title = ("KAWAII LAB. Christmas SESSION 2026 @有明アリーナ" if url == general
                 else "MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜")
        canonical = {
            "id": ident, "group": group, "title": title, "eventTitle": title,
            "eventDate": day, "eventDates": [day], "eventCount": 1, "venue": venue,
            "openTime": opened, "startTime": start,
            "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
            "eventScope": "kawaii-lab", "sourceType": "pia", "primarySource": "pia",
            "sourceChannel": "known-official-correction", "ticketProvider": "pia",
            "ticketType": label, "url": url, "urls": [url, announcement],
            "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
            "applicationWindowVerified": True, "applicationWindowSource": url,
            **({"deadlineVerified": True, "deadlineSource": url} if end else {"windowCompleteness": "start-only"}),
            **({"resultDate": result, "resultDateSource": url} if result else {}),
            **({"applicationStatus": observed} if observed else {}),
        }
        if old == [canonical]:
            count += int(did_strip)
            continue
        out = [row for row in out if row not in old]
        out.append(canonical)
        count += 1
    return out, count


def _upsert_december4_verified_offers(events: list[dict]) -> tuple[list[dict], int]:
    """Exact public notices with separately verified occurrence and terms.

    The Pia general sale covers one-day and two-day tickets through one
    URL; only Saturday has the target acts. The venue CD lotteries are not
    admission tickets or merchandise queue reservations. Their published
    pre-show sales periods do not determine the overall closing time.
    """
    candy = "https://candytune.asobisystem.com/news/detail/98561"
    sweet_aichi = "https://sweetsteady.asobisystem.com/news/detail/98220"
    sweet_rules = "https://sweetsteady.asobisystem.com/news/detail/96141"
    sweet_aichi_no_day_tickets = "https://x.com/SWEET_STEADY/status/2129406542512562433"
    sweet_shiraishi = "https://sweetsteady.asobisystem.com/news/detail/98658"
    cd_lottery_sources = {candy, sweet_aichi, sweet_shiraishi}
    sakina = "https://kawaiilab.asobisystem.com/news/detail/98311"
    sakina_entry = "https://kawaiilab.asobisystem.com/feature/3ee4582a05e5c20368493c9ef04e35f5?_normalbrowse_=1"
    hiroshima = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2629025&rlsCd=003"
    candidates = (
        ("candy-tokyo-cd-lottery-20261208", "CANDY TUNE", "CANDY TUNE JAPAN TOUR 2026",
         "2026-12-08", "東京都 東京ガーデンシアター", "17:30", "19:00",
         candy, "CD購入特別抽選会（先行販売 13:30〜17:00予定）", "2026-12-08T13:30", None),
        ("candy-tokyo-cd-lottery-20261209", "CANDY TUNE", "CANDY TUNE JAPAN TOUR 2026",
         "2026-12-09", "東京都 東京ガーデンシアター", "17:00", "18:30",
         candy, "CD購入特別抽選会（先行販売 13:00〜16:30予定）", "2026-12-09T13:00", None),
        ("sweet-winter-aichi-cd-lottery-20261206", "SWEET STEADY",
         "SWEET STEADY JAPAN TOUR 2026", "2026-12-06",
         "愛知県 Niterra日本特殊陶業市民会館フォレストホール", "16:00", "17:00",
         sweet_aichi, "CD予約特別抽選会（先行販売 12:00〜15:30予定・S賞は前売券所持者のみ／公演は完売・当日券なし）",
         "2026-12-06T12:00", None),
        ("sweet-shiraishi-cd-lottery-20261208", "SWEET STEADY", "白石まゆみ BIRTHDAY LIVE 2026",
         "2026-12-08", "東京都 SGCホール有明", "17:30", "19:00",
         sweet_shiraishi, "CD購入特別抽選会（先行販売 14:30〜17:00予定・先行は公演券不要）",
         "2026-12-08T14:30", None),
        ("sweet-sakina-central-fc-20270228", "SWEET STEADY", "山内咲奈",
         "2027-02-28", "東京都 SGCホール有明", "17:30", "19:00",
         sakina, "KAWAII LAB. FC先行", "2026-12-04T12:00", "2026-12-09T23:59"),
        ("hiroshima-continew-20261205-pia-general", "FRUITS ZIPPER", "HIROSHIMA CONTI-NEW FES",
         "2026-12-05", "広島県 広島グリーンアリーナ", "09:30", "11:00",
         hiroshima, "一般発売（12/5 1日券・2日通し券）", "2026-10-22T12:00", "2026-12-04T23:59"),
    )
    out = list(events)
    count = 0
    for ident, group, title_hint, day, venue, opened, start, url, kind, begin, end in candidates:
        def matches_occurrence(row):
            return (
                row.get("group") == group
                and (_day(row) == day or day in (row.get("eventDates") or []))
                and (url != sweet_aichi or "フォレストホール" in str(row.get("venue") or ""))
                and title_hint.upper() in str(row.get("eventTitle") or row.get("title") or "").upper()
            )

        anchors = [row for row in events if matches_occurrence(row)]
        if not anchors:
            continue
        published_at = None if url == hiroshima else "2026-12-05" if url == sweet_shiraishi else "2026-12-04"
        source_type = "pia" if url == hiroshima else "official"
        title = (
            "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS" if url == candy else
            "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle" if url == sweet_aichi else
            "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026 〜 The Girl I Dreamed Of 〜" if url == sweet_shiraishi else
            "SWEET STEADY 山内咲奈 BIRTHDAY LIVE 2027" if url == sakina else
            "HIROSHIMA CONTI-NeW FeS 2026"
        )
        scope = "external" if url == hiroshima else "kawaii-lab"
        if url == hiroshima:
            # Respect a subsequent sold-out or suspended status from the exact
            # same sales page, should a normal collector provide one.
            observed = next((row.get("applicationStatus") for row in anchors
                             if url in _urls(row) and row.get("applicationStatus") in
                             {"sold-out", "sold_out", "ended", "closed"}), None)
        else:
            observed = None
        canonical = {
            "id": ident, "group": group, "title": title, "eventTitle": title,
            "eventDate": day, "eventDates": [day], "eventCount": 1,
            "venue": venue, "openTime": opened, "startTime": start,
            "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
            "eventScope": scope, "sourceType": "official-ticket" if url in cd_lottery_sources else source_type,
            "primarySource": source_type, "sourceChannel": "known-official-correction",
            "ticketType": kind, "url": url,
            "urls": [url, sakina_entry] if url == sakina else [url, sweet_rules, sweet_aichi_no_day_tickets] if url == sweet_aichi else [url],
            "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
            "applicationWindowVerified": True, "applicationWindowSource": url,
            **({"applicationStatus": observed} if observed else {}),
            **({"deadlineVerified": True, "deadlineSource": url} if end else {
                "applicationStatus": "observed", "applicationDisplayMode": "offers"}),
            **({"sourcePublishedAt": published_at} if published_at else {}),
        }
        # A parser can relabel this exact article as generic FC, or merge a
        # multi-date lottery into one row. Only replace that source's sale;
        # separate articles such as the group FC and merchandise keep their rows.
        old = [row for row in anchors if row.get("id") == ident or
               row.get("url") == url and (url not in cd_lottery_sources
                                           or str(row.get("ticketType") or "") != "現在受付なし")]
        if old == [canonical]:
            continue
        out = [row for row in out if row not in old]
        out.append(canonical)
        count += 1
    return out, count


def _add_hayase_birthday_cd_lottery(events: list[dict]) -> tuple[list[dict], int]:
    day, group = "2026-12-17", "FRUITS ZIPPER"
    title = "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026"
    venue = "SGCホール有明"
    schedule = "https://fruitszipper.asobisystem.com/live_information/detail/46190"
    article = "https://fruitszipper.asobisystem.com/news/detail/99689"
    ident = "fruits-hayase-20261217-venue-cd-lottery"
    matching = [r for r in events if r.get("group") == group and _day(r) == day]
    old = [r for r in matching if r.get("id") == ident or r.get("url") == article]
    if not any(r not in old and schedule in _urls(r) and "早瀬ノエル" in str(r.get("title"))
               and r.get("startTime") == "19:00" for r in matching):
        return events, 0
    notice = dict(
        id=ident, group=group, title=title, eventTitle=title, eventDate=day, venue=venue,
        openTime="17:30", startTime="19:00", officialScheduleUrl=schedule,
        url=article, urls=[article, schedule], eventScope="kawaii-lab", ticketProvider="official",
        ticketType="会場CD購入・特別抽選会", applicationDisplayMode="notice-only", applicationStatus="observed",
        ticketNotice=("先行販売13:30〜17:00予定（公演券不要）。対象CD税込1,200円ごとに抽選券1枚、"
                      "1会計30枚まで。景品はなくなり次第、販売は終演後に列が途切れ次第終了。"
                      "A賞の引換は終演後30分以内。"),
        sourceType="official-ticket", sourceChannel="known-official-correction",
        primarySource="official", sourcePublishedAt="2026-12-15",
    )
    if old == [notice]:
        return events, 0
    return [r for r in events if r not in old] + [notice], 1


def _add_sweet_tokyo_cd_lottery(events: list[dict]) -> tuple[list[dict], int]:
    """Attach the Tokyo CD lottery and keep it separate from merchandise."""
    day, group = "2026-12-18", "SWEET STEADY"
    schedule = "https://sweetsteady.asobisystem.com/live_information/detail/43909"
    article = "https://sweetsteady.asobisystem.com/news/detail/99145"
    rules = "https://sweetsteady.asobisystem.com/news/detail/96141"
    ident = "sweet-winter-tokyo-cd-lottery-20261218"
    same_day = [r for r in events if _day(r) == day and r.get("group") == group]
    old = [r for r in same_day if r.get("id") == ident or r.get("url") == article and "CD" in str(r.get("ticketType") or "")]
    if not any(r not in old and schedule in _urls(r) for r in same_day):
        return events, 0
    # A newer Tokyo-specific CD notice should supersede this tour-wide notice.
    if any(str(r.get("url") or "").startswith("https://sweetsteady.asobisystem.com/news/detail/")
           and r.get("url") not in {article, rules} and r.get("startTime") == "18:30"
           and "ARIAKE" in str(r.get("venue") or "").upper()
           and all(x in str(r.get("ticketType") or "") for x in ("CD", "抽選"))
           for r in same_day):
        return [r for r in events if r not in old], len(old)
    title = "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle"
    venue = "東京都 SGC HALL ARIAKE"
    row = {
        "id": ident, "group": group, "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:00", "startTime": "18:30",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:30"}],
        "url": article, "urls": [article, rules, schedule], "officialScheduleUrl": schedule,
        "ticketType": "会場CD予約特別抽選（お見送り会など）",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": "CD先行販売 13:30〜16:30。お見送り会は前売券をお持ちのS賞当選者のみ。引換は開演まで。",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": "2026-12-10", "eventScope": "kawaii-lab",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _add_more_star_anniversary_cd_lottery(events: list[dict]) -> tuple[list[dict], int]:
    """Attach the venue CD lottery, not admission or the separate benefit ticket."""
    day, group = "2026-12-14", "MORE STAR"
    schedule = "https://morestar.asobisystem.com/live_information/detail/47281"
    article = "https://morestar.asobisystem.com/news/detail/99477"
    correction = "https://x.com/MORE_STAR_/status/2132381573987352899"
    ident = "more-star-anniversary-20261214-venue-cd-lottery"
    title = "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」"
    venue = "東京都 Zepp Shinjuku (TOKYO)"
    same_day = [r for r in events if _day(r) == day and r.get("group") == group]
    old = [r for r in same_day if r.get("id") == ident or
           (r.get("url") == article and not r.get("offers"))]
    if not any(r not in old and schedule in _urls(r) and
               "MORE STAR 1ST ANNIVERSARY LIVE" in str(r.get("eventTitle") or r.get("title") or "").upper()
               for r in same_day):
        return events, 0
    row = {
        "id": ident, "group": group, "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:00", "startTime": "18:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:00"}],
        "url": article, "urls": [article, correction, schedule], "officialScheduleUrl": schedule,
        "ticketType": "会場CD予約・特別抽選会",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": ("12/14(月) 14:30販売開始予定（先行販売は公演券不要）。"
                         "対象はMORE STARの1stシングル『サマーゴー！！ / WITH KAWAII論』のみ。TEAM KAWAII LAB.『5EVER KAWAII♡』は対象外。"
                         "対象CD1枚につき抽選参加券1枚、1会計30枚まで。"
                         "終演後、販売列が途切れ次第終了。S賞・A賞の引換は終演後30分以内。"),
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": "2026-12-13", "eventScope": "kawaii-lab",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _reconcile_more_star_anniversary_counter_notice(events: list[dict], *, as_of: str | None = None) -> tuple[list[dict], int]:
    """Anchor the date-prefixed counter announcement to the existing show."""
    day, group = "2026-12-14", "MORE STAR"
    schedule = "https://morestar.asobisystem.com/live_information/detail/47281"
    article = "https://morestar.asobisystem.com/news/detail/99495"
    x_notice = "https://x.com/MORE_STAR_/status/2132324707328467160"
    completion = "https://x.com/MORE_STAR_/status/2132435382574969185"
    checked = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="seconds")
    # The artist published a post-show sold-out statement for admission as a
    # whole, not an inventory timestamp or the result of the door allocation.
    completed = checked[:19] >= "2026-12-14T20:19:49"
    ident = "more-star-anniversary-20261214-counter"
    title = "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」"
    venue = "東京都 Zepp Shinjuku (TOKYO)"
    same_day = [r for r in events if _day(r) == day and r.get("group") == group]
    old = [r for r in same_day if r.get("id") == ident or r.get("url") == article]
    if not any(r not in old and schedule in _urls(r)
               and "MORE and MORE" in str(r.get("eventTitle") or r.get("title") or "")
               for r in same_day):
        return events, 0
    if not completed and any(r.get("applicationStatus") in {"sold_out", "ended", "closed"} for r in old):
        return events, 0
    row = {
        "id": ident, "group": group, "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:00", "startTime": "18:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:00"}],
        "url": article, "urls": [article, x_notice, schedule], "officialScheduleUrl": schedule,
        "ticketType": "当日券（会場販売・4,500円／現金のみ）",
        "ticketProvider": "official", "applicationStatus": "observed", "applicationDisplayMode": "notice-only",
        "ticketNotice": ("17:30販売開始予定。正面入口付近、1人1枚。本人確認書類の原本が必要。"
                         "当日券では終演後の特典会に参加できません。状況により抽選販売に変更あり。"),
        "applyStart": day + "T17:30", "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": article, "windowCompleteness": "start-only",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "kawaii-lab",
    }
    if completed:
        row.update(
            applicationStatus="ended", applicationCloseSource=completion,
            ticketNotice=("会場入場券の販売は終了。公式が公演チケットの完売を発表しました。"
                          "当日券は17:30から会場で販売と案内されました。"),
        )
        row["urls"].append(completion)
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _reconcile_candy_tokyo_counter_notice(events: list[dict], *, day: str) -> tuple[list[dict], int]:
    """Attach only the date-matched, in-person announcement, never a web CTA."""
    facts = {
        # Day 1 starts 13:30 per the official article and corrected X notice.
        "2026-12-08": ("98831", "2130130495094784144", "40742", "17:30", "19:00", "13:30", ""),
        "2026-12-09": ("98960", "2130490322224619878", "40743", "17:00", "18:30", "13:00", "注釈付き指定席・"),
    }
    article_id, x_id, schedule_id, opened, show, sale, seat = facts[day]
    article = f"https://candytune.asobisystem.com/news/detail/{article_id}"
    x_notice = f"https://x.com/CANDY_TUNE_/status/{x_id}"
    schedule = f"https://candytune.asobisystem.com/live_information/detail/{schedule_id}"
    ident = "candy-tokyo-counter-notice-" + day.replace("-", "")
    venue = "東京都 東京ガーデンシアター"
    same_day = [r for r in events if r.get("group") == "CANDY TUNE" and _day(r) == day]
    if not any(schedule in _urls(r) or article == r.get("url") for r in same_day):
        return events, 0
    old = [r for r in same_day if r.get("id") == ident or article == r.get("url")
           or (article in _urls(r) and "当日券" in str(r.get("ticketType") or ""))]
    if any(r.get("applicationStatus") in {"sold_out", "ended", "closed"} for r in old):
        return events, 0
    row = {
        "id": ident, "group": "CANDY TUNE",
        "title": "「CANDY TUNE JAPAN TOUR 2026 - AUTUMN -」東京公演",
        "eventTitle": "「CANDY TUNE JAPAN TOUR 2026 - AUTUMN -」東京公演",
        "eventDate": day, "venue": venue, "openTime": opened, "startTime": show,
        "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": show}],
        "url": article, "urls": [article, x_notice, schedule], "officialScheduleUrl": schedule,
        "ticketType": f"当日券（{seat}会場先着・7,500円／現金のみ）",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": f"{sale}販売開始。正面入口付近の当日券窓口。1人1枚、本人確認書類の原本が必要。",
        "applyStart": day + "T" + sale, "applicationWindowVerified": True,
        "applicationStartVerified": True, "applicationWindowSource": article,
        "windowCompleteness": "start-only",
        "ticketNoticeSecondaryUrl": x_notice,
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "kawaii-lab",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _reconcile_shiraishi_birthday_counter_sale(events: list[dict]) -> tuple[list[dict], int]:
    """The 17:30 opening is for lining up, not a confirmed counter-sale start."""
    day = "2026-12-08"
    url = "https://x.com/SWEET_STEADY/status/2130130497569501639"
    schedule = "https://sweetsteady.asobisystem.com/live_information/detail/46635"
    venue = "東京都 SGC HALL ARIAKE"
    title = "SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026 〜 The Girl I Dreamed Of 〜"
    ident = "sweet-shiraishi-counter-20261208"
    same_day = [r for r in events if r.get("group") == "SWEET STEADY" and _day(r) == day]
    if not any(schedule in _urls(r) or (
        "白石まゆみ BIRTHDAY LIVE 2026" in str(r.get("eventTitle") or r.get("title") or "")
        and r.get("startTime") == "19:00"
    ) for r in same_day):
        return events, 0
    old = [r for r in same_day if r.get("id") == ident or r.get("url") == url]
    if any(r.get("applicationStatus") in {"sold_out", "ended", "closed"} for r in old):
        return events, 0
    row = {
        "id": ident, "group": "SWEET STEADY", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:30", "startTime": "19:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:30", "startTime": "19:00"}],
        "url": url, "urls": [url], "officialScheduleUrl": schedule,
        "ticketType": "当日券（一般指定席・会場先着・7,000円／現金のみ）",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": "17:30整列開始。正面入口付近の当日券窓口。1人1枚、本人確認書類の原本が必要。",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "kawaii-lab",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _add_candy_tokyo_exchange_sales(events: list[dict]) -> tuple[list[dict], int]:
    """Attach exact Pia same-day exchange rounds without replacing resale."""
    tour = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
    bundle = "https://t.pia.jp/pia/event/event.do?eventCd=2628180"
    pia = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd="
    title = "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS"
    venue = "東京都 東京ガーデンシアター"
    out = list(events)
    changes = 0
    for day, release, schedule_id, doors, show in (
        ("2026-12-08", "010", "40742", "17:30", "19:00"),
        ("2026-12-09", "011", "40743", "17:00", "18:30"),
    ):
        anchor = "https://candytune.asobisystem.com/live_information/detail/" + schedule_id
        direct = pia + release
        same_day = [r for r in out if r.get("group") == "CANDY TUNE" and _day(r) == day]
        if not any(anchor in _urls(r) or (
            tour in _urls(r) and "東京ガーデンシアター" in str(r.get("venue") or "")
            and "CANDY TUNE JAPAN TOUR 2026" in str(r.get("eventTitle") or r.get("title") or "")
        ) for r in same_day):
            continue
        ident = "candy-tokyo-pia-exchange-" + day.replace("-", "")
        old = [r for r in same_day if r.get("id") == ident or
               str(r.get("url") or "").split("&lotRlsCd=")[0] == direct]
        state = next((r.get("applicationStatus") or "sold_out" for r in old
                      if r.get("soldOutObserved") or r.get("applicationStatus")
                      in {"sold_out", "sold-out", "ended", "closed"}), None)
        deadline = ("2026-12-07" if release == "010" else "2026-12-08") + "T23:59"
        row = {
            "id": ident, "group": "CANDY TUNE", "title": title, "eventTitle": title,
            "eventDate": day, "venue": venue, "openTime": doors, "startTime": show,
            "schedule": [{"date": day, "venue": venue, "openTime": doors, "startTime": show}],
            "eventScope": "kawaii-lab", "officialScheduleUrl": anchor,
            "ticketType": "当日引換券（先着）", "ticketProvider": "pia",
            "url": direct, "urls": [direct, anchor, bundle],
            "sourceType": "pia", "primarySource": "pia", "sourceChannel": "known-official-correction",
            "applyStart": "2026-12-07T00:00", "applyEnd": deadline,
            "applicationWindowVerified": True, "applicationWindowSource": direct,
            "deadlineVerified": True, "deadlineSource": direct,
            **({"applicationStatus": state} if state else {}),
        }
        if old != [row]:
            out = [r for r in out if r not in old] + [row]
            changes += 1
    return out, changes


def _reconcile_candy_tokyo_ended_general_sales(events: list[dict]) -> tuple[list[dict], int]:
    """Replace promoter start-only summaries with the exact ended Pia offers."""
    pia = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd="
    official = "https://x.com/CANDY_TUNE_/status/2128383735334683084"
    tour = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
    promoter = "https://red-hot.ne.jp/play/detail.php?pid=py283"
    start_sale, end_sale = "2026-10-24T10:00", "2026-12-03T23:59"
    venue = "東京都 東京ガーデンシアター"
    facts = (
        ("2026-12-08", "17:30", "19:00", "006", promoter + "29"),
        ("2026-12-09", "17:00", "18:30", "007", promoter + "30"),
    )
    title = "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS"

    def days(row):
        return {str(d)[:10] for d in row.get("eventDates") or [_day(row)]}

    def is_tour(row):
        return (row.get("group") == "CANDY TUNE"
                and "CANDY TUNE JAPAN TOUR 2026" in str(row.get("eventTitle") or row.get("title") or "")
                and "東京ガーデンシアター" in str(row.get("venue") or ""))

    stale = [row for row in events if is_tour(row) and row.get("ticketType") == "一般発売"
             and row.get("applyStart") == start_sale and row.get("sourceChannel") == "promoter-general-sale"
             and not row.get("applyEnd") and row.get("ticketProvider") in {"promoter", "pia", None}
             and days(row) <= {f[0] for f in facts}
             and any(f[4] in _urls(row) for f in facts)]
    out = [row for row in events if row not in stale]
    changes = len(stale)
    for day, opened, start, release, promoter_url in facts:
        direct = pia + release
        ident = "candy-tokyo-pia-general-" + day.replace("-", "")
        old = [row for row in out if row.get("id") == ident or (
            is_tour(row) and days(row) == {day} and row.get("ticketType") == "一般発売"
            and str(row.get("url") or "").split("&lotRlsCd=")[0] == direct
        )]
        if not old and not any(day in days(row) for row in stale):
            continue
        urls = list(dict.fromkeys([direct, official, promoter_url, tour,
                                   *(u for row in old for u in _urls(row)
                                     if u.split("&lotRlsCd=")[0] != direct)]))
        canonical = {
            "id": ident, "group": "CANDY TUNE", "title": title, "eventTitle": title,
            "eventDate": day, "eventDates": [day], "eventCount": 1, "venue": venue,
            "openTime": opened, "startTime": start,
            "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
            "eventScope": "kawaii-lab", "sourceType": "pia", "primarySource": "pia",
            "sourceChannel": "known-official-correction", "applicationStatus": "ended",
            "ticketType": "一般発売", "ticketProvider": "pia", "url": direct, "urls": urls,
            "applyStart": start_sale, "applyEnd": end_sale,
            "applicationWindowVerified": True, "deadlineVerified": True,
            "applicationWindowSource": direct, "deadlineSource": official,
        }
        if old != [canonical]:
            out = [row for row in out if row not in old]
            out.append(canonical)
            changes += 1
    return out, changes


def _reconcile_candy_fukuyama_birthday_offers(events: list[dict]) -> tuple[list[dict], int]:
    """Keep the verified rounds distinct even if Pia discovery is delayed."""
    group = "CANDY TUNE"
    title = "CANDY TUNE 福山梨乃 生誕祭 2026"
    day = "2026-12-16"
    venue = "東京都 SGCホール有明"
    organizer = "https://red-hot.ne.jp/play/detail.php?pid=py28763"
    pia_event = "https://t.pia.jp/pia/event/event.do?eventCd=2637488"
    direct = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2637488&rlsCd=001"
    current = direct.rsplit("=", 1)[0] + "=002"
    official_notice = "https://x.com/CANDY_TUNE_/status/2132347350823899275"
    central = "https://kawaiilab.asobisystem.com/news/detail/92964"
    official = "https://candytune.asobisystem.com"
    schedule = official + "/live_information/detail/45890"
    facts = (
        ("group-fc", "FC先行", official + "/news/detail/92279", "2026-10-10T18:00", "2026-10-14T23:59", None),
        ("central-fc", "KAWAII LAB. FC先行", central, "2026-10-17T18:00", "2026-10-22T23:59", None),
        ("pia-presale", "プレリザーブ", "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=30732",
         "2026-10-28T12:00", "2026-11-03T23:59", "2026-11-07T20:00"),
        ("upgrade", "アップグレード抽選", official + "/news/detail/95730",
         "2026-11-10T18:00", "2026-11-16T23:59", None),
        ("pia-general", "一般発売", direct, "2026-11-15T10:00", "2026-12-10T23:59", None),
        ("pia-general-002", "一般発売（12/15締切分）", current, "2026-11-15T10:00", "2026-12-15T23:59", None),
    )
    matching = [row for row in events if row.get("group") == group and _day(row) == day
                and "福山梨乃" in str(row.get("eventTitle") or row.get("title") or "")]
    if not any({organizer, schedule, direct, current}.intersection(_urls(row)) for row in matching):
        return events, 0
    out = list(events)
    changes = 0
    for suffix, label, url, begin, end, result in facts:
        ident = "candy-fukuyama-20261216-" + suffix
        is_pia = suffix.startswith("pia-")
        old = [row for row in matching if row.get("id") == ident or (
            suffix == "pia-general-002" and str(row.get("url") or "").removesuffix("&lotRlsCd=") == url
        ) or (
            row.get("applyStart") == begin
            and (row.get("url") == url or (suffix == "pia-general" and row.get("url") == organizer
                 and row.get("ticketType") == "一般発売" and row.get("ticketProvider") == "pia"))
        )]
        status = next((row.get("applicationStatus") or "sold_out" for row in old if row.get("soldOutObserved")
                       or row.get("applicationStatus") in {"closed", "sold_out", "sold-out"}), None)
        # Do not propagate alternate FC or upgrade article links mixed into
        # the old aggregate across rounds. Keep each offer's own evidence.
        urls = [url, organizer, pia_event, schedule] if suffix == "pia-general" else [url, schedule]
        if suffix == "pia-general-002":
            urls = [url, official_notice, organizer, pia_event, schedule]
        row = {
            "id": ident, "group": group, "title": title, "eventTitle": title,
            "eventDate": day, "eventDates": [day], "eventCount": 1, "venue": venue,
            "openTime": "17:30", "startTime": "19:00",
            "schedule": [{"date": day, "venue": venue, "openTime": "17:30", "startTime": "19:00"}],
            "eventScope": "kawaii-lab", "sourceType": "pia" if is_pia else "official",
            "primarySource": "pia" if is_pia else "official", "sourceChannel": "known-official-correction",
            "ticketType": label, **({"ticketProvider": "pia"} if is_pia else {}),
            "url": url, "urls": urls, "applyStart": begin, "applyEnd": end,
            "applicationWindowVerified": True, "deadlineVerified": True,
            "applicationWindowSource": url, "deadlineSource": url,
            **({"applicationStatus": status, "soldOutObserved": True} if status else {}),
            **({"resultDate": result, "resultDateSource": url, "resultDeliveryNotice": "20:00頃から順次"}
               if result else {}),
        }
        if old == [row]:
            continue
        if old:
            first = next(i for i, record in enumerate(out) if record in old)
            out = [row if i == first else record for i, record in enumerate(out) if i == first or record not in old]
        else:
            out.append(row)
        changes += 1
    return out, changes


def _fill_more_star_showroom_time(events: list[dict]) -> int:
    """The official schedule has no time field; 21:00 is in its body.

    Enrich the existing online performance only. The SHOWROOM contest and
    its artist participation prize are not an audience ticket or a venue.
    """
    anchor = "https://morestar.asobisystem.com/live_information/detail/48349"
    source = "https://www.showroom-live.com/event/kawaiilab_karaoke"
    room = "https://www.showroom-live.com/r/kawaiilab_karaoke"
    changed = 0
    for row in events:
        if (row.get("group") != "MORE STAR" or _day(row) != "2026-12-10"
                or row.get("eventScope") != "external"
                or (anchor not in _urls(row) and row.get("officialScheduleUrl") != anchor)
                or row.get("offers") or row.get("applyStart")):
            continue
        # A later schedule refresh may retain the time but reapply the
        # official schedule's generic prefecture to the online-only venue.
        updates = {}
        if not row.get("startTime"):
            updates["startTime"] = "21:00"
        if not row.get("venue") or row["venue"] in {"東京都 SHOWROOM配信", "SHOWROOM配信"}:
            updates["venue"] = "SHOWROOM（オンライン配信）"
        if row.get("url") != room or source not in _urls(row) or anchor in _urls(row):
            updates.update(url=room, officialScheduleUrl=anchor, urls=list(dict.fromkeys([room, source, *[u for u in _urls(row) if u != anchor]])))
        if updates:
            row.update(updates)
            changed += 1
    return changed


def _more_star_anniversary_general_sale(events: list[dict]) -> tuple[list[dict], int]:
    """Preserve the verified general round until the exact seller is collected."""
    day = "2026-12-14"
    anchor = "https://morestar.asobisystem.com/live_information/detail/47281"
    seller = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643345&rlsCd=001"
    notice = "https://x.com/MORE_STAR_/status/2129863507009032575"
    ident = "more-star-anniversary-pia-general"
    title = "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」"
    venue = "Zepp Shinjuku(TOKYO)"
    begin = "2026-12-07T18:00"
    related = [row for row in events if row.get("group") == "MORE STAR" and _day(row) == day]
    if not any(anchor in _urls(row) for row in related):
        return events, 0
    # Pia's exact row can arrive with a verified end but no parsed start
    # or ticketProvider. Fill those from the same seller instead of adding
    # a second general-sale offer.
    exact_rows = [
        row for row in related if row.get("id") != ident
        and (row.get("ticketProvider") == "pia" or row.get("sourceType") == "pia")
        and str(row.get("ticketType") or "").startswith(("一般発売", "一般販売"))
        and row.get("url") == seller
    ]
    if exact_rows:
        out = []
        for row in events:
            if row.get("id") == ident:
                continue
            if row in exact_rows:
                row = {
                    **row,
                    "ticketProvider": "pia",
                    "applyStart": row.get("applyStart") or begin,
                    "applyEnd": row.get("applyEnd") or "2026-12-13T23:59",
                    "applicationStartVerified": True,
                    "applicationWindowVerified": True,
                    "applicationWindowSource": seller,
                    "deadlineVerified": True,
                    "deadlineSource": seller,
                }
            out.append(row)
        return out, int(out != events)
    fallback = {
        "id": ident, "group": "MORE STAR", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:00", "startTime": "18:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:00"}],
        "eventScope": "kawaii-lab", "officialScheduleUrl": anchor,
        "ticketType": "一般発売", "ticketProvider": "pia", "url": seller,
        "urls": [seller, anchor, notice], "sourceType": "pia", "primarySource": "official",
        "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-12-07",
        "applyStart": begin, "applyEnd": "2026-12-13T23:59", "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": seller,
        "deadlineVerified": True, "deadlineSource": seller,
    }
    old = [row for row in related if row.get("id") == ident]
    if old == [fallback]:
        return events, 0
    return [row for row in events if row not in old] + [fallback], 1


def _reconcile_december_solo_lotteries(events: list[dict]) -> tuple[list[dict], int]:
    """Keep verified public Pia offers separate from FC/upgrade offers."""
    pia = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd="
    fruit = "https://fruitszipper.asobisystem.com"
    more = "https://morestar.asobisystem.com"
    central = "https://kawaiilab.asobisystem.com/news/detail/"
    shows = (
        ("noel", "FRUITS ZIPPER", "2026-12-17", "FRUITS ZIPPER 早瀬ノエル 生誕祭 2026",
         "SGCホール有明", "17:30", "19:00", fruit + "/live_information/detail/46190", (
            ("annual", "FC年会費コース先行", fruit + "/news/detail/92290", "10-09T12:00", "10-15T23:59", None),
            ("group", "FRUITS ZIPPER FC先行", fruit + "/news/detail/93430", "10-26T12:00", "11-03T23:59", None),
            ("central", "KAWAII LAB. FC先行", central + "95172", "11-11T12:00", "11-15T23:59", None),
            ("upgrade", "アップグレード抽選", fruit + "/news/detail/96781", "11-20T18:00", "11-23T23:59", None),
            ("pia", "プレリザーブ", pia + "39527", "11-21T12:00", "11-29T23:59", "12-04T20:00"),
         )),
        ("more-star-anniversary", "MORE STAR", "2026-12-14", "MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」",
         "Zepp Shinjuku(TOKYO)", "17:00", "18:00", more + "/live_information/detail/47281", (
            ("group", "MORE STAR FC先行", more + "/news/detail/95458", "11-08T18:00", "11-15T23:59", None),
            ("central", "KAWAII LAB. FC先行", central + "96770", "11-20T18:00", "11-25T23:59", None),
            ("pia", "プレイガイド最速先行", pia + "46878", "11-28T18:00", "12-01T23:59", "12-03T18:00"),
         )),
        ("okuda-birthday", "SWEET STEADY", "2027-01-07", "SWEET STEADY 奥田彩友 BIRTHDAY LIVE 2027",
         "SGCホール有明", "17:30", "19:00",
         "https://sweetsteady.asobisystem.com/live_information/detail/47116", (
            ("pia", "プレリザーブ", pia + "42817", "11-22T12:00", "11-30T23:59", "12-04T20:00"),
            ("pia2", "プレリザーブ2次", pia + "46031", "12-05T12:00", "12-09T23:59", "12-12T20:00"),
            ("pia-general", "一般発売", "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643526&rlsCd=001",
             "12-19T10:00", "12-24T23:59", None),
         )),
        ("otoi-birthday", "SWEET STEADY", "2027-01-18", "SWEET STEADY 音井結衣 BIRTHDAY LIVE 2027",
         "SGCホール有明", "17:30", "19:00",
         "https://sweetsteady.asobisystem.com/live_information/detail/47117", (
            ("pia", "プレリザーブ", pia + "42825", "11-24T12:00", "12-01T23:59", "12-05T20:00"),
            ("pia2", "プレリザーブ2次", pia + "46076", "12-06T12:00", "12-14T23:59", "12-18T20:00"),
         )),
    )
    changes = 0
    for slug, group, day, title, venue, opened, start, anchor, facts in shows:
        canonical_solo = slug in {"okuda-birthday", "otoi-birthday"}
        okuda_general_urls = {
            "https://t.pia.jp/pia/ticketInformation.do?eventCd=2643526&rlsCd=001",
            "https://t.pia.jp/pia/event/event.do?eventCd=2643526&rlsCd=001",
        } if slug == "okuda-birthday" else set()
        dates = {"date": day, "venue": venue, "openTime": opened, "startTime": start}
        evidence = {anchor, *(fact[2] for fact in facts)}
        by_window = {"2026-" + fact[3]: fact for fact in facts}
        matching = [row for row in events if row.get("group") == group and _day(row) == day
                    and (evidence | okuda_general_urls).intersection(_urls(row))]
        if not any(anchor in _urls(row) for row in matching):
            continue
        old_offers = [row for row in matching if row.get("applyStart") in by_window
                      and (row.get("url") in evidence or str(row.get("id") or "").startswith(slug + "-"))]
        if canonical_solo:
            offer_urls = {fact[2] for fact in facts} | okuda_general_urls
            old_offers = [row for row in matching if row in old_offers or row.get("url") in offer_urls]
        verified = []
        for suffix, label, url, begin, end, result in facts:
            provider = "pia" if suffix.startswith("pia") else "official"
            # Do not reopen a sold-out general sale before the advertised cutoff.
            state = next((row for row in old_offers
                          if suffix == "pia-general" and row.get("url") in okuda_general_urls
                          and row.get("applicationStatus") in
                          {"sold_out", "sold-out", "closed", "ended"}), {})
            verified.append(repair_pia_result_notice({
                "id": slug + "-" + suffix, "group": group, "title": title, "eventTitle": title,
                "eventDate": day, "venue": venue, "openTime": opened, "startTime": start,
                "schedule": [dates], "eventScope": "kawaii-lab",
                "ticketType": label, "ticketProvider": provider, "url": url, "urls": [url, anchor],
                "officialScheduleUrl": anchor, "sourceType": provider, "primarySource": provider,
                "sourceChannel": "known-official-correction",
                "applyStart": "2026-" + begin, "applyEnd": "2026-" + end,
                # The current rounds expire by their window or verified seller status.
                **({"applicationStatus": "ended"} if suffix not in {"pia2", "pia-general"} else {}),
                "applicationWindowVerified": True, "applicationWindowSource": url,
                "deadlineVerified": True, "deadlineSource": url,
                **({"applicationStartVerified": True} if suffix == "pia-general" else {}),
                **({"applicationStatus": state["applicationStatus"]} if state else {}),
                **({"resultDate": "2026-" + result, "resultDateSource": url,
                    "resultDeliveryNotice": result[-5:] + "頃から順次"} if result else {}),
            }))
        normalized = []
        inserted = False
        for row in events:
            if row in old_offers:
                if not inserted:
                    normalized.extend(verified)
                    inserted = True
                continue
            if row in matching and (canonical_solo or not row.get("applyStart")):
                row = {**row, "title": title, "eventTitle": title, "venue": venue, "openTime": opened,
                       "startTime": start, "schedule": [dates],
                       **({"displayTitle": title} if canonical_solo else {})}
            normalized.append(row)
        if not inserted:
            normalized.extend(verified)
        if normalized != events:
            changes += 1
            events = normalized
    return events, changes


def _attach_cutie_korea_ticket_offers(events: list[dict]) -> int:
    """Apply the authoritative Korean sale notices to the exact official occurrence."""
    day = "2027-01-23"
    anchor = "https://cutiestreet.asobisystem.com/live_information/detail/42855"
    article = "https://cutiestreet.asobisystem.com/news/detail/86456"
    weverse = "https://weverse.io/kawaii_lab/notice/37857"
    guide = "https://weverse.io/kawaii_lab/notice/37858"
    melon = "https://ticket.melon.com/performance/index.htm?prodId=213705"
    global_melon = "https://tkglobal.melon.com/performance/index.htm?langCd=EN&prodId=213705"
    jtb = "https://www.jtb.co.jp/entertainment/tour/2027/cutiestreet_sel/tkt.php"
    # NEWS 88578 confirms the FC-only ticket packages A/B and their window.
    # Keep the seller as the destination and as evidence for payment/results.
    tour_notice = "https://cutiestreet.asobisystem.com/news/detail/88578"
    # Korea and Japan share UTC+09:00. Melon explicitly gives a booking
    # cutoff of 11:00 the day before, not just a cancellation deadline.
    facts = (
        ("weverse-fc-lottery", "グローバルFC先行参加抽選", "Weverse", weverse, article, article,
         "2026-08-04T18:00", "2026-08-09T23:59", "2026-08-13T19:00", None),
        ("melon-fc-sale", "グローバルFC先行販売（抽選当選・事前認証済みの方）",
         "Melon Ticket", melon, article, article, "2026-08-21T20:00", "2026-08-23T23:59", None, None),
        ("melon-general", "一般発売（先着）", "Melon Ticket", melon, article, melon,
         "2026-08-24T20:00", "2027-01-22T11:00", None, None),
        ("jtb-ticket-package", "JTBチケット付きツアー抽選（グループFC会員）", "JTB", jtb, jtb, jtb,
         "2026-08-28T12:00", "2026-09-06T23:59", "2026-09-10T12:00", "2026-09-15T23:59"),
    )
    changes = 0
    for row in events:
        if row.get("group") != "CUTIE STREET" or _day(row) != day or anchor not in _urls(row):
            continue
        before = deepcopy(row)
        row["startTime"] = "18:00"
        row["schedule"] = [{"date": day, "venue": row.get("venue"), "startTime": "18:00"}]
        row["performanceFactSources"] = list(dict.fromkeys([*(row.get("performanceFactSources") or []), article, melon]))
        known = {f"cutie-korea-20270123-{fact[0]}" for fact in facts}
        current = [o for o in row.get("offers") or [] if isinstance(o, dict)]
        past_states = {o.get("sourceRowId"): o.get("applicationStatus") for o in current}
        row["offers"] = [o for o in current if o.get("sourceRowId") not in known]
        for suffix, label, provider, url, source, deadline, begin, end, result, pay_by in facts:
            ident = f"cutie-korea-20270123-{suffix}"
            status = past_states.get(ident)
            row["offers"].append({
                "sourceRowId": ident, "ticketType": label, "ticketProvider": provider,
                "provider": "official", "sourceType": "official", "primarySource": "official",
                "url": url, "urls": list(dict.fromkeys([url, source, *([global_melon, guide] if url == melon else [])])),
                "applyStart": begin, "applyEnd": end,
                "applicationWindowVerified": True, "deadlineVerified": True,
                "applicationWindowSource": source, "deadlineSource": deadline,
                **({"applicationStatus": status} if status in {"closed", "sold_out", "sold-out"} else {}),
                **({"resultDate": result, "resultDateSource": source} if result else {}),
                **({"paymentEnd": pay_by, "paymentEndSource": source} if pay_by else {}),
            })
            if url == jtb:
                row["offers"][-1]["urls"].append(tour_notice)
        row["applicationDisplayMode"] = "offers"
        if row != before:
            changes += 1
    return changes


def _attach_cutie_korea_meet_greet(events: list[dict]) -> int:
    """Keep the two CD-purchase lotteries on the existing Korean event."""
    day = "2027-01-17"
    anchor = "https://cutiestreet.asobisystem.com/live_information/detail/49103"
    announcement = "https://x.com/CUTIE_STREET_/status/2137451298337513817"
    seller_notice = "https://apple01.jpg3.kr/EVENT/CUTIESTREET-1stSingle-SIGN20270117.jpg"
    # Seller's Japanese storefront lists all eight member-specific video-call
    # products as well as the distinct in-person product; ordinary preorders
    # are not an event entry. KST and JST share UTC+09:00.
    facts = (
        ("video", "第1部 15:00 メンバー別1対1ビデオ通話（Apple Music対象CD購入抽選）",
         "https://jp.applemusic.co.kr/Search/Product/result/keyword/CUTIE+STREET"),
        ("sign", "第2部 16:15 対面サイン会（Apple Music対象CD購入抽選）",
         "https://jp.applemusic.co.kr/Product/Detail/view/pid/126935/cid/564"),
    )
    changes = 0
    for row in events:
        if row.get("group") != "CUTIE STREET" or _day(row) != day or anchor not in _urls(row):
            continue
        before = deepcopy(row)
        row["startTime"] = "15:00"
        row["venue"] = "韓国（対面会場は当選者に個別案内）"
        row["schedule"] = [{"date": day, "venue": row["venue"], "startTime": "15:00"}]
        row["performanceFactSources"] = list(dict.fromkeys([
            *(row.get("performanceFactSources") or []), anchor, announcement, seller_notice]))
        known = {f"cutie-korea-20270117-{kind}" for kind, _, _ in facts}
        current = [o for o in row.get("offers") or [] if isinstance(o, dict)]
        past_states = {o.get("sourceRowId"): o.get("applicationStatus") for o in current}
        row["offers"] = [o for o in current if o.get("sourceRowId") not in known]
        for kind, label, url in facts:
            ident = f"cutie-korea-20270117-{kind}"
            status = past_states.get(ident)
            row["offers"].append({
                "sourceRowId": ident, "ticketType": label, "ticketProvider": "Apple Music（韓国）",
                "provider": "official", "sourceType": "official", "primarySource": "official",
                "url": url, "urls": [url, announcement, seller_notice],
                "applyStart": "2026-12-28T11:00", "applyEnd": "2027-01-09T23:59",
                "applicationWindowVerified": True, "deadlineVerified": True,
                "applicationWindowSource": seller_notice, "deadlineSource": seller_notice,
                "resultDate": "2027-01-10T12:00", "resultDateSource": seller_notice,
                **({"applicationStatus": status} if status in {"closed", "sold_out", "sold-out"} else {}),
            })
        row["applicationDisplayMode"] = "offers"
        row["ticketNotice"] = ("対象はPHOTOBOOK ver.のイベント応募用CD。"
                               "1/9 23:59は入金確認基準。抽選結果は1/10 12:00以降。"
                               "第1部はオンライン、第2部は当選者に会場を案内。")
        if row != before:
            changes += 1
    return changes


def _attach_verified_ppv(
    events: list[dict], *, ident: str, group: str, day: str, title: str,
    title_marker: str, venue: str, opened: str, starts: str, artist_schedule: str,
    announcement: str, seller: str, buy_start: str, buy_end: str, view_end: str,
    allow_missing_anchor: bool = False, ticket_label: str | None = None,
    related_sources: tuple[str, ...] = (),
) -> int:
    """Keep one verified PPV row distinct from venue and physical benefits."""
    rows = [
        row for row in events if row.get("group") == group and _day(row) == day
        and (title_marker in str(row.get("eventTitle") or row.get("title") or "")
             or row.get("id") == ident or row.get("url") == seller)
    ]
    if not allow_missing_anchor and not any(
        artist_schedule in _urls(row) or row.get("officialScheduleUrl") == artist_schedule
        or row.get("id") == ident for row in rows
    ):
        return 0
    viewing_label = f"{int(view_end[5:7])}/{int(view_end[8:10])} {view_end[11:16]}"
    standalone = {
        "id": ident, "group": group, "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": opened, "startTime": starts,
        "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": starts}],
        "eventScope": "kawaii-lab", "officialScheduleUrl": artist_schedule,
        "ticketProvider": "official", "ticketType": ticket_label or f"PPV視聴券（アーカイブ視聴は{viewing_label}まで）",
        "url": seller, "urls": [seller, announcement, *related_sources],
        "applyStart": buy_start, "applyEnd": buy_end, "archiveViewEnd": view_end,
        "applicationWindowVerified": True, "applicationWindowSource": seller,
        "deadlineVerified": True, "deadlineSource": seller,
        "sourceType": "official-ticket", "primarySource": "official",
        "sourceChannel": "known-official-correction", "sourcePublishedAt": buy_start[:10],
    }
    duplicates = []
    cleaned = False
    for row in rows:
        if row.get("id") == ident or row.get("url") == seller:
            duplicates.append(row)
        for offer in [row, *(row.get("offers") or [])]:
            if not isinstance(offer, dict) or offer.get("url") != seller:
                continue
            if offer.get("applicationStatus") in {"sold_out", "sold-out", "closed", "ended"}:
                standalone["applicationStatus"] = offer["applicationStatus"]
        if not row.get("offers"):
            continue
        other = [o for o in row["offers"] if not isinstance(o, dict) or o.get("url") != seller]
        if len(other) != len(row["offers"]):
            row["offers"] = other
            cleaned = True
    if duplicates == [standalone]:
        return int(cleaned)
    events[:] = [row for row in events if row not in duplicates]
    events.append(standalone)
    return 1


def _attach_shiraishi_birthday_ppv(
    events: list[dict], *, allow_missing_anchor: bool = False, as_of: str | None = None,
) -> int:
    # The physical show's collector can drop its anchor after Dec 8, but
    # the independently verified seller still offers the archive until Dec 27.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if allow_missing_anchor and checked_at[:16] > "2026-12-27T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="sweet-shiraishi-birthday-20261208-ppv", group="SWEET STEADY", day="2026-12-08",
        title="SWEET STEADY 白石まゆみ BIRTHDAY LIVE 2026 〜 The Girl I Dreamed Of 〜",
        title_marker="白石まゆみ BIRTHDAY LIVE 2026", venue="東京都 SGC HALL ARIAKE",
        opened="17:30", starts="19:00",
        artist_schedule="https://sweetsteady.asobisystem.com/live_information/detail/46635",
        announcement="https://x.com/SWEET_STEADY/status/2129848388086628641",
        seller="https://www.mellow-fan.com/ppv/shiraishimayumi2026",
        buy_start="2026-12-07T17:00", buy_end="2026-12-27T20:00", view_end="2026-12-27T23:59",
        allow_missing_anchor=allow_missing_anchor,
    )


def _attach_sano_birthday_ppv(events: list[dict], *, as_of: str | None = None) -> int:
    # November venue sales have ended; the official pay-per-view is separate.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2026-12-13T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="cutie-sano-birthday-20261126-ppv", group="CUTIE STREET", day="2026-11-26",
        title="CUTIE STREET 佐野愛花 生誕祭 2026", title_marker="佐野愛花",
        venue="東京都 SGC HALL ARIAKE", opened="17:30", starts="19:00",
        artist_schedule="https://cutiestreet.asobisystem.com/live_information/detail/46341",
        announcement="https://cutiestreet.asobisystem.com/news/detail/88521",
        seller="https://www.mellow-fan.com/ppv/sanoaika2026",
        buy_start="2026-11-25T16:00", buy_end="2026-12-13T20:00", view_end="2026-12-13T23:59",
        allow_missing_anchor=True,
    )


FUKUYAMA_BIRTHDAY_SCHEDULE = "https://candytune.asobisystem.com/live_information/detail/45890"
FUKUYAMA_BIRTHDAY_PPV = "https://www.mellow-fan.com/ppv/fukuyamarino2026"
FUKUYAMA_BIRTHDAY_LINEUP = "https://x.com/CANDY_TUNE_/status/2132773912391963103"


def _attach_fukuyama_birthday_ppv(
    events: list[dict], *, as_of: str | None = None, allow_missing_anchor: bool = True,
) -> int:
    # The seller's public product data specifies JST hours for both plans.
    # Keep the replay available after the venue row falls out of collection.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2027-01-03T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="candy-fukuyama-birthday-20261216-ppv", group="CANDY TUNE", day="2026-12-16",
        title="CANDY TUNE 福山梨乃 生誕祭 2026", title_marker="福山梨乃",
        venue="東京都 SGCホール有明", opened="17:30", starts="19:00",
        artist_schedule=FUKUYAMA_BIRTHDAY_SCHEDULE,
        announcement="https://x.com/KAWAIILAB_OR/status/2132747500138459255",
        seller=FUKUYAMA_BIRTHDAY_PPV,
        buy_start="2026-12-15T17:00", buy_end="2027-01-03T20:00", view_end="2027-01-03T23:59",
        allow_missing_anchor=allow_missing_anchor,
    )


def _attach_candy_december_lineup_notice(events: list[dict]) -> int:
    """Attach the artist's dated announcement without declaring any cancellation."""
    article = "https://candytune.asobisystem.com/news/detail/99838"
    exact_online_listing = "https://sukisuki-shop.com/goods/6500000005942"
    listings = {
        "2026-12-19": exact_online_listing,
        "2026-12-25": "https://candytune.asobisystem.com/news/detail/98740",
        "2026-12-26": "https://candytune.asobisystem.com/live_information/detail/46912",
        "2026-12-29": "https://candytune.asobisystem.com/live_information/detail/47738",
    }
    general = ("12/17の公式発表：CANDY TUNEの村川緋杏は12/18以降、当面の間出演を見合わせます。"
               "個別公演の出演者は最新の公式案内をご確認ください。")
    changed = 0
    for event in list(events):
        day = _day(event)
        anchor = listings.get(day)
        if not anchor or anchor not in _urls(event):
            continue
        if event.get("group") != "CANDY TUNE" and "CANDY TUNE" not in (event.get("participants") or []):
            continue
        ident = "candy-december-lineup-20261217-" + day
        notice = dict(
            sourceRowId=ident, sourceGroup="CANDY TUNE",
            provider="official", ticketProvider="official", sourceType="official",
            primarySource="official", ticketType="出演についてのお知らせ",
            url=article, urls=[article], applicationStatus="observed",
            applicationDisplayMode="notice-only",
            ticketNotice=("12/19のオンライン特典会は村川緋杏を除く6名で実施予定です。"
                          if anchor == exact_online_listing else general),
        )
        if anchor == exact_online_listing and not event.get("entityType"):
            # Legacy online rows are expanded from separate source rows, not
            # from nested offers. Give the notice the same verified session.
            sibling = {
                **notice, "id": ident, "group": "CANDY TUNE", "eventDate": day,
                "title": event.get("title"), "eventTitle": event.get("eventTitle") or event.get("title"),
                "eventCategory": "online-benefit", "eventScope": "kawaii-lab",
                "startTime": event.get("startTime") or "17:00",
                "venue": event.get("venue") or "オンライン（SUKISUKI）",
            }
            if sibling not in events:
                events[:] = [row for row in events if row.get("id") != ident]
                events.append(sibling)
                changed += 1
            continue
        offers = event.get("offers") or []
        kept = [offer for offer in offers if offer.get("sourceRowId") != ident]
        updated = [*kept, notice]
        modified = updated != offers
        if modified:
            event["offers"] = updated
        if (anchor == exact_online_listing and event.get("entityType") == "special-event"
                and any(offer.get("url") == anchor for offer in kept) and event.get("url") == article):
            # The announcement is a detail link, not a substitute for the
            # seller's event information on the main card.
            event.update(url=anchor, primarySource="sukisuki", sourceType="sukisuki")
            modified = True
        changed += modified
    return changed


def _attach_fukuyama_birthday_lineup_notice(events: list[dict]) -> int:
    day = "2026-12-16"
    title = "CANDY TUNE 福山梨乃 生誕祭 2026"
    if not any(row.get("group") == "CANDY TUNE" and _day(row) == day
               and row.get("url") != FUKUYAMA_BIRTHDAY_PPV
               and "福山梨乃" in str(row.get("eventTitle") or row.get("title") or "")
               and (FUKUYAMA_BIRTHDAY_SCHEDULE in _urls(row)
                    or row.get("officialScheduleUrl") == FUKUYAMA_BIRTHDAY_SCHEDULE)
               for row in events):
        return 0
    ident = "candy-fukuyama-birthday-20261216-lineup"
    notice = dict(
        id=ident, group="CANDY TUNE", eventDate=day, title=title, eventTitle=title,
        venue="東京都 SGCホール有明", openTime="17:30", startTime="19:00",
        eventScope="kawaii-lab", ticketProvider="official", ticketType="出演変更のお知らせ",
        url=FUKUYAMA_BIRTHDAY_LINEUP, urls=[FUKUYAMA_BIRTHDAY_LINEUP],
        sourceType="official", primarySource="official", applicationDisplayMode="notice-only",
        applicationStatus="observed", ticketNotice="村川緋杏は12/16の福山梨乃 生誕祭 2026への出演を見合わせます。",
    )
    found = [row for row in events if row.get("id") == ident]
    if found == [notice]:
        return 0
    events[:] = [row for row in events if row.get("id") != ident]
    events.append(notice)
    return 1


def _attach_fukuyama_birthday_cd_notice(events: list[dict]) -> int:
    """An on-site CD draw is a notice, not an admission or application."""
    day, group = "2026-12-16", "CANDY TUNE"
    ident = "candy-fukuyama-birthday-20261216-venue-cd-lottery"
    article = "https://candytune.asobisystem.com/news/detail/99724"
    title = "CANDY TUNE 福山梨乃 生誕祭 2026"
    old = [r for r in events if r.get("group") == group and _day(r) == day
           and (r.get("id") == ident or str(r.get("url") or "").split("#", 1)[0].split("?", 1)[0] == article)]
    if not any(r not in old and r.get("group") == group and _day(r) == day
               and r.get("url") != FUKUYAMA_BIRTHDAY_PPV and r.get("startTime") == "19:00"
               and "福山梨乃" in str(r.get("eventTitle") or r.get("title") or "")
               and (FUKUYAMA_BIRTHDAY_SCHEDULE in _urls(r)
                    or r.get("officialScheduleUrl") == FUKUYAMA_BIRTHDAY_SCHEDULE)
               for r in events):
        return 0
    notice = dict(
        id=ident, group=group, eventDate=day, title=title, eventTitle=title,
        venue="東京都 SGCホール有明", openTime="17:30", startTime="19:00",
        officialScheduleUrl=FUKUYAMA_BIRTHDAY_SCHEDULE, url=article,
        urls=[article, FUKUYAMA_BIRTHDAY_SCHEDULE], eventScope="kawaii-lab",
        ticketProvider="official", ticketType="会場CD予約・特別抽選会",
        applicationDisplayMode="notice-only", applicationStatus="observed",
        ticketNotice=("先行販売14:30〜17:00予定（公演券不要）。対象CD1枚につき抽選券1枚、"
                      "1会計20枚まで。景品はなくなり次第、販売は終演後に列が途切れ次第終了。"
                      "A・B賞は終演後、当日のみ引換。"),
        sourceType="official-ticket", sourceChannel="known-official-correction",
        primarySource="official", sourcePublishedAt=day,
    )
    if old == [notice]:
        return 0
    events[:] = [r for r in events if r not in old] + [notice]
    return 1


def _attach_murakawa_birthday_ppv(events: list[dict], *, as_of: str | None = None) -> int:
    # The venue show falls out of the upcoming collector before the archive sale ends.
    # The exact official occurrence and independent seller page are both verified.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2026-12-20T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="candy-murakawa-birthday-20261203-ppv", group="CANDY TUNE", day="2026-12-03",
        title="CANDY TUNE 村川緋杏 生誕祭 2026", title_marker="村川緋杏",
        venue="東京都 SGC HALL ARIAKE", opened="17:30", starts="19:00",
        artist_schedule="https://candytune.asobisystem.com/live_information/detail/45891",
        announcement="https://x.com/CANDY_TUNE_/status/2128104736847245539",
        seller="https://www.mellow-fan.com/ppv/murakawabibian2026",
        buy_start="2026-12-02T21:30", buy_end="2026-12-20T20:00", view_end="2026-12-20T23:59",
        allow_missing_anchor=True,
    )


def _attach_candy_circus_final_ppv(events: list[dict], *, as_of: str | None = None) -> int:
    # The artist's social copy has a different sale start; the seller's
    # purchase page and checkout timestamps agree on Dec 8 at 22:00 JST.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2026-12-31T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="candy-circus-final-20261209-ppv", group="CANDY TUNE", day="2026-12-09",
        title="CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS",
        title_marker="CANDY CIRCUS", venue="東京都 東京ガーデンシアター",
        opened="17:00", starts="18:30",
        artist_schedule="https://candytune.asobisystem.com/live_information/detail/40743",
        announcement="https://x.com/CANDY_TUNE_/status/2130286275873645022",
        seller="https://www.mellow-fan.com/ppv/CANDY_CIRCUS",
        buy_start="2026-12-08T22:00", buy_end="2026-12-31T20:00", view_end="2026-12-31T23:59",
        allow_missing_anchor=True,
    )


def _attach_fruits_secret_code_tokyo_ppv(events: list[dict], *, as_of: str | None = None) -> int:
    # Social-only archive announcement arrived after the venue occurrence aged
    # out of the schedule. The exact seller purchase and viewing windows differ.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2027-01-24T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="fruits-secret-code-tokyo-20261115-ppv", group="FRUITS ZIPPER", day="2026-11-15",
        title="FRUITS ZIPPER JAPAN TOUR 2026 - AUTUMN - Secret Code",
        title_marker="Secret Code", venue="東京都 東京ガーデンシアター", opened="16:00", starts="17:30",
        artist_schedule="https://fruitszipper.asobisystem.com/feature/2026tour_autumn",
        announcement="https://x.com/KAWAIILAB_OR/status/2136069403254890708",
        seller="https://www.mellow-fan.com/ppv/Secret_Code",
        buy_start="2026-12-23T21:00", buy_end="2027-01-24T20:00", view_end="2027-01-24T23:59",
        ticket_label="PPV視聴券（通常3,500円・対象サブスク会員Web 3,000円／アーカイブ視聴は1/24 23:59まで）",
        related_sources=("https://fruitszipper.asobisystem.com/feature/2026tour_autumn",),
        allow_missing_anchor=True,
    )


def _attach_sweet_snow_sparkle_tokyo_ppv(events: list[dict], *, as_of: str | None = None,
                                        allow_missing_anchor: bool = False) -> int:
    # Preserve the seller-confirmed Tokyo finale after the venue ticket ages out.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2027-01-10T20:00":
        return 0
    return _attach_verified_ppv(
        events, ident="sweet-snow-sparkle-tokyo-20261218-ppv", group="SWEET STEADY", day="2026-12-18",
        title="SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle",
        title_marker="Snow Sparkle", venue="東京都 SGC HALL ARIAKE", opened="17:00", starts="18:30",
        artist_schedule="https://sweetsteady.asobisystem.com/live_information/detail/43909",
        announcement="https://x.com/KAWAIILAB_OR/status/2133472269909545121",
        seller="https://www.mellow-fan.com/ppv/Snow_Sparkle",
        buy_start="2026-12-17T17:00", buy_end="2027-01-10T20:00", view_end="2027-01-10T23:59",
        ticket_label="PPV視聴券（通常3,500円・対象サブスク会員Web 3,000円／アーカイブ視聴は1/10 23:59まで）",
        allow_missing_anchor=allow_missing_anchor,
    )


def _attach_fifth_tour_kobe_lineup_notice(events: list[dict]) -> int:
    """The official announcement applies to Kobe Day 1, not the entire tour."""
    day = "2027-03-20"
    ident = "fivever-kobe-day1-lineup-notice"
    dated = "https://kawaiilab.asobisystem.com/live_information/detail/46243"
    tour = "https://kawaiilab.asobisystem.com/news/detail/92410"
    promoter = "https://kyodo-osaka.co.jp/search/detail/14087"
    title = "KAWAII LAB. 5th ANNIVERSARY TOUR"
    anchor = next((r for r in events if _day(r) == day
                   and "GLION ARENA KOBE" in str(r.get("venue") or "").upper()
                   and title.upper() in str(r.get("eventTitle") or r.get("title") or "").upper()
                   and (dated in _urls(r) or tour in _urls(r))
                   and r.get("id") != ident), None)
    if anchor is None:
        return 0
    notice = dict(
        id=ident, group="KAWAII LAB.合同", title=title, eventTitle=title, eventDate=day,
        venue="兵庫県 GLION ARENA KOBE", startTime="17:00", openTime="15:00",
        eventScope="kawaii-lab", sourceType="official", primarySource="official",
        ticketProvider="official", ticketType="出演についてのお知らせ",
        url=dated, urls=[dated, promoter], applicationDisplayMode="notice-only",
        applicationStatus="observed",
        ticketNotice="3/20の兵庫公演のみ、CUTIE STREETは真鍋凪咲を除く7名で出演予定。",
        ticketNoticeSecondaryUrl=promoter,
    )
    index = next((i for i, r in enumerate(events) if r.get("id") == ident), len(events))
    if index == len(events):
        events.append(notice)
    elif events[index] != notice:
        events[index] = notice
    else:
        return 0
    return 1


def _attach_christmas_session_lineup_notice(events: list[dict]) -> int:
    """An artist-confirmed lineup change, not a new ticket offer or cancellation."""
    return _upsert_christmas_session_on_site_notice(
        events, "candy-lineup-notice", "出演変更のお知らせ",
        "https://x.com/CANDY_TUNE_/status/2131297940769497221",
        {day: "CANDY TUNEの村川緋杏は、12/12・12/13の両公演への出演を見合わせます。"
         for day in CHRISTMAS_SESSION_DAYS},
    )


def _attach_christmas_session_cd_lottery(events: list[dict]) -> int:
    """Reservation at the venue only; do not turn a prize into an admission sale."""
    terms = ("会場で対象CDを予約。抽選はチケットなしでも参加可。"
             "S賞のお見送り会は前売券所持者のみ（当日券不可）、当選引換は開演まで。"
             "販売・抽選は終演後に列が途切れ次第終了。")
    return _upsert_christmas_session_on_site_notice(
        events, "cd-lottery-notice", "会場CD予約・特別抽選会",
        "https://kawaiilab.asobisystem.com/news/detail/99383",
        {"2026-12-12": "12/12(土) 11:00販売開始予定。" + terms,
         "2026-12-13": "12/13(日) 10:30販売開始予定。" + terms},
    )


def _upsert_christmas_session_on_site_notice(
    events: list[dict], suffix: str, label: str, source: str, descriptions: dict[str, str]
) -> int:
    admission = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
    changed = 0
    existing = {row.get("id"): i for i, row in enumerate(events)}
    occurrences = {
        "2026-12-12": ("15:00", "17:00", "44993"),
        "2026-12-13": ("14:00", "16:00", "44994"),
    }
    for day, (opens, starts, detail_id) in occurrences.items():
        artist = f"https://candytune.asobisystem.com/live_information/detail/{detail_id}"
        anchor = next((
            row for row in events
            if row.get("group") == "KAWAII LAB.合同"
            and "CHRISTMAS SESSION 2026" in str(row.get("eventTitle") or row.get("title") or "").upper()
            and "有明アリーナ" in str(row.get("venue") or "")
            and (
                (_day(row) == day and artist in _urls(row))
                or (
                    admission in _urls(row)
                    and (
                        (_day(row) == day and row.get("startTime") == starts)
                        or any(slot.get("date") == day and slot.get("startTime") == starts
                               for slot in (row.get("schedule") or []) if isinstance(slot, dict))
                    )
                )
            )
        ), None)
        if anchor is None:
            continue
        ident = f"christmas-session-{day}-{suffix}"
        # Store separately so the verified admission row and its deadline
        # evidence survive release auditing unchanged.
        title = "KAWAII LAB. Christmas SESSION 2026 @有明アリーナ"
        notice = dict(
            id=ident, group="KAWAII LAB.合同", participants=list(anchor.get("participants") or []),
            eventDate=day, title=title, eventTitle=title, venue="東京都 有明アリーナ",
            openTime=opens, startTime=starts,
            eventScope="kawaii-lab", ticketProvider="official",
            ticketType=label, url=source, urls=[source],
            sourceType="official", primarySource="official",
            applicationDisplayMode="notice-only", applicationStatus="observed",
            ticketNotice=descriptions[day],
        )
        index = existing.get(ident)
        if index is None:
            existing[ident] = len(events)
            events.append(notice)
        elif events[index] != notice:
            # Recover any persisted notice previously classified as a sale.
            events[index] = notice
        else:
            continue
        changed += 1
    return changed


def _upsert_otoi_mayama_live_viewing(events: list[dict], *, allow_missing: bool = False) -> int:
    """The producer lists a free first half and a channel-member second half."""
    if datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat() > "2027-01-17":
        return 0
    source = "https://live.nicovideo.jp/watch/lv351931251"
    organizer = "https://x.com/mayaani300/status/2131343242306183239"
    ident = "sweet-steady-otoi-mayama-20261217-live"
    day = "2026-12-17"
    title = "真山りかのアニメ300％（ゲスト：音井結衣）"
    for index, row in enumerate(events):
        if _day(row) != day or row.get("group") != "SWEET STEADY":
            continue
        if row.get("id") != ident and source not in _urls(row):
            continue
        break
    else:
        if not allow_missing:
            return 0
        index = len(events)
        row = {}
    notice = dict(
        id=ident, group="SWEET STEADY", title=title, eventTitle=title,
        eventDate=day, venue="オンライン（ニコニコ生放送）", startTime="20:00",
        eventScope="external", ticketProvider="official",
        ticketType="ニコニコ生放送・視聴案内", url=source, urls=[source, organizer],
        applicationDisplayMode="notice-only", applicationStatus="observed",
        ticketNotice="12/17(木) 20:00配信。前半は無料、後半は番組のチャンネル会員限定。",
        sourceType="official", primarySource="official",
    )
    if row == notice:
        return 0
    if index == len(events):
        events.append(notice)
    else:
        events[index] = notice
    return 1


def _attach_christmas_session_day1_counter(events: list[dict], *, as_of: str | None = None) -> tuple[list[dict], int]:
    """Keep the venue-only equipment-seat release separate from Pia general sale."""
    day = "2026-12-12"
    article = "https://kawaiilab.asobisystem.com/news/detail/99432"
    post = "https://x.com/KAWAII__LAB/status/2131584842408284580"
    completion = "https://x.com/MORE_STAR_/status/2131708851233890676"
    # Official post confirms Day1 ended by 20:12:50 JST, not the sell-out or counter closing time.
    checked = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="seconds")
    completed = checked[:19] >= "2026-12-12T20:12:50"
    schedule = "https://kawaiilab.asobisystem.com/live_information/detail/44571"
    ident = "kawaiilab-christmas-session-20261212-counter"
    candidates = [r for r in events if r.get("group") == "KAWAII LAB.合同" and _day(r) == day
                  and "Christmas SESSION 2026" in str(r.get("eventTitle") or r.get("title") or "")]
    if not any(r.get("applicationDisplayMode") != "notice-only"
               and "有明アリーナ" in str(r.get("venue") or "")
               and (schedule in _urls(r) or r.get("startTime") == "17:00")
               for r in candidates):
        return events, 0
    old = [r for r in candidates if r.get("id") == ident or (
        r.get("url") in {article, post} and "当日券" in str(r.get("ticketType") or ""))]
    venue = "東京都 有明アリーナ"
    title = "KAWAII LAB. Christmas SESSION 2026 Day1"
    row = {
        "id": ident, "group": "KAWAII LAB.合同", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "15:00", "startTime": "17:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "15:00", "startTime": "17:00"}],
        "url": article, "urls": [article, post, schedule], "officialScheduleUrl": schedule,
        "ticketType": "当日券（機材席開放・一般指定席10,500円／現金のみ）",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": "15:00から正面入口付近の当日券窓口で販売。若干枚数、先着（状況により抽選）、1人1枚。有効な本人確認書類の原本が必要。",
        "applyStart": day + "T15:00", "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": article,
        "windowCompleteness": "start-only", "ticketNoticeSecondaryUrl": post,
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "kawaii-lab",
    }
    if completed:
        row["applicationStatus"] = "ended"
        row["applicationCloseSource"] = completion
        row["ticketNotice"] = "Day1は終了しました。当日券は15:00から会場正面入口付近の窓口で販売されました。"
        row["urls"].append(completion)
    # The official collector can rediscover the original start-only notice
    # after the confirmed end. Merge its alias even if the correction already
    # exists, rather than allowing an "observed" copy back onto the card.
    strongest = next((r for r in old
                      if r.get("applicationStatus") in {"sold_out", "sold-out", "closed"}), None)
    if strongest is not None:
        row["applicationStatus"] = strongest["applicationStatus"]
        for key in ("applicationCloseSource", "applicationClosedAt", "ticketNotice"):
            if strongest.get(key):
                row[key] = strongest[key]
        if strongest.get("applicationCloseSource"):
            row["urls"] = list(dict.fromkeys([*row["urls"], strongest["applicationCloseSource"]]))
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _attach_christmas_session_day2_counter(events: list[dict], *, as_of: str | None = None) -> tuple[list[dict], int]:
    """Keep the verified Dec 13 equipment-seat counter sale separate from Day1 and Pia."""
    day = "2026-12-13"
    main_post = "https://x.com/KAWAII__LAB/status/2131932115855909178"
    details = "https://x.com/MORE_STAR_/status/2131942671044481332"
    completion = "https://x.com/MORE_STAR_/status/2132048189931020773"
    schedule = "https://kawaiilab.asobisystem.com/live_information/detail/44572"
    ident = "kawaiilab-christmas-session-20261213-counter"
    candidates = [r for r in events if _day(r) == day and r.get("group") == "KAWAII LAB.合同"
                  and "Christmas SESSION 2026" in str(r.get("eventTitle") or r.get("title") or "")]
    if not any(r.get("applicationDisplayMode") != "notice-only"
               and "有明アリーナ" in str(r.get("venue") or "")
               and (schedule in _urls(r) or r.get("startTime") == "16:00") for r in candidates):
        return events, 0
    duplicates = [r for r in candidates if r.get("id") == ident or (
        {main_post, details}.intersection(_urls(r)) and "当日券" in str(r.get("ticketType") or ""))]
    checked = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="seconds")
    # The announcement confirms the show had ended by this time, not the
    # exact time the ticket counter closed or whether seats sold out.
    completed = checked[:19] >= "2026-12-13T18:41:14"
    ended = completed or checked[:10] > day
    venue, title = "東京都 有明アリーナ", "KAWAII LAB. Christmas SESSION 2026 Day2"
    row = {
        "id": ident, "group": "KAWAII LAB.合同", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "14:00", "startTime": "16:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "14:00", "startTime": "16:00"}],
        "url": details, "urls": [details, main_post, schedule], "officialScheduleUrl": schedule,
        "ticketType": "当日券（機材席開放・一般指定席10,500円／現金のみ）",
        "ticketProvider": "official", "applicationStatus": "ended" if ended else "observed",
        "applicationDisplayMode": "notice-only",
        "ticketNotice": ("Day2は終了しました。当日券は14:00から会場正面入口付近で販売されました。"
                         if ended else "14:00から会場正面入口付近で販売。若干枚数。"),
        "applyStart": day + "T14:00", "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": details,
        "windowCompleteness": "start-only", "ticketNoticeSecondaryUrl": main_post,
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "kawaii-lab",
    }
    if completed:
        row["applicationCloseSource"] = completion
        row["urls"].append(completion)
    # Preserve authoritative closure even if the original announcement is collected again.
    strongest = next((r for r in duplicates if r.get("applicationStatus") in
                      {"closed", "sold_out", "sold-out"} and r.get("applicationCloseSource")), None)
    if strongest:
        for key in ("applicationStatus", "applicationCloseSource", "applicationClosedAt", "ticketNotice"):
            if strongest.get(key):
                row[key] = strongest[key]
        row["urls"] = list(dict.fromkeys([*row["urls"], strongest["applicationCloseSource"]]))
    if duplicates == [row]:
        return events, 0
    return [r for r in events if r not in duplicates] + [row], 1


def _attach_christmas_session_day2_ppv(events: list[dict], *, as_of: str | None = None, allow_missing_anchor: bool = False) -> int:
    # Artist posts link directly to the seller. The opening paragraph mentions
    # both venue dates, but the verified checkout is for Day2 only.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2026-12-31T20:00":
        return 0
    day2_source = "https://kawaiilab.asobisystem.com/live_information/detail/44572"
    admission = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2631397&rlsCd=001"
    ident = "kawaiilab-christmas-session-20261213-ppv"
    # The venue row may age out while this verified archive is still on sale.
    if not allow_missing_anchor and not any(
        row.get("group") == "KAWAII LAB.合同" and _day(row) == "2026-12-13"
        and (
            row.get("id") == ident
            or day2_source in _urls(row)
            or (admission in _urls(row) and "有明アリーナ" in str(row.get("venue") or "")
                and row.get("startTime") == "16:00")
        )
        for row in events
    ):
        return 0
    return _attach_verified_ppv(
        events, ident=ident,
        group="KAWAII LAB.合同", day="2026-12-13",
        title="KAWAII LAB. Christmas SESSION 2026 Day2",
        title_marker="Christmas SESSION 2026", venue="東京都 有明アリーナ",
        opened="14:00", starts="16:00",
        artist_schedule=day2_source,
        announcement="https://x.com/SWEET_STEADY/status/2131252639073775994",
        seller="https://www.mellow-fan.com/ppv/Christmas_SESSION26",
        ticket_label="Day2 PPV視聴券（通常3,500円・対象サブスク会員Web 3,000円／アーカイブ視聴は12/31 23:59まで）",
        buy_start="2026-12-11T14:00", buy_end="2026-12-31T20:00", view_end="2026-12-31T23:59",
        allow_missing_anchor=True,
    )


def _attach_more_star_anniversary_ppv(events: list[dict], *, as_of: str | None = None) -> int:
    # SHOWROOM links the two programs to a single paid bundle. Use the
    # main-show checkout on the existing venue card; do not duplicate the sale.
    checked_at = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if checked_at[:16] > "2027-01-03T19:59":
        return 0
    return _attach_verified_ppv(
        events, ident="more-star-anniversary-20261214-showroom-ppv",
        group="MORE STAR", day="2026-12-14",
        title="MORE STAR 1st ANNIVERSARY LIVE「MORE and MORE」",
        title_marker="MORE STAR 1st ANNIVERSARY LIVE", venue="東京都 Zepp Shinjuku (TOKYO)",
        opened="17:00", starts="18:00",
        artist_schedule="https://morestar.asobisystem.com/live_information/detail/47281",
        announcement="https://x.com/MORE_STAR_/status/2130233425068175803",
        seller="https://www.showroom-live.com/premium_live/morestar_1stanniversary/E71612",
        related_sources=("https://www.showroom-live.com/premium_live/morestar_1stanniversary/U30136",),
        ticket_label="SHOWROOM配信券 ¥3,850（本編＋12/16 18:00振り返り、見逃しは1/3 23:59まで）",
        buy_start="2026-12-08T18:00", buy_end="2027-01-03T19:59", view_end="2027-01-03T23:59",
        allow_missing_anchor=True,
    )


def _attach_countdown_japan_2627_resale(events: list[dict]) -> int:
    """Apply the promoter's festival-wide resale only to verified artist dates."""
    source = "https://countdownjapan.jp/2627/news/5987/"
    purchase = "https://countdownjapan.jp/2627/ticket/resale/applyticket/"
    dates = {
        "2026-12-26": {
            "https://fruitszipper.asobisystem.com/live_information/detail/46325",
            "https://candytune.asobisystem.com/live_information/detail/46912",
        },
        "2026-12-27": {"https://cutiestreet.asobisystem.com/live_information/detail/46324"},
    }
    festival_url = "https://countdownjapan.jp/2627/home/"
    timetable_url = "https://countdownjapan.jp/2627/timetable/"
    artist_slots = {
        "2026-12-26": [
            {"group": "FRUITS ZIPPER", "time": "13:15", "stage": "EARTH STAGE"},
            {"group": "CANDY TUNE", "time": "18:35", "stage": "GALAXY STAGE"},
        ],
        "2026-12-27": [{"group": "CUTIE STREET", "time": "13:10", "stage": "GALAXY STAGE"}],
    }
    n = 0
    for event in events:
        day = _day(event)
        if day not in dates or not (set(_urls(event)) & dates[day]):
            continue
        if "COUNTDOWN JAPAN 26/27" not in str(event.get("eventTitle") or event.get("title") or ""):
            continue
        # Festival doors/start are not the performers' individual stage times.
        groups = set(event.get("participants") or []) | {event.get("group")}
        venue = "千葉県 幕張メッセ国際展示場1〜11ホール"
        if day == "2026-12-27":
            venue += "・イベントホール"
        event.update(
            openTime="09:30", startTime="12:00", endTime="20:40", venue=venue,
            festivalDateTimesSourceUrl=festival_url, festivalTimetableUrl=timetable_url,
            artistAppearances=[slot for slot in artist_slots[day] if slot["group"] in groups],
        )
        event["urls"] = list(dict.fromkeys([*_urls(event), festival_url, timetable_url]))
        offers = list(event.get("offers") or [])
        row_id = "countdown-japan-2627-official-resale-" + day
        matches = [o for o in offers if isinstance(o, dict)
                   and "リセール" in str(o.get("ticketType") or "")
                   and o.get("applyStart") == "2026-12-07T16:00"
                   and o.get("applyEnd") == "2026-12-14T16:00"]
        if matches:
            for offer in matches:
                if offer.get("sourceRowId") == row_id and offer.get("url") == source:
                    offer["urls"] = list(dict.fromkeys([purchase, *_urls(offer)]))
                    offer["url"] = purchase
                    n += 1
            continue
        offers.append({
            "sourceRowId": row_id,
            "provider": "resale", "ticketProvider": "resale", "saleFamily": "resale",
            "ticketType": "公式リセール（抽選）", "url": purchase, "urls": [purchase, source],
            "applyStart": "2026-12-07T16:00", "applyEnd": "2026-12-14T16:00",
            "applicationWindowVerified": True, "applicationWindowSource": source,
            "deadlineVerified": True, "deadlineSource": source, "sourceType": "resale-official",
            "primarySource": "official", "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-11-06",
        })
        event["offers"] = offers
        event["applicationDisplayMode"] = "offers"
        n += 1
    return n


def _reconcile_cutie_dec22_online_birthday_sources(events: list[dict]) -> int:
    """Separate the official Sano and Itakura pages using verified product IDs."""
    base = "https://cutiestreet.asobisystem.com/live_information/detail/"
    mapping = {"6500000006322": "48770", "6500000006323": "48770",
               "6500000006324": "48771", "6500000006325": "48771"}
    official = {base + suffix for suffix in mapping.values()}

    def source_for(url):
        parts = urlsplit(str(url or ""))
        match = re.fullmatch(r"/goods/(\d+)/?", parts.path)
        if match and parts.hostname in {"sukisuki-shop.com", "api.sukisuki-shop.com"}:
            return mapping.get(match.group(1))
        return None

    changed = 0
    for row in events:
        if row.get("group") != "CUTIE STREET" or _day(row) != "2026-12-22":
            continue
        offers = [offer for offer in row.get("offers", []) if isinstance(offer, dict)]
        matches = {key for item in [row, *offers] if (key := source_for(item.get("url")))}
        if not matches:
            matches = {key for url in row.get("urls", []) if (key := source_for(url))}
        if len(matches) != 1:
            continue
        right = base + next(iter(matches))
        before = deepcopy(row)
        row["urls"] = [right, *[url for url in _urls(row) if url not in official]]
        if offers or row.get("url") in official:
            row["url"] = right
        row["officialScheduleUrl"] = right
        for offer in offers:
            # Offer URL remains the sale link; correct the citation only.
            if source_for(offer.get("url")) != right.rsplit("/", 1)[-1]:
                continue
            offer["urls"] = [*[url for url in _urls(offer) if url not in official], right]
        changed += row != before
    return changed


def apply_known_corrections(
    events: Iterable[dict], *, include_missing_verified: bool = False
) -> tuple[list[dict], dict]:
    source = [deepcopy(event) for event in events if isinstance(event, dict)]
    has_joint_christmas = any(_is_joint_christmas(event) for event in source)
    out: list[dict] = []
    report = {
        "hakataSpecialFixed": 0,
        "cutieWrongPiaBundleRemoved": 0,
        "cutieObsoletePiaRowsRemoved": 0,
        "cutieIgFixed": 0,
        "cutieHiroshimaPiaFixed": 0,
        "candyBirthdayFactsFilled": 0,
        "cutieUpgradeReceptionFixed": 0,
        "titleDeclaredUpgradeReceptionFixed": 0,
        "cutieSanoUpgradeReceptionFixed": 0,
        "cutieSanoScheduleTimeFixed": 0,
        "cutieSanoUpgradeOfferAdded": 0,
        "sweetShiraishiCentralFcFixed": 0,
        "piaResultNoticesAttached": 0,
        "sweetWinterUpgradeOffersFixed": 0,
        "sweetWinterUpgradeOffersAdded": 0,
        "sweetWinterTicketFactsFixed": 0,
        "sweetWinterPresaleOffersAdded": 0,
        "sweetWinterPresale2OffersAdded": 0,
        "sweetWinterIncompletePresaleRowsRemoved": 0,
        "candyOitaEplusLinkFixed": 0,
        "candyNiigataVenueFixed": 0,
        "candyTokyoGeneralSaleScheduleFixed": 0,
        "candyTokyoPresaleAdded": 0,
        "sweetestStoryPerformancesAdded": 0,
        "sweetestStoryDecemberOffersFixed": 0,
        "sweetestStoryDecemberDuplicatesRemoved": 0,
        "sweetestStoryDecemberPromoterOffersAdded": 0,
        "sweetestStoryDecemberWrongPartOffersRemoved": 0,
        "sweetestStoryDecemberSellerWindowsFixed": 0,
        "fruitsJoyFanclubLiveAdded": 0,
        "fruitsJoyFcOfferAdded": 0,
        "kawaiilabFcFreeLiveAdded": 0,
        "kawaiilabFcFreeLiveOffersUpdated": 0,
        "christmasPiaPresaleOffersAdded": 0,
        "staleChristmasRowsRemoved": 0,
        "fmAichiFixed": 0,
        "sweetFcSecondStartFixed": 0,
        "giftMultiVenueFixed": 0,
        "giftMoreStarAdded": 0,
        "moreStarSeventhFixed": 0,
        "moreStarDreamyOnlineTitleFixed": 0,
        "pollutedFruitsTicketSummaryRemoved": 0,
        "misclassifiedMerryKawaiiRetailRowsRemoved": 0,
        "kawacolleShizuokaRowsCollapsed": 0,
        "candyKyushuLawsonSalesUpserted": 0,
        "moreStarSeventhFcOfferAdded": 0,
        "moreStarEighthFcOfferAdded": 0,
        "candyOnlineRescheduleUpserted": 0,
        "moreStarDreamyRescheduleUpserted": 0,
        "disasterReliefConcertFixed": 0,
        "disasterReliefConcertRowsCollapsed": 0,
        "disasterReliefConcertWrongDayRowsRemoved": 0,
        "disasterReliefConcertGeneralSalesAdded": 0,
        "impossibleBirthdayYearRowsRemoved": 0,
        "candyOnline20261020RowsCollapsed": 0,
        "sweetOnline20261023RowsCollapsed": 0,
        "sweetEbichu20261116RowsCollapsed": 0,
        "semanticTicketDuplicatesRemoved": 0,
        "semanticTicketDuplicateIds": [],
        "cutiePacificoFcLotteryFixed": 0,
        "sweetIdolHalloweenSaleFixed": 0,
        "sweetIdolHalloweenSaleAdded": 0,
        "moreStarPacificoHmvOfferAdded": 0,
        "cutieMorePacificoRowsCollapsed": 0,
        "candyAichiSameDayOfferFixed": 0,
        "candyAichiSameDayOfferAdded": 0,
        "candyFukuokaSameDayOfferFixed": 0,
        "candyFukuokaSameDayOfferAdded": 0,
        "candyTokyoGoodsReservationsUpserted": 0,
        "cutieFukuokaDoorExchangeOffersAdded": 0,
        "itakuraOfficialResaleFixed": 0,
        "cutieAsiaTourPerformancesAdded": 0,
        "cutieGenerationsRowsCollapsed": 0,
    }

    for event in source:
        # This withdrawn detail returned the artist homepage, where adjacent
        # merchandise and live cards were read as a single ticket article.
        if (event.get("group") == "FRUITS ZIPPER"
                and _day(event) == "2027-01-16"
                and event.get("sourceChannel") == "official-continuous"
                and event.get("url") == "https://fruitszipper.asobisystem.com/news/detail/99831"
                and event.get("ticketType") == "チケット受付"
                and event.get("applyEnd") == "2027-01-03"):
            report["withdrawnFruitsNewYearOfferRemoved"] = report.get("withdrawnFruitsNewYearOfferRemoved", 0) + 1
            continue
        # Check the offer's own source, not supporting links on real offers.
        if any(event.get(field) in MERRY_KAWAII_RETAIL_ARTICLES
               for field in ("url", "applicationWindowSource")):
            report["misclassifiedMerryKawaiiRetailRowsRemoved"] += 1
            continue
        if _is_invalid_disaster_relief_day2_target_row(event):
            report["disasterReliefConcertWrongDayRowsRemoved"] += 1
            continue
        if _is_polluted_fruits_ticket_summary(event):
            report["pollutedFruitsTicketSummaryRemoved"] += 1
            continue
        if _has_impossible_birthday_year(event):
            report["impossibleBirthdayYearRowsRemoved"] += 1
            continue
        if _is_cutie_wrong_bundle(event):
            report["cutieWrongPiaBundleRemoved"] += 1
            continue
        if _is_cutie_obsolete_tour_sale(event):
            report["cutieObsoletePiaRowsRemoved"] += 1
            continue
        if _is_redundant_more_star_christmas(event, has_joint_christmas):
            report["staleChristmasRowsRemoved"] += 1
            continue

        current = repair_cutie_upgrade_reception(event)
        if current != event:
            report["cutieUpgradeReceptionFixed"] += 1
        if current.get("id") == CANDY_ONLINE_RESCHEDULE_ID:
            current = {
                **current,
                "title": CANDY_ONLINE_RESCHEDULE_TITLE,
                "eventTitle": CANDY_ONLINE_RESCHEDULE_TITLE,
                "url": CANDY_ONLINE_RESCHEDULE_BROADCAST,
                "urls": [CANDY_ONLINE_RESCHEDULE_BROADCAST, CANDY_ONLINE_RESCHEDULE_BROADCAST_NOTICE,
                         CANDY_ONLINE_RESCHEDULE_ABSENCE],
                "rescheduleOriginalNotice": CANDY_ONLINE_RESCHEDULE_NEWS,
            }
            if "displayTitle" in current:
                current["displayTitle"] = CANDY_ONLINE_RESCHEDULE_TITLE
        # Do not offer the November show page as the source for the December
        # makeup stream. The artist's launch post links to the exact broadcast.
        if current.get("id") == MORE_STAR_DREAMY_RESCHEDULE_ID:
            current = {
                **current,
                "url": MORE_STAR_DREAMY_BROADCAST_NOTICE,
                "urls": [MORE_STAR_DREAMY_BROADCAST_NOTICE],
            }
        before_dreamy_title = current
        current = _repair_more_star_dreamy_online_title(current)
        if current != before_dreamy_title:
            report["moreStarDreamyOnlineTitleFixed"] += 1
        before_title_upgrade = current
        current = repair_candy_fourth_annual_presale(current)
        current = repair_title_declared_upgrade_reception(current)
        if current != before_title_upgrade:
            report["titleDeclaredUpgradeReceptionFixed"] += 1
        before_sano_upgrade = current
        current = repair_cutie_sano_upgrade_reception(current)
        if current != before_sano_upgrade:
            report["cutieSanoUpgradeReceptionFixed"] += 1
        before_sano_schedule = current
        current = repair_cutie_sano_schedule_time(current)
        if current != before_sano_schedule:
            report["cutieSanoScheduleTimeFixed"] += 1
        before_central_fc = current
        current = repair_sweet_shiraishi_central_fc(current)
        if current != before_central_fc:
            report["sweetShiraishiCentralFcFixed"] += 1
        before_result_notice = current
        current = repair_pia_result_notice(current)
        if current != before_result_notice:
            report["piaResultNoticesAttached"] += 1
        before_pacifico = current
        current = repair_cutie_pacifico_fc_lottery(current)
        if current != before_pacifico:
            report["cutiePacificoFcLotteryFixed"] += 1
        before_oita = current
        current = repair_candy_oita_eplus_link(current, current.get("group"), _day(current), current.get("startTime"))
        if current != before_oita:
            report["candyOitaEplusLinkFixed"] += 1
        before_niigata = current
        current = repair_candy_niigata_venue(current)
        if current != before_niigata:
            report["candyNiigataVenueFixed"] += 1
        before_birthday = current
        current = _repair_candy_birthday_facts(current)
        if current != before_birthday:
            report["candyBirthdayFactsFilled"] += 1
        before_hiroshima = current
        current = _repair_cutie_hiroshima_pia(current)
        if current != before_hiroshima:
            report["cutieHiroshimaPiaFixed"] += 1
        if _is_hakata_special(current):
            current = _repair_hakata(current)
            report["hakataSpecialFixed"] += 1
        if _is_cutie_ig_offer(current):
            current = _repair_cutie_ig(current)
            report["cutieIgFixed"] += 1

        before_fm = (current.get("startTime"), current.get("eventScope"))
        current = _repair_fm_aichi(current)
        if (current.get("startTime"), current.get("eventScope")) != before_fm:
            report["fmAichiFixed"] += 1

        before_start = current.get("applyStart")
        current = _repair_sweet_second_fc(current)
        if current.get("applyStart") != before_start:
            report["sweetFcSecondStartFixed"] += 1

        before_idol_halloween = current
        current = _repair_sweet_idol_halloween_sale(current)
        if current != before_idol_halloween:
            report["sweetIdolHalloweenSaleFixed"] += 1

        before_candy_aichi_same_day = current
        current = _repair_candy_aichi_same_day_sale(current)
        if current != before_candy_aichi_same_day:
            report["candyAichiSameDayOfferFixed"] += 1

        before_candy_fukuoka_same_day = current
        current = _repair_candy_fukuoka_same_day_sale(current)
        if current != before_candy_fukuoka_same_day:
            report["candyFukuokaSameDayOfferFixed"] += 1

        before_more_star_seventh = (
            current.get("eventDate"),
            tuple(current.get("eventDates") or []),
            current.get("officialScheduleUrl"),
        )
        current = _repair_more_star_seventh(current)
        if (
            current.get("eventDate"),
            tuple(current.get("eventDates") or []),
            current.get("officialScheduleUrl"),
        ) != before_more_star_seventh:
            report["moreStarSeventhFixed"] += 1

        before_disaster_relief = current
        current = _repair_disaster_relief_concert(current)
        if current != before_disaster_relief:
            report["disasterReliefConcertFixed"] += 1

        before_venue = (current.get("venue"), tuple(current.get("venueLocations") or []))
        current = _repair_gift_multi_venue(current)
        if (current.get("venue"), tuple(current.get("venueLocations") or [])) != before_venue:
            report["giftMultiVenueFixed"] += 1

        # The original group article and the newer KAWAII LAB. board article
        # describe the same official resale window.  Canonicalize both source
        # rows so semantic deduplication can preserve every citation once.
        before_itakura_resale = current
        if (
            current.get("group") == "CUTIE STREET"
            and _day(current) == "2026-11-11"
            and "板倉可奈" in str(current.get("title") or current.get("eventTitle") or "")
            and "リセール" in str(current.get("ticketType") or "")
            and current.get("applyStart") == "2026-11-09T10:00"
            and current.get("applyEnd") == "2026-11-10T23:59"
        ):
            current = deepcopy(current)
            current.update({
                "ticketType": "公式リセール",
                "ticketProvider": "resale",
                "url": "https://kawaiilab.asobisystem.com/news/detail/95013",
                "sourceType": "resale-official",
                "primarySource": "official",
                "sourceChannel": "kawaii-lab-resale",
                "applicationWindowVerified": True,
                "applicationWindowSource": "https://kawaiilab.asobisystem.com/news/detail/95013",
                "deadlineVerified": True,
                "deadlineSource": "https://kawaiilab.asobisystem.com/news/detail/95013",
            })
            current["urls"] = list(dict.fromkeys([
                "https://kawaiilab.asobisystem.com/news/detail/95013",
                *_urls(before_itakura_resale),
            ]))
        if current != before_itakura_resale:
            report["itakuraOfficialResaleFixed"] += 1

        out.append(current)

    # The group FC and the umbrella KAWAII LAB. FC published separate
    # reception windows for the same 7th STAR performance.  The umbrella
    # article is still parsed by official discovery, but an expired-offer
    # cleanup can remove that row before release preparation.  Recreate only
    # the missing, independently sourced reception; do not merge it into the
    # earlier MORE STAR FC window.
    has_more_star_seventh = any(
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_7TH_DAY
        and "単独ライブ 7th STAR" in str(event.get("title") or event.get("eventTitle") or "")
        for event in out
    )
    has_more_star_seventh_fc = any(
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_7TH_DAY
        and event.get("applyStart") == "2026-10-17T18:00"
        and event.get("applyEnd") == "2026-10-25T23:59"
        and MORE_STAR_7TH_FC in _urls(event)
        for event in out
    )
    if has_more_star_seventh and not has_more_star_seventh_fc:
        title = "MORE STAR 単独ライブ 7th STAR"
        venue = "東京都 ヒューリックホール東京"
        out.append({
            "id": "known-more-star-7th-kawaii-lab-fc-20261125",
            "group": "MORE STAR",
            "title": title,
            "eventTitle": title,
            "eventDate": MORE_STAR_7TH_DAY,
            "eventEndDate": MORE_STAR_7TH_DAY,
            "eventDates": [MORE_STAR_7TH_DAY],
            "eventCount": 1,
            "venue": venue,
            "openTime": "17:00",
            "startTime": "18:00",
            "schedule": [{
                "date": MORE_STAR_7TH_DAY,
                "venue": venue,
                "openTime": "17:00",
                "startTime": "18:00",
            }],
            "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2026-10-17T18:00",
            "applyEnd": "2026-10-25T23:59",
            "applicationWindowVerified": True,
            "applicationWindowSource": MORE_STAR_7TH_FC,
            "deadlineVerified": True,
            "deadlineSource": MORE_STAR_7TH_FC,
            "url": MORE_STAR_7TH_FC,
            "urls": [MORE_STAR_7TH_FC, MORE_STAR_7TH_NEWS, MORE_STAR_7TH_SCHEDULE],
            "primarySource": "official",
            "sourceType": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-10-17",
            "eventScope": "kawaii-lab",
        })
        report["moreStarSeventhFcOfferAdded"] += 1

    # MORE STAR and the umbrella KAWAII LAB. FC announced independent
    # receptions for the same 8th STAR performance.  Preserve the later
    # umbrella-FC window as its own offer so an older group-FC row cannot
    # suppress it during semantic deduplication or a lagging collector run.
    has_more_star_eighth = any(
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_8TH_DAY
        and "単独ライブ 8th STAR" in str(event.get("title") or event.get("eventTitle") or "")
        for event in out
    )
    has_more_star_eighth_fc = any(
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_8TH_DAY
        and event.get("applyStart") == "2026-12-02T18:00"
        and event.get("applyEnd") == "2026-12-06T23:59"
        and MORE_STAR_8TH_FC in _urls(event)
        for event in out
    )
    if has_more_star_eighth and not has_more_star_eighth_fc:
        title = "MORE STAR 単独ライブ 8th STAR 〜きらきらクリスマス会☆〜"
        venue = "東京都 ヒューリックホール東京"
        out.append({
            "id": "known-more-star-8th-kawaii-lab-fc-20261222",
            "group": "MORE STAR",
            "title": title,
            "eventTitle": title,
            "eventDate": MORE_STAR_8TH_DAY,
            "eventEndDate": MORE_STAR_8TH_DAY,
            "eventDates": [MORE_STAR_8TH_DAY],
            "eventCount": 1,
            "venue": venue,
            "openTime": "17:00",
            "startTime": "18:00",
            "schedule": [{
                "date": MORE_STAR_8TH_DAY,
                "venue": venue,
                "openTime": "17:00",
                "startTime": "18:00",
            }],
            "ticketType": "KAWAII LAB. FC先行",
            "applyStart": "2026-12-02T18:00",
            "applyEnd": "2026-12-06T23:59",
            "applicationWindowVerified": True,
            "applicationWindowSource": MORE_STAR_8TH_FC,
            "deadlineVerified": True,
            "deadlineSource": MORE_STAR_8TH_FC,
            "url": MORE_STAR_8TH_FC,
            "urls": [MORE_STAR_8TH_FC, MORE_STAR_8TH_NEWS],
            "primarySource": "official",
            "sourceType": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-12-02",
            "eventScope": "kawaii-lab",
        })
        report["moreStarEighthFcOfferAdded"] += 1

    # The 11/14 CANDY TUNE online benefit event was officially rescheduled for
    # 12/7 at 18:00 for two named members.  This is not a new sale, so publish
    # it as a schedule-only correction and never invent an application window.
    # Limit the standalone recovery to a full production calendar; partial
    # collector snapshots and unit-test fixtures must not gain unrelated rows.
    has_full_calendar = len(out) >= 50 and {
        "FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"
    }.issubset({str(event.get("group") or "") for event in out})
    reschedule_matches = [
        event for event in out
        if event.get("group") == "CANDY TUNE"
        and _day(event) == CANDY_ONLINE_RESCHEDULE_DAY
        and (
            CANDY_ONLINE_RESCHEDULE_NEWS in _urls(event)
            or "オンライン特典会 振替" in str(event.get("title") or event.get("eventTitle") or "")
        )
    ]
    if has_full_calendar and not reschedule_matches:
        out.append({
            "id": CANDY_ONLINE_RESCHEDULE_ID,
            "group": "CANDY TUNE",
            "title": CANDY_ONLINE_RESCHEDULE_TITLE,
            "eventTitle": CANDY_ONLINE_RESCHEDULE_TITLE,
            "eventDate": CANDY_ONLINE_RESCHEDULE_DAY,
            "eventEndDate": CANDY_ONLINE_RESCHEDULE_DAY,
            "eventDates": [CANDY_ONLINE_RESCHEDULE_DAY],
            "eventCount": 1,
            "venue": "オンライン",
            "startTime": "18:00",
            "eventCategory": "online-benefit",
            "ticketType": "振替実施（既存購入者対象）",
            "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
            "url": CANDY_ONLINE_RESCHEDULE_BROADCAST,
            "urls": [CANDY_ONLINE_RESCHEDULE_BROADCAST, CANDY_ONLINE_RESCHEDULE_BROADCAST_NOTICE,
                         CANDY_ONLINE_RESCHEDULE_ABSENCE],
            "rescheduleOriginalNotice": CANDY_ONLINE_RESCHEDULE_NEWS,
            "primarySource": "official",
            "sourceType": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-12-02",
            "eventScope": "kawaii-lab",
        })
        report["candyOnlineRescheduleUpserted"] += 1

    # The seller's November pages still describe the original rounds. The
    # official artist's December 5 notice confirms Morita's makeup stream only.
    if has_full_calendar and not any(
        event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_DREAMY_RESCHEDULE_DAY
        and (
            bool({MORE_STAR_DREAMY_RESCHEDULE_NOTICE, MORE_STAR_DREAMY_BROADCAST_NOTICE} & set(_urls(event)))
            or (
                "森田あみ" in str(event.get("eventTitle") or event.get("title") or "")
                and "振替" in str(event.get("eventTitle") or event.get("title") or "")
            )
        )
        for event in out
    ):
        title = "MORE STAR Dreamy衣装 オンライン特典会 振替配信（森田あみ）"
        out.append({
            "id": MORE_STAR_DREAMY_RESCHEDULE_ID,
            "group": "MORE STAR",
            "title": title,
            "eventTitle": title,
            "eventDate": MORE_STAR_DREAMY_RESCHEDULE_DAY,
            "eventEndDate": MORE_STAR_DREAMY_RESCHEDULE_DAY,
            "eventDates": [MORE_STAR_DREAMY_RESCHEDULE_DAY],
            "eventCount": 1,
            "venue": "オンライン",
            "startTime": "14:00",
            "eventCategory": "online-benefit",
            "ticketType": "振替配信（新規受付なし）",
            "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
            "url": MORE_STAR_DREAMY_BROADCAST_NOTICE,
            "urls": [MORE_STAR_DREAMY_BROADCAST_NOTICE],
            "primarySource": "official",
            "sourceType": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-12-05",
            "eventScope": "kawaii-lab",
        })
        report["moreStarDreamyRescheduleUpserted"] += 1

    has_sweet_idol_halloween_sale = any(
        event.get("id") == "known-sweet-idol-halloween-20261030-general"
        or SWEET_IDOL_HALLOWEEN_TICKET in _urls(event)
        for event in out
    )
    if not has_sweet_idol_halloween_sale:
        schedule_event = next((
            event for event in out
            if event.get("group") == "SWEET STEADY"
            and _day(event) == SWEET_IDOL_HALLOWEEN_DAY
            and (
                SWEET_IDOL_HALLOWEEN_SCHEDULE in _urls(event)
                or "IDOL HALLOWEEN JAPAN 2026" in str(event.get("eventTitle") or event.get("title") or "")
            )
        ), None)
        if schedule_event is not None:
            out.append(_build_sweet_idol_halloween_sale(schedule_event))
            report["sweetIdolHalloweenSaleAdded"] += 1

    has_more_star_pacifico_hmv = any(
        MORE_STAR_PACIFICO_HMV in _urls(event)
        and event.get("group") == "MORE STAR"
        and _day(event) == MORE_STAR_PACIFICO_DAY
        for event in out
    )
    if not has_more_star_pacifico_hmv:
        schedule_event = next((
            event for event in out
            if event.get("group") == "MORE STAR"
            and _day(event) == MORE_STAR_PACIFICO_DAY
            and MORE_STAR_PACIFICO_SCHEDULE in _urls(event)
        ), None)
        if schedule_event is not None:
            out.append(_build_more_star_pacifico_hmv_sale(schedule_event))
            report["moreStarPacificoHmvOfferAdded"] += 1

    has_candy_aichi_same_day = any(
        CANDY_AICHI_SAME_DAY_NEWS in _urls(event)
        and event.get("group") == "CANDY TUNE"
        and _day(event) == "2026-10-27"
        for event in out
    )
    if not has_candy_aichi_same_day:
        schedule_event = next((
            event for event in out
            if event.get("group") == "CANDY TUNE"
            and (
                CANDY_AICHI_SCHEDULE in _urls(event)
                or any(str(row.get("date") or "")[:10] == "2026-10-27"
                       and "愛知県芸術劇場" in str(row.get("venue") or "")
                       for row in event.get("schedule") or [] if isinstance(row, dict))
            )
        ), None)
        if schedule_event is not None:
            out.append(_build_candy_aichi_same_day_sale(schedule_event))
            report["candyAichiSameDayOfferAdded"] += 1

    has_candy_fukuoka_same_day = any(
        CANDY_FUKUOKA_SAME_DAY_NEWS in _urls(event)
        and event.get("group") == "CANDY TUNE"
        and _day(event) == "2026-11-30"
        for event in out
    )
    if not has_candy_fukuoka_same_day:
        schedule_event = next((
            event for event in out
            if event.get("group") == "CANDY TUNE"
            and (
                CANDY_FUKUOKA_SCHEDULE in _urls(event)
                or (
                    _day(event) == "2026-11-30"
                    and "福岡サンパレス" in str(event.get("venue") or "")
                )
                or any(
                    str(row.get("date") or "")[:10] == "2026-11-30"
                    and "福岡サンパレス" in str(row.get("venue") or "")
                    for row in event.get("schedule") or [] if isinstance(row, dict)
                )
            )
        ), None)
        if schedule_event is not None:
            out.append(_build_candy_fukuoka_same_day_sale(schedule_event))
            report["candyFukuokaSameDayOfferAdded"] += 1

    for day, details in CUTIE_FUKUOKA_DAYS.items():
        has_door_exchange = any(
            event.get("group") == "CUTIE STREET"
            and _day(event) == day
            and event.get("ticketType") == "当日引換券"
            and CUTIE_FUKUOKA_TOUR in _urls(event)
            for event in out
        )
        if has_door_exchange:
            continue
        schedule_event = next((
            event for event in out
            if event.get("group") == "CUTIE STREET"
            and (
                (details["schedule"] in _urls(event) and (_day(event) == day or day in (event.get("eventDates") or [])))
                or (_day(event) == day and "マリンメッセ福岡" in str(event.get("venue") or ""))
                or any(
                    str(row.get("date") or "")[:10] == day
                    and "マリンメッセ福岡" in str(row.get("venue") or "")
                    for row in event.get("schedule") or [] if isinstance(row, dict)
                )
            )
        ), None)
        if schedule_event is not None:
            out.append(_build_cutie_fukuoka_door_exchange_sale(schedule_event, day))
            report["cutieFukuokaDoorExchangeOffersAdded"] += 1

    # Official NEWS 96557 (rechecked 2026-11-23) publishes two distinct
    # December 26 recordings and one verified FC window for both.  The group
    # SCHEDULE supplies the first performance while the NEWS collector can
    # arrive as the second, so enforce both identities after every source
    # merge instead of allowing the common date/title to hide one reception.
    december_day = "2026-12-26"
    december_venue = "お台場特設会場(フジテレビ湾岸スタジオ)"
    has_december_story_source = any(
        row.get("group") == "SWEET STEADY"
        and (
            SWEETEST_STORY_DECEMBER_NEWS in _urls(row)
            or SWEETEST_STORY_DECEMBER_SCHEDULE in _urls(row)
        )
        for row in out
    )
    # A collector row may retain a stale top-level time while its official
    # nested schedule carries the actual occurrence.  Use the single verified
    # nested time before assigning part identities.
    if has_december_story_source:
        for event in out:
            if (
                event.get("group") != "SWEET STEADY"
                or _day(event) != december_day
                or "SWEETEST STORY" not in str(
                    event.get("eventTitle") or event.get("title") or ""
                ).upper()
            ):
                continue
            schedule_starts = {
                str(item.get("startTime") or "")
                for item in (event.get("schedule") or [])
                if isinstance(item, dict)
                and str(item.get("date") or "")[:10] == december_day
                and str(item.get("startTime") or "") in SWEETEST_STORY_DECEMBER_PARTS
            }
            if len(schedule_starts) != 1:
                continue
            nested_start = next(iter(schedule_starts))
            if str(event.get("startTime") or "") == nested_start:
                continue
            event["startTime"] = nested_start
            event["openTime"] = SWEETEST_STORY_DECEMBER_PARTS[nested_start]["openTime"]
            report["sweetestStoryDecemberOffersFixed"] += 1

    for start, details in (SWEETEST_STORY_DECEMBER_PARTS.items() if has_december_story_source else ()):
        feature_url = (
            "https://sweetsteady.asobisystem.com/feature/"
            + details["feature"] + "?_normalbrowse_=1"
        )
        event = next((
            row for row in out
            if row.get("group") == "SWEET STEADY"
            and _day(row) == december_day
            and row.get("startTime") == start
            and "SWEETEST STORY" in str(row.get("eventTitle") or row.get("title") or "").upper()
        ), None)
        if event is None:
            event = {
                "id": f"known-sweetest-story-20261226-part{details['part']}",
                "group": "SWEET STEADY",
                "eventDate": december_day,
                "eventEndDate": december_day,
                "eventDates": [december_day],
                "eventCount": 1,
                "venue": december_venue,
                "sourceType": "official",
                "primarySource": "official",
                "sourceChannel": "known-official-correction",
                "sourcePublishedAt": "2026-11-20",
                "eventScope": "kawaii-lab",
            }
            out.append(event)

        title = f"SWEET STEADYのSWEETEST STORY 第{details['part']}部"
        before = deepcopy(event)
        # A schedule-only row can carry a stale ``applicationStatus: none``.
        # Once the verified NEWS window is attached it must be reclassified as
        # an offer by the performance-entity builder.
        event.pop("applicationStatus", None)
        event.pop("applicationDisplayMode", None)
        urls = list(dict.fromkeys([
            SWEETEST_STORY_DECEMBER_NEWS,
            SWEETEST_STORY_DECEMBER_SCHEDULE,
            feature_url,
            *_urls(event),
        ]))
        event.update({
            "title": title,
            "eventTitle": title,
            "eventDate": december_day,
            "eventEndDate": december_day,
            "eventDates": [december_day],
            "eventCount": 1,
            "venue": december_venue,
            "openTime": details["openTime"],
            "startTime": start,
            "schedule": [{
                "date": december_day,
                "venue": december_venue,
                "openTime": details["openTime"],
                "startTime": start,
            }],
            "url": SWEETEST_STORY_DECEMBER_NEWS,
            "urls": urls,
            "officialScheduleUrl": SWEETEST_STORY_DECEMBER_SCHEDULE,
            "sourceType": "auto",
            "sourceChannel": "official-continuous",
            "primarySource": "official",
            "sourcePublishedAt": "2026-11-20",
            "eventScope": "kawaii-lab",
            "ticketType": "SWEET STEADY FC先行",
            "applyStart": "2026-11-20T07:30",
            "applyEnd": "2026-11-23T23:59",
            "applicationWindowVerified": True,
            "deadlineVerified": True,
            "applicationWindowSource": SWEETEST_STORY_DECEMBER_NEWS,
            "deadlineSource": SWEETEST_STORY_DECEMBER_NEWS,
        })
        if event != before:
            report["sweetestStoryDecemberOffersFixed"] += 1

    # Keep one authoritative FC row per physical recording.  Separate parts
    # remain independent because the key includes the verified start time.
    if has_december_story_source:
        kept_by_start = {}
        deduped = []
        for event in out:
            is_story = (
                event.get("group") == "SWEET STEADY"
                and _day(event) == december_day
                and str(event.get("startTime") or "") in SWEETEST_STORY_DECEMBER_PARTS
                and "SWEETEST STORY" in str(
                    event.get("eventTitle") or event.get("title") or ""
                ).upper()
                and (
                    SWEETEST_STORY_DECEMBER_NEWS in _urls(event)
                    or SWEETEST_STORY_DECEMBER_SCHEDULE in _urls(event)
                )
                and str(event.get("ticketType") or "") == "SWEET STEADY FC先行"
            )
            if not is_story:
                deduped.append(event)
                continue
            start = str(event.get("startTime") or "")
            existing = kept_by_start.get(start)
            if existing is None:
                kept_by_start[start] = event
                deduped.append(event)
                continue
            existing["urls"] = list(dict.fromkeys([*_urls(existing), *_urls(event)]))
            existing["url"] = SWEETEST_STORY_DECEMBER_NEWS
            report["sweetestStoryDecemberDuplicatesRemoved"] += 1
        out = deduped
        # The FC notice supplied only the first round. The promoter publishes
        # two additional windows and links a separate LivePocket page per part.
        source = SWEETEST_STORY_DECEMBER_PROMOTER
        for start, event in kept_by_start.items():
            # Both purchase widgets were verified on 2026-12-11: the
            # second also closes at 16:00, despite the promoter's generic
            # "30 minutes after each start" copy. Use the configured seller window.
            part_suffix = {"15:30": "1st", "18:30": "2nd"}[start]
            url = f"https://livepocket.jp/e/sweetest_story_261226_{part_suffix}"
            other_suffix = "2nd" if part_suffix == "1st" else "1st"
            other_url = f"https://livepocket.jp/e/sweetest_story_261226_{other_suffix}"
            existing = list(event.get("offers") or [])
            # A release rebase may preserve a nested offer from a former row
            # that resolved to the other occurrence. Strip only the verified
            # other-part application URL before deduplicating this part.
            offers = [o for o in existing if not isinstance(o, dict) or o.get("url") != other_url]
            if len(offers) != len(existing):
                event["offers"] = offers
                report["sweetestStoryDecemberWrongPartOffersRemoved"] += len(existing) - len(offers)
            for key, label, begin, end, result in (
                ("presale", "オフィシャル先行（抽選）", "2026-11-28T10:00",
                 "2026-12-06T23:59", "2026-12-10T18:00"),
                ("general", "一般発売（先着）", "2026-12-12T10:00",
                 f"{december_day}T16:00", None),
            ):
                if key == "presale" and any(
                    isinstance(o, dict) and o.get("applyStart") == begin
                    and o.get("applyEnd") == end and url in _urls(o)
                    for o in offers
                ):
                    continue
                offer = {
                    "sourceRowId": f"sweetest-story-20261226-{part_suffix}-{key}",
                    "provider": "official", "ticketType": label, "url": url,
                    "urls": [url, source], "applyStart": begin, "applyEnd": end,
                    "applicationWindowVerified": True, "applicationWindowSource": source,
                    "deadlineVerified": True, "deadlineSource": source,
                    "sourceType": "official", "primarySource": "official",
                    "sourceChannel": "known-official-correction",
                }
                if result:
                    offer.update(resultDate=result, resultDateSource=source)
                if key == "general":
                    offer.update(applicationWindowSource=url, deadlineSource=url)
                    # Refresh a former inferred window after a release rebase,
                    # not add a conflicting second sale for this same part.
                    matches = [
                        i for i, item in enumerate(offers)
                        if isinstance(item, dict) and (
                            item.get("sourceRowId") == offer["sourceRowId"]
                            or (
                                item.get("applyStart") == begin
                                and "一般" in str(item.get("ticketType") or "")
                                and url in _urls(item)
                            )
                        )
                    ]
                    if matches:
                        if len(matches) > 1 or offers[matches[0]] != offer:
                            offers[matches[0]] = offer
                            for i in reversed(matches[1:]):
                                del offers[i]
                            event["offers"] = offers
                            report["sweetestStoryDecemberSellerWindowsFixed"] += 1
                        continue
                offers.append(offer)
                event["offers"] = offers
                report["sweetestStoryDecemberPromoterOffersAdded"] += 1

    # Official NEWS 92529 (rechecked 2026-10-20): the FC reception ended
    # October 18, not the November 15 performances. Preserve the two starts
    # separately and retain their expired reception as history.
    story_source = "https://sweetsteady.asobisystem.com/news/detail/92529"
    # Enforce identical scope and truthful occurrence times for the two
    # November 15 Fuji TV public recordings. Previously an inherited 18:00
    # schedule inside the 15:00 record hid the matinee from one view.
    for event in out:
        if (event.get("group") != "SWEET STEADY"
                or story_source not in _urls(event)
                or _day(event) != "2026-11-15"
                or "SWEETEST STORY" not in str(event.get("eventTitle") or event.get("title") or "").upper()):
            continue
        start = str(event.get("startTime") or "")
        times = {"15:00": "14:00", "18:00": "17:00"}
        if start not in times:
            continue
        event["openTime"] = times[start]
        event["eventScope"] = "external"   # Fuji TV program production
        event["eventScopeSourceUrl"] = "https://www.fujitv.co.jp/fujitv/news/20261129.html"
        event["schedule"] = [{
            "date": "2026-11-15", "venue": "東京都 お台場特設会場（フジテレビ湾岸スタジオ）",
            "openTime": times[start], "startTime": start,
        }]
        if str(event.get("ticketType") or "") in {
            "現在受付なし", "FC先行", "SWEET STEADY FC先行",
        }:
            # Both public-recording sessions had the same published FC lottery.
            # A sanitized/expired schedule-only source row must not erase
            # evidence of its historical reception.
            event["ticketType"] = "SWEET STEADY FC先行"
            event["applyStart"] = "2026-10-15T10:00"
            event["applyEnd"] = "2026-10-18T23:59"
            event["applicationWindowVerified"] = True
            event["deadlineVerified"] = True
            event["applicationWindowSource"] = story_source
            event["deadlineSource"] = story_source
    has_sweet_official = any(event.get("group") == "SWEET STEADY" and any(
        value.startswith("https://sweetsteady.asobisystem.com/") for value in _urls(event)
    ) for event in out)
    if has_sweet_official:
        for part, opened, start, feature in (
            (1, "14:00", "15:00", "1755de4497d5965084df7cdde9a129f9"),
            (2, "17:00", "18:00", "ac644c49488eda39a7f361d8bdffb681"),
        ):
            represented = any(event.get("group") == "SWEET STEADY"
                and story_source in _urls(event) and _day(event) == "2026-11-15"
                and (event.get("startTime") == start or any(
                    row.get("date") == "2026-11-15" and row.get("startTime") == start
                    for row in event.get("schedule") or [] if isinstance(row, dict)
                )) for event in out)
            if represented:
                continue
            title = "SWEET STEADYのSWEETEST STORY 第" + str(part) + "部"
            out.append({
                "id": "known-sweetest-story-20261115-part" + str(part),
                "group": "SWEET STEADY", "title": title, "eventTitle": title,
                "eventDate": "2026-11-15", "eventEndDate": "2026-11-15",
                "eventDates": ["2026-11-15"], "eventCount": 1,
                "venue": "東京都 お台場特設会場（フジテレビ湾岸スタジオ）",
                "openTime": opened, "startTime": start,
                "schedule": [{"date": "2026-11-15", "venue": "東京都 お台場特設会場（フジテレビ湾岸スタジオ）",
                              "openTime": opened, "startTime": start}],
                "url": story_source,
                "urls": [story_source, "https://sweetsteady.asobisystem.com/feature/" + feature + "?_normalbrowse_=1"],
                "primarySource": "official", "sourceType": "official",
                "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-10-13",
                # TV production is not proven KAWAII LAB.-hosted. Preserve
                # the conservative classification instead of widening default UI.
                "eventScope": "external",
                "eventScopeSourceUrl": "https://www.fujitv.co.jp/fujitv/news/20261129.html",
                "ticketType": "SWEET STEADY FC先行",
                "applyStart": "2026-10-15T10:00", "applyEnd": "2026-10-18T23:59",
                "applicationWindowVerified": True, "applicationWindowSource": story_source,
                "deadlineVerified": True, "deadlineSource": story_source,
            })
            report["sweetestStoryPerformancesAdded"] += 1

    # Official autumn-tour TICKET section, checked 2026-10-20: this is a
    # Tokyo-only presale, not the general sales for every tour occurrence.
    candy_tour = "https://candytune.asobisystem.com/feature/candytune_nationwide_tour2026"
    candy_tokyo_general_sale_urls = {
        "https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd=006",
        "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2669827",
    }
    candy_tokyo_general_sale_schedule = [
        {
            "date": "2026-12-08",
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "17:30",
            "startTime": "19:00",
        },
        {
            "date": "2026-12-09",
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "17:00",
            "startTime": "18:30",
        },
    ]
    # Pia retains the Tokyo general sale as one two-day row.  A single
    # top-level time on that row used to be copied to both dates when public
    # performances were expanded, producing a false second 12/9 performance.
    # Preserve the shared sale while attaching the official per-day times.
    for event in out:
        event_days = {str(day)[:10] for day in (event.get("eventDates") or [])}
        if not event_days:
            event_days = {
                str(event.get("eventDate") or "")[:10],
                str(event.get("eventEndDate") or "")[:10],
            }
        if not (
            event.get("group") == "CANDY TUNE"
            and event.get("ticketType") == "一般発売"
            and event_days == {"2026-12-08", "2026-12-09"}
            and candy_tokyo_general_sale_urls & set(_urls(event))
        ):
            continue
        if event.get("schedule") == candy_tokyo_general_sale_schedule:
            continue
        event["schedule"] = deepcopy(candy_tokyo_general_sale_schedule)
        event["venue"] = "東京都 東京ガーデンシアター"
        event["venues"] = ["東京都 東京ガーデンシアター"]
        event["openTime"] = "17:30"
        event["startTime"] = "19:00"
        report["candyTokyoGeneralSaleScheduleFixed"] += 1
    if any(event.get("group") == "CANDY TUNE" and candy_tour in _urls(event) for event in out):
        for day, opened, start in (("2026-12-08", "17:30", "19:00"),
                                   ("2026-12-09", "17:00", "18:30")):
            represented = any(event.get("group") == "CANDY TUNE"
                and _day(event) == day and event.get("applyStart") == "2026-10-17T12:00"
                and event.get("applyEnd") == "2026-10-22T23:59"
                and any(word in str(event.get("ticketType") or "")
                        for word in ("プリセール", "先着")) for event in out)
            if represented:
                continue
            title = "CANDY TUNE JAPAN TOUR 2026 - AUTUMN - CANDY CIRCUS"
            venue = "東京都 東京ガーデンシアター"
            out.append({
                "id": "known-candy-tokyo-presale-" + day.replace("-", ""),
                "group": "CANDY TUNE", "title": title, "eventTitle": title,
                "eventDate": day, "eventEndDate": day, "eventDates": [day], "eventCount": 1,
                "venue": venue, "openTime": opened, "startTime": start,
                "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
                "ticketType": "プリセール（先着先行）",
                "applyStart": "2026-10-17T12:00", "applyEnd": "2026-10-22T23:59",
                "applicationWindowVerified": True, "applicationWindowSource": candy_tour,
                "deadlineVerified": True, "deadlineSource": candy_tour,
                "url": candy_tour, "urls": [candy_tour], "primarySource": "official",
                "sourceType": "official", "sourceChannel": "known-official-correction",
                "eventScope": "kawaii-lab",
            })
            report["candyTokyoPresaleAdded"] += 1

    # The official feature page is the canonical source for this tour.  It
    # currently names the show "Snow Sparkle", closes the first FC lottery on
    # 2026-09-13 (not on the first performance date), and publishes one Pia
    # pre-reserve for all four performances.  Keep those facts here because a
    # date-only fallback in the page parser can otherwise turn the performance
    # date into a false application deadline.
    sweet_winter = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"
    sweet_winter_upgrade = "https://sweetsteady.asobisystem.com/news/detail/93491"
    sweet_winter_presale = "https://w.pia.jp/t/sweetsteady-winter2026/"
    sweet_winter_title = "SWEET STEADY JAPAN TOUR 2026 -WINTER- Snow Sparkle"
    sweet_winter_atsugi_venue = "神奈川県 厚木市文化会館 大ホール"
    if any(event.get("group") == "SWEET STEADY" and sweet_winter in _urls(event) for event in out):
        # A retained Pia fallback once represented the 2nd pre-reserve as one
        # multi-date row with no verified start.  Its first occurrence time was
        # then copied onto every date, creating a false 18:30 Aichi performance
        # beside the official 17:00 show.  Exact per-occurrence rows below
        # already preserve this same verified deadline, so discard only this
        # incomplete duplicate shape.
        before_incomplete_presale = len(out)
        out = [event for event in out if not (
            event.get("group") == "SWEET STEADY"
            and event.get("ticketType") == "プレリザーブ2次"
            and event.get("applyStart") in (None, "")
            and event.get("applyEnd") == "2026-11-15T23:59"
            and sweet_winter_presale in _urls(event)
            and len(event.get("eventDates") or []) > 1
        )]
        report["sweetWinterIncompletePresaleRowsRemoved"] += before_incomplete_presale - len(out)
        # Earlier backfills used the building name while the official
        # performance row includes its hall suffix.  They are the same
        # occurrence; keep the verified official venue spelling so the offer
        # joins that performance instead of creating a duplicate public card.
        for event in out:
            if not (event.get("group") == "SWEET STEADY" and sweet_winter in _urls(event)):
                continue
            venue = sweet_winter_atsugi_venue
            venue_changed = False
            ticket_changed = False
            if event.get("eventTitle") != sweet_winter_title:
                event["eventTitle"] = sweet_winter_title
                ticket_changed = True
            if (event.get("ticketType") == "SWEET STEADY FC先行"
                    and event.get("applyStart") == "2026-08-23T20:00"
                    and event.get("applyEnd") != "2026-09-13T23:59"):
                event["applyEnd"] = "2026-09-13T23:59"
                event["applicationWindowVerified"] = True
                event["deadlineVerified"] = True
                event["applicationWindowSource"] = sweet_winter
                event["deadlineSource"] = sweet_winter
                ticket_changed = True
            if (_day(event) == "2026-11-13"
                    and event.get("venue") == "神奈川県 厚木市文化会館"):
                event["venue"] = venue
                venue_changed = True
            for occurrence in event.get("schedule") or []:
                if (isinstance(occurrence, dict)
                        and str(occurrence.get("date") or "")[:10] == "2026-11-13"
                        and occurrence.get("venue") == "神奈川県 厚木市文化会館"):
                    occurrence["venue"] = venue
                    venue_changed = True
            if isinstance(event.get("venues"), list):
                normalized = [venue if value == "神奈川県 厚木市文化会館" else value
                              for value in event["venues"]]
                if normalized != event["venues"]:
                    event["venues"] = normalized
                    venue_changed = True
            if venue_changed:
                report["sweetWinterUpgradeOffersFixed"] += 1
            if venue_changed or ticket_changed:
                report["sweetWinterTicketFactsFixed"] += 1

        # The group and central resale notices list the performance date and
        # reception window, but omit the performance time.  A date-only row is
        # otherwise emitted as a second public performance beside the verified
        # tour occurrence.  Attach every official Snow Sparkle resale row to
        # the exact occurrence before semantic resale deduplication.
        sweet_winter_occurrences = {
            "2026-11-13": (sweet_winter_atsugi_venue, "17:30", "18:30"),
            "2026-12-03": ("大阪府 フェニーチェ堺 大ホール", "17:30", "18:30"),
            "2026-12-06": ("愛知県 Niterra日本特殊陶業市民会館フォレストホール", "16:00", "17:00"),
            "2026-12-18": ("東京都 SGC HALL ARIAKE", "17:00", "18:30"),
        }
        for event in out:
            day = _day(event)
            if not (
                event.get("group") == "SWEET STEADY"
                and "リセール" in str(event.get("ticketType") or "")
                and day in sweet_winter_occurrences
                and "Snow Sparkle" in str(event.get("title") or event.get("eventTitle") or "")
            ):
                continue
            venue, opened, start = sweet_winter_occurrences[day]
            changed = any((
                event.get("eventTitle") != sweet_winter_title,
                event.get("venue") != venue,
                event.get("openTime") != opened,
                event.get("startTime") != start,
                event.get("ticketProvider") != "resale",
                event.get("saleFamily") != "resale",
                event.get("schedule") != [{"date": day, "venue": venue,
                                           "openTime": opened, "startTime": start}],
            ))
            event.update({
                "eventTitle": sweet_winter_title,
                "venue": venue,
                "openTime": opened,
                "startTime": start,
                "ticketProvider": "resale",
                "saleFamily": "resale",
                "eventEndDate": day,
                "eventDates": [day],
                "eventCount": 1,
                "schedule": [{"date": day, "venue": venue,
                              "openTime": opened, "startTime": start}],
            })
            if changed:
                report["sweetWinterTicketFactsFixed"] += 1
        for day, venue, opened, start in (
            ("2026-11-13", sweet_winter_atsugi_venue, "17:30", "18:30"),
            ("2026-12-03", "大阪府 フェニーチェ堺 大ホール", "17:30", "18:30"),
            ("2026-12-06", "愛知県 Niterra日本特殊陶業市民会館フォレストホール", "16:00", "17:00"),
            ("2026-12-18", "東京都 SGC HALL ARIAKE", "17:00", "18:30"),
        ):
            represented = any(
                event.get("group") == "SWEET STEADY" and _day(event) == day
                and event.get("ticketType") == "アップグレード抽選"
                and event.get("applyStart") == "2026-10-23T18:00"
                and event.get("applyEnd") == "2026-10-26T23:59"
                for event in out
            )
            title = sweet_winter_title
            if not represented:
                out.append({
                "id": "known-sweet-winter-upgrade-" + day.replace("-", ""),
                "group": "SWEET STEADY", "title": title, "eventTitle": title,
                "eventDate": day, "eventEndDate": day, "eventDates": [day], "eventCount": 1,
                "venue": venue, "openTime": opened, "startTime": start,
                "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
                "ticketType": "アップグレード抽選",
                "applyStart": "2026-10-23T18:00", "applyEnd": "2026-10-26T23:59",
                "applicationWindowVerified": True, "applicationWindowSource": sweet_winter,
                "deadlineVerified": True, "deadlineSource": sweet_winter,
                "url": sweet_winter, "urls": [sweet_winter, sweet_winter_upgrade],
                "primarySource": "official", "sourceType": "official",
                "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-10-23",
                "eventScope": "kawaii-lab",
                })
                report["sweetWinterUpgradeOffersAdded"] += 1

            represented_presale = any(
                event.get("group") == "SWEET STEADY" and _day(event) == day
                and event.get("ticketType") == "プレリザーブ"
                and event.get("applyStart") == "2026-10-25T12:00"
                and event.get("applyEnd") == "2026-10-28T23:59"
                for event in out
            )
            if not represented_presale:
                out.append({
                    "id": "known-sweet-winter-presale-" + day.replace("-", ""),
                    "group": "SWEET STEADY", "title": title, "eventTitle": title,
                    "eventDate": day, "eventEndDate": day, "eventDates": [day], "eventCount": 1,
                    "venue": venue, "openTime": opened, "startTime": start,
                    "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
                    "ticketType": "プレリザーブ", "ticketProvider": "pia",
                    "applyStart": "2026-10-25T12:00", "applyEnd": "2026-10-28T23:59",
                    "applicationWindowVerified": True, "applicationWindowSource": sweet_winter,
                    "deadlineVerified": True, "deadlineSource": sweet_winter,
                    "url": sweet_winter_presale, "urls": [sweet_winter_presale, sweet_winter],
                    "primarySource": "pia", "sourceType": "pia",
                    "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-10-25",
                    "eventScope": "kawaii-lab",
                })
                report["sweetWinterPresaleOffersAdded"] += 1

            represented_presale2 = any(
                event.get("group") == "SWEET STEADY" and _day(event) == day
                and event.get("ticketType") == "プレリザーブ2次"
                and event.get("applyStart") == "2026-11-07T11:00"
                and event.get("applyEnd") == "2026-11-15T23:59"
                for event in out
            )
            if not represented_presale2:
                out.append({
                    "id": "known-sweet-winter-presale2-" + day.replace("-", ""),
                    "group": "SWEET STEADY", "title": title, "eventTitle": title,
                    "eventDate": day, "eventEndDate": day, "eventDates": [day], "eventCount": 1,
                    "venue": venue, "openTime": opened, "startTime": start,
                    "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": start}],
                    "ticketType": "プレリザーブ2次", "ticketProvider": "pia",
                    "applyStart": "2026-11-07T11:00", "applyEnd": "2026-11-15T23:59",
                    "applicationWindowVerified": True, "applicationWindowSource": sweet_winter,
                    "deadlineVerified": True, "deadlineSource": sweet_winter,
                    "url": sweet_winter_presale, "urls": [sweet_winter_presale, sweet_winter],
                    "primarySource": "pia", "sourceType": "pia",
                    "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-11-07",
                    "eventScope": "kawaii-lab",
                })
                report["sweetWinterPresale2OffersAdded"] += 1

    gift_more_star = _missing_more_star_gift(out)
    if gift_more_star:
        out.append(gift_more_star)
        report["giftMoreStarAdded"] += 1

    # Official announcement 93201 gives one fixed occurrence but explicitly
    # says application details will follow. Do not invent an application band.
    joy_source = "https://fruitszipper.asobisystem.com/news/detail/93201"
    joy_title = "FRUITS ZIPPER FANCLUB LIVE -じょい！×３-"
    has_fruits_official = any(event.get("group") == "FRUITS ZIPPER" and any(
        value.startswith("https://fruitszipper.asobisystem.com/") for value in _urls(event)
    ) for event in out)
    if has_fruits_official and not any(event.get("group") == "FRUITS ZIPPER" and (
        joy_source in _urls(event)
        or (_day(event) == "2026-11-08" and "FANCLUB LIVE" in str(event.get("title") or "")
            and "じょい" in str(event.get("title") or ""))
    ) for event in out):
        out.append({
            "id": "known-fruits-joy-fanclub-live-20261108",
            "group": "FRUITS ZIPPER", "title": joy_title, "eventTitle": joy_title,
            "eventDate": "2026-11-08", "eventEndDate": "2026-11-08",
            "eventDates": ["2026-11-08"], "eventCount": 1,
            "venue": "東京都 東京ガーデンシアター", "openTime": "13:30", "startTime": "15:00",
            "schedule": [{"date": "2026-11-08", "venue": "東京都 東京ガーデンシアター",
                          "openTime": "13:30", "startTime": "15:00"}],
            "url": joy_source, "urls": [joy_source], "primarySource": "official",
            "sourceType": "official", "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-10-17", "eventScope": "kawaii-lab",
            "ticketType": "現在受付なし", "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
        })
        report["fruitsJoyFanclubLiveAdded"] = 1

    # NEWS 93670, checked 2026-10-24, starts the paid-FC member lottery for
    # the already known 11/8 performance.  The generic discovery parser can
    # read the application window but currently quarantines it because it
    # cannot bind the article's Japanese-formatted performance date safely.
    # Add an offer row only when the exact performance is represented; the
    # performance entity builder will merge it into that occurrence.
    joy_fc_source = "https://fruitszipper.asobisystem.com/news/detail/93670"
    has_joy_performance = any(
        event.get("group") == "FRUITS ZIPPER"
        and _day(event) == "2026-11-08"
        and "FANCLUB LIVE" in str(event.get("eventTitle") or event.get("title") or "")
        and "じょい" in str(event.get("eventTitle") or event.get("title") or "")
        for event in out
    )
    has_joy_fc_offer = any(
        event.get("group") == "FRUITS ZIPPER"
        and _day(event) == "2026-11-08"
        and event.get("applyStart") == "2026-10-24T12:00"
        and event.get("applyEnd") == "2026-10-27T23:59"
        and "FC" in str(event.get("ticketType") or "")
        for event in out
    )
    if has_joy_performance and not has_joy_fc_offer:
        out.append({
            "id": "known-fruits-joy-fc-offer-20261108",
            "group": "FRUITS ZIPPER", "title": joy_title, "eventTitle": joy_title,
            "eventDate": "2026-11-08", "eventEndDate": "2026-11-08",
            "eventDates": ["2026-11-08"], "eventCount": 1,
            "venue": "東京都 東京ガーデンシアター", "openTime": "13:30", "startTime": "15:00",
            "schedule": [{"date": "2026-11-08", "venue": "東京都 東京ガーデンシアター",
                          "openTime": "13:30", "startTime": "15:00"}],
            "ticketType": "FC先行",
            "applyStart": "2026-10-24T12:00", "applyEnd": "2026-10-27T23:59",
            "applicationWindowVerified": True, "applicationWindowSource": joy_fc_source,
            "deadlineVerified": True, "deadlineSource": joy_fc_source,
            "applicationStatus": "open", "applicationDisplayMode": "band",
            "url": joy_fc_source, "urls": [joy_source, joy_fc_source],
            "primarySource": "official", "sourceType": "official",
            "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-10-24",
            "eventScope": "kawaii-lab",
        })
        report["fruitsJoyFcOfferAdded"] = 1

    # NEWS 93573, checked 2026-10-26, opens the seat-upgrade lottery for the
    # already represented Sano birthday performance.  The official schedule
    # row has no ticket fields after refresh and the account portal is not a
    # browsable Pia listing, so retain the verified NEWS provenance explicitly.
    sano_upgrade_source = "https://cutiestreet.asobisystem.com/news/detail/93573"
    sano_upgrade_application = "https://ticket-account.pia.jp/pia/digipoke/list.do"
    has_sano_performance = any(
        event.get("group") == "CUTIE STREET"
        and _day(event) == "2026-11-26"
        and event.get("startTime") == "19:00"
        and "佐野愛花" in str(event.get("eventTitle") or event.get("title") or "")
        for event in out
    )
    has_sano_upgrade_offer = any(
        event.get("group") == "CUTIE STREET"
        and _day(event) == "2026-11-26"
        and event.get("startTime") == "19:00"
        and event.get("ticketType") == "アップグレード抽選"
        and event.get("applyStart") == "2026-10-26T12:00"
        and event.get("applyEnd") == "2026-10-29T23:59"
        for event in out
    )
    if has_sano_performance and not has_sano_upgrade_offer:
        sano_title = "CUTIE STREET 佐野愛花 生誕祭 2026"
        out.append({
            "id": "known-cutie-sano-upgrade-20261126",
            "group": "CUTIE STREET", "title": sano_title, "eventTitle": sano_title,
            "eventDate": "2026-11-26", "eventEndDate": "2026-11-26",
            "eventDates": ["2026-11-26"], "eventCount": 1,
            "venue": "東京都 SGCホール有明", "openTime": "17:30", "startTime": "19:00",
            "schedule": [{"date": "2026-11-26", "venue": "東京都 SGCホール有明",
                          "openTime": "17:30", "startTime": "19:00"}],
            "ticketType": "アップグレード抽選",
            "applyStart": "2026-10-26T12:00", "applyEnd": "2026-10-29T23:59",
            "applicationWindowVerified": True, "applicationWindowSource": sano_upgrade_source,
            "deadlineVerified": True, "deadlineSource": sano_upgrade_source,
            "applicationStatus": "open", "applicationDisplayMode": "band",
            "url": sano_upgrade_application,
            "urls": [sano_upgrade_application, sano_upgrade_source],
            "primarySource": "official", "sourceType": "official",
            "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-10-26",
            "discoverySourceUrl": sano_upgrade_source, "eventScope": "kawaii-lab",
        })
        report["cutieSanoUpgradeOfferAdded"] = 1


    # Verified 2026-10-24 official announcement.  A four-group FC show must
    # not disappear merely because each official group's news collector has not
    # discovered the newly published article yet.  Match by performance date
    # and title rather than collector-specific article IDs to stay idempotent.
    free_live_sources = [
        (
            "CANDY TUNE FC先行",
            "https://candytune.asobisystem.com/news/detail/93706",
            "https://candytune.asobisystem.com/feature/6eb8e3c96d6f97adcc18f9bebd263edc?_normalbrowse_=1",
        ),
        (
            "SWEET STEADY FC先行",
            "https://sweetsteady.asobisystem.com/news/detail/93708",
            "https://sweetsteady.asobisystem.com/feature/7b23f21ed498eb6e114982bddcb80be0?_normalbrowse_=1",
        ),
        (
            "CUTIE STREET FC先行",
            "https://cutiestreet.asobisystem.com/news/detail/93709",
            "https://cutiestreet.asobisystem.com/feature/b0da2ae3d091956d61d96b98551c772a?_normalbrowse_=1",
        ),
        (
            "MORE STAR FC先行",
            "https://morestar.asobisystem.com/news/detail/93710",
            "https://morestar.asobisystem.com/feature/4887f2d087c4dd1ed6a0f466e46d1b56?_normalbrowse_=1",
        ),
        (
            "KAWAII LAB. FC先行",
            "https://kawaiilab.asobisystem.com/news/detail/93695",
            "https://kawaiilab.asobisystem.com/feature/952c3d505aa47ae5719a9a05de62fff8?_normalbrowse_=1",
        ),
    ]
    free_live_source = free_live_sources[-1][1]
    free_live_urls = list(dict.fromkeys(
        value for _, article, application in free_live_sources
        for value in (article, application)
    ))
    free_live_offers = [
        {
            "sourceRowId": "known-kawaiilab-fc-free-live-20261106-" + label.lower().replace(" ", "-"),
            "provider": "official",
            "ticketType": label,
            "url": application,
            "urls": [application, article],
            "applyStart": "2026-10-24T12:00",
            "applyEnd": "2026-10-26T23:59",
            "applicationWindowVerified": True,
            "applicationWindowSource": article,
            "deadlineVerified": True,
            "deadlineSource": article,
            "applicationStatus": "open",
            "sourceType": "official",
            "primarySource": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-10-24",
        }
        for label, article, application in free_live_sources
    ]
    free_live_title = "KAWAII LAB. ファンクラブ限定フリーライブ"
    free_live_day = "2026-11-06"
    # Run this site-wide backfill only on a complete multi-group calendar.
    # Unit tests and partial collector snapshots must remain untouched.
    has_all_participants = {"CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"}.issubset(
        {str(event.get("group") or "") for event in out}
    )
    # Canonicalize every exact acquisition row, including the abbreviated
    # central official-schedule row.  Updating only the first NEWS-derived row
    # lets later schedule rendering select "KAWAII LAB." again.
    for event in out:
        event_days = {str(event.get("eventDate") or "")[:10], *(
            str(day)[:10] for day in (event.get("eventDates") or [])
        )}
        title = str(event.get("eventTitle") or event.get("title") or "")
        if (
            free_live_day in event_days
            and str(event.get("group") or "") in {"KAWAII LAB.", "KAWAII LAB.合同"}
            and "東京ガーデンシアター" in str(event.get("venue") or "")
            and (
                "ファンクラブ限定フリーライブ" in title
                or any(url.startswith("https://kawaiilab.asobisystem.com/") for url in _urls(event))
            )
        ):
            event["group"] = "KAWAII LAB.合同"
            event["title"] = free_live_title
            event["eventTitle"] = free_live_title

    free_live_matches = [event for event in out if
        free_live_day in {str(event.get("eventDate") or "")[:10], *(
            str(day)[:10] for day in (event.get("eventDates") or [])
        )}
        and "ファンクラブ限定フリーライブ" in str(
            event.get("eventTitle") or event.get("title") or ""
        )
    ]
    if has_all_participants and not free_live_matches:
        free_live_matches = [{
            "id": "known-kawaiilab-fc-free-live-20261106",
            "group": "KAWAII LAB.合同",
            "participants": ["CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"],
            "title": free_live_title,
            "eventTitle": free_live_title,
            "eventDate": free_live_day,
            "eventEndDate": free_live_day,
            "eventDates": [free_live_day],
            "eventCount": 1,
            "venue": "東京都 東京ガーデンシアター",
            "openTime": "16:30",
            "startTime": "18:00",
            "schedule": [{"date": free_live_day,
                          "venue": "東京都 東京ガーデンシアター",
                          "openTime": "16:30", "startTime": "18:00"}],
            "url": free_live_source,
            "urls": free_live_urls,
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "sourceType": "official",
            "primarySource": "official",
            "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-10-24",
            "eventScope": "kawaii-lab",
        }]
        out.extend(free_live_matches)
        report["kawaiilabFcFreeLiveAdded"] = 1

    if has_all_participants and free_live_matches:
        target = free_live_matches[0]
        before = deepcopy(target)
        target.update({
            "group": "KAWAII LAB.合同",
            "participants": ["CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"],
            "title": free_live_title,
            "eventTitle": free_live_title,
            "url": free_live_source,
            "urls": free_live_urls,
            "ticketType": "現在受付なし",
            "applicationStatus": "none",
            "applicationDisplayMode": "offers",
            "offers": deepcopy(free_live_offers),
            "primarySource": "official",
            "eventScope": "kawaii-lab",
        })
        for field in (
            "applyStart", "applyEnd", "applicationWindowVerified", "applicationWindowSource",
            "deadlineVerified", "deadlineSource",
        ):
            target.pop(field, None)
        if target != before and report["kawaiilabFcFreeLiveAdded"] == 0:
            report["kawaiilabFcFreeLiveOffersUpdated"] = 1


    # Ticket Pia uses a distinct lot page for every presale phase under the
    # same event page.  Keep every verified phase (rather than treating the
    # shared event as one reception), and attach it to both physical
    # performances.  This is intentionally independent from the older FC
    # article so a lagging ticket collector cannot hide a newly opened phase.
    christmas_offers = [
        {
            "sourceRowId": "known-kawaiilab-christmas-pia-presale3-2026",
            "provider": "pia",
            "ticketProvider": "pia",
            "ticketType": "プレリザーブ3次",
            "url": CHRISTMAS_SESSION_PIA_PRESALE3,
            "urls": [CHRISTMAS_SESSION_PIA_PRESALE3, CHRISTMAS_SESSION_OFFICIAL],
            "applyStart": "2026-10-21T18:00",
            "applyEnd": "2026-10-25T23:59",
            "resultDate": "2026-10-29T18:00",
            "applicationWindowVerified": True,
            "applicationWindowSource": CHRISTMAS_SESSION_PIA_PRESALE3,
            "deadlineVerified": True,
            "deadlineSource": CHRISTMAS_SESSION_PIA_PRESALE3,
            "resultDateSource": CHRISTMAS_SESSION_PIA_PRESALE3,
            "applicationStatus": "ended",
            "sourceType": "pia",
            "primarySource": "pia",
            "sourceChannel": "known-official-correction",
        },
        {
            "sourceRowId": "known-kawaiilab-christmas-pia-presale4-2026",
            "provider": "pia",
            "ticketProvider": "pia",
            "ticketType": "プレリザーブ4次",
            "url": CHRISTMAS_SESSION_PIA_PRESALE4,
            "urls": [CHRISTMAS_SESSION_PIA_PRESALE4, CHRISTMAS_SESSION_OFFICIAL],
            "applyStart": "2026-11-28T12:00",
            "applyEnd": "2026-12-02T23:59",
            "resultDate": "2026-12-05T18:00",
            "applicationWindowVerified": True,
            "applicationWindowSource": CHRISTMAS_SESSION_PIA_PRESALE4,
            "deadlineVerified": True,
            "deadlineSource": CHRISTMAS_SESSION_PIA_PRESALE4,
            "resultDateSource": CHRISTMAS_SESSION_PIA_PRESALE4,
            "applicationStatus": "open",
            "sourceType": "pia",
            "primarySource": "pia",
            "sourceChannel": "known-official-correction",
        },
    ]
    for event in out:
        title = str(event.get("eventTitle") or event.get("title") or "")
        event_days = {str(event.get("eventDate") or "")[:10], *(
            str(day)[:10] for day in (event.get("eventDates") or [])
        )}
        if not (
            event.get("group") == "KAWAII LAB.合同"
            and event.get("applicationDisplayMode") != "notice-only"
            and "Christmas SESSION 2026" in title
            and event_days & CHRISTMAS_SESSION_DAYS
        ):
            continue
        offers = [deepcopy(offer) for offer in (event.get("offers") or []) if isinstance(offer, dict)]
        existing_by_id = {offer.get("sourceRowId"): offer for offer in offers}
        added = []
        updated = False
        for verified_offer in christmas_offers:
            existing = existing_by_id.get(verified_offer["sourceRowId"])
            if existing is None:
                added.append(verified_offer)
                continue
            if any(existing.get(key) != value for key, value in verified_offer.items()):
                existing.update(deepcopy(verified_offer))
                updated = True
        if not added and not updated:
            continue
        offers.extend(deepcopy(added))
        event["offers"] = offers
        event["applicationDisplayMode"] = "offers"
        event["urls"] = list(dict.fromkeys([
            *_urls(event), CHRISTMAS_SESSION_OFFICIAL,
            CHRISTMAS_SESSION_PIA_PRESALE3, CHRISTMAS_SESSION_PIA_PRESALE4,
        ]))
        report["christmasPiaPresaleOffersAdded"] += len(added)

    out, candy_online_removed = _collapse_candy_online_20261020(out)
    report["candyOnline20261020RowsCollapsed"] = candy_online_removed

    out, fruits_synergy_removed = _collapse_fruits_synergy_20261101(out)
    report["fruitsSynergy20261101RowsCollapsed"] = fruits_synergy_removed

    out, disaster_relief_removed = _collapse_disaster_relief_concert(out)
    report["disasterReliefConcertRowsCollapsed"] = disaster_relief_removed
    out, disaster_relief_sales_added = _upsert_disaster_relief_general_sales(out)
    out, report["disasterReliefPiaSecondSaleReconciled"] = _reconcile_disaster_relief_pia_second_sale(out)
    out, report["disasterReliefDec23SalesReconciled"] = _reconcile_disaster_relief_dec23_sales(out)
    report["disasterReliefConcertGeneralSalesAdded"] = disaster_relief_sales_added

    report["sweetBudokanPrereserveAdded"] = _add_sweet_budokan_prereserve(out)
    report["sweetSakinaPiaPrereserveAdded"] = _add_sweet_sakina_prereserve(out)
    report["kArenaClubTourLotteryAdded"] = _add_k_arena_club_tour_lottery(out)

    out, sweet_online_removed = _collapse_sweet_online_20261023(out)
    report["sweetOnline20261023RowsCollapsed"] = sweet_online_removed

    out, sweet_ebichu_removed = _collapse_sweet_ebichu_20261116(out)
    report["sweetEbichu20261116RowsCollapsed"] = sweet_ebichu_removed

    out, pacifico_removed = _collapse_cutie_more_pacifico(out)
    report["cutieMorePacificoRowsCollapsed"] = pacifico_removed

    out, shizuoka_removed = _collapse_kawacolle_shizuoka(out)
    report["kawacolleShizuokaRowsCollapsed"] = shizuoka_removed
    report["tgcShizuokaMainCastReconciled"] = _reconcile_tgc_shizuoka_main_cast(out)
    report["tgcShizuokaSecondUpgradesAdded"] = _add_tgc_shizuoka_second_upgrades(out)
    report["tgcSpringRunwayReconciled"] = _reconcile_tgc_spring_runway(out)
    out, broadcast_changes = _reconcile_super_live_audience(out)
    report["musicStationSuperLiveAudienceReconciled"] = broadcast_changes

    out, candy_lawson_upserted = _add_candy_kyushu_lawson_sales(out)
    report["candyKyushuLawsonSalesUpserted"] = candy_lawson_upserted

    out, cutie_asia_added = _upsert_cutie_asia_tour(out)
    report["cutieAsiaTourPerformancesAdded"] = cutie_asia_added

    out, cutie_generations_collapsed = _collapse_cutie_generations_two_man(
        out, upsert_missing=include_missing_verified
    )
    report["cutieGenerationsRowsCollapsed"] = cutie_generations_collapsed

    # The promoter and the group's announcement confirm only date and venue.
    # Once an official schedule or sale exists, it owns this occurrence.
    solo_date = "2027-02-04"
    solo_page = "https://red-hot.ne.jp/play/detail.php?pid=py29027"
    solo_announcement = "https://x.com/FRUITS_ZIPPER/status/2128081808675967404"
    solo_staff = "https://x.com/sakuraiyuistaff/status/2130588269096182074"
    solo_venue = "東京都 東京国際フォーラム ホールA"
    solo_id = "known-sakurai-yui-2nd-solo-20270204"
    solo_confirmed = any(
        _day(row) == solo_date and row.get("id") != solo_id and (
            solo_page in _urls(row) or (
                "櫻井優衣" in str(row.get("eventTitle") or row.get("title") or "")
                and "ソロコンサート" in str(row.get("eventTitle") or row.get("title") or "")
            )
        )
        for row in out
    )
    report["sakuraiSecondSoloAdded"] = 0
    if solo_confirmed:
        out = [row for row in out if row.get("id") != solo_id]
    elif include_missing_verified and not any(row.get("id") == solo_id for row in out):
        title = "櫻井優衣 2nd ソロコンサート（仮）"
        out.append({
            "id": solo_id, "group": "FRUITS ZIPPER", "title": title, "eventTitle": title,
            "eventDate": solo_date, "venue": solo_venue,
            "schedule": [{"date": solo_date, "venue": solo_venue}],
            "url": solo_page, "urls": [solo_page, solo_announcement],
            "ticketType": "現在受付なし", "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
            "eventScope": "kawaii-lab", "sourceType": "official-schedule",
            "sourceChannel": "known-official-correction", "primarySource": "official",
            "sourcePublishedAt": "2026-12-02",
        })
        report["sakuraiSecondSoloAdded"] = 1

    # The external event first appeared in the artist's and organizer's
    # announcements, not in a group schedule or a dated ticket offer.
    # Keep it discoverable without treating the announced presale as open.
    age_date = "2027-03-07"
    age_id = "known-candy-tune-agestock2027-20270307"
    age_page = "https://2027.agestock.jp/"
    age_artist = "https://x.com/CANDY_TUNE_/status/2128806772177764723"
    age_organizer = "https://x.com/_AGESTOCK/status/2128806672630206836"
    age_title = "AGESTOCK2027 in 国立代々木競技場 第一体育館 supported by TGC CAMPUS"
    age_venue = "東京都 国立代々木競技場 第一体育館"
    age_other = any(
        row.get("id") != age_id and (_day(row) == age_date or age_date in (row.get("eventDates") or []))
        and (row.get("group") == "CANDY TUNE" or "CANDY TUNE" in (row.get("participants") or []))
        and (age_page.rstrip("/") in {str(url).rstrip("/") for url in _urls(row)}
             or "AGESTOCK2027" in re.sub(r"\s+", "", unicodedata.normalize(
                 "NFKC", str(row.get("eventTitle") or row.get("title") or ""))).upper())
        for row in out
    )
    # The previous schedule key used the shared TGC sponsor suffix and had
    # attached the IRC entry and its artist to the evening AGESTOCK event.
    irc_artist = "https://cutiestreet.asobisystem.com/live_information/detail/48719"
    age_schedule = "https://candytune.asobisystem.com/live_information/detail/48449"
    for row in out:
        if _day(row) != age_date or row.get("url") != age_schedule or irc_artist not in _urls(row):
            continue
        row["group"] = "CANDY TUNE"
        row["participants"] = ["CANDY TUNE"]
        row["urls"] = [u for u in _urls(row) if u != irc_artist]
        if row.get("officialScheduleUrl") == irc_artist:
            row["officialScheduleUrl"] = age_schedule
    report["candyAgestock2027Added"] = 0
    if age_other:
        out = [row for row in out if row.get("id") != age_id]
    elif include_missing_verified and not any(row.get("id") == age_id for row in out):
        out.append({
            "id": age_id, "group": "CANDY TUNE", "title": age_title, "eventTitle": age_title,
            "eventDate": age_date, "venue": age_venue, "openTime": "17:00", "startTime": "18:00",
            "schedule": [{"date": age_date, "venue": age_venue, "openTime": "17:00", "startTime": "18:00"}],
            "url": age_page, "urls": [age_page, age_artist, age_organizer],
            "ticketType": "受付情報未発表", "applicationStatus": "none",
            "applicationDisplayMode": "schedule-only",
            "eventScope": "external", "sourceType": "official-schedule",
            "sourceChannel": "known-official-correction", "primarySource": "official",
            "sourcePublishedAt": "2026-12-04",
        })
        report["candyAgestock2027Added"] = 1

    out, candy_tokyo_goods_upserted = _upsert_candy_tokyo_goods_reservations(out)
    report["candyTokyoGoodsReservationsUpserted"] = candy_tokyo_goods_upserted
    out, report["christmasSessionGoodsUpserted"] = _upsert_christmas_session_goods(out)
    out, new_verified = _upsert_december4_verified_offers(out)
    out, sweet_tokyo_counter = _add_sweet_tokyo_cd_lottery(out)
    out, report["moreStarAnniversaryCdLotteryNoticed"] = _add_more_star_anniversary_cd_lottery(out)
    out, report["moreStarAnniversaryCounterNoticed"] = _reconcile_more_star_anniversary_counter_notice(out)
    report["sweetTokyoCdLotteryNoticeAdded"] = sweet_tokyo_counter
    report["december4VerifiedOffersUpserted"] = new_verified

    # The artist's role is the 18:15 pre-match performance, not the
    # later football kickoff. Leave the existing external-event classification.
    report["moreStarFcTokyoPerformanceTimeFixed"] = 0
    more_star_schedule = "https://morestar.asobisystem.com/live_information/detail/47519"
    fc_tokyo_timetable = "https://www.fctokyo.co.jp/match/schedule/info/20261204/"
    fc_tokyo_sale = "https://www.fctokyo.co.jp/news/details/344907/"
    fc_tokyo_counter_id = "more-star-fctokyo-20261204-match-counter"
    report["moreStarFcTokyoMatchCounterOffersAdded"] = 0
    for event in out:
        if (event.get("group") != "MORE STAR" or _day(event) != "2026-12-04"
                or more_star_schedule not in _urls(event)):
            continue
        before = deepcopy(event)
        event["startTime"] = "18:15"
        event["schedule"] = [{
            "date": "2026-12-04", "venue": event.get("venue"), "startTime": "18:15",
        }]
        event["urls"] = list(dict.fromkeys([*_urls(event), fc_tokyo_timetable]))
        if event != before:
            report["moreStarFcTokyoPerformanceTimeFixed"] += 1
        offers = event.get("offers") or []
        # This is match admission sold at the stadium, not a separate ticket
        # for MORE STAR. The vendor announces no online end time in this notice.
        if not any(isinstance(offer, dict) and (
            offer.get("sourceRowId") == fc_tokyo_counter_id
            or (offer.get("url") == fc_tokyo_sale and offer.get("applyStart") == "2026-12-04T16:00"
                and offer.get("applyEnd") == "2026-12-04T19:00")
        ) for offer in offers):
            event["offers"] = [*offers, {
                "sourceRowId": fc_tokyo_counter_id,
                "ticketType": "試合の当日券（スタジアム窓口・販売時間は予定）",
                "provider": "official", "ticketProvider": "official",
                "url": fc_tokyo_sale, "urls": [fc_tokyo_sale],
                "applyStart": "2026-12-04T16:00", "applyEnd": "2026-12-04T19:00",
                "applicationWindowVerified": True, "applicationWindowSource": fc_tokyo_sale,
                "deadlineVerified": True, "deadlineSource": fc_tokyo_sale,
                "sourceType": "official", "primarySource": "official",
            }]
            report["moreStarFcTokyoMatchCounterOffersAdded"] += 1
        event["applicationDisplayMode"] = "offers"
    # External promoters can publish purchase bands and performance times
    # separately from the artist calendar. Match the exact source and date.
    report["externalDecemberPromoterFactsFixed"] = 0
    candy_grand_artist = "https://candytune.asobisystem.com/live_information/detail/47738"
    candy_grand_host = "https://www.huistenbosch.co.jp/event/countdown/2026-2027/"
    candy_grand_entry = "https://entry.app.huistenbosch.co.jp/grand-finale-night/numbered-ticket/"
    candy_grand_band = "candy-grand-finale-20261229-priority-viewing"
    candy_grand_free_notice = "candy-grand-finale-20261229-free-area-notice"
    ssuggoi_fc = "https://kawaiilab.asobisystem.com/live_information/detail/47375"
    ssuggoi_seller = "https://ticketdive.com/event/1210_ssuggoi_8th_lovez"
    for event in out:
        day = _day(event)
        before = deepcopy(event)
        if day == "2026-12-29" and event.get("group") == "CANDY TUNE" and candy_grand_artist in _urls(event):
            event.update(openTime="19:40", startTime="20:30", applicationDisplayMode="offers")
            event["schedule"] = [{"date": day, "venue": event.get("venue"),
                                  "openTime": "19:40", "startTime": "20:30"}]
            event["urls"] = list(dict.fromkeys([*_urls(event), candy_grand_host]))
            offers = [o for o in (event.get("offers") or [])
                      if o.get("sourceRowId") not in {candy_grand_band, candy_grand_free_notice}]
            # Park entry is required; free viewing areas do not need this pass.
            # 18:30 is the gathering time, not an announced booking deadline.
            event["offers"] = [*offers, {
                "sourceRowId": candy_grand_band,
                "ticketType": "整理券（整理券対象エリアのみ・入園券別途・先着）",
                "provider": "official", "ticketProvider": "official",
                "url": candy_grand_host + "#spend", "urls": [candy_grand_host, candy_grand_entry],
                "applyStart": "2026-12-29T10:00", "applicationWindowVerified": True,
                "applicationWindowSource": candy_grand_host,
                # The live official entry screen at 10:54 JST showed 0 remaining,
                # today's numbered tickets ended. No exact exhaustion time was published.
                "applicationStatus": "sold_out", "soldOutObserved": True,
                "sourceType": "official", "primarySource": "official",
            }, {
                "sourceRowId": candy_grand_free_notice,
                "ticketType": "整理券配布終了／フリーエリア観覧",
                "provider": "official", "ticketProvider": "official",
                "url": candy_grand_entry, "urls": [candy_grand_entry, candy_grand_host],
                "applicationDisplayMode": "notice-only", "applicationStatus": "observed",
                "ticketNotice": "整理券の配布は終了しました。整理券がなくても入園券でフリーエリアから観覧できます。",
                "sourceType": "official", "primarySource": "official",
            }]
        elif (day == "2026-12-10" and event.get("group") == "KAWAII LAB." and ssuggoi_fc in _urls(event)
              and event.get("applyStart") == "2026-11-09T21:00" and event.get("applyEnd") == "2026-12-09T23:59"):
            event.update(openTime="11:15", startTime="12:15", url=ssuggoi_seller,
                         ticketType="一般販売（先着・前方／一般）", applicationWindowSource=ssuggoi_seller,
                         deadlineSource=ssuggoi_seller, deadlineVerified=True)
            event["urls"] = list(dict.fromkeys([ssuggoi_seller, *_urls(event), ssuggoi_fc]))
        if event != before:
            report["externalDecemberPromoterFactsFixed"] += 1

    # A fetch miss can retain an older Pia row with the bundle-wide label.
    # Map the verified detail URLs, not the bundle landing page, even when
    # the publisher reuses previous collection data.
    report["fifthTourPiaRoundsCorrected"] = 0
    pia_detail = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd="
    pia_rounds = {
        pia_detail + "38202": ("プレイガイド最速先行", "2026-11-19T12:00", "2026-11-29T23:59", "2026-12-04T18:00"),
        pia_detail + "44981": ("プレリザーブ", "2026-12-02T12:00", "2026-12-17T23:59", "2026-12-24T18:00"),
    }
    for event in out:
        if "KAWAII LAB. 5th ANNIVERSARY TOUR" not in str(event.get("eventTitle") or event.get("title") or ""):
            continue
        for sale in (event, *(event.get("offers") or [])):
            if not isinstance(sale, dict) or sale.get("url") not in pia_rounds:
                continue
            before = deepcopy(sale)
            label, begin, end, result = pia_rounds[sale["url"]]
            sale.update(ticketType=label, applyStart=begin, applyEnd=end, resultDate=result,
                        applicationWindowVerified=True, deadlineVerified=True,
                        applicationWindowSource=sale["url"], deadlineSource=sale["url"],
                        resultDateSource=sale["url"])
            if sale != before:
                report["fifthTourPiaRoundsCorrected"] += 1

    # The on-site purchase lottery is open without a main benefit ticket.
    # Attach it to the verified Osaka occurrence without changing its six parts.
    lottery_source = "https://cutiestreet.asobisystem.com/news/detail/98516"
    lottery_id = "cutie-osaka-20261206-onsite-cd-lottery"
    day_sale_source = "https://cutiestreet.asobisystem.com/news/detail/98519"
    absence_source = "https://x.com/CUTIE_STREET_/status/2129327880832491535"
    absence_note = "【12/6 当日変更】板倉可奈は欠席（公式X告知）。板倉の当日販売はありません。"
    serial_notice_source = "https://x.com/CUTIE_STREET_/status/2129520539555471726"
    serial_notice = (
        "【板倉可奈の参加権利をお持ちの方】第2・4・5部のメンバー個別プリントチェキお渡し会は、"
        "12/6 23:59までにシリアルコードの入力が必要です（公式Xの案内）。"
    )
    sale_members_note = "当日販売対象：第2部 真鍋凪咲／第4・5部 梅田みゆ・真鍋凪咲"
    # The venue booth is open later, but individual sales close 20 minutes
    # before each part's stated reception cutoff (12:00 / 15:40 / 17:10).
    day_sale_sections = (
        (2, "11:40", "真鍋凪咲"),
        (4, "15:20", "梅田みゆ・真鍋凪咲"),
        (5, "16:50", "梅田みゆ・真鍋凪咲"),
    )
    osaka_sources = {
        "https://cutiestreet.asobisystem.com/news/detail/96353",
        "https://cutiestreet.asobisystem.com/live_information/detail/46743",
    }
    report["cutieOsakaOnsiteLotteryOffersAdded"] = 0
    report["cutieOsakaDayTicketOffersAdded"] = 0
    for event in out:
        if (event.get("group") != "CUTIE STREET" or _day(event) != "2026-12-06"
                or event.get("eventCategory") != "large-benefit"
                or not ((osaka_sources | {day_sale_source}) & set(_urls(event)))):
            continue
        event["ticketBenefits"] = list(dict.fromkeys([
            absence_note, serial_notice, sale_members_note, *(event.get("ticketBenefits") or []),
        ]))
        event["urls"] = list(dict.fromkeys([*_urls(event), absence_source, serial_notice_source]))
        offers = event.get("offers") or []
        if not any(isinstance(offer, dict) and (
            offer.get("sourceRowId") == lottery_id or offer.get("url") == lottery_source
        ) for offer in offers):
            event["offers"] = [*offers, {
                "sourceRowId": lottery_id, "provider": "official", "ticketProvider": "official",
                "ticketType": "会場CD購入・特別抽選（大特典会の参加券不要・販売時間は予定）",
                "url": lottery_source, "urls": [lottery_source],
                "applyStart": "2026-12-06T10:00", "applyEnd": "2026-12-06T18:30",
                "applicationWindowVerified": True, "applicationWindowSource": lottery_source,
                "deadlineVerified": True, "deadlineSource": lottery_source,
                "sourceType": "official", "primarySource": "official",
                "purchaseMethod": "会場の抽選会ブースで対象CDを購入",
                "ticketName": "S賞：TikTok撮影会（第3部または第6部終了後に実施予定）",
            }]
            report["cutieOsakaOnsiteLotteryOffersAdded"] += 1
        ids = {f"cutie-osaka-20261206-day-ticket-{part}" for part, _, _ in day_sale_sections}
        # Discard a whole-booth band for this article only; it is not a
        # valid deadline for any of the three sale parts.
        offers = [offer for offer in event.get("offers") or [] if isinstance(offer, dict)
                  and (offer.get("url") != day_sale_source or offer.get("sourceRowId") in ids)]
        for part, end, members in day_sale_sections:
            offer_id = f"cutie-osaka-20261206-day-ticket-{part}"
            purchase_method = f"会場で対象CDを購入。当日販売対象：{members}"
            existing = next((offer for offer in offers if offer.get("sourceRowId") == offer_id), None)
            if existing is not None:
                existing["purchaseMethod"] = purchase_method
                existing["urls"] = list(dict.fromkeys([*_urls(existing), absence_source]))
                continue
            offers.append({
                "sourceRowId": offer_id, "provider": "official", "ticketProvider": "official",
                "ticketType": f"第{part}部 参加券当日販売（先着・時間は予定）",
                "url": day_sale_source, "urls": [day_sale_source, absence_source],
                "applyStart": "2026-12-06T09:00", "applyEnd": f"2026-12-06T{end}",
                "applicationWindowVerified": True, "applicationWindowSource": day_sale_source,
                "deadlineVerified": True, "deadlineSource": day_sale_source,
                "sourceType": "official", "primarySource": "official",
                "purchaseMethod": purchase_method,
                "ticketName": f"第{part}部 メンバー個別プリントチェキお渡し会参加券",
            })
            report["cutieOsakaDayTicketOffersAdded"] += 1
        event["offers"] = offers
        event["applicationDisplayMode"] = "offers"

    out, candy_general_closed = _reconcile_candy_tokyo_ended_general_sales(out)
    report["candyTokyoPiaGeneralClosureReconciled"] = candy_general_closed
    out, candy_exchange = _add_candy_tokyo_exchange_sales(out)
    report["candyTokyoPiaExchangeSalesAdded"] = candy_exchange
    out, counter_notice = _reconcile_candy_tokyo_counter_notice(out, day="2026-12-08")
    report["candyTokyoDay1CounterNoticeReconciled"] = counter_notice
    out, counter_notice = _reconcile_candy_tokyo_counter_notice(out, day="2026-12-09")
    report["candyTokyoDay2CounterNoticeReconciled"] = counter_notice
    out, shiraishi_counter = _reconcile_shiraishi_birthday_counter_sale(out)
    report["shiraishiBirthdayCounterSaleReconciled"] = shiraishi_counter
    out, solo_lotteries = _reconcile_december_solo_lotteries(out)
    report["decemberSoloLotteriesReconciled"] = solo_lotteries
    out, more_anniv_general = _more_star_anniversary_general_sale(out)
    report["moreStarAnniversaryPiaGeneralAdded"] = more_anniv_general
    report["moreStarShowroomTimeFilled"] = _fill_more_star_showroom_time(out)
    out, fukuyama_offers = _reconcile_candy_fukuyama_birthday_offers(out)
    report["candyFukuyamaBirthdayOffersReconciled"] = fukuyama_offers
    report["fukuyamaBirthdayLineupNoticed"] = _attach_fukuyama_birthday_lineup_notice(out)
    report["fukuyamaBirthdayCdLotteryNoticed"] = _attach_fukuyama_birthday_cd_notice(out)
    report["fukuyamaBirthdayPpvAdded"] = _attach_fukuyama_birthday_ppv(
        out, allow_missing_anchor=include_missing_verified,
    )
    out, report["hayaseBirthdayCdLotteryNoticed"] = _add_hayase_birthday_cd_lottery(out)
    report["cutieKoreaTicketOffersAttached"] = _attach_cutie_korea_ticket_offers(out)
    report["cutieKoreaMeetGreetOffersAttached"] = _attach_cutie_korea_meet_greet(out)

    report["countdownJapan2627ResaleAdded"] = _attach_countdown_japan_2627_resale(out)
    report["shiraishiBirthdayPpvAdded"] = _attach_shiraishi_birthday_ppv(out)
    out, report["christmasSessionDay1CounterNoticed"] = _attach_christmas_session_day1_counter(out)
    out, report["christmasSessionDay2CounterNoticed"] = _attach_christmas_session_day2_counter(out)
    report["christmasSessionDay2PpvAdded"] = _attach_christmas_session_day2_ppv(out)
    report["christmasSessionLineupNoticed"] = _attach_christmas_session_lineup_notice(out)
    report["fifthTourKobeLineupNoticed"] = _attach_fifth_tour_kobe_lineup_notice(out)
    report["christmasSessionCdLotteryNoticed"] = _attach_christmas_session_cd_lottery(out)
    report["otoiMayamaLiveViewingNoticed"] = _upsert_otoi_mayama_live_viewing(
        out, allow_missing=include_missing_verified
    )

    out, fruit_christmas_aliases = _merge_fruits_christmas_online_schedule_aliases(out)
    report["fruitsChristmasOnlineAliasesConsolidated"] = fruit_christmas_aliases
    out, report["fruitsChristmasBingoDeadlinesFixed"] = _reconcile_fruits_christmas_bingo_deadlines(out)
    out, report["fruitsChristmasDay1StreamChange"] = _attach_fruits_christmas_day1_stream_change(out)
    out, report["fruitsChristmasDay2StreamChange"] = _attach_fruits_christmas_day2_stream_change(out)
    report["japanJamFirstRoundAttached"] = _attach_japan_jam_first_round(out)
    report["sweetTokyoDecember18CounterNoticed"] = _attach_sweet_tokyo_counter_20261218(out)
    report["candyAgestockFirstRoundAnnounced"] = _attach_agestock_first_round_notice(out)
    report["agestockSecondRoundAnnounced"] = _attach_agestock_second_round(out)
    report["hawaii2027GeneralNoticed"], report["pontaSweetAudioNoticed"] = _attach_hawaii_2027_and_ponta_notices(out)

    out, report["piafesOkinawaDayOneReconciled"] = _upsert_piafes_okinawa_day_one(
        out, include_missing=include_missing_verified
    )

    out, report["asobiexpoOsakaReconciled"] = _reconcile_asobiexpo_osaka_2027(out)
    out, report["sweetKabukichoCountdown"] = _reconcile_sweet_kabukicho_countdown(
        out, include_missing=include_missing_verified
    )
    out, report["irc2027SpringReconciled"] = _upsert_irc_2027_spring(out, include_missing=include_missing_verified)
    out, report["central27SweetDayOneReconciled"] = _upsert_central27_sweet_day_one(
        out, include_missing=include_missing_verified
    )

    out, removed, removed_ids = _dedupe_ticket_rows(out)
    report["semanticTicketDuplicatesRemoved"] = removed
    report["semanticTicketDuplicateIds"] = removed_ids
    report["cutieDec22OnlineBirthdaySourcesFixed"] = _reconcile_cutie_dec22_online_birthday_sources(out)
    return out, report


def _upsert_central27_sweet_day_one(events: list[dict], *, include_missing: bool) -> tuple[list[dict], int]:
    """Map pass sales to the organizer-confirmed Sweet Steady day, not the whole festival."""
    day, ident = "2027-04-03", "known-central27-sweet-steady-20270403"
    news = "https://central-fest.com/s/cnt2027/news/detail/10003"
    ticket_info = "https://central-fest.com/s/cnt2027/page/tickets"
    lineup = "https://central-fest.com/s/cnt2027/page/artists"
    artist = "https://x.com/SWEET_STEADY/status/2132641803312734548"
    prefix = "https://eplus.jp/sf/detail/4265910005-P0030010P02100"
    sponsor = "https://central-fest.com/s/cnt2027/news/detail/c27n1208"
    title = "CENTRAL MUSIC & ENTERTAINMENT FESTIVAL 2027 Curated by THE FIRST TAKE"
    venue = "神奈川県 横浜・みなとみらい（SWEET STEADYの出演ステージ未発表）"
    begin, end = "2026-12-15T10:00", "2027-01-11T23:59"
    specs = [
        ("eplus-day", "eplus", "オフィシャル先行（抽選・4/3 1DAY PASS）", prefix + "1?P1=0175"),
        ("eplus-pass", "eplus", "オフィシャル先行（抽選・大人2日通し券）", prefix + "3?P1=0175"),
        ("member", "official", "NURO・So-net会員限定 特典付き先行（抽選）", sponsor),
    ]

    def same_show(row):
        if _day(row) != day or any(d != day for d in (row.get("eventDates") or [])):
            return False
        if row.get("id") == ident:
            return True
        name = re.sub(r"[^a-z0-9]", "", unicodedata.normalize(
            "NFKC", str(row.get("eventTitle") or row.get("title") or "")).lower())
        return row.get("group") == "SWEET STEADY" and (
            name.startswith(("centralmusicentertainmentfestival2027", "central27"))
            or any(u in _urls(row) for u in (news, artist, specs[0][3], specs[1][3])))

    old = [r for r in events if same_show(r)]
    if not old and not include_missing:
        return events, 0
    prior = [o for r in old for o in (r.get("offers") or ([r] if r.get("applyStart") else []))
             if isinstance(o, dict)]
    offers = []
    used = set()
    for key, provider, label, url in specs:
        ref = ident + "-" + key
        matches = [i for i, o in enumerate(prior) if o.get("sourceRowId") == ref
                   or any(u.split("?")[0].rstrip("/") == url.split("?")[0].rstrip("/") for u in _urls(o))]
        used.update(matches)
        status = next((prior[i]["applicationStatus"] for i in matches
                       if prior[i].get("applicationStatus") in {"sold_out", "ended", "closed"}), None)
        offer = {"sourceRowId": ref, "provider": provider, "ticketProvider": provider, "ticketType": label,
                 "url": url, "urls": [url, ticket_info, news], "applyStart": begin, "applyEnd": end,
                 "sourceType": provider, "primarySource": provider, "sourceChannel": "known-official-correction",
                 "sourcePublishedAt": "2026-12-15", "applicationStartVerified": True,
                 "applicationWindowVerified": True, "applicationWindowSource": url,
                 "deadlineVerified": True, "deadlineSource": url}
        if status:
            offer["applicationStatus"] = status
        for i in matches:
            for field in ("resultDate", "resultDateSource", "paymentEnd"):
                if prior[i].get(field) and not offer.get(field):
                    offer[field] = prior[i][field]
        offers.append(offer)
    for i, offer in enumerate(prior):
        if i not in used and offer not in offers:
            offers.append(offer)
    row = {
        "id": ident, "group": "SWEET STEADY", "title": title, "eventTitle": title,
        "eventDate": day, "eventDates": [day], "eventCount": 1, "venue": venue,
        # These are festival opening/start times, not an artist set time.
        "openTime": "11:00", "startTime": "12:30",
        "schedule": [{"date": day, "venue": venue, "openTime": "11:00", "startTime": "12:30"}],
        "eventScope": "external", "eventScopeSourceUrl": news,
        "sourceType": "official-schedule", "primarySource": "official", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-15", "ticketType": "現在受付なし",
        "url": news, "urls": [news, lineup, ticket_info, artist],
        "entityType": "performance", "performanceEntityVersion": 1, "applicationDisplayMode": "offers",
        "offers": offers,
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _reconcile_asobiexpo_osaka_2027(events: list[dict]) -> tuple[list[dict], int]:
    """One external April 27 performance, with Pia's exact first lottery."""
    day, ident = "2027-04-27", "de805917a4cb14c5"
    title, venue = "ASOBIEXPO OSAKA 2027", "大阪府 大阪城ホール"
    organizer = "https://asobiexpo.com/osaka2027"
    fruits = "https://fruitszipper.asobisystem.com/news/detail/100234"
    cutie = "https://cutiestreet.asobisystem.com/live_information/detail/48969"
    seller = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=28460"
    seller_links = {seller, "https://w.pia.jp/t/asobiexpo-osaka2027/",
                    "https://t.pia.jp/pia/event/event.do?eventCd=2693200"}
    start, end = "2026-12-22T12:00", "2027-01-05T23:59"

    def same_show(row):
        if _day(row) != day or any(d != day for d in (row.get("eventDates") or [])):
            return False
        name = unicodedata.normalize("NFKC", str(row.get("eventTitle") or row.get("title") or "")).upper()
        return row.get("id") == ident or bool({fruits, cutie, organizer, *seller_links}.intersection(_urls(row))) or (
            bool(re.search(r"ASOBIEXPO\s*OSAKA\s*2027", name)) and "大阪城ホール" in str(row.get("venue") or ""))
    old = [row for row in events if same_show(row)]
    if not old:
        return events, 0
    first = {
        "sourceRowId": "asobiexpo-osaka-2027-pia-28460",
        "provider": "pia", "ticketProvider": "pia",
        "ticketType": "最速先行（オフィシャル抽選）", "url": seller,
        "urls": [seller, organizer, fruits, cutie],
        "sourceType": "official", "primarySource": "official", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-22", "applyStart": start, "applyEnd": end,
        "resultDate": "2027-01-07T18:00", "resultDateSource": seller,
        "applicationStartVerified": True, "applicationWindowVerified": True,
        "applicationWindowSource": seller, "deadlineVerified": True, "deadlineSource": seller,
    }
    offers = [first]
    for row in old:
        existing = row.get("offers") or ([row] if row.get("applyStart") or row.get("applyEnd") else [])
        for offer in existing:
            if not isinstance(offer, dict):
                continue
            url = str(offer.get("url") or "")
            typ = str(offer.get("ticketType") or "")
            opening, deadline = offer.get("applyStart"), offer.get("applyEnd")
            same_pia_lot = re.search(r"(?:[?&])lotRlsCd=28460(?:&|$)", url)
            false_article_resale = url in {fruits, cutie, organizer} and opening == start and typ in {
                "リセール", "最速先行", "チケット受付",
            }
            same_pia_window = url in seller_links and opening == start and deadline == end
            if same_pia_lot or false_article_resale or same_pia_window or offer.get("sourceRowId") == first["sourceRowId"]:
                if offer.get("applicationStatus") in {"sold_out", "closed", "ended"} and (same_pia_lot or same_pia_window):
                    first["applicationStatus"] = offer["applicationStatus"]
                continue
            if offer not in offers:
                offers.append(offer if offer is not row else {
                    k: v for k, v in offer.items() if k in {"url", "urls", "applyStart", "applyEnd",
                    "resultDate", "resultDateSource", "paymentEnd", "ticketType", "provider", "ticketProvider",
                    "sourceType", "sourceChannel", "primarySource", "applicationStatus", "applicationWindowSource",
                    "deadlineVerified", "deadlineSource", "applicationWindowVerified"}
                })
    prior = next((row for row in old if row.get("id") == ident), {})
    row = {**prior,
        "id": ident, "group": "KAWAII LAB.合同", "participants": ["FRUITS ZIPPER", "CUTIE STREET"],
        "title": title, "eventTitle": title, "eventDate": day, "eventDates": [day], "eventCount": 1,
        "venue": venue, "openTime": "15:00", "startTime": "17:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "15:00", "startTime": "17:00"}],
        "eventScope": "external", "eventScopeSourceUrl": organizer,
        "sourceType": "official-schedule", "primarySource": "official", "sourceChannel": "known-official-correction",
        "ticketType": "現在受付なし", "applicationStatus": "none",
        "url": organizer, "urls": list(dict.fromkeys([organizer, fruits, cutie, *[u for r in old for u in _urls(r)]])),
        "officialScheduleUrl": cutie, "entityType": "performance",
        "performanceEntityVersion": 1, "applicationDisplayMode": "offers", "offers": offers,
    }
    if old == [row]:
        return events, 0
    return [r for r in events if not same_show(r)] + [row], 1


def _reconcile_sweet_kabukicho_countdown(events: list[dict], *, include_missing: bool,
                                          as_of: str | None = None) -> tuple[list[dict], int]:
    """The official same-day timetable is for the square, not an indoor tower party."""
    day, group = "2026-12-31", "SWEET STEADY"
    source = "https://x.com/SWEET_STEADY/status/2138591021294289022"
    ident = "sweet-cinecity-countdown-20261231"
    title = "2027 NEW YEAR’S EVE KABUKICHO"
    venue = "東京都 歌舞伎町シネシティ広場"
    def match(e):
        if _day(e) != day or e.get("group") != group:
            return False
        name = str(e.get("eventTitle") or e.get("title") or "").upper()
        return (e.get("id") == ident or source in _urls(e)
                or ("シネシティ広場" in str(e.get("venue") or "")
                    and "KABUKICHO" in name and "NEW YEAR" in name))

    existing = [e for e in events if match(e) and e.get("id") != ident]
    if existing:
        # A later artist/organizer detail replaces the emergency fallback;
        # never discard its own sale, cancellation, time or venue fields.
        kept = [e for e in events if e.get("id") != ident]
        return kept, len(events) - len(kept)
    stamp = as_of or datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")
    if (not include_missing or not day + "T20:00" <= stamp < "2027-01-01"
            or any(e.get("id") == ident for e in events)):
        return events, 0

    row = {
        "id": ident, "group": group, "title": title, "eventTitle": title, "eventDate": day,
        "eventDates": [day], "eventCount": 1, "venue": venue, "openTime": "21:30", "startTime": "22:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "21:30", "startTime": "22:00"}],
        "artistAppearances": [{"group": group, "time": "23:05", "stage": "歌舞伎町シネシティ広場"}],
        "festivalTimetableUrl": source, "url": source, "urls": [source],
        "sourcePublishedAt": day, "sourceType": "official-schedule", "primarySource": "official",
        "sourceChannel": "known-official-correction", "eventScope": "external", "eventScopeSourceUrl": source,
        "ticketType": "現在受付なし", "applicationStatus": "none", "applicationDisplayMode": "schedule-only",
    }
    return [*events, row], 1


def _upsert_irc_2027_spring(events: list[dict], *, include_missing: bool) -> tuple[list[dict], int]:
    """Organizer's 12:00 IRC and 18:00 AGESTOCK are separate shows."""
    day, ident = "2027-03-07", "known-irc-2027-spring-20270307"
    official = "https://idolrunwaycollection.jp/"
    ticket_page = official + "#tickets"
    feed = official + "assets/data/tickets.json"
    cutie = "https://cutiestreet.asobisystem.com/live_information/detail/48719"
    fruits = "https://fruitszipper.asobisystem.com/live_information/detail/48876"
    release = "https://prtimes.jp/main/html/rd/p/000000048.000135510.html"
    app = "https://yoake-space.jp/ja/presale-tickets-irc2027ss"
    title = "第5回 IDOL RUNWAY COLLECTION 2027 SPRING/SUMMER Supported by TGC"
    venue = "東京都 国立代々木競技場 第一体育館"
    specs = [
        ("yoake-presale", "YOAKE SPACE会員先行（抽選）", "2026-12-14T17:00", "2026-12-31T23:59"),
        ("ichihaya-presale", "いち早プレリザーブ先行（抽選）", "2027-01-08T18:00", "2027-01-13T23:59"),
        ("pia-presale", "ぴあ先行（抽選）", "2027-01-10T18:00", "2027-01-20T23:59"),
        ("general-sale", "一般発売（先着・売切れ次第終了）", "2027-01-30T10:00", None),
        ("upgrade-gold", "アップグレード抽選（一般指定席入金済み・Gold会員対象）", "2027-01-19T18:00", "2027-01-25T23:59"),
        ("upgrade-silver", "アップグレード抽選（一般指定席入金済み・Silver会員以上）", "2027-01-26T18:00", "2027-02-02T23:59"),
        ("upgrade-bronze", "アップグレード抽選（一般指定席入金済み・Bronze会員以上）", "2027-02-03T18:00", "2027-02-09T23:59"),
        ("upgrade-regular", "アップグレード抽選（一般指定席入金済み・Regular会員以上）", "2027-02-10T18:00", "2027-02-16T23:59"),
    ]
    def same_show(row):
        if _day(row) != day or any(d != day for d in (row.get("eventDates") or [])):
            return False
        name = re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(row.get("eventTitle") or row.get("title") or ""))).lower()
        if "agestock2027" in name:
            return False
        return (row.get("id") == ident or "idolrunwaycollection2027" in name
                or any(url in (cutie, fruits) for url in _urls(row)))

    old = [r for r in events if same_show(r)]
    if not old and not include_missing:
        return events, 0
    prior = []
    for r in old:
        prior.extend(o for o in (r.get("offers") or []) if isinstance(o, dict))
        if not r.get("offers") and r.get("applyStart"):
            prior.append(r)
    known_starts = {start for _, _, start, _ in specs}
    offers = []
    for key, label, start, end in specs:
        entry_id = ident + "-" + key
        preexisting = [o for o in prior if o.get("sourceRowId") == entry_id or o.get("applyStart") == start]
        # The organizer has not yet linked future rounds. Keep a later verified
        # seller URL instead of reverting it to the organizer's ticket section.
        seller = next((u for o in preexisting for u in _urls(o) if re.match(
            r"^https://(?:t|w|va)\.pia\.jp/(?!$)", u)), None)
        url = (app if key == "yoake-presale" else seller or ticket_page)
        status = next((o.get("applicationStatus") for o in preexisting
                       if o.get("applicationStatus") in {"sold_out", "ended", "closed"}), None)
        result = next((o for o in preexisting if o.get("resultDate")), {})
        offers.append({
            "sourceRowId": entry_id, "provider": "pia", "ticketProvider": "pia",
            "ticketType": label, "url": url, "urls": list(dict.fromkeys([url, ticket_page, *([seller] if seller else [])])),
            "sourceType": "official", "primarySource": "official", "sourceChannel": "known-official-correction",
            "sourcePublishedAt": "2026-12-14", "applyStart": start,
            "applicationStartVerified": True, "applicationWindowSource": feed,
            # tickets.json endAt explicitly includes the last second of
            # the minute. Keep minute keys for archive identity and labels.
            **({"applyEnd": end, "applicationWindowVerified": True, "deadlineVerified": True, "deadlineSource": feed} if end else {}),
            **({"applyEndExact": end + ":59"} if end and end.endswith("T23:59") else {}),
            **({"applicationStatus": status} if status else {}),
            **({k: result[k] for k in ("resultDate", "resultDateSource") if k in result}),
        })
    known_ids = {o["sourceRowId"] for o in offers}
    for o in prior:
        if o.get("sourceRowId") not in known_ids and o.get("applyStart") not in known_starts and o not in offers:
            offers.append(o)
    row = {
        "id": ident, "group": "KAWAII LAB.合同", "participants": ["FRUITS ZIPPER", "CUTIE STREET"],
        "title": title, "eventTitle": title, "eventDate": day, "eventDates": [day], "eventCount": 1,
        "venue": venue, "openTime": "11:00", "startTime": "12:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "11:00", "startTime": "12:00"}],
        "eventScope": "external", "eventScopeSourceUrl": official,
        "sourceType": "official-schedule", "primarySource": "official", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-14", "ticketType": "現在受付なし",
        "url": official, "urls": [official, cutie, fruits, release], "entityType": "performance",
        "performanceEntityVersion": 1, "applicationDisplayMode": "offers", "offers": offers,
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _upsert_piafes_okinawa_day_one(events: list[dict], *, include_missing: bool) -> tuple[list[dict], int]:
    """Only the April 17 lineup contains the two target acts."""
    day = "2027-04-17"
    ident = "known-piafes-okinawa-day-one-20270417"
    homepage = "https://www.piafes.com/okinawa/"
    release = "https://prtimes.jp/main/html/rd/p/000004556.000011710.html"
    # Both artist schedules identify exactly April 17. Keep their URLs on the
    # canonical row so reconciling the schedule index cannot orphan either act.
    artist_schedules = [
        "https://fruitszipper.asobisystem.com/live_information/detail/48551",
        "https://cutiestreet.asobisystem.com/live_information/detail/48559",
    ]
    lottery = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=56544"
    bundle = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672866"
    title = "ぴあふぇす in OKINAWA 2027 ～琉球海遊祭～"
    venue = "沖縄県 AECオープンエアーシアターぎのわん"
    begin, end = "2026-12-10T18:00", "2026-12-21T23:59"

    def is_same(row):
        name = unicodedata.normalize("NFKC", str(row.get("eventTitle") or row.get("title") or "")).lower()
        return _day(row) == day and "ぴあふぇす" in name and "okinawa" in name

    scoped = [r for r in events if is_same(r)]
    old = [r for r in scoped if (
        r.get("id") == ident or r.get("url") == lottery or (
            not r.get("applyStart") and not r.get("applyEnd") and not r.get("offers")
            and r.get("group") in {"FRUITS ZIPPER", "CUTIE STREET", "KAWAII LAB.合同"}
        )
    ) and not any(d != day for d in r.get("eventDates") or [])]
    if not old and not include_missing:
        return events, 0
    status = next((o["applicationStatus"] for r in old for o in [r, *(r.get("offers") or [])]
                   if isinstance(o, dict) and lottery in _urls(o)
                   and o.get("applicationStatus") in {"sold_out", "ended", "closed"}), None)
    next_lottery = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=18620"
    official_tickets = "https://piafes.com/okinawa/tickets/"
    next_status = next((o["applicationStatus"] for r in scoped for o in [r, *(r.get("offers") or [])]
                        if isinstance(o, dict) and next_lottery in _urls(o)
                        and o.get("applicationStatus") in {"sold_out", "ended", "closed"}), None)
    other_offers = []
    for original in old:
        for item in original.get("offers") or []:
            if (isinstance(item, dict) and item.get("sourceRowId") not in {ident + "-pia-56544", ident + "-pia-18620"}
                    and item.get("url") not in {lottery, next_lottery} and item not in other_offers):
                other_offers.append(item)
    offer = {
        "sourceRowId": ident + "-pia-56544", "provider": "pia", "ticketProvider": "pia",
        "ticketType": "最速先行（抽選）", "url": lottery, "urls": [lottery, bundle, homepage],
        "sourceType": "pia", "primarySource": "pia", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-10", "applyStart": begin, "applyEnd": end,
        "resultDate": "2026-12-23T18:00", "resultDateSource": lottery,
        "applicationStartVerified": True, "applicationWindowVerified": True, "applicationWindowSource": lottery,
        "deadlineVerified": True, "deadlineSource": lottery,
        **({"applicationStatus": status} if status else {}),
    }
    next_offer = {
        "sourceRowId": ident + "-pia-18620", "provider": "pia", "ticketProvider": "pia",
        "ticketType": "オフィシャル先行（抽選）", "url": next_lottery,
        "urls": [next_lottery, bundle, official_tickets],
        "sourceType": "pia", "primarySource": "pia", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-25", "applyStart": "2026-12-25T18:00", "applyEnd": "2027-01-18T23:59",
        "resultDate": "2027-01-20T18:00", "resultDateSource": next_lottery,
        "applicationStartVerified": True, "applicationWindowVerified": True, "applicationWindowSource": official_tickets,
        "deadlineVerified": True, "deadlineSource": next_lottery,
        **({"applicationStatus": next_status} if next_status else {}),
    }
    row = {
        "id": ident, "group": "KAWAII LAB.合同", "participants": ["FRUITS ZIPPER", "CUTIE STREET"],
        "title": title, "eventTitle": title, "eventDate": day, "eventDates": [day], "eventCount": 1,
        "venue": venue, "openTime": "13:00", "startTime": "14:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "13:00", "startTime": "14:00"}],
        "eventScope": "external", "eventScopeSourceUrl": homepage,
        "sourceType": "official-schedule", "primarySource": "official", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-10", "ticketType": "現在受付なし",
        "url": homepage, "urls": [homepage, release, *artist_schedules], "entityType": "performance",
        "performanceEntityVersion": 1, "applicationDisplayMode": "offers", "offers": [offer, next_offer, *other_offers],
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _enrich_sakurai_solo_time_and_notice(events: list[dict]) -> int:
    """Upgrade the pre-announcement notice using the public FC application article."""
    solo_date = "2027-02-04"
    solo_page = "https://red-hot.ne.jp/play/detail.php?pid=py29027"
    solo_schedule = "https://fruitszipper.asobisystem.com/live_information/detail/48487"
    solo_news = "https://fruitszipper.asobisystem.com/news/detail/98611"
    solo_application = "https://fruitszipper.asobisystem.com/feature/ea34d6e27308eecd081c73e9e195b698?_normalbrowse_=1"
    solo_announcement = "https://x.com/FRUITS_ZIPPER/status/2130588305423208770"
    solo_venue = "東京都 東京国際フォーラム ホールA"
    solo_id = "known-sakurai-yui-2nd-solo-20270204"
    old_offer_id = "known-sakurai-yui-2nd-fc-start-notice"
    begin, end = "2026-12-10T18:00", "2026-12-14T23:59"

    def solo_row(row):
        return (_day(row) == solo_date and row.get("group") == "FRUITS ZIPPER"
                and (row.get("id") == solo_id or {solo_schedule, solo_page, solo_news}.intersection(_urls(row))
                     or ("櫻井優衣" in str(row.get("eventTitle") or row.get("title") or "")
                         and "ソロコンサート" in str(row.get("eventTitle") or row.get("title") or ""))))

    def same_round(offer):
        return (isinstance(offer, dict) and (
            offer.get("sourceRowId") == old_offer_id
            or offer.get("applyStart") == begin and (
                str(offer.get("url") or "").split("?")[0] in {solo_news, solo_application.split("?")[0]}
                or re.search(r"年会費コース|FC|ファンクラブ", str(offer.get("ticketType") or ""), re.I))))

    solos = [row for row in events if solo_row(row)]
    collector_fc = next((row for row in solos if same_round(row)), None)
    target = next((row for row in solos if solo_schedule == row.get("url")), None)
    if target is None:
        target = next((row for row in solos if not row.get("applyStart")), None)
    facts = {
        "provider": "official", "ticketProvider": "official",
        "ticketType": "FRUITS ZIPPER 年会費コース会員先行（同行者も年会費コース）",
        "url": solo_application, "urls": [solo_application, solo_news, solo_schedule, solo_announcement],
        "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": solo_news,
        "deadlineVerified": True, "deadlineSource": solo_news, "applicationDisplayMode": "offers",
        "sourceType": "official", "primarySource": "official", "sourceChannel": "known-official-correction",
        "sourcePublishedAt": "2026-12-10",
    }
    changed = 0
    for row in solos:
        before = deepcopy(row)
        if not row.get("venue") or "東京国際フォーラム" in row["venue"] and "ホール" not in row["venue"]:
            row["venue"] = solo_venue
        row["openTime"] = row.get("openTime") or "16:30"
        row["startTime"] = row.get("startTime") or "18:00"
        row["schedule"] = [{"date": solo_date, "venue": row["venue"],
                            "openTime": row["openTime"], "startTime": row["startTime"]}]
        row["urls"] = list(dict.fromkeys([*_urls(row), solo_schedule, solo_page, solo_news, solo_announcement]))
        offers = [offer for offer in row.get("offers") or [] if not same_round(offer)]
        if row is collector_fc:
            row.update({**facts, "urls": list(dict.fromkeys([*facts["urls"], *_urls(row)]))})
        elif same_round(row):
            # A second parser row for the same annual lottery is only a schedule shadow.
            for key in ("applyStart", "applyEnd", "ticketNotice", "ticketNoticeSecondaryUrl"):
                row.pop(key, None)
            row.update(url=solo_schedule, sourceType="official-schedule", applicationStatus="none",
                       applicationDisplayMode="schedule-only", ticketType="現在受付なし")
        elif row is target and collector_fc is None:
            offers.append({**facts, "sourceRowId": old_offer_id})
        if offers or "offers" in row:
            row["offers"] = offers
        if offers and not row.get("applyStart"):
            row["entityType"] = "performance"
            row["applicationDisplayMode"] = "offers"
            row["performanceEntityVersion"] = 1
            if "現在受付なし" == row.get("ticketType"):
                row["applicationStatus"] = "none"
        changed += int(row != before)
    return changed

def _add_ssuggoi_lovez_day_ticket(events: list[dict]) -> tuple[list[dict], int]:
    """A confirmed day-ticket notice is not a reopened TicketDive sale."""
    day = "2026-12-10"
    ident = "known-ssuggoi-lovez-20261210-door"
    schedule = "https://morestar.asobisystem.com/live_information/detail/47350"
    organizer = "https://x.com/ssuggoi_live/status/2130804999240454318"
    artist = "https://x.com/MORE_STAR_/status/2130844959158772179"
    same_day = [r for r in events if r.get("group") == "MORE STAR" and _day(r) == day]
    if not any(schedule in _urls(r) and r.get("id") != ident for r in same_day):
        return events, 0
    old = [r for r in same_day if r.get("id") == ident]
    if any(r.get("applicationStatus") in {"sold_out", "ended", "closed"} for r in old):
        return events, 0
    title = "ッスッゴイライブ -8th Anniversary SP-"
    venue = "東京都 渋谷LOVEZ"
    row = {
        "id": ident, "group": "MORE STAR", "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "11:15", "startTime": "12:15",
        "schedule": [{"date": day, "venue": venue, "openTime": "11:15", "startTime": "12:15"}],
        "url": organizer, "urls": [organizer, artist], "officialScheduleUrl": schedule,
        "ticketType": "当日券（前方9,000円／一般4,500円・別途ドリンク代）",
        "ticketProvider": "official", "applicationStatus": "observed",
        "applicationDisplayMode": "notice-only", "ticketNoticeSecondaryUrl": artist,
        "ticketNotice": "販売時刻・残数は公式案内を確認。前売のオンライン受付は終了。",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "sourcePublishedAt": day, "eventScope": "external",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def _reconcile_cutie_december_makeup_streams(events: list[dict]) -> tuple[list[dict], int]:
    """The Dec 10 notice covers two distinct makeup streams, not a new sale."""
    date = "2026-12-10"
    notice = "https://x.com/CUTIE_STREET_/status/2130606638809936064"
    venue = "オンライン（CUTIE STREET YouTube）"
    facts = (
        ("11-20", "13:00", "11/20分・佐野愛花", "47537", "https://www.youtube.com/watch?v=mU7SaeNgE04"),
        ("12-02", "14:30", "12/2分・佐野愛花／板倉可奈／増田彩乃", "47877", "https://www.youtube.com/watch?v=kSJ8T57HBVE"),
    )
    result = list(events)
    changed = 0
    for original, start, members, article, viewing in facts:
        ident = f"known-cutie-signing-reschedule-2026-{original}"
        title = f"CUTIE STREET オンラインサイン会 振替配信（{members}）"
        old = [
            row for row in result if row.get("group") == "CUTIE STREET" and _day(row) == date
            and (row.get("id") == ident or (
                str(row.get("startTime") or "") == start and notice in _urls(row)
                and "オンラインサイン会" in str(row.get("title") or row.get("eventTitle") or "")
            ))
        ]
        row = {
            "id": ident, "group": "CUTIE STREET", "title": title, "eventTitle": title,
            "eventDate": date, "eventEndDate": date, "eventDates": [date], "eventCount": 1,
            "venue": venue, "startTime": start, "startTimeApproximate": True,
            "schedule": [{"date": date, "venue": venue, "startTime": start}],
            "eventCategory": "online-benefit", "eventScope": "kawaii-lab",
            "ticketType": "現在受付なし", "applicationStatus": "none", "applicationDisplayMode": "schedule-only",
            "url": viewing or notice, "urls": [viewing, notice] if viewing else [notice],
            "rescheduleOriginalNotice": f"https://cutiestreet.asobisystem.com/live_information/detail/{article}",
            "originalEventDate": f"2026-{original}",
            "sourceType": "official", "primarySource": "official",
            "sourceChannel": "known-official-correction", "sourcePublishedAt": "2026-12-09",
        }
        if old == [row]:
            continue
        result = [item for item in result if item not in old] + [row]
        changed += 1
    return result, changed


def _attach_shiraishi_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    """Keep the official viewing link separate from the three SUKISUKI offers."""
    day = "2026-12-10"
    viewing = "https://www.youtube.com/watch?v=5AsLFJdaSeI"
    goods = {f"https://sukisuki-shop.com/goods/650000000{n}" for n in (5934, 5935, 5936)}
    venue = "オンライン（SWEET STEADY YouTube）"
    # SUKISUKI states one week from the 15:00 stream, separately from bingo
    # sales; the artist's archive announcement is the source for the viewer.
    archive = {
        "url": viewing, "since": "2026-12-10T15:00", "until": "2026-12-17T15:00",
        "source": "https://sukisuki-shop.com/goods/6500000005936",
        "announcement": "https://x.com/SWEET_STEADY/status/2130961032755720692",
    }
    changed = 0
    found = False
    for event in events:
        if (event.get("group") != "SWEET STEADY" or _day(event) != day
                or event.get("eventCategory") != "online-benefit"
                or event.get("entityType") != "special-event"
                or "白石まゆみ" not in str(event.get("title") or "")
                or not goods.intersection(_urls(event))):
            continue
        before = deepcopy(event)
        found = True
        event.update(url=viewing, urls=list(dict.fromkeys([viewing, *_urls(event)])), venue=venue,
                     publicViewingArchive=archive)
        if event.get("venues"):
            event["venues"] = [venue]
        for slot in event.get("schedule") or []:
            if slot.get("date") == day:
                slot["venue"] = venue
        changed += event != before

    # The shop index stops returning past streams. Restore this exact verified
    # entity during its viewing window without restoring an active sales band.
    if not found and now is not None:
        jst = ZoneInfo("Asia/Tokyo")
        clock = now.astimezone(jst)
        end = datetime.fromisoformat(archive["until"]).replace(tzinfo=jst)
        if day < clock.date().isoformat() and clock <= end:
            title = "白石まゆみ 生誕 オンライン特典会"
            history = [
                (5934, "5289861545252abb", "抽選販売", "2026-11-30T15:00", "2026-12-01T23:59", "2026-12-02", "2026-12-04T23:59"),
                (5935, "562483c7d9b4d2e2", "2次抽選販売", "2026-12-05T15:00", "2026-12-06T23:59", "2026-12-07", "2026-12-08T23:59"),
                (5936, "5668bf3c05060279", "先着販売", "2026-12-09T15:00", "2026-12-10T15:00", None, None),
            ]
            offers = []
            for number, row_id, label, start, finish, result, payment in history:
                url = f"https://sukisuki-shop.com/goods/650000000{number}"
                offer = dict(sourceRowId=row_id, provider="sukisuki", ticketProvider="sukisuki",
                             sourceType="sukisuki", primarySource="sukisuki",
                             ticketType="オンライン特典会・" + label, url=url, urls=[url],
                             applyStart=start, applyEnd=finish, applicationStatus="ended",
                             applicationWindowVerified=True, deadlineVerified=True,
                             applicationWindowSource=url, deadlineSource=url)
                if result:
                    offer.update(resultDate=result, paymentEnd=payment)
                offers.append(offer)
            events.append(dict(
                id="special-d9b3afe065e508fb", group="SWEET STEADY", title=title,
                eventDate=day, eventDates=[day], eventEndDate=day, eventCount=1,
                startTime="15:00", venue=venue, venues=[venue],
                schedule=[dict(date=day, startTime="15:00", venue=venue)],
                entityType="special-event", specialEventEntityVersion=1, eventCategory="online-benefit",
                eventScope="kawaii-lab", sourceType="sukisuki", primarySource="sukisuki",
                sourceCandidates=["sukisuki"], ticketType="現在受付なし", applicationStatus="none",
                applicationDisplayMode="schedule-only", url=viewing,
                urls=[viewing, *(o["url"] for o in offers)],
                sourceRowIds=[o["sourceRowId"] for o in offers], offers=offers,
                publicViewingArchive=archive,
            ))
            changed += 1
    return changed


def _reconcile_dec20_online_benefit_times(events: list[dict]) -> int:
    """Separate artist-confirmed stream times from the shop's sale windows."""
    day = "2026-12-20"
    changed = 0
    for row in events:
        if _day(row) != day or row.get("eventCategory") != "online-benefit":
            continue
        sources = set(_urls(row))
        before = deepcopy(row)
        if (row.get("id") == "special-e77874535cd54629" and row.get("group") == "MORE STAR"
                and sources.intersection({
                    "https://sukisuki-shop.com/goods/6500000005949",
                    "https://sukisuki-shop.com/goods/6500000005950",
                })):
            # The official first- and second-half posts link to the same video.
            # liveBroadcastDetails.endTimestamp is 07:45:07 UTC.
            source = "https://www.youtube.com/watch?v=ryvutB0Yzvc"
            row.update(endTime="16:45:07", streamEndSourceUrl=source)
            for slot in row.get("schedule") or []:
                if slot.get("date") == day:
                    slot["endTime"] = "16:45:07"
        elif (row.get("id") in {"special-bbba30600c15f3e2", "special-1f0e5c7e36bfe26a"} and row.get("group") == "CANDY TUNE"
              and sources.intersection({
                  "https://sukisuki-shop.com/goods/6500000006014",
                  "https://sukisuki-shop.com/goods/6500000006015",
              })):
            # The announcement changes the start only. Keep the seller's
            # printed sale cutoff until SUKISUKI confirms an extension.
            source = "https://x.com/CANDY_TUNE_/status/2134552132628152651"
            # The official player later confirmed 11:30:29 UTC as the actual
            # conclusion. Viewing availability is not an extended live slot.
            row.update(startTime="17:30", streamStartSourceUrl=source, endTime="20:30:29",
                       streamEndSourceUrl="https://www.youtube.com/watch?v=TSMfT-jHQwE")
            # The official player advertises the archive cutoff, separate
            # from both the actual stream conclusion and the bingo sale.
            row["publicViewingArchive"] = {
                "url": "https://www.youtube.com/watch?v=TSMfT-jHQwE",
                "since": day + "T17:30",
                "until": "2026-12-27T23:59",
                "source": "https://www.youtube.com/watch?v=TSMfT-jHQwE",
                "announcement": "https://x.com/CANDY_TUNE_/status/2134567859334647856",
            }
            for slot in row.get("schedule") or []:
                if slot.get("date") == day:
                    slot.update(startTime="17:30", endTime="20:30:29")
            row["urls"] = list(dict.fromkeys([*_urls(row), source]))
        changed += row != before
    return changed


def _attach_verified_online_benefit_viewing(
    events: list[dict], now: datetime | None, *, since: str, until: str,
    specs: tuple[tuple[str, str, str, str, tuple[int, ...], str, str], ...],
) -> int:
    """Attach verified viewing without changing any ticket window."""
    day, start = since.split("T", 1)
    jst = ZoneInfo("Asia/Tokyo")
    clock = now.astimezone(jst) if now is not None else None
    cutoff = datetime.fromisoformat(until).replace(tzinfo=jst)
    changed = 0
    for ident, group, title, marker, goods, vid, announcement in specs:
        sources = [f"https://sukisuki-shop.com/goods/650000000{n}" for n in goods]
        viewing = f"https://www.youtube.com/watch?v={vid}"
        # Both products explicitly say the official stream is watchable for
        # one week after its scheduled start, not one week after the sale opens.
        archive = dict(url=viewing, since=since, until=until, source=sources[-1], announcement=announcement)
        possible = [r for r in events if r.get("group") == group and _day(r) == day and (
            r.get("id") == ident or (
                r.get("entityType") == "special-event" and r.get("eventCategory") == "online-benefit"
                and r.get("startTime") == start and marker in str(r.get("title") or "")
            )
        )]
        for row in possible:
            if not set(sources).intersection(_urls(row)):
                continue
            if row.get("publicViewingArchive") != archive and (clock is None or clock <= cutoff):
                row["publicViewingArchive"] = archive
                changed += 1
        # Once an ended sale ages out of the collector, preserve viewing
        # until the seller's cutoff using a schedule-only row. Do not restore
        # sale offers or compete with any possibly matching current event.
        if not possible and clock is not None and day < clock.date().isoformat() and clock <= cutoff:
            venue = f"オンライン（{group} YouTube）"
            events.append(dict(
                id=ident, group=group, title=title, eventDate=day, eventDates=[day], eventCount=1,
                eventEndDate=day, startTime=start, venue=venue, venues=[venue],
                schedule=[dict(date=day, venue=venue, startTime=start)],
                entityType="special-event", specialEventEntityVersion=1, eventCategory="online-benefit",
                eventScope="kawaii-lab", sourceType="sukisuki", primarySource="sukisuki",
                sourceCandidates=["sukisuki"], ticketType="現在受付なし", applicationStatus="none",
                applicationDisplayMode="schedule-only", url=sources[0], urls=sources,
                offers=[], publicViewingArchive=archive,
            ))
            changed += 1
    return changed

def _attach_dec15_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    specs = (
        ("special-2a22a8b4080de09e", "SWEET STEADY", "SWEET STEADY クリスマス オンライン特典会",
         "クリスマス", (5944, 5945, 5946), "kq76OEUHOvw",
         "https://x.com/SWEET_STEADY/status/2132656895852970304"),
        ("special-3fda0894703d7b63", "CUTIE STREET", "古澤里紗 生誕 オンライン特典会",
         "古澤里紗", (5987, 5988), "J8CzHtImBoE",
         "https://x.com/sukisuki_info/status/2130195673098191167"),
    )
    return _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-15T15:00", until="2026-12-22T23:59", specs=specs[:1]
    ) + _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-15T15:00", until="2026-12-22T15:00", specs=specs[1:]
    )


def _attach_dec17_cutie_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    # The official YouTube description and both SUKISUKI products specify a
    # week of viewing from the verified 12:30 stream, not the 13:30 sale end.
    return _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-17T12:30", until="2026-12-24T12:30",
        specs=(("special-43c574a24df47a77", "CUTIE STREET",
                "CUTIE STREET クリスマス オンライン特典会", "クリスマス",
                (5951, 5952), "5b52m3axCUQ",
                "https://x.com/CUTIE_STREET_/status/2133406637553758454"),),
    )


def _attach_dec17_fruits_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    # The same seller listing serves both days. Match only the first session.
    # Use the exact cutoff in the official Day1 video description.
    return _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-17T16:00", until="2026-12-24T23:59",
        specs=(("special-5afa12d09f25d3da", "FRUITS ZIPPER",
                "FRUITS ZIPPER クリスマス オンライン特典会", "クリスマス",
                (5941,), "mgnc9XRN2gU", "https://www.youtube.com/watch?v=mgnc9XRN2gU"),),
    )


def _attach_dec18_fruits_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    # The official Day2 video gives an exact viewing deadline; it is unrelated
    # to the shared seller listing's earlier ticket deadline.
    video = "p4HeNyRVGIo"
    return _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-18T12:00", until="2026-12-25T23:59",
        specs=(("special-2892ad0c6577ac6f", "FRUITS ZIPPER",
                "FRUITS ZIPPER クリスマス オンライン特典会", "クリスマス",
                (5941,), video, f"https://www.youtube.com/watch?v={video}"),),
    )


def _attach_arai_online_benefit_viewing(events: list[dict], now: datetime | None = None) -> int:
    # The artist's scheduled player announces an exact archive cutoff.
    video = "ElRbRDSs9uQ"
    return _attach_verified_online_benefit_viewing(
        events, now, since="2026-12-18T18:00", until="2026-12-25T23:59",
        specs=(("special-e2d229e2134b641b", "MORE STAR",
                "新井心菜 生誕 オンライン特典会", "新井心菜",
                (6010, 6011), video, f"https://www.youtube.com/watch?v={video}"),),
    )


def _reconcile_fruits_new_year_2027(
    events: list[dict], *, allow_missing: bool = True,
) -> tuple[list[dict], int]:
    """Keep both official dates, FC history, and the verified public Pia round."""
    group = "FRUITS ZIPPER"
    title = "FRUITS ZIPPER 単独ライブ「お正月ZIPPER！2027」"
    annual = "https://fruitszipper.asobisystem.com/news/detail/99774"
    paid_news = "https://fruitszipper.asobisystem.com/news/detail/99831"
    venue = "LaLa arena TOKYO-BAY"
    slots = {"2027-01-16": ("15:30", "17:30", "48900"),
             "2027-01-17": ("14:00", "16:00", "48901")}
    windows = (("annual-fc", "年会費コース会員先行", "2026-12-19T12:00", "2026-12-20T23:59"),
               ("paid-fc", "FC有料会員先行（年会費・月会費）", "2026-12-21T12:00", "2026-12-23T23:59"))
    def details(day):
        return "https://fruitszipper.asobisystem.com/live_information/detail/" + slots[day][2]
    def exact(row):
        day = _day(row)
        return (row.get("group") == group and day in slots
                and any(u in _urls(row) for u in (annual, paid_news, details(day))))
    # Pia's event bundle lists this round under the bare artist name, not
    # the official show title; the official schedule indexes still list FC.
    # Anchor the exact seller lot to the exact two dates without permitting
    # an unrelated artist-name-only listing to create extra cards.
    pia = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=12458"
    bundle = "https://t.pia.jp/pia/event/event.do?eventBundleCd=b2672984"
    feature = "https://fruitszipper.asobisystem.com/feature/6243358789a6e80cb74bd2f37e755a85"
    social = "https://x.com/FRUITS_ZIPPER/status/2137546307187417578"
    def pia_days(row):
        if row.get("group") != group:
            return set()
        parsed = urlsplit(str(row.get("url") or ""))
        if (parsed.hostname != "t.pia.jp" or parsed.path != "/pia/ticketInformation.do"
                or parse_qs(parsed.query).get("lotRlsCd") != ["12458"]):
            return set()
        days = {_day(row), *(str(d)[:10] for d in row.get("eventDates") or []),
                *(str(d.get("date") or "")[:10] for d in row.get("schedule") or [] if isinstance(d, dict))}
        days.discard("")
        return days if days and days <= slots.keys() else set()
    pia_rows = [(row, pia_days(row)) for row in events if pia_days(row)]
    pia_anchor = bool(pia_rows) or any(
        exact(row) and row.get("sourceType") == "official-schedule" and row.get("url") == details(_day(row))
        for row in events
    )
    if not allow_missing and not any(exact(row) for row in events) and not pia_rows:
        return events, 0
    out = []
    for row in events:
        if pia_days(row):
            continue
        day = _day(row)
        if row.get("group") == group and day in slots:
            opened, starts, _ = slots[day]
            if exact(row) and not row.get("offers") and any(
                (row.get("applyStart"), row.get("applyEnd")) == (begin, end)
                for _, _, begin, end in windows
            ):
                # The release guard may restore the generic duplicate from
                # the preceding refresh. Reconcile again at the render boundary.
                continue
            name = unicodedata.normalize("NFKC", str(row.get("eventTitle") or row.get("title") or ""))
            if exact(row) or "お正月ZIPPER!2027" in re.sub(r"\s+", "", name):
                row = {**row, "title": title, "eventTitle": title, "venue": venue,
                       "eventScope": "kawaii-lab", "openTime": opened, "startTime": starts,
                       "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": starts}]}
        out.append(row)
    for day, (opened, starts, _) in slots.items():
        schedule = details(day)
        for suffix, label, begin, end in windows:
            url = annual if suffix == "annual-fc" else paid_news
            sources = [annual, schedule] if suffix == "annual-fc" else [paid_news, schedule]
            out.append({
                "id": f"fruits-oshogatsu-2027-{day[-2:]}-{suffix}", "group": group,
                "title": title, "eventTitle": title, "eventDate": day, "venue": venue,
                "openTime": opened, "startTime": starts,
                "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": starts}],
                "eventScope": "kawaii-lab", "ticketType": label, "ticketProvider": "official",
                "url": url, "urls": sources, "officialScheduleUrl": schedule,
                "sourceType": "official-ticket", "primarySource": "official",
                "sourceChannel": "known-official-correction",
                "sourcePublishedAt": "2026-12-19" if suffix == "annual-fc" else "2026-12-21",
                "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
                "applicationWindowVerified": True, "applicationWindowSource": url,
                "deadlineVerified": True, "deadlineSource": url, "applicationDisplayMode": "band",
            })
    if pia_anchor:
        for day, (opened, starts, _) in slots.items():
            old = [r for r, days in pia_rows if day in days]
            states = [str(r.get("applicationStatus") or "").lower() for r in old]
            closed = next((s for s in states if s in {"sold_out", "sold-out", "closed", "ended"}), None)
            out.append({
                "id": f"fruits-oshogatsu-2027-{day[-2:]}-pia-12458", "group": group,
                "title": title, "eventTitle": title, "eventDate": day, "venue": venue,
                "openTime": opened, "startTime": starts,
                "schedule": [{"date": day, "venue": venue, "openTime": opened, "startTime": starts}],
                "eventScope": "kawaii-lab", "ticketType": "プレリザーブ",
                "ticketProvider": "pia", "applicationStatus": closed or "open",
                "url": pia, "urls": [pia, bundle, feature, social, details(day)],
                "officialScheduleUrl": details(day), "sourceType": "official-ticket",
                "primarySource": "official", "sourceChannel": "known-official-correction",
                "applyStart": "2026-12-24T12:00", "applyEnd": "2027-01-04T23:59",
                "applicationStartVerified": True, "applicationWindowVerified": True,
                "applicationWindowSource": pia, "deadlineVerified": True, "deadlineSource": pia,
                "applicationDisplayMode": "band", "resultDate": "2027-01-08T20:00",
                "resultDateSource": pia, "resultDeliveryNotice": "20:00頃から順次",
            })
    return out, int(out != events)


def _reconcile_more_star_eighth_general(events: list[dict]) -> tuple[list[dict], int]:
    """Use the exact Pia round rather than the promoter's start-only fallback."""
    day, begin, end = MORE_STAR_8TH_DAY, "2026-12-19T18:00", "2026-12-21T23:59"
    title, venue = "MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜", "東京都 ヒューリックホール東京"
    anchor = "https://morestar.asobisystem.com/live_information/detail/48348"
    via = "https://red-hot.ne.jp/play/detail.php?pid=py29002"
    direct = "https://t.pia.jp/pia/ticketInformation.do?eventCd=2644493&rlsCd=001"
    short = "https://w.pia.jp/t/morestar-8th-christmas/"
    aliases = {direct, short, "https://t.pia.jp/pia/event/event.do?eventCd=2644493&rlsCd=001"}
    announcement = "https://x.com/MORE_STAR_/status/2134212159202873617"

    def occurrence(row):
        return (row.get("group") == "MORE STAR" and _day(row) == day
                and "単独ライブ 8th STAR" in str(row.get("eventTitle") or row.get("title") or ""))

    if not any(occurrence(row) and anchor in _urls(row) for row in events):
        return events, 0

    def same_sale(row):
        if not occurrence(row) or "一般" not in str(row.get("ticketType") or ""):
            return False
        url = str(row.get("url") or "").replace("&amp;", "&")
        return url in aliases or (url == via and row.get("applyStart") == begin)

    matched = [row for row in events if same_sale(row)]
    closed = next((row for row in matched if row.get("soldOutObserved")
                   or row.get("applicationStatus") in {"sold_out", "sold-out", "closed", "ended"}), {})
    sale = {
        "id": "known-more-star-8th-20261222-pia-general", "group": "MORE STAR",
        "title": title, "eventTitle": title, "eventDate": day, "venue": venue,
        "openTime": "17:00", "startTime": "18:00", "eventScope": "kawaii-lab",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:00"}],
        "ticketType": "一般発売", "ticketProvider": "pia", "url": direct,
        "urls": [direct, short, via, anchor, announcement], "officialScheduleUrl": anchor,
        "sourceType": "pia", "primarySource": "pia", "sourceChannel": "known-official-correction",
        "applyStart": begin, "applyEnd": end, "applicationStartVerified": True,
        "applicationWindowVerified": True, "applicationWindowSource": direct,
        "deadlineVerified": True, "deadlineSource": direct,
        **({"applicationStatus": closed.get("applicationStatus") or "sold_out"} if closed else {}),
        **({"soldOutObserved": True} if closed.get("soldOutObserved") else {}),
    }
    out = [row for row in events if not same_sale(row)] + [sale]
    return out, int(out != events)


def _add_more_star_eighth_merchandise_notice(events: list[dict]) -> tuple[list[dict], int]:
    """Attach the day's walk-up goods notice; it is not a ticket or a CD sale."""
    day, group = "2026-12-22", "MORE STAR"
    schedule = "https://morestar.asobisystem.com/live_information/detail/48348"
    article = "https://morestar.asobisystem.com/news/detail/99837"
    ident = "more-star-8th-20261222-venue-merchandise"
    title = "MORE STAR 単独ライブ 8th STAR〜きらきらクリスマス会☆〜"
    venue = "東京都 ヒューリックホール東京"
    same_day = [r for r in events if _day(r) == day and r.get("group") == group]
    old = [r for r in same_day if r.get("id") == ident or r.get("url") == article]
    if not any(r not in old and schedule in _urls(r)
               and "単独ライブ 8th STAR" in str(r.get("eventTitle") or r.get("title") or "")
               and "ヒューリックホール東京" in str(r.get("venue") or "") for r in same_day):
        return events, 0
    row = {
        "id": ident, "group": group, "title": title, "eventTitle": title,
        "eventDate": day, "venue": venue, "openTime": "17:00", "startTime": "18:00",
        "schedule": [{"date": day, "venue": venue, "openTime": "17:00", "startTime": "18:00"}],
        "url": article, "urls": [article, schedule], "officialScheduleUrl": schedule,
        "ticketType": "会場グッズ販売", "ticketProvider": "official",
        "applicationStatus": "observed", "applicationDisplayMode": "notice-only",
        "ticketNotice": "先行販売 14:00〜16:30予定。先行販売は公演チケット不要。開演中・終演後も販売予定（在庫・当日の案内を確認）。",
        "sourceType": "official-ticket", "sourceChannel": "known-official-correction",
        "primarySource": "official", "eventScope": "kawaii-lab",
    }
    if old == [row]:
        return events, 0
    return [r for r in events if r not in old] + [row], 1


def apply_payload(payload: dict) -> tuple[dict, dict]:
    out = deepcopy(payload)
    events, report = apply_known_corrections(
        out.get("events") or [], include_missing_verified=True
    )
    events, report["fruitsNewYearAnnualPresaleReconciled"] = _reconcile_fruits_new_year_2027(events)
    events, report["ssuggoiLovezDayTicketAdded"] = _add_ssuggoi_lovez_day_ticket(events)
    events, report["cutieDecemberMakeupStreamsReconciled"] = _reconcile_cutie_december_makeup_streams(events)
    events, report["december9PiaAdmissionsUpserted"] = _upsert_december9_pia_admissions(events)
    events, report["moreStarEighthGeneralReconciled"] = _reconcile_more_star_eighth_general(events)
    events, report["moreStarEighthMerchandiseNoticed"] = _add_more_star_eighth_merchandise_notice(events)
    report["sakuraiSecondSoloFactsEnriched"] = _enrich_sakurai_solo_time_and_notice(events)
    events, report["recordAwardsAudienceReconciled"] = _reconcile_record_awards_audience(events)
    events, report["candyExternalAdmissionReconciled"] = _reconcile_candy_external_admission(events)
    report["shiraishiBirthdayPpvAdded"] += _attach_shiraishi_birthday_ppv(events, allow_missing_anchor=True)
    report["christmasSessionDay2PpvAdded"] += _attach_christmas_session_day2_ppv(
        events, allow_missing_anchor=True,
    )
    report["sanoBirthdayPpvAdded"] = _attach_sano_birthday_ppv(events)
    report["murakawaBirthdayPpvAdded"] = _attach_murakawa_birthday_ppv(events)
    report["sweetSnowSparkleTokyoPpvAdded"] = _attach_sweet_snow_sparkle_tokyo_ppv(events, allow_missing_anchor=True)
    report["candyCircusFinalPpvAdded"] = _attach_candy_circus_final_ppv(events)
    report["fruitsSecretCodeTokyoPpvAdded"] = _attach_fruits_secret_code_tokyo_ppv(events)
    report["moreStarAnniversaryPpvAdded"] = _attach_more_star_anniversary_ppv(events)
    report["shiraishiOnlineBenefitViewingAttached"] = _attach_shiraishi_online_benefit_viewing(events)
    report["dec20OnlineBenefitTimesReconciled"] = _reconcile_dec20_online_benefit_times(events)
    report["dec15OnlineBenefitViewingAttached"] = _attach_dec15_online_benefit_viewing(events)
    report["dec17CutieOnlineBenefitViewingAttached"] = _attach_dec17_cutie_online_benefit_viewing(events)
    report["dec17FruitsOnlineBenefitViewingAttached"] = _attach_dec17_fruits_online_benefit_viewing(events)
    report["candyDecemberLineupNoticeAttached"] = _attach_candy_december_lineup_notice(events)
    report["dec18FruitsOnlineBenefitViewingAttached"] = _attach_dec18_fruits_online_benefit_viewing(events)
    report["araiOnlineBenefitViewingAttached"] = _attach_arai_online_benefit_viewing(events)
    out["events"] = events
    if isinstance(out.get("pendingReview"), list):
        out["pendingReview"] = [
            item for item in out["pendingReview"]
            if not isinstance(item, dict) or item.get("url") not in MERRY_KAWAII_RETAIL_ARTICLES
        ]
    return out, report


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply verified calendar corrections before publication")
    parser.add_argument("--data", type=Path, default=DATA_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    payload = json.loads(args.data.read_text(encoding="utf-8"))
    corrected, report = apply_payload(payload)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.check:
        args.data.write_text(json.dumps(corrected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
