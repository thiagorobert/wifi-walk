"""Which room was that? From sentences somebody said while walking, written down by a speech-to-text program."""
import re

ROOMS = ["kitchen", "living room", "dining room", "family room", "bedroom", "main bedroom", "master bedroom", "primary bedroom", "guest room",
         "guest bedroom", "kids room", "kids bedroom", "nursery", "bathroom", "main bathroom", "master bathroom", "primary bathroom", "guest bathroom",
         "powder room", "restroom", "toilet", "office", "home office", "study", "studio", "library", "den", "hallway", "hall", "corridor", "entry",
         "entrance", "entryway", "foyer", "stairs", "stairway", "staircase", "landing", "top of the stairs", "bottom of the stairs", "garage",
         "laundry room", "laundry", "utility room", "closet", "walk-in closet", "pantry", "basement", "attic", "loft", "balcony", "deck", "patio",
         "porch", "garden", "backyard", "back yard", "front yard", "yard", "driveway", "gym", "playroom", "game room", "media room", "tv room",
         "music room", "sunroom", "workshop", "storage", "storage room", "mudroom"]
FLOORS = {"upstairs": "upstairs", "up stairs": "upstairs", "second floor": "upstairs", "top floor": "upstairs", "downstairs": "downstairs",
          "down stairs": "downstairs", "first floor": "downstairs", "ground floor": "downstairs", "bottom floor": "downstairs"}
FILL = set("""ok okay so now and then uh um er well right this is that's thats it's its here here's heres we we're were i i'm im am in at to on of the a an my
 our entering enter entered going go into inside next room called name again back just got get walking walked standing stand moving move let's lets
 are there coming come came be yes yeah also""".split())
NOT_THERE = re.compile(r"\b(?:leaving|left|leave|done with|out of|not|isn't|no|after|before|next to|beside|from|behind|near|under|above|was|don't|does|did|do|"
                       r"what|where|why|how|which|should|could|can|will|would|when|if|because|has|have|had)\b")
QUALIFIER = re.compile(r"\b(small|big|little|large|front|back|left|right|other|first|second|third|north|south|east|west|blue|green|red|white|yellow|one|two|three|1|2|3)\b")
NAMES = sorted(ROOMS, key=len, reverse=True)
FIND = re.compile(r"\b(" + "|".join(re.escape(n).replace(r"\-", "[- ]") for n in NAMES) + r")\b")


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\w' -]", " ", s.lower().replace("\u2019", "'"))).strip()


def floor_in(s):
    s = clean(s)
    return next((v for k, v in FLOORS.items() if re.search(r"\b" + k + r"\b", s)), None)


def heard(sentence, known=()):
    """-> (room, floor), ("", floor) when only a floor was named, or None. `known`: rooms of this walk with names of their own."""
    s = clean(sentence)
    if not s:
        return None
    floor = floor_in(s)
    for k in FLOORS:
        s = re.sub(r"\b" + k + r"\b", " ", s)
    for k in sorted(known, key=len, reverse=True):
        if re.fullmatch(r"(?:\S+ ){0,4}" + re.escape(clean(k)), s.strip()) and not NOT_THERE.search(s):
            return k, floor
    m = re.fullmatch(r"(?:(\S+) )*?(\w+)'s room", s.strip())
    if m and m[2] not in ("that", "it", "here", "there", "let") and not NOT_THERE.search(s):
        return m[2] + "'s room", floor
    hits = list(FIND.finditer(s))
    if not hits:
        rest = [w for w in s.split() if w not in FILL]
        return ("", floor) if floor and not rest else None
    if len({h[1] for h in hits}) > 1:                 # "from the kitchen to the hall": you are where you end
        m = re.search(r"\b(?:to|into|in|entering)\b(?: the| my| our)? (?:\w+ ){0,2}?(" + FIND.pattern[3:-3] + r")\s*$", s)
        if not m:
            return None
        s, hits = m[0], [FIND.search(m[0])]
        s = re.sub(r"^(to|into|in|entering)\b", "", s)
        hits = [FIND.search(s)]
    h = hits[-1]
    rest = (s[:h.start()] + " " + s[h.end():])
    kept, after = QUALIFIER.findall(s[:h.start()]), QUALIFIER.findall(s[h.end():])       # "second bedroom", "bedroom two"
    left = [w for w in QUALIFIER.sub(" ", rest).replace("'s", "'s ").split() if w not in FILL]
    owner = re.search(r"(\w+)'s\s*$", s[:h.start()])  # "Alex's room", "Alex's office"
    if owner and owner[1] not in ("that", "it", "here", "there", "let"):
        kept.insert(0, owner[1] + "'s")
        left = [w for w in left if w != owner[1] + "'s"]
    if NOT_THERE.search(QUALIFIER.sub(" ", rest)) or len(left) > 1:      # a sentence about a room, not "I am in it"
        return None
    name = " ".join(kept + [h[1].replace("-", " ")] + after)
    return {"hall": "hallway", "corridor": "hallway", "stairway": "stairs", "staircase": "stairs", "laundry": "laundry room", "back yard": "backyard",
            "entry": "entrance", "entryway": "entrance", "foyer": "entrance", "storage room": "storage"}.get(name, name), floor


def split(text, n):
    """n sentences that arrived in one message: back into n parts, or None when they can't be told apart."""
    p = [x.strip() for x in re.findall(r"[^.!?]+[.!?]*", text) if re.search(r"\w", x)]
    return p if len(p) == n else None
