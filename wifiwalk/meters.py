"""The two meters. Each asks its device over adb, reading only, and hands readings to the walk's log.

Phone (Android 11 or later)   `cmd wifi start-scan` every round; levels of all boxes on 2.4 and 5 GHz, delay, loss, short downloads.
Glass (Android 4.4.4)         2.4 GHz only. Its adb shell may not ask for a scan, so it gives the level of its own connection every round,
                              and other boxes only when some app on it has just scanned.
Neither writes a file, installs anything or changes a setting on the device.
"""
import os, re, shutil, subprocess, threading, time

from . import parse

ADB = os.environ.get("WIFI_WALK_ADB") or shutil.which("adb") or "adb"
CONF = parse.settings(must=False)       # wifi-walk itself stops when there are none
ROUTER = CONF.get("router") or "192.168.1.1"
PHONE = CONF.get("phone") or {}
SERIAL, ADDRESSES = PHONE.get("serial") or "", PHONE.get("addresses") or []     # a phone can have an address in each network; adb follows it
GLASS = CONF.get("glass") or ""
SPEED = CONF.get("speed") or {}
FRESH_S = 12                 # a level older than this isn't from where you are now
MARK = "@@"


class Gone(Exception):
    """The device didn't answer: out of reach, asleep or off."""


def adb(*args, timeout=10):
    try:
        p = subprocess.run([ADB, *args], capture_output=True, text=True, timeout=timeout, errors="replace", stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Gone("no answer in %d s" % timeout)
    if p.returncode and not p.stdout.strip():
        raise Gone((p.stderr.strip().splitlines() or ["adb failed"])[-1][:120])
    return p.stdout.replace("\r", "")


def parts(text):
    """The answer of one round, cut at its marks."""
    out, name = {}, None
    for line in text.splitlines():
        if line.startswith(MARK):
            name, _, rest = line[len(MARK):].partition(" ")
            out[name] = rest + "\n" if rest else ""
        elif name:
            out[name] += line + "\n"
    return out


class Meter(threading.Thread):
    name_, every, patience = "", 1.0, 14

    def __init__(self, boxes, log, stop):
        super().__init__(daemon=True, name=self.name_)
        self.boxes, self.log, self.stop_ = boxes, log, stop
        self.serial = None
        self.last_ok = self.gone_since = None
        self.seen = {}               # (box, band) -> when its last reading was made, so that no reading counts twice
        self.rounds = 0
        self.trouble = None

    def run(self):
        while not self.stop_.is_set():
            t = time.time()
            try:
                if self.serial is None:
                    self.serial = self.find()
                self.round()
                self.back()
            except Gone as e:
                self.gone(t, str(e))
            except Exception as e:                    # one odd answer must not end the walk
                self.trouble = f"{type(e).__name__}: {e}"
                self.log("trouble", meter=self.name_, what=self.trouble)
            self.stop_.wait(max(0.2, self.every - (time.time() - t)))
        if self.gone_since:
            self.log("gap", at=self.gone_since, meter=self.name_, end=None, why=self.why)

    def back(self):
        self.last_ok = time.time()
        self.rounds += 1
        if self.gone_since:
            self.log("gap", at=self.gone_since, meter=self.name_, end=round(self.last_ok, 1), why=self.why)
            self.gone_since = None

    def gone(self, t, why):
        if self.gone_since is None:
            self.gone_since, self.why = round(t, 1), why
            self.log("lost", at=round(t, 1), meter=self.name_, why=why)
        self.serial = None

    def ask(self, script, timeout=None):
        return parts(adb("-s", self.serial, "shell", script + f"\necho {MARK}end", timeout=timeout or self.patience))

    def levels(self, text, asked, age=None):
        found, others = parse.scan(text, self.boxes)
        new = []
        for r in found:
            seen = r.pop("seen")
            seen = age if seen is None else seen
            if seen is None:
                continue
            at = asked - seen
            k = r["box"], r["band"]
            if at <= self.seen.get(k, 0) + 0.5:       # the same sighting as last time
                continue
            self.seen[k] = at
            new.append(dict(r, at=round(at, 1)))
        fresh = [r for r in new if asked - r["at"] <= FRESH_S or self.gone_since and r["at"] >= self.gone_since - 1]
        if fresh:                                     # one line per scan
            self.log("scan", at=max(r["at"] for r in fresh), meter=self.name_, others=others, levels=fresh)
        return len(fresh)

    def connection(self, text, asked):
        l = parse.link(text, self.boxes)
        self.net = (l or {}).get("net") or self.boxes.today["wifi"]
        self.log("link", at=asked, meter=self.name_, **(l or {"box": None}))
        return l


class Phone(Meter):
    name_, every = "phone", float(os.environ.get("WIFI_WALK_EVERY", 4.5))

    def __init__(self, *a, speed_every=30, url=None, speed=True):
        super().__init__(*a)
        self.speed_every, self.url, self.next_speed = speed_every, url, time.time() + 6
        self.with_speed = speed and bool(url or SPEED.get("internet"))
        self.hurry = False

    def find(self):
        """The phone's name in adb changes between its two ways in; it is taken from adb's own list (this doesn't touch the phone)."""
        for attempt in (1, 2):
            rows = [l.split() for l in adb("devices", timeout=8).splitlines() if "\tdevice" in l]
            for want in (lambda s: SERIAL and SERIAL in s, lambda s: s in ADDRESSES):
                for r in rows:
                    if want(r[0]):
                        return r[0]
            if attempt == 1:
                try:
                    [subprocess.run([ADB, "connect", ip], capture_output=True, timeout=4, stdin=subprocess.DEVNULL) for ip in ADDRESSES]
                except subprocess.TimeoutExpired:
                    pass
        raise Gone("the phone isn't in adb's list (its serial number or address belongs in the settings)")

    def round(self):
        # A scan takes the radio off its channel for moments: delay and speed first, then the next scan, whose result the next round reads.
        p = self.ask(f"echo {MARK}ping\nping -c 5 -i 0.3 -W 1 $(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.*via \\([0-9.]*\\).*/\\1/p' | grep . || echo {ROUTER}) 2>&1\n"
                     f"echo {MARK}status\ncmd wifi status 2>&1\necho {MARK}scan\ncmd wifi list-scan-results 2>&1")
        t = round(time.time(), 1)
        if "end" not in p:
            raise Gone("the answer broke off")
        self.levels(p.get("scan", ""), t)
        on = self.connection(p.get("status", ""), t)
        g = parse.ping(p.get("ping", ""))
        if g and on:
            self.log("ping", at=round(t - 1.5, 1), meter=self.name_, **g)
        if self.with_speed and on and time.time() >= self.next_speed:
            self.speed()
        self.ask("cmd wifi start-scan")

    def soon(self):
        """A new room: measure the speed there once you have walked in."""
        self.next_speed = min(self.next_speed, time.time() + 5)

    def speed(self):
        if self.url and SPEED.get("wifi") in (None, self.net):       # from your own computer
            host, port = SPEED["server"].split(":")
            url = self.url
        elif SPEED.get("internet"):                       # that server can't be reached from here, or there is none
            host, port, url = "speed.cloudflare.com", "80", "/__down?bytes=50000000"
        else:
            return
        self.next_speed = time.time() + self.speed_every
        t = time.time()
        p = self.ask(f"echo {MARK}curl\nif command -v curl >/dev/null; then curl -s -o /dev/null -m 3 -w '%{{size_download}} %{{time_starttransfer}} %{{time_total}}' "
                     f"http://{host}:{port}{url}; echo; else echo {MARK}nc\nN=$( (printf 'GET {url} HTTP/1.0\\r\\nHost: {host}\\r\\n\\r\\n'; sleep 3) | timeout 3 nc {host} {port} | wc -c); "
                     f"echo $N 0 3000ms; fi")   # the phone's own clock in ns came out negative on one phone; timeout ends the download at 3 s
        f = (p.get("curl", "").strip() or p.get("nc", "").strip()).split()
        if len(f) < 3:
            return
        n, first, total = float(f[0]), float(f[1]), float(f[2][:-2]) / 1000 if f[2].endswith("ms") else float(f[2])
        if n > 20000 and total > first:
            self.log("speed", at=round(t + total / 2, 1), meter=self.name_, mbit=round(n * 8 / (total - first) / 1e6, 1), secs=round(total, 1))


class Glass(Meter):
    name_, every = "glass", 3.0

    def __init__(self, *a):
        super().__init__(*a)
        self.opened = False

    def find(self):
        if not GLASS:
            raise Gone("no address for the Glass in the settings")
        rows = [l.split()[0] for l in adb("devices", timeout=8).splitlines() if "\tdevice" in l]
        if GLASS not in rows:
            try:
                subprocess.run([ADB, "disconnect", GLASS], capture_output=True, timeout=5, stdin=subprocess.DEVNULL)
                out = subprocess.run([ADB, "connect", GLASS], capture_output=True, text=True, timeout=8, stdin=subprocess.DEVNULL).stdout
            except subprocess.TimeoutExpired:
                raise Gone("the Glass doesn't answer (asleep?)")
            if "connected" not in out:
                raise Gone("the Glass doesn't answer (asleep?)")
            self.opened = True
        return GLASS

    def round(self):
        # only these lines leave the Glass: the full answer also lists the saved network
        p = self.ask(f"echo {MARK}now $(date '+%m-%d %H:%M:%S')\necho {MARK}wifi\ndumpsys wifi | busybox grep -E '^mWifiInfo|0x24005|^ +([0-9a-f][0-9a-f]:)+[0-9a-f]+ +[0-9]+ '\n"
                     f"echo {MARK}ping\nping -c 4 -i 0.3 -W 1 {ROUTER} 2>&1")
        t = round(time.time(), 1)
        if "end" not in p:
            raise Gone("the answer broke off")
        w = p.get("wifi", "")
        age = parse.glass_scan_age(w, p.get("now", "").strip()) if p.get("now") else None
        if age is not None:
            self.levels(w, t - 1.2, age)
        on = self.connection(w, t - 1.2)
        g = parse.ping(p.get("ping", ""))
        if g and on:
            self.log("ping", at=round(t - 0.6, 1), meter=self.name_, **g)

    def close(self):
        """An open adb link keeps a Glass awake all night: close it if we opened it."""
        if self.opened:
            subprocess.run([ADB, "disconnect", GLASS], capture_output=True, timeout=5, stdin=subprocess.DEVNULL)


def big_file():
    """A large file on your own web server, for the short downloads: its path there, or None."""
    folder, best = SPEED.get("folder"), None
    if not folder or not SPEED.get("server"):
        return None
    for root, dirs, files in os.walk(folder, followlinks=True):
        if root[len(folder):].count("/") >= 3:
            dirs[:] = []
        for f in files:
            if re.fullmatch(r"[\w.-]+\.(data|wasm|bin|iso|zip|img|mp4)", f):
                p = os.path.join(root, f)
                n = os.path.getsize(p)
                if n > 8e6 and (best is None or (n, p) > best):
                    best = n, p
    return best and best[1][len(folder):]
