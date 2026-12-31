#!/bin/sh
# On the Raspberry Pi: start the server for both arms, head and wheels, detached. Log: ~/so101/arm.log
cd "$HOME/so101/repo" || exit 1
if pgrep -f "tools/llm/arm_server.py" > /dev/null; then echo "already running"; exit 0; fi
setsid nohup "$HOME/so101/venv/bin/python" -u tools/llm/arm_server.py --robot "${1:-cart_arms}" > "$HOME/so101/arm.log" 2>&1 < /dev/null &
sleep 1; echo started
