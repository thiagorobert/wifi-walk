#!/usr/bin/python3 -I
"""The whole way with a made-up house: start, rooms said through a pretend live view, a dead spot, stop, report. About a minute. Touches no device.
tests/walk.py [phone|glass|both|one]      one: a house with a single network, no voice; the rooms are typed"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import house
asked = (sys.argv[1:] or ["phone"])[0]
which = {"both": ["phone", "glass"], "one": ["phone"]}.get(asked, [asked])
D = tempfile.mkdtemp(prefix="wifi-walk-test-")
view = os.path.join(D, "live", "view-test")
os.makedirs(view)


class Frame(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"\xff\xd8 a pretend picture \xff\xd9")
    def log_message(self, *a):
        pass


web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Frame)
threading.Thread(target=web.serve_forever, daemon=True).start()
sent, jr = os.path.join(D, "sent.jsonl"), os.path.join(D, "journal")
for p in (sent, jr):
    open(p, "w").close()
json.dump({"ip": "127.0.0.1", "port": web.server_port, "dir": view, "pid": os.getpid()}, open(os.path.join(D, "live", "session.json"), "w"))
env = dict(os.environ, WIFI_WALK_ADB=os.path.join(HERE, "fake_adb.py"), FAKE_DIR=D, WIFI_WALK_STATE=os.path.join(D, "state"), WIFI_WALK_LOCK=os.path.join(D, "lock"),
           GLASS_LIVE_SENT=sent, GLASS_LIVE_RUN=os.path.join(D, "live"), WIFI_WALK_JOURNAL=jr, WIFI_WALK_EVERY="2.5", WIFI_WALK_TEST="1")
os.chmod(env["WIFI_WALK_ADB"], 0o755)
conf = json.load(open(os.path.join(HERE, "..", "settings.example.json")))
conf["speed"] = {"internet": True}                    # the pretend phone answers without asking anybody
if asked == "one":
    del conf["instead"], conf["switched_off"]
    conf["boxes"] = [b for b in conf["boxes"] if b["net"] == conf["today"]["wifi"]]
env["WIFI_WALK_SETTINGS"] = os.path.join(D, "settings.json")
json.dump(conf, open(env["WIFI_WALK_SETTINGS"], "w"))


def cmd(*a):
    p = subprocess.run([os.path.join(HERE, "..", "wifi-walk"), *a], env=env, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def journal(line):
    with open(jr, "a") as f:
        f.write(f"{time.time():.6f} host glasslive.py[1]: {time.strftime('%H:%M:%S')} {line}\n")


def say(text, late=0.0):
    """As the live view does: the words, then the journal's line."""
    time.sleep(1.3 + late)
    with open(sent, "a") as f:
        f.write(json.dumps({"id": f"{int(time.time())}-glass1", "at": time.time(), "text": text}) + "\n")
    time.sleep(0.02)
    n = text.count(".")
    for i in range(n):
        journal(f"sentence {i}: 1.0 s, -37 dB, 2 pictures, writing down 0.40 s, delivered {1.3 + late + (n - 1 - i) * 1.5:.2f} s after its last word" + (" (waited with others)" if n > 1 else ""))


open(os.path.join(D, "t0"), "w").write(str(time.time()))
T0 = time.time()
for w in which:
    print(cmd("allow", w, "a test")[1].strip())
rc, out = cmd("start", "--minutes", "5", *(["--both"] if len(which) > 1 else []))
print(rc, out.strip())
assert rc == 0 and "can begin" in out, out
assert cmd("start")[0] == 1                           # not twice
journal("the button was held on the Glass")
for at, name, words in house.WALK:
    time.sleep(max(0, T0 + at - time.time()))
    if asked == "one":
        assert cmd("room", name)[0] == 0
        continue
    say(words, late=4 if name == "kitchen" else 0)    # one sentence arrives late: its time must still be right
    if name == "stairs":
        say("Is this louder now?")
        print(cmd("status")[1].strip())
time.sleep(max(0, T0 + house.END - time.time()))
print(cmd("stop")[1].strip())
rc, out = cmd("report")
print(out)
ev = [json.loads(l) for l in open(os.path.join(D, "state", "walks", os.listdir(os.path.join(D, "state", "walks"))[0], "log.jsonl"))]
assert "Neighbour" not in json.dumps(ev) and "de:ad" not in json.dumps(ev), "a neighbour's network was stored"
rooms = [(e["room"], e["at"] - T0) for e in ev if e["k"] == "room" and e["room"]]
assert [r for r, _ in rooms] == [n for _, n, _ in house.WALK], rooms
for (r, t), (a, n, _) in zip(rooms, house.WALK):
    assert abs(t - a) < 2, f"{r} said at {a}, noted at {t:.1f}"
assert any(e["k"] == "gap" for e in ev), "the dead spot is missing"
m = {k: sum(e["k"] == k and e.get("meter") == "phone" for e in ev) for k in ("scan", "speed", "ping")}
assert "phone" not in which or m["scan"] >= 8 and m["speed"] and m["ping"] >= 8, m
assert "New router alone" in out or asked == "one", "the other network is missing"
assert asked != "one" or "New" not in out, "a network that isn't there is in the report"
assert "glass" not in which or any(e["k"] == "picture" for e in ev), "no pictures"
print("ALL RIGHT;", D)
