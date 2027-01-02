#!/usr/bin/env python3
from __future__ import annotations

import re
from copy import deepcopy
from typing import Any
from urllib.parse import urlparse

from schedule_scope import HOSTED, infer_event_scope, is_verified_more_star_first_tour
from apply_known_schedule_corrections import (
    FRUITS_STADIUM_NEWS, FRUITS_STADIUM_SHOWS, FRUITS_STADIUM_WINDOW,
    _reconcile_fruits_new_year_2027, repair_candy_oita_eplus_link,
)


SPECIAL_CATEGORIES = {"release-event", "large-benefit"}
OUT_OF_SCOPE_SOLO_GROUPS = {"KAWAII LAB. MATES", "KAWAII LAB. SOUTH"}
ONLINE_RE = re.compile(r"オンライン(?:特典会|サイン会)", re.I)
TICKET_FIELDS = (
    "ticketType",
    "ticketProvider",
    "saleFamily",
    "applyStart",
    "applyEnd",
    "archiveViewEnd",
    "resultDate",
    "resultDateSource",
    "resultDeliveryNotice",
    "paymentEnd",
    "applicationStatus",
    "applicationWindowVerified",
    "deadlineVerified",
    "applicationDisplayMode",
    "ticketNotice",
    "ticketNoticeSecondaryUrl",
    "applicationWindowSource",
    "deadlineSource",
    "sourceType",
    "sourceChannel",
    "primarySource",
    "sourcePublishedAt",
    "sourceObservedAt",
)
TOP_LEVEL_TICKET_FIELDS = {
    "ticketType",
    "ticketProvider",
    "saleFamily",
    "applyStart",
    "applyEnd",
    "archiveViewEnd",
    "resultDate",
    "paymentEnd",
    "applicationStatus",
    "applicationWindowVerified",
    "deadlineVerified",
    "applicationDisplayMode",
    "ticketNotice",
    "ticketNoticeSecondaryUrl",
    "applicationWindowSource",
    "deadlineSource",
}


def _text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _day(value: Any) -> str:
    return str(value or "")[:10]


def _time(value: Any) -> str:
    value = re.sub(r"\s+", "", str(value or "")).strip()
    if re.fullmatch(r"(?:(?:開場|開演|開始|時間|時刻|開場時間|開演時間))?(?:未定|未発表|調整中|確認中|不明)|[-－―]+|--:--|TBD", value, re.I):
        return ""
    match = re.fullmatch(r"(\d{1,2})[:：](\d{2})", value)
    if match and int(match.group(1)) < 24 and int(match.group(2)) < 60:
        return f"{int(match.group(1)):02d}:{match.group(2)}"
    return value


def _venue_key(value: Any) -> str:
    text = _text(value).casefold()
    text = re.sub(r"^(?:北海道|東京都|京都府|大阪府|.{2,3}県)\s*", "", text)
    # Official resale notices sometimes prefix a Tokyo venue with the compact
    # region label ``東京・`` while schedule pages use ``東京都 ``.  Both name
    # the same physical venue; leaving the compact label in the key splits one
    # performance into a base card and a resale-only card.
    text = re.sub(r"^東京[・･]\s*", "", text)
    key = re.sub(r"[\s　!！・･|｜\-–—_\[\]()（）『』「」,，.。:：/／]", "", text)
    # The venue owner uses both names for one physical hall.
    if key in {"sgchallariake", "sgcホール有明"}:
        return "sgcホール有明"
    # Ticket vendors alternately publish the hall nickname and the official
    # schedule's prefecture prefix for the same Yonago venue.
    if key in {"米子コンベンションセンター", "米子コンベンションセンターbigship"}:
        return "米子コンベンションセンター"
    return key


def _title_key(event: dict[str, Any]) -> str:
    text = _text(event.get("eventTitle") or event.get("displayTitle") or event.get("title")).casefold()
    text = re.sub(r"^(?:20\d{2}[.\/-]\d{1,2}[.\/-]\d{1,2}|20\d{2}年\d{1,2}月\d{1,2}日)\s*", "", text)
    return re.sub(r"[\s　!！・|｜\-–—_\[\]()（）『』「」]", "", text)


def _tour_key(event: dict[str, Any]) -> str:
    value = _text(event.get("officialTourUrl"))
    if not value:
        return ""
    return re.sub(r"[?#].*$", "", value).rstrip("/").casefold()


def _is_online(event: dict[str, Any]) -> bool:
    return event.get("eventCategory") == "online-benefit" or bool(
        ONLINE_RE.search(_text(event.get("displayTitle") or event.get("eventTitle") or event.get("title")))
    )


def _is_regular_hosted(event: dict[str, Any]) -> bool:
    if event.get("eventCategory") in SPECIAL_CATEGORIES:
        return False
    if event.get("entityType") == "special-event":
        return False
    if _is_online(event):
        return False
    return infer_event_scope(event) == HOSTED


def _unique_strings(values: list[Any]) -> list[str]:
    result: list[str] = []
    for value in values:
        text = _text(value)
        if text and text not in result:
            result.append(text)
    return result


def _event_urls(event: dict[str, Any]) -> list[str]:
    return _unique_strings([event.get("url"), *(event.get("urls") or [])])


def _occurrences(event: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    schedule = event.get("schedule")
    if isinstance(schedule, list):
        for item in schedule:
            if not isinstance(item, dict) or not _day(item.get("date")):
                continue
            rows.append(
                {
                    "date": _day(item.get("date")),
                    "venue": _text(item.get("venue") or event.get("venue")),
                    "openTime": _time(item.get("openTime") or event.get("openTime")),
                    "startTime": _time(item.get("startTime") or event.get("startTime")),
                }
            )
    if rows:
        return rows

    dates = event.get("eventDates")
    if isinstance(dates, list):
        for value in dates:
            day = _day(value)
            if day:
                rows.append(
                    {
                        "date": day,
                        "venue": _text(event.get("venue")),
                        "openTime": _time(event.get("openTime")),
                        "startTime": _time(event.get("startTime")),
                    }
                )
    if rows:
        return rows

    day = _day(event.get("eventDate"))
    if day:
        rows.append(
            {
                "date": day,
                "venue": _text(event.get("venue")),
                "openTime": _time(event.get("openTime")),
                "startTime": _time(event.get("startTime")),
            }
        )
    return rows


def _reconcile_verified_christmas_session(event: dict[str, Any]) -> None:
    """Normalize only the source-identified joint Christmas performances.

    The central upgrade article was acquired once for each participant; those
    are not seven different concerts. Keep the acquisition rows and their
    offers intact, but give their public copies the joint performance identity.
    Facts rechecked against central NEWS 87775 and CANDY TUNE NEWS 85442 on
    2026-10-20. In particular central schedule 44572 inherited Day1's times.
    """
    source = "https://kawaiilab.asobisystem.com/news/detail/87775"
    day2_source = "https://kawaiilab.asobisystem.com/live_information/detail/44572"
    known_urls = {
        source,
        "https://kawaiilab.asobisystem.com/live_information/detail/44571",
        day2_source,
        "https://candytune.asobisystem.com/news/detail/85442",
        "https://kawaiilab.asobisystem.com/news/detail/84218",
        "https://kawaiilab.asobisystem.com/news/detail/99432",
        "https://kawaiilab.asobisystem.com/news/detail/98855",
        "https://kawaiilab.asobisystem.com/news/detail/99383",
        "https://fruitszipper.asobisystem.com/live_information/detail/42961",
        "https://fruitszipper.asobisystem.com/live_information/detail/42962",
        "https://candytune.asobisystem.com/live_information/detail/44993",
        "https://candytune.asobisystem.com/live_information/detail/44994",
        "https://sweetsteady.asobisystem.com/live_information/detail/44467",
        "https://sweetsteady.asobisystem.com/live_information/detail/46636",
        "https://cutiestreet.asobisystem.com/live_information/detail/46376",
        "https://cutiestreet.asobisystem.com/live_information/detail/46375",
        "https://morestar.asobisystem.com/live_information/detail/45679",
        "https://morestar.asobisystem.com/live_information/detail/45680",
        # Second upgrade lottery mirrors published on 2026-11-12.  Each
        # participant has its own application path, but all articles describe
        # the same two joint performances and link back to central NEWS 95985.
        "https://kawaiilab.asobisystem.com/news/detail/95985",
        "https://fruitszipper.asobisystem.com/news/detail/95999",
        "https://candytune.asobisystem.com/news/detail/96000",
        "https://sweetsteady.asobisystem.com/news/detail/96001",
        "https://cutiestreet.asobisystem.com/news/detail/96002",
        "https://morestar.asobisystem.com/news/detail/96004",
    }
    urls = {re.sub(r"[?#].*$", "", value).rstrip("/") for value in _event_urls(event)}
    title = _title_key(event)
    occurrences = _occurrences(event)
    days = {row["date"] for row in occurrences}
    if not (urls & known_urls) or "christmassession2026" not in title:
        return
    if not days or not days <= {"2026-12-12", "2026-12-13"}:
        return
    # The group SCHEDULE mirrors can temporarily omit the venue while the
    # central joint schedule already identifies the same dated performance.
    # For these exact, source-identified Christmas rows, an empty venue is
    # incomplete metadata rather than evidence of another concert.  A
    # conflicting non-empty venue still remains independent.
    if any(row["venue"] and "有明アリーナ" not in row["venue"] for row in occurrences):
        return
    for row in occurrences:
        if not row["venue"]:
            row["venue"] = "有明アリーナ"
    if any(not _text(row.get("venue")) for row in occurrences):
        return
    # A combined official schedule can retain only Day1's parent times after
    # a resale-only rewrite flattens the slots. Don't let that fallback create
    # a phantom Day2 17:00 show. Keep genuinely different explicit times.
    defaults = {"2026-12-12": ("15:00", "17:00"), "2026-12-13": ("14:00", "16:00")}
    for row in occurrences:
        day = row["date"]
        opened, started = defaults[day]
        inherited_day1 = (
            day == "2026-12-13" and (len(days) == 2 or day2_source in urls)
            and (row["openTime"], row["startTime"]) == defaults["2026-12-12"]
        )
        if inherited_day1:
            row["openTime"], row["startTime"] = opened, started
        else:
            row["openTime"] = row["openTime"] or opened
            row["startTime"] = row["startTime"] or started
    event["schedule"] = occurrences
    if len(occurrences) == 1:
        event["venue"] = occurrences[0]["venue"]
        event["openTime"] = occurrences[0]["openTime"]
        event["startTime"] = occurrences[0]["startTime"]
    event["group"] = "KAWAII LAB.合同"
    event["participants"] = [
        "FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET",
        "MORE STAR", "KAWAII LAB. MATES", "KAWAII LAB. SOUTH",
    ]
    for field in ("title", "eventTitle", "displayTitle"):
        event[field] = "KAWAII LAB. Christmas SESSION 2026"
    event["performanceFactSources"] = _unique_strings([
        *(event.get("performanceFactSources") or []), source,
        "https://candytune.asobisystem.com/news/detail/85442",
    ])


def _reconcile_verified_fc_free_live(event: dict[str, Any]) -> None:
    """Keep the verified Nov 6 joint-show title through source consolidation.

    The central official schedule currently labels this occurrence only
    KAWAII LAB.  The official NEWS article gives the full event name.
    Canonicalize every exact joint occurrence before choosing a preferred base
    so an official-schedule row cannot overwrite the more specific title.
    """
    canonical = "KAWAII LAB. ファンクラブ限定フリーライブ"
    source = "https://kawaiilab.asobisystem.com/news/detail/93695"
    if _text(event.get("group")) not in {
        "KAWAII LAB.", "KAWAII LAB.合同",
        "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR",
    }:
        return
    occurrences = _occurrences(event)
    if not any(
        row["date"] == "2026-11-06"
        and "東京ガーデンシアター" in _text(row.get("venue") or event.get("venue"))
        for row in occurrences
    ):
        return
    title = _text(event.get("eventTitle") or event.get("title"))
    urls = _event_urls(event)
    if "ファンクラブ限定フリーライブ" not in title and not any(
        value.startswith("https://kawaiilab.asobisystem.com/") for value in urls
    ):
        return
    # All four member-group INFORMATION pages refer to this same concert.
    # Keep their different FC receptions as offers; only the SHOW is joint.
    event["group"] = "KAWAII LAB.合同"
    event["participants"] = ["CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"]
    for field in ("title", "eventTitle", "displayTitle"):
        event[field] = canonical
    event["performanceFactSources"] = _unique_strings([
        *(event.get("performanceFactSources") or []), source,
    ])


_FIFTH_TOUR_NEWS = "https://kawaiilab.asobisystem.com/news/detail/92410"


def _apply_fifth_tour_occurrence(base: dict[str, Any], day: str) -> None:
    # The preferred record may be the ten-date Pia bundle or a two-day
    # mirror. The cast and official schedule belong to the split show.
    if (_FIFTH_TOUR_NEWS not in (base.get("performanceFactSources") or [])
            or base.get("group") != "KAWAII LAB.合同"
            or base.get("title") != "KAWAII LAB. 5th ANNIVERSARY TOUR"):
        return
    detail = {
        "2027-01-30": "46237", "2027-01-31": "46238",
        "2027-02-13": "46239", "2027-02-14": "46240",
        "2027-02-20": "46241", "2027-02-21": "46242",
        "2027-03-20": "46243", "2027-03-21": "46244",
        "2027-04-03": "46245", "2027-04-04": "46246",
    }.get(day)
    if not detail:
        return
    cast = ["FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR"]
    if day == "2027-04-03":
        cast.remove("SWEET STEADY")
    base["participants"] = cast
    schedule = "https://kawaiilab.asobisystem.com/live_information/detail/" + detail
    # The five artist feeds can omit the joint catalogue after a refresh.
    # Keep the verified date-specific source without replacing a sale or mirror.
    base["urls"] = _unique_strings([*(base.get("urls") or []), schedule])
    base["officialScheduleUrl"] = schedule


def _reconcile_verified_fifth_anniversary(event: dict[str, Any]) -> None:
    """Use official joint NEWS facts for the 2027 KAWAII LAB. fifth tour.

    Group SCHEDULE pages mirror the same joint performance under their own
    group headings. They must never become separate concerts. Limit this
    reconciliation to the explicitly verified 10 dates and venue identities;
    do not guess about another joint event or another time slot.
    """
    verified_pia_bundle = any(
        "t.pia.jp" in value and "eventBundleCd=b2672028" in value
        for value in _event_urls(event)
    )
    title = _text(event.get("eventTitle") or event.get("displayTitle") or event.get("title"))
    if (
        not verified_pia_bundle
        and not re.search(r"KAWAII\s*LAB\.?\s*5th\s*ANNIVERSARY\s*TOUR", title, re.I)
    ):
        return
    if _text(event.get("group")) not in {
        "KAWAII LAB.合同", "FRUITS ZIPPER", "CANDY TUNE",
        "SWEET STEADY", "CUTIE STREET", "MORE STAR",
    }:
        return

    # Playguides can be conservatively scoped external before they are matched
    # to an official performance. For this source-identified tour, validate
    # the exact official date/venue set first; only then recover hosted scope.
    facts = {
        "2027-01-30": ("宮城セキスイハイムスーパーアリーナ", "15:00", "17:00"),
        "2027-01-31": ("宮城セキスイハイムスーパーアリーナ", "14:00", "16:00"),
        "2027-02-13": ("Kアリーナ横浜", "15:00", "17:00"),
        "2027-02-14": ("Kアリーナ横浜", "14:00", "16:00"),
        "2027-02-20": ("IGアリーナ", "15:00", "17:00"),
        "2027-02-21": ("IGアリーナ", "14:00", "16:00"),
        "2027-03-20": ("GLION ARENA KOBE", "15:00", "17:00"),
        "2027-03-21": ("GLION ARENA KOBE", "14:00", "16:00"),
        "2027-04-03": ("マリンメッセ福岡A館", "15:00", "17:00"),
        "2027-04-04": ("マリンメッセ福岡A館", "14:00", "16:00"),
    }
    def same_venue(actual: str, confirmed: str) -> bool:
        key, official = _venue_key(actual), _venue_key(confirmed)
        return bool(key and official and (
            key == official or
            (min(len(key), len(official)) >= 7 and (key in official or official in key))
        ))

    if verified_pia_bundle:
        # This exact public Pia bundle is the verified all-10-show reception.
        # Its listing row may omit per-show venues, so reconstruct only the
        # already-confirmed official schedule instead of treating it as unknown.
        occurrences = [
            {
                "date": day,
                "venue": venue,
                "openTime": opened,
                "startTime": start,
            }
            for day, (venue, opened, start) in facts.items()
        ]
    else:
        occurrences = _occurrences(event)
        if not occurrences:
            return
        for row in occurrences:
            fact = facts.get(row["date"])
            if not fact or not same_venue(row["venue"], fact[0]):
                return

    event["eventScope"] = HOSTED
    event["performanceMatchedToOfficial"] = True

    old_group = _text(event.get("group"))
    source = _FIFTH_TOUR_NEWS
    event["group"] = "KAWAII LAB.合同"
    for field in ("title", "eventTitle", "displayTitle"):
        event[field] = "KAWAII LAB. 5th ANNIVERSARY TOUR"
    normalized = []
    for row in occurrences:
        verified_venue, opened, start = facts[row["date"]]
        normalized.append(dict(row, venue=verified_venue, openTime=opened, startTime=start))
    event["schedule"] = normalized
    if len(normalized) == 1:
        event["venue"] = normalized[0]["venue"]
        event["openTime"] = normalized[0]["openTime"]
        event["startTime"] = normalized[0]["startTime"]
    else:
        event.pop("openTime", None)
        event.pop("startTime", None)
    event["performanceFactSources"] = _unique_strings([
        *(event.get("performanceFactSources") or []), source,
    ])
    event["urls"] = _unique_strings([*_event_urls(event), source])


def _time_match_keys(event: dict[str, Any], occurrence: dict[str, Any]) -> list[str]:
    group = _text(event.get("group"))
    day = _day(occurrence.get("date"))
    venue = _venue_key(occurrence.get("venue") or event.get("venue"))
    base = "|".join((group, day, venue))
    result = [base]
    tour = _tour_key(event)
    if tour:
        result.append(base + "|tour:" + tour)
    title = _title_key(event)
    if title:
        result.append(base + "|title:" + title)
    return result


def _reconcile_occurrence_times(records: list[dict[str, Any]]) -> None:
    # A missing venue is not evidence of a second show. Fill it only when
    # the same artist/date has exactly one known venue.
    venues: dict[tuple[str, str], dict[str, str]] = {}
    for record in records:
        event, occurrence = record["event"], record["occurrence"]
        venue = _text(occurrence.get("venue") or event.get("venue"))
        venue_key = _venue_key(venue)
        if venue and venue_key:
            venues.setdefault((_text(event.get("group")), _day(occurrence.get("date"))), {})[venue_key] = venue
    for record in records:
        event, occurrence = record["event"], record["occurrence"]
        if not _venue_key(occurrence.get("venue") or event.get("venue")):
            possible = venues.get((_text(event.get("group")), _day(occurrence.get("date"))), {})
            if len(possible) == 1:
                occurrence["venue"] = next(iter(possible.values()))
    starts: dict[str, set[str]] = {}
    opens: dict[str, set[str]] = {}
    for record in records:
        event = record["event"]
        occurrence = record["occurrence"]
        start = _time(occurrence.get("startTime") or event.get("startTime"))
        opened = _time(occurrence.get("openTime") or event.get("openTime"))
        for key in _time_match_keys(event, occurrence):
            if start:
                starts.setdefault(key, set()).add(start)
            if opened:
                opens.setdefault(key, set()).add(opened)

    for record in records:
        event = record["event"]
        occurrence = record["occurrence"]
        keys = _time_match_keys(event, occurrence)
        start_values = sorted({value for key in keys for value in starts.get(key, set())})
        open_values = sorted({value for key in keys for value in opens.get(key, set())})
        current_start = _time(occurrence.get("startTime") or event.get("startTime"))
        current_open = _time(occurrence.get("openTime") or event.get("openTime"))
        if not current_start and len(start_values) == 1:
            occurrence["startTime"] = start_values[0]
            current_start = start_values[0]
        elif current_start and current_open and current_start == current_open:
            credible = [value for value in start_values if value != current_open]
            if len(credible) == 1:
                occurrence["startTime"] = credible[0]
        if not current_open and len(open_values) == 1:
            occurrence["openTime"] = open_values[0]


def _performance_key(event: dict[str, Any], occurrence: dict[str, Any]) -> str:
    group = _text(event.get("group"))
    day = _day(occurrence.get("date"))
    start = _time(occurrence.get("startTime") or event.get("startTime"))
    if day and start:
        # Same artist/date/start can still be two different venues. Conversely,
        # different spellings of the same venue normalize to one key.
        return "|".join((group, day, "time", start, _venue_key(occurrence.get("venue") or event.get("venue"))))
    return "|".join(
        (
            group,
            day,
            "fallback",
            _venue_key(occurrence.get("venue") or event.get("venue")),
            _title_key(event),
        )
    )


def _provider_id(event: dict[str, Any]) -> str:
    for value in (event.get("ticketProvider"), event.get("primarySource"), event.get("sourceType")):
        token = _text(value).casefold()
        if token in {"pia", "lawson", "eplus", "official", "resale", "sukisuki", "kawaii-store", "rakuten", "hmv", "tower", "ticketdive"}:
            return token
    for url in _event_urls(event):
        host = urlparse(url).netloc.casefold()
        if "pia.jp" in host:
            return "pia"
        if "l-tike.com" in host:
            return "lawson"
        if "eplus.jp" in host:
            return "eplus"
        if "sukisuki" in host:
            return "sukisuki"
        if "ticketdive.com" in host:
            return "ticketdive"
    return "official"


def _is_offer(event: dict[str, Any]) -> bool:
    if event.get("ticketGuardRejected") is True:
        return False
    # Schedule-only announcements carry the official source URL for
    # provenance, not as evidence that an application is open.  Treating
    # their descriptive ticketType as an offer creates a false "受付中" row.
    if event.get("applicationDisplayMode") == "schedule-only":
        return False
    if (
        _text(event.get("applicationStatus")).casefold() == "none"
        and not any(event.get(field) for field in ("applyStart", "applyEnd", "resultDate", "paymentEnd"))
    ):
        return False
    ticket_type = _text(event.get("ticketType"))
    if not ticket_type or ticket_type == "現在受付なし":
        return False
    return bool(_event_urls(event))


def _offer_from_event(event: dict[str, Any]) -> dict[str, Any] | None:
    if not _is_offer(event):
        return None
    offer: dict[str, Any] = {
        "sourceRowId": event.get("id"),
        "provider": _provider_id(event),
        "url": event.get("url"),
        "urls": _event_urls(event),
    }
    for field in TICKET_FIELDS:
        value = deepcopy(event.get(field))
        if value is not None:
            offer[field] = value
    return offer


def _offer_key(offer: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        _text(offer.get(field))
        for field in ("provider", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd", "url")
    )


def _collapse_official_fc_aliases(offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge one FC application recorded under generic and branded labels.

    Require a shared explicit source/application URL and the same *complete*
    application period. Two named fanclubs, separate URLs, or separate rounds
    remain different offers even when their sale periods overlap.
    """
    def fc_type(value: Any) -> str:
        label = _text(value)
        if "アップグレード" in label or "リセール" in label:
            return ""
        return label if re.search(r"(?:FC|ファンクラブ).*?先行", label, re.I) else ""

    def generic(value: str) -> bool:
        return bool(re.fullmatch(r"(?:FC(?:会員)?先行|ファンクラブ(?:会員)?先行)", value, re.I))

    def urls(offer: dict[str, Any]) -> set[str]:
        output = set()
        for raw in [offer.get("url"), *(offer.get("urls") or [])]:
            url = _text(raw)
            if not re.match(r"^https?://", url, re.I):
                continue
            parsed = urlparse(url)
            # The source identity includes all meaningful application parameters.
            query = "&".join(sorted(part for part in parsed.query.split("&") if part and
                                    not re.match(r"(?i)(?:utm_[^=]*|fbclid|gclid|yclid)=", part)))
            output.add(parsed.scheme.lower() + "://" + parsed.netloc.lower() +
                       parsed.path.rstrip("/") + ("?" + query if query else ""))
        return output

    collapsed: list[dict[str, Any]] = []
    for offer in offers:
        current_type = fc_type(offer.get("ticketType"))
        current_start = _text(offer.get("applyStart"))
        current_end = _text(offer.get("applyEnd"))
        current_urls = urls(offer)
        matched = None
        if current_type and current_start and current_end and current_urls:
            for index, previous in enumerate(collapsed):
                previous_type = fc_type(previous.get("ticketType"))
                if not previous_type:
                    continue
                if (current_start, current_end) != (_text(previous.get("applyStart")), _text(previous.get("applyEnd"))):
                    continue
                if not current_urls.intersection(urls(previous)):
                    continue
                if (current_type == previous_type or generic(current_type) or generic(previous_type)):
                    matched = index
                    break
        if matched is None:
            collapsed.append(offer)
            continue
        previous = collapsed[matched]
        # A qualified FC name carries more useful information than generic
        # FC先行. Preserve *both* official links and richer metadata.
        current_score = (not generic(current_type), sum(v not in (None, "", [], {}) for v in offer.values()))
        previous_type = fc_type(previous.get("ticketType"))
        previous_score = (not generic(previous_type), sum(v not in (None, "", [], {}) for v in previous.values()))
        preferred, supplement = (offer, previous) if current_score > previous_score else (previous, offer)
        merged = deepcopy(preferred)
        merged["urls"] = _unique_strings([*(_event_urls(preferred)), *(_event_urls(supplement))])
        for field, value in supplement.items():
            if merged.get(field) in (None, "", [], {}) and value not in (None, "", [], {}):
                merged[field] = deepcopy(value)
        collapsed[matched] = merged
    return collapsed


def _collapse_same_reception_aliases(offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge duplicate rows that point into one verified reception.

    Playguides can publish a bundle row plus a day-specific row. When the
    bundle explicitly carries the day-specific URL, the two rows describe one
    reception even if their primary URLs differ. Require the same provider,
    ticket label and complete application window, plus a shared URL, so
    separate rounds or allocations are never collapsed merely because their
    dates overlap.
    """
    collapsed: list[dict[str, Any]] = []
    for offer in offers:
        provider = _text(offer.get("provider"))
        ticket_type = _text(offer.get("ticketType"))
        start = _text(offer.get("applyStart"))
        end = _text(offer.get("applyEnd"))
        offer_urls = set(_event_urls(offer))
        matched = None
        if provider and ticket_type and start and end and offer_urls:
            for index, previous in enumerate(collapsed):
                if (
                    provider == _text(previous.get("provider"))
                    and ticket_type == _text(previous.get("ticketType"))
                    and start == _text(previous.get("applyStart"))
                    and end == _text(previous.get("applyEnd"))
                    and offer_urls.intersection(_event_urls(previous))
                ):
                    matched = index
                    break
        if matched is None:
            collapsed.append(offer)
            continue

        previous = collapsed[matched]
        # The row with fewer linked pages is normally the day-specific sale;
        # keep its direct application URL while retaining every provenance URL.
        current_score = (len(offer_urls), -sum(v not in (None, "", [], {}) for v in offer.values()))
        previous_urls = set(_event_urls(previous))
        previous_score = (len(previous_urls), -sum(v not in (None, "", [], {}) for v in previous.values()))
        preferred, supplement = (offer, previous) if current_score < previous_score else (previous, offer)
        merged = deepcopy(preferred)
        merged["urls"] = _unique_strings([*_event_urls(preferred), *_event_urls(supplement)])
        for field, value in supplement.items():
            if merged.get(field) in (None, "", [], {}) and value not in (None, "", [], {}):
                merged[field] = deepcopy(value)
        collapsed[matched] = merged
    return collapsed


def _collapse_fruits_stadium_annual_reception(
    offers: list[dict[str, Any]], group: Any, day: str,
) -> list[dict[str, Any]]:
    """NEWS 100377 describes one annual-course lottery across four shows."""
    news = FRUITS_STADIUM_NEWS
    direct = "https://fruitszipper.asobisystem.com/feature/299a402094c20d8fc70a07150cc2b08e?_normalbrowse_=1"
    label = "年会費コース会員先行（同行者も年会費コース）"
    if group != "FRUITS ZIPPER" or day not in FRUITS_STADIUM_SHOWS:
        return offers
    matches = [offer for offer in offers if (
        offer.get("provider") == "official" and offer.get("url") in {news, direct}
        and news in _event_urls(offer)
        and offer.get("ticketType") in {"FC先行", "年会費コース会員先行", label}
        and (offer.get("applyStart"), offer.get("applyEnd")) == FRUITS_STADIUM_WINDOW
    )]
    if not matches:
        return offers
    preferred = max(matches, key=lambda offer: (
        offer.get("url") == direct, offer.get("applicationWindowVerified") is True,
        sum(v not in (None, "", [], {}) for v in offer.values()),
    ))
    merged = deepcopy(preferred)
    for offer in matches:
        for field, value in offer.items():
            if merged.get(field) in (None, "", [], {}) and value not in (None, "", [], {}):
                merged[field] = deepcopy(value)
        if offer.get("applicationStatus") in {"sold_out", "ended", "closed"}:
            merged["applicationStatus"] = offer["applicationStatus"]
    merged.update(url=direct, ticketType=label, applicationStartVerified=True,
                  applicationWindowVerified=True, applicationWindowSource=news,
                  deadlineVerified=True, deadlineSource=news)
    merged["urls"] = _unique_strings([direct, news, *(url for offer in matches for url in _event_urls(offer))])
    return [offer for offer in offers if offer not in matches] + [merged]


def _collapse_candy_fourth_annual_reception(
    offers: list[dict[str, Any]], group: Any, title: Any, day: str,
) -> list[dict[str, Any]]:
    """The exact NEWS 98744 window is one annual-course-only lottery."""
    news = "https://candytune.asobisystem.com/news/detail/98744"
    label = "年会費コース会員先行（同行者も年会費コース）"
    if (group != "CANDY TUNE" or _text(title) != "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
            or day not in {"2027-06-26", "2027-06-27"}):
        return offers
    matches = [offer for offer in offers if (
        offer.get("url") == news
        and offer.get("ticketType") in {"FC先行", "CANDY TUNE FC先行", "年会費コース会員先行", label}
        and (offer.get("applyStart"), offer.get("applyEnd")) == ("2026-12-09T20:00", "2026-12-21T23:59")
    )]
    if not matches:
        return offers
    preferred = max(matches, key=lambda offer: (
        offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True,
        offer.get("ticketType") in {"年会費コース会員先行", label},
        sum(v not in (None, "", [], {}) for v in offer.values()),
    ))
    merged = deepcopy(preferred)
    merged.update(ticketType=label, applicationStartVerified=True,
                  applicationWindowVerified=True, applicationWindowSource=news,
                  deadlineVerified=True, deadlineSource=news)
    merged["urls"] = _unique_strings([*_event_urls(preferred),
                                       *(url for offer in matches for url in _event_urls(offer))])
    return [offer for offer in offers if offer not in matches] + [merged]


def _refine_birthday_annual_reception(
    offers: list[dict[str, Any]], group: Any, day: str,
) -> list[dict[str, Any]]:
    """Preserve the verified annual-only eligibility, including companions."""
    facts = {
        ("FRUITS ZIPPER", "2027-03-03"): ("fruitszipper", "99569", "099765f9198e774feb7f3e14e563d214"),
        ("CANDY TUNE", "2027-03-17"): ("candytune", "100223", "da96e61ebd1fbc0350cc8476e6c145ac"),
        ("CANDY TUNE", "2027-03-24"): ("candytune", "100219", "11ff22c9527e28213feec57fb593833d"),
    }.get((_text(group), day))
    if not facts:
        return offers
    site, news_id, feature = facts
    news = f"https://{site}.asobisystem.com/news/detail/{news_id}"
    direct = f"https://{site}.asobisystem.com/feature/{feature}?_normalbrowse_=1"
    for offer in offers:
        if (offer.get("provider") == "official" and offer.get("url") == direct
                and news in _event_urls(offer)
                and offer.get("ticketType") in {"FC先行", f"{group} FC先行", "年会費コース会員先行"}
                and (offer.get("applyStart"), offer.get("applyEnd")) ==
                    ("2026-12-24T18:00", "2027-01-07T23:59")):
            offer.update(ticketType="年会費コース会員先行（同行者も年会費コース）",
                         applicationWindowVerified=True, applicationWindowSource=news,
                         deadlineVerified=True, deadlineSource=news)
    return offers


def _collapse_verified_christmas_upgrade_mirrors(
    offers: list[dict[str, Any]], title: Any, day: str,
) -> list[dict[str, Any]]:
    """Collapse participant links for one verified Christmas upgrade round.

    The participant articles intentionally use different Pia application URLs,
    while also carrying the same central official article.  They are alternate
    paths into one reception, not separate receptions.  Keep every source and
    application URL on the surviving offer.
    """
    if day not in {"2026-12-12", "2026-12-13"} or "christmassession2026" not in _title_key({"title": title}):
        return offers

    central_sources = {
        "https://kawaiilab.asobisystem.com/news/detail/87775",
        "https://kawaiilab.asobisystem.com/news/detail/95985",
    }
    collapsed: list[dict[str, Any]] = []
    mirror_index: dict[tuple[str, str, str, str, str], int] = {}
    for offer in offers:
        ticket_type = _text(offer.get("ticketType"))
        normalized_urls = {
            re.sub(r"[?#].*$", "", value).rstrip("/")
            for value in _event_urls(offer)
        }
        shared_source = sorted(normalized_urls & central_sources)
        start = _text(offer.get("applyStart"))
        end = _text(offer.get("applyEnd"))
        if "アップグレード" not in ticket_type or not shared_source or not start or not end:
            collapsed.append(offer)
            continue
        marker = (ticket_type, start, end, _text(offer.get("resultDate")), shared_source[0])
        if marker not in mirror_index:
            mirror_index[marker] = len(collapsed)
            collapsed.append(offer)
            continue
        index = mirror_index[marker]
        previous = collapsed[index]
        merged = deepcopy(previous)
        merged["urls"] = _unique_strings([*_event_urls(previous), *_event_urls(offer)])
        for field, value in offer.items():
            if merged.get(field) in (None, "", [], {}) and value not in (None, "", [], {}):
                merged[field] = deepcopy(value)
        collapsed[index] = merged
    return collapsed


def _base_score(event: dict[str, Any]) -> tuple[int, int, int, int, str]:
    source_type = _text(event.get("sourceType")).casefold()
    primary = _text(event.get("primarySource")).casefold()
    official = 1 if primary == "official" else 0
    schedule_source = 1 if source_type == "official-schedule" else 0
    no_offer = 1 if not _is_offer(event) else 0
    schedule_size = len(event.get("schedule") or []) if isinstance(event.get("schedule"), list) else 0
    return schedule_source, official, no_offer, schedule_size, _text(event.get("id"))


def _preferred_base(records: list[dict[str, Any]]) -> dict[str, Any]:
    return max((record["event"] for record in records), key=_base_score)


def _public_detail_url(preferred: str, records: list[dict[str, Any]]) -> str:
    """An FC application link can require login even to read the show details."""
    match = re.fullmatch(
        r"(https://(?:fruitszipper|candytune|sweetsteady|cutiestreet|morestar|kawaiilab)"
        r"\.asobisystem\.com)/feature/[0-9a-f]{32}\?_normalbrowse_=1", preferred)
    if not match:
        return preferred
    # Only use the official article paired with that exact application, not
    # an arbitrary URL from another performance or round in the merged list.
    articles = set()
    for record in records:
        row = record["event"]
        if row.get("url") != preferred or row.get("primarySource") != "official":
            continue
        source = _text(row.get("applicationWindowSource"))
        if (source in _event_urls(row)
                and re.fullmatch(re.escape(match[1]) + r"/news/detail/[0-9]+", source)):
            articles.add(source)
    return next(iter(articles)) if len(articles) == 1 else preferred


def _canonical_entity(key: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    base = deepcopy(_preferred_base(records))
    occurrence = max(
        (record["occurrence"] for record in records),
        key=lambda item: (
            int(bool(_text(item.get("venue")))),
            int(bool(_time(item.get("startTime")))),
            int(bool(_time(item.get("openTime")))),
        ),
    )
    day = _day(occurrence.get("date"))
    venue = _text(occurrence.get("venue") or base.get("venue"))
    opened = _time(occurrence.get("openTime") or base.get("openTime"))
    start = _time(occurrence.get("startTime") or base.get("startTime"))

    source_ids = _unique_strings(
        [
            *(value for record in records for value in (record["event"].get("sourceRowIds") or [])),
            *(record["event"].get("id") for record in records),
        ]
    )
    all_urls = _unique_strings(
        [value for record in records for value in _event_urls(record["event"])]
    )
    official_urls = [
        value
        for record in records
        if _text(record["event"].get("primarySource")).casefold() == "official"
        for value in _event_urls(record["event"])
    ]

    offers: list[dict[str, Any]] = []
    seen_offers: set[tuple[str, ...]] = set()
    for record in records:
        event = record["event"]
        existing = event.get("offers")
        if isinstance(existing, list):
            for raw_offer in existing:
                if not isinstance(raw_offer, dict):
                    continue
                # A previous public snapshot may already contain a
                # schedule-only placeholder inside offers. Re-evaluate it at
                # every canonicalization boundary so stale "未発表" rows
                # cannot survive as false open receptions.
                if not _is_offer(raw_offer):
                    continue
                offer = deepcopy(raw_offer)
                offer = repair_candy_oita_eplus_link(offer, base.get("group"), day, start)
                marker = _offer_key(offer)
                if marker not in seen_offers:
                    offers.append(offer)
                    seen_offers.add(marker)
        offer = _offer_from_event(event)
        if offer is not None:
            offer = repair_candy_oita_eplus_link(offer, base.get("group"), day, start)
            marker = _offer_key(offer)
            if marker not in seen_offers:
                offers.append(offer)
                seen_offers.add(marker)

    offers = _collapse_fruits_stadium_annual_reception(offers, base.get("group"), day)
    offers = _collapse_candy_fourth_annual_reception(
        offers, base.get("group"), base.get("eventTitle") or base.get("title"), day)
    offers = _refine_birthday_annual_reception(offers, base.get("group"), day)
    offers = _collapse_same_reception_aliases(offers)
    offers = _collapse_official_fc_aliases(offers)
    offers = _collapse_verified_christmas_upgrade_mirrors(
        offers,
        base.get("eventTitle") or base.get("displayTitle") or base.get("title"),
        day,
    )

    for field in TOP_LEVEL_TICKET_FIELDS:
        base.pop(field, None)
    base["id"] = "performance-" + re.sub(r"[^0-9A-Za-z]+", "-", key).strip("-")[:120]
    base["entityType"] = "performance"
    base["performanceEntityVersion"] = 1
    base["performanceKey"] = key
    base["sourceRowIds"] = source_ids
    base["offers"] = offers
    base["eventDate"] = day
    base["eventEndDate"] = day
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
    base["schedule"] = [
        {
            "date": day,
            "venue": venue or None,
            **({"openTime": opened} if opened else {}),
            **({"startTime": start} if start else {}),
        }
    ] if day else []
    schedule_only_label = next((
        _text(record["event"].get("ticketType"))
        for record in records
        if record["event"].get("applicationDisplayMode") == "schedule-only"
        and _text(record["event"].get("ticketType")) not in {"", "現在受付なし"}
    ), "")
    base["ticketType"] = (
        "複数受付" if len(offers) > 1
        else _text(offers[0].get("ticketType")) if offers
        else schedule_only_label or "現在受付なし"
    )
    base["applicationDisplayMode"] = "offers" if offers else "schedule-only"
    base["applicationStatus"] = "offers" if offers else "none"
    if all_urls:
        base["urls"] = all_urls
        base["url"] = _public_detail_url(official_urls[0], records) if official_urls else all_urls[0]
    if official_urls:
        base["primarySource"] = "official"
    # The first link in a multi-show bundle may point to a different day.
    stadium = FRUITS_STADIUM_SHOWS.get(day)
    if (base.get("group") == "FRUITS ZIPPER" and stadium
            and FRUITS_STADIUM_NEWS in all_urls and stadium[0] in all_urls):
        base["url"] = base["officialScheduleUrl"] = stadium[0]
    # A two-day Miyagi source row carries Day 1's link even for Day 2.
    # Pick the confirmed mirror for this occurrence, not the first URL.
    miyagi = "https://fruitszipper.asobisystem.com/live_information/detail/"
    if (day == "2027-01-31" and base.get("group") == "KAWAII LAB.合同"
            and base.get("title") == "KAWAII LAB. 5th ANNIVERSARY TOUR"
            and base.get("url") == miyagi + "46295" and miyagi + "46296" in all_urls):
        base["url"] = miyagi + "46296"
        if base.get("officialScheduleUrl") == miyagi + "46295":
            base["officialScheduleUrl"] = base["url"]
    # The preferred catalogue row may omit participants. At this point the
    # canonical performance has the combined source URLs for this date.
    _apply_fifth_tour_occurrence(base, day)
    _reconcile_verified_christmas_session(base)
    return base


def _reconcile_verified_more_star_first_tour(event: dict[str, Any]) -> None:
    if not is_verified_more_star_first_tour(event):
        return
    event["eventScope"] = HOSTED

    # Individual SCHEDULE pages repeat the full tour announcement. Match the
    # actual SCHEDULE URL, not linked URLs from the shared announcement body.
    root = "https://morestar.asobisystem.com/live_information/detail/"
    dated = {
        root + "48831": ("2027-06-22", "愛知県 DIAMOND HALL", "17:30", "18:30"),
        root + "48832": ("2027-06-29", "大阪府 なんばHatch", "17:30", "18:30"),
        root + "48833": ("2027-07-07", "東京都 豊洲PIT", "16:30", "18:00"),
    }
    url = _text(event.get("url")).split("?", 1)[0].split("#", 1)[0].rstrip("/")
    if url not in dated:
        return
    date, venue, opened, started = dated[url]
    event.update(
        title="MORE STAR 1st TOUR 2027", eventTitle="MORE STAR 1st TOUR 2027",
        displayTitle="MORE STAR 1st TOUR 2027", eventDate=date, eventEndDate=date,
        eventDates=[date], eventCount=1, venue=venue, openTime=opened, startTime=started,
        schedule=[dict(date=date, venue=venue, openTime=opened, startTime=started)],
        officialScheduleUrl=url,
    )
    # Drop the false window formed from the copied December deadline and a
    # tour date. Do not remove any other or newly published application window.
    if (event.get("applyStart") == "2027-12-22T23:59"
            and event.get("applyEnd") == "2028-06-22"
            and event.get("applicationWindowSource") == url
            and event.get("ticketType") == "FC先行"):
        for key in TICKET_FIELDS:
            if key not in {"sourceType", "sourceChannel", "primarySource",
                           "sourcePublishedAt", "sourceObservedAt"}:
                event.pop(key, None)
        event.update(ticketType="現在受付なし", applicationDisplayMode="schedule-only",
                     applicationStatus="none")


def _reconcile_verified_candy_fourth_anniversary(event: dict[str, Any]) -> None:
    """Link verified official and Pia rows to the two dated performances."""
    if event.get("group") != "CANDY TUNE":
        return
    news = "https://candytune.asobisystem.com/news/detail/98744"
    verified_articles = {
        news,
        "https://candytune.asobisystem.com/news/detail/100379",
        "https://kawaiilab.asobisystem.com/news/detail/100385",
    }
    schedule_root = "https://candytune.asobisystem.com/live_information/detail/"
    facts = {
        "2027-06-26": (schedule_root + "48513", "15:00", "17:00"),
        "2027-06-27": (schedule_root + "48514", "14:00", "16:00"),
    }
    title = "CANDY TUNE 4th ANNIVERSARY LIVE 2027"
    urls = _event_urls(event)
    occurrences = _occurrences(event)
    if (not occurrences or title not in _text(event.get("eventTitle") or event.get("title"))
            or any(row["date"] not in facts for row in occurrences)):
        return
    seller_event = "https://t.pia.jp/pia/event/event.do?eventCd=2691045"
    seller_lots = {
        "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=24656",  # premium
        "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=27443",  # playguide
    }
    verified_seller = seller_event in urls and bool(seller_lots.intersection(urls))
    if not verified_articles.intersection(urls) and not verified_seller and not (
        len(occurrences) == 1 and facts[occurrences[0]["date"]][0] in urls
    ):
        return
    venue = "埼玉県 GMOアリーナさいたま（さいたまスーパーアリーナ）"
    normalized = [dict(row, venue=venue, openTime=facts[row["date"]][1],
                       startTime=facts[row["date"]][2]) for row in occurrences]
    event.update(title=title, eventTitle=title, displayTitle=title, venue=venue,
                 schedule=normalized, openTime=normalized[0]["openTime"],
                 startTime=normalized[0]["startTime"], eventScope=HOSTED)
    event["performanceFactSources"] = _unique_strings(
        [*(event.get("performanceFactSources") or []), news,
         *(url for url in urls if url in verified_articles or url in seller_lots)]
    )


def _merge_verified_arai_birthday_mirror(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Official SCHEDULE 48519 explicitly points to SUKISUKI 6010."""
    official = "https://morestar.asobisystem.com/live_information/detail/48519"
    sale = "https://sukisuki-shop.com/goods/6500000006010"
    def matches(event: dict[str, Any]) -> bool:
        return (event.get("group") == "MORE STAR"
                and _day(event.get("eventDate")) == "2026-12-18"
                and "新井心菜" in _text(event.get("eventTitle") or event.get("title")))
    vendor = [r for r in events if matches(r) and r.get("url") == sale
              and r.get("eventCategory") == "online-benefit"]
    mirrors = [r for r in events if matches(r) and r.get("url") == official
               and r.get("sourceType") == "official-schedule" and not _is_offer(r)
               and not any(_is_offer(offer) for offer in (r.get("offers") or [])
                           if isinstance(offer, dict))]
    if not vendor or not mirrors:
        return events
    for row in vendor:
        venue = "オンライン（MORE STAR YouTube）"
        row.update(venue=venue, startTime="18:00", startTimeApproximate=True,
                   schedule=[{"date": "2026-12-18", "venue": venue, "startTime": "18:00"}])
        row["urls"] = _unique_strings([*_event_urls(row), official])
        row["sourceRowIds"] = _unique_strings([*(row.get("sourceRowIds") or []),
                                                row.get("id"), *(r.get("id") for r in mirrors)])
        row["performanceFactSources"] = _unique_strings(
            [*(row.get("performanceFactSources") or []), official]
        )
    excluded = {id(r) for r in mirrors}
    return [r for r in events if id(r) not in excluded]


def _merge_sakurai_forum_offers(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Fold the external solo show's verified FC and Pia rows into its schedule."""
    schedule = "https://fruitszipper.asobisystem.com/live_information/detail/48487"
    page = "https://t.pia.jp/pia/event/event.do?eventCd=2691027"
    detail = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=13793"
    rows = [e for e in events if e.get("group") == "FRUITS ZIPPER"
            and e.get("eventDate") == "2027-02-04" and e.get("startTime") == "18:00"
            and "東京国際フォーラム" in _text(e.get("venue")) and len(_occurrences(e)) == 1]
    anchors = [e for e in rows if schedule in _event_urls(e) and e.get("entityType") == "performance"
               and not e.get("applyStart") and not e.get("applyEnd") and e.get("url") != detail]
    seller = [e for e in rows if e.get("url") == detail and page in _event_urls(e)
              and not e.get("offers") and _is_offer(e)]
    if len(anchors) != 1:
        return events
    target = anchors[0]
    # The recent-news publisher can supply both expired FC rounds as
    # separate external rows, unlike the distributed schedule collector.
    host = "https://fruitszipper.asobisystem.com"
    sources = []
    for feature, article, begin, end in (
        ("ea34d6e27308eecd081c73e9e195b698", "98611", "2026-12-10T18:00", "2026-12-14T23:59"),
        ("2a033fee68c98cd7df6217753bba84c6", "99549", "2026-12-17T12:00", "2026-12-21T23:59"),
    ):
        fc = [e for e in rows if e.get("url") == f"{host}/feature/{feature}?_normalbrowse_=1"
              and f"{host}/news/detail/{article}" in _event_urls(e)
              and e.get("applyStart") == begin and e.get("applyEnd") == end
              and not e.get("offers") and _is_offer(e)]
        if len(fc) == 1:
            sources.extend(fc)
    if len(seller) == 1:
        sources.extend(seller)
    if not sources:
        return events
    # Refresh only the same lot/round. Keep other rounds and the raw rows.
    offers = list(target.get("offers") or [])
    for source in sources:
        offers = [o for o in offers if o.get("url") != source["url"]
                  or (source["url"] != detail and o.get("applyStart") != source["applyStart"])]
        offers.append(_offer_from_event(source))
    target.update(offers=offers, applicationDisplayMode="offers", applicationStatus="offers",
                  ticketType="複数受付" if len(offers) > 1 else offers[0]["ticketType"])
    target["urls"] = _unique_strings([*_event_urls(target), *(u for e in sources for u in _event_urls(e))])
    target["sourceRowIds"] = _unique_strings([*(target.get("sourceRowIds") or []),
                                               target.get("id"), *(e.get("id") for e in sources)])
    return [e for e in events if e not in sources]


def build_public_events(events: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build one hosted live-performance entity per physical performance.

    Acquisition rows remain untouched in ``events``. The returned public model
    folds FC/playguide/etc. rows into ``offers`` while retaining every source row
    id and URL as provenance. Special events, online events, and external
    appearances remain on their existing dedicated paths.
    """
    raw = [deepcopy(event) for event in events if isinstance(event, dict)]
    raw = _merge_verified_arai_birthday_mirror(raw)
    raw = _merge_sakurai_forum_offers(raw)
    raw, _ = _reconcile_fruits_new_year_2027(raw, allow_missing=False)
    for event in raw:
        _reconcile_verified_candy_fourth_anniversary(event)
        _reconcile_verified_christmas_session(event)
        _reconcile_verified_fc_free_live(event)
        _reconcile_verified_fifth_anniversary(event)
        _reconcile_verified_more_star_first_tour(event)
        archive = event.get("publicViewingArchive")
        if (event.get("entityType") == "special-event"
                and event.get("applicationDisplayMode") == "schedule-only"
                and "offers" not in event
                and isinstance(archive, dict)
                and all(archive.get(key) for key in ("url", "source", "announcement", "since", "until"))):
            # Expanded schedule-only rows lose the offers key after sales end.
            # Keep the public occurrence canonical so the browser can show its
            # verified viewing window without turning it into a ticket offer.
            event["offers"] = []

    # A vendor sometimes publishes only the artist name, which is too sparse
    # for the generic scope classifier and is conservatively marked external.
    # Admit it to a hosted performance only when its exact artist/date/start/
    # venue coordinates match a separately verified hosted row.
    hosted_coordinates: set[tuple[str, str, str, str]] = set()
    for event in raw:
        if not _is_regular_hosted(event):
            continue
        for occurrence in _occurrences(event):
            hosted_coordinates.add((
                _text(event.get("group")),
                _day(occurrence.get("date")),
                _time(occurrence.get("startTime") or event.get("startTime")),
                _venue_key(occurrence.get("venue") or event.get("venue")),
            ))
    for event in raw:
        if _is_regular_hosted(event) or not _is_offer(event):
            continue
        coordinates = {
            (
                _text(event.get("group")),
                _day(occurrence.get("date")),
                _time(occurrence.get("startTime") or event.get("startTime")),
                _venue_key(occurrence.get("venue") or event.get("venue")),
            )
            for occurrence in _occurrences(event)
        }
        if coordinates and coordinates.issubset(hosted_coordinates):
            event["eventScope"] = HOSTED
            event["performanceMatchedToOfficial"] = True
    records: list[dict[str, Any]] = []
    passthrough: list[dict[str, Any]] = []
    for index, event in enumerate(raw):
        if not _is_regular_hosted(event):
            passthrough.append(event)
            continue
        occurrences = _occurrences(event)
        if not occurrences:
            passthrough.append(event)
            continue
        for occurrence_index, occurrence in enumerate(occurrences):
            records.append(
                {
                    "event": event,
                    "occurrence": occurrence,
                    "eventIndex": index,
                    "occurrenceIndex": occurrence_index,
                }
            )

    _reconcile_occurrence_times(records)
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        key = _performance_key(record["event"], record["occurrence"])
        grouped.setdefault(key, []).append(record)

    canonical = [_canonical_entity(key, grouped[key]) for key in sorted(grouped)]
    unfiltered_public_events = passthrough + canonical
    public_events = [
        event
        for event in unfiltered_public_events
        if _text(event.get("group")) not in OUT_OF_SCOPE_SOLO_GROUPS
    ]
    out_of_scope_solo_count = len(unfiltered_public_events) - len(public_events)

    source_occurrence_count = len(records)
    merged_source_occurrences = max(0, source_occurrence_count - len(canonical))
    report = {
        "rawEventCount": len(raw),
        "passthroughEventCount": len(passthrough),
        "performanceEntityCount": len(canonical),
        "sourceOccurrenceCount": source_occurrence_count,
        "mergedSourceOccurrences": merged_source_occurrences,
        "offerCount": sum(len(event.get("offers") or []) for event in canonical),
        "outOfScopeSoloEventCount": out_of_scope_solo_count,
    }
    return public_events, report


def performance_entities(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    public, _ = build_public_events(events)
    return [event for event in public if event.get("entityType") == "performance"]
