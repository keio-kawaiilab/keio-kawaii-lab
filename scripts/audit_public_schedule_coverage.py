#!/usr/bin/env python3
"""Fail closed when a current hosted official schedule row disappears from the public UI."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from build_schedule_snapshot import JST, online_benefit_ended
from schedule_scope import HOSTED, infer_event_scope


GROUPS = {
    "FRUITS ZIPPER",
    "CANDY TUNE",
    "SWEET STEADY",
    "CUTIE STREET",
    "MORE STAR",
}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _event_days(event: dict[str, Any]) -> list[str]:
    values: list[str] = []
    for row in event.get("schedule") or []:
        if isinstance(row, dict) and row.get("date"):
            values.append(str(row["date"])[:10])
    if not values:
        values.extend(str(value)[:10] for value in event.get("eventDates") or [] if value)
    if not values and event.get("eventDate"):
        values.append(str(event["eventDate"])[:10])
    return list(dict.fromkeys(values))


def _participants(event: dict[str, Any]) -> list[str]:
    values = [str(value) for value in event.get("participants") or [] if value in GROUPS]
    group = str(event.get("group") or "")
    if group in GROUPS and group not in values:
        values.append(group)
    return values


def _venue_key(value: Any) -> str:
    text = _text(value).casefold()
    return re.sub(r"[\s　!！・･|｜\-–—_\[\]()（）『』「」,，.。:：/／]", "", text)


def _title_key(event: dict[str, Any]) -> str:
    text = _text(event.get("eventTitle") or event.get("displayTitle") or event.get("title")).casefold()
    return re.sub(r"[\s　!！・･|｜\-–—_\[\]()（）『』「」,，.。:：/／]", "", text)


def _start_time(event: dict[str, Any]) -> str:
    value = _text(event.get("startTime"))
    if value:
        return value
    for row in event.get("schedule") or []:
        if isinstance(row, dict) and row.get("startTime"):
            return _text(row.get("startTime"))
    return ""


def _sources(event: dict[str, Any]) -> set[str]:
    values = {
        _text(event.get("url")),
        _text(event.get("officialScheduleUrl")),
        *(_text(value) for value in event.get("urls") or []),
    }
    values.discard("")
    return values


def _source_ids(event: dict[str, Any]) -> set[str]:
    values = {
        _text(event.get("id")),
        *(_text(value) for value in event.get("sourceRowIds") or []),
        *(_text(value) for value in event.get("mergedPublicEventIds") or []),
    }
    values.discard("")
    return values


def _public_match(event: dict[str, Any], entry: dict[str, Any]) -> bool:
    if infer_event_scope(event) != HOSTED:
        return False
    day = _text(entry.get("date"))
    group = _text(entry.get("group"))
    represented = _text(entry.get("representedBy"))
    official_url = _text(entry.get("url"))
    if day not in _event_days(event):
        return False
    if group not in _participants(event):
        return False
    # Prefer exact provenance linkage. Official URL fallback covers canonical
    # entities whose stable id changed while retaining the official source.
    if represented and represented in _source_ids(event):
        return True
    return bool(official_url and official_url in _sources(event))


def _snapshot(page: str) -> dict[str, Any]:
    match = re.search(
        r'<script id="snapshot-data" type="application/json">([\s\S]*?)</script>',
        page,
    )
    if not match:
        raise ValueError("schedule.html has no snapshot-data block")
    payload = json.loads(match.group(1))
    if not isinstance(payload, dict):
        raise ValueError("snapshot-data is not an object")
    return payload


def _static_card_counts(page: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for match in re.finditer(r'<article\b[^>]*\bdata-event-id="([^"]+)"[^>]*>', page):
        event_id = match.group(1)
        counts[event_id] = counts.get(event_id, 0) + 1
    return counts


def _display_ended(event: dict[str, Any], entry: dict[str, Any], now: datetime) -> bool:
    """Exempt only the matched occurrence from the UI check, never from the model."""
    day = _text(entry.get("date"))
    times = [_text(row.get("startTime") or event.get("startTime"))
             for row in event.get("schedule") or []
             if isinstance(row, dict) and _text(row.get("date"))[:10] == day]
    return all(online_benefit_ended(event, day, start, now)
               for start in (times or [_text(event.get("startTime"))]))


def audit(data: dict[str, Any], index: dict[str, Any], page: str, *, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(JST)
    errors: list[str] = []
    public_events = [
        event for event in data.get("publicEvents") or []
        if isinstance(event, dict)
    ]
    if not public_events:
        return ["publicEvents is empty after public model generation"]

    try:
        snapshot = _snapshot(page)
    except (ValueError, json.JSONDecodeError) as exc:
        return [str(exc)]

    snapshot_events = [
        event for event in snapshot.get("events") or []
        if isinstance(event, dict)
    ]
    snapshot_ids = {
        _text(event.get("id")) for event in snapshot_events if _text(event.get("id"))
    }
    card_counts = _static_card_counts(page)

    hosted_entries = [
        entry for entry in index.get("entries") or []
        if isinstance(entry, dict) and _text(entry.get("eventScope")) == HOSTED
    ]
    if not hosted_entries:
        errors.append("official schedule index has no hosted entries")
        return errors

    for entry in hosted_entries:
        label = f"{entry.get('group')} / {entry.get('date')} / {entry.get('title')}"
        model_matches = [event for event in public_events if _public_match(event, entry)]
        if not model_matches:
            errors.append(f"hosted official row missing from publicEvents: {label}")
            continue

        if all(_display_ended(event, entry, now) for event in model_matches):
            continue

        snapshot_matches = [event for event in snapshot_events if _public_match(event, entry)]
        if not snapshot_matches:
            errors.append(f"hosted official row missing from schedule snapshot: {label}")
            continue

        # Every hosted public event that represents this row must have a stable
        # snapshot id and a corresponding static card. This catches a renderer
        # dropping a show even when JSON generation succeeded.
        for event in snapshot_matches:
            event_id = _text(event.get("id"))
            if not event_id:
                errors.append(f"hosted public event has no id: {label}")
                continue
            count = card_counts.get(event_id, 0)
            if count == 0:
                errors.append(f"hosted official row missing static card: {label} / {event_id}")
            elif count > 1:
                errors.append(f"hosted official row has duplicate static cards: {label} / {event_id} x{count}")

    # Public hosted rows must not carry parser garbage such as ":" as a venue.
    # Treat punctuation-only venues as a hard publication error because they
    # can split one physical show into duplicate cards.
    for event in snapshot_events:
        if infer_event_scope(event) != HOSTED:
            continue
        venue = _text(event.get("venue"))
        if venue and not _venue_key(venue):
            errors.append(
                f"hosted snapshot event has punctuation-only venue: "
                f"{event.get('id') or event.get('title')} / {venue}"
            )

    # One artist cannot perform the same titled hosted show at the same start
    # time twice on the same date. This catches canonicalization splits caused
    # by malformed venue text before they reach users as duplicate cards.
    signatures: dict[tuple[str, str, str, str], list[str]] = {}
    for event in snapshot_events:
        if infer_event_scope(event) != HOSTED:
            continue
        days = _event_days(event)
        if len(days) != 1:
            continue
        signature = (
            _text(event.get("group")),
            days[0],
            _start_time(event),
            _title_key(event),
        )
        if not all(signature):
            continue
        signatures.setdefault(signature, []).append(_text(event.get("id")))
    for signature, ids in signatures.items():
        unique_ids = [value for value in dict.fromkeys(ids) if value]
        if len(unique_ids) > 1:
            errors.append(
                "duplicate hosted physical performance in schedule snapshot: "
                f"{' / '.join(signature)} / ids={','.join(unique_ids)}"
            )

    # Separate page-integrity invariant: every hosted event in the embedded
    # snapshot must render exactly once in the default static view.
    for event in snapshot_events:
        if infer_event_scope(event) != HOSTED:
            continue
        event_id = _text(event.get("id"))
        if not event_id:
            errors.append("hosted snapshot event has no id")
            continue
        count = card_counts.get(event_id, 0)
        if count != 1:
            errors.append(
                f"hosted snapshot/static-card mismatch: {event_id} / cards={count}"
            )

    # A card must never point at an id absent from the embedded snapshot.
    for event_id, count in card_counts.items():
        if event_id and event_id not in snapshot_ids:
            errors.append(f"static card id absent from schedule snapshot: {event_id} x{count}")

    return list(dict.fromkeys(errors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/live-events.json"))
    parser.add_argument("--index", type=Path, default=Path("data/official-schedule-index.json"))
    parser.add_argument("--page", type=Path, default=Path("schedule.html"))
    args = parser.parse_args()

    data = json.loads(args.data.read_text(encoding="utf-8"))
    index = json.loads(args.index.read_text(encoding="utf-8"))
    page = args.page.read_text(encoding="utf-8")
    errors = audit(data, index, page)
    report = {
        "status": "blocked" if errors else "ok",
        "hostedOfficialRows": sum(
            1 for entry in index.get("entries") or []
            if isinstance(entry, dict) and _text(entry.get("eventScope")) == HOSTED
        ),
        "publicEvents": len(data.get("publicEvents") or []),
        "errors": errors,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
