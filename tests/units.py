#!/usr/bin/python3 -I
"""Parsers, room names and the judgement; a second. WIFI_WALK_SETTINGS must point to the example."""
import os, sys
os.environ.setdefault("WIFI_WALK_SETTINGS", os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "settings.example.json"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
sys.dont_write_bytecode = True
from wifiwalk import analyse, parse, rooms
B = parse.Boxes()
for text, want in {"Kitchen.": ("kitchen", None), "Now I'm in the kitchen.": ("kitchen", None), "Okay, living room, downstairs.": ("living room", "downstairs"),
                   "Upstairs.": ("", "upstairs"), "Leaving the kitchen.": None, "The kitchen is a mess today": None, "Alex's room.": ("alex's room", None),
                   "Guest bathroom upstairs": ("guest bathroom", "upstairs"), "From the kitchen to the hallway": ("hallway", None), "Second bedroom": ("second bedroom", None),
                   "Bedroom two.": ("bedroom two", None), "What's the Wi-Fi like in the kitchen?": None, "I am walking upstairs": ("", "upstairs"),
                   "Can you see the closet?": None, "Now upstairs, the office": ("office", "upstairs"), "That's room": None, "This is Alex's room": ("alex's room", None),
                   "Not the garage": None, "Laundry.": ("laundry room", None), "": None, "Okay.": None}.items():
    assert rooms.heard(text) == want, (text, rooms.heard(text), want)
row = "  02:00:00:00:00:02       5745    -45(0:-48/1:-47)      3.414    OldNet                            [WPA2-PSK-CCMP][ESS]"
one, n = parse.scan(row + "\n" + row.replace("02:00:00:00:00:02", "00:00:00:00:00:01").replace("OldNet", "Other") + "\n    BSSID   Frequency", B)
assert one == [{"box": "old", "net": "OldNet", "band": "5", "dbm": -45, "seen": 3.414}] and n == 1, (one, n)
assert parse.scan(row.replace("(0:-48/1:-47)", "").replace("3.414", ">1000.0"), B)[0][0]["seen"] == 1000
s = parse.link('WifiInfo: SSID: "OldNet", BSSID: 02:00:00:00:00:02, MAC: 02:00:00:00:00:00, IP: /1.2.3.4, Supplicant state: COMPLETED, Wi-Fi standard: 5, RSSI: -45, Link speed: 390Mbps, '
               'Tx Link speed: 433Mbps, Max Supported Tx Link speed: 866Mbps, Frequency: 5745MHz', B)
assert s == {"box": "old", "net": "OldNet", "band": "5", "dbm": -45, "mbit": 433}, s
assert parse.link("WifiInfo: SSID: <unknown ssid>, BSSID: <none>, Supplicant state: DISCONNECTED, RSSI: -127, Link speed: -1Mbps", B) is None
assert parse.ping("4 packets transmitted, 0 received, 100% packet loss, time 3ms") == {"sent": 4, "got": 0, "ms": []}
glass = """ rec[616]: time=01-02 16:41:59.054 processed=SupplicantStartedState org=ConnectedState dest=<null> what=147461(0x24005)
mWifiInfo SSID: OldNet, BSSID: 02:00:00:00:00:01, MAC: 02:00:00:00:00:00, Supplicant state: COMPLETED, RSSI: -37, Link speed: 65, Net ID: 0, Metered hint: false
  02:00:00:00:00:01       2437    -38  [WPA2-PSK-CCMP][ESS]  OldNet
  02:ff:ff:00:00:01       2437    -60  [WPA2-PSK-CCMP][ESS]  NewNet
  00:00:00:00:00:09       2462    -80  [WPA2-PSK-CCMP][ESS]  Some Neighbour"""       # the shape of Android 4.4's answer, made up
f, n = parse.scan(glass, B)
assert [(x["box"], x["net"], x["dbm"]) for x in f] == [("old", "OldNet", -38), ("switched-off", "NewNet", -60)] and n == 1, (f, n)
assert round(parse.glass_scan_age(glass, "01-02 16:42:10")) == 11
l = parse.link(glass, B)
assert l == {"box": "old", "net": "OldNet", "band": "2.4", "dbm": -37, "mbit": 65}, l
g = analyse.grade
assert [g(-60, -50), g(-70, -50), g(-79, -80), g(None, -60), g(None, -78), g(-95, -95), g(None, None)] == [4, 3, 2, 2, 1, 0, None]
assert g(None, -60, False) == 4 and g(None, -75, False) == 2
print("ALL RIGHT")
