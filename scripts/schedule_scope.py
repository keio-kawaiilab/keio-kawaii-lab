#!/usr/bin/env python3
"""Single source of truth for hosted-vs-external schedule classification."""
from __future__ import annotations

import re
import unicodedata

HOSTED = "kawaii-lab"
EXTERNAL = "external"
VALID_SCOPES = {HOSTED, EXTERNAL}
# 1/16 iF Vol.1: official lineup lists only eight MATES members.
IF_MATES_ONLY_SCHEDULE_URL = "https://kawaiilab.asobisystem.com/live_information/detail/48949"

EXTERNAL_HINT_RE = re.compile(
    r"(?:FEST(?:IVAL)?|フェス|TGC|東京ガールズコレクション|RUNWAY|ランウェイ|"
    r"ROCK IN JAPAN|CDTV|AGESTOCK|atmoscon|TOMAKOMAI|MotoGP|マグロック|"
    r"GIFT|METALVERSE|STARフェス|CONTI[-‐‑‒–—―]?NeW|KAWAII KON)",
    re.I,
)
HOSTED_HINT_RE = re.compile(
    r"(?:KAWAII LAB\.?\s*(?:Christmas SESSION|COLLECTION|SESSION|主催)|"
    r"JAPAN (?:ARENA )?TOUR|ANNIVERSARY LIVE|生誕祭|BIRTHDAY|"
    r"大特典(?:会|@|＠)|リリースイベント|発売記念イベント|オンライン(?:特典会|サイン会)|"
    r"ワンマン|単独(?:公演|ライブ)|ファンミーティング)",
    re.I,
)
KAWAII_LAB_HOSTED_RE = re.compile(r"KAWAII LAB\.?\s*(?:Christmas SESSION|COLLECTION|SESSION|主催)", re.I)
FIFTH_TOUR_RE = re.compile(r"KAWAII LAB\.?\s*5th\s+ANNIVERSARY\s+TOUR", re.I)
# A hosted multi-group FC free live is not an external appearance. Match the
# explicit KAWAII LAB. title to avoid classifying unrelated free stages.
LAB_FC_FREE_LIVE_RE = re.compile(r"KAWAII LAB\.?\s*.*(?:ファンクラブ|FC)限定.*フリーライブ", re.I)


def normalized_text(event: dict) -> str:
    values = (
        event.get("eventTitle"), event.get("displayTitle"), event.get("title"),
        event.get("eventCategory"), event.get("ticketType"),
    )
    return unicodedata.normalize("NFKC", " ".join(str(value or "") for value in values))


def special_event_category(title: object) -> str | None:
    """Return the public special-event category encoded in an official title."""
    text = unicodedata.normalize("NFKC", str(title or ""))
    if re.search(r"大特典(?:会|@|＠)", text):
        return "large-benefit"
    if re.search(r"リリースイベント|発売記念イベント", text):
        return "release-event"
    if re.search(r"オンライン(?:特典会|サイン会)", text):
        return "online-benefit"
    return None


MORE_STAR_FIRST_TOUR_TITLE_RE = re.compile(r"(?<![A-Z0-9])MORE STAR 1ST TOUR 2027(?![0-9])", re.I)
MORE_STAR_FIRST_TOUR_SOURCES = {
    "https://morestar.asobisystem.com/news/detail/98312",
    *(f"https://morestar.asobisystem.com/live_information/detail/{id_}"
      for id_ in (48831, 48832, 48833)),
}


def is_verified_more_star_first_tour(event: dict) -> bool:
    if event.get("group") != "MORE STAR" or not MORE_STAR_FIRST_TOUR_TITLE_RE.search(normalized_text(event)):
        return False
    urls = (event.get("url"), event.get("officialScheduleUrl"),
            event.get("applicationWindowSource"), *(event.get("urls") or []))
    return any(str(url or "").split("?", 1)[0].split("#", 1)[0].rstrip("/")
               in MORE_STAR_FIRST_TOUR_SOURCES for url in urls)


# NEWS 96457 confirms FRUITS ZIPPER's own four-show 5th anniversary stadium
# tour (Kobe June 12–13, Tokyo July 10–11), not an external festival.
FRUITS_STADIUM_SOURCES = {
    "https://fruitszipper.asobisystem.com/news/detail/96457",
    *(f"https://fruitszipper.asobisystem.com/live_information/detail/{id_}"
      for id_ in (47569, 47570, 47571, 47572)),
}
FRUITS_STADIUM_DAYS = {"2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"}


def is_verified_fruits_stadium_tour(event: dict) -> bool:
    if event.get("group") != "FRUITS ZIPPER" or not re.search(r"5周年スタジアムツアー", normalized_text(event)):
        return False
    if str(event.get("eventDate") or "")[:10] not in FRUITS_STADIUM_DAYS:
        return False
    urls = (event.get("url"), event.get("officialScheduleUrl"),
            *(event.get("urls") or []))
    return any(str(url or "").split("?", 1)[0].split("#", 1)[0].rstrip("/")
               in FRUITS_STADIUM_SOURCES for url in urls)


def infer_event_scope(event: dict) -> str:
    """Classify conservatively: unknown appearances stay out of the default view."""
    # The official KAWAII LAB. 5th tour is hosted, even when stale data says external.
    text = normalized_text(event)
    if (FIFTH_TOUR_RE.search(text) or LAB_FC_FREE_LIVE_RE.search(text)
            or is_verified_more_star_first_tour(event)
            or is_verified_fruits_stadium_tour(event)):
        return HOSTED

    explicit = str(event.get("eventScope") or "").strip().lower()
    if explicit in VALID_SCOPES:
        return explicit

    category = str(event.get("eventCategory") or "").lower()
    if category in {"online-benefit", "large-benefit", "release-event"}:
        return HOSTED

    if KAWAII_LAB_HOSTED_RE.search(text):
        return HOSTED
    if EXTERNAL_HINT_RE.search(text):
        return EXTERNAL
    if HOSTED_HINT_RE.search(text):
        return HOSTED
    group = unicodedata.normalize("NFKC", str(event.get("group") or ""))
    if group and group in text and re.search(r"\bLIVE\b", text, re.I):
        return HOSTED
    return EXTERNAL


def apply_event_scope(event: dict, *, overwrite: bool = False) -> dict:
    out = dict(event)
    if (overwrite or str(out.get("eventScope") or "").lower() not in VALID_SCOPES
            or FIFTH_TOUR_RE.search(normalized_text(out))
            or LAB_FC_FREE_LIVE_RE.search(normalized_text(out))
            or is_verified_more_star_first_tour(out)
            or is_verified_fruits_stadium_tour(out)):
        out["eventScope"] = infer_event_scope({key: value for key, value in out.items() if key != "eventScope"})
    return out
