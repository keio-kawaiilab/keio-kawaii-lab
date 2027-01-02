#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

from dedupe_official_x_series import all_urls, category, merge_schedules, schedule_rows, text

DATA_PATH = Path("data/live-events.json")
SPECIAL_CATEGORIES = {"release-event", "large-benefit"}
SALE_FIELDS = (
    "ticketProvider", "ticketType", "applyStart", "applyEnd", "resultDate", "paymentEnd",
    "applicationStatus", "applicationWindowVerified", "applicationWindowSource",
    "deadlineVerified", "deadlineSource", "purchaseMethod", "ticketIssueMethod",
    "ticketName", "product", "salesStartTime", "gatheringTime",
)
LIST_FIELDS = ("participants", "ticketBenefits", "numberedCallTimes", "parts", "sourceCandidates")
SALES_PROVIDERS = {"sukisuki", "hmv", "tower", "rakuten", "kawaii-store", "pia", "lawson", "eplus"}
TRACKED_GROUPS = ("FRUITS ZIPPER", "CANDY TUNE", "SWEET STEADY", "CUTIE STREET", "MORE STAR")
SALE_URL_RE = re.compile(
    r"https://(?:api\.)?sukisuki-shop\.com/goods/\d+"
    r"|https://(?:www\.)?hmv\.co\.jp/[^?#]+"
    r"|https://tower\.jp/article/feature_item/[^?#]+"
    r"|https://kawaiilab\.goods-order\.com(?:/[^?#]*)?",
    re.I,
)


def event_category(event: dict) -> str:
    """Return the local canonical category, including online benefit rows."""
    if str(event.get("eventCategory") or "").lower() == "online-benefit":
        return "online-benefit"
    return category(event)


def compact(value: object) -> str:
    return re.sub(r"[\s　・･·|｜!！?？\-–—_()（）\[\]【】『』「」]+", "", text(value)).casefold()


def normalized_series_title(event: dict) -> str:
    value = text(event.get("displayTitle") or event.get("eventTitle") or event.get("title"))
    group = text(event.get("group"))
    if group:
        value = re.sub(rf"^[【〖\[]?\s*{re.escape(group)}\s*[】〗\]]?\s*", "", value, flags=re.I)
    value = re.sub(r"^(?:20\d{2}[./年-])?\d{1,2}[./月-]\d{1,2}日?(?:\([^)]*\)|（[^）]*）)?\s*", "", value)
    value = re.sub(r"(?:@|＠).+$", "", value)
    value = re.sub(r"のファンクラブ限定部.*$", "", value)
    return compact(value)


def normalized_product(event: dict) -> str:
    value = compact(event.get("product"))
    value = re.sub(r"(?:通常盤|初回盤|税込|税抜|円|¥|\\)[0-9,.]*", "", value)
    return value


def venue_key(value: object) -> str:
    value = text(value).casefold()
    value = re.sub(r"^[【\[]\s*(?:大特典会|リリースイベント)\s*[】\]]\s*", "", value)
    value = re.sub(r"^(?:北海道|東京都|京都府|大阪府|.{2,3}県)\s*", "", value)
    # Official SCHEDULE often abbreviates shopping-centre outdoor venues while
    # the later NEWS article names the exact parking block and stage.  Those are
    # source-detail differences, not separate physical events (for example
    # "イオンモール白山 平面駐車場" vs
    # "イオンモール白山 平面B駐車場 特設ステージ").  Remove only a trailing
    # parking/stage qualifier so distinct halls or stores remain independent.
    value = re.sub(
        r"\s*(?:平面\s*)?[a-z0-9]*\s*駐車場(?:\s*特設ステージ)?\s*$",
        "",
        value,
        flags=re.I,
    )
    return compact(value)


def occurrence_keys(event: dict) -> set[tuple[str, str]]:
    return {(str(row.get("date") or "")[:10], venue_key(row.get("venue"))) for row in schedule_rows(event)}


def participant_groups(events: Iterable[dict]) -> list[str]:
    groups = set()
    for event in events:
        group = text(event.get("group"))
        if group in TRACKED_GROUPS:
            groups.add(group)
        for participant in event.get("participants") or []:
            if text(participant) in TRACKED_GROUPS:
                groups.add(text(participant))
    return [group for group in TRACKED_GROUPS if group in groups]


def named_groups(event: dict) -> set[str]:
    value = " ".join(text(event.get(field)) for field in ("title", "eventTitle", "displayTitle"))
    return {group for group in TRACKED_GROUPS if group.casefold() in value.casefold()}


def sale_urls(event: dict) -> set[str]:
    """Return stable retailer URLs that can identify one special event.

    A retailer row can temporarily call a physical benefit event "online" and
    omit its real venue.  An exact shared product/application URL plus the same
    group and event day is stronger identity evidence than that bad venue.
    """
    return {
        value.rstrip("/")
        for value in all_urls(event)
        if SALE_URL_RE.match(value)
    }


def provider(event: dict) -> str:
    raw = text(event.get("ticketProvider") or event.get("primarySource") or event.get("sourceType")).lower()
    # Collectors already resolve the sales channel from the purchase section.
    # Keep that explicit result authoritative: an article can also contain a
    # SUKISUKI support/contact link, which must not turn a Tower/HMV offer into
    # a fake SUKISUKI offer.
    if raw in SALES_PROVIDERS:
        return raw
    joined = " ".join(all_urls(event)).lower()
    if "sukisuki-shop.com/goods/" in joined:
        return "sukisuki"
    if "hmv.co.jp" in joined:
        return "hmv"
    if "tower.jp" in joined:
        return "tower"
    if "rakuten" in joined or "r10.to" in joined:
        return "rakuten"
    if "kawaiilab.goods-order.com" in joined:
        return "kawaii-store"
    if "t.pia.jp" in joined:
        return "pia"
    if "l-tike.com" in joined:
        return "lawson"
    if "eplus.jp" in joined:
        return "eplus"
    return raw if raw in SALES_PROVIDERS else "official"


def is_offer_row(event: dict) -> bool:
    if text(event.get("ticketType")) == "現在受付なし" or str(event.get("applicationStatus") or "").lower() == "none":
        return False
    p = provider(event)
    return bool(
        event.get("applyStart")
        or event.get("applyEnd")
        or event.get("ticketProvider")
        or p in SALES_PROVIDERS
    )


def official_source_urls(event: dict) -> list[str]:
    values = []
    for value in all_urls(event):
        if "asobisystem.com" in value or re.search(r"https://x\.com/[^/]+/status/\d+", value, re.I):
            if value not in values:
                values.append(value)
    return values


def preferred_sales_url(values: list[str], provider_id: str) -> str:
    """Choose the actionable sales page, not an account/help link.

    Retailer articles often include registration, login, FAQ and contact links
    before the actual event page. The old first-domain-match rule therefore
    sent HMV offers to the new-customer form even when the article also exposed
    its event-specific landing page.
    """
    provider_id = text(provider_id).lower()

    def matches(value: str) -> bool:
        lower = value.lower()
        return (
            (provider_id == "sukisuki" and "sukisuki-shop.com" in lower)
            or (provider_id == "hmv" and "hmv.co.jp" in lower)
            or (provider_id == "tower" and "tower.jp" in lower)
            or (provider_id == "rakuten" and ("rakuten" in lower or "r10.to" in lower))
            or (provider_id == "kawaii-store" and "kawaiilab.goods-order.com" in lower)
            or (provider_id == "pia" and "t.pia.jp" in lower)
            or (provider_id == "lawson" and "l-tike.com" in lower)
            or (provider_id == "eplus" and "eplus.jp" in lower)
        )

    candidates = [value for value in values if matches(value)]
    if not candidates:
        return values[0] if values else ""

    def score(value: str) -> tuple[int, int]:
        lower = value.lower()
        if provider_id == "hmv":
            if any(token in lower for token in (
                "/login/", "/help/", "/members/contact", "/newcustomer",
            )):
                return (0, -len(value))
            if "img.hmv.co.jp/cont/online/" in lower:
                return (100, -len(value))
            if "/product/detail/" in lower:
                return (90, -len(value))
        return (50, -len(value))

    return max(candidates, key=score)


def offer_from_event(event: dict) -> dict:
    values = all_urls(event)
    p = provider(event)
    preferred = preferred_sales_url(values, p)
    offer = {
        "sourceRowId": event.get("id"),
        "sourceGroup": event.get("group"),
        "provider": p,
        "url": preferred,
        "urls": values,
    }
    for field in SALE_FIELDS:
        if event.get(field) not in (None, "", [], {}):
            offer[field] = copy.deepcopy(event[field])
    if event.get("applicationDisplayMode") == "notice-only":
        # Special-event entities must preserve notices without turning them into
        # sales. These fields are consumed by the public notice renderer.
        offer["applicationDisplayMode"] = "notice-only"
        for field in ("ticketNotice", "ticketNoticeSecondaryUrl"):
            if event.get(field):
                offer[field] = copy.deepcopy(event[field])
    offer["ticketProvider"] = p
    return offer


def offer_source_group(offer: dict) -> str:
    """Recover the artist identity for a child offer carried by a joint event."""
    explicit = text(offer.get("sourceGroup"))
    # A canonical joint row may be rebuilt with the representative artist's
    # sourceGroup.  Do not let that inherited label overwrite the artist named
    # by the offer's own official deadline/article URL.  These fields are more
    # specific than the entity-wide URL list, which legitimately contains both
    # participants' sources.
    authoritative = " ".join(
        text(offer.get(field)).lower()
        for field in (
            "applicationWindowSource", "deadlineSource",
            "ticketClassificationSource", "discoverySourceUrl",
        )
        if offer.get(field)
    )
    domains = (
        ("fruitszipper.asobisystem.com", "FRUITS ZIPPER"),
        ("candytune.asobisystem.com", "CANDY TUNE"),
        ("sweetsteady.asobisystem.com", "SWEET STEADY"),
        ("cutiestreet.asobisystem.com", "CUTIE STREET"),
        ("morestar.asobisystem.com", "MORE STAR"),
    )
    inferred = {group for domain, group in domains if domain in authoritative}
    if len(inferred) == 1:
        return inferred.pop()
    if explicit and explicit != "KAWAII LAB.合同":
        return explicit
    joined = " ".join(all_urls(offer)).lower()
    return next((group for domain, group in domains if domain in joined), explicit)


def offer_key(offer: dict) -> tuple:
    return (
        text(offer.get("provider") or offer.get("ticketProvider")).lower(),
        text(offer.get("applyStart")),
        text(offer.get("applyEnd")),
        text(offer.get("url")),
    )


def offer_score(offer: dict, parent: dict) -> tuple:
    """Prefer the offer carried by the richer, authoritative event row."""
    return (
        text(parent.get("sourcePublishedAt")),
        not parent.get("_expandedSpecialEntity"),
        parent.get("entityType") != "special-event",
        richness(parent),
        sum(value not in (None, "", [], {}) for value in offer.values()),
        len(all_urls(offer)),
    )


def drop_redundant_generic_offers(offers: list[dict]) -> list[dict]:
    """Prefer a verified sales-provider offer over its generic schedule alias."""
    kept: list[dict] = []
    for offer in offers:
        p = provider(offer)
        generic = p == "official" and text(offer.get("ticketType")) in {"チケット受付", "受付"}
        if not generic:
            kept.append(offer)
            continue
        start, end = text(offer.get("applyStart")), text(offer.get("applyEnd"))
        source_urls = set(all_urls(offer))
        duplicate = any(
            other is not offer
            and provider(other) != "official"
            and text(other.get("applyStart")) == start
            and text(other.get("applyEnd")) == end
            and bool(source_urls.intersection(all_urls(other)))
            for other in offers
        )
        if not duplicate:
            kept.append(offer)
    return kept


def correct_physical_benefit_offer_label(event: dict, offer: dict) -> dict:
    """Repair a stale online label on a verified physical FC benefit offer."""
    corrected = copy.deepcopy(offer)
    if (
        category(event) == "large-benefit"
        and provider(offer) == "sukisuki"
        and "オンライン特典会" in text(offer.get("ticketType"))
        and "オンライン" not in text(event.get("venue"))
        and "抽選" in text(event.get("purchaseMethod"))
        and any("ファンクラブ限定" in text(part.get("content")) for part in event.get("parts") or [] if isinstance(part, dict))
    ):
        corrected["ticketType"] = "FC限定・対象商品応募（抽選／応募受付）"
    return corrected


def compatible_release(a: dict, b: dict) -> bool:
    """Merge release-event rows only when they describe the same occurrence.

    A release series can reuse the same title/product across many different
    dates and venues. Treating the whole series as one entity made a newly
    discovered date disappear into an older card and also leaked occurrence-
    specific timings (sales/gathering/start) across dates. Same-title rows are
    mergeable only when their physical occurrence overlaps.
    """
    if text(a.get("group")) != text(b.get("group")) or category(a) != category(b):
        return False
    if normalized_series_title(a) != normalized_series_title(b):
        return False
    pa, pb = normalized_product(a), normalized_product(b)
    if pa and pb and pa != pb:
        return False

    left, right = occurrence_keys(a), occurrence_keys(b)
    if left.intersection(right):
        return True

    left_days = {day for day, _ in left}
    right_days = {day for day, _ in right}
    if not left_days.intersection(right_days):
        return False

    # Same day with one source missing the venue can still be the same real
    # event. Different days must remain separate public events.
    return any(not venue for _, venue in left) or any(not venue for _, venue in right)


def compatible_benefit(a: dict, b: dict) -> bool:
    if category(a) != category(b):
        return False
    if text(a.get("group")) != text(b.get("group")):
        # Official sites often publish one joint benefit event once per
        # participating group.  Merge those source rows only when both group
        # names are explicitly present in an article title and the physical
        # occurrence is identical.  Same-day events that merely share a venue
        # remain independent.
        groups = set(participant_groups((a, b)))
        if len(groups) < 2 or not any(groups.issubset(named_groups(event)) for event in (a, b)):
            return False
        if not occurrence_keys(a).intersection(occurrence_keys(b)):
            return False
        return True
    left, right = occurrence_keys(a), occurrence_keys(b)
    left_days = {day for day, _ in left}
    right_days = {day for day, _ in right}
    if left_days.intersection(right_days) and sale_urls(a).intersection(sale_urls(b)):
        return True
    if left.intersection(right) and (fivever_joint_source(a) or fivever_joint_source(b)):
        if (named_groups(a) == named_groups(b)
                and (fivever_joint_source(a) or "https://kawaiilab.asobisystem.com/news/detail/99378" in all_urls(a))
                and (fivever_joint_source(b) or "https://kawaiilab.asobisystem.com/news/detail/99378" in all_urls(b))):
            return True
    if normalized_series_title(a) != normalized_series_title(b):
        return False
    if left.intersection(right):
        return True
    if not left_days.intersection(right_days):
        return False
    return any(not venue for _, venue in left) or any(not venue for _, venue in right)


def compatible_online_sales(a: dict, b: dict) -> bool:
    """Merge sale rounds only when they identify the exact same stream.

    SUKISUKI publishes a new goods URL for an additional/first-come sale of an
    existing online benefit stream.  Those URLs are separate offers, not
    separate event cards.  Keep this deliberately stricter than the physical
    special-event matcher: title, group, day, start time and online venue must
    all be present and identical.  This preserves genuinely different member
    sessions and never guesses from a generic online venue alone.
    """
    if event_category(a) != "online-benefit" or event_category(b) != "online-benefit":
        return False
    if text(a.get("group")) != text(b.get("group")):
        return False
    title = normalized_series_title(a)
    if not title or title != normalized_series_title(b):
        return False
    left_rows, right_rows = schedule_rows(a), schedule_rows(b)
    if len(left_rows) != 1 or len(right_rows) != 1:
        return False
    left, right = left_rows[0], right_rows[0]
    left_day, right_day = str(left.get("date") or "")[:10], str(right.get("date") or "")[:10]
    left_time = text(left.get("startTime") or a.get("startTime"))
    right_time = text(right.get("startTime") or b.get("startTime"))
    left_venue = venue_key(left.get("venue") or a.get("venue"))
    right_venue = venue_key(right.get("venue") or b.get("venue"))
    return bool(
        left_day and left_day == right_day
        and left_time and left_time == right_time
        and left_venue and left_venue == right_venue
        and "オンライン" in text(left.get("venue") or a.get("venue"))
        and "オンライン" in text(right.get("venue") or b.get("venue"))
    )


def components(items: list[dict], related) -> list[list[dict]]:
    remaining = list(items)
    output: list[list[dict]] = []
    while remaining:
        component = [remaining.pop(0)]
        changed = True
        while changed:
            changed = False
            keep = []
            for item in remaining:
                if any(related(item, current) for current in component):
                    component.append(item)
                    changed = True
                else:
                    keep.append(item)
            remaining = keep
        output.append(component)
    return output


def richness(event: dict) -> tuple[int, int, int, int]:
    official = len(official_source_urls(event))
    filled = sum(value not in (None, "", [], {}) for value in event.values())
    details = sum(len(event.get(field) or []) for field in LIST_FIELDS if isinstance(event.get(field), list))
    return official, details, filled, len(all_urls(event))


def explode_schedule_only_benefit_series(event: dict) -> list[dict]:
    """Split a schedule-only benefit series into physical occurrences.

    A later official article may add full sale details for just one date.  If a
    multi-date placeholder remains intact, that date renders twice and its
    occurrence-specific parts can leak onto the other dates.  Offer-bearing
    rows are left intact because their window may intentionally cover a series.
    """
    if category(event) != "large-benefit":
        return [event]
    if is_offer_row(event) or event.get("offers"):
        return [event]
    rows = schedule_rows(event)
    if len(rows) <= 1:
        return [event]
    result: list[dict] = []
    parent_id = str(event.get("id") or "special-event")
    for index, row in enumerate(rows):
        day = str(row.get("date") or "")[:10]
        if not day:
            continue
        occurrence = copy.deepcopy(event)
        occurrence["id"] = f"{parent_id}--{day}" + (f"-{index}" if index else "")
        occurrence["eventDate"] = day
        occurrence["eventEndDate"] = day
        occurrence["eventDates"] = [day]
        occurrence["eventCount"] = 1
        occurrence["schedule"] = [copy.deepcopy(row)]
        if row.get("venue"):
            occurrence["venue"] = row["venue"]
        result.append(occurrence)
    return result or [event]


def distinct_dicts(values: Iterable[object]) -> list:
    output = []
    seen = set()
    for value in values:
        if value in (None, "", [], {}):
            continue
        marker = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if marker in seen:
            continue
        seen.add(marker)
        output.append(copy.deepcopy(value))
    return output


def merge_list_fields(entity: dict, items: list[dict]) -> None:
    for field in LIST_FIELDS:
        if field in {"parts", "numberedCallTimes"}:
            candidates = [item for item in items if isinstance(item.get(field), list) and item.get(field)]
            if candidates:
                # Later official articles can revise the timetable.  Appending
                # both revisions creates duplicate part numbers and conflicting
                # times, so keep the newest sourced timetable as one unit.
                latest = max(
                    candidates,
                    key=lambda item: (
                        bool(official_source_urls(item)),
                        text(item.get("sourcePublishedAt")),
                        not item.get("_expandedSpecialEntity"),
                        item.get("entityType") != "special-event",
                        richness(item),
                    ),
                )
                entity[field] = copy.deepcopy(latest[field])
            continue
        merged = distinct_dicts(value for item in items for value in (item.get(field) or []) if isinstance(item.get(field), list))
        if merged:
            entity[field] = merged


def canonical_key(items: list[dict], schedule: list[dict]) -> str:
    first = items[0]
    participants = participant_groups(items)
    group = "/".join(participants) if participants else text(first.get("group"))
    cat = event_category(first)
    title = normalized_series_title(first)
    if cat == "large-benefit" and len(participants) > 1:
        title = "joint-large-benefit"
    product = next((normalized_product(item) for item in items if normalized_product(item)), "")
    occurrence = schedule[0] if schedule else {}
    day = str(occurrence.get("date") or "")
    venue = venue_key(occurrence.get("venue"))
    # Different release-event dates/venues are different physical events.
    # The old key omitted the occurrence for release events, so correctly
    # separated rows still received the same canonical id. The release audit
    # then quarantined the duplicate id and restored the previous merged row.
    # Include the physical occurrence in every special-event canonical id.
    if cat == "release-event":
        return "|".join((group, cat, title, product, day, venue))
    if cat == "online-benefit":
        start = text(occurrence.get("startTime") or first.get("startTime"))
        return "|".join((group, cat, title, day, start, venue))
    return "|".join((group, cat, title, day, venue))


def is_region_only_venue(value: object) -> bool:
    return bool(re.fullmatch(r"(?:北海道|東京都|京都府|大阪府|.{2,3}県)", text(value)))


def dedupe_schedule_occurrences(rows: list[dict]) -> list[dict]:
    """Collapse formatting variants of the same physical occurrence.

    Official schedule placeholders sometimes use only a prefecture while the
    detail article names the real venue.  On the same date and compatible start
    time, collapse that alias only when it has exactly one specific-venue
    candidate.  This keeps multiple same-day venues independent.
    """
    output: list[dict] = []
    positions: dict[tuple[str, str], int] = {}

    def merge_rows(current: dict, row: dict) -> dict:
        def score(value: dict) -> tuple[bool, bool, int]:
            prefixed = bool(re.match(r"^[【\[]", text(value.get("venue"))))
            return (
                not is_region_only_venue(value.get("venue")),
                not prefixed,
                sum(item not in (None, "", [], {}) for item in value.values()),
            )

        preferred, supplement = (row, current) if score(row) > score(current) else (current, row)
        merged = copy.deepcopy(preferred)
        for field, value in supplement.items():
            if merged.get(field) in (None, "", [], {}) and value not in (None, "", [], {}):
                merged[field] = copy.deepcopy(value)
        return merged

    for raw in rows:
        row = copy.deepcopy(raw)
        day = str(row.get("date") or "")[:10]
        key = (day, venue_key(row.get("venue")))
        index = positions.get(key)
        if index is None:
            row_start = text(row.get("startTime"))
            candidates = [
                candidate_index
                for candidate_index, candidate in enumerate(output)
                if str(candidate.get("date") or "")[:10] == day
                and (
                    not row_start
                    or not text(candidate.get("startTime"))
                    or text(candidate.get("startTime")) == row_start
                )
                and is_region_only_venue(candidate.get("venue")) != is_region_only_venue(row.get("venue"))
            ]
            if len(candidates) == 1:
                index = candidates[0]
        if index is None:
            positions[key] = len(output)
            output.append(row)
            continue
        output[index] = merge_rows(output[index], row)
        positions[key] = index
        merged_key = (day, venue_key(output[index].get("venue")))
        positions[merged_key] = index
    return output


def drop_retailer_online_aliases(items: list[dict], rows: list[dict]) -> list[dict]:
    """Discard a retailer-only online venue when the official physical venue exists.

    This is intentionally limited to large-benefit rows connected by the exact
    same sales URL on the same day.  Real online benefits and different dates
    therefore remain independent events.
    """
    if not items or category(items[0]) != "large-benefit":
        return rows
    linked = any(
        sale_urls(left).intersection(sale_urls(right))
        for index, left in enumerate(items)
        for right in items[index + 1:]
    )
    if not linked:
        return rows
    physical_days = {
        str(row.get("date") or "")[:10]
        for row in rows
        if "オンライン" not in text(row.get("venue"))
    }
    return [
        row for row in rows
        if not (
            str(row.get("date") or "")[:10] in physical_days
            and "オンライン" in text(row.get("venue"))
        )
    ]


def make_entity(items: list[dict]) -> dict:
    representative = max(
        items,
        key=lambda item: (
            bool(official_source_urls(item)),
            text(item.get("sourcePublishedAt")),
            not item.get("_expandedSpecialEntity"),
            item.get("entityType") != "special-event",
            richness(item),
        ),
    )
    entity = copy.deepcopy(representative)
    schedule = dedupe_schedule_occurrences(merge_schedules(items))
    schedule = drop_retailer_online_aliases(items, schedule)
    dates = list(dict.fromkeys(row["date"] for row in schedule if row.get("date")))
    venues = list(dict.fromkeys(text(row.get("venue")) for row in schedule if text(row.get("venue"))))
    key = canonical_key(items, schedule)
    canonical_id = "special-" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

    offers = []
    seen_offers: dict[tuple, tuple[int, tuple]] = {}
    for item in items:
        existing = item.get("offers") if isinstance(item.get("offers"), list) else []
        source_offers = [dict(value) for value in existing if isinstance(value, dict)]
        if is_offer_row(item):
            source_offers.append(offer_from_event(item))
        for offer in source_offers:
            offer_values = all_urls(offer)
            offer["url"] = preferred_sales_url(offer_values, provider(offer))
            source_group = offer_source_group(offer)
            if source_group:
                offer["sourceGroup"] = source_group
            marker = offer_key(offer)
            score = offer_score(offer, item)
            if marker in seen_offers:
                index, current_score = seen_offers[marker]
                if score > current_score:
                    offers[index] = offer
                    seen_offers[marker] = (index, score)
                continue
            seen_offers[marker] = (len(offers), score)
            offers.append(offer)

    source_urls = []
    for item in items:
        for value in all_urls(item):
            if value not in source_urls:
                source_urls.append(value)
    source_row_ids = []
    for item in items:
        existing_ids = item.get("sourceRowIds") if isinstance(item.get("sourceRowIds"), list) else []
        values = existing_ids or ([item.get("id")] if item.get("id") else [])
        for value in values:
            value = str(value)
            if value and value not in source_row_ids:
                source_row_ids.append(value)

    entity["id"] = canonical_id
    entity["entityType"] = "special-event"
    entity["specialEventEntityVersion"] = 1
    entity["sourceRowIds"] = source_row_ids
    offers = drop_redundant_generic_offers(offers)
    entity["offers"] = offers
    entity["eventCategory"] = event_category(representative)
    participants = participant_groups(items)
    if len(participants) > 1:
        entity["group"] = "KAWAII LAB.合同"
        entity["participants"] = participants
        if entity["eventCategory"] == "large-benefit":
            entity["displayTitle"] = f"{'／'.join(participants)} 大特典会"
    entity["schedule"] = schedule
    entity["eventCount"] = len(schedule)
    if dates:
        entity["eventDate"] = dates[0]
        entity["eventDates"] = dates
        entity["eventEndDate"] = dates[-1]
    if venues:
        entity["venues"] = venues
        entity["venue"] = venues[0] if len(venues) == 1 else f"複数会場（全{len(schedule)}公演）"
    entity["urls"] = source_urls
    offers = reconcile_fivever_joint_offers(entity, offers)
    # The two edition requirements belong to the event, not the open offers.
    # After Dec 25 both cart URLs remain as evidence on the schedule-only row.
    if fivever_joint_source(entity) and {url for _, _, url, _ in FIVEVER_JOINT_SALES}.issubset(
        set(source_urls) | {offer.get("url") for offer in offers}
    ):
        entity["product"] = "「5EVER KAWAII♡」" + "／".join(
            f"{group}盤 {quantity}枚セット" for group, _, _, quantity in FIVEVER_JOINT_SALES
        ) + "（各盤1枚1,200円・税込）"
        if entity.get("ticketIssueMethod") == "対象商品の購入後に案内される電子チケットまたは参加券":
            entity["ticketIssueMethod"] = (
                "1次受付分は1/8に楽天ブックスからシリアルコードをメールで送付予定。"
                "各部の受付前にSUKISUKIの「チケット/参加券」で発券し、当日はQRコードを提示。"
            )
    representative_url = next(
        (
            text(representative.get(field))
            for field in ("discoverySourceUrl", "applicationWindowSource", "deadlineSource", "url")
            if "asobisystem.com" in text(representative.get(field))
        ),
        "",
    )
    official = (
        representative_url
        if "asobisystem.com" in representative_url
        else next((u for u in source_urls if "asobisystem.com" in u), None)
    ) or next(
        (u for u in source_urls if re.search(r"https://x\.com/[^/]+/status/\d+", u, re.I)), None
    )
    if official:
        entity["url"] = official
    elif source_urls:
        entity["url"] = source_urls[0]

    merge_list_fields(entity, items)

    # Sale/lot rows are children of the event entity. The parent stays a neutral
    # schedule record so one real-world event can never become multiple cards.
    for field in ("ticketProvider", "applyStart", "applyEnd", "resultDate", "paymentEnd", "applicationWindowVerified"):
        entity.pop(field, None)
    entity["ticketType"] = "現在受付なし"
    entity["applicationStatus"] = "none"
    entity["applicationDisplayMode"] = "offers" if offers else "schedule-only"
    if not offers:
        entity.setdefault("specialDetailsStatus", "awaiting-details")

    if any(str(item.get("sourceType") or "").startswith("official") for item in items):
        if any(str(item.get("sourceType") or "") == "official-special" for item in items):
            entity["sourceType"] = "official-special"
        elif any(str(item.get("sourceType") or "") == "official-social" for item in items):
            entity["sourceType"] = "official-social"
        entity["primarySource"] = "official"
    if any(not item.get("sourceStale") for item in items):
        for field in ("sourceStale", "sourceStaleSince", "releaseRetentionReason"):
            entity.pop(field, None)
    entity["offers"] = [correct_physical_benefit_offer_label(entity, offer) for offer in offers]
    entity.pop("_expandedSpecialEntity", None)
    for offer in entity["offers"]:
        offer.pop("_expandedSpecialEntity", None)
    return entity


def reconcile_cutie_christmas_online_source(event: dict) -> dict:
    """Two verified product pages, one Dec 17 stream, distinct sale windows."""
    title = "CUTIE STREET クリスマス オンライン特典会"
    day, venue = "2026-12-17", "オンライン（SUKISUKI）"
    if (event.get("group") != "CUTIE STREET" or event.get("eventDate") != day
            or event.get("entityType") == "special-event"):
        return event
    products = {"https://sukisuki-shop.com/goods/6500000005951",
                "https://sukisuki-shop.com/goods/6500000005952"}
    if not products.intersection(all_urls(event)):
        return event
    # Collection/restoration can leave an obsolete venue or a physical
    # category even though both exact seller products identify this stream.
    return {**event, "title": title, "eventTitle": title, "displayTitle": title,
            "eventCategory": "online-benefit", "venue": venue, "startTime": "12:30",
            "schedule": [{"date": day, "venue": venue, "startTime": "12:30"}]}


FIVEVER_JOINT_DATE = "2027-01-24"
FIVEVER_JOINT_VENUE = "東京都 ベルサール渋谷ガーデンB1F"
FIVEVER_JOINT_SALES = (
    ("SWEET STEADY", "https://sweetsteady.asobisystem.com/news/detail/100037",
     "https://r10.to/hYEWPg", 3),
    ("MORE STAR", "https://morestar.asobisystem.com/news/detail/100059",
     "https://r10.to/h5soPq", 2),
)
# The revised MORE STAR notice separates its window from the older common announcement.
FIVEVER_JOINT_STARTS = {"SWEET STEADY": "2026-12-22T20:00", "MORE STAR": "2026-12-23T20:00"}
FIVEVER_JOINT_END = "2026-12-25T12:00"


def fivever_joint_source(row: dict) -> bool:
    return (
        event_category(row) == "large-benefit"
        and occurrence_keys(row) == {(FIVEVER_JOINT_DATE, venue_key(FIVEVER_JOINT_VENUE))}
        and named_groups(row) == {group for group, *_ in FIVEVER_JOINT_SALES}
        and any(article in all_urls(row) for _, article, _, _ in FIVEVER_JOINT_SALES)
    )


def reconcile_fivever_joint_venue(rows: list[dict]) -> None:
    # The umbrella itinerary predates the artist articles and lacks the floor.
    # Match only this dated special event; other floors are not venue aliases.
    if not any(fivever_joint_source(row) for row in rows):
        return
    for row in rows:
        if (
            event_category(row) == "large-benefit"
            and occurrence_keys(row) == {(FIVEVER_JOINT_DATE, venue_key("ベルサール渋谷ガーデン"))}
            and named_groups(row) == {group for group, *_ in FIVEVER_JOINT_SALES}
            and "https://kawaiilab.asobisystem.com/news/detail/99378" in all_urls(row)
        ):
            row["venue"] = FIVEVER_JOINT_VENUE
            row["venues"] = [FIVEVER_JOINT_VENUE]
            row["schedule"] = [{**slot, "venue": FIVEVER_JOINT_VENUE} for slot in schedule_rows(row)]


def reconcile_fivever_joint_offers(entity: dict, offers: list[dict]) -> list[dict]:
    # Both official articles carry both retailer URLs, but each URL buys a
    # different edition/participation right. The generic provider picker sees
    # one retailer and otherwise picks the first URL for both artists.
    if not fivever_joint_source(entity):
        return offers
    urls = {url for _, _, url, _ in FIVEVER_JOINT_SALES}
    if not urls.issubset(all_urls(entity)):
        return offers
    matching = [o for o in offers if provider(o) == "rakuten" and o.get("url") in urls
                and o.get("applyStart") in FIVEVER_JOINT_STARTS.values()
                and o.get("applyEnd") == FIVEVER_JOINT_END
                and o.get("applicationWindowVerified") is True]
    if not matching:
        return offers
    result = [o for o in offers if o not in matching]
    for group, article, url, quantity in FIVEVER_JOINT_SALES:
        start = FIVEVER_JOINT_STARTS[group]
        own = max(matching, key=lambda o: (
            o.get("url") == url and o.get("applyStart") == start,
            o.get("url") == url,
            o.get("applicationWindowSource") == article and o.get("applyStart") == start,
        ))
        result.append(dict(own, sourceGroup=group, url=url, urls=[url, article],
                           applyStart=start,
                           applicationWindowSource=article, deadlineSource=article,
                           ticketType=f"{group}盤 {quantity}枚セット予約（参加権付き・先着／1次受付）",
                           product=f"「5EVER KAWAII♡」{group}盤 {quantity}枚セット"))
    return result


def prefer_second_lottery_details(event: dict) -> None:
    """Keep both offers, but don't use the superseded lottery for stream details."""
    offers = event.get("offers") or []
    if len(offers) != 2 or not all(isinstance(o, dict) for o in offers):
        return
    first, second = sorted(offers, key=lambda o: text(o.get("applyStart")))
    if (event.get("url") != first.get("url")
            or first.get("ticketType") != "オンライン特典会・抽選販売"
            or second.get("ticketType") != "オンライン特典会・2次抽選販売"
            or not all(re.fullmatch(r"https://sukisuki-shop\.com/goods/\d+", text(o.get("url")))
                       for o in offers)):
        return
    times = [text(o.get(k)) for o in (first, second) for k in ("applyStart", "applyEnd")]
    if (all(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", v) for v in times)
            and times[0] < times[1] < times[2] < times[3]):
        event["url"] = second["url"]


def normalize_events(events: list[dict]) -> tuple[list[dict], dict]:
    ordinary = []
    releases = []
    benefits = []
    online = []
    already_canonical = 0
    expanded_events = [
        occurrence
        for raw in events
        for occurrence in explode_schedule_only_benefit_series(
            reconcile_cutie_christmas_online_source(copy.deepcopy(raw))
        )
    ]
    reconcile_fivever_joint_venue(expanded_events)
    for event in expanded_events:
        cat = event_category(event)
        if cat == "online-benefit":
            online.append(event)
        elif cat not in SPECIAL_CATEGORIES:
            ordinary.append(event)
        elif cat == "release-event":
            releases.append(event)
            already_canonical += int(event.get("entityType") == "special-event")
        else:
            benefits.append(event)
            already_canonical += int(event.get("entityType") == "special-event")

    release_components = components(releases, compatible_release)
    benefit_components = components(benefits, compatible_benefit)
    all_components = release_components + benefit_components
    entities = [make_entity(component) for component in all_components]
    online_components = components(online, compatible_online_sales)
    online_entities = [
        make_entity(component) if len(component) > 1 else component[0]
        for component in online_components
    ]
    for stream in online_entities:
        prefer_second_lottery_details(stream)
    # Official index reconciliation may reinsert a time-less copy of this
    # exact stream after the goods rows have already been consolidated.
    official_cutie = "https://cutiestreet.asobisystem.com/live_information/detail/48776"
    cutie_goods = {"https://sukisuki-shop.com/goods/6500000005951",
                   "https://sukisuki-shop.com/goods/6500000005952"}
    linked = next((event for event in online_entities if event.get("group") == "CUTIE STREET"
                   and event.get("eventDate") == "2026-12-17" and event.get("startTime") == "12:30"
                   and official_cutie in all_urls(event)
                   and any(o.get("url") in cutie_goods for o in event.get("offers") or []
                           if isinstance(o, dict))), None)
    if linked:
        online_entities = [event for event in online_entities
                           if not (event is not linked and event.get("group") == "CUTIE STREET"
                                   and event.get("eventDate") == "2026-12-17"
                                   and not event.get("startTime")
                                   and event.get("url") == official_cutie
                                   and event.get("applicationDisplayMode") == "schedule-only"
                                   and not event.get("offers"))]
    internal_schedule_rows_collapsed = sum(
        max(0, len(merge_schedules(component)) - len(entity.get("schedule") or []))
        for component, entity in zip(all_components, entities)
    )
    result = ordinary + entities + online_entities
    result.sort(key=lambda event: (
        str(event.get("eventDate") or "9999-12-31"),
        str(event.get("group") or ""),
        str(event.get("eventCategory") or ""),
        str(event.get("id") or ""),
    ))
    source_special_rows = len(releases) + len(benefits)
    return result, {
        "sourceSpecialRows": source_special_rows,
        "canonicalSpecialEvents": len(entities),
        "rowsCollapsed": max(0, source_special_rows - len(entities)),
        "releaseEventEntities": len(release_components),
        "largeBenefitEntities": len(benefit_components),
        "onlineBenefitEntities": len(online_components),
        "onlineSaleRowsCollapsed": sum(max(0, len(component) - 1) for component in online_components),
        "alreadyCanonicalRows": already_canonical,
        "internalScheduleRowsCollapsed": internal_schedule_rows_collapsed,
    }


def _logical_duplicate_signature(event: dict) -> str:
    """Stable public-row identity used only to repair accidental id collisions.

    URLs and collector bookkeeping are intentionally excluded: two collectors
    can describe the same public row with different source metadata.  Sales
    windows/providers stay in the signature so simultaneous ticket channels are
    never collapsed merely because a buggy collector reused an id.
    """
    schedule = []
    for row in schedule_rows(event):
        schedule.append({
            "date": str(row.get("date") or "")[:10],
            "venue": venue_key(row.get("venue") or event.get("venue")),
            "openTime": text(row.get("openTime")),
            "startTime": text(row.get("startTime")),
        })
    payload = {
        "group": text(event.get("group")),
        "category": category(event),
        "title": normalized_series_title(event),
        "eventDate": str(event.get("eventDate") or "")[:10],
        "eventDates": sorted(str(value)[:10] for value in event.get("eventDates") or [] if value),
        "schedule": schedule,
        "venue": venue_key(event.get("venue")),
        "startTime": text(event.get("startTime")),
        "ticketProvider": text(event.get("ticketProvider")).casefold(),
        "ticketType": text(event.get("ticketType")).casefold(),
        "applyStart": text(event.get("applyStart")),
        "applyEnd": text(event.get("applyEnd")),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _merge_duplicate_id_rows(items: list[dict]) -> dict:
    """Keep the richest copy of one logical row while preserving source links."""
    winner = copy.deepcopy(max(items, key=richness))
    merged_urls = []
    for item in items:
        for value in all_urls(item):
            if value not in merged_urls:
                merged_urls.append(value)
    if merged_urls:
        winner["urls"] = merged_urls
        if not winner.get("url"):
            winner["url"] = merged_urls[0]

    for field in ("sourceRowIds", "sourceCandidates", "auditCorrectionIds"):
        values = []
        for item in items:
            raw = item.get(field)
            if isinstance(raw, list):
                for value in raw:
                    if value not in (None, "") and value not in values:
                        values.append(value)
        if values:
            winner[field] = values
    return winner


def repair_duplicate_event_ids(events: list[dict]) -> tuple[list[dict], dict]:
    """Fail soft on local event-id collisions without dropping distinct events.

    Exact logical duplicates are collapsed to the richest row.  If one id was
    accidentally reused for genuinely different rows, keep every row and give
    all but one a deterministic suffix derived from its public identity.  This
    prevents a single collector/id regression from freezing the whole calendar.
    """
    buckets: dict[str, list[dict]] = {}
    passthrough: list[dict] = []
    order: list[str] = []
    for raw in events:
        event = copy.deepcopy(raw)
        event_id = text(event.get("id"))
        if not event_id:
            passthrough.append(event)
            continue
        if event_id not in buckets:
            buckets[event_id] = []
            order.append(event_id)
        buckets[event_id].append(event)

    repaired: list[dict] = list(passthrough)
    collisions = 0
    collapsed = 0
    disambiguated = 0
    details = []

    for event_id in order:
        items = buckets[event_id]
        if len(items) == 1:
            repaired.append(items[0])
            continue

        collisions += 1
        by_signature: dict[str, list[dict]] = {}
        for item in items:
            signature = _logical_duplicate_signature(item)
            by_signature.setdefault(signature, []).append(item)

        logical_rows = [
            (signature, _merge_duplicate_id_rows(group))
            for signature, group in sorted(by_signature.items(), key=lambda pair: pair[0])
        ]
        collapsed += len(items) - len(logical_rows)

        assigned = []
        for index, (signature, row) in enumerate(logical_rows):
            if index:
                suffix = hashlib.sha1(signature.encode("utf-8")).hexdigest()[:10]
                row["id"] = f"{event_id}--{suffix}"
                row["idCollisionRepairedFrom"] = event_id
                disambiguated += 1
            repaired.append(row)
            assigned.append(str(row.get("id") or ""))

        details.append({
            "originalId": event_id,
            "sourceRows": len(items),
            "logicalRows": len(logical_rows),
            "assignedIds": assigned,
        })

    repaired.sort(key=lambda event: (
        str(event.get("eventDate") or "9999-12-31"),
        str(event.get("group") or ""),
        str(event.get("eventCategory") or ""),
        str(event.get("id") or ""),
    ))
    return repaired, {
        "duplicateEventIdCollisions": collisions,
        "duplicateEventRowsCollapsed": collapsed,
        "duplicateEventIdsDisambiguated": disambiguated,
        "duplicateEventIdRepairs": details,
    }


def reconcile_online_placeholders(events: list[dict]) -> tuple[list[dict], int]:
    """Attach official schedule occurrences to uniquely identified sales events.

    Official schedules can bundle several days under a generic title. Match
    each day separately; never combine two goods pages or infer identity from
    the online venue alone. Ambiguous matches and unmatched days are retained.
    """
    events = copy.deepcopy(events)

    def online(event):
        return event.get("eventCategory") == "online-benefit"

    def goods(event):
        return any(re.search(r"https://(?:api\.)?sukisuki-shop\.com/goods/\d+", url) for url in all_urls(event))

    detailed = [event for event in events if online(event) and goods(event)]
    output = []
    matched = 0
    for event in events:
        official_urls = [url for url in all_urls(event) if "asobisystem.com/live_information/detail/" in url]
        if not (online(event) and not goods(event) and official_urls
                and not event.get("offers") and not event.get("applyStart") and not event.get("applyEnd")
                and (event.get("ticketType") == "現在受付なし" or event.get("applicationStatus") == "none")):
            output.append(event)
            continue
        remaining = []
        for occurrence in schedule_rows(event):
            day = occurrence["date"]
            title = normalized_series_title(event)
            generic = title in {compact("オンライン特典会"), compact("オンラインサイン会")}
            candidates = []
            for target in detailed:
                if target.get("group") != event.get("group"):
                    continue
                if not generic and title != normalized_series_title(target):
                    continue
                if generic and not normalized_series_title(target).endswith(title):
                    continue
                for target_row in schedule_rows(target):
                    if target_row["date"] != day:
                        continue
                    start = occurrence.get("startTime") or event.get("startTime")
                    target_start = target_row.get("startTime") or target.get("startTime")
                    if start and target_start and start != target_start:
                        continue
                    candidates.append(target)
                    break
            if len(candidates) != 1:
                remaining.append(occurrence)
                continue
            target = candidates[0]
            target["urls"] = list(dict.fromkeys(all_urls(target) + all_urls(event)))
            if len(schedule_rows(event)) == 1 and len(official_urls) == 1:
                target.setdefault("officialScheduleUrl", official_urls[0])
            matched += 1
        if remaining:
            if len(remaining) != len(schedule_rows(event)):
                event["schedule"] = remaining
                event["eventDates"] = list(dict.fromkeys(row["date"] for row in remaining))
                event["eventDate"] = event["eventDates"][0]
                event["eventEndDate"] = event["eventDates"][-1]
                event["eventCount"] = len(remaining)
            output.append(event)
        elif not schedule_rows(event):
            output.append(event)
    return output, matched


def reconnect_fivever_more_star_schedule_sources(events: list[dict]) -> int:
    """Preserve dated group programme pages on the central release itinerary.

    The merged itinerary already has both performances. Restore exact official
    provenance, not another card or an assumed ticket acceptance.
    """
    official = "https://kawaiilab.asobisystem.com/news/detail/99378"
    aliases = {
        ("2027-02-06", venue_key("東京都 都内某所")): "https://morestar.asobisystem.com/live_information/detail/48638",
        ("2027-02-10", venue_key("北海道 サッポロファクトリー アトリウム")): "https://morestar.asobisystem.com/live_information/detail/48639",
    }
    added = 0
    for row in events:
        urls = all_urls(row)
        if (row.get("group") != "MORE STAR" or event_category(row) != "release-event"
                or "5EVER KAWAII" not in str(row.get("title") or "").upper()
                or official not in urls):
            continue
        matches = occurrence_keys(row)
        extra = [url for slot, url in aliases.items() if slot in matches and url not in urls]
        if extra:
            row["urls"] = [*urls, *extra]
            added += len(extra)
        # The aggregate keeps both dates. Schedule-only occurrences can each
        # link to the matching artist detail without duplicating future offers.
        if matches == set(aliases):
            exact = {day: {"sourceUrl": url} for (day, _), url in aliases.items()}
            # The static aggregate card also needs a source valid on both dates.
            if row.get("url") in aliases.values():
                row["url"] = official
            if row.get("applicationDisplayMode") == "schedule-only" and not row.get("offers"):
                if not row.get("occurrenceDetails") or row["occurrenceDetails"] == exact:
                    row["displayByOccurrence"] = True
                    row["occurrenceDetails"] = exact
            elif row.get("occurrenceDetails") == exact:
                row.pop("occurrenceDetails", None)
                row.pop("displayByOccurrence", None)
    return added


def normalize_payload(payload: dict) -> tuple[dict, dict]:
    rows = [dict(event) for event in payload.get("events", []) if isinstance(event, dict)]
    rows, online_matched = reconcile_online_placeholders(rows)
    normalized, report = normalize_events(rows)
    normalized, id_report = repair_duplicate_event_ids(normalized)
    attached = reconnect_fivever_more_star_schedule_sources(normalized)
    report = {**report, **id_report, "onlinePlaceholderOccurrencesMerged": online_matched,
              "fiveverDatedScheduleSourcesAttached": attached}
    out = dict(payload)
    out["events"] = normalized
    public = payload.get("publicEvents")
    if isinstance(public, list):
        public_rows = [dict(event) for event in public if isinstance(event, dict)]
        public_rows, public_online_matched = reconcile_online_placeholders(public_rows)
        public_normalized, public_report = normalize_events(public_rows)
        public_normalized, public_id_report = repair_duplicate_event_ids(public_normalized)
        public_attached = reconnect_fivever_more_star_schedule_sources(public_normalized)
        out["publicEvents"] = public_normalized
        report["publicEvents"] = {
            **public_report,
            **public_id_report,
            "onlinePlaceholderOccurrencesMerged": public_online_matched,
            "fiveverDatedScheduleSourcesAttached": public_attached,
        }
    out["specialEventNormalization"] = report
    return out, report


def validate(payload: dict) -> list[str]:
    errors = []
    for collection in ("events", "publicEvents"):
        if collection == "publicEvents" and not isinstance(payload.get(collection), list):
            continue
        seen_ids = set()
        for event in payload.get(collection, []):
            if not isinstance(event, dict):
                continue
            event_id = text(event.get("id"))
            prefix = "public " if collection == "publicEvents" else ""
            if event_id and event_id in seen_ids:
                errors.append(f"duplicate {prefix}event id after normalization: {event_id}")
            seen_ids.add(event_id)
            if category(event) not in SPECIAL_CATEGORIES:
                continue
            if event.get("entityType") != "special-event" or event.get("specialEventEntityVersion") != 1:
                errors.append(f"{prefix}special row is not canonical: {event_id or event.get('title')}")
            seen_offers = set()
            for offer in event.get("offers") or []:
                if not isinstance(offer, dict):
                    errors.append(f"invalid {prefix}offer child: {event_id}")
                    continue
                marker = offer_key(offer)
                if marker in seen_offers:
                    errors.append(f"duplicate {prefix}offer child: {event_id} {marker}")
                seen_offers.add(marker)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Normalize release events and large benefit events into one event entity with child sale offers")
    parser.add_argument("--data", type=Path, default=DATA_PATH)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = json.loads(args.data.read_text(encoding="utf-8"))
    normalized, report = normalize_payload(payload)
    errors = validate(normalized)
    if args.check:
        print(json.dumps({**report, "errors": errors}, ensure_ascii=False, indent=2))
        return 1 if errors else 0
    args.data.write_text(json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**report, "errors": errors}, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
