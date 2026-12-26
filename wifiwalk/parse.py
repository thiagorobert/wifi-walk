"""Text from the devices -> readings. Nothing here talks to a device.

A reading: {"box", "net", "band", "dbm", "seen"}; `seen` = seconds before the answer was made (None = not known).
Networks that aren't yours are counted and dropped here, so they reach neither the log nor the report.
"""
import json, os, re

HERE = os.path.dirname(os.path.realpath(__file__))
EXAMPLE = os.path.join(HERE, "..", "settings.example.json")
OWN = os.path.expanduser("~/.config/wifi-walk/settings.json")


def settings(path=None, must=True):
    """Your networks, boxes and addresses. The tests set WIFI_WALK_SETTINGS to the made-up ones. must=False: {} when there are none yet."""
    path = path or os.environ.get("WIFI_WALK_SETTINGS") or OWN
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        if not must:
            return {}
        raise SystemExit(f"no settings yet: copy {os.path.realpath(EXAMPLE)} to {path} and put in your own networks and devices")
    except ValueError as e:
        raise SystemExit(f"{path}: {e}")


def band(mhz):
    return "2.4" if mhz < 3000 else "5" if mhz < 5925 else "6"


class Boxes:
    def __init__(self, conf=None):
        c = self.conf = conf or settings()
        self.today, self.instead = c["today"], c.get("instead")          # the network in use, and the one that may replace it
        self.nets = [n["wifi"] for n in (self.today, self.instead) if n]
        self.off = c.get("switched_off") or {"name": "", "prefixes": []}
        self.by_radio = {r: b for b in c["boxes"] for r in b["radios"]}
        self.names = {b["id"]: b for b in c["boxes"]}

    def which(self, bssid, ssid):
        """The box's id, or None when it isn't yours. An unknown box with one of your names is worth knowing about."""
        bssid = bssid.lower()
        if bssid in self.by_radio:
            return self.by_radio[bssid]["id"]
        if ssid in self.nets:
            return "switched-off" if bssid[:8] in self.off["prefixes"] else "unknown-" + ssid
        return None

    def net(self, box, ssid):
        return self.names[box]["net"] if box in self.names else ssid


ROW = re.compile(r"^\s*((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})\s+(\d{4})\s+(-?\d+)(\([^)]*\))?\s*(.*)$")
AGE = re.compile(r"^(>?\d+\.\d+|___\?___)\s+")


def scan(text, boxes):
    """`cmd wifi list-scan-results` (Android 11+, with an age) or the list in `dumpsys wifi` (4.4, without one).
    -> (readings, number of other networks)"""
    out, others = [], 0
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        bssid, mhz, dbm, rest = m[1].lower(), int(m[2]), int(m[3]), m[5]
        age = None
        a = AGE.match(rest)
        if a:
            age = None if "?" in a[1] else float(a[1].lstrip(">"))
            rest = rest[a.end():]
        ssid = rest.split("  ")[0].strip() if not rest.startswith("[") else re.sub(r"^(\[[^\]]*\])+\s*", "", rest).strip()
        box = boxes.which(bssid, ssid)
        if box is None:
            others += 1
            continue
        if not -120 < dbm < 0:
            continue
        out.append({"box": box, "net": boxes.net(box, ssid), "band": band(mhz), "dbm": dbm, "seen": age})
    return out, others


def link(text, boxes):
    """The connection, from a WifiInfo line (both Androids write "key: value, key: value"). None = not connected."""
    line = next((l for l in text.splitlines() if "BSSID:" in l and "RSSI:" in l), None)
    if line is None:
        return None
    def g(key, pat):
        m = re.search(r"(?:^|[ ,\[{])" + key + r": ?" + pat, line)
        return m and m[1]
    bssid, rssi = g("BSSID", r"((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})"), g("RSSI", r"(-?\d+)")
    ssid = (g("SSID", r"\"?([^,\"]*)\"?") or "").strip()
    state = g("Supplicant state", r"(\w+)")
    if not bssid or not rssi or (state and state != "COMPLETED") or int(rssi) <= -120:
        return None
    box = boxes.which(bssid, ssid)
    mhz, sp = g("Frequency", r"(\d+)"), g("Tx Link speed", r"(\d+)") or g("Link speed", r"(\d+)")
    if mhz:
        b = band(int(mhz))
    else:                                          # Android 4.4 doesn't say; the box's list of radios does
        b = boxes.by_radio.get(bssid.lower(), {}).get("radios", {}).get(bssid.lower())
    return {"box": box or "other", "net": boxes.net(box, ssid) if box else "other", "band": b, "dbm": int(rssi) if int(rssi) < 0 else None,
            "mbit": int(sp) if sp and int(sp) > 0 else None}


def ping(text):
    """-> {"sent", "got", "ms": [...]} or None. A lost answer has no line of its own, so it is only in the totals."""
    m = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", text)
    if not m:
        return None
    return {"sent": int(m[1]), "got": int(m[2]), "ms": [float(x) for x in re.findall(r"time[=<]([\d.]+) ?ms", text)]}


def glass_scan_age(text, now):
    """Android 4.4 lists no age, but its state machine notes when results arrived (0x24005). `now`: the Glass's own `date`, MM-DD HH:MM:SS."""
    def secs(s):
        mo, d, h, mi, se = re.match(r"(\d+)-(\d+) (\d+):(\d+):([\d.]+)", s).groups()
        return ((int(mo) * 31 + int(d)) * 24 + int(h)) * 3600 + int(mi) * 60 + float(se)
    t = re.findall(r"time=(\d+-\d+ [\d:.]+) .*0x24005", text)
    if not t:
        return None
    return max(0.0, secs(now) - max(secs(x) for x in t))
