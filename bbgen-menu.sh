#!/bin/bash
# bbgen menu - click-and-go launcher for the Steam Deck (Desktop Mode)
# First run installs everything by itself. Then it asks what you want to make.

# open in a visible terminal window if started by double-click
if [ ! -t 1 ]; then
  exec konsole --hold -e bash "$0" "$@"
fi

APP="$HOME/bbgen"
ENV="$HOME/bbgen-env"
PY="$ENV/bin/python"
OUT="$HOME/Music/Binaural"

echo "=== bbgen ==="

# ---- 1. one-time setup -------------------------------------------------------
mkdir -p "$APP"
# take the NEWEST download, even if the browser named it "bbgen (1).py", "bbgen (2).py"...
newest() { ls -t "$HOME"/Downloads/$1 2>/dev/null | head -1; }
for pat in "bbgen*.py:bbgen.py" "my_preset*.json:my_preset.json"; do
  src=$(newest "${pat%%:*}"); dst="$APP/${pat##*:}"
  if [ -n "$src" ] && { [ ! -f "$dst" ] || [ "$src" -nt "$dst" ]; }; then cp "$src" "$dst"; fi
done
# also accept bbgen.py lying next to this script
HERE="$(cd "$(dirname "$0")" && pwd)"
[ -f "$HERE/bbgen.py" ] && [ ! -f "$APP/bbgen.py" ] && cp "$HERE/bbgen.py" "$APP/"
if [ ! -f "$APP/bbgen.py" ]; then
  echo "Can't find bbgen.py. Put it in your Downloads folder and start me again."; exit 1
fi
if [ ! -x "$PY" ] || ! "$PY" -c "import numpy, soundfile, soxr" 2>/dev/null; then
  echo "First time: installing (needs internet, about 1 minute)..."
  python3 -m venv "$ENV" && "$PY" -m pip install --quiet --upgrade pip && "$PY" -m pip install --quiet numpy soundfile soxr \
    || { echo "Install failed - check internet and try again."; exit 1; }
  echo "Installed."
fi
cd "$APP"

# ---- helpers: KDE dialogs if available, else plain text menus ---------------
HAVE_KD=0; command -v kdialog >/dev/null && [ -n "$DISPLAY$WAYLAND_DISPLAY" ] && HAVE_KD=1

pick() {  # pick "Title" key1 "label1" key2 "label2" ...
  local title="$1"; shift
  if [ $HAVE_KD = 1 ]; then
    kdialog --title "bbgen" --menu "$title" "$@"
  else
    local keys=() labels=() i=1
    while [ $# -gt 0 ]; do keys+=("$1"); labels+=("$2"); shift 2; done
    echo >&2; echo "$title" >&2
    for l in "${labels[@]}"; do echo "  $i) $l" >&2; i=$((i+1)); done
    read -rp "Number: " n
    [ -n "$n" ] && [ "$n" -ge 1 ] 2>/dev/null && echo "${keys[$((n-1))]}"
  fi
}
pick_folder() {
  if [ $HAVE_KD = 1 ]; then
    kdialog --title "Pick an album folder" --getexistingdirectory "$HOME/Music"
  else
    read -rp "Album folder path (drag folder into this window): " d; eval echo "$d"
  fi
}
yesno() {
  if [ $HAVE_KD = 1 ]; then kdialog --title "bbgen" --yesno "$1"; else read -rp "$1 [y/n] " a; [ "$a" = y ]; fi
}

# ---- 2. what to make --------------------------------------------------------
MODE=$(pick "Tones only, or under your own music?" \
  tones  "Tones only (with soft noise bed)" \
  music  "Mix under my own album(s)" \
  spaceonly "8D / 16D music only - no beats")
[ -z "$MODE" ] && { echo "Cancelled."; exit 0; }

if [ "$MODE" = spaceonly ]; then PRESET=alpha-calm; else
PRESET=$(pick "Which session?" \
  alpha-calm        "Alpha Calm - 9 Hz relaxed focus (20 min)" \
  schumann          "Schumann - 7.83 Hz, rain (30 min)" \
  theta-joy         "Theta Joy - 5 Hz meditation (30 min)" \
  ocean-theta       "Ocean Theta - theta under ocean surf (40 min)" \
  deep-meditation   "Deep Meditation - stepped descent (45 min)" \
  deep-delta        "Deep Delta - 4 / 2 Hz (30 min)" \
  epsilon-descent   "Epsilon Descent - down to 0.2 Hz (40 min)" \
  sleep-descent     "Sleep - 10 to 2 Hz, fades out (40 min)" \
  focus-gamma       "Focus - beta + 40 Hz bursts (20 min, max 1x/day)")
[ -z "$PRESET" ] && { echo "Cancelled."; exit 0; }
fi

VARY=$((RANDOM % 900 + 1))   # new variation every time -> keeps it fresh

if [ "$MODE" = tones ]; then
  MV=$(pick "Should the background move around your head? (the beats always stay still)" \
    none "No - normal" \
    8d   "8D - background circles around you" \
    16d  "16D - two background layers circle opposite ways, near and far")
  SPACE=(); [ -n "$MV" ] && [ "$MV" != none ] && SPACE=(--$MV)
  LEN=$(pick "How long?" \
    std "Standard length of this session" \
    20 "20 minutes" 30 "30 minutes" 45 "45 minutes" 60 "60 minutes" 90 "90 minutes")
  LENARG=(); [ -n "$LEN" ] && [ "$LEN" != std ] && LENARG=(--minutes "$LEN")
  echo; echo "Making $PRESET (variation $VARY)..."
  "$PY" bbgen.py --preset "$PRESET" --vary "$VARY" "${SPACE[@]}" "${LENARG[@]}" --outdir "$OUT"
else
  FOLDERS=()
  while :; do
    F=$(pick_folder); [ -n "$F" ] && FOLDERS+=("$F") && echo "  + $F"
    yesno "Add another album folder to the same mix?" || break
  done
  [ ${#FOLDERS[@]} -eq 0 ] && { echo "No folder chosen."; exit 0; }
  if [ "$MODE" = spaceonly ]; then MV_DEFAULT=8d; else MV_DEFAULT=none; fi
  MV=$(pick "Should the music move around your head?" \
    none "No - normal stereo" \
    8d   "8D - music circles around you (one turn every 12 s)" \
    16d  "16D - two sound layers circle opposite ways, near and far")
  [ -z "$MV" ] && MV=$MV_DEFAULT
  [ "$MODE" = spaceonly ] && [ "$MV" = none ] && MV=8d
  SPACE=(); [ "$MV" != none ] && SPACE=(--$MV)
  NOBEATS=(); [ "$MODE" = spaceonly ] && NOBEATS=(--no-beats)
  [ "$MODE" = spaceonly ] && LV=normal || LV=$(pick "How loud should the beats be under the music?" \
    normal "Normal (recommended)" \
    subtle "Barely audible (subtle)" \
    clear  "Clearly audible (strongest effect)")
  case "$LV" in subtle) LEVEL=-20 ;; clear) LEVEL=-9 ;; *) LEVEL=-14 ;; esac
  LEN=$(pick "How long should the session be?" \
    std "As long as the music" \
    20 "20 min (cut down or repeat the music)" 30 "30 min" 45 "45 min" 60 "60 min" 90 "90 min")
  LENARG=(); [ -n "$LEN" ] && [ "$LEN" != std ] && LENARG=(--minutes "$LEN")
  JOIN=()
  [ ${#LENARG[@]} -eq 0 ] && yesno "Join everything into ONE long file? (No = one file per track)" && { [ "$MODE" = spaceonly ] && JOIN=(--join "$MV music $VARY") || JOIN=(--join "$PRESET mix $VARY"); }
  echo; [ "$MODE" = spaceonly ] && echo "Making $MV version of ${#FOLDERS[@]} folder(s)..." || echo "Mixing $PRESET under ${#FOLDERS[@]} folder(s)..."
  "$PY" bbgen.py --preset "$PRESET" --vary "$VARY" --music "${FOLDERS[@]}" --layer-db="$LEVEL" "${SPACE[@]}" "${NOBEATS[@]}" "${LENARG[@]}" "${JOIN[@]}" --outdir "$OUT"
fi

echo
echo "Finished. Your files are in: $OUT"
echo "Open Strawberry -> add $OUT to the collection (only needed once)."
echo "Remember: EasyEffects crossfeed OFF, low volume."
[ $HAVE_KD = 1 ] && command -v dolphin >/dev/null && dolphin "$OUT" >/dev/null 2>&1 &
echo "You can close this window."
