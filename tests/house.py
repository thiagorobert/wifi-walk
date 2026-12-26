"""A made-up house for the tests: what each box sounds like in each room (dBm; None = not heard). NOT measurements."""
ROOMS = {                #   old 2/5     repeater A   repeater B   new up       new down
    "living room":  ("downstairs", (-38, -45), (-44, -52), (-68, -78), (-70, -80), (-42, -49)),
    "kitchen":      ("downstairs", (-52, -61), (-55, -64), (-66, -77), (-68, -79), (-56, -66)),
    "garage":       ("downstairs", (-78, None), (-80, None), (-88, None), (-89, None), (-79, None)),
    "stairs":       ("downstairs", (-57, -68), (-60, -71), (-50, -60), (-52, -63), (-61, -73)),
    "office":       ("upstairs", (-69, -79), (-72, -82), (-36, -46), (-40, -47), (-74, -84)),
    "bedroom":      ("upstairs", (-74, -86), (-76, None), (-55, -64), (-67, -79), (-80, None)),
    "bathroom":     ("upstairs", (-77, None), (-79, None), (-60, -70), (-62, -71), (-84, None)),
}
RADIOS = [("02:00:00:00:00:01", 2437, "02:00:00:00:00:02", 5745, "OldNet"), ("02:00:00:00:00:03", 2437, "02:00:00:00:00:04", 5745, "OldNet"),
          ("02:00:00:00:00:05", 2412, "02:00:00:00:00:06", 5745, "OldNet"), ("02:00:00:00:00:07", 2437, "02:00:00:00:00:08", 5500, "NewNet"),
          ("02:00:00:00:00:0a", 2437, "02:00:00:00:00:0b", 5500, "NewNet")]
# when each room is entered, seconds after the start; its name is said then. "bedroom" is said as "upstairs" + "bedroom" before.
WALK = [(3, "living room", "Living room, downstairs."), (10, "kitchen", "Now I'm in the kitchen."), (18, "garage", "Garage."), (34, "stairs", "Stairs."),
        (42, "office", "Upstairs. Office."), (49, "bedroom", "Entering the bedroom.")]
DEAD = (21, 31)          # nobody can reach the phone or the Glass: in the garage
END = 56
