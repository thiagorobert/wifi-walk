# wifi-walk

Walk round the house with an Android phone in your hand, name each room as you enter it, and get a table and a picture of the
Wi-Fi in every room: every access point, 2.4 and 5 GHz apart, delay, loss and speed, weakest rooms first.

![Example of a report, with made-up data](docs/example-made-up.png)

## Why

The Wi-Fi at home was slow and nobody knew where. There were two Wi-Fi systems at once, an old one and a new one, and the question
was whether the new one would do alone. The bars on a phone don't answer that: they show one access point at a time, and a phone
likes to cling to the one it met first.

## How it was useful

- One walk of about 15 minutes showed that the new system alone reached every room. The old one was unplugged the same afternoon.
- It showed a phone clinging to the far access point while standing next to the near one. That looked like a bad room and wasn't.
- A short second walk was enough to compare places for the second access point.

## What you need

- Linux with Python 3.9 or newer and `adb`. No Python packages. `rsvg-convert` if you want the picture as PNG and not only SVG.
- An Android phone, version 11 or newer, connected with `adb` (wireless debugging, so that you can walk).
- The hardware addresses of your access points: your router's app lists them (BSSID).
- Optional: something that writes down what you say, so that nobody has to type the room names. We used a Google Glass with
  [glass-live-view](https://github.com/thiagorobert/glass-live-view); the program behind it is not published. What it must write is in
  `wifiwalk/ears.py`.

## Start

    git clone https://github.com/thiagorobert/wifi-walk && cd wifi-walk
    mkdir -p ~/.config/wifi-walk && cp settings.example.json ~/.config/wifi-walk/settings.json     # then edit it
    ./wifi-walk allow phone          # it contacts only devices you have allowed
    ./wifi-walk check                # 25 s: what the phone really answers
    ./wifi-walk start                # wait for "the walk can begin", then walk; stay about 20 s in each room
    ./wifi-walk room kitchen         # each time you enter a room; or afterwards: room kitchen --at 14:05:30
    ./wifi-walk stop && ./wifi-walk report

With one Wi-Fi only, leave `instead` out of the settings. A wrong name or floor: `wifi-walk fix <room> --as <name> --floor upstairs`,
then `report` again.

**Keep your settings and reports to yourself.** A Wi-Fi name or hardware address can be looked up on public maps and leads to your door.

## Good to know

- It reads only: nothing on the phone or the router is changed. Other people's networks are counted, never stored.
- Speed is off until you set it: either from a web server of your own (`server`, `folder`) or with `"internet": true`, which downloads
  from speed.cloudflare.com for up to 3 seconds every half minute.
- strong / fine / weak / poor are rules of thumb: 5 GHz at -65 / -72 / -80 dBm; 2.4 GHz alone is at best "weak".
- When the phone drops off, the report says where. That is a finding too.

Tests, about a minute, with a made-up house and a pretend phone: `tests/all.sh`

## What it can't do

- Measure the link between access points that are joined by Wi-Fi. In our house that link was the real limit, not the rooms.
- Say much about old phones or a Google Glass as the meter: the Glass hears 2.4 GHz only.
- It was used in one house with one phone (Android 15).

Written with Claude (Anthropic's AI), which did most of the typing. Not affiliated with Google. MIT license, see [LICENSE](LICENSE).
