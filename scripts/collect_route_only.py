#!/usr/bin/env python3
"""Collect route-only observations. Never promote third-party observations to verified patterns."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
from types import SimpleNamespace as NS
import unicodedata

# Rotate the priority corridors; the queue is extensible without code changes.
DEFAULT_PAIRS = [
    ["八潮", "日吉"], ["日吉", "八潮"],
    ["和光市", "横浜"], ["横浜", "和光市"],
    ["中央林間", "押上"], ["押上", "中央林間"],
    ["中目黒", "南栗橋"], ["南栗橋", "中目黒"],
    ["代々木上原", "唐木田"], ["唐木田", "代々木上原"],
    ["新木場", "小手指"], ["小手指", "新木場"],
]
JST = dt.timezone(dt.timedelta(hours=9))

def clean(value):
    if not isinstance(value, str):
        raise ValueError("Unexpected adapter field type")
    s = unicodedata.normalize("NFKC", value).strip()
    if not s or len(s) > 240 or re.search(r"\d{1,2}:\d{2}|\d{1,2}時\d{1,2}分", s):
        raise ValueError("Missing or time-bearing route field")
    return s

def station_key(value):
    return re.sub(r"\s+", "", re.split(r"[（(<〈]", clean(value), 1)[0])

def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()

def parse_fare(raw):
    # Accept a single explicit yen total, never sum segments or guess the fare type.
    if not isinstance(raw, str):
        return None
    raw = unicodedata.normalize("NFKC", raw).strip()
    m = re.fullmatch(r"(?:(IC(?:優先|運賃)?|きっぷ(?:優先|運賃)?|切符(?:優先|運賃)?|現金(?:優先|運賃)?|運賃|合計)\s*[:：]?\s*)?([0-9][0-9,]*)\s*円", raw)
    if not m:
        return None
    amount = int(m.group(2).replace(",", ""))
    if not 0 < amount <= 1000000:
        return None
    label = m.group(1) or ""
    kind = "ic_priority" if label.startswith("IC") else "ticket_priority" if label.startswith(("きっぷ","切符","現金")) else "unspecified"
    return {"yen": amount, "kind": kind}

def extract(pair, result):
    """Only retain route structure. Do not infer through-service or number of transfers."""
    details = getattr(result, "details", None)
    if not details:
        raise ValueError("No route details: source unavailable or parser changed")
    routes = {}
    for detail in details:
        legs = []
        for leg in getattr(detail, "legs", []):
            a = clean(leg.departure_station)
            b = clean(leg.arrival_station)
            line = clean(leg.line_and_direction)
            legs.append({"from": a, "to": b, "line_display": line})
        if not legs:
            continue
        if station_key(legs[0]["from"]) != station_key(pair[0]) or station_key(legs[-1]["to"]) != station_key(pair[1]):
            continue
        fare = parse_fare(getattr(detail, "fare", None))
        if fare is None:
            continue
        route = {"legs": legs, "fare": fare}
        routes[digest(route)] = route
    if not routes:
        raise ValueError("No matching endpoint route; no observation recorded")
    return routes

def collect(pairs, state, search):
    # One source request per execution. Stable rotation across runs.
    jobs = state.setdefault("jobs", {})
    def priority(p):
        job = jobs.get(digest(p), {})
        rows = job.get("observations", {}).values()
        has_fare = any(isinstance(r.get("fare"), dict) for r in rows)
        return (has_fare, job.get("checked_on", ""), pairs.index(p))
    pair = min(pairs, key=priority)
    key = digest(pair)
    routes = extract(pair, search(*pair))
    old = jobs.get(key, {"pair": pair, "observations": {}})
    # Replace old fare for the same exact route and fare kind; preserve other routes.
    for rid, row in routes.items():
        row["fare_checked_on"] = dt.datetime.now(JST).date().isoformat()
        for k, prev in list(old["observations"].items()):
            if prev.get("legs") == row["legs"] and (not prev.get("fare") or prev["fare"].get("kind") == row["fare"]["kind"]):
                del old["observations"][k]
        old["observations"][rid] = row
    old["checked_on"] = dt.datetime.now(JST).isoformat(timespec="seconds")
    jobs[key] = old
    return {"pair": pair, "observed": len(routes), "unique_total": len(old["observations"]), "pairs_checked": len(jobs)}

def self_test():
    leg = NS(departure_station="八潮", arrival_station="北千住",
             line_and_direction="つくばエクスプレス", departure_times="10:00")
    leg2 = NS(departure_station="北千住", arrival_station="日吉",
              line_and_direction="test", arrival_times="11:00")
    result = NS(details=[NS(legs=[leg, leg2], fare="IC優先： 1,234 円"), NS(legs=[leg, leg2], fare="IC優先： 1,234 円")])
    assert parse_fare("IC優先： 1,234 円") == {"yen":1234,"kind":"ic_priority"}
    assert parse_fare("440 円") == {"yen":440,"kind":"unspecified"}
    assert parse_fare("きっぷ優先： 450 円") == {"yen":450,"kind":"ticket_priority"}
    assert parse_fare("440 円 + 200 円") is None
    assert parse_fare(None) is None
    state = {"version": 1, "source": "yahoo-transit-third-party", "jobs": {}}
    stats = collect([["八潮","日吉"]], state, lambda *_: result)
    assert stats["observed"] == 1 and stats["unique_total"] == 1
    collect([["八潮","日吉"]], state, lambda *_: result)
    assert len(next(iter(state["jobs"].values()))["observations"]) == 1
    serialized = json.dumps(state, ensure_ascii=False)
    assert "10:00" not in serialized and "11:00" not in serialized
    for bad in (NS(details=[]), NS(details=[NS(legs=[leg2],fare="100 円")]), NS(details=[NS(legs=[leg,leg2],fare="不明")])):
        try:
            extract(["八潮","日吉"], bad)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid result accepted")
    print("Route-only synthetic tests passed")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--pairs", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/route-only-review/observations.json"))
    args = parser.parse_args()
    if args.test:
        self_test()
        return
    pairs = json.loads(args.pairs.read_text(encoding="utf-8")) if args.pairs else DEFAULT_PAIRS
    if not isinstance(pairs, list) or not pairs or any(not isinstance(p, list) or len(p)!=2 or station_key(p[0])==station_key(p[1]) for p in pairs):
        raise ValueError("Invalid station-pair queue")
    state = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {"version":1,"source":"yahoo-transit-third-party","jobs":{}}
    if state.get("version") != 1 or state.get("source") != "yahoo-transit-third-party":
        raise ValueError("Unexpected observation schema")
    from norikae import search_transit_route
    # The source requires a search date/time; it is not saved as train data.
    def search(a,b):
        return search_transit_route(a,b,departure=dt.datetime.now(JST))
    stats = collect(pairs,state,search)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    tmp = args.output.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    os.replace(tmp,args.output)
    print(json.dumps(stats,ensure_ascii=False))

if __name__ == "__main__":
    main()
