#!/bin/sh
# On the Pi: steer the cart with the two Switch Joy-Cons, by XLeRobot's own program. From the PC: ssh pi sh so101/repo/tools/joycon/go.sh
# + on the right Joy-Con lifts the right arm, + again folds it; - on the left one the same for the left arm. A hot arm (45 degrees) folds by itself.
# To end it and start our server again: ssh pi touch /tmp/xle_stop
# Keys: HANDOFF.md. Steering is theirs, unchanged (github.com/Vector-Wangel/XLeRobot, 7_xlerobot_2wheels_teleop_joycon.py); fit.py holds what differs here.
set -e
H=$(cd "$(dirname "$0")" && pwd); S=$HOME/so101; X=$S/xle
if pgrep -f "launch[.]py" > /dev/null; then echo "already running"; exit 0; fi
mkdir -p "$X/pkg"; cd "$X"
if [ ! -d src ]; then git clone -q --depth 1 --filter=blob:none --sparse https://github.com/Vector-Wangel/XLeRobot.git src; (cd src && git fetch -q --depth 1 origin 7af6d56 2>/dev/null || true; git sparse-checkout set software); fi
if [ ! -d venv ]; then
  "$S/venv/bin/python" -m venv venv
  ls -d "$S"/venv/lib/python3.12/site-packages > "$(venv/bin/python -c 'import site; print(site.getsitepackages()[0])')/so101.pth"
  venv/bin/python -m pip -q install hidapi pyglm pyzmq
fi
[ -e pkg/joyconrobotics ] || cp -r src/software/joyconrobotics pkg/joyconrobotics
[ -e pkg/xlerobot_model ] || cp -r src/software/src/model pkg/xlerobot_model
[ -e pkg/lerobot_robot_xlerobot_2wheels ] || cp -r src/software/src/robots/xlerobot_2wheels pkg/lerobot_robot_xlerobot_2wheels
echo "from hidraw import *" > pkg/hid.py                    # plain "hid" looks on USB only and finds no Joy-Con on Bluetooth
cp "$H/fit.py" "$H/motors.py" "$H/launch.py" .; cp "$H/gentle.py" pkg/
python3 fit.py
N=$(for h in /sys/class/hidraw/hidraw*; do if grep -q "HID_NAME=Joy-Con" $h/device/uevent; then echo /dev/$(basename $h); fi; done)
[ "$(echo $N | wc -w)" = 2 ] || { echo "both Joy-Cons must be connected first: press a key on each"; exit 1; }
sudo -n setfacl -m u:$(id -un):rw $N                        # until they are switched off; they belong to root
if pgrep -f "llm/arm_serve[r].py" > /dev/null; then curl -s -m 40 -d "{}" localhost:8765/quit > /dev/null; sleep 2; fi
rm -f /tmp/xle_stop
PYTHONPATH=pkg venv/bin/python motors.py save
setsid nohup python3 launch.py > launch.log 2>&1 < /dev/null &
sleep 1; echo "in about ten seconds: + right arm, - left arm"
