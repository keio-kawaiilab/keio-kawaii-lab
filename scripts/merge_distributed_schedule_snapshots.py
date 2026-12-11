#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import guard_birthday_year_consistency as birthday_guard
import harden_ticket_semantics as ticket_semantics
import reconcile_physical_performance_times as performance_times
import sanitize_live_events as sanitizer
import update_sukisuki_events as sukisuki
import update_special_events as special

JST = timezone(timedelta(hours=9))
PLAYGUIDE_PROVIDERS = {"eplus", "lawson"}
SPECIAL_CATEGORIES = {"release-event", "large-benefit", "large-benefit-event"}


def event_text(event: dict) -> str:
    return " ".join(str(event.get(key) or "") for key in ("title", "eventTitle", "displayTitle"))


def is_playguide_event(event: dict) -> bool:
    provider = str(event.get("ticketProvider") or "").lower()
    source = str(event.get("sourceType") or "").lower()
    return provider in PLAYGUIDE_PROVIDERS or source in PLAYGUIDE_PROVIDERS


def is_special_event(event: dict) -> bool:
    source = str(event.get("sourceType") or "").lower()
    category = str(event.get("eventCategory") or "").lower()
    if source == "official-special" or category in SPECIAL_CATEGORIES:
        return True
    return bool(special.SPECIAL_RE.search(event_text(event)))


def is_sukisuki_event(event: dict) -> bool:
    # Some physical release-event pages link to SUKISUKI. Those remain owned by
    # the special-event collector rather than the online-benefit collector.
    return not is_special_event(event) and sukisuki.is_sukisuki_event(event)


def read_payload(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def events(payload: dict) -> list[dict]:
    return [dict(item) for item in payload.get("events", []) if isinstance(item, dict)]


def dedupe_by_id(rows: list[dict]) -> list[dict]:
    result: list[dict] = []
    positions: dict[str, int] = {}
    for row in rows:
        event_id = str(row.get("id") or "")
        if not event_id:
            result.append(row)
            continue
        if event_id in positions:
            result[positions[event_id]] = row
        else:
            positions[event_id] = len(result)
            result.append(row)
    return result


def replace_owned_rows(
    current: list[dict],
    snapshot: list[dict],
    owner: Callable[[dict], bool],
) -> tuple[list[dict], dict]:
    previous_owned = [row for row in current if owner(row)]
    new_owned = [row for row in snapshot if owner(row)]
    merged = [row for row in current if not owner(row)] + new_owned
    return dedupe_by_id(merged), {
        "previous": len(previous_owned),
        "replacement": len(new_owned),
    }


def is_core_special_schedule(event: dict) -> bool:
    """Official calendar and central itinerary rows also come from the core snapshot."""
    return is_special_event(event) and (
        str(event.get("sourceType") or "").lower() == "official-schedule"
        or event.get("sourceChannel") == "official-release-itinerary"
    )


def replace_special_rows(current: list[dict], snapshot: list[dict]) -> tuple[list[dict], dict]:
    """Replace special-collector rows without deleting fresh core placeholders.

    Every distributed collector starts from the previous release.  The core
    official-schedule collector can discover a new special event during this
    run, while the independently running special collector cannot yet have
    that new schedule URL in its starting snapshot.  Treating every event with
    a special category as special-owned therefore dropped the new core row at
    merge time.  Official calendar and central itinerary placeholders belong
    to the core collector; the special collector owns richer non-schedule rows.
    """
    previous_owned = [row for row in current if is_special_event(row)]
    new_owned = [
        row for row in snapshot
        if is_special_event(row) and not is_core_special_schedule(row)
    ]
    core_schedule = [
        row for row in current
        if is_core_special_schedule(row)
    ]
    merged = [row for row in current if not is_special_event(row)] + core_schedule + new_owned
    return dedupe_by_id(merged), {
        "previous": len(previous_owned),
        "replacement": len(new_owned),
        "coreSchedulePlaceholdersPreserved": len(core_schedule),
    }


def preserve_core_special_offers(core_rows: list[dict], merged_rows: list[dict]) -> int:
    """Carry same-run official ticket offers into the special snapshot.

    The core collector can attach a newly verified application window from an
    official schedule/detail page to an existing canonical special entity.
    The parallel special snapshot started earlier and may contain the same
    canonical id without that offer.  Preserve only offers for the exact same
    event id; later entity normalization still owns physical deduplication.
    """
    core_by_id = {
        str(row.get("id") or ""): row
        for row in core_rows
        if row.get("id") and is_special_event(row)
    }
    touched = 0
    for row in merged_rows:
        core = core_by_id.get(str(row.get("id") or ""))
        if not core:
            continue
        offers = [dict(value) for value in row.get("offers") or [] if isinstance(value, dict)]
        seen = {
            (
                str(value.get("sourceRowId") or ""),
                str(value.get("provider") or value.get("ticketProvider") or ""),
                str(value.get("applyStart") or ""),
                str(value.get("applyEnd") or ""),
                str(value.get("url") or ""),
            )
            for value in offers
        }
        changed = False
        for value in core.get("offers") or []:
            if not isinstance(value, dict):
                continue
            key = (
                str(value.get("sourceRowId") or ""),
                str(value.get("provider") or value.get("ticketProvider") or ""),
                str(value.get("applyStart") or ""),
                str(value.get("applyEnd") or ""),
                str(value.get("url") or ""),
            )
            if key in seen:
                continue
            offers.append(dict(value))
            seen.add(key)
            changed = True
        if changed:
            row["offers"] = offers
            touched += 1
    return touched


def preserve_core_official_links(core_rows: list[dict], merged_rows: list[dict]) -> int:
    """Never lose authoritative official-schedule links during source replacement.

    The core collector enriches represented events with officialScheduleUrl and
    official live-information URLs. A richer special/playguide snapshot can
    replace the same event later in the distributed merge. Preserve the core
    official-link metadata for identical stable event ids so the official
    coverage index remains valid without another network crawl.
    """
    core_by_id = {
        str(row.get("id") or ""): row
        for row in core_rows
        if row.get("id")
    }
    touched = 0
    for row in merged_rows:
        event_id = str(row.get("id") or "")
        core_row = core_by_id.get(event_id)
        if not core_row:
            continue

        official_url = str(core_row.get("officialScheduleUrl") or "").strip()
        core_urls = [str(value) for value in core_row.get("urls") or [] if value]
        authoritative_urls = [
            value for value in core_urls
            if "asobisystem.com/live_information/detail/" in value
        ]
        if official_url and official_url not in authoritative_urls:
            authoritative_urls.append(official_url)
        if not authoritative_urls:
            continue

        changed = False
        urls = [str(value) for value in row.get("urls") or [] if value]
        primary_url = str(row.get("url") or "").strip()
        if primary_url and primary_url not in urls:
            urls.insert(0, primary_url)
        for value in authoritative_urls:
            if value not in urls:
                urls.append(value)
                changed = True
        if official_url and row.get("officialScheduleUrl") != official_url:
            row["officialScheduleUrl"] = official_url
            changed = True
        row["urls"] = list(dict.fromkeys(urls))
        if changed:
            touched += 1
    return touched


def preserve_core_physical_special_venues(core_rows: list[dict], merged_rows: list[dict]) -> int:
    """Keep an official physical venue when a parallel retailer snapshot is stale."""
    core_by_id = {
        str(row.get("id") or ""): row
        for row in core_rows
        if row.get("id") and is_special_event(row)
    }
    touched = 0
    for row in merged_rows:
        core = core_by_id.get(str(row.get("id") or ""))
        if not core or not is_special_event(row):
            continue
        core_venue = str(core.get("venue") or "").strip()
        merged_venue = str(row.get("venue") or "").strip()
        if not core_venue or "オンライン" in core_venue or "オンライン" not in merged_venue:
            continue
        row["venue"] = core_venue
        schedule = row.get("schedule") if isinstance(row.get("schedule"), list) else []
        core_days = {
            str(value.get("date") or "")[:10]
            for value in core.get("schedule") or []
            if isinstance(value, dict) and str(value.get("venue") or "").strip() == core_venue
        }
        if not core_days:
            core_days = {str(core.get("eventDate") or "")[:10]}
        for occurrence in schedule:
            if (
                isinstance(occurrence, dict)
                and str(occurrence.get("date") or "")[:10] in core_days
                and "オンライン" in str(occurrence.get("venue") or "")
            ):
                occurrence["venue"] = core_venue
        if schedule:
            row["venues"] = list(dict.fromkeys(
                str(value.get("venue") or "").strip()
                for value in schedule
                if isinstance(value, dict) and str(value.get("venue") or "").strip()
            ))
        touched += 1
    return touched


def merge_payloads(core: dict, playguide: dict, sukisuki_payload: dict, special_payload: dict) -> dict:
    core_rows = events(core)
    merged_events = [dict(row) for row in core_rows]
    report: dict[str, dict] = {}

    merged_events, report["playguide"] = replace_owned_rows(
        merged_events, events(playguide), is_playguide_event
    )
    merged_events, report["sukisuki"] = replace_owned_rows(
        merged_events, events(sukisuki_payload), is_sukisuki_event
    )
    merged_events, report["special"] = replace_special_rows(
        merged_events, events(special_payload)
    )
    core_special_offers_preserved = preserve_core_special_offers(core_rows, merged_events)
    official_links_preserved = preserve_core_official_links(core_rows, merged_events)
    official_physical_venues_preserved = preserve_core_physical_special_venues(core_rows, merged_events)

    # These guards run at the final distributed merge boundary so no collector
    # can reintroduce an impossible cross-year birthday row or misclassify an
    # upgrade entitlement as an ordinary FC presale immediately before publish.
    guarded_payload, birthday_guard_report = birthday_guard.filter_payload({"events": merged_events})
    hardened_payload, ticket_semantics_report = ticket_semantics.harden_payload(guarded_payload)

    # An official detail page exposes OPEN/START as a paired field. The legacy
    # parser can temporarily read the first value as both OPEN and START. Reconcile
    # that suspicious row only when another source for the same group/date/venue
    # provides one unambiguous different START. This happens before publication,
    # so bad collector metadata can never create a second physical performance.
    reconciled_payload, performance_time_report = performance_times.reconcile_payload(hardened_payload)
    merged_events = events(reconciled_payload)
    pre_resale_dedupe_count = len(merged_events)
    merged_events = sanitizer.merge_duplicate_resale_windows(merged_events)
    duplicate_resale_windows_merged = pre_resale_dedupe_count - len(merged_events)

    merged_events.sort(key=lambda event: (
        str(event.get("eventDate") or "9999"),
        str(event.get("applyEnd") or "9999"),
        str(event.get("group") or ""),
        str(event.get("id") or ""),
    ))

    out = dict(core)
    out["events"] = merged_events
    out["updatedAt"] = datetime.now(JST).isoformat(timespec="seconds")
    out["source"] = (
        "KAWAII LAB.各グループ公式公開情報 + チケットぴあ・ローチケ・イープラス公開情報 + "
        "SUKISUKI公開オンライン特典会情報 + 公式大特典会・リリースイベント情報"
    )

    for key in ("playguideFailures", "playguideDiagnostics"):
        if key in playguide:
            out[key] = playguide[key]

    out["distributedMergeDiagnostics"] = {
        "mergedAt": out["updatedAt"],
        "sources": report,
        "coreSpecialOffersPreserved": core_special_offers_preserved,
        "officialLinksPreserved": official_links_preserved,
        "officialPhysicalVenuesPreserved": official_physical_venues_preserved,
        "birthdayYearGuard": birthday_guard_report,
        "ticketSemanticHardening": ticket_semantics_report,
        "physicalPerformanceTimeReconciliation": performance_time_report,
        "duplicateOfficialResaleWindowsMerged": duplicate_resale_windows_merged,
        "eventCount": len(merged_events),
    }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge independently collected calendar snapshots")
    parser.add_argument("--core", required=True)
    parser.add_argument("--playguide", required=True)
    parser.add_argument("--sukisuki", required=True)
    parser.add_argument("--special", required=True)
    parser.add_argument("--output", default="data/live-events.json")
    parser.add_argument("--report")
    args = parser.parse_args()

    result = merge_payloads(
        read_payload(args.core),
        read_payload(args.playguide),
        read_payload(args.sukisuki),
        read_payload(args.special),
    )
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.report:
        Path(args.report).write_text(
            json.dumps(result["distributedMergeDiagnostics"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(result["distributedMergeDiagnostics"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
