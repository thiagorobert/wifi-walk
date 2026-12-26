#!/usr/bin/python3 -I
"""Stands in for adb: answers as a phone (Android 15) and a Glass (4.4.4) would in the made-up house. FAKE_T0 = file with the start time."""
import os, random, sys, time
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
sys.dont_write_bytecode = True
import house
D = os.environ["FAKE_DIR"]
T0 = float(open(os.path.join(D, "t0")).read())
now = lambda: time.time() - T0
dead = lambda: house.DEAD[0] <= now() < house.DEAD[1]


def room(t):
    r = "living room"
    for a, name, _ in house.WALK:
        if t >= a:
            r = name
    return house.ROOMS[r]


def levels(t):
    """(bssid, MHz, ssid, dBm) of the scan made at t."""
    rnd = random.Random(int(t * 10))
    out = []
    for (b2, f2, b5, f5, ssid), (l2, l5) in zip(house.RADIOS, room(t)[1:]):
        for b, f, l in ((b2, f2, l2), (b5, f5, l5)):
            if l is not None and rnd.random() > (0.5 if l < -84 else 0.03):
                out.append((b, f, ssid, l + rnd.randint(-3, 3)))
    return out + [("de:ad:be:ef:00:01", 2462, "Some Neighbour", -80), ("de:ad:be:ef:00:02", 5180, "", -85)]


def connected(t):
    o = [x for x in levels(t) if x[2] == "OldNet"]
    return max(o, key=lambda x: x[3] + (12 if x[1] > 3000 else 0))


def ping(n, gap):
    weak = connected(now())[3] < -74
    ms, lines = [], []
    for i in range(n):
        time.sleep(gap)
        if random.random() > (0.25 if weak else 0.005):
            ms.append(random.uniform(20, 90) if weak else random.uniform(3, 9))
            lines.append(f"64 bytes from 192.168.1.1: icmp_seq={i + 1} ttl=64 time={ms[-1]:.1f} ms")
    print("PING 192.168.1.1 (192.168.1.1) 56(84) bytes of data.\n" + "\n".join(lines) + f"\n\n--- 192.168.1.1 ping statistics ---\n{n} packets transmitted, {len(ms)} received, "
          f"{100 * (n - len(ms)) // n}% packet loss, time {int(n * gap * 1000)}ms\n" + ("rtt min/avg/max/mdev = 1/2/3/1 ms" if ms else ""))


def phone(script):
    if "curl" in script:
        v = connected(now())
        mbit = max(2, (v[3] + 88) * (9 if v[1] > 3000 else 2))
        time.sleep(3)
        print(f"@@curl\n{int(mbit * 3e6 / 8)} 0.012 3.004\n@@end")
        return
    f = os.path.join(D, "scan")
    if "start-scan" in script:                       # asked for now, there 2 s later
        open(f, "a").write(f"{now()}\n")
        print("@@end")
        return
    ready = []
    if os.path.exists(f):
        ready = [float(x) for x in open(f).read().split()]
    print("@@ping")
    ping(5, 0.3)
    c = connected(now())
    print(f'@@status\nWifi is enabled\nWifi scanning is only available when wifi is enabled\n==== Primary ClientModeManager instance ====\nWifi is connected to "OldNet"\n'
          f'WifiInfo: SSID: "OldNet", BSSID: {c[0]}, MAC: 02:00:00:00:00:00, IP: /192.168.1.20, Security type: 2, Supplicant state: COMPLETED, Wi-Fi standard: 5, '
          f'RSSI: {c[3]}, Link speed: 390Mbps, Tx Link speed: 390Mbps, Max Supported Tx Link speed: 866Mbps, Rx Link speed: 433Mbps, Max Supported Rx Link speed: 866Mbps, '
          f'Frequency: {c[1]}MHz, Net ID: 0, Metered hint: false, score: 60, isUsable: true')
    print("@@scan")
    done = [t + 2 for t in ready if t + 2 <= now()]
    if not done:
        print("No scan results")
    else:
        print("    BSSID              Frequency      RSSI           Age(sec)     SSID                                 Flags")
        for b, f, s, l in levels(done[-1]):
            print("  %17s  %9d  %18s   %7s    %-32s  %s" % (b, f, "%5d(0:%3d/1:%3d)" % (l, l - 1, l - 4), "%3.3f" % (now() - done[-1]), s, "[WPA2-PSK-CCMP-128][RSN-PSK-CCMP-128][ESS]"))
    print("@@end")


def glass():
    t = time.time()
    g = lambda x: time.strftime("%m-%d %H:%M:%S", time.gmtime(x))
    c = max((x for x in levels(now()) if x[2] == "OldNet" and x[1] < 3000), key=lambda x: x[3])
    print(f"@@now {g(t)}\n@@wifi\nmWifiInfo SSID: OldNet, BSSID: {c[0]}, MAC: 02:00:00:00:00:00, Supplicant state: COMPLETED, RSSI: {c[3]}, Link speed: 65, Net ID: 0, Metered hint: false")
    print(f" rec[616]: time={g(T0 - 3000)}.054 processed=SupplicantStartedState org=ConnectedState dest=<null> what=147461(0x24005)")
    for b, f, s, l in levels(0):
        if f < 3000:
            print(f"  {b}       {f}    {l}  [WPA2-PSK-CCMP][ESS]  {s}")
    print("@@ping")
    ping(4, 0.3)
    print("@@end")


a = sys.argv[1:]
if a[0] == "devices":
    print("List of devices attached" + ("" if dead() else "\nadb-EXAMPLE123-abcdef._adb-tls-connect._tcp\tdevice"))
    if not dead() and os.path.exists(os.path.join(D, "glass-open")):
        print("192.168.1.30:5555\tdevice")
elif a[0] == "connect":
    if dead():
        print(f"failed to connect to {a[1]}")
    else:
        print(f"connected to {a[1]}")
        if a[1].startswith("192.168.1.30"):
            open(os.path.join(D, "glass-open"), "w").close()
elif a[0] == "disconnect":
    try:
        os.unlink(os.path.join(D, "glass-open"))
    except OSError:
        pass
elif a[0] == "-s":
    if dead():
        time.sleep(3)
        sys.exit("error: device offline")
    (phone if "EXAMPLE123" in a[1] else lambda s: glass())(a[3])
