#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

DATA_PATH = Path("data/live-events.json")
JST = ZoneInfo("Asia/Tokyo")

LAWSON_ARTIST_URLS = {
    "FRUITS ZIPPER": "https://l-tike.com/artist/000000000899959/",
    "CANDY TUNE": "https://l-tike.com/artist/000000000928029/",
    "SWEET STEADY": "https://l-tike.com/artist/000000000956758/",
    "CUTIE STREET": "https://l-tike.com/artist/000000000973775/",
    "MORE STAR": "https://l-tike.com/artist/000000001014114/",
}
LAWSON_SEARCH_HEADERS = {
    # Use ordinary browser negotiation headers for Lawson's canonical public
    # artist/detail pages. Source identity remains explicit in emitted rows.
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.8,en;q=0.7",
    "Referer": "https://l-tike.com/",
}
LAWSON_TIMEOUT = (10, 30)
LAWSON_ATTEMPTS = 2
LAWSON_CANONICAL_ORIGIN = "https://l-tike.com/"
LAWSON_FETCH_ORIGIN = "https://cdn.l-tike.com/"

EPLUS_ARTIST_URLS = {
    "FRUITS ZIPPER": "https://eplus.jp/sf/word/0000152889",
    "CANDY TUNE": "https://eplus.jp/sf/word/0000157138",
    "SWEET STEADY": "https://eplus.jp/sf/word/0000163600",
    "CUTIE STREET": "https://eplus.jp/sf/word/0000166546",
    "MORE STAR": "https://eplus.jp/sf/word/0000173782",
}
GROUPS = tuple(EPLUS_ARTIST_URLS)
WINDOW_RE = re.compile(
    r"(20\d{2})/(\d{1,2})/(\d{1,2})(?:\([^)]*\))?\s*(\d{1,2}):(\d{2})"
    r"\s*[～〜~-]\s*"
    r"(20\d{2})/(\d{1,2})/(\d{1,2})(?:\([^)]*\))?\s*(\d{1,2}):(\d{2})"
)
DAY_RE = re.compile(r"(20\d{2})/\s*(\d{1,2})/(\d{1,2})")
EPLUS_ROOT_RE = re.compile(r"(https?://eplus\.jp)?(/sf/detail/\d+)")


def norm(value: object) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(value or ""))).strip()


def stable_id(*parts: object) -> str:
    raw = "\x1f".join(str(value or "") for value in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def iso_day(value: str) -> str | None:
    match = DAY_RE.search(norm(value))
    if not match:
        return None
    year, month, day = map(int, match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def iso_window(value: str) -> tuple[str | None, str | None]:
    match = WINDOW_RE.search(norm(value))
    if not match:
        return None, None
    values = [int(x) for x in match.groups()]
    try:
        start = datetime(*values[:5]).strftime("%Y-%m-%dT%H:%M")
        end = datetime(*values[5:]).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return None, None
    return start, end


def clean_venue(value: object) -> str:
    text = norm(value)
    return re.sub(r"[（(](?:北海道|東京都|京都府|大阪府|.{2,3}県)[）)]$", "", text).strip()


def time_from_text(value: object, label: str) -> str | None:
    match = re.search(rf"{label}\s*[:：]\s*(\d{{1,2}}):(\d{{2}})", norm(value))
    return f"{int(match.group(1)):02d}:{match.group(2)}" if match else None


def is_current_window(end: str | None, today: date) -> bool:
    if not end:
        return False
    try:
        return date.fromisoformat(end[:10]) >= today
    except ValueError:
        return False


def event_record(
    *, provider: str, group: str, title: str, ticket_type: str,
    apply_start: str, apply_end: str, event_date: str, venue: str,
    url: str, open_time: str | None = None, start_time: str | None = None,
) -> dict:
    return {
        "id": stable_id(provider, group, title, ticket_type, apply_start, apply_end, event_date, venue, url),
        "group": group,
        "title": title or f"{group} 公演",
        "ticketType": ticket_type or "一般受付",
        "ticketProvider": provider,
        "applyStart": apply_start,
        "applyEnd": apply_end,
        "resultDate": None,
        "paymentEnd": None,
        "eventDate": event_date,
        "venue": venue or None,
        "openTime": open_time,
        "startTime": start_time,
        "url": url,
        "urls": [url],
        "sourceType": provider,
        "primarySource": provider,
        "sourceCandidates": [provider],
        "applicationStatus": "open",
        "applicationWindowVerified": True,
        "deadlineVerified": True,
        "applicationDisplayMode": "band",
        "applicationWindowSource": url,
        "deadlineSource": url,
    }


def jsonld_performances(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    result = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            value = json.loads(script.string or script.get_text() or "null")
        except (TypeError, json.JSONDecodeError):
            continue
        values = value if isinstance(value, list) else [value]
        for item in values:
            if not isinstance(item, dict) or item.get("@type") != "Event" or not item.get("url"):
                continue
            start = str(item.get("startDate") or "")
            day = start[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", start) else None
            location = item.get("location") if isinstance(item.get("location"), dict) else {}
            result.append({
                "url": str(item["url"]),
                "day": day,
                "venue": clean_venue(location.get("name")),
                "startTime": start[11:16] if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}.*", start) else None,
            })
    return result


def eplus_performance_links(session: requests.Session, artist_html: str) -> list[dict]:
    soup = BeautifulSoup(artist_html, "html.parser")
    found: dict[str, dict] = {}
    roots = set()
    for anchor in soup.select("a.ticket-item--kouen[href]"):
        detail_url = urljoin("https://eplus.jp", str(anchor.get("href") or ""))
        day = iso_day(anchor.get_text(" ", strip=True))
        venue_node = anchor.select_one(".ticket-item__venue")
        time_node = anchor.select_one(".ticket-item__text")
        time_text = time_node.get_text(" ", strip=True) if time_node else ""
        found[detail_url] = {
            "url": detail_url,
            "day": day,
            "venue": clean_venue(venue_node.get_text(" ", strip=True) if venue_node else ""),
            "openTime": time_from_text(time_text, "開場"),
            "startTime": time_from_text(time_text, "開演"),
        }
        root_match = EPLUS_ROOT_RE.search(detail_url)
        if root_match:
            roots.add("https://eplus.jp" + root_match.group(2))
    for root_url in sorted(roots):
        response = session.get(root_url, timeout=20)
        try:
            response.raise_for_status()
        except requests.HTTPError as exc:
            # One transient failure at the shared event root otherwise loses
            # the entire artist pass. Leave rate limits and explicit backoff
            # for the next scheduled collection; never mask a second failure.
            if (exc.response is None or exc.response.status_code != 503
                    or "Retry-After" in exc.response.headers):
                raise
            time.sleep(2)
            response = session.get(root_url, timeout=20)
            response.raise_for_status()
        # A single eplus event root can contain performances with different
        # line-ups.  The artist page is the authority for which dates belong
        # to this artist; expanding every JSON-LD sibling can otherwise attach
        # a different day's performance to the artist (for example the two-day
        # disaster-relief concert at Budokan).
        visible_days = {
            str(row.get("day"))
            for row in found.values()
            if row.get("day") and EPLUS_ROOT_RE.search(str(row.get("url") or ""))
            and ("https://eplus.jp" + EPLUS_ROOT_RE.search(str(row.get("url") or "")).group(2)) == root_url
        }
        for row in jsonld_performances(response.text):
            if visible_days and row.get("day") not in visible_days:
                continue
            found.setdefault(row["url"], row)
    return list(found.values())


def collect_eplus(session: requests.Session, group: str, today: date) -> list[dict]:
    response = session.get(EPLUS_ARTIST_URLS[group], timeout=25)
    response.raise_for_status()
    results: list[dict] = []
    for performance in eplus_performance_links(session, response.text):
        day = performance.get("day")
        if not day or date.fromisoformat(day) < today:
            continue
        detail_url = str(performance["url"])
        venue = str(performance.get("venue") or "")
        detail = session.get(detail_url, timeout=20)
        detail.raise_for_status()
        detail_soup = BeautifulSoup(detail.text, "html.parser")
        meta = detail_soup.select_one('meta[property="og:title"]')
        page_title = norm(meta.get("content") if meta else group)
        page_title = re.sub(r"のチケット情報.*$", "", page_title).strip() or group
        for block in detail_soup.select(".block-ticket"):
            text = norm(block.get_text(" ", strip=True))
            apply_start, apply_end = iso_window(text)
            if not (apply_start and apply_end):
                continue
            status = norm((block.select_one(".ticket-status") or block).get_text(" ", strip=True))
            title_node = block.select_one(".block-ticket__title")
            ticket_type = norm(title_node.get_text(" ", strip=True) if title_node else "イープラス受付")
            event = event_record(
                provider="eplus", group=group, title=page_title, ticket_type=ticket_type,
                apply_start=apply_start, apply_end=apply_end, event_date=day, venue=venue,
                url=detail_url, open_time=performance.get("openTime"), start_time=performance.get("startTime"),
            )
            event["applicationStatus"] = reception_status(status, apply_end, today)
            results.append(event)
    return results


def previous_schedule(item) -> tuple[str | None, str]:
    node = item.find_previous("dl", class_="ResultBox__informations")
    if not node:
        return None, ""
    parent = item.find_parent(class_="ResultBox")
    if parent is None or node.find_parent(class_="ResultBox") is not parent:
        return None, ""
    text = norm(node.get_text(" ", strip=True))
    day_match = re.search(r"公演日[:：]?\s*(20\d{2}/\d{1,2}/\d{1,2})", text)
    venue_match = re.search(r"会場[:：]?\s*(.+)$", text)
    return (iso_day(day_match.group(1)) if day_match else None, clean_venue(venue_match.group(1)) if venue_match else "")


def reception_status(text: str, end: str, today: date) -> str:
    if re.search(r"予定枚数終了|完売|SOLD\s*OUT", text, re.I):
        return "sold_out"
    if "受付終了" in text or not is_current_window(end, today):
        return "ended"
    return "open"


def _lawson_artist_event_date(anchor_text: str, apply_end: str) -> str | None:
    """Infer the full performance date from Lawson's artist-list month/day.

    Artist pages omit the year in their compact ticket rows, while every linked
    order page gives a year-qualified reception deadline.  A performance cannot
    precede its own application deadline, so use that year and roll forward one
    year only when the month/day would otherwise be earlier than the deadline.
    """
    match = re.search(r"(?<!\d)(\d{1,2})\.(\d{2})(?!\d)", norm(anchor_text))
    if not match:
        return None
    try:
        end_day = date.fromisoformat(str(apply_end)[:10])
        event_day = date(end_day.year, int(match.group(1)), int(match.group(2)))
        if event_day < end_day:
            event_day = date(end_day.year + 1, event_day.month, event_day.day)
        return event_day.isoformat()
    except ValueError:
        return None


def _lawson_artist_venue(anchor_text: str) -> str:
    """Extract the venue from the compact artist-page ticket row."""
    text = norm(anchor_text)
    date_match = re.search(r"(?<!\d)\d{1,2}\.\d{2}(?!\d)", text)
    if date_match:
        text = text[date_match.end():].strip()
    text = re.sub(r"^[月火水木金土日]+曜日\s*", "", text)
    text = re.sub(r"^(?:北海道|東京都|京都府|大阪府|.{2,3}県)\s*", "", text)
    # Ticket labels and state are rendered after the venue.
    text = re.split(
        r"\s+(?:一般発売|プレリク|抽選|先着|受付中|発売中|本日発売|予定枚数終了|受付終了)\b",
        text,
        maxsplit=1,
    )[0]
    return clean_venue(text)


def _lawson_artist_ticket_type(anchor_text: str) -> str:
    text = norm(anchor_text)
    if "一般発売" in text:
        return "一般発売"
    if "プレリク" in text:
        return "プレリク"
    if "抽選" in text:
        return "抽選受付"
    if "先着" in text:
        return "先着受付"
    return "ローチケ受付"


def _lawson_admission_band_row(value: object) -> bool:
    """Reject museum admission bands that are not physical performances.

    Lawson artist pages expose each date-range inventory band (for example
    ``12.19 ~ 12.29 ... ★一般発売:12/19~29 入場分``) or a two-day band separated by ・
    through the same order anchors as concerts.  The leading date is the first admission date for a
    ticket batch, not a performance date, and the text following it is not a
    venue.  Publishing those anchors creates duplicate exhibitions and can
    roll the inferred year forward on later batches.
    """
    text = norm(value)
    return bool(
        "入場分" in text
        and re.search(r"\d{1,2}\.\d{2}\s*(?:[月火水木金土日]曜日\s*)?[～〜~・-]\s*\d{1,2}\.\d{2}", text)
        and re.search(r"★(?:一般発売|当日券)[:：]", text)
    )


def _malformed_lawson_admission_event(event: dict) -> bool:
    """Identify admission-band rows emitted by older collector versions."""
    provider = str(event.get("ticketProvider") or event.get("sourceType") or "").lower()
    venue = norm(event.get("venue"))
    return provider == "lawson" and "入場分" in venue and venue.startswith(("~", "・"))


def _lawson_get(session: requests.Session, url: str):
    """Fetch a public Lawson page with one bounded retry for a slow edge."""
    fetch_url = url.replace(LAWSON_CANONICAL_ORIGIN, LAWSON_FETCH_ORIGIN, 1)
    for attempt in range(LAWSON_ATTEMPTS):
        try:
            response = session.get(
                fetch_url,
                headers=LAWSON_SEARCH_HEADERS,
                timeout=LAWSON_TIMEOUT,
            )
            response.raise_for_status()
            return response
        except requests.exceptions.ReadTimeout:
            if attempt + 1 >= LAWSON_ATTEMPTS:
                raise
            time.sleep(0.75)
    raise AssertionError("unreachable")


def _lawson_result_at(detail_text: str, apply_end: str, event_date: str) -> tuple[str, str] | None:
    """Read only the labeled result on a single-round Lawson order page."""
    if detail_text.count("抽選結果発表日時") != 1 or len(WINDOW_RE.findall(detail_text)) != 1:
        return None
    match = re.search(
        r"抽選結果発表日時\s*:\s*(20\d{2})/(\d{1,2})/(\d{1,2})(?:\([^)]*\))?"
        r"\s*(\d{1,2}):(\d{2})(頃)?(?=\s|$)", detail_text,
    )
    if not match:
        return None
    try:
        stamp = datetime(*map(int, match.groups()[:5])).isoformat(timespec="minutes")
    except ValueError:
        return None
    if stamp <= apply_end or stamp[:10] > event_date:
        return None
    return stamp, stamp[11:] + (match[6] or "")


def collect_lawson(session: requests.Session, group: str, today: date) -> list[dict]:
    """Collect Lawson tickets from the group's canonical artist page.

    Lawson's keyword-search endpoint has persistently timed out from GitHub
    Actions runners even though the public site is healthy.  The canonical
    artist pages are a more precise first-party discovery surface and expose
    direct order links, dates, venues and sale states without keyword matching.
    """
    artist_url = LAWSON_ARTIST_URLS[group]
    response = _lawson_get(session, artist_url)
    soup = BeautifulSoup(response.text, "html.parser")
    results: list[dict] = []
    seen_urls: set[str] = set()

    for anchor in soup.select('a[href*="/order/"]'):
        anchor_text = norm(anchor.get_text(" ", strip=True))
        if not anchor_text or "受付終了" in anchor_text or _lawson_admission_band_row(anchor_text):
            continue
        detail_url = urljoin("https://l-tike.com", str(anchor.get("href") or ""))
        if not detail_url or detail_url in seen_urls:
            continue
        seen_urls.add(detail_url)

        detail = _lawson_get(session, detail_url)
        detail_text = norm(BeautifulSoup(detail.text, "html.parser").get_text(" ", strip=True))
        apply_start, apply_end = iso_window(detail_text)
        if not (apply_start and apply_end):
            continue

        event_date = _lawson_artist_event_date(anchor_text, apply_end)
        if not event_date or date.fromisoformat(event_date) < today:
            continue

        heading = anchor.find_previous(["h2", "h3"])
        title = norm(heading.get_text(" ", strip=True) if heading else group) or group
        venue = _lawson_artist_venue(anchor_text)
        ticket_type = _lawson_artist_ticket_type(anchor_text)
        event = event_record(
            provider="lawson",
            group=group,
            title=title,
            ticket_type=ticket_type,
            apply_start=apply_start,
            apply_end=apply_end,
            event_date=event_date,
            venue=venue,
            url=detail_url,
        )
        # Lottery order links have their own result timestamp, unlike the
        # general sale or the artist index. Never infer a payment deadline.
        if re.search(r"[?&]gEntryMthd=03(?:&|$)", detail_url):
            result = _lawson_result_at(detail_text, apply_end, event_date)
            if result:
                event.update(resultDate=result[0], resultDateSource=detail_url,
                             resultDeliveryNotice=result[1])
        event["applicationStatus"] = reception_status(
            anchor_text + " " + detail_text,
            apply_end,
            today,
        )
        results.append(event)
    return results


def dedupe(events: list[dict]) -> list[dict]:
    result: list[dict] = []
    seen: set[tuple] = set()
    for event in events:
        key = (
            event.get("ticketProvider"), event.get("group"), event.get("eventDate"), event.get("venue"),
            event.get("ticketType"), event.get("applyStart"), event.get("applyEnd"), event.get("url"),
        )
        if key not in seen:
            seen.add(key)
            result.append(event)
    return result


def identity(event: dict) -> tuple[str, str, str, str]:
    return (
        str(event.get("ticketProvider") or event.get("sourceType") or "").lower(),
        str(event.get("group") or ""), str(event.get("eventDate") or "")[:10], str(event.get("url") or ""),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh Lawson Ticket and eplus public application windows")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    payload = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    existing = [dict(item) for item in payload.get("events", []) if isinstance(item, dict)]
    now = datetime.now(JST)
    today = now.date()
    observed_at = now.isoformat(timespec="seconds")
    session = requests.Session()
    session.headers.update({"User-Agent": "KeioKawaiiLabCalendarBot/1.6 (+https://keio-kawaiilab.github.io/keio-kawaii-lab/)"})

    fresh: list[dict] = []
    refreshed: set[tuple[str, str]] = set()
    failures: list[str] = []
    fresh_counts: Counter[str] = Counter()
    for group in GROUPS:
        for provider, collector in (("eplus", collect_eplus), ("lawson", collect_lawson)):
            try:
                rows = collector(session, group, today)
                for row in rows:
                    row["sourceObservedAt"] = observed_at
                    row["sourceStale"] = False
                    row.pop("sourceStaleSince", None)
                fresh.extend(rows)
                fresh_counts[f"{provider}:{group}"] = len(rows)
                refreshed.add((provider, group))
            except Exception as exc:
                failures.append(f"{provider}/{group}: {type(exc).__name__}: {exc}")

    fresh = dedupe(fresh)
    if args.check:
        if not refreshed:
            raise SystemExit("All playguide sources failed: " + "; ".join(failures))
        if failures:
            print("Playguide source warnings: " + "; ".join(failures), file=sys.stderr)
        print(json.dumps({
            "status": "ok", "activeWindows": len(fresh), "freshCounts": dict(sorted(fresh_counts.items())),
            "refreshedSources": [f"{p}:{g}" for p, g in sorted(refreshed)], "failures": failures,
        }, ensure_ascii=False, indent=2))
        return 0

    fresh_identity = {identity(event) for event in fresh}
    retained: list[dict] = []
    still_active_missing: list[dict] = []
    expired_pruned = 0
    for event in existing:
        provider = str(event.get("ticketProvider") or event.get("sourceType") or "").lower()
        group = str(event.get("group") or "")
        if provider not in {"eplus", "lawson"}:
            retained.append(event)
            continue
        if (provider, group) not in refreshed:
            # Network/source failure: fail safe and keep the previous observation unchanged.
            retained.append(event)
            continue
        if _malformed_lawson_admission_event(event):
            # The source was refreshed successfully and this row is a ticket
            # inventory band misparsed by an older collector, not a missing
            # active performance.  Do not retain it as a stale fallback.
            expired_pruned += 1
            continue
        if identity(event) in fresh_identity:
            # Current observation replaces every older window on the same provider/detail/performance.
            continue
        if is_current_window(str(event.get("applyEnd") or ""), today):
            # The page was reachable but a still-active known reception disappeared. Keep it only as
            # a safety fallback and flag it so the integrity audit can block flow publication.
            event["sourceStale"] = True
            event.setdefault("sourceStaleSince", observed_at)
            retained.append(event)
            still_active_missing.append({
                "provider": provider, "group": group, "eventDate": event.get("eventDate"),
                "ticketType": event.get("ticketType"), "applyEnd": event.get("applyEnd"), "url": event.get("url"),
            })
        else:
            # A successfully refreshed source no longer shows an ended reception: remove it from the
            # current UI dataset. The append-only ticket-history.json keeps the permanent record.
            expired_pruned += 1

    payload["events"] = retained + fresh
    payload["updatedAt"] = observed_at
    payload["playguideFailures"] = failures
    payload["playguideDiagnostics"] = {
        "collectedAt": observed_at,
        "freshCounts": dict(sorted(fresh_counts.items())),
        "refreshedSources": [f"{p}:{g}" for p, g in sorted(refreshed)],
        "failureCount": len(failures),
        "failures": failures,
        "stillActiveMissingCount": len(still_active_missing),
        "stillActiveMissing": still_active_missing,
        "expiredRowsPruned": expired_pruned,
    }
    DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload["playguideDiagnostics"], ensure_ascii=False, indent=2))
    print(f"Refreshed playguides: {len(fresh)} active windows; pruned {expired_pruned} ended rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
