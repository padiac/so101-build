# On the Pi: XLeRobot's Joy-Con program, until /tmp/xle_stop; then what is up folds, the motors get their settings back, our server starts again.
import os
import signal
import subprocess as sp
import time

X, STOP = "/home/padiac/so101/xle/", "/tmp/xle_stop"
PY, ENV = X + "venv/bin/python", dict(os.environ, PYTHONPATH=X + "pkg", PYTHONUNBUFFERED="1")
signal.signal(signal.SIGINT, signal.default_int_handler)
if os.path.exists(STOP):
    os.remove(STOP)


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def one():
    """True: it ended by itself after a while, try again."""
    p = sp.Popen([PY, "teleop.py"], cwd=X + "pkg", env=ENV, stdin=sp.PIPE, stdout=open(X + "teleop.log", "w"), stderr=sp.STDOUT); t = time.time()
    p.stdin.write(b"\n"); p.stdin.flush(); say("started, both arms folded")
    while p.poll() is None and not os.path.exists(STOP):
        time.sleep(.2)
    say("told to stop" if p.poll() is None else "ended by itself"); again = time.time() - t > 30
    if p.poll() is None:
        p.send_signal(signal.SIGINT)
        try:
            p.wait(8)
        except sp.TimeoutExpired:
            p.kill()
    p.wait(); r = sp.run([PY, "motors.py", "fold"], cwd=X, env=ENV, capture_output=True, text=True); say(r.stdout, r.stderr[-1500:])
    return again and r.returncode == 0 and not os.path.exists(STOP)


rec = sp.Popen(["/home/padiac/so101/venv/bin/python", "-u", "/home/padiac/so101/repo/tools/joycon/record.py", "joycon"], stdin=sp.DEVNULL, stdout=open("/home/padiac/so101/record.log", "a"), stderr=sp.STDOUT)
while one():
    pass
rec.terminate(); rec.wait()                                # it has the cameras, which our server needs
say(sp.run(["sh", "/home/padiac/so101/start_cart.sh"], capture_output=True, text=True).stdout, "done")
