#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from apply_known_schedule_corrections import ANNX_FC_ARTICLE, ANNX_FC_EVIDENCE, ANNX_FC_WINDOW

JST = timezone(timedelta(hours=9))
OUTPUT_PATH = Path("data/live-events.json")

GROUPS = {
    "FRUITS ZIPPER": "https://fruitszipper.asobisystem.com",
    "CANDY TUNE": "https://candytune.asobisystem.com",
    "SWEET STEADY": "https://sweetsteady.asobisystem.com",
    "CUTIE STREET": "https://cutiestreet.asobisystem.com",
    "MORE STAR": "https://morestar.asobisystem.com",
}

TICKET_HINTS = (
    "先行", "チケット", "受付", "一般発売", "プレリザーブ", "抽選受付",
    "当日券", "リセール", "アップグレード",
)
IGNORE_TITLE_HINTS = (
    "物販", "通販", "グッズ", "特典会", "抽選会", "リリースイベント",
    "オンライン個別", "会員証", "PHOTOBOOK", "チケット情報まとめ", "チケットまとめ",
)

# 2026年8月22日 / 2026/8/22 / 8月22日 / 8/22 を同じ形で扱う。
DATE_ANY_RE = re.compile(
    r"(?:(20\d{2})(?:年|[./-]))?\s*"
    r"(\d{1,2})(?:月|[./-])\s*(\d{1,2})日?"
    r"(?:\s*[（(][月火水木金土日・祝]+[）)])?"
    r"(?:\s*(\d{1,2})[:：](\d{2}))?"
)
WINDOW_LABEL_RE = re.compile(r"(?:受付期間|申込期間|お申込期間|お申し込み期間|販売期間)\s*[：:]?")
EVENT_LABEL_RE = re.compile(
    r"(?:(?:公演日時|日程|公演日|開催日|日時)\s*[：:]|"
    r"[【［\[](?:公演日時|日程|公演日|開催日|日時)[】］\]])"
)
VENUE_RE = re.compile(r"(?:(?:会場|場所)\s*[：:]|[【［\[](?:会場|場所)[】］\]])\s*(.+)")
OPEN_TIME_RE = re.compile(r"(?:OPEN|開場)\s*[：:]?\s*(\d{1,2})[:：](\d{2})", re.I)
START_TIME_RE = re.compile(r"(?:START|開演)\s*[：:]?\s*(\d{1,2})[:：](\d{2})", re.I)
OPEN_TIME_REVERSE = re.compile(r"(\d{1,2})[:：](\d{2})\s*(?:OPEN|開場)", re.I)
START_TIME_REVERSE = re.compile(r"(\d{1,2})[:：](\d{2})\s*(?:START|開演)", re.I)
RESULT_LABELS = ("当落発表", "当選発表", "抽選結果", "結果発表")
PAYMENT_LABELS = ("入金期限", "入金期間", "支払期限", "お支払い期限")


@dataclass
class Candidate:
    group: str
    title: str
    url: str


def normalize_space(value: str) -> str:
    return re.sub(r"[ \t\u3000]+", " ", value).strip()


def to_iso(year: str | int, month: str | int, day: str | int, hour: str | int | None = None, minute: str | int | None = None) -> str:
    base = f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    if hour is None:
        return base
    return f"{base}T{int(hour):02d}:{int(minute or 0):02d}"


def date_match_to_iso(match: re.Match, default_year: int | None = None) -> str | None:
    year, month, day, hour, minute = match.groups()
    year = int(year) if year else default_year
    if not year:
        return None
    try:
        base = datetime(int(year), int(month), int(day))
        raw_hour = int(hour or 0)
        raw_minute = int(minute or 0)
        if raw_minute > 59 or raw_hour > 47:
            return None
        # Japanese ticket pages commonly use late-night clock notation such as
        # 24:25 or 25:00.  Normalize it to the following calendar day instead
        # of dropping an otherwise valid application window.
        if raw_hour >= 24:
            normalized = base + timedelta(hours=raw_hour, minutes=raw_minute)
            return normalized.strftime("%Y-%m-%dT%H:%M")
        datetime(int(year), int(month), int(day), raw_hour, raw_minute)
    except ValueError:
        return None
    return to_iso(year, month, day, hour, minute)


def _iso_datetime(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M" if "T" in value else "%Y-%m-%d")


def _previous_year_window(matches: list[re.Match], show_day: str) -> tuple[str, str] | None:
    """Resolve an impossible yearless schedule-page window using both printed weekdays."""
    year = int(show_day[:4]) - 1
    values = []
    for match in matches:
        weekday = re.search(r"[（(]([月火水木金土日])(?:・祝)?[）)]", match.group(0))
        if match.group(1) or not match.group(4) or not weekday:
            return None
        if values and int(match.group(2)) < int(matches[0].group(2)):
            year += 1
        value = date_match_to_iso(match, year)
        if not value:
            return None
        printed_day = datetime(year, int(match.group(2)), int(match.group(3)))
        if "月火水木金土日"[printed_day.weekday()] != weekday.group(1):
            return None
        values.append(value)
    if values[0] <= values[1] and values[1][:10] <= show_day:
        return values[0], values[1]
    return None


def extract_windows(
    text: str, default_year: int | None = None, *, schedule_day: str | None = None,
) -> list[tuple[str, str]]:
    windows: list[tuple[str, str]] = []
    for label in WINDOW_LABEL_RE.finditer(text):
        segment = text[label.end():label.end() + 300]
        matches = list(DATE_ANY_RE.finditer(segment))
        if len(matches) < 2:
            continue
        # A deadline-only section must not borrow a second section's date.
        # In particular, repeated 「～…まで」 cutoffs are not a zero-length sale.
        if (re.fullmatch(r"\s*[～〜~]\s*", segment[:matches[0].start()])
                and re.match(r"\s*まで", segment[matches[0].end():])):
            continue
        start = date_match_to_iso(matches[0], default_year)
        start_year = int(start[:4]) if start else default_year
        end = date_match_to_iso(matches[1], start_year)
        if not start or not end:
            continue

        # 「12/28〜1/3」のように終了側だけ年が省略される年跨ぎを補正。
        if matches[1].group(1) is None and _iso_datetime(end) < _iso_datetime(start):
            end_dt = _iso_datetime(end)
            end = end_dt.replace(year=end_dt.year + 1).strftime("%Y-%m-%dT%H:%M" if "T" in end else "%Y-%m-%d")

        pair = (start, end)
        if schedule_day and start[:10] > schedule_day:
            # A Fanplus calendar date can be read as the article's dateline.
            # Only repair a labeled range with two explicit weekday checks.
            gap = segment[matches[0].end():matches[1].start()]
            if re.fullmatch(r"\s*[〜～~–—−-]\s*", gap):
                pair = _previous_year_window(matches[:2], schedule_day) or pair
        if pair not in windows:
            windows.append(pair)
    return windows


def extract_window(text: str, default_year: int | None = None) -> tuple[str, str] | None:
    windows = extract_windows(text, default_year)
    return windows[0] if windows else None


def extract_labeled_date(text: str, labels: Iterable[str], default_year: int | None = None) -> str | None:
    for label in labels:
        pos = text.find(label)
        if pos < 0:
            continue
        m = DATE_ANY_RE.search(text[pos:pos + 180])
        if m:
            return date_match_to_iso(m, default_year)
    return None


def extract_ticket_type(title: str, text: str) -> str:
    corpus = f"{title}\n{text[:3000]}"
    patterns = (
        ("年会費コース会員先行", "年会費コース会員先行"),
        ("KAWAII LAB. OFFICIAL FANCLUB 会員先行", "KAWAII LAB. FC先行"),
        ("KAWAII LAB.OFFICIAL FANCLUB 会員先行", "KAWAII LAB. FC先行"),
        ("OFFICIAL FANCLUB 先行", "FC先行"),
        ("ファンクラブ先行", "FC先行"),
        ("FC2次先行", "FC2次先行"),
        ("FC先行", "FC先行"),
        ("最速プレイガイド先行", "最速プレイガイド先行"),
        ("いち早プレリザーブ", "いち早プレリザーブ"),
        ("プレリザーブ", "プレリザーブ"),
        ("一般先行", "一般先行"),
        ("一般発売", "一般発売"),
        ("アップグレード", "アップグレード抽選"),
        ("リセール", "リセール"),
        ("当日券", "当日券"),
    )
    # A named presale in the heading outranks incidental references to
    # resale in admission rules. Preserve specific headings such as FC.
    for needle, label in patterns:
        if needle in title:
            return label
    if re.search(r"最速先行(?:受付|抽選|販売|開始|[！!\s]|$)", title):
        return "最速先行"
    for needle, label in patterns:
        if needle in corpus:
            return label
    return "チケット受付"


def extract_performance_time(lines: list[str]) -> tuple[str | None, str | None]:
    text = "\n".join(lines)
    open_match = OPEN_TIME_RE.search(text) or OPEN_TIME_REVERSE.search(text)
    start_match = START_TIME_RE.search(text) or START_TIME_REVERSE.search(text)

    def value(match: re.Match | None) -> str | None:
        if not match:
            return None
        hour, minute = int(match.group(1)), int(match.group(2))
        if hour > 23 or minute > 59:
            return None
        return f"{hour:02d}:{minute:02d}"

    return value(open_match), value(start_match)


def extract_target_participants(text: str, event_date: str) -> list[str]:
    """Return target groups explicitly listed for one dated performance.

    Multi-day external-event articles commonly place each day's performers
    under a repeated date heading.  Inspect every occurrence of the requested
    date and keep the most specific (date-to-next-date) block, so an introductory
    date range cannot accidentally attach the next day's artists.
    """
    default_year = int(event_date[:4])
    matches = list(DATE_ANY_RE.finditer(text))
    candidates: list[list[str]] = []
    for index, match in enumerate(matches):
        value = date_match_to_iso(match, default_year)
        if not value or value[:10] != event_date:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else min(len(text), match.end() + 500)
        block = text[match.end():end]
        candidates.append([group for group in GROUPS if group in block])
    return max(candidates, key=len, default=[])


def extract_application_url(soup: BeautifulSoup, source_url: str = "", ticket_type: str = "") -> str | None:
    """Pick a linked official ticket seller while excluding help/contact URLs."""
    # An explicitly labelled same-site FC feature is the actual gated application
    # entry. Do not mistake a seller's support FAQ for the preceding FC form.
    source_host = urlparse(source_url).hostname
    official_hosts = {urlparse(base).hostname for base in GROUPS.values()} | {"kawaiilab.asobisystem.com"}
    if "FC" in ticket_type and source_host in official_hosts:
        features = set()
        for anchor in soup.find_all("a", href=True):
            href = urljoin(source_url, str(anchor["href"]).strip())
            parsed = urlparse(href)
            label = re.sub(r"\s+", "", anchor.get_text(strip=True))
            if (parsed.scheme == "https" and parsed.hostname == source_host
                    and re.fullmatch(r"/feature/[a-f0-9]{32}/?", parsed.path)
                    and re.fullmatch(r"(?:チケット)?お?申[し]?込[み]?はこちら[！!＞>]*", label)):
                features.add(href)
        if len(features) == 1:
            return next(iter(features))
    allowed_hosts = ("pia.jp", "l-tike.com", "eplus.jp", "sukisuki-shop.com")
    for anchor in soup.find_all("a", href=True):
        href = urljoin("https://example.invalid/", str(anchor.get("href") or "").strip())
        parsed = urlparse(href)
        host = parsed.netloc.lower()
        path = parsed.path.lower()
        if host.split(".")[0] in {"faq", "help", "support", "contact"}:
            continue
        if any(host == allowed or host.endswith("." + allowed) for allowed in allowed_hosts):
            if not any(marker in path for marker in ("/help", "/guide", "/faq", "/contact", "/info/")):
                return href
    return None


def extract_event_occurrences(
    lines: list[str], title: str, article_date: str | None,
) -> list[tuple[str, str | None, str | None, str | None]]:
    article_year = int(article_date[:4]) if article_date else datetime.now(JST).year
    occurrences: list[tuple[str, str | None, str | None, str | None]] = []

    for i, line in enumerate(lines):
        label = EVENT_LABEL_RE.search(line)
        if not label:
            continue
        m = DATE_ANY_RE.search(line[label.end():])
        if not m:
            continue
        event_date = date_match_to_iso(m, article_year)
        if not event_date:
            continue
        event_date = event_date[:10]
        next_event = next(
            (j for j in range(i + 1, len(lines)) if EVENT_LABEL_RE.search(lines[j])),
            min(len(lines), i + 10),
        )
        block = lines[i:next_event]
        venue = None
        for near in block:
            vm = VENUE_RE.search(near)
            if vm:
                venue = normalize_space(vm.group(1))
                break
        open_time, start_time = extract_performance_time(block)
        if start_time is None and m.group(4) is not None:
            start_time = f"{int(m.group(4)):02d}:{int(m.group(5)):02d}"
        occurrences.append((event_date, venue, open_time, start_time))

    if not occurrences and ("開催" in title or "生誕祭" in title or "ライブ" in title or "LIVE" in title or "TOUR" in title):
        for m in DATE_ANY_RE.finditer(title):
            d = date_match_to_iso(m, article_year)
            if not d:
                continue
            d = d[:10]
            if article_date and d == article_date:
                continue
            occurrences.append((d, None, None, None))

    seen = set()
    result = []
    for item in occurrences:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def article_date_from_text(text: str) -> str | None:
    for line in text.splitlines()[:60]:
        m = re.fullmatch(r"\s*(20\d{2})[./-](\d{1,2})[./-](\d{1,2})\s*", line)
        if m:
            return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def candidate_links(session: requests.Session, group: str, base: str) -> list[Candidate]:
    found: dict[str, Candidate] = {}
    for page in range(1, 6):
        url = f"{base}/news/1/?page={page}"
        r = session.get(url, timeout=20)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a.get("href", "")
            if "/news/detail/" not in href:
                continue
            title = normalize_space(a.get_text(" ", strip=True))
            if not title:
                continue
            if not any(k in title for k in TICKET_HINTS):
                continue
            if any(k in title for k in IGNORE_TITLE_HINTS):
                continue
            full = urljoin(base, href)
            found[full] = Candidate(group=group, title=title, url=full)
        time.sleep(0.15)
    return list(found.values())


def event_id(group: str, url: str, event_date: str, apply_start: str, ticket_type: str) -> str:
    raw = "\x1f".join((group, url, event_date, apply_start, ticket_type))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def parse_candidate(session: requests.Session, candidate: Candidate) -> tuple[list[dict], dict | None]:
    r = session.get(candidate.url, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    text = soup.get_text("\n", strip=True)
    lines = [normalize_space(x) for x in text.splitlines() if normalize_space(x)]

    article_date = article_date_from_text(text)
    default_year = int(article_date[:4]) if article_date else datetime.now(JST).year
    schedule_day = None
    if article_date and "/live_information/detail/" in urlparse(candidate.url).path:
        for index, line in enumerate(lines[:-1]):
            if line == "公演日" and article_date_from_text(lines[index + 1]) == article_date:
                schedule_day = article_date
                break
    windows = extract_windows(text, default_year, schedule_day=schedule_day)
    # Only supplement this confirmed FC section; do not infer a start from
    # publication time, or override any later explicit application period.
    annx_fc = (
        not windows and candidate.url == ANNX_FC_ARTICLE and candidate.group == "FRUITS ZIPPER"
        and extract_ticket_type(candidate.title, text) == "FC先行"
        and re.search(r"FRUITS ZIPPER OFFICIAL FANCLUB 先行受付[＞>]\s*受付期間[：:]\s*[～〜~]"
                      r"2026年9月14日[（(]月[）)]25:00まで", text)
        and [day for day, *_ in extract_event_occurrences(lines, candidate.title, article_date)] == ["2027-01-23"]
    )
    if annx_fc:
        windows = [ANNX_FC_WINDOW]
    if not windows:
        return [], None

    # 1記事に異なる受付期間が複数ある場合、どの期間がどの券種かを誤結合しないため自動掲載しない。
    if len(windows) > 1:
        return [], {
            "group": candidate.group,
            "title": candidate.title,
            "url": candidate.url,
            "reason": "異なる申込期間が複数あるため、自動で1件に結び付けず確認待ちにしました。",
            "windows": [{"applyStart": start, "applyEnd": end} for start, end in windows],
        }

    window = windows[0]
    occurrences = extract_event_occurrences(lines, candidate.title, article_date)
    ticket_type = extract_ticket_type(candidate.title, text)
    application_url = extract_application_url(soup, candidate.url, ticket_type)
    apply_year = int(window[0][:4])
    result_date = extract_labeled_date(text, RESULT_LABELS, apply_year)
    payment_end = extract_labeled_date(text, PAYMENT_LABELS, apply_year)

    if not occurrences:
        return [], {
            "group": candidate.group,
            "title": candidate.title,
            "url": candidate.url,
            "reason": "申込期間は取得できましたが、公演日を安全に特定できませんでした。",
            "applyStart": window[0],
            "applyEnd": window[1],
        }

    events = []
    for event_date, venue, open_time, start_time in occurrences:
        source_urls = list(dict.fromkeys(url for url in (application_url, candidate.url) if url))
        events.append({
            "id": event_id(candidate.group, candidate.url, event_date, window[0], ticket_type),
            "group": candidate.group,
            "title": candidate.title,
            "ticketType": ticket_type,
            "applyStart": window[0],
            "applyEnd": window[1],
            "resultDate": result_date,
            "paymentEnd": payment_end,
            "eventDate": event_date,
            "venue": venue,
            "openTime": open_time,
            "startTime": start_time,
            "url": application_url or candidate.url,
            "urls": source_urls,
            "applicationWindowSource": candidate.url,
            **({"windowEvidenceUrl": ANNX_FC_EVIDENCE} if annx_fc else {}),
            "sourceType": "auto",
            "sourcePublishedAt": article_date,
            "participants": extract_target_participants(text, event_date),
        })
    return events, None


def read_existing() -> dict:
    if not OUTPUT_PATH.exists():
        return {}
    try:
        return json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def collect(session: requests.Session) -> tuple[dict[str, dict], list[dict], list[dict], dict[str, int]]:
    all_events: dict[str, dict] = {}
    pending: list[dict] = []
    failures: list[dict] = []
    candidates_by_group: dict[str, int] = {}

    for group, base in GROUPS.items():
        try:
            candidates = candidate_links(session, group, base)
            candidates_by_group[group] = len(candidates)
        except Exception as exc:
            candidates_by_group[group] = 0
            failures.append({"group": group, "stage": "news-list", "error": str(exc)})
            continue

        for candidate in candidates:
            try:
                events, review = parse_candidate(session, candidate)
                for event in events:
                    all_events[event["id"]] = event
                if review:
                    pending.append(review)
            except Exception as exc:
                failures.append({"group": group, "url": candidate.url, "stage": "article", "error": str(exc)})
            time.sleep(0.2)

    return all_events, pending, failures, candidates_by_group


def main() -> int:
    parser = argparse.ArgumentParser(description="Update the LIVE & TICKET calendar from official public pages.")
    parser.add_argument("--check", action="store_true", help="Fetch and parse official pages, but do not modify data/live-events.json.")
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({
        "User-Agent": "KeioKawaiiLabCalendarBot/1.1 (+https://keio-kawaiilab.github.io/keio-kawaii-lab/)"
    })

    all_events, pending, failures, candidates_by_group = collect(session)
    reachable_groups = sum(1 for count in candidates_by_group.values() if count > 0)

    diagnostics = {
        "candidateCounts": candidates_by_group,
        "parsedEvents": len(all_events),
        "pendingReview": len(pending),
        "failures": failures,
    }
    print(json.dumps(diagnostics, ensure_ascii=False, indent=2))

    if reachable_groups < 4:
        print("Fewer than four group news feeds were reachable with ticket candidates.", file=sys.stderr)
        return 2
    if not all_events:
        print("No automatically parsed events were found; existing data left untouched.", file=sys.stderr)
        return 2

    if args.check:
        print("Live source check passed; no files were modified.")
        return 0

    existing = read_existing()
    existing_events = [e for e in existing.get("events", []) if isinstance(e, dict)]
    manual_events = [e for e in existing_events if e.get("sourceType") == "manual"]

    keep_after = datetime.now(JST).date() - timedelta(days=7)
    retained_auto = []
    for e in existing_events:
        if e.get("sourceType") != "auto" or e.get("id") in all_events:
            continue
        end = str(e.get("applyEnd") or "")[:10]
        try:
            end_date = datetime.strptime(end, "%Y-%m-%d").date()
        except ValueError:
            continue
        if end_date >= keep_after:
            retained_auto.append(e)

    # 申込終了から7日以上経った情報は通常表示データから外す。
    fresh_auto = []
    for e in all_events.values():
        end = str(e.get("applyEnd") or "")[:10]
        try:
            end_date = datetime.strptime(end, "%Y-%m-%d").date()
        except ValueError:
            continue
        if end_date >= keep_after:
            fresh_auto.append(e)

    merged = manual_events + retained_auto + sorted(
        fresh_auto,
        key=lambda e: (e.get("applyEnd") or "9999", e.get("eventDate") or "9999", e.get("group") or "")
    )

    payload = {
        "demo": False,
        "updatedAt": datetime.now(JST).isoformat(timespec="seconds"),
        "source": "KAWAII LAB.各グループ公式サイトの公開INFORMATION",
        "events": merged,
        "pendingReview": pending,
        "failures": failures,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(merged)} current/recent events; {len(pending)} pending review; {len(failures)} failures.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
