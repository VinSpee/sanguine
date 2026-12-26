#!/bin/sh
# Runs a built app on this Mac and checks that it puts the gray filter and Night Shift back after
# each way it can end. It uses settings of its own and tints the screen for a few seconds at a time.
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
mac() { echo "gray $(field filter.on) kind $(field filter.kind) strength $(field filter.amount) night $(field night)"; }
whites() { echo "$(field white.0.0) $(field white.0.1) $(field white.0.2)"; }
curves_are() { # red, green and blue, as parts of the display's own white
    [ "$own" = "  " ] || echo "$own $(whites)" | awk -v r="$1" -v g="$2" -v b="$3" '
        function off(a, b) { return a > b ? a - b : b - a }
        { exit !(off($4, $1 * r) < 0.01 && off($5, $2 * g) < 0.01 && off($6, $3 * b) < 0.01) }'
}

choose() { # on, mode
    cat > "$SANGUINE_FOLDER/new.json" <<JSON
{"on":$1,"peek":false,"follow":false,"pick":{"mode":"$2","at":0},
 "slots":[{"minute":420,"mode":"Newsprint"}],"leave":[],
 "dials":[{"gray":0,"soft":0,"grain":0,"dim":0},{"gray":100,"soft":16,"grain":44,"dim":0},
          {"gray":50,"soft":0,"grain":0,"dim":0},{"gray":100,"soft":0,"grain":0,"dim":0},
          {"gray":100,"soft":0,"grain":0,"dim":30},{"gray":100,"soft":0,"grain":0,"dim":20}]}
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

lamp_is_on() { [ "$(field filter.on) $(field filter.kind) $(field filter.amount) $(field night) $(field noted)" = "true 1 1000000 false true" ] && curves_are 1 0.70 0.35; }
all_is_back() { [ "$(mac) $(field noted)" = "$before false" ] && curves_are 1 1 1; }
expect() { # words, check. The app looks at its settings every 5 to 7 seconds.
    for _ in $(seq 12); do
        look
        if "$2"; then echo "ok   $1"; return 0; fi
        sleep 1
    done
    echo "FAIL $1: $(mac), white $(whites), note $(field noted)"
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
before=$(mac)
own=$(whites)
echo "Before: $before, white ${own:-none}"
[ "$own" != "  " ] || echo "The display is asleep, so the curves go unchecked."

choose true Lamp; start
expect "Lamp turns the gray filter on and pauses Night Shift" lamp_is_on
choose false Lamp
expect "off puts everything back" all_is_back
choose true Lamp
expect "Lamp comes on again" lamp_is_on
stop KILL
expect "a crash is put back by the watcher" all_is_back
start
expect "a relaunch goes back to Lamp" lamp_is_on
stop TERM
expect "an app ended by a signal is put back by the watcher" all_is_back
start
expect "Lamp comes on once more" lamp_is_on
kill -KILL "$watcher"
stop KILL
sleep 1
look
if lamp_left=$(field noted) && [ "$lamp_left" = true ]; then echo "ok   with the watcher killed too, the note stays"; else echo "FAIL the note is gone"; failed=1; fi
choose false Lamp; start
expect "the next launch puts everything back" all_is_back
exit "$failed"
