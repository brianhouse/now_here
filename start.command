#!/bin/bash
# Double-click to start or restart the API and the desktop app.
# To stop both, press Ctrl+C or close the window.
cd "$(dirname "$0")"

docker ps > /dev/null 2>&1 || { echo "Starting OrbStack"; open -ga OrbStack; }
until docker ps > /dev/null 2>&1; do sleep 1; done
docker compose up -d --wait || exit

listening() { lsof -t -i tcp:$1 -s tcp:listen; }

serve() {
    listening $2 | xargs kill
    if pgrep -f "while true.*--port $2" > /dev/null; then
        echo "The crontab starts $1 again within 10 seconds."
        return
    fi
    while listening $2 > /dev/null; do sleep 0.2; done
    (cd $1 && exec venv/bin/uvicorn --port $2 --no-access-log server:app) &
}

serve core 8766
serve interfaces/desktop 8767
echo "Desktop app: http://localhost:8767"
wait
