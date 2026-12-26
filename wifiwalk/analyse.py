"""A walk's log -> rooms with their levels, gaps and a judgement. No device, no drawing."""
import json, statistics

SILENT = -95                 # a box that a scan didn't hear counts as this
STRONG, FINE, WEAK = -65, -72, -80
WORDS = ["none", "poor", "weak", "fine", "strong"]
MIN_GAP_S = 8                # shorter ones are one slow answer


def load(path):
    out = []
    with open(path) as f:
        for l in f:
            try:
                out.append(json.loads(l))
            except ValueError:                        # the last line of a run that was cut off
                pass
    return sorted(out, key=lambda e: e["at"])


def grade(five, two, has5=True):
    """How good a network is in a room, 0-4, from its best level on 5 (or 6) and on 2.4 GHz. None = it wasn't measured.
    Rules of thumb: 5 GHz is what makes a place fast; 2.4 GHz alone is never more than "weak" when 5 could have been heard."""
    if five is None and two is None:
        return None
    five, two = SILENT if five is None else five, SILENT if two is None else two
    if not has5:                                      # the Glass hears 2.4 GHz only: judged on that alone
        return 4 if two >= STRONG else 3 if two >= FINE else 2 if two >= WEAK else 1 if two > SILENT else 0
    if five >= STRONG:
        return 4
    if five >= FINE:
        return 3
    if five >= WEAK or two >= FINE:
        return 2
    return 1 if max(five, two) > SILENT else 0


def segments(ev, end):
    """[(room, floor, from, to)] in the order of the walk."""
    names, floor, out = {}, None, []
    for e in ev:
        if e["k"] == "fix":
            names[e["room"]] = e
    floors = {}
    for e in (e for e in ev if e["k"] == "room"):
        if e.get("floor"):
            floor = e["floor"]
        if not e["room"]:                             # "upstairs": the rooms after it
            out.append([None, floor, e["at"], None])
            continue
        fix = names.get(e["room"], {})
        room = fix.get("as") or e["room"]
        f = fix.get("floor") or e.get("floor") or floors.get(room) or floor
        if fix.get("floor") or e.get("floor") or room not in floors:
            floors[room] = f
        out.append([room, f, e["at"], None])
    for a, b in zip(out, out[1:] + [[None, None, end, None]]):
        a[3] = b[2]
    return [(r, floors.get(r), a, b) for r, _, a, b in out if r]


def analyse(ev, boxes):
    start = next((e["at"] for e in ev if e["k"] == "start"), ev[0]["at"])
    end = next((e["at"] for e in ev if e["k"] == "stop"), ev[-1]["at"])
    seg = segments(ev, end)
    meters = {m: sum(e["k"] == "scan" and e["meter"] == m for e in ev) for m in ("phone", "glass")}
    links = {m: sum(e["k"] == "link" and e["meter"] == m for e in ev) for m in ("phone", "glass")}
    meter = "phone" if meters["phone"] or links["phone"] else "glass" if meters["glass"] or links["glass"] else None
    has5 = meter != "glass"
    gaps = [(e["at"], e["end"] or end, e["meter"], e.get("why", "")) for e in ev if e["k"] == "gap"]
    closed = {(e["meter"], e["at"]) for e in ev if e["k"] == "gap"}
    gaps += [(e["at"], end, e["meter"], e.get("why", "")) for e in ev if e["k"] == "lost" and (e["meter"], e["at"]) not in closed]
    away = []                                         # the phone answers, but isn't on the Wi-Fi: also a gap
    for e in ev:
        if e["k"] == "link" and e["meter"] == meter:
            if e["box"] is None:
                if away and away[-1][1] is None:
                    pass
                else:
                    away.append([e["at"], None])
            elif away and away[-1][1] is None:
                away[-1][1] = e["at"]
    gaps += [(a, b or end, meter, "not connected") for a, b in away]
    gaps = sorted(g for g in gaps if g[1] - g[0] >= MIN_GAP_S)

    def room_at(t):
        return next((r for r, _, a, b in seg if a <= t < b), None)
    order = list(dict.fromkeys(r for r, *_ in seg))
    rooms = []
    for name in order:
        spans = [(a + 1.5, b - 1.5) for r, _, a, b in seg if r == name]
        inside = lambda e: any(a <= e["at"] <= b for a, b in spans)
        mine = [e for e in ev if e.get("meter") == meter and inside(e)]
        scans, link = [e for e in mine if e["k"] == "scan"], [e for e in mine if e["k"] == "link" and e.get("box") and e.get("dbm")]
        lev, heard = {}, {}
        for s in scans:
            for l in s["levels"]:
                lev.setdefault((l["net"], l["box"], l["band"]), []).append(l["dbm"])
        levels = {}
        for k, v in lev.items():
            heard[k] = len(v) / len(scans)
            levels[k] = round(statistics.median(v + [SILENT] * (len(scans) - len(v))))      # judged as shown
            if levels[k] == SILENT:                   # heard now and then: just above silence
                levels[k] = min(max(v), -86)
        for l in link:                                # without a scan the connection itself is all there is
            k = l["net"], l["box"], l.get("band") or "2.4"
            if k not in lev:
                levels[k] = round(statistics.median(x["dbm"] for x in link if (x["net"], x["box"], x.get("band") or "2.4") == k))
        best = {}
        for net in boxes.nets:
            live = {k: v for k, v in levels.items() if k[0] == net and k[1] != "switched-off"}
            f = max((v for k, v in live.items() if k[2] != "2.4"), default=SILENT if scans else None)
            t = max((v for k, v in live.items() if k[2] == "2.4"), default=SILENT if scans else None)
            if net == boxes.nets[0] and not scans and not live:
                f = t = None
            g = grade(f if has5 else None, t, has5)
            best[net] = {"5": f if has5 else None, "2.4": t, "grade": g, "box": max(live, key=live.get)[1] if live else None}
        p = [e for e in mine if e["k"] == "ping"]
        sent, got, ms = sum(e["sent"] for e in p), sum(e["got"] for e in p), [x for e in p for x in e["ms"]]
        sp = [e["mbit"] for e in mine if e["k"] == "speed"]
        rate = [e["mbit"] for e in link if e.get("mbit")]
        cut = [(max(a, g0), min(b, g1)) for r, _, a, b in seg if r == name for g0, g1, m, _ in gaps if m == meter and g0 < b and g1 > a]
        rooms.append({"room": name, "floor": next(f for r, f, *_ in seg if r == name), "secs": round(sum(b - a for r, _, a, b in seg if r == name)),
                      "scans": len(scans), "levels": levels, "heard": heard, "best": best, "gap": round(sum(b - a for a, b in cut if b - a > 2)),
                      "loss": 100 * (sent - got) / sent if sent else None, "pings": sent, "ms": statistics.median(ms) if ms else None,
                      "speed": statistics.median(sp) if sp else None, "rate": statistics.median(rate) if rate else None,
                      "pictures": [e["path"] for e in ev if e["k"] == "picture" and inside(e)]})
    worst = lambda r: tuple((-1 if r["best"][n]["grade"] is None else r["best"][n]["grade"], max(r["best"][n]["5"] or SILENT, (r["best"][n]["2.4"] or SILENT) - 8))
                            for n in reversed(boxes.nets))
    rooms.sort(key=lambda r: (all(b["grade"] is None for b in r["best"].values()), worst(r)))
    t = [e["at"] for e in ev if e["k"] == "scan" and e["meter"] == meter]
    return {"test": any(e.get("test") for e in ev if e["k"] == "start"), "start": start, "end": end, "meter": meter, "has5": has5, "rooms": rooms, "seg": seg,
            "gaps": [{"from": a, "to": b, "meter": m, "why": w, "room": room_at(a), "until": room_at(b)} for a, b, m, w in gaps],
            "scan_every": statistics.median(b - a for a, b in zip(t, t[1:])) if len(t) > 2 else None,
            "others": max((e.get("others", 0) for e in ev if e["k"] == "scan"), default=0),
            "words": [e for e in ev if e["k"] == "words"], "unheard": [e for e in ev if e["k"] == "unheard"],
            "views": [e for e in ev if e["k"] == "view"], "trouble": [e for e in ev if e["k"] == "trouble"],
            "strangers": sorted({(l["box"], l["net"]) for e in ev if e["k"] == "scan" for l in e["levels"] if l["box"].startswith(("unknown-", "switched-off"))}),
            "room_at": room_at}


def names(l):
    l = list(l)
    return l[0] if len(l) == 1 else ", ".join(l[:-1]) + " and " + l[-1]


def verdict(a, boxes):
    """One sentence: would the other network do alone? With one network only: does it reach every room?"""
    now, new = boxes.nets[0], boxes.nets[-1]
    maker, old = (boxes.instead or boxes.today)["maker"], boxes.today["maker"]
    alone = f"The {maker} alone" if new != now else f"The {maker}"
    r = [x for x in a["rooms"] if x["best"][new]["grade"] is not None]
    if not a["rooms"]:
        return "No room was named, so nothing can be said about places yet."
    if not r:
        return f"{new} was not measured on this walk, so nothing can be said about the {maker}."
    g = lambda x, n: x["best"][n]["grade"]
    bad = [x for x in r if g(x, new) <= 2]
    worse = [x["room"] for x in bad if (g(x, now) or 0) > g(x, new)]
    same = [x["room"] for x in bad if (g(x, now) or 0) <= g(x, new)]
    miss = len(a["rooms"]) - len(r)
    tail = f" ({miss} room{'s' if miss > 1 else ''} not measured)" if miss else ""
    if not bad:
        return f"{alone} reaches all {len(r)} measured rooms well" + (f": by signal, the {old} isn't needed" if new != now else "") + tail + "."
    ok = len(r) - len(bad)
    s = f"{alone} reaches {ok} of {len(r)} rooms well"
    if worse:
        s += f"; without the {old} it gets worse in {names(worse)}"
    if same:
        s += f"; {names(same)} {'is' if len(same) == 1 else 'are'} {'also ' if worse else ''}weak" + (", but no better today" if new != now else "")
    return s + tail + "."
