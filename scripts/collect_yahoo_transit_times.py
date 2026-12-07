#!/usr/bin/env python3
"""Isolated timetable observations. Never writes production routing data."""
import argparse, collections, datetime as dt, hashlib, json, re, sqlite3, time, unicodedata
from pathlib import Path
from types import SimpleNamespace as NS
JST=dt.timezone(dt.timedelta(hours=9))

def read(p): return json.loads(Path(p).read_text(encoding="utf-8"))
def dump(x): return json.dumps(x,ensure_ascii=False,sort_keys=True)
def key(x): return hashlib.sha256(dump(x).encode()).hexdigest()
def write(p,x): Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def norm(x): return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(x or "")))
def title(x,k):
    v=x.get(k)
    return (v.get("ja") if isinstance(v,dict) else v) or x.get("dc:title") or ""
def clock(n): return f"{n//60%24:02d}:{n%60:02d}"
def minute(s):
    h,m=map(int,s.split(":"))
    return h*60+m if 0<=h<48 and 0<=m<60 else None

def plan(root, dates, operators):
    base=Path(root)/"data/transit"; manifest=read(base/"manifest.json")
    names={}; lines={}
    for op in manifest["operators"]:
        p=base/op/"entities.json"
        if not p.is_file(): continue
        ent=read(p)
        for s in ent.get("Station",[]): names[s.get("owl:sameAs")]=title(s,"odpt:stationTitle")
        for r in ent.get("Railway",[]):
            lines[r.get("owl:sameAs")]=title(r,"odpt:railwayTitle")
            for s in r.get("odpt:stationOrder",[]):
                sid=s.get("odpt:station"); name=title(s,"odpt:stationTitle")
                if sid and name and not names.get(sid): names[sid]=name
    v2=Path(root)/"data/transit-v2"
    idx=read(v2/"index.json"); jobs={}; skipped=collections.Counter(); targets=0
    for op, fn in idx["fragmentFiles"].items():
        if operators and op not in operators: continue
        for f in read(v2/fn)["fragments"]:
            stops=f.get("stops",[]); line=lines.get(f["railway"])
            cal=f.get("calendar","").split(":")[-1]
            if cal not in dates: skipped["calendar_not_configured"]+=1; continue
            day=dt.date.fromisoformat(dates[cal])
            inferred=f["sourceKind"]=="station-timetable-reconstruction"
            for a,b in zip(stops,stops[1:]):
                if not inferred and b[1] is not None: continue
                targets+=1
                if not line or not names.get(a[0]) or not names.get(b[0]):
                    skipped["missing_station_or_line_name"]+=1; continue
                dep=a[2]
                if not isinstance(dep,int) or not 180<=dep<1440:
                    skipped["unsupported_departure"]+=1; continue
                if names[a[0]]==names[b[0]]: skipped["same_station_name"]+=1; continue
                timestamp=dt.datetime.combine(day,dt.time(),JST)+dt.timedelta(minutes=dep)
                j={"from":names[a[0]],"to":names[b[0]],"departure":timestamp.isoformat(),"line":line,"railway":f["railway"],"from_id":a[0],"to_id":b[0],"operator":op,"calendar":cal}
                # Date is excluded from identity, but storage key includes it for dated observations.
                k=key(j); j=jobs.setdefault(k,{**j,"id":k,"targets":[]})
                t={"fragment":f["id"],"old_arrival":b[1],"old_departure":b[2],"basis":f["sourceKind"],"train_type":f.get("trainType"),"destination":f.get("destination",[])}
                if t not in j["targets"]: j["targets"].append(t)
    return {"targets":targets,"skipped":dict(skipped),"jobs":sorted(jobs.values(),key=lambda j:(j["operator"],j["railway"],j["departure"],j["from_id"],j["to_id"]))}

def endpoint(raw, kind):
    s=norm(raw); hits=list(re.finditer(r"(?<!\d)(\d{1,2}:\d{2})(?!\d)(着|発)?",s))
    tag="着" if kind=="arrival" else "発"
    values={minute(m.group(1)) for m in hits if m.group(2)==tag}
    if not values and len(hits)==1 and not hits[0].group(2): values={minute(hits[0].group(1))}
    values.discard(None)
    return next(iter(values)) if len(values)==1 else None

def match(job,result):
    if not getattr(result,"details",None): raise ValueError("No route details; stop on source or parser failure")
    expected=dt.datetime.fromisoformat(job["departure"]); dep=expected.hour*60+expected.minute
    choices={}
    for route in result.details:
        for leg in route.legs:
            if norm(leg.departure_station)!=norm(job["from"]) or norm(leg.arrival_station)!=norm(job["to"]): continue
            if norm(job["line"]) not in norm(leg.line_and_direction): continue
            d=endpoint(leg.departure_times,"departure"); a=endpoint(leg.arrival_times,"arrival")
            if d is None or a is None or d%1440!=dep or leg.intermediate_stops: continue
            elapsed=(a-d)%1440
            if not 0<=elapsed<=180: continue
            rec={"departure":clock(d),"arrival":clock(a),"arrival_day_offset":(dep+elapsed)//1440,"line_display":str(leg.line_and_direction)}
            choices[key(rec)]=rec
    if len(choices)!=1: return {"status":"ambiguous" if choices else "not_found","observations":[]}
    return {"status":"candidate" if len(job["targets"])==1 else "ambiguous_target","observations":list(choices.values()) if len(job["targets"])==1 else []}

def fetch(j):
    from norikae import search_transit_route
    return search_transit_route(j["from"],j["to"],departure=dt.datetime.fromisoformat(j["departure"]))

def collect(queue,db_path,limit,search=fetch):
    if not 1<=limit<=5: raise ValueError("limit must be 1..5")
    db=sqlite3.connect(db_path); n=0; counts=collections.Counter()
    db.execute("CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, job TEXT NOT NULL, result TEXT NOT NULL, collected_at TEXT NOT NULL)")
    try:
        for j in queue["jobs"]:
            if n>=limit: break
            if db.execute("SELECT 1 FROM observations WHERE id=?",(j["id"],)).fetchone(): continue
            if n: time.sleep(15)
            result=match(j,search(j))
            db.execute("INSERT INTO observations VALUES (?,?,?,?)",(j["id"],dump(j),dump(result),dt.datetime.now(JST).isoformat()))
            db.commit(); counts[result["status"]]+=1; n+=1
        return {"requests":n,"statuses":dict(counts)}
    finally: db.close()

def self_test():
    j={"from":"目黒","to":"不動前","departure":"2026-12-09T10:00:00+09:00","line":"目黒線","targets":[{}]}
    leg=NS(departure_station="目黒",arrival_station="不動前",departure_times="10:00 発",arrival_times="10:01 着 10:02 発",line_and_direction="東急目黒線 各停",intermediate_stops=[])
    r=NS(details=[NS(legs=[leg])])
    assert match(j,r)["observations"][0]["arrival"]=="10:01"
    assert match(j,r)["status"]=="candidate"
    assert match({**j,"targets":[{},{}]},r)["status"]=="ambiguous_target"
    assert endpoint("10:02 発","arrival") is None
    leg.line_and_direction="別線"
    assert match(j,r)["status"]=="not_found"
    print("synthetic checks passed")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo",default="."); p.add_argument("--operator",action="append")
    p.add_argument("--weekday"); p.add_argument("--holiday")
    p.add_argument("--output",default="collector-output")
    p.add_argument("--live",action="store_true"); p.add_argument("--limit",type=int,default=1)
    p.add_argument("--test",action="store_true")
    a=p.parse_args()
    if a.test: self_test(); return
    if not a.weekday or not a.holiday: p.error("explicit service dates are required")
    if dt.date.fromisoformat(a.weekday).weekday()>4 or dt.date.fromisoformat(a.holiday).weekday()<5: p.error("invalid weekday or weekend")
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    q=plan(a.repo,{"Weekday":a.weekday,"SaturdayHoliday":a.holiday},a.operator)
    stats={"targets":q["targets"],"queued":len(q["jobs"]),"skipped":q["skipped"],"by_railway":dict(collections.Counter(j["railway"] for j in q["jobs"])),"production_updated":False}
    write(out/"report.json",stats); print(dump(stats))
    if a.live:
        if not q["jobs"]: raise RuntimeError("No collection targets")
        stats.update(collect(q,out/"observations.sqlite",a.limit))
        write(out/"report.json",stats); print(dump(stats))
if __name__=="__main__": main()
