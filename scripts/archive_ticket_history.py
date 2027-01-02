#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo
from apply_known_schedule_corrections import (
    ANNX_EARLY_PIA, ANNX_FC_ARTICLE, ANNX_FC_EVIDENCE, ANNX_FC_WINDOW,
    FRUITS_STADIUM_NEWS, FRUITS_STADIUM_SHOWS, FRUITS_STADIUM_WINDOW,
    _reconcile_tgc_spring_runway,
    repair_candy_oita_eplus_link,
    repair_cutie_upgrade_reception,
    repair_pia_result_notice,
    repair_sweet_shiraishi_central_fc,
)

LIVE_PATH = Path("data/live-events.json")
HISTORY_PATH = Path("data/ticket-history.json")
REGISTRY_PATH = Path("data/ticket-source-registry.json")
JST = ZoneInfo("Asia/Tokyo")

SPECIAL_CATEGORIES = {
    "release-event",
    "large-benefit",
    "benefit-event",
    "online-benefit",
}


def load_json(path: Path, fallback: dict | None = None) -> dict:
    if not path.exists():
        return dict(fallback or {})
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(fallback or {})
    return value if isinstance(value, dict) else dict(fallback or {})


def clean(value: object) -> str:
    return str(value or "").strip()



def canonical_source_url(url: str) -> str:
    text = clean(url)
    if not text:
        return ""
    try:
        parsed = urlparse(text)
    except ValueError:
        return text
    host = (parsed.hostname or "").lower()
    tracking = {"p1", "fbclid", "gclid", "_ga"}
    pairs = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        lower = key.lower()
        if lower in tracking or lower.startswith("utm_"):
            continue
        pairs.append((key, value))
    query = urlencode(pairs, doseq=True)
    netloc = parsed.netloc.lower() if host else parsed.netloc
    return urlunparse((parsed.scheme.lower(), netloc, parsed.path, parsed.params, query, ""))


def source_key_for_url(url: str, registry: dict) -> str | None:
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    rules = registry.get("hostRules") or {}
    if host in rules:
        return str(rules[host])
    for known_host, key in rules.items():
        if host.endswith("." + str(known_host).lower()):
            return str(key)
    # A single organizer page can be verified without trusting its entire host.
    return (registry.get("exactUrlRules") or {}).get(str(url or "").strip())


def source_config(source_key: str | None, registry: dict) -> dict:
    if not source_key:
        return {}
    value = (registry.get("sources") or {}).get(source_key)
    return value if isinstance(value, dict) else {}


def candidate_urls(event: dict) -> list[str]:
    values: list[str] = []
    for key in ("applicationWindowSource", "deadlineSource", "url"):
        value = clean(event.get(key))
        if value and value not in values:
            values.append(value)
    for value in event.get("urls") or []:
        text = clean(value)
        if text and text not in values:
            values.append(text)
    return values


def choose_direct_source(event: dict, registry: dict) -> tuple[str | None, str | None]:
    for url in candidate_urls(event):
        key = source_key_for_url(url, registry)
        config = source_config(key, registry)
        if key and config.get("publishPolicy") == "direct":
            return url, key
    return None, None


def event_dates(event: dict) -> list[str]:
    result: list[str] = []
    schedule = event.get("schedule")
    if isinstance(schedule, list):
        for row in schedule:
            if isinstance(row, dict):
                day = clean(row.get("date"))[:10]
                if day and day not in result:
                    result.append(day)
    dates = event.get("eventDates")
    if isinstance(dates, list):
        for value in dates:
            day = clean(value)[:10]
            if day and day not in result:
                result.append(day)
    if not result:
        day = clean(event.get("eventDate"))[:10]
        if day:
            result.append(day)
    return result


def title_for(event: dict) -> str:
    return clean(event.get("eventTitle") or event.get("displayTitle") or event.get("title"))


def window_completeness(event: dict) -> str:
    start = bool(clean(event.get("applyStart")))
    end = bool(clean(event.get("applyEnd")))
    if start and end:
        return "full"
    if start:
        return "start-only"
    if end:
        return "end-only"
    return "missing"


def verification_level(event: dict, source_key: str, registry: dict) -> str:
    if event.get("applicationWindowVerified") is True and event.get("deadlineVerified") is True:
        return "verified-fields"
    config = source_config(source_key, registry)
    if (config.get("kind") == "official"
            and window_completeness(event) == "start-only"
            and event.get("applicationStartVerified") is True):
        return "direct-official-start-only"
    if config.get("kind") == "official" and window_completeness(event) == "full":
        return "direct-official"
    if event.get("applicationWindowVerified") is True or event.get("deadlineVerified") is True:
        return "partially-verified-fields"
    return "direct-source-observation"


def publishable(event: dict, source_key: str, registry: dict) -> bool:
    config = source_config(source_key, registry)
    if config.get("publishPolicy") != "direct":
        return False
    if window_completeness(event) == "missing":
        return False
    if event.get("applicationWindowVerified") is True or event.get("deadlineVerified") is True:
        return True
    if (config.get("kind") == "official"
            and window_completeness(event) == "start-only"
            and event.get("applicationStartVerified") is True):
        return True
    return config.get("kind") == "official" and window_completeness(event) == "full"


def history_identity(event: dict, source_url: str, source_key: str, day: str) -> str:
    source_url = canonical_source_url(source_url)
    parts = (
        clean(event.get("group")),
        title_for(event),
        day,
        clean(event.get("ticketType")),
        clean(event.get("ticketProvider") or event.get("primarySource") or source_key),
        source_url,
    )
    if event.get("startTime"):
        parts += (clean(event["startTime"]),)
    return hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()[:20]


def snapshot_window(event: dict) -> dict:
    return {
        "applyStart": event.get("applyStart"),
        "applyEnd": event.get("applyEnd"),
        "resultDate": event.get("resultDate"),
        "resultDateSource": event.get("resultDateSource"),
        "resultDeliveryNotice": event.get("resultDeliveryNotice"),
        "paymentEnd": event.get("paymentEnd"),
    }


def _stadium_annual_show(event: dict, source_url: str, day: str) -> tuple[str, str, str] | None:
    if (source_url == FRUITS_STADIUM_NEWS and event.get("group") == "FRUITS ZIPPER"
            and (event.get("ticketProvider") or event.get("primarySource")) == "official"
            and event.get("ticketType") in {"FC先行", "年会費コース会員先行"}
            and (event.get("applyStart"), event.get("applyEnd")) == FRUITS_STADIUM_WINDOW):
        return FRUITS_STADIUM_SHOWS.get(day)
    return None


def make_entry(event: dict, source_url: str, source_key: str, day: str, registry: dict, now: str) -> dict:
    source_url = canonical_source_url(source_url)
    config = source_config(source_key, registry)
    # The bundled observation carries Kobe Day 1's title and start time.
    # Project before keying: both fields participate in history_identity.
    show = _stadium_annual_show(event, source_url, day)
    if show and len(event_dates(event)) > 1:
        _, venue, start = show
        event = dict(event, eventTitle="5周年スタジアムツアー@" + venue,
                     venue=venue, startTime=start)
    return {
        "id": history_identity(event, source_url, source_key, day),
        "group": event.get("group"),
        "participants": event.get("participants") or [],
        "eventTitle": title_for(event),
        "eventDate": day,
        "startTime": event.get("startTime"),
        "venue": event.get("venue"),
        "ticketType": event.get("ticketType"),
        "ticketProvider": event.get("ticketProvider") or event.get("primarySource") or source_key,
        "saleFamily": event.get("saleFamily"),
        "applicationStatus": event.get("applicationStatus"),
        "sourceObservedAt": event.get("sourceObservedAt"),
        "applyStart": event.get("applyStart"),
        "applyEnd": event.get("applyEnd"),
        "resultDate": event.get("resultDate"),
        "paymentEnd": event.get("paymentEnd"),
        "sourceKey": source_key,
        "sourceLabel": config.get("label") or source_key,
        "sourceUrl": source_url,
        "sourcePublishedAt": event.get("sourcePublishedAt"),
        "verificationLevel": verification_level(event, source_key, registry),
        "windowCompleteness": window_completeness(event),
        "publishable": publishable(event, source_key, registry),
        "flowEligible": clean(event.get("eventCategory")) not in SPECIAL_CATEGORIES,
        "eventCategory": event.get("eventCategory"),
        "firstSeenAt": now,
        "lastSeenAt": now,
        "observedWindows": [snapshot_window(event)],
    }


def merge_entry(existing: dict, incoming: dict, now: str) -> dict:
    out = dict(existing)
    old_window = {
        "applyStart": out.get("applyStart"),
        "applyEnd": out.get("applyEnd"),
        "resultDate": out.get("resultDate"),
        "paymentEnd": out.get("paymentEnd"),
    }
    new_window = {
        "applyStart": incoming.get("applyStart"),
        "applyEnd": incoming.get("applyEnd"),
        "resultDate": incoming.get("resultDate"),
        "paymentEnd": incoming.get("paymentEnd"),
    }
    observations = [x for x in out.get("observedWindows") or [] if isinstance(x, dict)]
    if old_window not in observations:
        observations.append(old_window)
    if new_window not in observations:
        observations.append(new_window)

    for key, value in incoming.items():
        if key in {"firstSeenAt", "observedWindows"}:
            continue
        if value not in (None, "", []):
            out[key] = value
    out["firstSeenAt"] = existing.get("firstSeenAt") or incoming.get("firstSeenAt") or now
    out["lastSeenAt"] = now
    out["observedWindows"] = observations
    return out


# Verified tour notices: preserve the original evidence without showing a
# dateline, first performance, or superseded opening hour as another sale.
_TOUR_WINDOW_ERRORS = {
    ("FRUITS ZIPPER", "https://fruitszipper.asobisystem.com/news/detail/80267",
     "チケット受付", "2026-05-26", "2026-05-26T18:00"),
    ("FRUITS ZIPPER", "https://kawaiilab.asobisystem.com/news/detail/81419",
     "KAWAII LAB. FC先行", "2026-06-09", "2026-06-09T18:00"),
    ("SWEET STEADY", "https://kawaiilab.asobisystem.com/news/detail/92173",
     "KAWAII LAB. FC先行", "2026-10-07", "2026-10-07T12:00"),
    ("SWEET STEADY", "https://sweetsteady.asobisystem.com/news/detail/87795",
     "SWEET STEADY FC先行", "2026-08-23T20:00", "2026-11-13"),
    # NEWS 89498 explicitly moved this round to 20:00.
    ("SWEET STEADY", "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026",
     "FC先行", "2026-09-19T12:00", "2026-09-28T23:59"),
}


def retract_known_upgrade_misclassification(entry: dict) -> dict:
    source = entry.get("sourceUrl")
    window = (entry.get("applyStart"), entry.get("applyEnd"))
    # Keep incorrect bundle observations for audit, not as additional sales.
    show = _stadium_annual_show(entry, source, entry.get("eventDate"))
    if show and ((entry.get("startTime") == "18:00" and show[2] == "17:30")
                 or ("神戸" in title_for(entry) and "MUFG" in show[1])):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "Stadium bundle inherited Kobe Day 1 metadata for another show", "sourceUrl": show[0],
        })
    # The old parser used the performance year for undated month/day
    # presales. The MORE STAR index even joined the Dec cutoff to the first
    # show in the list. Do not hide legitimate post-show archive/PPV sales.
    ms_schedule = "https://morestar.asobisystem.com/live_information/detail/"
    fz_schedule = "https://fruitszipper.asobisystem.com/live_information/detail/"
    # 47281 says "販売期間：〜12/13(日)23:59". The archive predates the
    # deadline-only parser fix. Pia 2643345/001 is the real Dec 7-13 sale.
    if (source == ms_schedule + "47281" and entry.get("group") == "MORE STAR"
            and entry.get("eventDate") == "2026-12-14" and entry.get("ticketType") == "一般発売"
            and window == ("2026-12-13T23:59", None)):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "General-sale cutoff mistaken for another opening", "sourceUrl": source,
        })
    if (entry.get("group") == "MORE STAR" and entry.get("ticketType") == "FC先行"
            and entry.get("eventDate") == "2027-06-22"
            and source in {ms_schedule + i for i in ("48831", "48832", "48833")}
            and window == ("2027-12-22T23:59", "2028-06-22")):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "FC cutoff and first tour date misread as a new presale",
            "sourceUrl": "https://morestar.asobisystem.com/news/detail/98312",
        })
    if (entry.get("group") == "FRUITS ZIPPER" and entry.get("ticketType") == "チケット受付"
            and (source, entry.get("eventDate"), *window) in {
                (fz_schedule+"47619", "2027-01-10", "2027-11-17T18:00", "2027-11-22T23:59"),
                (fz_schedule+"48551", "2027-04-17", "2027-12-10T18:00", "2027-12-21T23:59"),
            }):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "Prior-year presale misdated after performance", "sourceUrl": source,
        })
    if (entry.get("group"), source, entry.get("ticketType"), *window) in _TOUR_WINDOW_ERRORS:
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "Incorrect or superseded tour application period",
            "sourceUrl": ("https://sweetsteady.asobisystem.com/news/detail/89498"
                          if window[0] == "2026-09-19T12:00" else source),
        })
    # Both resale notices list all four shows. Nov 11-12 applies to Atsugi
    # alone, not Sakai, Nagoya or Ariake. Keep each show's own resale.
    if (entry.get("group") == "SWEET STEADY" and entry.get("eventDate") in
            {"2026-12-03", "2026-12-06", "2026-12-18"}
            and entry.get("ticketType") in {"リセール", "公式リセール"}
            and source in {"https://sweetsteady.asobisystem.com/news/detail/92636",
                           "https://kawaiilab.asobisystem.com/news/detail/93156"}
            and window == ("2026-11-11T10:00", "2026-11-12T23:59")):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "Atsugi resale misattached to a December Snow Sparkle performance",
            "sourceUrl": source,
        })
    # The old bundle-wide label survived beside the corrected entry because
    # ticketType is part of history_identity. The timeline picked that alias
    # first. Preserve its ID, but show only the verified プレリザーブ for Pia
    # 44981. November's actual プレイガイド最速先行 (38202) is a separate lot.
    if (source == "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=44981"
            and entry.get("ticketProvider") == "pia" and entry.get("ticketType") == "プレイガイド最速先行"
            and entry.get("group") in {"KAWAII LAB.合同", "FRUITS ZIPPER"}
            and window == ("2026-12-02T12:00", "2026-12-17T23:59")
            and entry.get("eventDate") in {"2027-01-30", "2027-01-31", "2027-02-13", "2027-02-14",
                                          "2027-02-20", "2027-02-21", "2027-03-20", "2027-03-21",
                                          "2027-04-03", "2027-04-04"}):
        return dict(entry, publishable=False, flowEligible=False, classificationCorrection={
            "reason": "Fifth tour Pia 44981 is プレリザーブ, not the November presale", "sourceUrl": source,
        })
    # The official Budokan page originally contributed just the deadline.
    # Keep its observation and ID; use the matching verified first window so
    # the timeline groups it with Pia 53546, not the later 25190 draw.
    if (entry.get("group") == "SWEET STEADY" and entry.get("eventDate") == "2027-03-04"
            and entry.get("startTime") == "18:30" and entry.get("ticketType") == "プレリザーブ"
            and entry.get("ticketProvider") == "pia" and window == (None, "2026-12-21T23:59")
            and source == "https://sweetsteady.asobisystem.com/feature/sweetsteady_3rdanniversarylive_NipponBudokan"):
        return dict(entry, applyStart="2026-12-12T18:00", windowCompleteness="full",
                    windowEvidenceUrl="https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=53546",
                    applicationStatus="ended", verificationLevel="verified-fields")
    # Retain the raw observedWindows and legacy IDs. Two title spellings of
    # this FC announcement exist, separately from the simultaneous Pia sale.
    if (entry.get("sourceUrl") == ANNX_FC_ARTICLE and entry.get("group") == "FRUITS ZIPPER"
            and entry.get("eventDate") == "2027-01-23" and entry.get("ticketType") == "FC先行"
            and entry.get("applyStart") in ANNX_FC_WINDOW and entry.get("applyEnd") == ANNX_FC_WINDOW[1]):
        return dict(entry, applyStart=ANNX_FC_WINDOW[0], windowEvidenceUrl=ANNX_FC_EVIDENCE)
    # CLOSET date-range inventory is not a concert. The old parser put the
    # end of the range in the venue and sometimes rolled the year forward.
    venue = clean(entry.get("venue"))
    if (entry.get("sourceKey") == "lawson" and "KAWAII CLOSET 2026" in clean(entry.get("eventTitle"))
            and venue.startswith(("~", "・")) and "入場分" in venue):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "Exhibition admission inventory range misread as a performance",
                        "sourceUrl": "https://kawaiilab.asobisystem.com/news/detail/96032",
                    })
    # The rolling index combined an unrelated September time with the
    # first Miyagi concert date. Keep the observations, not a phantom sale.
    rolling = "https://fruitszipper.asobisystem.com/news/detail/43696"
    if (canonical_source_url(clean(entry.get("sourceUrl"))) == rolling
            and clean(entry.get("group")) == "FRUITS ZIPPER"
            and clean(entry.get("ticketType")) == "FC先行"
            and clean(entry.get("applyStart")) == "2026-09-15T01:00"
            and clean(entry.get("applyEnd")) == "2027-01-30"):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "Tour opening date misread as application cutoff in multi-show index",
                        "sourceUrl": rolling,
                        "scheduleSourceUrl": "https://kawaiilab.asobisystem.com/news/detail/92410",
                    })
    withdrawn = "https://fruitszipper.asobisystem.com/news/detail/99831"
    if (
        canonical_source_url(clean(entry.get("sourceUrl"))) == withdrawn
        and clean(entry.get("group")) == "FRUITS ZIPPER"
        and clean(entry.get("eventDate")) == "2027-01-16"
        and clean(entry.get("ticketType")) == "チケット受付"
        and clean(entry.get("applyEnd")) == "2027-01-03"
    ):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "withdrawn article resolved to homepage; adjacent goods window was not admission",
                        "sourceUrl": withdrawn,
                        "windowSourceUrl": "https://fruitszipper.asobisystem.com/news/detail/99882",
                    })
    more_star_summary = "https://morestar.asobisystem.com/news/detail/67975"
    if (
        canonical_source_url(clean(entry.get("sourceUrl"))) == more_star_summary
        and clean(entry.get("group")) == "MORE STAR"
        and clean(entry.get("applyStart")) == "2026-07-26T12:00"
        and clean(entry.get("applyEnd")) == "2026-08-02T23:59"
        and clean(entry.get("eventDate")) not in {"2026-12-12", "2026-12-13"}
    ):
        # This archived observation came from applying the Christmas SESSION
        # window to every date in an index. Keep it for audit but hide it from
        # public ticket-flow history without touching either Christmas date.
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "Christmas SESSION window was misattached to another event from a ticket index",
                        "sourceUrl": more_star_summary,
                        "windowSourceUrl": "https://morestar.asobisystem.com/news/detail/85449",
                    })
    link_probe = dict(entry, url=entry.get("sourceUrl"), provider="eplus" if entry.get("sourceKey") == "eplus" else "")
    corrected_link = repair_candy_oita_eplus_link(link_probe, entry.get("group"), entry.get("eventDate"), entry.get("startTime"))
    if corrected_link.get("url") != link_probe.get("url"):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "Fukuoka reception wrongly attached to the Oita occurrence",
                        "correctSourceUrl": corrected_link["url"], "sourceUrl": corrected_link["url"],
                    })
    central_article = "https://kawaiilab.asobisystem.com/news/detail/92282"
    central_probe = dict(entry, url=entry.get("sourceUrl"))
    if repair_sweet_shiraishi_central_fc(central_probe).get("ticketType") != entry.get("ticketType"):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "central FC reception mislabeled as a separate group FC reception",
                        "correctTicketType": "KAWAII LAB. FC先行", "sourceUrl": central_article,
                    })
    furusawa_upgrade_article = "https://cutiestreet.asobisystem.com/news/detail/92297"
    if (clean(entry.get("sourceUrl")) == furusawa_upgrade_article
            and clean(entry.get("ticketType")) == "年会費コース会員先行"):
        return dict(entry, publishable=False, flowEligible=False,
                    classificationCorrection={
                        "reason": "upgrade notice cannot support an annual-fee ticket sale",
                        "correctTicketType": "アップグレード抽選",
                        "sourceUrl": furusawa_upgrade_article,
                    })
    # Permanent history keeps the original observation, but must not continue
    # presenting an eligibility condition as a real, currently open FC sale.
    article = "https://cutiestreet.asobisystem.com/news/detail/92733"
    source = clean(entry.get("sourceUrl"))
    title = title_for(entry)
    if source not in {article, "https://cutiestreet.asobisystem.com/feature/autumntour"}:
        return entry
    if not ("ARENA TOUR 2026" in title and "AUTUMN" in title):
        return entry
    probe = dict(entry, url=article)
    if repair_cutie_upgrade_reception(probe).get("ticketType") == entry.get("ticketType"):
        return entry
    out = dict(entry)
    out.update({"publishable": False, "flowEligible": False,
                "classificationCorrection": {
                    "reason": "annual FC wording is prior-purchaser eligibility, not another reception",
                    "correctTicketType": "アップグレード抽選", "sourceUrl": article,
                }})
    return out


def shizuoka_ticket_history(performance: dict) -> dict:
    """Use the organizer's closed rounds only in the archive, never as live applications."""
    organizer = "https://tgc.girlswalker.com/shizuoka/2027/"
    ticket = organizer + "ticket/"
    anchor = "https://fruitszipper.asobisystem.com/live_information/detail/47463"
    title = "SDGs推進 TGC しずおか 2027"
    if not (performance.get("eventDate") == "2027-01-09" and performance.get("startTime") == "14:00"
            and performance.get("group") == "KAWAII LAB.合同" and performance.get("eventScope") == "external"
            and title in clean(performance.get("title"))
            and {anchor, organizer}.intersection(candidate_urls(performance))):
        return performance
    # Multiple channels have identical windows. Dates and artists must not
    # leak into the following day's KAWAII LAB. COLLECTION at the same venue.
    phases = [
        ("静岡市民先行（抽選）", "official", "08-22T10:00", "08-28", "09-04T15:00"),
        ("TGC Premium会員先行（先着）", "official", "08-22T10:00", "08-28", None),
        ("TGC CARD先行（先着）", "tgc-card", "08-29T10:00", "10-23", None),
        ("d ticket先行（先着）", "d-ticket", "08-29T10:00", "10-23", None),
        ("TGC公式LINE先行 第一弾（先着）", "official", "09-12T10:00", "10-02", None),
        ("TGC公式LINE先行 第二弾（先着）", "official", "10-03T10:00", "10-23", None),
        ("ticket board先行（先着）", "ticket-board", "10-03T10:00", "10-23", None),
        ("第1弾アップグレード抽選（ticket board）", "ticket-board", "10-24T10:00", "11-01", "11-10T15:00"),
        ("第1弾アップグレード抽選（d ticket）", "d-ticket", "10-24T10:00", "11-01", "11-10T15:00"),
    ]
    offers = list(performance.get("offers") or [])
    for label, vendor, start, end, result in phases:
        offers.append(dict(ticketType=label, ticketProvider=vendor, url=ticket,
                           applyStart=f"2026-{start}", applyEnd=f"2026-{end}T23:59",
                           applicationStatus="ended", resultDate=f"2026-{result}" if result else None,
                           applicationWindowSource=ticket, applicationWindowVerified=True,
                           deadlineSource=ticket, deadlineVerified=True))
    # Same seller as the October general sale, but a different December
    # allocation. The advertised cutoff is not proof of availability.
    offers.append(dict(ticketType="追加販売（先着・ticket board）", ticketProvider="ticket-board",
                       url="https://ticket.tickebo.jp/show/event.html?info=16467",
                       applyStart="2026-12-26T10:00", applyEnd="2027-01-08T23:59",
                       applicationStatus="sold_out", applicationWindowSource=ticket,
                       deadlineSource="https://ticket.tickebo.jp/show/event.html?info=16467",
                       applicationWindowVerified=True, deadlineVerified=True))
    # The card replaces the 'by TOKYO GIRLS COLLECTION' suffix with the cast.
    return dict(performance, title=title, offers=offers)


def nagoya_day2_history(performance: dict, now: str) -> dict:
    """Record the Dolphins' priority phase, not another current purchase button."""
    # The official DAY2 seller lists both openings. Neither it nor the league
    # gives an exact cutoff for club priority. Do not infer one from Dec 2.
    url = "https://ticket.bleague.jp/clubs/bl/events/zimKhgBF9leQiBNBn6As"
    terms = "https://www.bleague.jp/all-stargame2027/ticket/"
    if not (performance.get("eventDate") == "2027-01-16" and performance.get("group") == "CANDY TUNE"
            and performance.get("startTime") == "14:00" and performance.get("eventScope") == "external"
            and "B.LEAGUE ALL-STAR GAME WEEKEND 2027 IN AICHI-NAGOYA DAY2" in clean(performance.get("title"))
            and now[:16] >= "2026-12-02T19:15"):
        return performance
    offers = [o for o in performance.get("offers") or [] if isinstance(o, dict)]
    start = "2026-12-01T19:15"
    if not any(o.get("url") == url and o.get("applicationWindowSource") == terms
               and o.get("applicationWindowVerified") is True and o.get("applyStart") == "2026-12-02T19:15"
               for o in offers) or any(o.get("applyStart") == start for o in offers):
        return performance
    prior = dict(ticketType="名古屋ダイヤモンドドルフィンズFC会員先行販売（DAY2）",
                 ticketProvider="official", url=url, applyStart=start,
                 applicationStatus="presale_held", applicationStartVerified=True,
                 applicationWindowVerified=True, applicationWindowSource=terms)
    return dict(performance, offers=[*offers, prior])


def _japan_jam_first_source(row: dict, registry: dict) -> dict:
    # The artist page confirms the performance, not the lottery dates.
    # Migrate the legacy fallback before keying so a fresh observation of
    # the organizer page cannot create a second copy of this same draw.
    url = "https://japanjam.jp/2027/ticket/"
    if (row.get("sourceUrl") != "https://cutiestreet.asobisystem.com/live_information/detail/48842"
            or row.get("sourceKey") != "group-official" or row.get("group") != "CUTIE STREET"
            or row.get("eventDate") != "2027-05-01" or row.get("ticketType") != "第1次抽選先行"
            or row.get("applyStart") != "2026-12-18T15:00" or row.get("applyEnd") != "2026-12-21T16:00"):
        return row
    key = source_key_for_url(url, registry)
    config = source_config(key, registry)
    if key != "japan-jam-2027" or config.get("publishPolicy") != "direct":
        return row
    return dict(row, sourceKey=key, sourceLabel=config["label"], sourceUrl=url)


def _annx_pia_entry(row: dict) -> dict:
    """Restore exact lottery labels before computing history identity."""
    source = row.get("sourceUrl")
    offer = ANNX_EARLY_PIA.get(source)
    if (not offer or row.get("sourceKey") != "pia" or row.get("ticketProvider") != "pia"
            or row.get("group") != "FRUITS ZIPPER" or row.get("eventDate") != "2027-01-23"
            or row.get("ticketType") not in ("ぴあ先行", "プレリザーブ", offer["ticketType"])
            or row.get("applyStart") != offer["applyStart"] or row.get("applyEnd") != offer["applyEnd"]
            or row.get("resultDate") not in (None, "", offer["resultDate"])):
        return row
    return dict(row, **offer, resultDateSource=source)


def archive_payload(live: dict, history: dict, registry: dict, now: str) -> dict:
    entries = [dict(x) for x in history.get("entries", []) if isinstance(x, dict) and x.get("id")]
    by_id: dict[str, dict] = {}
    for existing in entries:
        existing = _japan_jam_first_source(existing, registry)
        existing = _annx_pia_entry(retract_known_upgrade_misclassification(existing))
        existing = repair_pia_result_notice(dict(existing, url=existing.get("sourceUrl")))
        existing.pop("url", None)
        canonical_url = canonical_source_url(clean(existing.get("sourceUrl")))
        source_key = clean(existing.get("sourceKey"))
        stub = {
            "group": existing.get("group"),
            "eventTitle": existing.get("eventTitle"),
            "startTime": existing.get("startTime"),
            "ticketType": existing.get("ticketType"),
            "ticketProvider": existing.get("ticketProvider"),
        }
        canonical_id = history_identity(stub, canonical_url, source_key, clean(existing.get("eventDate")))
        existing["sourceUrl"] = canonical_url
        current = by_id.get(canonical_id)
        by_id[canonical_id] = merge_entry(current, existing, now) if current else existing

    observations = list(live.get("events", []))
    source_ids = {str(row.get("id")) for row in observations if isinstance(row, dict) and row.get("id")}
    # Public-only verified offers must survive removal from the application UI.
    for performance in live.get("publicEvents", []):
        if not isinstance(performance, dict):
            continue
        performance = shizuoka_ticket_history(performance)
        performance = nagoya_day2_history(performance, now)
        # The independent archive can run before the corrected snapshot is
        # published. Reconcile this exact festival first: startTime is in the
        # history key, so writing the previous untimed rows would double them.
        if performance.get("eventDate") == "2027-03-06" and performance.get("offers"):
            performance = dict(performance)
            _reconcile_tgc_spring_runway([performance], as_of=now)
        for offer in performance.get("offers") or []:
            if not isinstance(offer, dict) or str(offer.get("sourceRowId")) in source_ids:
                continue
            event = {key: performance.get(key) for key in
                     ("group", "title", "eventDate", "startTime", "venue", "eventCategory", "participants")}
            event.update(offer)
            event["ticketProvider"] = offer.get("ticketProvider") or offer.get("provider")
            observations.append(event)

    for event in observations:
        if not isinstance(event, dict):
            continue
        if event.get("ticketGuardRejected") is True:
            continue
        if clean(event.get("ticketType")) in {"", "現在受付なし"}:
            continue
        if window_completeness(event) == "missing":
            continue
        source_url, source_key = choose_direct_source(event, registry)
        if not source_url or not source_key:
            continue
        for day in event_dates(event):
            incoming = make_entry(event, source_url, source_key, day, registry, now)
            incoming = retract_known_upgrade_misclassification(incoming)
            corrected = _annx_pia_entry(incoming)
            key = incoming["id"]
            if corrected is not incoming:
                # Keep the stored ID and original observations when an old
                # generic label and a later named draw describe the same lot.
                key = history_identity(corrected, corrected["sourceUrl"], source_key, day)
            current = by_id.get(key)
            if current and (corrected is not incoming or source_key == "japan-jam-2027"):
                corrected["id"] = current["id"]
            by_id[key] = merge_entry(current, corrected, now) if current else corrected

    # Legacy history rows may carry an old/stale id even after their canonical
    # identity changes (for example after URL normalization).  by_id is keyed by
    # the canonical identity, so two different entries can otherwise survive
    # with the same stored id and block every release audit.  Preserve a legacy
    # id when it is unique, but deterministically repair only collisions.
    result = []
    used_ids: set[str] = set()
    for canonical_id, value in by_id.items():
        row = dict(value)
        stored_id = clean(row.get("id")) or canonical_id
        if stored_id in used_ids:
            stored_id = canonical_id
        if stored_id in used_ids:  # defensive only; SHA-1 prefix collision is extraordinarily unlikely
            stored_id = hashlib.sha1((canonical_id + "\\x1f" + clean(row.get("sourceUrl"))).encode("utf-8")).hexdigest()[:20]
        row["id"] = stored_id
        used_ids.add(stored_id)
        result.append(row)
    result.sort(key=lambda x: (
        clean(x.get("eventDate")) or "9999",
        clean(x.get("applyStart")) or clean(x.get("applyEnd")) or "9999",
        clean(x.get("group")),
        clean(x.get("ticketType")),
    ))
    return {
        "version": 1,
        "updatedAt": now,
        "sourceRegistryVersion": registry.get("version"),
        "entries": result,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Append direct-source ticket observations to a permanent history archive.")
    parser.add_argument("--check", action="store_true", help="Validate/preview without writing.")
    args = parser.parse_args()

    live = load_json(LIVE_PATH, {"events": []})
    registry = load_json(REGISTRY_PATH)
    history = load_json(HISTORY_PATH, {"version": 1, "entries": []})
    if not registry.get("sources") or not registry.get("hostRules"):
        raise SystemExit("ticket source registry is missing or invalid")

    now = datetime.now(JST).isoformat(timespec="seconds")
    result = archive_payload(live, history, registry, now)
    before = len(history.get("entries", []))
    after = len(result.get("entries", []))
    publishable_count = sum(1 for x in result["entries"] if x.get("publishable"))
    partial_count = sum(1 for x in result["entries"] if x.get("windowCompleteness") != "full")
    print(json.dumps({
        "historyBefore": before,
        "historyAfter": after,
        "newOrRecovered": max(0, after - before),
        "publishable": publishable_count,
        "partialWindows": partial_count,
    }, ensure_ascii=False, indent=2))

    if args.check:
        return 0
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
