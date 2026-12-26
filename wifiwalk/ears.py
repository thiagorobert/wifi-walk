"""Room names (and pictures) from a program that writes down what you say while you walk. Optional: `wifi-walk room kitchen` does the same by hand.

Made for a live view from a Google Glass, but anything will do that writes these files on this computer:
  sent.jsonl     one line per message: {"id": "...-glass...", "at": <unix time of delivery>, "text": "Now I'm in the kitchen."}
  the journal    of the user unit glass-live: "sentence 3: 2.0 s, ..., delivered 1.25 s after its last word". From it comes when the words were *said*;
                 without it, 2.5 s before the delivery
  session.json   {"ip", "port", "dir"} while a view runs: /frame.jpg there is a picture (glass-live-view's address), kept in "dir"
"""
import json, os, re, subprocess, threading, time, urllib.request

from . import rooms

RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/run/user/%d" % os.getuid())
SENT = os.environ.get("GLASS_LIVE_SENT", os.path.join(RUNTIME, "dictate", "sent.jsonl"))
VIEW = os.path.join(os.environ.get("GLASS_LIVE_RUN", os.path.join(RUNTIME, "glass-live")), "session.json")
JOURNAL = os.environ.get("WIFI_WALK_JOURNAL")          # for tests: a file in journalctl's short-unix shape
SAID = re.compile(r"sentence (\d+): ([\d.]+) s, .*delivered ([\d.]+) s after its last word")
LOST = re.compile(r"sentence (\d+) not delivered: (.*)")
END = re.compile(r"RESULT (\{.*)")


def journal(since):
    if JOURNAL:
        with open(JOURNAL) as f:
            text = f.read()
    else:
        text = subprocess.run(["journalctl", "--user", "-u", "glass-live", "--since", "@%d" % since, "-o", "short-unix", "--no-pager"],
                              capture_output=True, text=True, timeout=10).stdout
    out = []
    for l in text.splitlines():
        m = re.match(r"(\d+\.\d+) .*?\]: (?:[\d:]{8} )?(.*)$", l)
        if m and float(m[1]) >= since:
            out.append((float(m[1]), m[2]))
    return out


class Ears(threading.Thread):
    def __init__(self, log, stop, on_room=lambda: None, pictures_every=5):
        super().__init__(daemon=True, name="ears")
        self.log, self.stop_, self.on_room, self.every = log, stop, on_room, pictures_every
        self.t0 = time.time()
        self.done, self.told, self.known = set(), set(), set()
        self.wait = {}
        self.next_picture = 0

    def run(self):
        while not self.stop_.wait(1):
            for f in (self.words, self.view, self.picture):
                try:
                    f()
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    pass
        try:
            self.words(last=True)                     # what was said last
            self.view()
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass

    def words(self, last=False):
        with open(SENT) as f:
            rows = [json.loads(l) for l in f if l.strip()]
        new = [r for r in rows if "-glass" in str(r.get("id", "")) and r.get("at", 0) >= self.t0 and r["id"] not in self.done]
        if not new:
            return
        j = journal(int(min(r["at"] for r in new)) - 1)
        for r in new:
            said = [(t - float(m[3]) - float(m[2]), float(m[2])) for t, l in j if -0.5 <= t - r["at"] < 4 and (m := SAID.search(l))]
            if not said and not last and time.time() - r["at"] < 6:
                continue                              # the journal's line comes a moment later
            self.done.add(r["id"])
            texts = rooms.split(r["text"], len(said)) if len(said) > 1 else None
            if texts:
                pairs = [(t, x) for (t, _), x in zip(said, texts)]
            else:                                     # one time for all of them, the first one's: at most a few seconds off
                t = said[0][0] if said else r["at"] - 2.5
                pairs = [(t, x) for x in re.findall(r"[^.!?]+[.!?]*", r["text"]) if re.search(r"\w", x)]
            for t, x in pairs:
                self.sentence(max(t, self.t0), x.strip())

    def sentence(self, t, text):
        h = rooms.heard(text, self.known)
        if h:
            self.log("room", at=round(t, 1), room=h[0], floor=h[1], by="voice")
            self.on_room()
        elif len(text.split()) <= 6:                  # perhaps a name we don't know: you can say so afterwards
            self.log("words", at=round(t, 1), text=text)

    def view(self):
        for t, l in journal(int(self.t0)):
            if (t, l) in self.told:
                continue
            self.told.add((t, l))
            if "the button was held" in l:
                self.log("view", at=round(t, 1), what="start")
            elif m := LOST.search(l):
                self.log("unheard", at=round(t, 1), why=m[2])
            elif m := END.search(l):
                try:
                    d = json.loads(m[1])
                    why, problem = d.get("ended", ""), d.get("problem")
                except ValueError:                    # cut off
                    why, problem = (re.search(r'"ended": "([^"]*)', m[1]) or [0, ""])[1], '"problem": true' in m[1]
                self.log("view", at=round(t, 1), what="end", why=why, problem=bool(problem))

    def picture(self):
        """One picture of the running view every few seconds, in the view's own folder: the view's program looks after it."""
        if not self.every or time.time() < self.next_picture:
            return
        self.next_picture = time.time() + self.every
        with open(VIEW) as f:
            v = json.load(f)
        with urllib.request.urlopen(f"http://{v['ip']}:{v['port']}/frame.jpg?quality=70", timeout=3) as r:
            data = r.read()
        p = os.path.join(v["dir"], time.strftime("walk-%H%M%S.jpg"))
        with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:
            f.write(data)
        self.log("picture", path=p)
