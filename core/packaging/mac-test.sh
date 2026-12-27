#!/bin/bash
# Installs Mateen from its disk image as an instructor would, does a whole course, and brings the real model. mac-test.sh DMG MODEL EXAMPLE RESULTS
# For a computer made for tests: it writes to /Applications and to the model's folder.
set -euo pipefail
dmg=$1 model=$2 example=$3 results=$4
mkdir -p "$results"
own="$HOME/Library/Application Support/Mateen"
if [ -e "$own" ]; then echo "Mateen was used on this computer: this test would delete its settings"; exit 1; fi
work=$(mktemp -d)
hdiutil attach -quiet -nobrowse -mountpoint "$work/disk" "$dmg"
cp -R "$work/disk/Mateen.app" /Applications/
hdiutil detach -quiet "$work/disk"
app=/Applications/Mateen.app
codesign --verify --deep --strict "$app"
minimum=0
while read -r file; do  # the oldest macOS that every part can run on
  if [[ $(file -b "$file") == *Mach-O* ]]; then
    v=$(otool -l "$file" | awk '/minos/ && !seen {print $2; seen=1}'); v=${v%%.*}
    if [ "${v:-0}" -gt "$minimum" ]; then minimum=$v; echo "macOS $v: ${file##*/}"; fi
  fi
done < <(find "$app" -type f)
echo "needs macOS $minimum"
if [ "$minimum" -gt "$(plutil -extract LSMinimumSystemVersion raw "$app/Contents/Info.plist" | cut -d. -f1)" ]; then echo "Info.plist promises an older macOS"; exit 1; fi

new_case() {
  local folder="$work/$1 ملفات المقرر"
  mkdir "$folder"
  cp "$example/course.toml" "$example/grades.xlsx" "$folder"
  if [ "$1" = pdf ]; then cp "$example"/pdf/*.pdf "$folder"; else cp "$example/specification.docx" "$example/questions.docx" "$folder"; fi
  cp "$model" "$folder/model.gguf"
  echo "$folder"
}
try() { # name, seconds, arguments
  local folder=$1 limit=$2; shift 2
  began=$(python3 -c "import time; print(time.time())")
  open -n "$app" --args --self-test "$folder" "$@"
  for _ in $(seq "$limit"); do
    for p in $(pgrep -x Mateen llama-server || true); do lsof -nP -i -a -p "$p" 2>/dev/null | awk 'NR>1{print $1, $9, $10}' >> "$work/network" || true; done
    [ -f "$folder/result.json" ] && break
    sleep 1
  done
  [ -f "$folder/result.json" ] || { echo "no result after $limit seconds"; screencapture -x "$results/stuck.png" || true; exit 1; }
  sleep 1
}
closed() { for _ in $(seq 60); do pgrep -x Mateen >/dev/null || break; sleep 1; done; ! pgrep -x Mateen >/dev/null || { echo "Mateen did not close"; exit 1; }
  sleep 1; ! pgrep -x llama-server >/dev/null || { echo "the model outlived Mateen"; exit 1; }; }
passed() { python3 - "$1" "$began" <<'P'
import json, sys
r = json.load(open(sys.argv[1], encoding="utf-8"))
print(r["ok"], r.get("seconds"), r.get("error", ""), r.get("status", {}).get("notes"), f"opened in {r['ready_at'] - float(sys.argv[2]):.1f} s" if "ready_at" in r else "")
sys.exit(not r["ok"])
P
}
: > "$work/network"
open -n "$app"; sleep 13; screencapture -x "$results/opened.png" || true
pkill -x Mateen; sleep 2
came=$(cat "$own"/model/* 2>/dev/null | wc -c)  # the model began to come by itself. The next steps start without it
if [ "$came" -eq 0 ]; then echo "the model did not begin to come by itself"; exit 1; fi
echo "came by itself: $came bytes"; rm -rf "$own"
for name in whole pdf; do
  folder=$(new_case "$name")
  try "$folder" 180
  if [ "$name" = whole ]; then screencapture -x "$results/window.png" || true; fi
  closed
  cp "$folder/result.json" "$results/$name.json"
  passed "$results/$name.json"
done
folder="$work/course ملفات المقرر"  # a whole Arabic course without a model, compared with the answers
uv run --no-sync python packaging/course-trial.py make "$folder"
try "$folder" 180 --course
screencapture -x "$results/course.png" || true
closed
uv run --no-sync python packaging/course-trial.py check "$folder" "$results/course"
folder=$(new_case force)
try "$folder" 180 --hold
pgrep -x llama-server >/dev/null || { echo "the model was not running, so this proves nothing"; exit 1; }
pkill -9 -x Mateen; sleep 4
if pgrep -x llama-server >/dev/null; then echo "the model outlived Mateen"; exit 1; fi
sort -u "$work/network" | sed -E 's/:[0-9]+/:PORT/g' | sort -u | tee "$results/network.txt"
grep -q "127.0.0.1" "$results/network.txt" || { echo "no connection was seen, so the network check proves nothing"; exit 1; }
if grep -vE '^[^ ]+ (127\.0\.0\.1|\[::1\]|localhost|\*):[^ >]*(->(127\.0\.0\.1|\[::1\]|localhost):[^ ]*)? ' "$results/network.txt"; then echo "a connection left this computer"; exit 1; fi
mkdir "$work/get"
try "$work/get" 1000 --get
cp "$work/get/result.json" "$results/get.json"
passed "$results/get.json"
closed
echo "mac program passed"
