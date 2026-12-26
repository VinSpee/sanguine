#!/bin/sh
# Runs a built app on this Mac and checks that it puts Night Shift and its note back after each way it
# can end. macOS does not report the colors on the screen, so watch them: they turn amber at each "is
# on" line and return at each "back" line. It uses settings of its own.
#
#   tools/prove.sh ~/Applications/Sanguine.app
set -eu
app=$1
bin="$app/Contents/MacOS/$(basename "$app" .app)"
if pgrep -xq "$(basename "$app" .app)"; then echo "Quit the app first. Two copies would undo each other's work." >&2; exit 1; fi

SANGUINE_FOLDER=$(mktemp -d)
export SANGUINE_FOLDER
pid=0 watcher=0 failed=0

# Every look starts the app once, and each start is a new client of the window server. So a check
# looks once and reads all its fields from that, and looks are a second apart.
look() { "$bin" state > "$SANGUINE_FOLDER/state.json"; }
field() { plutil -extract "$1" raw - < "$SANGUINE_FOLDER/state.json" 2>/dev/null || true; }
choose() { # on, mode
    cat > "$SANGUINE_FOLDER/new.json" <<JSON
{"on":$1,"peek":false,"follow":false,"pick":{"mode":"$2","at":0},
 "slots":[{"minute":420,"mode":"Newsprint"}],"leave":[],
 "dials":[{"gray":0,"soft":0,"dim":0},{"gray":100,"soft":0,"dim":4},
          {"gray":50,"soft":0,"dim":0},{"gray":100,"soft":0,"dim":0},
          {"gray":100,"soft":0,"dim":30},{"gray":100,"soft":0,"dim":20}]}
JSON
    mv "$SANGUINE_FOLDER/new.json" "$SANGUINE_FOLDER/settings.json"
}
start() {
    "$bin" &
    pid=$!
    for _ in $(seq 50); do
        watcher=$(pgrep -P "$pid" || true)
        [ -z "$watcher" ] || return 0
        sleep 0.1
    done
    echo "FAIL the watcher did not start"; exit 1
}
stop() { kill "-$1" "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; }

lamp_is_on() { [ "$(field night) $(field noted) $(field tinted)" = "false true true" ]; }
all_is_back() { [ "$(field night) $(field noted) $(field tinted)" = "$before false false" ]; }
expect() { # words, check. The app looks at its settings every 5 to 7 seconds.
    for _ in $(seq 12); do
        look
        if "$2"; then echo "ok   $1"; return 0; fi
        sleep 1
    done
    echo "FAIL $1: Night Shift $(field night), note $(field noted), tint noted $(field tinted)"
    failed=1
}
cleanup() {
    stop KILL
    choose false Lamp
    look
    if [ "$(field noted)" = true ]; then start; expect "a last put-back" all_is_back; stop TERM; fi
    for _ in $(seq 20); do [ -n "$watcher" ] && kill -0 "$watcher" 2>/dev/null || break; sleep 0.1; done
    rm -rf "$SANGUINE_FOLDER"
}
trap cleanup EXIT

look
before=$(field night)
echo "Before: Night Shift $before"

choose true Lamp; start
expect "Lamp is on and Night Shift is paused" lamp_is_on
choose false Lamp
expect "off puts everything back" all_is_back
choose true Lamp
expect "Lamp is on again" lamp_is_on
stop KILL
expect "a crash is put back by the watcher" all_is_back
start
expect "after a relaunch Lamp is on" lamp_is_on
stop TERM
expect "an app ended by a signal is put back by the watcher" all_is_back
start
expect "Lamp is on once more" lamp_is_on
kill -KILL "$watcher"
stop KILL
sleep 1
look
if lamp_left=$(field noted) && [ "$lamp_left" = true ]; then echo "ok   with the watcher killed too, the note stays"; else echo "FAIL the note is gone"; failed=1; fi
choose false Lamp; start
expect "the next launch puts everything back" all_is_back
exit "$failed"
