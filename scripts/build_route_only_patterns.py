#!/usr/bin/env python3
"""Build compact, time-free stopping patterns from the existing audited snapshot."""
import collections, hashlib, json, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]
def load(p): return json.loads(p.read_text(encoding="utf-8"))
def station_key(s):
    return re.split(r'[〈（(]', s or '', maxsplit=1)[0].strip()
def main():
    base=ROOT/"data/transit"; v2=ROOT/"data/transit-v2"
    manifest=load(base/"manifest.json"); line_stations={}; names={}
    for op in manifest["operators"]:
        p=base/op/"entities.json"
        if not p.exists(): continue
        d=load(p)
        for s in d.get("Station",[]):
            names[s.get("owl:sameAs")]=(s.get("odpt:stationTitle") or {}).get("ja") or s.get("dc:title")
        for r in d.get("Railway",[]):
            order=r.get("odpt:stationOrder",[])
            line_stations[r["owl:sameAs"]]=[s["odpt:station"] for s in order]
            for s in order:
                names.setdefault(s["odpt:station"],(s.get("odpt:stationTitle") or {}).get("ja"))
    idx=load(v2/"index.json"); fs={}; patterns=set(); rejected=collections.Counter()
    def path(f):
        l=f.get("railway"); allowed=line_stations.get(l,[])
        lookup=collections.defaultdict(list)
        for sid in allowed: lookup[station_key(names.get(sid))].append(sid)
        seq=[]
        for s in f.get("stops",[]):
            if not s: continue
            sid=s[0]
            if sid not in allowed:
                name=station_key(names.get(sid))
                candidates=lookup.get(name,[]) if name else []
                # Alias mapping is scoped to the known line, never global name matching.
                if len(candidates)!=1: return ()
                sid=candidates[0]
            seq.append((sid,l))
        if len(seq)<2: return ()
        return tuple(seq)
    for fn in idx["fragmentFiles"].values():
        for f in load(v2/fn)["fragments"]:
            seq=path(f)
            if not seq:
                rejected["unmapped_fragment"]+=1
                continue
            fs[f["id"]]=(seq,f.get("sourceKind"))
            if f.get("sourceKind")=="exact-train-timetable": patterns.add(seq)
    nexts=collections.defaultdict(set); prevs=collections.defaultdict(set)
    for e in load(v2/"same-train-edges.json")["edges"]:
        a,b=e["fromFragment"],e["toFragment"]
        if e.get("classification")!="same-train" or e.get("identityLevel") not in {"authoritative","evidence-backed"}: continue
        if a not in fs or b not in fs: continue
        x,y=fs[a][0][-1],fs[b][0][0]
        if x[0]!=y[0] and (not names.get(x[0]) or station_key(names.get(x[0]))!=station_key(names.get(y[0]))):
            rejected["nonmatching_boundary"]+=1; continue
        nexts[a].add(b); prevs[b].add(a)
    # Only preserve unique, audited directed continuations; no use of times or inferred junctions.
    links={a:next(iter(bs)) for a,bs in nexts.items() if len(bs)==1 and len(prevs[next(iter(bs))])==1}
    incoming=set(links.values())
    for a in links:
        if a in incoming: continue
        seq=list(fs[a][0]); visited={a}; b=a
        while b in links and links[b] not in visited:
            b=links[b]; visited.add(b); nxt=fs[b][0]
            seq.extend(nxt[1:] if seq[-1]==nxt[0] else nxt)
        if len({l for _,l in seq})>1: patterns.add(tuple(seq))
    # Remove redundant contiguous subpatterns, preserving direction and all line changes.
    byfirst=collections.defaultdict(list); keep=[]
    for seq in sorted(patterns,key=lambda s:(-len(s),s)):
        if any(other[i:i+len(seq)]==seq for other,i in byfirst[seq[0]]): continue
        keep.append(seq)
        for i,s in enumerate(seq): byfirst[s].append((seq,i))
    out={"version":1,"sourceSnapshot":idx.get("generatedAt"),"patterns":[{"id":hashlib.sha256(json.dumps(s,ensure_ascii=False).encode()).hexdigest()[:20],"stops":s} for s in keep],"audit":{"patterns":len(keep),"throughPatterns":sum(len({l for _,l in s})>1 for s in keep),"rejected":dict(rejected)}}
    dest=ROOT/"data/route-only/patterns.json"; dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf-8")
    print(json.dumps(out["audit"],ensure_ascii=False))
if __name__=="__main__": main()
