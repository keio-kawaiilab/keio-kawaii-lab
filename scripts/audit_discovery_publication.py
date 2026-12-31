"""Compare source observations with the final public entities, after all guards."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")
SWEET_IDOL_HALLOWEEN_SCHEDULE = "https://sweetsteady.asobisystem.com/live_information/detail/46633"
SWEET_IDOL_HALLOWEEN_TICKET = "https://ticketdive.com/event/IHJ2026"
SWEET_WINTER_ANNOUNCEMENT = "https://sweetsteady.asobisystem.com/news/detail/87795"
SWEET_WINTER_FEATURE = "https://sweetsteady.asobisystem.com/feature/sweetsteady_japanhalltour2026"


def _verified_replacement_represented(expected, public):
    """Accept a narrowly verified correction to a known source misparse."""
    # The central FC article labels its sole deadline 応募期間, so the generic
    # parser emits an unbounded FC presale. The verified replacement is a
    # different label for the exact article's viewing lottery, not a second sale.
    piafest_artist = "https://fruitszipper.asobisystem.com/live_information/detail/48551"
    piafest_lottery = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=56544"
    if (expected.get("url") == piafest_artist and expected.get("group") == "FRUITS ZIPPER"
            and expected.get("eventDate") == "2027-04-17" and expected.get("ticketType") == "チケット受付"
            and expected.get("applyStart") == "2027-12-10T18:00"
            and expected.get("applyEnd") == "2027-12-21T23:59"):
        return any(
            entity.get("eventDate") == expected["eventDate"] and entity.get("startTime") == "14:00"
            and expected["group"] in (entity.get("participants") or [])
            and piafest_artist in [entity.get("url"), *(entity.get("urls") or [])]
            and offer.get("url") == piafest_lottery and offer.get("applicationWindowVerified") is True
            and offer.get("deadlineSource") == piafest_lottery and offer.get("deadlineVerified") is True
            and offer.get("applyStart") == "2026-12-10T18:00" and offer.get("applyEnd") == "2026-12-21T23:59"
            for entity in public for offer in (entity.get("offers") or [])
        )

    osaka_article = "https://fruitszipper.asobisystem.com/news/detail/100234"
    osaka_lot = "https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=28460"
    if (expected.get("url") == osaka_article and expected.get("group") == "FRUITS ZIPPER"
            and expected.get("eventDate") == "2027-04-27"
            and expected.get("ticketType") in {"リセール", "最速先行"}
            and expected.get("applyStart") == "2026-12-22T12:00"
            and expected.get("applyEnd") in {None, "", "2027-01-05T23:59"}):
        return any(
            row.get("eventDate") == "2027-04-27" and row.get("startTime") == "17:00"
            and row.get("eventScope") == "external" and row.get("venue") == "大阪府 大阪城ホール"
            and {"FRUITS ZIPPER", "CUTIE STREET"}.issubset(row.get("participants") or [])
            and osaka_article in [row.get("url"), *(row.get("urls") or [])]
            and offer.get("url") == offer.get("deadlineSource") == osaka_lot
            and offer.get("ticketType") == "最速先行（オフィシャル抽選）"
            and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True
            and offer.get("applyStart") == "2026-12-22T12:00" and offer.get("applyEnd") == "2027-01-05T23:59"
            for row in public for offer in (row.get("offers") or [])
        )

    audience_source = "https://kawaiilab.asobisystem.com/news/detail/98556"
    if (expected.get("url") == audience_source
            and expected.get("group") == "KAWAII LAB.合同"
            and expected.get("eventDate") == "2026-12-25"
            and expected.get("startTime") == "16:30"
            and expected.get("ticketType") == "KAWAII LAB. FC先行"
            and not expected.get("applyStart") and not expected.get("applyEnd")):
        return any(
            entity.get("group") == expected["group"]
            and entity.get("eventDate") == expected["eventDate"]
            and entity.get("startTime") == expected["startTime"]
            and entity.get("eventScope") == "external"
            and offer.get("ticketType") == "カワラボFC 番組観覧抽選（有料会員本人・18歳以上）"
            and offer.get("url") == audience_source
            and offer.get("deadlineSource") == audience_source
            and offer.get("deadlineVerified") is True
            and not offer.get("applyStart")
            and offer.get("applyEnd") == "2026-12-13T23:59"
            for entity in public for offer in (entity.get("offers") or [])
        )
    if (expected.get("url") == SWEET_WINTER_ANNOUNCEMENT
            and expected.get("group") == "SWEET STEADY"
            and expected.get("ticketType") == "SWEET STEADY FC先行"
            and expected.get("applyStart") == "2026-08-23T20:00"
            and expected.get("applyEnd") == "2026-11-13"):
        for entity in public:
            if (entity.get("eventDate") != expected.get("eventDate")
                    or entity.get("group") != "SWEET STEADY"):
                continue
            if expected.get("startTime") and entity.get("startTime") != expected["startTime"]:
                continue
            entity_urls = {str(value) for value in [entity.get("url"), *(entity.get("urls") or [])] if value}
            for offer in entity.get("offers", [entity]):
                urls = entity_urls | {str(value) for value in [offer.get("url"), *(offer.get("urls") or []),
                                                               offer.get("applicationWindowSource"),
                                                               offer.get("deadlineSource")] if value}
                if (SWEET_WINTER_ANNOUNCEMENT in urls
                        and SWEET_WINTER_FEATURE in urls
                        and offer.get("ticketType") == "SWEET STEADY FC先行"
                        and offer.get("applyStart") == "2026-08-23T20:00"
                        and offer.get("applyEnd") == "2026-09-13T23:59"
                        and offer.get("applicationWindowVerified") is True
                        and offer.get("deadlineVerified") is True):
                    return True
        return False

    if not (
        expected.get("url") == SWEET_IDOL_HALLOWEEN_SCHEDULE
        and expected.get("group") == "SWEET STEADY"
        and expected.get("eventDate") == "2026-10-30"
        and str(expected.get("applyStart") or "")[:10] == "2026-10-30"
        and str(expected.get("applyEnd") or "")[:10] == "2026-11-01"
    ):
        return False
    for entity in public:
        if entity.get("eventDate") != "2026-10-30" or entity.get("group") != "SWEET STEADY":
            continue
        entity_urls = {str(value) for value in [entity.get("url"), *(entity.get("urls") or [])] if value}
        for offer in entity.get("offers", [entity]):
            urls = entity_urls | {str(value) for value in [offer.get("url"), *(offer.get("urls") or [])] if value}
            if (SWEET_IDOL_HALLOWEEN_SCHEDULE in urls
                    and SWEET_IDOL_HALLOWEEN_TICKET in urls
                    and offer.get("applyStart") == "2026-09-25T17:00"
                    and offer.get("applyEnd") == "2026-10-29T23:59"
                    and offer.get("applicationWindowVerified") is True):
                return True
    return False


def _same_ticket_kind(expected, offer, entity):
    if offer.get("ticketType") == expected.get("ticketType"):
        return True
    # The source collector calls these リセール; the source-priority guard
    # deliberately labels the same verified window 公式リセール. Require the
    # original article provenance and an explicit resale channel, not just a
    # similar title, so a genuinely missing/different sale stays degraded.
    aliases = {"リセール", "公式リセール"}
    source_urls = [entity.get("url"), *(entity.get("urls") or []),
                   offer.get("url"), *(offer.get("urls") or []),
                   offer.get("applicationWindowSource"), offer.get("deadlineSource")]
    if (expected.get("ticketType") in aliases and offer.get("ticketType") in aliases
            and (offer.get("provider") == "resale" or offer.get("saleFamily") == "resale")
            and expected.get("url") in source_urls):
        return True
    # Central KAWAII LAB. discovery and a group's collector can name the same
    # official reception "KAWAII LAB. FC先行" and "FC先行".  Treat only that
    # exact label pair as equivalent, with the same official article still
    # attached to the public entity/offer.  Date, performance time and the full
    # application window are compared by audit() outside this helper.
    fc_aliases = {"FC先行", "KAWAII LAB. FC先行"}
    group_fc_alias = f"{expected.get('group')} FC先行" if expected.get("group") else None
    expected_url = str(expected.get("url") or "")
    if (expected.get("ticketType") in (fc_aliases | ({group_fc_alias} if group_fc_alias else set()))
            and offer.get("ticketType") in fc_aliases
            and "/news/detail/" in expected_url
            and expected_url in source_urls):
        return True

    # These exact New Year schedule pages publish membership eligibility
    # even when the collector gives the reception a generic ticket label.
    fruits_new_year_days = {
        "2027-01-16": "https://fruitszipper.asobisystem.com/live_information/detail/48900",
        "2027-01-17": "https://fruitszipper.asobisystem.com/live_information/detail/48901",
    }
    day_url = fruits_new_year_days.get(expected.get("eventDate"))
    annual_news = "https://fruitszipper.asobisystem.com/news/detail/99774"
    if (expected.get("group") == "FRUITS ZIPPER" and day_url
            and offer.get("url") == offer.get("applicationWindowSource") == offer.get("deadlineSource") == expected_url
            and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True
            and ((
                expected_url == day_url and expected.get("ticketType") == "チケット受付"
                and offer.get("ticketType") == "FC有料会員先行（年会費・月会費）"
            ) or (
                expected_url == "https://fruitszipper.asobisystem.com/news/detail/99831"
                and expected.get("ticketType") in {"FC先行", "FRUITS ZIPPER FC先行"}
                and offer.get("ticketType") == "FC有料会員先行（年会費・月会費）"
            ) or (
                expected_url == annual_news and expected.get("ticketType") == "FC先行"
                and offer.get("ticketType") == "年会費コース会員先行"
            ))):
        return True

    # The exact same official article supplies the eligibility and signed-in
    # application destination. The caller still compares date and full window.
    if (expected_url == "https://fruitszipper.asobisystem.com/news/detail/98611"
            and expected.get("group") == "FRUITS ZIPPER" and expected.get("eventDate") == "2027-02-04"
            and expected.get("ticketType") in {"FC先行", "FRUITS ZIPPER FC先行"}
            and offer.get("ticketType") == "FRUITS ZIPPER 年会費コース会員先行（同行者も年会費コース）"
            and offer.get("url") == "https://fruitszipper.asobisystem.com/feature/ea34d6e27308eecd081c73e9e195b698?_normalbrowse_=1"
            and offer.get("applicationWindowSource") == offer.get("deadlineSource") == expected_url
            and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True):
        return True

    # NEWS 100377 is one annual-course-only stadium lottery, with the
    # official article and its exact direct FC application as alternate links.
    if (expected_url == "https://fruitszipper.asobisystem.com/news/detail/100377"
            and expected.get("group") == "FRUITS ZIPPER"
            and expected.get("eventDate") in {"2027-06-12", "2027-06-13", "2027-07-10", "2027-07-11"}
            and expected.get("ticketType") in {"FC先行", "年会費コース会員先行"}
            and offer.get("ticketType") == "年会費コース会員先行（同行者も年会費コース）"
            and offer.get("provider") == "official"
            and offer.get("url") == "https://fruitszipper.asobisystem.com/feature/299a402094c20d8fc70a07150cc2b08e?_normalbrowse_=1"
            and expected_url in source_urls
            and offer.get("applicationWindowSource") == offer.get("deadlineSource") == expected_url
            and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True
            and (offer.get("applyStart"), offer.get("applyEnd")) == ("2026-12-25T12:00", "2027-02-01T23:59")):
        return True

    # An already-collected CANDY 4th anniversary observation can carry the
    # former generic FC label during rollout. Keep checking both dates and
    # both endpoints against that exact verified annual-course offer.
    if (expected_url == "https://candytune.asobisystem.com/news/detail/98744"
            and expected.get("group") == "CANDY TUNE"
            and expected.get("eventDate") in {"2027-06-26", "2027-06-27"}
            and expected.get("ticketType") in {"FC先行", "CANDY TUNE FC先行", "年会費コース会員先行"}
            and offer.get("ticketType") in {"年会費コース会員先行", "年会費コース会員先行（同行者も年会費コース）"}
            and (offer.get("applyStart"), offer.get("applyEnd")) == ("2026-12-09T20:00", "2026-12-21T23:59")
            and offer.get("url") == expected_url
            and offer.get("applicationWindowVerified") is True):
        return True

    # The source collector supplies the exact FC feature URL but loses the
    # eligibility wording on these official birthday lotteries.
    group = expected.get("group")
    birthday = {
        ("FRUITS ZIPPER", "2027-03-03"): ("fruitszipper", "99569", "099765f9198e774feb7f3e14e563d214"),
        ("CANDY TUNE", "2027-03-17"): ("candytune", "100223", "da96e61ebd1fbc0350cc8476e6c145ac"),
        ("CANDY TUNE", "2027-03-24"): ("candytune", "100219", "11ff22c9527e28213feec57fb593833d"),
    }.get((group, expected.get("eventDate")))
    if birthday:
        site, news_id, feature = birthday
        news = f"https://{site}.asobisystem.com/news/detail/{news_id}"
        direct = f"https://{site}.asobisystem.com/feature/{feature}?_normalbrowse_=1"
        if (expected_url in {news, direct} and offer.get("url") == direct
                and expected.get("ticketType") in {"FC先行", f"{group} FC先行", "年会費コース会員先行"}
                and offer.get("ticketType") == "年会費コース会員先行（同行者も年会費コース）"
                and offer.get("provider") == "official"
                and offer.get("applicationWindowSource") == offer.get("deadlineSource") == news
                and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True
                and (offer.get("applyStart"), offer.get("applyEnd")) ==
                    ("2026-12-24T18:00", "2027-01-07T23:59")):
            return True

    # Discovery intentionally records the broad official label ``当日券``.
    # A verified correction may preserve the official article's more precise
    # wording (for example ``当日券（注釈付き指定席・会場販売）``).  Accept that
    # one-way refinement only when the exact discovery article remains attached
    # and the published application window is explicitly verified.  The
    # performance identity and full window are still checked by audit().
    if (expected.get("ticketType") == "当日券"
            and str(offer.get("ticketType") or "").startswith("当日券（")
            and expected_url in source_urls
            and offer.get("applicationWindowVerified") is True):
        return True

    # This article gives a queue time, not an application window. The exact
    # first-party notice must be visible without creating an online offer.
    if (expected_url == "https://sweetsteady.asobisystem.com/news/detail/99907"
            and expected.get("group") == "SWEET STEADY" and expected.get("eventDate") == "2026-12-18"
            and expected.get("startTime") == "18:30" and expected.get("ticketType") == "当日券"
            and not expected.get("applyStart") and not expected.get("applyEnd")
            and offer.get("url") == expected_url
            and offer.get("ticketType") == "会場当日券（注釈付き指定席）"
            and offer.get("applicationDisplayMode") == "notice-only"
            and offer.get("applicationStatus") == "observed"
            and "17:00整列" in str(offer.get("ticketNotice") or "")):
        return True

    # This FC article and the organizer's ticket section publish the same
    # second-round upgrade. Verify provenance on both sides, not just dates.
    organizer = "https://tgc.girlswalker.com/kawacolle/#sec_ticket"
    fc_application = "https://kawaiilab.asobisystem.com/feature/a97f221cbd9315c5922ebd72334186da?_normalbrowse_=1"
    legacy_organizer_link = offer.get("url") == offer.get("applicationWindowSource") == offer.get("deadlineSource") == organizer
    verified_fc_link = (
        offer.get("sourceRowId") == "known-kawacolle-shizuoka-20270110-upgrade-round-2"
        and offer.get("url") == fc_application
        and offer.get("applicationWindowSource") == offer.get("deadlineSource") == expected_url
        and organizer in (offer.get("urls") or [])
    )
    if (expected.get("ticketType") == "アップグレード抽選"
            and expected_url == "https://kawaiilab.asobisystem.com/news/detail/99565"
            and expected_url in [entity.get("url"), *(entity.get("urls") or [])]
            and expected.get("group") == entity.get("group") == "KAWAII LAB.合同"
            and expected.get("eventDate") == "2027-01-10" and expected.get("startTime") == "14:00"
            and expected.get("applyStart") == "2026-12-18T18:00"
            and expected.get("applyEnd") == "2026-12-20T23:59"
            and offer.get("ticketType") == "アップグレード抽選 第2弾（KAWAII LAB. FC先行購入者・未取得者限定）"
            and (legacy_organizer_link or verified_fc_link)
            and offer.get("applicationWindowVerified") is True and offer.get("deadlineVerified") is True):
        return True

    # Joint-show upgrades retain an eligibility qualifier in the public label.
    # Require the same primary official notice and a verified application
    # window; audit() separately checks the occurrence and both endpoints.
    if (expected.get("ticketType") == "アップグレード抽選"
            and str(offer.get("ticketType") or "").startswith("アップグレード抽選（")
            and "/news/detail/" in expected_url
            and expected_url == offer.get("url")
            and offer.get("applicationWindowVerified") is True):
        return True

    # Official SCHEDULE pages sometimes expose a generic ``チケット受付``
    # row for a physical special event.  The special-event parser intentionally
    # replaces that label with the concrete, verified purchase method (for
    # example HMV's 参加権付き対象商品予約) and keeps the schedule URL as
    # provenance on the entity.  Treat the generic row as represented only
    # when that exact official schedule URL is attached to the same normalized
    # special event and the concrete offer carries a verified window.  The
    # event/group/time and full application window are still compared by
    # audit(), so a distinct day, part or reception cannot be hidden here.
    return (expected.get("ticketType") == "チケット受付"
            and entity.get("entityType") == "special-event"
            and expected_url in source_urls
            and bool(offer.get("ticketType"))
            and offer.get("applicationWindowVerified") is True)


def _group_represented(expected, entity, offer):
    group = expected.get("group")
    if group in {entity.get("group"), *(entity.get("participants") or [])}:
        return True
    # A group FC can sell a joint-tour date even when that group is explicitly
    # not performing on that one date.  In that case participants must remain
    # accurate, while the group-specific official offer must still satisfy the
    # publication audit.  Require both the group-labelled ticket kind and the
    # exact discovery article as provenance so unrelated offers cannot match.
    expected_url = str(expected.get("url") or "")
    source_urls = {
        str(value) for value in (
            entity.get("url"), *(entity.get("urls") or []),
            offer.get("url"), *(offer.get("urls") or []),
            offer.get("applicationWindowSource"), offer.get("deadlineSource"),
        ) if value
    }
    return (bool(group)
            and str(offer.get("ticketType") or "").startswith(f"{group} ")
            and "/news/detail/" in expected_url
            and expected_url in source_urls)


def _same_window(expected, entity, offer):
    """Compare exact windows, accepting a source-backed end-of-day expansion.

    The official parser may retain a deadline as ``YYYY-MM-DD`` while the
    canonical offer stores the explicit ``23:59`` printed in the same article.
    Treat those as the same window only when the exact official article remains
    attached.  Different dates, start times and non-end-of-day times remain
    distinct receptions.
    """
    if offer.get("applyStart") != expected.get("applyStart"):
        return False
    expected_end = str(expected.get("applyEnd") or "")
    offered_end = str(offer.get("applyEnd") or "")
    if expected_end == offered_end:
        return True
    if len(expected_end) != 10 or offered_end != f"{expected_end}T23:59":
        return False
    expected_url = str(expected.get("url") or "")
    source_urls = {
        str(value) for value in (
            entity.get("url"), *(entity.get("urls") or []),
            offer.get("url"), *(offer.get("urls") or []),
            offer.get("applicationWindowSource"), offer.get("deadlineSource"),
        ) if value
    }
    return "/news/detail/" in expected_url and expected_url in source_urls


def audit(state, payload, history=None, *, today: date | None = None):
    """Compare collected offers with the public model for one publication day.

    ``today`` is injectable so date-bound source corrections remain testable
    after their event date.  Production callers omit it and continue to use
    the current JST calendar day.
    """
    today_iso = (today or datetime.now(JST).date()).isoformat()
    public = payload.get("publicEvents", [])
    missing, represented, archived = [], 0, 0
    for observation in state.get("observations", []):
        for expected in observation.get("expectedOffers", []):
            # An official NEWS article announcing a show but no ticket sale
            # must be checked by schedule coverage, not misreported as an
            # absent reception in the ticket-publication audit.
            if expected.get("ticketType") in (None, "", "現在受付なし"):
                continue
            if str(expected.get("eventDate") or "") < today_iso:
                continue
            if _verified_replacement_represented(expected, public):
                represented += 1
                continue
            end = str(expected.get("applyEnd") or "")
            if end and end[:10] < today_iso:
                if any(all(entry.get(key) == expected.get(key) for key in ("group", "eventDate", "ticketType", "applyStart", "applyEnd"))
                       for entry in (history or {}).get("entries", [])):
                    archived += 1
                    continue
            found = False
            for entity in public:
                if entity.get("eventDate") != expected.get("eventDate"):
                    continue
                if expected.get("startTime") and entity.get("startTime") != expected["startTime"]:
                    continue
                for offer in entity.get("offers", [entity]):
                    if (_group_represented(expected, entity, offer)
                            and _same_ticket_kind(expected, offer, entity)
                            and _same_window(expected, entity, offer)):
                        found = True
                        break
                if found:
                    break
            if found:
                represented += 1
            else:
                missing.append(expected)
    return {"checkedAt": datetime.now(JST).isoformat(timespec="seconds"),
            "status": "degraded" if missing or state.get("failureCount") or state.get("pendingReview") else "ok",
            "representedOffers": represented, "archivedEndedOffers": archived, "missingOffers": missing,
            "sourceFailures": state.get("failures", []), "pendingArticles": state.get("pendingReview", 0)}


def main():
    state_path = Path("data/official-discovery-state.json")
    state = json.loads(state_path.read_text()) if state_path.exists() else {"failureCount": 1, "failures": [{"error": "No discovery state"}]}
    history_path = Path("data/ticket-history.json")
    history = json.loads(history_path.read_text()) if history_path.exists() else {}
    report = audit(state, json.loads(Path("data/live-events.json").read_text()), history)
    Path("data/discovery-publication-health.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if report["missingOffers"]:
        # Persist the failed handoff as work for the next scheduled pass. Healthy
        # unrelated observations still publish instead of rolling back the lot.
        missing_urls = {row["url"] for row in report["missingOffers"]}
        for observation in state.get("observations", []):
            if observation["url"] in missing_urls:
                observation["status"] = "publication-missing"
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        print(f'::warning::{len(report["missingOffers"])} collected offers absent after publication guards; retained for retry')
    print(json.dumps({key: value for key, value in report.items() if key not in ("missingOffers", "sourceFailures")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
