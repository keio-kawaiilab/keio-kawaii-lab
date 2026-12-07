#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from performance_entities import build_public_events
import update_promoter_birthday_events as promoter

DATA_PATH = Path("data/live-events.json")
JST = timezone(timedelta(hours=9))

GENERAL_RE = re.compile(r"一般(?:発売|販売)")
SOLD_OUT_RE = re.compile(r"SOLD\s*OUT|予定枚数終了|完売", re.I)
DATE_TIME_PATTERNS = (
    re.compile(
        r"(?P<m>\d{1,2})\s*/\s*(?P<d>\d{1,2})"
        r"(?:\s*[（(][^）)]*[）)])?\s*"
        r"(?P<h>\d{1,2})\s*[:：]\s*(?P<min>\d{2})"
    ),
    re.compile(
        r"(?P<m>\d{1,2})\s*月\s*(?P<d>\d{1,2})\s*日?"
        r"(?:\s*[（(][^）)]*[）)])?\s*"
        r"(?P<h>\d{1,2})\s*[:：]\s*(?P<min>\d{2})"
    ),
)
PROVIDER_HOSTS = {
    "t.pia.jp": "pia",
    "eplus.jp": "eplus",
    "l-tike.com": "lawson",
}


def normalize(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def stable_id(*values: object) -> str:
    raw = "\x1f".join(str(value or "") for value in values)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def canonical_url(value: object) -> str:
    return str(value or "").strip().split("#", 1)[0]


def is_provider_help_url(value: object) -> bool:
    url = canonical_url(value)
    if not url:
        return False
    path = (urlparse(url).path or "").lower()
    return any(marker in path for marker in ("/help", "/guide", "/faq", "/contact", "/info/"))


def pid_values(node) -> set[str]:
    values: set[str] = set()
    try:
        anchors = node.find_all("a", href=True)
    except AttributeError:
        return values
    for anchor in anchors:
        href = str(anchor.get("href") or "")
        for match in promoter.PID_RE.finditer(href):
            values.add(match.group(1))
    return values


def candidate_context(anchor) -> str:
    own = normalize(anchor.get_text(" ", strip=True))
    node = anchor
    best = own
    for _ in range(6):
        node = getattr(node, "parent", None)
        if node is None:
            break
        pids = pid_values(node)
        if len(pids) > 1:
            break
        text = normalize(node.get_text(" ", strip=True))
        if len(text) > 1800:
            break
        best = text
        if promoter.BIRTHDAY_RE.search(text) and promoter.group_from_text(text):
            return text
    return best


def discover_birthday_candidates(html: str, base_url: str = promoter.BASE_URL) -> list[promoter.Candidate]:
    """Strict local-card matcher used by tests and when a template exposes cards."""
    soup = BeautifulSoup(html, "html.parser")
    found: dict[str, promoter.Candidate] = {}
    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href") or "")
        match = promoter.PID_RE.search(href)
        if not match:
            continue
        context = candidate_context(anchor)
        if not promoter.BIRTHDAY_RE.search(context):
            continue
        if not promoter.group_from_text(context):
            continue
        pid = match.group(1)
        url = promoter.canonical_detail_url(pid, base_url)
        found[url] = promoter.Candidate(url=url, context=context)
    return list(found.values())


def sale_year(event_day: str, month: int, day: int) -> int | None:
    try:
        event_date = date.fromisoformat(str(event_day)[:10])
        candidate = date(event_date.year, month, day)
    except ValueError:
        return None
    if candidate > event_date:
        candidate = date(event_date.year - 1, month, day)
    return candidate.year


def parse_sale_start(segment: str, event_day: str) -> str | None:
    for pattern in DATE_TIME_PATTERNS:
        match = pattern.search(segment)
        if not match:
            continue
        month = int(match.group("m"))
        day = int(match.group("d"))
        hour = int(match.group("h"))
        minute = int(match.group("min"))
        year = sale_year(event_day, month, day)
        if year is None:
            return None
        try:
            value = datetime(year, month, day, hour, minute)
        except ValueError:
            return None
        return value.strftime("%Y-%m-%dT%H:%M")
    return None


def provider_links(soup: BeautifulSoup, base_url: str) -> list[str]:
    values: list[str] = []
    for anchor in soup.find_all("a", href=True):
        href = canonical_url(urljoin(base_url, str(anchor.get("href") or "")))
        try:
            host = (urlparse(href).hostname or "").lower()
        except ValueError:
            continue
        if host not in PROVIDER_HOSTS:
            continue
        if is_provider_help_url(href):
            continue
        if href not in values:
            values.append(href)
    return values


def provider_name(links: list[str]) -> str:
    for link in links:
        try:
            host = (urlparse(link).hostname or "").lower()
        except ValueError:
            continue
        if host in PROVIDER_HOSTS:
            return PROVIDER_HOSTS[host]
    return "promoter"


def extract_general_sale(soup: BeautifulSoup, event_day: str, source_url: str) -> dict | None:
    text = normalize(soup.get_text(" ", strip=True))
    # Ignore navigation labels and ticket prices outside the sale section.
    if "発売情報" in text:
        text = text.split("発売情報", 1)[1].split("券種・料金", 1)[0]
    match = GENERAL_RE.search(text)
    if not match:
        return None
    # Start after the explicit sale label so the performance date shown near the
    # top of the page cannot become a ticket-sale date by accident.
    segment = text[match.start():match.start() + 600]
    start = parse_sale_start(segment, event_day)
    if not start:
        return None
    links = provider_links(soup, source_url)
    sold_out = bool(SOLD_OUT_RE.search(segment))
    return {
        "applyStart": start,
        "soldOutObserved": sold_out,
        "applicationStatus": "sold_out" if sold_out else "observed",
        "ticketProvider": provider_name(links),
        "providerLinks": links,
    }


def discover_group_candidates(session: requests.Session) -> tuple[list[promoter.Candidate], list[dict]]:
    """Discover HOT STUFF detail PIDs using five group-specific searches.

    Search pages are much cheaper than crawling every HOT STUFF event for twelve
    months. We intentionally allow a broad set of PIDs here; parse_detail() below
    is the authoritative birthday/group filter before anything can be published.
    """
    found: dict[str, promoter.Candidate] = {}
    failures: list[dict] = []
    for group in promoter.GROUPS:
        try:
            response = session.get(
                f"{promoter.BASE_URL}/search/",
                params={"d": "", "key": group, "mth": "", "y": ""},
                timeout=25,
            )
            response.raise_for_status()
            for candidate in promoter.discover_candidates(response.text):
                found[candidate.url] = candidate
        except Exception as exc:
            failures.append({
                "stage": "group-search",
                "group": group,
                "error": f"{type(exc).__name__}: {exc}",
            })
    return list(found.values()), failures


def parse_known_performance(html: str, known_events: list[dict], today: date) -> dict | None:
    """Match a promoter detail to an existing show, including ordinary tours.

    Related-show links cannot supply a different group's identity or time.
    A match requires group, date, start time and venue together.
    """
    soup = BeautifulSoup(html, "html.parser")
    scope = promoter.performance_scope(soup)
    text = normalize(unicodedata.normalize("NFKC", scope.get_text(" ", strip=True)))
    identity_scope = soup.select_one(".detail_r478") or soup
    identity_text = normalize(unicodedata.normalize("NFKC", identity_scope.get_text(" ", strip=True)))
    day_match = promoter.DATE_RE.search(text)
    start = promoter.first_match(promoter.START_RE, text)
    if not day_match or not start:
        return None
    day = date(*(int(v) for v in day_match.groups())).isoformat()
    if day < today.isoformat():
        return None
    def venue_key(value):
        value = unicodedata.normalize("NFKC", str(value or ""))
        value = re.sub(r"^(?:東京都|北海道|京都府|大阪府|.{2,3}県)\s*", "", value)
        return re.sub(r"[\s()（）]", "", value).casefold()
    venues = [venue_key(a.get_text(" ", strip=True)) for a in scope.find_all("a", href=True)
              if "venue/detail.php" in str(a.get("href"))]
    matches = [e for e in known_events if e.get("entityType") == "performance"
               and e.get("group") in promoter.GROUPS and e["group"] in identity_text
               and e.get("eventDate") == day and e.get("startTime") == start
               and venue_key(e.get("venue")) in venues[:1]]
    return deepcopy(matches[0]) if len(matches) == 1 else None


def collect(session: requests.Session, today: date, known_events=None) -> tuple[list[dict], list[dict]]:
    candidates, failures = discover_group_candidates(session)
    rows: list[dict] = []

    for candidate in candidates:
        source_url = canonical_url(candidate.url)
        try:
            response = session.get(source_url, timeout=25)
            response.raise_for_status()
            event = parse_known_performance(response.text, known_events or [], today)
            if event is None:
                event = promoter.parse_detail(source_url, response.text, today)
            if not event:
                continue
            event_day = str(event.get("eventDate") or "")[:10]
            soup = BeautifulSoup(response.text, "html.parser")
            sale = extract_general_sale(soup, event_day, source_url)
            if not sale:
                continue
            # Re-observe existing offers too: matching starts do not prove that
            # availability is unchanged (a sale can now be sold out).
        except Exception as exc:
            failures.append({
                "stage": "general-sale-detail",
                "url": source_url,
                "error": f"{type(exc).__name__}: {exc}",
            })
            continue

        title = normalize(event.get("eventTitle") or event.get("title"))
        provider_links_list = sale["providerLinks"]
        rows.append({
            "id": stable_id(
                "promoter-general-sale",
                event.get("group"),
                event_day,
                event.get("startTime"),
                sale["applyStart"],
                source_url,
            ),
            "group": event.get("group"),
            "title": title,
            "eventTitle": title,
            "displayTitle": title,
            "eventCategory": event.get("eventCategory") or "solo-live",
            "ticketType": "一般発売",
            "ticketProvider": sale["ticketProvider"],
            "applyStart": sale["applyStart"],
            "applyEnd": None,
            "resultDate": None,
            "paymentEnd": None,
            "applicationStatus": sale["applicationStatus"],
            "applicationDisplayMode": "offers",
            "applicationWindowVerified": True,
            "applicationWindowSource": source_url,
            "eventDate": event_day,
            "venue": event.get("venue"),
            "openTime": event.get("openTime"),
            "startTime": event.get("startTime"),
            "url": source_url,
            "urls": list(dict.fromkeys([source_url, *provider_links_list])),
            "sourceType": "ticket-history-guard",
            "sourceChannel": "promoter-general-sale",
            "primarySource": "promoter",
            "sourceCandidates": list(dict.fromkeys(["promoter", sale["ticketProvider"]])),
            "eventScope": "kawaii-lab",
            "historyPreserved": True,
            "soldOutObserved": sale["soldOutObserved"],
            "sourceObservedAt": datetime.now(JST).isoformat(timespec="seconds"),
        })
    return rows, failures


def general_sale_key(event: dict) -> tuple[str, str, str, str] | None:
    if "一般" not in normalize(event.get("ticketType")):
        return None
    group = normalize(event.get("group"))
    day = str(event.get("eventDate") or "")[:10]
    if not group or not day:
        return None
    return group, day, str(event.get("startTime") or ""), "一般発売"


def deduplicate_promoter_general_sales(events: list[dict]) -> tuple[list[dict], int]:
    """Fold a promoter history guard into the matching direct sale row.

    A promoter page preserves the sale start after Pia adds an authoritative
    deadline.  Older runs could retain both rows because the last duplicate won
    the merge index.  Only collapse generated promoter guards into a direct row
    with the same performance key and provider; distinct vendors and performance
    times remain separate.
    """
    rows = [dict(event) for event in events]
    removed: set[int] = set()

    # Old promoter observations could append Pia help/resale-guide URLs to a
    # direct general-sale row. They are documentation, not application pages.
    for event in rows:
        if general_sale_key(event) is None:
            continue
        event["urls"] = [
            value for value in (event.get("urls") or [])
            if not is_provider_help_url(value)
        ]

    for guard_index, guard in enumerate(rows):
        if normalize(guard.get("sourceType")) != "ticket-history-guard":
            continue
        key = general_sale_key(guard)
        if key is None:
            continue
        guard_provider = normalize(guard.get("ticketProvider"))
        candidates: list[tuple[int, dict]] = []
        for index, event in enumerate(rows):
            if index == guard_index or index in removed:
                continue
            if normalize(event.get("sourceType")) == "ticket-history-guard":
                continue
            if general_sale_key(event) != key:
                continue
            provider = normalize(event.get("ticketProvider"))
            if guard_provider and provider and guard_provider != provider:
                continue
            guard_start = guard.get("applyStart")
            event_start = event.get("applyStart")
            if guard_start and event_start and guard_start != event_start:
                continue
            candidates.append((index, event))
        if not candidates:
            continue

        target_index, target = max(
            candidates,
            key=lambda item: (
                bool(item[1].get("applyEnd")),
                bool(item[1].get("applyStart")),
                normalize(item[1].get("primarySource")) == "pia",
            ),
        )
        if not target.get("applyStart") and guard.get("applyStart"):
            target["applyStart"] = guard["applyStart"]
            target["applicationWindowVerified"] = True
            target["applicationWindowSource"] = guard.get("applicationWindowSource") or guard.get("url")
        if guard.get("soldOutObserved"):
            target["soldOutObserved"] = True
            target["applicationStatus"] = "sold_out"
        urls = [*(target.get("urls") or [])]
        for value in [guard.get("url"), *(guard.get("urls") or [])]:
            value = canonical_url(value)
            if not value:
                continue
            if is_provider_help_url(value):
                continue
            if value not in urls:
                urls.append(value)
        target["urls"] = urls
        target["historyPreserved"] = True
        rows[target_index] = target
        removed.add(guard_index)

    return [event for index, event in enumerate(rows) if index not in removed], len(removed)


def purge_mismatched_promoter_rows(events: list[dict], rows: list[dict]) -> tuple[list[dict], int]:
    """Drop stale promoter rows whose direct detail URL now proves another show.

    Older collector versions could read a related-performance block before the
    main performance and persist the related show's date with the current
    detail page's title and ticket links.  Those rows survive normal merges
    because their incorrect date gives them a different general-sale key.

    A HOT STUFF detail URL identifies one performance.  When a fresh, strictly
    parsed observation for that same URL disagrees with a previously generated
    promoter row, the fresh observation is authoritative and the stale row must
    not remain attached to another performance.
    """
    fresh_keys_by_url: dict[str, tuple[str, str, str, str]] = {}
    for row in rows:
        source_url = canonical_url(row.get("url"))
        key = general_sale_key(row)
        if source_url and key:
            fresh_keys_by_url[source_url] = key

    kept: list[dict] = []
    removed = 0
    for event in events:
        source_url = canonical_url(event.get("url"))
        fresh_key = fresh_keys_by_url.get(source_url)
        if (
            fresh_key
            and normalize(event.get("sourceChannel")) == "promoter-general-sale"
            and general_sale_key(event) != fresh_key
        ):
            removed += 1
            continue
        kept.append(event)
    return kept, removed


def reconcile_verified_promoter_closure(row: dict) -> dict:
    """Preserve an archived exact seller deadline over a promoter's timeless notice."""
    if row.get("sourceChannel") != "promoter-general-sale" or general_sale_key(row) not in {
        ("CANDY TUNE", "2026-12-08", "19:00", "一般発売"),
        ("CANDY TUNE", "2026-12-09", "18:30", "一般発売"),
    } or row.get("applyStart") != "2026-10-24T10:00":
        return row
    source = urlparse(canonical_url(row.get("url")))
    day = str(row["eventDate"])[:10]
    pid, edition = {"2026-12-08": ("py28329", "008"), "2026-12-09": ("py28330", "009")}[day]
    if (source.hostname not in {"red-hot.ne.jp", "www.red-hot.ne.jp"}
            or source.path != "/play/detail.php" or source.query != f"pid={pid}"):
        return row
    exact = f"https://t.pia.jp/pia/ticketInformation.do?eventCd=2628180&rlsCd={edition}"
    return {
        **row,
        "applicationStatus": "ended",
        "applyEnd": "2026-12-06T23:59",
        "deadlineSource": exact,
        "deadlineVerified": True,
        "urls": list(dict.fromkeys([*(row.get("urls") or []), exact])),
    }


def merge(payload: dict, rows: list[dict]) -> tuple[int, int]:
    events = [reconcile_verified_promoter_closure(dict(x))
              for x in payload.get("events", []) if isinstance(x, dict)]
    index: dict[tuple[str, str, str, str], int] = {}
    for i, event in enumerate(events):
        key = general_sale_key(event)
        if key:
            index[key] = i

    added = 0
    enriched = 0
    for row in rows:
        row = reconcile_verified_promoter_closure(row)
        key = general_sale_key(row)
        if key is None:
            continue
        if key not in index:
            events.append(row)
            index[key] = len(events) - 1
            added += 1
            continue

        target = events[index[key]]
        changed = False
        # Cross-source reconciliation: promoter often preserves the sale start after
        # sell-out while Pia may preserve the deadline. Keep both direct facts.
        if not target.get("applyStart") and row.get("applyStart"):
            target["applyStart"] = row["applyStart"]
            target["applicationWindowVerified"] = True
            target["applicationWindowSource"] = row["applicationWindowSource"]
            changed = True
        if row.get("soldOutObserved") and (not target.get("soldOutObserved") or target.get("applicationStatus") != "sold_out"):
            target["soldOutObserved"] = True
            target["applicationStatus"] = "sold_out"
            changed = True
        urls = list(dict.fromkeys([*(target.get("urls") or []), *(row.get("urls") or [])]))
        if urls != (target.get("urls") or []):
            target["urls"] = urls
            changed = True
        if changed:
            target["historyPreserved"] = True
            enriched += 1

    payload["events"] = events
    return added, enriched


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; keio-kawaii-lab-promoter-sale-guard/1.3; +https://github.com/keio-kawaiilab/keio-kawaii-lab)",
        "Accept-Language": "ja,en;q=0.8",
    })
    return session


def known_performances(payload: dict) -> list[dict]:
    """Build the current canonical performance list used for promoter matching.

    ``data/live-events.json`` normally stores collector rows only.  ``publicEvents``
    is generated later while building the public schedule, so reading only that
    optional field made the scheduled promoter crawl receive an empty performance
    list.  Birthday pages could still be parsed independently, but ordinary tours
    could never pass ``parse_known_performance`` and their general sales were
    silently skipped.

    Always rebuild from the current collector rows.  This also prevents a stale
    pre-rendered ``publicEvents`` snapshot from being used after a fresh crawl.
    """
    rows = [row for row in payload.get("events", []) if isinstance(row, dict)]
    public, _report = build_public_events(rows)
    return [row for row in public if row.get("entityType") == "performance"]


def run(check: bool = False, today: date | None = None) -> dict:
    today = today or datetime.now(JST).date()
    original = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    payload = json.loads(json.dumps(original, ensure_ascii=False))
    session = make_session()
    try:
        performances = known_performances(payload)
        rows, failures = collect(session, today, performances)
    finally:
        session.close()

    payload["events"], removed = purge_mismatched_promoter_rows(
        [dict(x) for x in payload.get("events", []) if isinstance(x, dict)], rows
    )
    payload["events"], duplicates_removed = deduplicate_promoter_general_sales(payload["events"])
    added, enriched = merge(payload, rows)
    payload["promoterGeneralSaleDiagnostics"] = {
        "checkedAt": datetime.now(JST).isoformat(timespec="seconds"),
        "knownPerformancesChecked": len(performances), "generalSalesObserved": len(rows),
        "generalSalesAdded": added, "generalSalesEnriched": enriched,
        "duplicatePromoterGeneralSalesRemoved": duplicates_removed,
        "mismatchedPromoterRowsRemoved": removed, "failures": failures,
    }
    changed = payload != original
    if changed and not check:
        payload["updatedAt"] = datetime.now(JST).isoformat(timespec="seconds")
        DATA_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "checkedAt": datetime.now(JST).isoformat(timespec="seconds"),
        "knownPerformancesChecked": len(performances),
        "generalSalesObserved": len(rows),
        "generalSalesAdded": added,
        "generalSalesEnriched": enriched,
        "duplicatePromoterGeneralSalesRemoved": duplicates_removed,
        "changed": changed,
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover general sales for known performances from promoter pages.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(check=args.check), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
