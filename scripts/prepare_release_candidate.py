#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

import dedupe_official_x_series as official_x_dedupe
import dedupe_verified_free_live as verified_free_live
import sanitize_live_events as sanitizer
from apply_known_schedule_corrections import (
    _attach_candy_december_lineup_notice,
    _attach_dec15_online_benefit_viewing, _attach_dec17_cutie_online_benefit_viewing,
    _attach_arai_online_benefit_viewing,
    _attach_dec17_fruits_online_benefit_viewing, _attach_dec18_fruits_online_benefit_viewing,
    _attach_shiraishi_online_benefit_viewing,
    _enrich_sakurai_solo_time_and_notice, apply_known_corrections,
    _reconcile_dec20_online_benefit_times,
)
from expand_special_event_entities import expand_payload
from schedule_scope import IF_MATES_ONLY_SCHEDULE_URL
from enforce_physical_event_invariant import enforce_payload
from normalize_special_event_entities import reconnect_fivever_more_star_schedule_sources, venue_key
from audit_schedule_release import (
    JST,
    clock_minutes,
    event_days,
    goods_key,
    is_ticket_listing,
    lot_key,
    parse_day,
    parse_dt,
    playguide_provider,
    urls,
)

DATA_PATH = Path("data/live-events.json")
PART_FIELDS = ("part", "content", "start", "end", "receptionStart", "receptionEnd")
SPECIAL_CATEGORIES = {"large-benefit", "release-event"}
JOINT_GROUPS = {"KAWAII LAB.合同", "KAWAII LAB."}
RETAIL_SALE_URL_RE = re.compile(
    r"https://(?:api\.)?sukisuki-shop\.com/goods/\d+"
    r"|https://(?:www\.)?hmv\.co\.jp/[^?#]+"
    r"|https://tower\.jp/article/feature_item/[^?#]+"
    r"|https://kawaiilab\.goods-order\.com(?:/[^?#]*)?",
    re.I,
)
# Observation timestamps are refreshed when a source is checked. They prove that
# the collector ran, but they are not a change to the public event information.
# Excluding them keeps `updatedAt` truthful: it moves only when event data changes.
VOLATILE_EVENT_FIELDS = {
    "sourceObservedAt",
    "sourceStaleSince",
    "lastObservedAt",
    "lastSeenAt",
    "observedAt",
    "checkedAt",
}


def text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def known_invalid_lawson_admission_band(event: dict) -> bool:
    """Reject Lawson museum admission ranges previously parsed as performances."""
    if playguide_provider(event) != "lawson":
        return False
    venue = text(event.get("venue"))
    return venue.startswith(("~", "・")) and "入場分" in venue


def richness(event: dict) -> tuple[int, int, int, int]:
    source = str(event.get("sourceType") or event.get("primarySource") or "").lower()
    source_score = {
        "official-special": 90,
        "official-schedule": 80,
        "official-social": 75,
        "official": 70,
        "pia": 60,
        "eplus": 60,
        "lawson": 60,
        "derived": 20,
    }.get(source, 40)
    filled = sum(1 for value in event.values() if value not in (None, "", [], {}))
    parts = len(event.get("parts") or []) if isinstance(event.get("parts"), list) else 0
    source_urls = len(urls(event))
    return source_score, filled, parts, source_urls


def dedupe_ids(events: list[dict]) -> tuple[list[dict], int]:
    result: list[dict] = []
    positions: dict[str, int] = {}
    removed = 0
    for event in events:
        event_id = text(event.get("id"))
        if not event_id:
            result.append(event)
            continue
        if event_id not in positions:
            positions[event_id] = len(result)
            result.append(event)
            continue
        removed += 1
        index = positions[event_id]
        if richness(event) > richness(result[index]):
            result[index] = event
    return result, removed


def quarantine_guard_rejected_rows(events: list[dict]) -> tuple[list[dict], int]:
    """Make a guard rejection survive later collector merges and corrections."""
    result: list[dict] = []
    changed = 0
    for original in events:
        event = dict(original)
        if event.get("ticketGuardRejected") is True:
            before = dict(event)
            event["ticketType"] = "現在受付なし"
            event["applicationStatus"] = "none"
            event["applyStart"] = None
            event["applyEnd"] = None
            event["resultDate"] = None
            event["paymentEnd"] = None
            event["applicationDisplayMode"] = "schedule-only"
            for field in (
                "applicationWindowVerified", "deadlineVerified",
                "applicationWindowSource", "deadlineSource",
                "ticketClassificationVerified", "ticketClassificationSource",
                "ticketClassificationEvidence",
            ):
                event.pop(field, None)
            changed += int(event != before)
        result.append(event)
    return result, changed



def official_fc_offer_key(event: dict) -> tuple | None:
    """Strict identity for duplicate official FC offers, never distinct FC rounds.

    Two collectors may use "FC先行" and "KAWAII LAB. FC先行" for
    the same official article. Match official article, group, performance
    dates/time and the entire reception window; other ticket tiers, second
    rounds and providers are intentionally untouched.
    """
    ticket_type = text(event.get("ticketType"))
    if not re.fullmatch(r"(?:KAWAII\s+LAB\.\s*)?FC先行", ticket_type, re.I):
        return None
    if str(event.get("primarySource") or "").lower() != "official":
        return None
    article = str(event.get("url") or "").split("?", 1)[0].rstrip("/")
    if not re.fullmatch(r"https://[^/]+\.asobisystem\.com/news/detail/\d+", article, re.I):
        return None
    start, end = text(event.get("applyStart")), text(event.get("applyEnd"))
    dates = tuple(event_days(event))
    if not start or not end or not dates:
        return None
    return (
        text(event.get("group")), article.casefold(), dates,
        text(event.get("startTime")), start, end,
    )


def dedupe_official_fc_offers(events: list[dict]) -> tuple[list[dict], list[str]]:
    """Collapse only provably identical official FC reception rows."""
    result: list[dict] = []
    found: dict[tuple, int] = {}
    removed: list[str] = []
    for event in events:
        key = official_fc_offer_key(event)
        if key is None or key not in found:
            if key is not None:
                found[key] = len(result)
            result.append(event)
            continue
        index = found[key]
        old = result[index]
        rank = lambda row: (
            text(row.get("ticketType")) == "FC先行",
            richness(row),
        )
        winner, loser = (event, old) if rank(event) > rank(old) else (old, event)
        # Preserve official source links when the losing collector had extras.
        merged = dict(winner)
        all_urls = []
        for source in (winner, loser):
            for url in [source.get("url"), *(source.get("urls") or [])]:
                if url and url not in all_urls:
                    all_urls.append(url)
        if all_urls:
            merged["urls"] = all_urls
        result[index] = merged
        removed.append(text(loser.get("id")))
    return result, removed


def valid_part(row: object) -> bool:
    if not isinstance(row, dict) or any(not text(row.get(field)) for field in PART_FIELDS):
        return False
    start, end, reception_start, reception_end = (
        clock_minutes(row.get(field)) for field in ("start", "end", "receptionStart", "receptionEnd")
    )
    if any(value is None for value in (start, end, reception_start, reception_end)):
        return False
    return bool(start < end and reception_start <= reception_end <= end)


def normalize_special(event: dict) -> tuple[dict, bool]:
    event = dict(event)
    category = str(event.get("eventCategory") or "")
    if category not in {"large-benefit", "release-event"}:
        return event, False

    changed = False
    if category == "large-benefit" and "オンライン" in text(event.get("venue")):
        title = text(event.get("displayTitle") or event.get("eventTitle") or event.get("title"))
        match = re.search(r"[@＠]\s*([^【（(]+)", title)
        physical_venue = text(match.group(1)) if match else ""
        if physical_venue and "オンライン" not in physical_venue:
            event["venue"] = physical_venue
            schedule = event.get("schedule") if isinstance(event.get("schedule"), list) else []
            for occurrence in schedule:
                if isinstance(occurrence, dict) and "オンライン" in text(occurrence.get("venue")):
                    occurrence["venue"] = physical_venue
            if schedule:
                event["venues"] = list(dict.fromkeys(
                    text(occurrence.get("venue"))
                    for occurrence in schedule
                    if isinstance(occurrence, dict) and text(occurrence.get("venue"))
                ))
            changed = True

    official_urls = [value for value in urls(event) if "asobisystem.com" in value]
    no_window = not (event.get("applyStart") or event.get("applyEnd"))
    no_reception = event.get("applicationStatus") == "none" or str(event.get("ticketType") or "") == "現在受付なし"

    if official_urls and no_window and no_reception:
        event["specialDetailsStatus"] = "awaiting-details"
        event["applicationDisplayMode"] = "schedule-only"
        event["applicationStatus"] = "none"
        if str(event.get("sourceType") or "") not in {"official-schedule", "official-special", "official-social"}:
            event["sourceType"] = "official-special"
        event["primarySource"] = "official"
        changed = True

    if category == "large-benefit":
        raw_parts = event.get("parts") if isinstance(event.get("parts"), list) else []
        good_parts = [dict(row) for row in raw_parts if valid_part(row)]
        if len(good_parts) != len(raw_parts) or not good_parts:
            event["parts"] = good_parts
            event["specialDetailsStatus"] = "awaiting-details"
            event["partsStatus"] = "partial" if good_parts else "awaiting-details"
            changed = True

    return event, changed


def drop_redundant_official_schedule_shadows(events: list[dict]) -> tuple[list[dict], list[str]]:
    """Drop raw schedule rows already represented by a canonical special entity.

    Official schedule and news collectors can describe one joint benefit event
    with different group labels.  A raw row is removable only when the
    canonical entity names that group as a participant, shares a date and
    source URL, and (for a reception row) contains the same exact offer window.
    """
    entities = [
        event for event in events
        if event.get("entityType") == "special-event"
        and official_x_dedupe.category(event) in SPECIAL_CATEGORIES
    ]
    kept: list[dict] = []
    removed: list[str] = []
    for event in events:
        official_schedule_shadow = str(event.get("sourceType") or "") == "official-schedule"
        if event.get("entityType") == "special-event" or (
            official_x_dedupe.category(event) not in SPECIAL_CATEGORIES
            and not official_schedule_shadow
        ):
            kept.append(event)
            continue
        group = text(event.get("group"))
        event_urls = set(urls(event))
        event_dates = set(event_days(event))
        matched = False
        for entity in entities:
            participants = {text(value) for value in entity.get("participants") or [] if value}
            participants.add(text(entity.get("group")))
            if group not in participants or not event_dates.intersection(event_days(entity)):
                continue
            entity_urls = set(urls(entity))
            for offer in entity.get("offers") or []:
                if isinstance(offer, dict):
                    entity_urls.update(urls(offer))
            shared_source = bool(event_urls.intersection(entity_urls))
            # A schedule index and a detailed NEWS article commonly have
            # different URLs.  Treat an official-schedule row as the same
            # special event only when group, date, normalized physical venue
            # and category-specific wording all agree.  This retires the thin
            # schedule card after the rich release/benefit article arrives,
            # without collapsing separate sales rounds or unrelated shows.
            same_official_occurrence = False
            if str(event.get("sourceType") or "") == "official-schedule":
                event_venues = {
                    venue_key(row.get("venue") or event.get("venue"))
                    for row in (event.get("schedule") or [{}])
                    if isinstance(row, dict)
                }
                entity_venues = {
                    venue_key(row.get("venue") or entity.get("venue"))
                    for row in (entity.get("schedule") or [{}])
                    if isinstance(row, dict)
                }
                title = text(event.get("eventTitle") or event.get("title"))
                category = official_x_dedupe.category(entity)
                category_hint = (
                    bool(re.search(r"リリース|ミニライブ|お渡し会", title))
                    if category == "release-event"
                    else bool(re.search(r"大特典|特典会", title))
                )
                same_official_occurrence = bool(
                    category_hint
                    and event_venues.intersection(entity_venues)
                )
            if not shared_source and not same_official_occurrence:
                continue
            start, end = text(event.get("applyStart")), text(event.get("applyEnd"))
            if start or end:
                same_offer = any(
                    isinstance(offer, dict)
                    and text(offer.get("applyStart")) == start
                    and text(offer.get("applyEnd")) == end
                    and event_urls.intersection(urls(offer))
                    for offer in entity.get("offers") or []
                )
                if not same_offer:
                    continue
            matched = True
            break
        if matched:
            removed.append(text(event.get("id")))
        else:
            kept.append(event)
    return kept, removed


def drop_redundant_special_offers(events: list[dict]) -> tuple[list[dict], list[str]]:
    """Remove generic official-window offers already backed by a sales offer."""
    removed: list[str] = []
    output: list[dict] = []
    for original in events:
        event = dict(original)
        raw_offers = event.get("offers") if isinstance(event.get("offers"), list) else []
        offers = [dict(offer) for offer in raw_offers if isinstance(offer, dict)]
        if event.get("entityType") != "special-event" or len(offers) < 2:
            output.append(event)
            continue
        kept: list[dict] = []
        for offer in offers:
            provider = text(offer.get("provider") or offer.get("ticketProvider")).casefold()
            generic = provider == "official" and text(offer.get("ticketType")) in {"チケット受付", "受付"}
            if not generic:
                kept.append(offer)
                continue
            start, end = text(offer.get("applyStart")), text(offer.get("applyEnd"))
            offer_urls = set(urls(offer))
            replacement = any(
                other is not offer
                and text(other.get("provider") or other.get("ticketProvider")).casefold() != "official"
                and text(other.get("applyStart")) == start
                and text(other.get("applyEnd")) == end
                and bool(offer_urls.intersection(urls(other)))
                for other in offers
            )
            if replacement:
                removed.append(text(offer.get("sourceRowId")))
            else:
                kept.append(offer)
        event["offers"] = kept
        output.append(event)
    return output, removed


def physical_places(event: dict) -> set[tuple[str, str]]:
    """Return date/venue identities without the display group.

    A joint placeholder and its later group-specific rows necessarily have
    different group names.  Date and venue are therefore the stable identity
    used only for deciding whether a stale joint placeholder has been fully
    superseded.
    """
    rows = event.get("schedule") if isinstance(event.get("schedule"), list) else []
    places = {
        (
            str(row.get("date") or "")[:10],
            re.sub(r"[\s　]+", "", str(row.get("venue") or event.get("venue") or "")).casefold(),
        )
        for row in rows
        if isinstance(row, dict) and row.get("date")
    }
    if places:
        return {(day, venue) for day, venue in places if day and venue}
    venue = re.sub(r"[\s　]+", "", str(event.get("venue") or "")).casefold()
    return {(day, venue) for day in event_days(event) if day and venue}


def stale_joint_replaced_by_participant_rows(joint: dict, events: list[dict]) -> bool:
    """Whether a stale joint placeholder is covered by every named group.

    Large benefit events can first arrive as one schedule-only joint row.  Once
    each participating group's own sale details arrive at different times, the
    sanitizer correctly keeps those group-specific rows separate.  Retaining
    the earlier joint row as fail-soft history would then render a third black
    copy of the same event, so that stale placeholder must be retired.
    """
    if not joint.get("sourceStale") or str(joint.get("group") or "") not in JOINT_GROUPS:
        return False
    category = str(joint.get("eventCategory") or "")
    participants = {
        str(value) for value in joint.get("participants") or []
        if str(value) and str(value) not in JOINT_GROUPS
    }
    places = physical_places(joint)
    if category not in SPECIAL_CATEGORIES or len(participants) < 2 or not places:
        return False

    covered = set()
    for event in events:
        group = str(event.get("group") or "")
        if group not in participants or event.get("sourceStale"):
            continue
        if str(event.get("eventCategory") or "") != category:
            continue
        if places.intersection(physical_places(event)):
            covered.add(group)
    return covered == participants


def drop_superseded_stale_joint_specials(events: list[dict]) -> tuple[list[dict], list[str]]:
    dropped = [
        str(event.get("id") or "")
        for event in events
        if stale_joint_replaced_by_participant_rows(event, events)
    ]
    return [
        event for event in events
        if not stale_joint_replaced_by_participant_rows(event, events)
    ], dropped


def legacy_release_series_replaced_by_current_occurrences(old: dict, current: list[dict]) -> bool:
    """Drop an old multi-date release entity once every occurrence is rediscovered separately.

    Earlier public data intentionally bundled one release series across multiple
    dates. After switching to one physical event per date, retaining that legacy
    parent reconnects the new rows during normalization and recreates the bundle.
    Only retire the old parent when every date+venue occurrence is present in
    current same-group release-event rows.
    """
    if str(old.get("eventCategory") or "") != "release-event":
        return False
    places = physical_places(old)
    days = {day for day, _venue in places}
    if len(days) < 2 or not places:
        return False

    group = str(old.get("group") or "")
    covered: set[tuple[str, str]] = set()
    for event in current:
        if not isinstance(event, dict):
            continue
        if str(event.get("group") or "") != group:
            continue
        if str(event.get("eventCategory") or "") != "release-event":
            continue
        covered.update(places.intersection(physical_places(event)))
    return covered == places


def strong_keys(event: dict) -> set[str]:
    keys: set[str] = set()
    event_id = text(event.get("id"))
    if event_id:
        keys.add(f"id:{event_id}")
    for key in (lot_key(event), goods_key(event)):
        if key:
            keys.add(key)

    provider = playguide_provider(event)
    days = ",".join(event_days(event))
    if provider in {"eplus", "lawson"}:
        for value in urls(event):
            keys.add(f"{provider}:{value}:days:{days}")
    elif provider == "pia":
        pass
    else:
        for value in urls(event):
            if "asobisystem.com/live_information/detail/" in value:
                keys.add(f"official:{value}")
    return keys


def future_days(event: dict, today) -> list:
    return [
        value for value in (parse_day(day) for day in event_days(event))
        if value is not None and value >= today
    ]


def should_retain_previous(event: dict, today) -> bool:
    provider = playguide_provider(event)
    if provider and is_ticket_listing(event):
        end = parse_dt(event.get("applyEnd"))
        if end is not None:
            return end.date() >= today
        return str(event.get("applicationStatus") or "") == "open"

    if future_days(event, today):
        return True
    end = parse_dt(event.get("applyEnd"))
    return bool(end and end.date() >= today)


def stale_special_replaced_by_current(old: dict, current: list[dict]) -> bool:
    """Do not resurrect a stale special-event card rediscovered as an offer.

    A retailer page can previously have been misclassified as its own physical
    event, while a later official article correctly contributes that same page
    as an offer to the real event.  The exact shared retailer URL is a stronger
    identity signal than venue wording (for example ``インテックス大阪`` vs
    ``インテックス大阪 3号館``), so the old card must not be retained.
    """
    category = str(old.get("eventCategory") or "")
    if category not in SPECIAL_CATEGORIES:
        return False
    old_sale_urls = {value for value in urls(old) if RETAIL_SALE_URL_RE.search(value)}
    if not old_sale_urls:
        return False
    old_days = set(event_days(old))
    old_group = str(old.get("group") or "")
    for event in current:
        if not isinstance(event, dict):
            continue
        if str(event.get("group") or "") != old_group:
            continue
        if str(event.get("eventCategory") or "") != category:
            continue
        if old_days.isdisjoint(event_days(event)):
            continue
        current_sale_urls = {value for value in urls(event) if RETAIL_SALE_URL_RE.search(value)}
        if old_sale_urls.intersection(current_sale_urls):
            return True
    return False


def semantic_key(event: dict) -> tuple:
    """Fallback identity that never collapses different ticket providers/receptions."""
    group = str(event.get("group") or "")
    title = text(event.get("eventTitle") or event.get("title")).casefold()
    days = tuple(event_days(event))
    provider = playguide_provider(event)
    if provider and is_ticket_listing(event):
        return (
            "ticket",
            provider,
            group,
            title,
            text(event.get("ticketType")).casefold(),
            text(event.get("applyStart")),
            text(event.get("applyEnd")),
            days,
        )
    return (
        "performance",
        group,
        title,
        text(event.get("venue")).casefold(),
        days,
    )


def stable_public_value(value):
    """Remove per-check observation clocks before comparing public event data."""
    if isinstance(value, dict):
        return {
            key: stable_public_value(item)
            for key, item in value.items()
            if key not in VOLATILE_EVENT_FIELDS
        }
    if isinstance(value, list):
        return [stable_public_value(item) for item in value]
    return value


def stable_event_payload(rows: object) -> list[dict]:
    cleaned = [
        stable_public_value(row)
        for row in (rows if isinstance(rows, list) else [])
        if isinstance(row, dict)
    ]
    # Collector/merge ordering alone must never make the public update clock move.
    return sorted(
        cleaned,
        key=lambda row: (
            str(row.get("id") or ""),
            json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        ),
    )


def event_payload_changed(previous: dict, current: dict) -> bool:
    return stable_event_payload(previous.get("events")) != stable_event_payload(current.get("events"))


# These five goods were surfaced by the former adjacent-ID probe, then
# returned the store's product-not-found page on both public hosts on Dec 5.
# Never restore those old snapshots. A new row verified by the live collector
# (limited to published listings and announced URLs) can still be released.
WITHDRAWN_SUKISUKI_GOODS = frozenset(
    f"650000000{suffix}" for suffix in ("5940", "5942", "5944", "5947", "5949")
)


def withdrawn_sukisuki_snapshot(event: dict) -> bool:
    if event.get("sourceType") != "sukisuki" or event.get("eventCategory") != "online-benefit":
        return False
    match = re.fullmatch(r"https://(?:api\.)?sukisuki-shop\.com/goods/(\d+)(?:[?#].*)?",
                         str(event.get("url") or ""))
    if match and match.group(1) == "6500000005940":
        # The published reissue is independently confirmed by both official
        # date pages. Keep it during transient source errors, not the old row.
        official = "https://fruitszipper.asobisystem.com/live_information/detail/"
        if (event.get("group") == "FRUITS ZIPPER"
                and event.get("applyStart") == "2026-12-05T21:00"
                and event.get("applyEnd") == "2026-12-06T23:59"
                and {official + "48370", official + "48371"} <= set(event.get("urls") or [])
                and {(part.get("date"), part.get("startTime")) for part in event.get("schedule") or []
                     if isinstance(part, dict)} == {("2026-12-17", "15:00"), ("2026-12-18", "15:00")}):
            return False
    return bool(match and match.group(1) in WITHDRAWN_SUKISUKI_GOODS)


def is_false_more_star_first_tour_window(event: dict) -> bool:
    """Exclude only the fabricated closing-to-performance range on these mirrors."""
    return (
        event.get("group") == "MORE STAR"
        and event.get("sourceType") == "auto"
        and event.get("sourceChannel") == "official-continuous"
        and event.get("eventDate") == "2027-06-22"
        and event.get("ticketType") == "FC先行"
        and event.get("applyStart") == "2027-12-22T23:59"
        and event.get("applyEnd") == "2028-06-22"
        and event.get("url") in {
            f"https://morestar.asobisystem.com/live_information/detail/{n}"
            for n in (48831, 48832, 48833)
        }
    )


def prepare(previous: dict, candidate: dict, now: datetime) -> tuple[dict, dict]:
    # Preserve the actual prior public representation for the final change check.
    # Special events are expanded below for collector compatibility, then folded
    # back into canonical public entities. Comparing the expanded form to the
    # folded form would otherwise create a false update on every refresh.
    previous_public = json.loads(json.dumps(previous, ensure_ascii=False))

    # Public releases use canonical special-event entities (one real event with
    # offers[] children). Existing collectors and integrity checks still operate
    # on sale rows, so expand both sides at this compatibility boundary. This
    # keeps the old collectors stable without letting their source rows leak back
    # into the public data model.
    previous, previous_expand = expand_payload(previous)
    candidate, candidate_expand = expand_payload(candidate)
    excluded_source_urls = {
        text(value) for value in candidate.get("outOfScopeScheduleUrls", []) if text(value)
    } | {IF_MATES_ONLY_SCHEDULE_URL}
    all_source_events = [dict(event) for event in candidate.get("events", []) if isinstance(event, dict)]
    invalid_candidate = [
        str(event.get("id") or "")
        for event in all_source_events
        if known_invalid_lawson_admission_band(event)
    ]
    false_more_star_windows = [event for event in all_source_events if is_false_more_star_first_tour_window(event)]
    source_events = [
        event for event in all_source_events
        if not known_invalid_lawson_admission_band(event)
        and not is_false_more_star_first_tour_window(event)
        and not (event.get("sourceStale") and withdrawn_sukisuki_snapshot(event))
    ]
    source_public_events = [
        dict(event) for event in candidate.get("publicEvents", [])
        if isinstance(event, dict)
    ]
    invalid_public = [
        str(event.get("id") or "")
        for event in source_public_events
        if known_invalid_lawson_admission_band(event)
    ]
    excluded_candidate = [
        str(event.get("id") or "")
        for event in source_events
        if excluded_source_urls.intersection(urls(event))
    ]
    events = [
        event for event in source_events
        if not excluded_source_urls.intersection(urls(event))
    ]

    normalized = 0
    normalized_events = []
    for event in events:
        event, changed = normalize_special(event)
        normalized += int(changed)
        normalized_events.append(event)

    events, superseded_joint_rows = drop_superseded_stale_joint_specials(normalized_events)
    events, duplicate_ids_removed = dedupe_ids(events)
    candidate_strong = set().union(*(strong_keys(event) for event in events)) if events else set()
    candidate_semantic = {semantic_key(event) for event in events}

    retained = []
    excluded_previous = []
    invalid_previous = []
    withdrawn_sukisuki_previous = []
    superseded_legacy_release_series = []
    today = now.astimezone(JST).date()
    for old in previous.get("events", []):
        if not isinstance(old, dict) or not should_retain_previous(old, today):
            continue
        if known_invalid_lawson_admission_band(old):
            invalid_previous.append(str(old.get("id") or ""))
            continue
        if is_false_more_star_first_tour_window(old):
            false_more_star_windows.append(old)
            continue
        if withdrawn_sukisuki_snapshot(old):
            withdrawn_sukisuki_previous.append(str(old.get("id") or ""))
            continue
        if excluded_source_urls.intersection(urls(old)):
            excluded_previous.append(str(old.get("id") or ""))
            continue
        if stale_joint_replaced_by_participant_rows(old, events):
            continue
        if stale_special_replaced_by_current(old, events):
            continue
        if legacy_release_series_replaced_by_current_occurrences(old, events):
            superseded_legacy_release_series.append(str(old.get("id") or ""))
            continue
        keys = strong_keys(old)
        if keys and candidate_strong.intersection(keys):
            continue
        if semantic_key(old) in candidate_semantic:
            continue
        kept = dict(old)
        kept["sourceStale"] = True
        kept.setdefault("sourceStaleSince", now.astimezone(JST).isoformat(timespec="seconds"))
        kept["releaseRetentionReason"] = "missing-from-current-refresh"
        events.append(kept)
        candidate_strong.update(strong_keys(kept))
        candidate_semantic.add(semantic_key(kept))
        retained.append({
            "id": kept.get("id"),
            "group": kept.get("group"),
            "title": kept.get("title"),
            "ticketType": kept.get("ticketType"),
            "provider": playguide_provider(kept),
            "applyEnd": kept.get("applyEnd"),
        })

    events, duplicate_ids_removed_after_retention = dedupe_ids(events)
    events, official_x_report = official_x_dedupe.collapse(events)
    events, known_correction_report = apply_known_corrections(events)
    _attach_candy_december_lineup_notice(events)
    events, verified_free_live_report = verified_free_live.collapse(events)
    events, redundant_schedule_shadows = drop_redundant_official_schedule_shadows(events)
    events, guard_rejected_rows_quarantined = quarantine_guard_rejected_rows(events)
    events, duplicate_fc_ids = dedupe_official_fc_offers(events)
    before_resale_dedupe = len(events)
    events = sanitizer.merge_duplicate_resale_windows(events)
    duplicate_resale_windows_removed = before_resale_dedupe - len(events)
    out = dict(candidate)
    out["events"] = events
    out["outOfScopeScheduleUrls"] = sorted(excluded_source_urls)
    if isinstance(candidate.get("publicEvents"), list):
        out["publicEvents"] = [
            event for event in source_public_events
            if not known_invalid_lawson_admission_band(event)
            and not is_false_more_star_first_tour_window(event)
            and not excluded_source_urls.intersection(urls(event))
            and not (event.get("sourceStale") and withdrawn_sukisuki_snapshot(event))
        ]
    out["releasePreparation"] = {
        "preparedAt": now.astimezone(JST).isoformat(timespec="seconds"),
        "normalizedSpecialEvents": normalized,
        "duplicateIdsRemoved": duplicate_ids_removed + duplicate_ids_removed_after_retention,
        "duplicateOfficialFcOffersRemoved": len(duplicate_fc_ids),
        "duplicateOfficialFcOfferIdsRemoved": duplicate_fc_ids,
        "duplicateOfficialResaleWindowsRemoved": duplicate_resale_windows_removed,
        "retainedPreviousRows": len(retained),
        "retained": retained,
        "withdrawnSukisukiPreviousRowIdsExcluded": withdrawn_sukisuki_previous,
        "falseMoreStarFirstTourWindowIdsExcluded": sorted({str(event.get("id") or "") for event in false_more_star_windows}),
        "outOfScopeCandidateRowsExcluded": len(excluded_candidate),
        "outOfScopeCandidateRowIds": excluded_candidate,
        "outOfScopePreviousRowsExcluded": len(excluded_previous),
        "outOfScopePreviousRowIds": excluded_previous,
        "invalidLawsonAdmissionBandCandidateRowsRemoved": len(invalid_candidate),
        "invalidLawsonAdmissionBandCandidateRowIds": invalid_candidate,
        "invalidLawsonAdmissionBandPreviousRowsRemoved": len(invalid_previous),
        "invalidLawsonAdmissionBandPreviousRowIds": invalid_previous,
        "invalidLawsonAdmissionBandPublicRowsRemoved": len(invalid_public),
        "invalidLawsonAdmissionBandPublicRowIds": invalid_public,
        "expandedPreviousSpecialEntities": previous_expand.get("expandedSpecialEntities", 0),
        "expandedCandidateSpecialEntities": candidate_expand.get("expandedSpecialEntities", 0),
        "supersededStaleJointRowsRemoved": len(superseded_joint_rows),
        "supersededStaleJointRowIds": superseded_joint_rows,
        "supersededLegacyReleaseSeriesRemoved": len(superseded_legacy_release_series),
        "supersededLegacyReleaseSeriesIds": superseded_legacy_release_series,
        **official_x_report,
        **verified_free_live_report,
        "knownScheduleCorrections": known_correction_report,
        "redundantOfficialScheduleShadowsRemoved": len(redundant_schedule_shadows),
        "redundantOfficialScheduleShadowIds": redundant_schedule_shadows,
        "guardRejectedRowsQuarantined": guard_rejected_rows_quarantined,
    }

    # Hard public invariant: source wording, URL and sales channel can never
    # create two special-event entities for one physically impossible duplicate.
    # Same group + same date + same start time + same venue is one real event.
    out, physical_report = enforce_payload(out)
    out["releasePreparation"]["physicalEventInvariant"] = physical_report
    out["events"], redundant_special_offer_ids = drop_redundant_special_offers(out.get("events", []))
    out["releasePreparation"]["redundantSpecialOffersRemoved"] = len(redundant_special_offer_ids)
    out["releasePreparation"]["redundantSpecialOfferIds"] = redundant_special_offer_ids
    # Canonicalization picks a retailer URL for the sale-bearing entity.
    # Restore the independently verified viewer URL on the event only.
    known_correction_report["shiraishiOnlineBenefitViewingAttached"] = (
        _attach_shiraishi_online_benefit_viewing(out["events"], now)
    )
    known_correction_report["dec15OnlineBenefitViewingAttached"] = (
        _attach_dec15_online_benefit_viewing(out["events"], now)
    )
    known_correction_report["dec17CutieOnlineBenefitViewingAttached"] = (
        _attach_dec17_cutie_online_benefit_viewing(out["events"], now)
    )

    known_correction_report["dec17FruitsOnlineBenefitViewingAttached"] = (
        _attach_dec17_fruits_online_benefit_viewing(out["events"], now)
    )
    known_correction_report["dec18FruitsOnlineBenefitViewingAttached"] = (
        _attach_dec18_fruits_online_benefit_viewing(out["events"], now)
    )
    # Distributed collection may arrive here as individual retailer offers.
    # Apply exact broadcast facts after the physical entity has been built.
    known_correction_report["dec20OnlineBenefitTimesReconciled"] = (
        _reconcile_dec20_online_benefit_times(out["events"])
    )
    known_correction_report["araiOnlineBenefitViewingAttached"] = _attach_arai_online_benefit_viewing(out["events"], now)
    known_correction_report["candyDecemberLineupNoticeAttached"] = (
        _attach_candy_december_lineup_notice(out["events"])
    )

    # All publishers cross this boundary, including article-only refreshes.
    known_correction_report["sakuraiSecondSoloFactsEnriched"] = _enrich_sakurai_solo_time_and_notice(out["events"])

    reconnect_fivever_more_star_schedule_sources(out["events"])

    checked_at = now.astimezone(JST).isoformat(timespec="seconds")
    out["checkedAt"] = checked_at
    changed = event_payload_changed(previous_public, out)
    previous_updated_at = str(previous_public.get("updatedAt") or "").strip()
    out["updatedAt"] = checked_at if changed or not previous_updated_at else previous_updated_at
    out["releasePreparation"]["eventPayloadChanged"] = changed
    out["releasePreparation"]["publicUpdatedAt"] = out["updatedAt"]
    out["releasePreparation"]["checkedAt"] = checked_at
    return out, out["releasePreparation"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare a fail-soft but integrity-preserving release candidate")
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=DATA_PATH)
    parser.add_argument("--now", help="ISO-8601 timestamp used by tests")
    args = parser.parse_args()

    now = parse_dt(args.now) if args.now else datetime.now(JST)
    if now is None:
        raise SystemExit("invalid --now")
    previous = json.loads(args.previous.read_text(encoding="utf-8"))
    candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
    prepared, report = prepare(previous, candidate, now)
    args.candidate.write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
