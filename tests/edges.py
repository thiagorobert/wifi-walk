#!/usr/bin/python3 -I
"""What can go wrong around a walk: phone in use, nobody answers, the program is killed, names corrected afterwards. About 40 s, no device."""
import fcntl, json, os, signal, subprocess, sys, tempfile, time
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import house


def place(name, t0):
    D = tempfile.mkdtemp(prefix=f"wifi-walk-edge-{name}-")
    open(os.path.join(D, "t0"), "w").write(str(t0))
    for f in ("sent.jsonl", "journal"):
        open(os.path.join(D, f), "w").close()
    env = dict(os.environ, WIFI_WALK_ADB=os.path.join(HERE, "fake_adb.py"), FAKE_DIR=D, WIFI_WALK_STATE=os.path.join(D, "state"), WIFI_WALK_LOCK=os.path.join(D, "lock"), WIFI_WALK_TEST="1",
               GLASS_LIVE_SENT=os.path.join(D, "sent.jsonl"), GLASS_LIVE_RUN=D, WIFI_WALK_JOURNAL=os.path.join(D, "journal"), WIFI_WALK_EVERY="2")
    def cmd(*a):
        p = subprocess.run([os.path.join(HERE, "..", "wifi-walk"), *a], env=env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr
    return D, cmd


# the phone is in use
D, cmd = place("lock", time.time() - house.DEAD[1] - 3)
cmd("allow", "phone", "a test")
with open(os.path.join(D, "lock"), "w") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    rc, out = cmd("start")
assert rc == 1 and "in use by another program" in out, out
assert cmd("stop")[0] == 1
# killed in the middle, then corrected by hand (the house's clock starts in the stairs, then the office)
rc, out = cmd("start")
assert rc == 0, out
assert cmd("room", "Alex's", "den", "--floor", "upstairs")[0] == 0
time.sleep(11)
pid = json.load(open(os.path.join(D, "state", "current.json")))["pid"]
os.kill(pid, signal.SIGKILL)
time.sleep(0.5)
assert "no walk is running" in cmd("status")[1]
assert cmd("room", "attic")[0] == 1                   # no walk: needs a time
assert cmd("room", "attic", "--at", time.strftime("%H:%M:%S", time.localtime(time.time() - 5)))[0] == 0
assert cmd("fix", "attic", "--as", "loft", "--floor", "downstairs")[0] == 0
rc, out = cmd("report")
assert rc == 0 and "| loft | downstairs |" in out and "| alex's den | upstairs |" in out, out
# nobody answers from the first moment on
D, cmd = place("dead", time.time() - house.DEAD[0] - 0.3)
cmd("allow", "glass", "a test")
p = time.time()
rc, out = cmd("start")
print(f"{time.time() - p:.0f} s:", out.strip())
assert rc == 0
assert cmd("stop")[0] == 0
rc, out = cmd("report")
assert rc == 0 and "No room was named" in out and "Where it broke off" in out, out
print("ALL RIGHT")
