#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from apply_known_schedule_corrections import FRUITS_CHRISTMAS_BINGO_DEADLINES, FRUITS_CHRISTMAS_STREAM_CHANGES
from prepare_release_candidate import is_false_more_star_first_tour_window, official_fc_offer_key

from audit_schedule_release import (
    JST,
    audit,
    event_days,
    future_or_active,
    is_ticket_listing,
    label,
    load,
    parse_day,
    parse_dt,
    playguide_provider,
    stable_keys,
)

DATE_MESSAGE_RE = re.compile(r"^(?:future performance dates disappeared|performance dates added) for (url:[^:]+://.*?): ")
OFFICIAL_X_STATUS_KEY_RE = re.compile(
    r"^url:https://x\.com/(?:FRUITS_ZIPPER|CANDY_TUNE_|SWEET_STEADY|CUTIE_STREET_|MORE_STAR_)/status/\d+$",
    re.I,
)
OFFICIAL_ARTICLE_KEY_RE = re.compile(r"^url:https://(?:[^/]+\.)?asobisystem\.com/", re.I)
DISAPPEARED_PREFIX = "protected future/active item disappeared: "
LOCAL_KEY_COLON_ERROR_RE = re.compile(
    r"^(?:future performance dates disappeared|active deadline disappeared|deadline moved earlier) for (.+?)(?: \[[^\]]+\])?: "
)
LOCAL_KEY_BARE_ERROR_RE = re.compile(r"^deadline changed without source evidence for (.+)$")
DUPLICATE_ID_RE = re.compile(r"^duplicate event id: (.+)$")
DUPLICATE_PIA_RE = re.compile(r"^duplicate Pia lot (pia:[^:]+):")
GLOBAL_INTEGRITY_ERROR_PREFIXES = (
    "previous updatedAt is invalid",
    "candidate updatedAt is invalid",
    "candidate updatedAt moved backwards",
    "candidate event count spiked from ",
)


def is_global_integrity_error(error: str) -> bool:
    """Only file/system-wide corruption may stop an otherwise healthy release."""
    return error.startswith(GLOBAL_INTEGRITY_ERROR_PREFIXES)


def previous_without_intentional_scope_exclusions(previous: dict, candidate: dict) -> dict:
    """Do not restore verified exclusions or the exact fabricated mirror window."""
    excluded = {
        f"url:{str(value).strip()}"
        for value in candidate.get("outOfScopeScheduleUrls", [])
        if str(value).strip()
    }
    filtered_events = [
        event for event in _events(previous)
        if excluded.isdisjoint(stable_keys(event))
        and not is_false_more_star_first_tour_window(event)
    ]
    if len(filtered_events) == len(_events(previous)):
        return previous
    filtered = copy.deepcopy(previous)
    filtered["events"] = copy.deepcopy(filtered_events)
    return filtered


def source_date_sets(payload: dict, today: date) -> dict[str, dict[str, set[str]]]:
    grouped: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for event in payload.get("events", []):
        if not isinstance(event, dict):
            continue
        group = str(event.get("group") or "")
        if not group:
            continue
        days = {
            value
            for value in event_days(event)
            if parse_day(value) is not None and parse_day(value) >= today
        }
        if not days:
            continue
        for key in stable_keys(event):
            if key.startswith("url:"):
                grouped[key][group].update(days)
    return grouped


def source_row_counts(payload: dict) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for event in payload.get("events", []):
        if not isinstance(event, dict):
            continue
        for key in stable_keys(event):
            if key.startswith("url:"):
                counts[key] += 1
    return counts


def safely_unchanged_shared_source_keys(previous: dict, candidate: dict, today: date) -> set[str]:
    prev = source_date_sets(previous, today)
    cand = source_date_sets(candidate, today)
    safe: set[str] = set()
    for key, prev_groups in prev.items():
        cand_groups = cand.get(key)
        if not cand_groups:
            continue
        prev_rows = [
            event for event in previous.get("events", [])
            if isinstance(event, dict) and key in stable_keys(event)
        ]
        cand_rows = [
            event for event in candidate.get("events", [])
            if isinstance(event, dict) and key in stable_keys(event)
        ]
        if max(len(prev_rows), len(cand_rows)) < 2:
            continue
        if set(prev_groups) != set(cand_groups):
            continue
        if all(prev_groups[group] == cand_groups[group] for group in prev_groups):
            safe.add(key)
    return safe


def reconcile_official_x_shared_dates(
    previous: dict,
    candidate: dict,
    today: date,
) -> tuple[list[str], list[str], set[str]]:
    """Compare multi-event official sources as group-scoped date sets.

    A single official post or article can announce several dates. The base audit
    indexes a URL to one row, so splitting a series into physical occurrences can
    make unchanged dates appear to have disappeared. For official sources with
    multiple rows, use the full per-group date set instead. Real removals remain
    fail-closed at the audit layer and are quarantined by the CLI release path.
    """
    prev_sets = source_date_sets(previous, today)
    cand_sets = source_date_sets(candidate, today)
    prev_counts = source_row_counts(previous)
    cand_counts = source_row_counts(candidate)
    errors: list[str] = []
    warnings: list[str] = []
    reconciled: set[str] = set()

    for key in sorted(set(prev_sets).intersection(cand_sets)):
        if not (OFFICIAL_X_STATUS_KEY_RE.fullmatch(key) or OFFICIAL_ARTICLE_KEY_RE.match(key)):
            continue
        if max(prev_counts.get(key, 0), cand_counts.get(key, 0)) < 2:
            continue
        reconciled.add(key)
        prev_groups = prev_sets.get(key, {})
        cand_groups = cand_sets.get(key, {})
        for group in sorted(set(prev_groups).union(cand_groups)):
            before = prev_groups.get(group, set())
            after = cand_groups.get(group, set())
            missing = sorted(before - after)
            added = sorted(after - before)
            if missing:
                errors.append(
                    f"future performance dates disappeared for {key} [{group}]: {', '.join(missing)}"
                )
            if added:
                warnings.append(
                    f"performance dates added for {key} [{group}]: {', '.join(added)}"
                )
    return errors, warnings, reconciled


def message_key(message: str) -> str | None:
    match = DATE_MESSAGE_RE.match(message)
    return match.group(1) if match else None


def safely_expired_playguide_labels(previous: dict, today: date) -> set[str]:
    """Rows whose reception is over may disappear even while the performance itself is future."""
    safe: set[str] = set()
    for event in previous.get("events", []):
        if not isinstance(event, dict) or not playguide_provider(event):
            continue
        if not is_ticket_listing(event) or event.get("applicationStatus") == "none":
            safe.add(label(event))
            continue
        end = parse_dt(event.get("applyEnd"))
        if end is not None and end.date() < today:
            safe.add(label(event))
    return safe


def is_safe_pia_date_rebucket(message: str) -> bool:
    """Pia bundle pages are shared by many performances; date rebucketing is not a coverage loss.

    Canonical performance coverage is checked immediately afterwards against every group's
    official schedule index, so this audit should guard the Pia sale window, not treat a shared
    eventBundle URL as the identity of one performance row.
    """
    key = message_key(message)
    return bool(key and "t.pia.jp" in key)



def removed_equivalent_official_fc_offer(previous: dict, candidate: dict, target_label: str) -> bool:
    """A strictly identical surviving FC window is not a vanished sale."""
    vanished = [row for row in previous.get("events", [])
                if isinstance(row, dict) and label(row) == target_label]
    surviving = {official_fc_offer_key(row) for row in candidate.get("events", [])
                 if isinstance(row, dict)}
    surviving.discard(None)
    return bool(vanished) and all(
        official_fc_offer_key(row) in surviving
        for row in vanished
    )


def audit_official_fc_offer_removals(
    previous: dict,
    candidate: dict,
    today: date,
) -> tuple[list[str], list[str]]:
    """Audit FC rows by strict offer identity instead of their shared article URL.

    The base release audit deliberately matches a row by a surviving source URL.
    That makes identical collector duplicates harmless, but it can also hide the
    disappearance of a genuinely different FC round published in the same
    article.  Compare the stricter FC key explicitly: losing an extra copy of a
    key is a safe dedupe, while losing the last copy remains fail-closed.
    """
    previous_rows = [
        row for row in previous.get("events", [])
        if isinstance(row, dict) and future_or_active(row, today)
    ]
    candidate_rows = [
        row for row in candidate.get("events", [])
        if isinstance(row, dict)
    ]
    previous_counts = Counter(
        key for row in previous_rows
        if (key := official_fc_offer_key(row)) is not None
    )
    candidate_counts = Counter(
        key for row in candidate_rows
        if (key := official_fc_offer_key(row)) is not None
    )
    representatives = {
        official_fc_offer_key(row): row for row in previous_rows
        if official_fc_offer_key(row) is not None
    }

    errors: list[str] = []
    warnings: list[str] = []
    for key, before in previous_counts.items():
        after = candidate_counts.get(key, 0)
        if after >= before:
            continue
        row_label = label(representatives[key])
        if not key[3]:
            # Filling a previously unknown performance time changes the strict
            # FC-offer key, but it does not remove the reception. Accept the
            # enrichment only when the official article, group, performance
            # dates, and complete application window are unchanged. Distinct
            # presale rounds therefore remain protected.
            without_time = key[:3] + key[4:]
            enriched = sum(
                count for candidate_key, count in candidate_counts.items()
                if candidate_key[3]
                and candidate_key[:3] + candidate_key[4:] == without_time
            )
            if enriched >= before:
                warnings.append(
                    f"official FC offer performance time enriched: {row_label}"
                )
                continue
        if after:
            warnings.append(
                f"duplicate official FC offer removed: {row_label} ({before} -> {after})"
            )
        else:
            errors.append(f"protected future/active official FC offer disappeared: {row_label}")
    return errors, warnings


def _verified_fruits_bingo_split(previous: dict, candidate: dict) -> bool:
    """The seller publishes two cutoffs under the same merchandise ID."""
    product = "https://sukisuki-shop.com/goods/6500000005941"
    expected = set(FRUITS_CHRISTMAS_BINGO_DEADLINES)

    def rows(payload):
        return [r for r in _events(payload) if r.get("group") == "FRUITS ZIPPER"
                and (r.get("url") == product or product in (r.get("urls") or []))]

    before, after = rows(previous), rows(candidate)
    if len(before) != 1 or set(event_days(before[0])) != expected or len(after) != 2:
        return False
    complete = set()
    for row in after:
        days = set(event_days(row))
        if len(days) != 1:
            return False
        day, = days
        if day not in expected:
            return False
        revised_time, revised_notice = FRUITS_CHRISTMAS_STREAM_CHANGES[day]
        verified_time = revised_time if revised_notice in (row.get("urls") or []) else "15:00"
        if (row.get("url") != product or row.get("startTime") != verified_time
                or row.get("applyStart") != "2026-12-10T20:00"
                or row.get("applyEnd") != FRUITS_CHRISTMAS_BINGO_DEADLINES[day]
                or row.get("applicationWindowSource") != product or row.get("deadlineSource") != product
                or row.get("applicationWindowVerified") is not True or row.get("deadlineVerified") is not True):
            return False
        complete.add(day)
    return complete == expected


def audit_grouped(previous: dict, candidate: dict, now: datetime):
    errors, warnings, report = audit(previous, candidate, now)
    today = now.astimezone(JST).date()
    safe_keys = safely_unchanged_shared_source_keys(previous, candidate, today)
    safe_expired_labels = safely_expired_playguide_labels(previous, today)
    x_errors, x_warnings, x_reconciled_keys = reconcile_official_x_shared_dates(
        previous, candidate, today
    )
    fc_errors, fc_warnings = audit_official_fc_offer_removals(
        previous, candidate, today
    )

    filtered_errors: list[str] = []
    downgraded: list[str] = []
    reconciled_base_messages = 0
    fruits_bingo_split = _verified_fruits_bingo_split(previous, candidate)
    for message in errors:
        if fruits_bingo_split and message.startswith((
            "future performance dates disappeared for sukisuki:6500000005941:",
            "deadline moved earlier for sukisuki:6500000005941:",
        )):
            downgraded.append("Verified two date-specific deadlines on the same SUKISUKI product: " + message)
            continue
        key = message_key(message)
        if key in x_reconciled_keys and message.startswith("future performance dates disappeared"):
            reconciled_base_messages += 1
            continue
        if key in safe_keys and message.startswith("future performance dates disappeared"):
            continue
        if message.startswith(DISAPPEARED_PREFIX) and removed_equivalent_official_fc_offer(
            previous, candidate, message[len(DISAPPEARED_PREFIX):]
        ):
            downgraded.append("duplicate official FC offer removed: " + message[len(DISAPPEARED_PREFIX):])
            continue
        if message.startswith(DISAPPEARED_PREFIX) and message[len(DISAPPEARED_PREFIX):] in safe_expired_labels:
            downgraded.append("ended playguide row removed: " + message[len(DISAPPEARED_PREFIX):])
            continue
        if message.startswith("future performance dates disappeared") and is_safe_pia_date_rebucket(message):
            downgraded.append("Pia shared bundle performance rows were rebucketed; official schedule coverage remains authoritative: " + message)
            continue
        filtered_errors.append(message)

    filtered_warnings = []
    for message in warnings:
        key = message_key(message)
        if key in x_reconciled_keys and message.startswith("performance dates added"):
            reconciled_base_messages += 1
            continue
        if key in safe_keys and message.startswith("performance dates added"):
            continue
        filtered_warnings.append(message)

    filtered_errors.extend(x_errors)
    for message in fc_errors:
        label_text = message.rsplit(": ", 1)[-1]
        if not any(label_text in existing for existing in filtered_errors):
            filtered_errors.append(message)
    filtered_warnings.extend(x_warnings)
    filtered_warnings.extend(fc_warnings)
    filtered_warnings.extend(downgraded)

    report = dict(report)
    report["status"] = "blocked" if filtered_errors else "ok"
    report["errorCount"] = len(filtered_errors)
    report["warningCount"] = len(filtered_warnings)
    report["errors"] = filtered_errors
    report["warnings"] = filtered_warnings
    report["sharedSourceDateSetsReconciled"] = sorted(safe_keys.union(x_reconciled_keys))
    report["officialXSharedSourceKeysReconciled"] = sorted(x_reconciled_keys)
    report["reconciledBaseDateMessageCount"] = reconciled_base_messages
    report["downgradedFalsePositiveCount"] = len(downgraded)
    return filtered_errors, filtered_warnings, report


def _events(payload: dict) -> list[dict]:
    return [event for event in payload.get("events", []) if isinstance(event, dict)]


def _same_event_candidates(previous_events: list[dict], current: dict) -> list[dict]:
    current_id = str(current.get("id") or "").strip()
    if current_id:
        exact = [event for event in previous_events if str(event.get("id") or "").strip() == current_id]
        if exact:
            return exact

    keys = set(stable_keys(current))
    if keys:
        keyed = [event for event in previous_events if keys.intersection(stable_keys(event))]
        if keyed:
            return keyed

    group = str(current.get("group") or "")
    title = str(current.get("title") or "")
    ticket_type = str(current.get("ticketType") or "")
    return [
        event for event in previous_events
        if str(event.get("group") or "") == group
        and str(event.get("title") or "") == title
        and str(event.get("ticketType") or "") == ticket_type
    ]


def _replace_candidate_rows(candidate: dict, predicate, replacements: list[dict]) -> bool:
    rows = _events(candidate)

    # A quarantine restore is authoritative for the restored event id.  The
    # candidate row can have a different label/source key from the previous
    # known-good row (for example after title normalization), so filtering only
    # by the triggering predicate can leave that candidate row behind and then
    # append the previous row with the same id.  That creates a duplicate id at
    # the final publication boundary and used to freeze the entire refresh.
    #
    # Remove both rows implicated by the predicate and any surviving candidate
    # row whose id is being restored.  Also collapse duplicate replacement ids
    # defensively so one local quarantine can never poison unrelated updates.
    replacement_rows: list[dict] = []
    replacement_ids: set[str] = set()
    for event in replacements:
        replacement = copy.deepcopy(event)
        event_id = str(replacement.get("id") or "").strip()
        if event_id and event_id in replacement_ids:
            continue
        if event_id:
            replacement_ids.add(event_id)
        replacement_rows.append(replacement)

    kept = []
    for event in rows:
        if predicate(event):
            continue
        event_id = str(event.get("id") or "").strip()
        if event_id and event_id in replacement_ids:
            continue
        kept.append(event)

    updated = kept + replacement_rows
    if updated == rows:
        return False
    candidate["events"] = updated
    return True


def _restore_key(previous: dict, candidate: dict, key: str) -> tuple[bool, int]:
    previous_matches = [event for event in _events(previous) if key in stable_keys(event)]
    if not previous_matches:
        changed = _replace_candidate_rows(
            candidate,
            lambda event: key in stable_keys(event),
            [],
        )
        return changed, 0
    changed = _replace_candidate_rows(
        candidate,
        lambda event: key in stable_keys(event),
        previous_matches,
    )
    return changed, len(previous_matches)


def _restore_label(previous: dict, candidate: dict, target_label: str) -> tuple[bool, int]:
    previous_matches = [event for event in _events(previous) if label(event) == target_label]
    if not previous_matches:
        return False, 0
    changed = _replace_candidate_rows(
        candidate,
        lambda event: label(event) == target_label,
        previous_matches,
    )
    return changed, len(previous_matches)


def _quarantine_candidate_label(previous: dict, candidate: dict, target_label: str) -> tuple[bool, int, str]:
    previous_events = _events(previous)
    target_rows = [event for event in _events(candidate) if label(event) == target_label]
    if not target_rows:
        return False, 0, ""

    replacements: list[dict] = []
    for current in target_rows:
        matches = _same_event_candidates(previous_events, current)
        if len(matches) == 1:
            replacement = matches[0]
            if not any(str(item.get("id") or "") == str(replacement.get("id") or "") for item in replacements):
                replacements.append(replacement)

    changed = _replace_candidate_rows(candidate, lambda event: label(event) == target_label, replacements)
    action = "restored previous row" if replacements else "withheld new/ambiguous row"
    return changed, len(target_rows), action


def _unchanged_previous_row_label_for_error(previous: dict, candidate: dict, error: str) -> str | None:
    """Return the label only when the errored row is byte-for-byte unchanged from last-good.

    This is deliberately narrower than ordinary row matching. A newly fetched row
    that merely shares a title/source with a previous row must never inherit this
    exemption. The exemption exists only to prevent a newly tightened validator
    from freezing every unrelated update because an already-public legacy row is
    still waiting for richer official metadata.
    """
    candidate_rows = _events(candidate)
    for previous_row in _events(previous):
        previous_label = label(previous_row)
        if not previous_label or previous_label not in error:
            continue
        if any(current_row == previous_row for current_row in candidate_rows):
            return previous_label
    return None


def _downgrade_unchanged_baseline_errors(
    previous: dict,
    candidate: dict,
    errors: list[str],
    warnings: list[str],
    report: dict,
    baseline_errors: set[str],
) -> tuple[list[str], list[str], dict, list[dict]]:
    """Downgrade only local errors already present on an unchanged last-good row."""
    legacy_actions: list[dict] = []
    remaining: list[str] = []
    for error in errors:
        if error not in baseline_errors:
            remaining.append(error)
            continue
        target_label = _unchanged_previous_row_label_for_error(previous, candidate, error)
        if not target_label:
            remaining.append(error)
            continue
        legacy_actions.append({
            "error": error,
            "label": target_label,
            "action": "retained unchanged previous row; validator regression downgraded to warning",
        })

    if not legacy_actions:
        return errors, warnings, report, []

    legacy_warnings = [
        "protected unchanged last-good row still fails newer completeness checks; retained without blocking unrelated updates: "
        + item["error"]
        for item in legacy_actions
    ]
    updated_warnings = legacy_warnings + list(warnings)
    updated_report = dict(report)
    updated_report["status"] = "blocked" if remaining else "ok"
    updated_report["errorCount"] = len(remaining)
    updated_report["warningCount"] = len(updated_warnings)
    updated_report["errors"] = remaining
    updated_report["warnings"] = updated_warnings
    updated_report["legacyProtectedErrorCount"] = len(legacy_actions)
    updated_report["legacyProtectedErrors"] = legacy_actions
    return remaining, updated_warnings, updated_report, legacy_actions


def _last_chance_isolate_local_errors(
    previous: dict,
    candidate: dict,
    errors: list[str],
) -> list[dict]:
    """Conservatively withhold/restore any residual row-scoped failure.

    This runs after the normal iterative quarantine. It exists specifically so a
    new validator message shape or ambiguous source identity cannot regain the
    power to freeze every unrelated event. Global integrity errors are untouched.
    """
    actions: list[dict] = []
    candidate_labels = sorted({label(event) for event in _events(candidate)}, key=len, reverse=True)
    previous_labels = sorted({label(event) for event in _events(previous)}, key=len, reverse=True)

    for error in errors:
        if is_global_integrity_error(error):
            continue

        changed = False
        restored_count = 0
        action = ""

        if error.startswith(DISAPPEARED_PREFIX):
            target = error[len(DISAPPEARED_PREFIX):]
            changed, restored_count = _restore_label(previous, candidate, target)
            action = "last-chance restored disappeared previous row"
        else:
            key_match = LOCAL_KEY_COLON_ERROR_RE.match(error)
            bare_match = LOCAL_KEY_BARE_ERROR_RE.match(error)
            if key_match or bare_match:
                key = (key_match or bare_match).group(1).strip()
                changed, restored_count = _restore_key(previous, candidate, key)
                action = (
                    f"last-chance restored previous rows for {key}"
                    if restored_count
                    else f"last-chance withheld unmatched rows for {key}"
                )
            else:
                id_match = DUPLICATE_ID_RE.match(error)
                if id_match:
                    event_id = id_match.group(1).strip()
                    previous_matches = [
                        event for event in _events(previous)
                        if str(event.get("id") or "").strip() == event_id
                    ]
                    changed = _replace_candidate_rows(
                        candidate,
                        lambda event: str(event.get("id") or "").strip() == event_id,
                        previous_matches[:1],
                    )
                    restored_count = len(previous_matches[:1])
                    action = "last-chance isolated duplicate event id"
                else:
                    pia_match = DUPLICATE_PIA_RE.match(error)
                    if pia_match:
                        key = pia_match.group(1)
                        changed, restored_count = _restore_key(previous, candidate, key)
                        action = "last-chance isolated duplicate Pia lot"
                    else:
                        target_label = next((value for value in candidate_labels if value and value in error), None)
                        if target_label:
                            changed, restored_count, action = _quarantine_candidate_label(
                                previous, candidate, target_label
                            )
                            action = "last-chance " + action
                        else:
                            previous_label = next((value for value in previous_labels if value and value in error), None)
                            if previous_label:
                                changed, restored_count = _restore_label(previous, candidate, previous_label)
                                action = "last-chance restored implicated previous row"

        if changed:
            actions.append({
                "error": error,
                "action": action,
                "restoredPreviousRows": restored_count,
            })

    return actions


def _downgrade_residual_local_errors(
    errors: list[str],
    warnings: list[str],
    report: dict,
) -> tuple[list[str], list[str], dict]:
    """Residual row errors are warnings; only global corruption may block release."""
    blocking = [error for error in errors if is_global_integrity_error(error)]
    isolated = [error for error in errors if not is_global_integrity_error(error)]
    if not isolated:
        return blocking, warnings, report

    isolated_warnings = [
        "residual row-scoped audit failure isolated after best-effort quarantine; unrelated updates remain publishable: "
        + error
        for error in isolated
    ]
    updated_warnings = isolated_warnings + list(warnings)
    updated_report = dict(report)
    updated_report["status"] = "blocked" if blocking else "ok"
    updated_report["errorCount"] = len(blocking)
    updated_report["warningCount"] = len(updated_warnings)
    updated_report["errors"] = blocking
    updated_report["warnings"] = updated_warnings
    updated_report["residualLocalIsolationCount"] = len(isolated)
    updated_report["residualLocalIsolations"] = isolated
    updated_report["rowFailuresCanBlockRelease"] = False
    return blocking, updated_warnings, updated_report


def repair_local_errors(previous: dict, candidate: dict, now: datetime, max_rounds: int = 64):
    """Quarantine event-scoped audit failures while preserving unrelated fresh rows.

    Global integrity failures (for example an invalid top-level timestamp or a
    catastrophic count spike) still fail closed. Event/source-level failures are
    rolled back to the previous known-good rows, or withheld when a brand-new row
    cannot be matched safely, and then the entire repaired candidate is re-audited.
    """
    previous = previous_without_intentional_scope_exclusions(previous, candidate)
    repaired = copy.deepcopy(candidate)
    quarantine_actions: list[dict] = []
    seen_states: set[str] = set()
    baseline_errors, _, _ = audit_grouped(previous, previous, now)
    baseline_error_set = set(baseline_errors)

    for _ in range(max_rounds):
        errors, warnings, report = audit_grouped(previous, repaired, now)
        errors, warnings, report, _ = _downgrade_unchanged_baseline_errors(
            previous,
            repaired,
            errors,
            warnings,
            report,
            baseline_error_set,
        )
        if not errors:
            report = dict(report)
            if quarantine_actions:
                quarantine_warnings = [
                    "quarantined one event/source update and kept the previous known-good data: "
                    + str(item.get("error") or "")
                    for item in quarantine_actions
                ]
                report["warnings"] = quarantine_warnings + list(report.get("warnings") or [])
                report["warningCount"] = len(report["warnings"])
                warnings = report["warnings"]
            report["quarantineCount"] = len(quarantine_actions)
            report["quarantineActions"] = quarantine_actions
            report["status"] = "ok"
            report["errorCount"] = 0
            report["errors"] = []
            report["rowFailuresCanBlockRelease"] = False
            return repaired, [], warnings, report, quarantine_actions

        state = json.dumps(repaired.get("events", []), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if state in seen_states:
            break
        seen_states.add(state)
        changed_this_round = False
        candidate_labels = sorted({label(event) for event in _events(repaired)}, key=len, reverse=True)

        for error in errors:
            if is_global_integrity_error(error):
                continue

            changed = False
            restored_count = 0
            action = ""

            if error.startswith(DISAPPEARED_PREFIX):
                target = error[len(DISAPPEARED_PREFIX):]
                changed, restored_count = _restore_label(previous, repaired, target)
                action = "restored disappeared previous row"
            else:
                key_match = LOCAL_KEY_COLON_ERROR_RE.match(error)
                bare_match = LOCAL_KEY_BARE_ERROR_RE.match(error)
                if key_match or bare_match:
                    key = (key_match or bare_match).group(1).strip()
                    changed, restored_count = _restore_key(previous, repaired, key)
                    action = (
                        f"restored previous rows for {key}"
                        if restored_count
                        else f"withheld unmatched rows for {key}"
                    )
                else:
                    id_match = DUPLICATE_ID_RE.match(error)
                    if id_match:
                        event_id = id_match.group(1).strip()
                        previous_matches = [
                            event for event in _events(previous)
                            if str(event.get("id") or "").strip() == event_id
                        ]
                        changed = _replace_candidate_rows(
                            repaired,
                            lambda event: str(event.get("id") or "").strip() == event_id,
                            previous_matches[:1],
                        )
                        restored_count = len(previous_matches[:1])
                        action = "restored previous duplicate-id row" if previous_matches else "withheld duplicate new rows"
                    else:
                        pia_match = DUPLICATE_PIA_RE.match(error)
                        if pia_match:
                            key = pia_match.group(1)
                            previous_matches = [event for event in _events(previous) if key in stable_keys(event)]
                            changed = _replace_candidate_rows(
                                repaired,
                                lambda event: key in stable_keys(event),
                                previous_matches,
                            )
                            restored_count = len(previous_matches)
                            action = "restored previous Pia lot rows" if previous_matches else "withheld duplicate Pia lot rows"
                        else:
                            target_label = next((value for value in candidate_labels if value and value in error), None)
                            if target_label:
                                changed, restored_count, action = _quarantine_candidate_label(
                                    previous, repaired, target_label
                                )

            if changed:
                changed_this_round = True
                quarantine_actions.append({
                    "error": error,
                    "action": action,
                    "restoredPreviousRows": restored_count,
                })

        if not changed_this_round:
            break

    errors, warnings, report = audit_grouped(previous, repaired, now)
    errors, warnings, report, _ = _downgrade_unchanged_baseline_errors(
        previous,
        repaired,
        errors,
        warnings,
        report,
        baseline_error_set,
    )

    if any(not is_global_integrity_error(error) for error in errors):
        last_chance_actions = _last_chance_isolate_local_errors(previous, repaired, errors)
        if last_chance_actions:
            quarantine_actions.extend(last_chance_actions)
            errors, warnings, report = audit_grouped(previous, repaired, now)
            errors, warnings, report, _ = _downgrade_unchanged_baseline_errors(
                previous,
                repaired,
                errors,
                warnings,
                report,
                baseline_error_set,
            )

    errors, warnings, report = _downgrade_residual_local_errors(errors, warnings, report)
    report = dict(report)
    report["quarantineCount"] = len(quarantine_actions)
    report["quarantineActions"] = quarantine_actions
    report["rowFailuresCanBlockRelease"] = False
    if not errors:
        report["status"] = "ok"
        report["errorCount"] = 0
        report["errors"] = []
    return repaired, errors, warnings, report, quarantine_actions


def _reconcile_default_official_index(candidate: dict) -> dict | None:
    index_path = Path("data/official-schedule-index.json")
    if not index_path.exists():
        return None
    try:
        from reconcile_official_schedule_index import reconcile

        index = json.loads(index_path.read_text(encoding="utf-8"))
        result = reconcile(candidate, index)
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return result
    except Exception as exc:  # pragma: no cover - release-path safety net
        return {"error": f"official index reconciliation after quarantine failed: {exc}"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Schedule release audit that quarantines bad event rows and only fail-closes on global integrity failures"
    )
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--now", help="ISO-8601 time used by tests")
    parser.add_argument(
        "--no-quarantine",
        action="store_true",
        help="disable row-level recovery and use strict fail-closed audit behavior",
    )
    args = parser.parse_args()

    now = parse_dt(args.now) if args.now else datetime.now(JST)
    if now is None:
        raise SystemExit("invalid --now")

    previous = load(args.previous)
    candidate = load(args.candidate)
    quarantine_actions: list[dict] = []

    if args.no_quarantine:
        errors, warnings, report = audit_grouped(previous, candidate, now)
    else:
        candidate, errors, warnings, report, quarantine_actions = repair_local_errors(
            previous, candidate, now
        )
        if quarantine_actions and not errors:
            args.candidate.write_text(
                json.dumps(candidate, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            index_result = _reconcile_default_official_index(candidate)
            if index_result is not None:
                report["officialIndexReconciledAfterQuarantine"] = index_result

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Schedule release audit: {report['status']} ({len(errors)} errors, {len(warnings)} warnings)")
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if report.get("sharedSourceDateSetsReconciled"):
        print("Reconciled shared-source performance date sets:")
        for key in report["sharedSourceDateSetsReconciled"]:
            print(f"  - {key}")
    if quarantine_actions:
        print(f"Quarantined {len(quarantine_actions)} event/source update(s); unrelated fresh rows remain publishable.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
