"""The report: a table in Markdown and one picture (SVG -> PNG)."""
import html, os, shutil, subprocess, time

from .analyse import FINE, SILENT, STRONG, WEAK, WORDS, names, verdict

INK, SOFT, GRID, SURFACE = "#191919", "#666666", "#e3e3e3", "#ffffff"
COLOURS = "#257de0", "#f47230"            # the network in use today, and the other one
STATUS = {4: ("#0aac23", "\u2713"), 3: ("#0aac23", "\u2713"), 2: ("#fbb315", "!"), 1: ("#dc3c3d", "\u2715"), 0: ("#dc3c3d", "\u2715"), None: ("#b5b5b5", "?")}


def columns(boxes):
    """What the two judgements are called: [(network, heading)]."""
    return [(boxes.nets[0], f"Today ({boxes.nets[0]})")] + ([(boxes.nets[1], f"{boxes.instead['maker'].capitalize()} alone")] if boxes.instead else [])


def word(g):
    return "not measured" if g is None else WORDS[g]


def lvl(v):
    return "?" if v is None else "\u2013" if v <= SILENT else f"{v:.0f}".replace("-", "\u2212")


def clock(t):
    return time.strftime("%H:%M:%S", time.localtime(t))


def table(a, boxes):
    cols = [b for b in boxes.conf["boxes"]]
    head = ["Room", "Floor"] + [h for _, h in columns(boxes)] + [f"{b['name']}" for b in cols] + ["Lost", "Delay", "Speed"]
    rows = []
    for r in a["rooms"]:
        L = r["levels"]
        def cell(b):
            f = max((v for (n, i, bd), v in L.items() if i == b["id"] and bd != "2.4"), default=SILENT if r["scans"] else None)
            t = L.get((b["net"], b["id"], "2.4"), SILENT if r["scans"] else None)
            return f"{lvl(f)} / {lvl(t)}" if a["has5"] else lvl(t)
        rows.append([r["room"], r["floor"] or "?"] + ["**" * (n == boxes.nets[-1]) + word(r["best"][n]["grade"]) + "**" * (n == boxes.nets[-1]) for n in boxes.nets] + [cell(b) for b in cols]
                    + ["?" if r["loss"] is None else f"{r['loss']:.0f} %", "?" if r["ms"] is None else f"{r['ms']:.0f} ms",
                       "\u2013" if r["speed"] is None else f"{r['speed']:.0f} Mbit/s"])
    return "\n".join("| " + " | ".join(x) + " |" for x in [head, ["---"] * len(head)] + rows)


def markdown(a, boxes, png=None):
    today, old = boxes.nets[0], boxes.today["maker"]
    m = {"phone": "the phone (2.4 + 5 GHz)", "glass": "the Glass (2.4 GHz only)", None: "no device"}[a["meter"]]
    out = [f"# {'TEST with made-up data: ' if a['test'] else ''}Wi-Fi walk, {time.strftime('%Y-%m-%d %H:%M', time.localtime(a['start']))}", "",
           f"**{verdict(a, boxes)}**", ""]
    if a["rooms"]:
        weak = [r["room"] for r in a["rooms"] if r["best"][today]["grade"] is not None and r["best"][today]["grade"] <= 2]
        out += [f"Weak today, with the {old}: {names(weak) if weak else 'none of the measured rooms'}.", ""]
        out += ["Weakest first. Levels in dBm" + (", 5 GHz / 2.4 GHz" if a["has5"] else ", 2.4 GHz") + " (nearer 0 is stronger; \u2013 = not heard).", "", table(a, boxes), ""]
    if a["gaps"]:
        out += ["## Where it broke off"]
        for g in a["gaps"]:
            who = {"phone": "phone", "glass": "Glass"}[g["meter"]]
            where = f"in {g['room']}" if g["room"] else "before the first room"
            if g["until"] and g["until"] != g["room"]:
                where += f", back in {g['until']}"
            out.append(f"- {clock(g['from'])}: no contact with the {who} for {g['to'] - g['from']:.0f} s, {where} ({g['why']})")
        out.append("")
    bad = [v for v in a["views"] if v["what"] == "end" and v.get("problem")]
    if bad:
        out += [f"- {clock(v['at'])}: the Glass's live view ended by itself in {a['room_at'](v['at'] - 3) or 'no named room'}: {v['why']}" for v in bad] + [""]
    notes = [f"Measured with {m}, {(a['end'] - a['start']) / 60:.0f} min" + (f", a new scan about every {a['scan_every']:.0f} s" if a["scan_every"] else "") + ".",
             f"strong = 5 GHz at {STRONG} dBm or better, fine = {FINE}, weak = {WEAK} or only 2.4 GHz, poor = less, none = not heard. Rules of thumb, not a standard."
             if a["has5"] else f"The Glass hears 2.4 GHz only, so this says nothing about 5 GHz. strong = {STRONG} dBm or better, fine = {FINE}, weak = {WEAK}, poor = less.",
             "These are signal levels. Boxes that are joined to each other by Wi-Fi (a mesh) also share that link, and a walk doesn't measure it."]
    if any(r["speed"] for r in a["rooms"]):
        notes.append("Speed = a download of 3 s to the phone. From a computer on the same Wi-Fi it is no internet speed: compare rooms with each other.")
    thin = [r["room"] for r in a["rooms"] if r["scans"] < 2]
    if thin and a["meter"] == "phone":
        notes.append(f"Fewer than two scans in {names(thin)}: stay there 15 s for a better number.")
    if a["meter"] == "glass" and any(not r["scans"] for r in a["rooms"]):
        notes.append("Without a fresh scan the Glass knows only its own connection.")
    for b, n in a["strangers"]:
        notes.append(f"A box that was meant to be off ({boxes.off['name']}) still sends {n}." if b == "switched-off" else f"A box that is not in the settings sends {n}.")
    if a["words"]:
        notes.append("Heard, but not taken for a room: " + "; ".join(f"{clock(e['at'])} \"{e['text']}\"" for e in a["words"][:12]) + ". If one is: `wifi-walk room <name> --at HH:MM:SS`, then `wifi-walk report`.")
    if a["unheard"]:
        notes.append(f"{len(a['unheard'])} sentence(s) from the Glass got lost ({', '.join(clock(e['at']) for e in a['unheard'][:5])}).")
    if a["others"]:
        notes.append(f"Up to {a['others']} other networks were in the air at once (counted, not stored).")
    if a["trouble"]:
        notes.append(f"Trouble while measuring, {len(a['trouble'])} time(s), first: {a['trouble'][0]['what']}")
    out += ["## Notes"] + ["- " + n for n in notes]
    if png:
        out += ["", f"Picture: {png}"]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ picture
W, LEFT, X0, X1, ROW, C1, C2, C3 = 1320, 40, 250, 800, 62, 830, 985, 1140
LO, HI = -95, -30


def wrap(s, n):
    out, line = [], ""
    for w in s.split():
        if len(line) + len(w) + 1 > n:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    return out + [line]


def picture(a, boxes, path):
    """Rooms floor by floor, weakest first. One scale (dBm): dots = the best box of each network, filled 5 GHz, hollow 2.4 GHz."""
    e, y, NET = [], 0, dict(zip(boxes.nets, COLOURS))
    today, last = boxes.nets[0], boxes.nets[-1]
    def text(x, y, s, size=16, fill=INK, weight=400, anchor="start"):
        e.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" text-anchor="{anchor}">{html.escape(str(s))}</text>')
    x = lambda v: X0 + (min(max(v, LO), HI) - LO) / (HI - LO) * (X1 - X0)
    def dot(cx, cy, net, hollow):
        e.append(f'<circle cx="{cx:.1f}" cy="{cy}" r="9" fill="{SURFACE}"/>')
        e.append(f'<circle cx="{cx:.1f}" cy="{cy}" r="{5.5 if hollow else 7}" fill="{SURFACE if hollow else NET[net]}" stroke="{NET[net]}" stroke-width="{3 if hollow else 0}"/>')
    def chip(cx, cy, g):
        c, icon = STATUS[g]
        e.append(f'<circle cx="{cx + 10}" cy="{cy}" r="10" fill="{c}"/>')
        text(cx + 10, cy + 5, icon, 14, INK if g in (2, None) else "#ffffff", 700, "middle")
        text(cx + 27, cy + 5.5, word(g), 16)
    y = 44
    if a["test"]:
        text(LEFT, y, "TEST: a made-up house, not measurements", 17, "#b02a2b", 700)
        y += 34
    for l in wrap(verdict(a, boxes), 105):
        text(LEFT, y, l, 23, weight=600)
        y += 30
    text(LEFT, y, f"Wi-Fi walk {time.strftime('%Y-%m-%d, %H:%M', time.localtime(a['start']))}, measured with the {'phone' if a['meter'] == 'phone' else 'Glass (2.4 GHz only)'}. "
         "Best access point of each network, middle value per room. Weakest rooms first.", 15, SOFT)
    y += 36
    lx = LEFT
    for net, hollow, s in [(n["wifi"], h, f"{n['wifi']} ({n['maker']}) 5 GHz" if not h else f"{n['wifi']} 2.4 GHz") for n in (boxes.today, boxes.instead) if n for h in (0, 1)]:
        if not hollow and not a["has5"]:
            continue
        dot(lx + 8, y - 5, net, hollow)
        text(lx + 23, y, s, 15)
        lx += 45 + 8.1 * len(s)
    y += 20
    floors = [f for f in ("upstairs", "downstairs") if any(r["floor"] == f for r in a["rooms"])]
    floors += sorted({r["floor"] for r in a["rooms"] if r["floor"] not in floors and r["floor"]}) + ([None] if any(not r["floor"] for r in a["rooms"]) else [])
    for f in floors:
        rs = [r for r in a["rooms"] if r["floor"] == f]
        y += 34
        text(LEFT, y, (f or "floor not said").capitalize(), 19, weight=600)
        for lo, hi, s in ((WEAK, FINE, "weak"), (FINE, STRONG, "fine"), (STRONG, HI, "strong"), (SILENT + 4, WEAK, "poor")):
            text((x(lo) + x(hi)) / 2, y, s, 14, SOFT, anchor="middle")
        for x0, (_, h) in zip((C1, C2), columns(boxes)):
            text(x0, y, h.split(" (")[0], 15, SOFT)
        text(C3, y, "Lost, delay, speed", 15, SOFT)
        top, y = y + 12, y + 12
        for v in (WEAK, FINE, STRONG):
            e.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{top}" y2="{top + ROW * len(rs)}" stroke="#bdbdbd" stroke-width="1" stroke-dasharray="4 4"/>')
        for r in rs:
            e.append(f'<line x1="{LEFT}" x2="{W - LEFT}" y1="{y}" y2="{y}" stroke="{GRID}" stroke-width="1"/>')
            mid = y + ROW / 2
            text(LEFT, mid + (0 if r["gap"] >= 8 else 6), r["room"].capitalize() if r["room"].islower() else r["room"], 18, weight=600)
            if r["gap"] >= 8:
                text(LEFT, mid + 19, f"\u26a0 no contact for {r['gap']} s", 14, "#b02a2b")
            for band, dy in ((("5", -13), ("2.4", 13)) if a["has5"] else (("2.4", 0),)):
                got = {n: r["best"][n][band] for n in NET if r["best"][n][band] is not None}
                on = {n: v for n, v in got.items() if v > SILENT}
                if len(on) == 2:
                    p, q = sorted(on.values())
                    e.append(f'<line x1="{x(p):.1f}" x2="{x(q):.1f}" y1="{mid + dy}" y2="{mid + dy}" stroke="#cfcfcf" stroke-width="2"/>')
                close = len(on) == 2 and abs(x(on[today]) - x(on[last])) < 17
                for i, (n, v) in enumerate(on.items()):
                    dot(x(v), mid + dy + ((-5 if n == today else 5) if close else 0), n, band == "2.4")
                    if band == "5" or not a["has5"]:          # the number that decides
                        right = v >= max(on.values()) and not (close and n == today) or (close and n == last)
                        text(x(v) + (16 if right else -14), mid + dy + 5, f"{lvl(on[today])} / {lvl(v)}" if close and on[today] != v else lvl(v), 14, SOFT, anchor="start" if right else "end") if not close or n == last else None
                off = [n for n, v in got.items() if v <= SILENT]
                if off:
                    who = "neither" if len(off) == 2 else f"{off[0]} not"
                    text(X0 - 40, mid + dy + 5, f"{band} GHz: {who} heard", 13, SOFT)
            for x0, n in zip((C1, C2), boxes.nets):
                chip(x0, mid, r["best"][n]["grade"])
            text(C3, mid - 3, ", ".join(s for s in ("" if r["loss"] is None else f"{r['loss']:.0f} % lost", "" if r["ms"] is None else f"{r['ms']:.0f} ms") if s) or "not measured", 15)
            if r["speed"] is not None:
                text(C3, mid + 17, f"{r['speed']:.0f} Mbit/s", 14, SOFT)
            y += ROW
        e.append(f'<line x1="{LEFT}" x2="{W - LEFT}" y1="{y}" y2="{y}" stroke="{GRID}" stroke-width="1"/>')
        for v in (-90, -80, -70, -60, -50, -40):
            text(x(v), y + 18, f"\u2212{-v}" + (" dBm" if v == -40 else ""), 13, SOFT, anchor="middle")
        y += 24
    y += 30
    for l in wrap("Signal only. Boxes that are joined to each other by Wi-Fi (a mesh) also share that link, and a walk doesn't measure it. "
                  "The limits between weak, fine and strong are rules of thumb.", 150):
        text(LEFT, y, l, 14, SOFT)
        y += 20
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{y + 10:.0f}" viewBox="0 0 {W} {y + 10:.0f}" font-family="Ubuntu Sans, Ubuntu, DejaVu Sans, sans-serif">'
           f'<rect width="100%" height="100%" fill="{SURFACE}"/>' + "".join(e) + "</svg>")
    s = os.path.splitext(path)[0] + ".svg"
    with open(s, "w") as f:
        f.write(svg)
    conv = shutil.which("rsvg-convert") or os.path.expanduser("~/.local/bin/rsvg-convert")
    try:
        subprocess.run([conv, "-z", "1.5", "-o", path, s], check=True, capture_output=True, timeout=30)
        return path
    except (OSError, subprocess.SubprocessError):
        return s
