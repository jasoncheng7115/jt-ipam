#!/usr/bin/env bash
# Prepare a Linux PC so that Sunshine works without anybody sitting in front of it.
#
# Run it on the PC as the user who is signed in to the desktop, not as root. It is safe to run again: it changes only
# what is missing and restarts Sunshine only when something changed.
#
#   (no option)   set up and test
#   --check       show the state, change nothing
#   --undo        take back what this script changed
#
# What it does, and why:
#   1. KDE Plasma asks the person at the screen each time a program wants to see the screen and control the keyboard and
#      mouse. Until somebody answers, Sunshine does not open its ports. KDE keeps a list of programs that need not ask
#      (its own remote desktop server uses it); this adds Sunshine to it. GNOME has no such list.
#   2. Plasma 6.8 no longer lets sandboxed (Flatpak) programs use "capture = kwin"; that line becomes "capture = portal".
#   3. Sunshine starts together with the desktop.
#   4. Sunshine before 2026.1106 can miss the answer from the desktop and then waits forever (fixed upstream in
#      https://github.com/LizardByte/Sunshine/pull/6044). With such a version a small user service watches for exactly
#      that and restarts Sunshine.
#   5. During a connection Sunshine sends the sound of the PC to a device of its own. When the screen was off as the
#      connection began, or Sunshine was restarted, it does not switch back and the PC stays silent. The same service
#      switches back to the PC's own device when nobody is connected.
#   6. Sunshine is restarted and its port is tested.
#
# It installs no packages, opens no firewall port and does not touch passwords or pairings. Nothing is sent anywhere.
set -euo pipefail

APP=dev.lizardbyte.app.Sunshine
UNIT=app-$APP.service
TABLE=kde-authorized
RIGHT=remote-desktop
WAIT="${JT_SUN_WAIT:-120}"
FIXED=2026.1106
WATCH=jt-ipam-sunshine-watch
WATCH_BIN="$HOME/.local/share/jt-ipam-sunshine/$WATCH.sh"
WATCH_UNIT="$HOME/.config/systemd/user/$WATCH.service"
MODE="${1:-}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/jt-ipam-sunshine"
changed=0 bad=0

ok()   { printf '  [ ok ] %s\n' "$*"; }
did()  { printf '  [done] %s\n' "$*"; changed=1; }
todo() { printf '  [need] %s\n' "$*"; bad=1; }
note() { printf '  [note] %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 2; }
have() { command -v "$1" >/dev/null 2>&1; }

case "$MODE" in ''|--check|--undo) ;; *) die "unknown option: $MODE (use --check or --undo)" ;; esac
[ "$(id -u)" -ne 0 ] || die "run this as the user who is signed in to the desktop, without sudo"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
have systemctl || die "this PC does not use systemd"
session_env="$(systemctl --user show-environment 2>/dev/null)" \
  || die "no desktop session of user $(id -un) was found; sign in to the desktop first"
senv() { sed -n "s/^$1=//p" <<<"$session_env" | head -n 1; }

# ── What is installed ──
flat=0
if have flatpak && flatpak info "$APP" >/dev/null 2>&1; then
  flat=1; CONF="$HOME/.var/app/$APP/config/sunshine/sunshine.conf"
elif have sunshine; then
  CONF="${XDG_CONFIG_HOME:-$HOME/.config}/sunshine/sunshine.conf"
  systemctl --user cat "$UNIT" >/dev/null 2>&1 || UNIT=sunshine.service
else
  die "Sunshine is not installed. Install it first, for example: flatpak install --user flathub $APP"
fi
conf_value() { { [ -f "$CONF" ] && sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*\([^[:space:]]*\).*/\1/p" "$CONF" | tail -n 1; } || true; }
PORT="$(conf_value port)"; [[ "$PORT" =~ ^[0-9]+$ ]] || PORT=47989
set_capture() {   # the backup is written once and holds the original
  mkdir -p "$STATE"; [ -e "$STATE/sunshine.conf" ] || cp -p "$CONF" "$STATE/sunshine.conf"
  sed -i "s/^\([[:space:]]*capture[[:space:]]*=[[:space:]]*\).*/\1$1/" "$CONF"
}
listening() { ss -ltnH 2>/dev/null | awk '{print $4}' | grep -q ":$PORT\$"; }
version() {
  if [ $flat = 1 ]; then LC_ALL=C flatpak info "$APP" | sed -n 's/^.*Version[^0-9]*\([0-9][0-9.]*\).*/\1/p' | head -n 1
  else sunshine --version 2>/dev/null | grep -oE '[0-9]{4}\.[0-9.]+' | head -n 1; fi
}
restart() { systemctl --user reset-failed "$UNIT" 2>/dev/null || true; systemctl --user restart "$UNIT"; }   # systemd allows 5 starts in 500 s
allowed() { flatpak permissions "$TABLE" 2>/dev/null | awk -v a="$APP" -v r="$RIGHT" '$2==r && $3==a && $4=="yes" {f=1} END {exit !f}'; }

remove_watch() {
  systemctl --user disable -q --now "$WATCH.service" 2>/dev/null || true
  rm -f "$WATCH_UNIT" "$WATCH_BIN"; systemctl --user daemon-reload
}
write_watch() {
  mkdir -p "$(dirname "$WATCH_BIN")" "$(dirname "$WATCH_UNIT")"
  { printf '#!/usr/bin/env bash\n# Written by jt-ipam-sunshine-pc-setup.sh. Remove it with that script and --undo.\n'
    printf 'UNIT=%q\nLOG=%q\nPORT=%q\nFIXED=%q\nFLAT=%q\nAPP=%q\nHANGS=%q\n' \
      "$UNIT" "$(dirname "$CONF")/sunshine.log" "$PORT" "$FIXED" "$flat" "$APP" "$hangs"
    cat <<'WATCH_EOF'
EVERY="${JT_SUN_EVERY:-5}"
# A session with the desktop starts with "Loaded portal restore token" and goes on with "Found display". When nothing
# follows the first line, the answer was missed.
last() { tail -n 2000 "$LOG" 2>/dev/null | grep -E '\[portalgrab\]|\[wayland\] Found display' | tail -n 1; }
listening() { ss -ltnH | awk '{print $4}' | grep -q ":$PORT\$"; }
running_for() {
  local since; since="$(systemctl --user show -P ActiveEnterTimestampMonotonic "$UNIT")"
  awk -v s="${since:-0}" '{print int($1 - s/1000000)}' /proc/uptime
}
fixed() {
  local v
  if [ "$FLAT" = 1 ]; then v="$(LC_ALL=C flatpak info "$APP" | sed -n 's/^.*Version[^0-9]*\([0-9][0-9.]*\).*/\1/p' | head -n 1)"
  else v="$(sunshine --version 2>/dev/null | grep -oE '[0-9]{4}\.[0-9.]+' | head -n 1)"; fi
  [ -n "$v" ] && [ "$(printf '%s\n%s\n' "$FIXED" "$v" | sort -V | head -n 1)" = "$FIXED" ]
}
# Nobody is connected: as many connections ended as began. A log without these lines (log level too high) says nothing.
idle() {
  systemctl --user is-active -q "$UNIT" || return 0
  grep -q ': Info: ' "$LOG" 2>/dev/null || return 1
  [ "$(grep -c 'CLIENT CONNECTED' "$LOG")" -le "$(grep -c 'CLIENT DISCONNECTED' "$LOG")" ]
}
# Sunshine's own device is still the default although nobody is connected: back to the device used before.
real='' quiet=0
sound() {
  local now sinks to='' id sink own
  now="$(LC_ALL=C pactl get-default-sink 2>/dev/null)" || return 0
  case "$now" in
    sink-sunshine-*) ;;
    ''|auto_null|@*) quiet=0; return 0 ;;
    *) real="$now" quiet=0; return 0 ;;
  esac
  if idle; then quiet=$((quiet + 1)); else quiet=0; fi
  [ "$quiet" -ge 2 ] || return 0                       # a connection that is just starting
  sinks="$(LC_ALL=C pactl list short sinks 2>/dev/null)" || return 0
  # An HDMI device is gone while the screen is off: wait for it instead of taking another one. Anything else that is
  # gone was unplugged: take the first one there is.
  to="$(awk -v r="$real" '$2 ~ /^(sink-sunshine-|auto_null$)/ {next} $2 == r {hit=r} first == "" {first=$2}
    END {print (hit != "" ? hit : tolower(r) ~ /hdmi/ ? "" : first)}' <<<"$sinks")"
  [ -n "$to" ] && pactl set-default-sink "$to" || return 0
  echo "nobody is connected, the sound goes to $to again"
  own=" $(awk '$2 ~ /^sink-sunshine-/ {printf "%s ", $1}' <<<"$sinks")"
  while read -r id sink _; do
    case "$own" in *" ${sink:-none} "*) pactl move-sink-input "$id" "$to" || true ;; esac
  done < <(LC_ALL=C pactl list short sink-inputs 2>/dev/null)
}
if [ "$HANGS" = 1 ] && fixed; then HANGS=0; echo "this Sunshine version does not hang, only the sound is watched"; fi
n=0 before='' restarts=() pause=0
while sleep "$EVERY"; do
  if command -v pactl >/dev/null 2>&1; then sound; fi
  [ "$HANGS" = 1 ] && [ "$(date +%s)" -ge "$pause" ] || continue
  systemctl --user is-active -q "$UNIT" || { n=0; continue; }
  now="$(last)"
  if [[ "$now" == *'Loaded portal restore token'* ]]; then
    if [ "$now" = "$before" ]; then n=$((n + 1)); else n=1; fi
  elif ! listening && [ "$(running_for)" -ge 25 ]; then n=3
  else n=0; fi
  before="$now"
  [ "$n" -ge 3 ] || continue
  n=0
  if fixed; then HANGS=0; echo "this Sunshine version does not hang, only the sound is watched"; continue; fi
  t=$(date +%s); keep=()
  for r in "${restarts[@]}"; do [ $((t - r)) -ge 600 ] || keep+=("$r"); done
  restarts=("${keep[@]}")
  if [ "${#restarts[@]}" -ge 8 ]; then echo "Sunshine still hangs after 8 restarts, waiting 10 minutes"; pause=$((t + 600)); continue; fi
  restarts+=("$t")
  echo "Sunshine waits for an answer it has missed, restarting it"
  systemctl --user reset-failed "$UNIT"; systemctl --user restart "$UNIT"
done
WATCH_EOF
  } > "$WATCH_BIN.new"
  cat > "$WATCH_UNIT.new" <<UNIT_EOF
[Unit]
Description=Restart Sunshine when it hangs and give the sound back to this PC after a connection (jt-ipam)
After=$UNIT

[Service]
ExecStart=/usr/bin/env bash "$WATCH_BIN"
Restart=on-failure
RestartSec=30

[Install]
WantedBy=graphical-session.target
UNIT_EOF
}

desktop="$(senv XDG_CURRENT_DESKTOP)"; kind="$(senv XDG_SESSION_TYPE)"
echo "Sunshine: $([ $flat = 1 ] && echo Flatpak || echo package), desktop: ${desktop:-unknown} (${kind:-unknown}), port: $PORT"

if [ "$MODE" = --undo ]; then
  if [ -e "$STATE/granted" ]; then
    flatpak permission-remove "$TABLE" "$RIGHT" "$APP"; rm -f "$STATE/granted"; did "KDE asks again before Sunshine may see the screen"
  fi
  if [ -e "$STATE/sunshine.conf" ]; then
    old="$(sed -n 's/^[[:space:]]*capture[[:space:]]*=[[:space:]]*\([^[:space:]]*\).*/\1/p' "$STATE/sunshine.conf" | tail -n 1)"
    [ -z "$old" ] || set_capture "$old"
    rm -f "$STATE/sunshine.conf"; did "capture is back to ${old:-its default}"
  fi
  if [ -e "$WATCH_UNIT" ]; then remove_watch; did "the watch service is removed"; fi
  if [ $changed = 1 ]; then restart; else echo "Nothing to undo."; fi
  exit 0
fi

# ── 1. No question on the screen ──
case ":$desktop:" in
  *:KDE:*)
    if ! have flatpak; then todo "the flatpak command is missing; KDE's list of allowed programs is changed with it"
    elif allowed; then ok "KDE lets Sunshine see the screen without asking"
    elif [ "$MODE" = --check ]; then todo "KDE asks at the screen before Sunshine may see it"
    else
      mkdir -p "$STATE"; flatpak permission-set "$TABLE" "$RIGHT" "$APP" yes; : > "$STATE/granted"
      did "KDE lets Sunshine see the screen and use keyboard and mouse without asking"
    fi ;;
  *:GNOME:*) [ "$kind" != wayland ] || note "GNOME cannot skip the question. Answer it once at the screen and let it remember the choice; it may ask again after an update." ;;
  *) note "this desktop is not known to this script; if it asks for permission, answer at the screen" ;;
esac

# ── 2. Capture method ──
capture="$(conf_value capture)"
if [ $flat = 1 ] && [ "$capture" = kwin ]; then
  plasma="$(sed -n 's/^X-KDE-PluginInfo-Version=//p' "${JT_SUN_SESSIONS:-/usr/share/wayland-sessions}/plasma.desktop" 2>/dev/null | head -n 1)"
  if [ -n "$plasma" ] && [ "$(printf '6.8\n%s\n' "$plasma" | sort -V | head -n 1)" != 6.8 ]; then ok "capture = kwin (Plasma $plasma)"
  elif [ "$MODE" = --check ]; then todo "capture = kwin does not work for Flatpak programs on Plasma ${plasma:-6.8 or newer}"
  else set_capture portal; did "capture = kwin changed to portal"; fi
else ok "capture = ${capture:-automatic}"; fi

# ── 3. Start with the desktop ──
if ! systemctl --user cat "$UNIT" >/dev/null 2>&1; then
  if [ $flat = 1 ]; then todo "Sunshine does not start by itself; run: flatpak run --command=additional-install.sh $APP"
  else todo "Sunshine has no service named $UNIT"; fi
elif systemctl --user is-enabled -q "$UNIT"; then ok "Sunshine starts with the desktop"
elif [ "$MODE" = --check ]; then todo "Sunshine does not start with the desktop"
else systemctl --user enable -q "$UNIT"; did "Sunshine starts with the desktop"; fi
if [ -w "${JT_SUN_UINPUT:-/dev/uinput}" ]; then ok "keyboard, mouse and gamepad can be used"
else todo "no access to /dev/uinput, so keyboard, mouse and gamepad will not work; see the Sunshine documentation"; fi
note "Sunshine runs only while somebody is signed in to the desktop. After a restart it needs automatic sign-in."

# ── 4. Sunshine versions that can hang, and the sound after a connection ──
ver="$(version || true)"
hangs=1
if [ -n "$ver" ] && [ "$(printf '%s\n%s\n' "$FIXED" "$ver" | sort -V | head -n 1)" = "$FIXED" ]; then
  hangs=0; ok "Sunshine $ver does not hang while asking for the screen"
elif [ "$(conf_value capture)" != portal ] && [ $flat = 0 ]; then
  hangs=0; ok "Sunshine ${ver:-(unknown version)} does not ask the desktop for the screen"
fi
if case ":$desktop:" in *:KDE:*) false ;; *) true ;; esac; then
  [ $hangs = 0 ] || note "Sunshine ${ver:-(unknown version)} can hang while asking for the screen; restart it when it does, or update to $FIXED or newer"
elif [ "$MODE" = --check ]; then
  if systemctl --user is-active -q "$WATCH.service"; then ok "the watch service is running"
  else todo "nothing restarts Sunshine when it hangs or gives the sound back to this PC after a connection"; fi
else
  write_watch
  if cmp -s "$WATCH_BIN.new" "$WATCH_BIN" && cmp -s "$WATCH_UNIT.new" "$WATCH_UNIT" && systemctl --user is-active -q "$WATCH.service"; then
    rm -f "$WATCH_BIN.new" "$WATCH_UNIT.new"; ok "the watch service is running"
  else
    mv -f "$WATCH_BIN.new" "$WATCH_BIN"; mv -f "$WATCH_UNIT.new" "$WATCH_UNIT"
    systemctl --user daemon-reload; systemctl --user enable -q "$WATCH.service"; systemctl --user restart "$WATCH.service"
    printf '  [done] %s\n' "a watch service restarts Sunshine when it hangs and gives the sound back to this PC after a connection"
  fi
fi

# ── 5. Restart and test ──
if [ "$MODE" != --check ] && systemctl --user cat "$UNIT" >/dev/null 2>&1; then
  if [ $changed = 1 ] || ! listening; then restart; fi
  for _ in $(seq 1 "$WAIT"); do ! listening || break; sleep 1; done
fi
if listening; then ok "Sunshine answers on port $PORT"
else
  todo "Sunshine does not answer on port $PORT"
  log="$(dirname "$CONF")/sunshine.log"; [ ! -f "$log" ] || { echo "Last lines of $log:"; tail -n 8 "$log" | sed 's/^/    /'; }
fi

if [ $bad = 0 ]; then echo "Ready. Go back to jt-ipam and choose \"Check connection\" or pair this PC."; else echo "Not finished, see [need] above."; exit 1; fi
