#!/bin/bash -x

send() {
    echo "$2: $1"
    screen -S "$2" -X stuff "$1^M"
}

ROOT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
echo $ROOT_DIR

screen -S amy_bot -X quit
screen -dmS "amy_bot"
send "DISPLAY=:99 VM=true uv run $ROOT_DIR/discord/src/main.py" "amy_bot"

screen -S amy_server -X quit
screen -dmS "amy_server"
send "uv run $ROOT_DIR/server/src/main.py" "amy_server"


name=amy_web
screen -S $name -X quit
screen -dmS $name
send "cd $ROOT_DIR/web" $name
send "pnpm run build" $name
send "cd build" $name
send "node index.js" $name
