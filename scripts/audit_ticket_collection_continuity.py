#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

import requests

REGISTRY_PATH = Path("data/ticket-source-registry.json")
HISTORY_PATH = Path("data/ticket-history.json")
LIVE_PATH = Path("data/live-events.json")
DEFAULT_REPORT_PATH = Path("data/ticket-collection-health.json")
JST = ZoneInfo("Asia/Tokyo")
SPECIAL_CATEGORIES = {"release-event", "large-benefit", "benefit-event", "online-benefit"}
PLAYGUIDE_KEYS = {"pia", "eplus", "lawson"}
FC_WORDS = ("fc", "fanclub", "ファンクラブ")
USER_AGENT = "KeioKawaiiLabTicketIntegrityBot/1.1 (+https://keio-kawaiilab.github.io/keio-kawaii-lab/)"
HTTP_TIMEOUT = 10
HTTP_ATTEMPTS = 2
MAX_WORKERS = 8
PLAYGUIDE_HOSTS = {"t.pia.jp", "eplus.jp", "l-tike.com"}
PLAYGUIDE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.8,en;q=0.7",
}
LAWSON_HTTP_TIMEOUT = (10, 30)
LAWSON_CANONICAL_ORIGIN = "https://l-tike.com/"
LAWSON_FETCH_ORIGIN = "https://cdn.l-tike.com/"


def load(path: Path, fallback: dict | None = None) -> dict:
    if not path.exists():
        return dict(fallback or {})
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain an object")
    return value


def clean(value: object) -> str:
    return str(value or "").strip()


def host(url: object) -> str:
    try:
        return (urlparse(clean(url)).hostname or "").lower()
    except ValueError:
        return ""


def mapped_source(url: object, registry: dict) -> str | None:
    source_host = host(url)
    for known_host, key in (registry.get("hostRules") or {}).items():
        known = str(known_host).lower()
        if source_host == known or source_host.endswith("." + known):
            return str(key)
    # A single organizer page can be verified without trusting its entire host.
    return (registry.get("exactUrlRules") or {}).get(str(url or "").strip())


def candidate_urls(event: dict) -> list[str]:
    result: list[str] = []
    for key in ("applicationWindowSource", "deadlineSource", "url"):
        value = clean(event.get(key))
        if value and value not in result:
            result.append(value)
    for value in event.get("urls") or []:
        text = clean(value)
        if text and text not in result:
            result.append(text)
    return result


def direct_source(event: dict, registry: dict) -> tuple[str | None, str | None]:
    sources = registry.get("sources") or {}
    for url in candidate_urls(event):
        key = mapped_source(url, registry)
        config = sources.get(key) if key else None
        if isinstance(config, dict) and config.get("publishPolicy") == "direct":
            return url, key
    return None, None


def event_dates(event: dict) -> list[str]:
    values: list[str] = []
    for row in event.get("schedule") or []:
        if isinstance(row, dict):
            day = clean(row.get("date"))[:10]
            if day and day not in values:
                values.append(day)
    for value in event.get("eventDates") or []:
        day = clean(value)[:10]
        if day and day not in values:
            values.append(day)
    if not values:
        day = clean(event.get("eventDate"))[:10]
        if day:
            values.append(day)
    return values


def parse_day(value: object) -> date | None:
    try:
        return date.fromisoformat(clean(value)[:10])
    except ValueError:
        return None


def is_ticket_row(event: dict) -> bool:
    return clean(event.get("ticketType")) not in {"", "現在受付なし"} and bool(event.get("applyStart") or event.get("applyEnd"))


def is_active(event: dict, as_of: date | datetime) -> bool:
    # Seller closure is independent of the advertised window. Preserve the
    # original deadline/history and never infer closure from sourceStale.
    status = clean(event.get("applicationStatus")).lower().replace("-", "_")
    if status in {"closed", "ended", "sold_out", "cancelled", "canceled"} or not is_ticket_row(event):
        return False
    raw = clean(event.get("applyEnd"))
    day = parse_day(raw)
    if not isinstance(as_of, datetime):
        return bool(day and day >= as_of)
    now = as_of.replace(tzinfo=JST) if as_of.tzinfo is None else as_of.astimezone(JST)
    if len(raw) == 10:
        # A date-only deadline remains counted for its full advertised day.
        return bool(day and day >= now.date())
    try:
        end = datetime.fromisoformat(raw)
    except ValueError:
        return bool(day and day >= now.date())
    end = end.replace(tzinfo=JST) if end.tzinfo is None else end.astimezone(JST)
    return end >= now


def source_endpoints(registry: dict) -> list[dict]:
    sources = registry.get("sources") or {}
    checks: list[dict] = []
    groups = (sources.get("group-official") or {}).get("groups") or {}
    for group, config in groups.items():
        if config.get("newsUrl"):
            checks.append({"key": f"group-official:{group}:news", "url": config["newsUrl"], "marker": "/news/detail/"})
        if config.get("scheduleUrl"):
            checks.append({"key": f"group-official:{group}:schedule", "url": config["scheduleUrl"], "marker": "/live_information/detail/"})
    central = sources.get("kawaii-lab-fc") or {}
    if central.get("newsUrl"):
        checks.append({"key": "kawaii-lab-fc:news", "url": central["newsUrl"], "marker": "/news/detail/"})
    for provider in ("pia", "eplus", "lawson"):
        for group, url in ((sources.get(provider) or {}).get("artistUrls") or {}).items():
            checks.append({"key": f"{provider}:{group}", "url": url, "marker": None})
    return checks


def fetch_check(url: str, marker: str | None = None) -> tuple[bool, str, int | None]:
    last_error = "unknown"
    source_host = host(url)
    is_playguide = any(source_host == known or source_host.endswith("." + known) for known in PLAYGUIDE_HOSTS)
    headers = PLAYGUIDE_HEADERS if is_playguide else {"User-Agent": USER_AGENT}
    timeout = LAWSON_HTTP_TIMEOUT if source_host == "l-tike.com" or source_host.endswith(".l-tike.com") else HTTP_TIMEOUT
    request_url = url.replace(LAWSON_CANONICAL_ORIGIN, LAWSON_FETCH_ORIGIN, 1)
    for attempt in range(HTTP_ATTEMPTS):
        try:
            response = requests.get(request_url, timeout=timeout, headers=headers)
            status = response.status_code
            if status in {401, 403}:
                # The server declined this request. Preserve the response
                # code and wait for a future audit, rather than immediately
                # repeating a refused request or calling it a broken link.
                return False, f"HTTP {status}: access unavailable", status
            if status == 429:
                # Retrying immediately increases load on a throttled provider.
                return False, "HTTP 429: rate limited", status
            if status in {404, 410}:
                return False, f"HTTP {status}: source link no longer available", status
            response.raise_for_status()
            text = response.text
            if len(text) < 300:
                return False, f"response too small ({len(text)} bytes)", status
            if marker and marker not in text:
                return False, f"expected marker {marker!r} missing", status
            return True, "ok", status
        except Exception as exc:  # pragma: no cover - network dependent
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt + 1 < HTTP_ATTEMPTS:
                time.sleep(0.4)
    return False, last_error, None


def run_source_checks(registry: dict, previous: dict, now: datetime) -> tuple[dict, list[str]]:
    specs = source_endpoints(registry)
    old_checks = previous.get("sourceChecks") if isinstance(previous.get("sourceChecks"), dict) else {}
    results: dict[str, dict] = {}
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        future_map = {pool.submit(fetch_check, spec["url"], spec.get("marker")): spec for spec in specs}
        for future in as_completed(future_map):
            spec = future_map[future]
            try:
                ok, message, status = future.result()
            except Exception as exc:  # defensive
                ok, message, status = False, f"{type(exc).__name__}: {exc}", None
            old = old_checks.get(spec["key"]) if isinstance(old_checks, dict) else {}
            old = old if isinstance(old, dict) else {}
            consecutive = 0 if ok else int(old.get("consecutiveFailures") or 0) + 1
            results[spec["key"]] = {
                "url": spec["url"],
                "ok": ok,
                "httpStatus": status,
                "message": message,
                "lastSuccessAt": now.isoformat(timespec="seconds") if ok else old.get("lastSuccessAt"),
                "consecutiveFailures": consecutive,
            }
            if not ok:
                failures.append(f"{spec['key']}: {message}")
    return dict(sorted(results.items())), sorted(failures)


def live_history_gaps(live: dict, history: dict, registry: dict) -> list[dict]:
    entries = [x for x in history.get("entries") or [] if isinstance(x, dict)]
    by_key: dict[tuple[str, str, str, str], list[dict]] = defaultdict(list)
    for item in entries:
        by_key[(clean(item.get("group")), clean(item.get("eventDate"))[:10], clean(item.get("ticketType")), clean(item.get("sourceKey")))].append(item)

    gaps: list[dict] = []
    for event in live.get("events") or []:
        if not isinstance(event, dict) or not is_ticket_row(event):
            continue
        source_url, source_key = direct_source(event, registry)
        if not source_url or not source_key:
            continue
        for day in event_dates(event):
            rows = by_key.get((clean(event.get("group")), day, clean(event.get("ticketType")), source_key), [])
            live_start = clean(event.get("applyStart"))
            live_end = clean(event.get("applyEnd"))
            matched = any(
                (not live_end or not clean(row.get("applyEnd")) or live_end == clean(row.get("applyEnd")))
                and (not live_start or not clean(row.get("applyStart")) or live_start == clean(row.get("applyStart")))
                for row in rows
            )
            if not matched:
                gaps.append({
                    "group": event.get("group"), "eventDate": day, "ticketType": event.get("ticketType"),
                    "sourceKey": source_key, "sourceUrl": source_url,
                    "applyStart": event.get("applyStart"), "applyEnd": event.get("applyEnd"),
                })
    return gaps


def flow_coverage(live: dict, history: dict, today: date) -> dict:
    by_group_day: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for item in history.get("entries") or []:
        if isinstance(item, dict) and item.get("flowEligible"):
            by_group_day[(clean(item.get("group")), clean(item.get("eventDate"))[:10])].append(item)

    no_history: list[dict] = []
    suspicious: list[dict] = []
    checked: set[tuple[str, str]] = set()
    for event in live.get("events") or []:
        if not isinstance(event, dict) or clean(event.get("eventScope")) != "kawaii-lab":
            continue
        if clean(event.get("eventCategory")) in SPECIAL_CATEGORIES:
            continue
        for day in event_dates(event):
            parsed = parse_day(day)
            if parsed and parsed < today:
                continue
            key = (clean(event.get("group")), day)
            if key in checked:
                continue
            checked.add(key)
            rows = by_group_day.get(key, [])
            if not rows:
                no_history.append({"group": key[0], "eventDate": day, "title": event.get("eventTitle") or event.get("title")})
                continue
            has_playguide = any(clean(x.get("sourceKey")) in PLAYGUIDE_KEYS or clean(x.get("ticketProvider")) in PLAYGUIDE_KEYS for x in rows)
            has_fc = any(
                clean(x.get("saleFamily")) in {"group-fc", "kawaii-lab-fc"}
                or any(word in clean(x.get("ticketType")).lower() for word in FC_WORDS)
                for x in rows
            )
            if has_playguide and not has_fc:
                suspicious.append({
                    "group": key[0], "eventDate": day,
                    "title": event.get("eventTitle") or event.get("title"), "knownHistoryRows": len(rows),
                })
    return {
        "eligibleFuturePerformancesChecked": len(checked),
        "noHistory": no_history,
        "suspiciousMissingFcBeforePlayguide": suspicious,
    }


def active_playguide_rows(live: dict, as_of: date | datetime) -> list[dict]:
    rows: list[dict] = []
    for event in live.get("events") or []:
        if not isinstance(event, dict) or not is_active(event, as_of):
            continue
        provider = clean(event.get("ticketProvider") or event.get("primarySource") or event.get("sourceType")).lower()
        if provider not in PLAYGUIDE_KEYS:
            continue
        rows.append({
            "provider": provider, "group": event.get("group"), "eventDate": clean(event.get("eventDate"))[:10],
            "ticketType": event.get("ticketType"), "applyEnd": event.get("applyEnd"), "url": event.get("url"),
            "sourceStale": bool(event.get("sourceStale")),
        })
    return rows


def audit_history_links(history: dict, today: date) -> tuple[list[dict], list[dict]]:
    """Verify each future-event URL once, prioritizing Pia's unexpired offers.

    Pia can rate-limit the audit runner. Use one lane for that host and pause
    it for this run on the first 429, without marking untested links broken.
    Other providers still get checked even if the Pia lane is paused.
    """
    urls: dict[str, tuple[tuple, dict]] = {}
    for item in history.get("entries") or []:
        if not isinstance(item, dict):
            continue
        event_day = parse_day(item.get("eventDate"))
        if event_day and event_day < today:
            continue
        url = clean(item.get("sourceUrl"))
        if not url:
            continue
        end = parse_day(item.get("applyEnd"))
        closed = ((end is not None and end < today)
                  or clean(item.get("applicationStatus")).lower() in {"ended", "closed", "sold_out", "sold-out"})
        order = (closed, event_day or date.max, url)
        if url not in urls or order < urls[url][0]:
            urls[url] = (order, {"sourceKey": item.get("sourceKey"), "eventDate": item.get("eventDate")})

    def verify(lane: list[str], stop_on_limit: bool) -> tuple[list[dict], list[dict]]:
        failures, limited = [], []
        for index, url in enumerate(lane):
            try:
                ok, message, status = fetch_check(url, None)
            except Exception as exc:
                ok, message, status = False, f"{type(exc).__name__}: {exc}", None
            if ok:
                continue
            evidence = {"url": url, "status": status, "error": message, **urls[url][1]}
            if status == 429:
                limited.append({**evidence, "notChecked": len(lane) - index - 1 if stop_on_limit else 0})
                if stop_on_limit:
                    break
            else:
                failures.append(evidence)
        return failures, limited

    pia = sorted((url for url in urls if host(url) == "t.pia.jp"), key=lambda url: urls[url][0])
    other = sorted(set(urls) - set(pia))
    failures, limited = [], []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        tasks = [pool.submit(verify, pia, True)] if pia else []
        tasks.extend(pool.submit(verify, [url], False) for url in other)
        for future in as_completed(tasks):
            found, throttled = future.result()
            failures.extend(found)
            limited.extend(throttled)
    return sorted(failures, key=lambda row: row["url"]), sorted(limited, key=lambda row: row["url"])


def build_report(*, deep_links: bool = False) -> dict:
    registry = load(REGISTRY_PATH)
    history = load(HISTORY_PATH, {"entries": []})
    live = load(LIVE_PATH, {"events": []})
    previous = load(DEFAULT_REPORT_PATH, {})
    now = datetime.now(JST)
    today = now.date()

    source_checks, source_failures = run_source_checks(registry, previous, now)
    diagnostics = live.get("ticketCollectorDiagnostics") if isinstance(live.get("ticketCollectorDiagnostics"), dict) else {}
    collector_failures = diagnostics.get("failures") if isinstance(diagnostics.get("failures"), list) else []
    pending_urls = diagnostics.get("pendingReviewUrls") if isinstance(diagnostics.get("pendingReviewUrls"), list) else []
    playguide_failures = live.get("playguideFailures") if isinstance(live.get("playguideFailures"), list) else []

    freshness_error = None
    collected_at = clean(diagnostics.get("collectedAt"))
    if collected_at:
        try:
            stamp = datetime.fromisoformat(collected_at)
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=JST)
            age = now - stamp.astimezone(JST)
            if age > timedelta(hours=2, minutes=30):
                freshness_error = f"official collector diagnostics are stale by {age}"
        except ValueError:
            freshness_error = f"invalid collectedAt: {collected_at!r}"
    else:
        freshness_error = "ticketCollectorDiagnostics.collectedAt is missing"

    candidate_counts = diagnostics.get("candidateCounts") if isinstance(diagnostics.get("candidateCounts"), dict) else {}
    previous_counts = previous.get("officialCandidateCounts") if isinstance(previous.get("officialCandidateCounts"), dict) else {}
    sudden_drops = []
    for group, old_value in previous_counts.items():
        if group not in candidate_counts:
            continue
        old_count = int(old_value or 0)
        new_count = int(candidate_counts.get(group) or 0)
        if old_count >= 4 and new_count <= max(1, old_count // 4):
            sudden_drops.append({"source": group, "previous": old_count, "current": new_count})

    history_entries = len(history.get("entries") or [])
    previous_history_entries = int(previous.get("historyEntries") or 0)
    history_decreased = previous_history_entries > 0 and history_entries < previous_history_entries
    archive_gaps = live_history_gaps(live, history, registry)
    flow = flow_coverage(live, history, today)
    active_rows = active_playguide_rows(live, now)
    stale_active_pia = [row for row in active_rows if row["provider"] == "pia" and row.get("sourceStale")]
    active_counts = Counter(f"{x['provider']}:{x['group']}" for x in active_rows)
    link_failures, rate_limits = audit_history_links(history, today) if deep_links else ([], [])
    deferred_links = sum(row["notChecked"] for row in rate_limits)

    errors: list[str] = []
    warnings: list[str] = []

    # Source reachability is a hard failure only after two consecutive audits; the first miss is treated as transient.
    hard_source_failures = [key for key, row in source_checks.items() if not row["ok"] and int(row.get("consecutiveFailures") or 0) >= 2]
    transient_source_failures = [key for key, row in source_checks.items() if not row["ok"] and int(row.get("consecutiveFailures") or 0) < 2]
    if hard_source_failures:
        errors.append(f"{len(hard_source_failures)} source endpoint(s) failed at least twice consecutively")
    if transient_source_failures:
        warnings.append(f"{len(transient_source_failures)} source endpoint(s) failed this audit for the first time")
    if freshness_error:
        errors.append(freshness_error)
    if collector_failures:
        errors.append(f"official collector reported {len(collector_failures)} failure(s)")
    if playguide_failures:
        errors.append(f"playguide collector reported {len(playguide_failures)} failure(s)")
    if history_decreased:
        errors.append(f"append-only history shrank from {previous_history_entries} to {history_entries}")
    if archive_gaps:
        errors.append(f"{len(archive_gaps)} current direct-source ticket row(s) are missing from permanent history")

    if sudden_drops:
        warnings.append(f"{len(sudden_drops)} official candidate count(s) dropped abruptly")
    if pending_urls:
        warnings.append(f"{len(pending_urls)} official ticket article(s) still require safe performance mapping")
    if stale_active_pia:
        warnings.append(f"{len(stale_active_pia)} active Pia row(s) were retained after a scrape miss")
    # noHistory is informational: a newly announced show may legitimately have no ticket sale yet.
    if flow["suspiciousMissingFcBeforePlayguide"]:
        warnings.append(f"{len(flow['suspiciousMissingFcBeforePlayguide'])} hosted performance(s) have playguide history but no verified FC phase")
    if link_failures:
        warnings.append(f"{len(link_failures)} future-history source link(s) failed deep verification")

    if rate_limits:
        warnings.append(
            f"{len(rate_limits)} future-history source check(s) returned HTTP 429; "
            f"{deferred_links} further link(s) deferred"
        )

    status = "degraded" if errors else "attention" if warnings else "healthy"
    safe_for_flow = (
        status == "healthy"
        and not flow["noHistory"]
        and not flow["suspiciousMissingFcBeforePlayguide"]
        and not pending_urls
    )

    return {
        "version": 2,
        "checkedAt": now.isoformat(timespec="seconds"),
        "status": status,
        "safeForTicketFlowPublication": safe_for_flow,
        "historyEntries": history_entries,
        "historyNeverShrank": not history_decreased,
        "officialNewsPagesPerSource": diagnostics.get("newsPagesScannedPerOfficialSource"),
        "officialCandidateCounts": candidate_counts,
        "officialCollectorPendingReviewCount": len(pending_urls),
        "officialCollectorPendingReviewUrls": pending_urls[:100],
        "officialCollectorFailures": collector_failures[:50],
        "playguideFailures": playguide_failures[:50],
        "sourceChecks": source_checks,
        "sourceFailureCount": len(source_failures),
        "hardSourceFailureCount": len(hard_source_failures),
        "suddenCandidateDrops": sudden_drops,
        "currentActivePlayguideRows": len(active_rows),
        "activePlayguideRowsBySource": dict(sorted(active_counts.items())),
        "staleActivePiaRows": stale_active_pia[:50],
        "currentRowsMissingFromHistory": archive_gaps[:100],
        "currentRowsMissingFromHistoryCount": len(archive_gaps),
        "flowCoverage": flow,
        "deepLinkAuditRan": deep_links,
        "deepLinkFailures": link_failures[:100],
        "deepLinkFailureCount": len(link_failures),
        "deepLinkRateLimits": rate_limits[:100],
        "deepLinkRateLimitCount": len(rate_limits),
        "deepLinkDeferredCount": deferred_links,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit ticket source continuity, archive completeness and flow readiness.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--no-fail", action="store_true", help="Write the health state without failing the step.")
    parser.add_argument("--deep-links", action="store_true", help="Re-open future history source URLs, deferring checks when rate limited.")
    parser.add_argument("--verify-report", action="store_true", help="Fail only when the saved report is degraded. Attention still blocks flow publication.")
    args = parser.parse_args()

    if args.verify_report:
        report = load(args.report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2 if report.get("status") == "degraded" else 0

    report = build_report(deep_links=args.deep_links)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.no_fail:
        return 0
    return 2 if report.get("status") == "degraded" else 0


if __name__ == "__main__":
    raise SystemExit(main())
