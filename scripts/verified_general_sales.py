"""Restore reviewed sale observations on their exact existing performance.

This runs after physical-performance normalization. Acquisition refreshes and
Ohanami's legacy two-show correction cannot erase the reviewed sale record.
Newer observations on the same ticket URL take precedence over review status.
"""
from copy import deepcopy
import json
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

REGISTRY = Path(__file__).resolve().parents[1] / 'data/verified-general-sales.json'


def ticket_key(url):
    parts = urlsplit(str(url or ''))
    params = dict(parse_qsl(parts.query))
    if parts.hostname in ('t.pia.jp', 'ticket.pia.jp'):
        if any(params.get(k) for k in ('eventCd', 'rlsCd', 'lotRlsCd')):
            return tuple(params.get(k, '') for k in ('eventCd', 'rlsCd', 'lotRlsCd'))
    return str(url or '')


def matches_scope(event, row):
    if row.get('eventScope') == 'external':
        # Never convert a similarly named external listing into a ticketed
        # performance unless it carries the exact group-official schedule URL.
        source = row.get('officialScheduleUrl')
        return bool(source and event.get('eventScope') == 'external'
                    and source in [event.get('url'), event.get('officialScheduleUrl'),
                                   *(event.get('urls') or [])])
    return event.get('entityType') == 'performance'


def apply_verified_general_sales(events, observations=None):
    observations = observations if observations is not None else json.loads(REGISTRY.read_text())['observations']
    for row in observations:
        matches = [e for e in events if matches_scope(e, row)
                   and e.get('group') == row['group'] and e.get('eventDate') == row['eventDate']
                   and e.get('startTime') == row['startTime']
                   and row['titleContains'] in str(e.get('eventTitle') or e.get('title') or '')]
        if not matches:
            continue  # Do not invent a performance if collection no longer has it.
        if len(matches) != 1:
            raise ValueError('Ambiguous reviewed general sale: ' + row['id'])
        event = matches[0]
        if row.get('eventScope') == 'external':
            event['entityType'] = 'performance'
        offers = event.setdefault('offers', [])
        review = deepcopy(row['offer'])
        review['sourceRowId'] = row['id']
        review['sourceChannel'] = 'verified-general-sale'
        exact = [o for o in offers if o.get('provider') == review['provider']
                 and ticket_key(o.get('url')) == ticket_key(review['url'])]
        promoter = [o for o in offers if o.get('provider') == review['provider']
                    and o.get('sourceChannel') == 'promoter-general-sale'
                    and o.get('applyStart') == review['applyStart']
                    and o not in exact]
        # Prefer the live seller's exact offer when a promoter's summary for
        # that same window also exists. Never merge a different seller/round.
        exact.sort(key=lambda o: str(o.get('sourceObservedAt') or ''), reverse=True)
        existing = next(iter(exact or promoter), None)
        if existing is None:
            offers.append(review)
        else:
            # Pia rows can carry a verified deadline without an observation
            # timestamp. A pre-sale review must not reset this same sale to
            # "upcoming" or supply its old timestamp as the seller's evidence.
            keep_pia_status = (
                bool(exact) and existing.get('sourceType') == 'pia'
                and review['provider'] == 'pia' and review['applicationStatus'] == 'upcoming'
                and not existing.get('sourceObservedAt')
                and existing.get('applyStart') == review.get('applyStart')
                and existing.get('applicationStatus') in {'open', 'sold_out', 'ended', 'closed'}
                and existing.get('deadlineVerified') and existing.get('applyEnd')
                and ticket_key(existing.get('deadlineSource')) == ticket_key(review['url'])
            )
            for key, value in review.items():
                if keep_pia_status and key in {'sourceObservedAt', 'sourceChannel'}:
                    continue
                if not existing.get(key) and value is not None:
                    existing[key] = value
            if existing.get('sourceChannel') == 'promoter-general-sale':
                existing['url'] = review['url']
                existing['ticketType'] = review['ticketType']
            if not keep_pia_status and str(existing.get('sourceObservedAt') or '') <= review['sourceObservedAt']:
                existing['applicationStatus'] = review['applicationStatus']
                existing['sourceObservedAt'] = review['sourceObservedAt']
            existing['urls'] = list(dict.fromkeys(u for u in [
                existing['url'], *(existing.get('urls') or []), *(review.get('urls') or []),
                *(u for o in [*exact, *promoter] for u in [o.get('url'), *(o.get('urls') or [])]),
            ] if u))
            redundant = {id(o) for o in [*exact, *promoter] if o is not existing}
            offers[:] = [o for o in offers if id(o) not in redundant]
        event['ticketType'] = '複数受付' if len(offers) > 1 else offers[0]['ticketType']
        event['applicationDisplayMode'] = 'offers'
        event['applicationStatus'] = 'offers'
    return events
