#!/bin/sh
# Tries the plugin in the real kitty, in a home of its own: tests/run.sh [kitty]
# It needs a display, which can be one that nobody sees: xvfb-run -a tests/run.sh
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
home=$(mktemp -d)
export HOME="$home" XDG_CONFIG_HOME="$home/.config" XDG_DATA_HOME="$home/.local/share" XDG_STATE_HOME="$home/.local/state" XDG_CACHE_HOME="$home/.cache"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME/themespace"
hub="$home/hub"
step() { echo "- $1"; }
fail() { echo "FAILED: $1" >&2; exit 1; }
same() { [ "$1" = "$2" ] || fail "\"$1\" is not \"$2\""; }
# Up to 5 seconds, for what an app does in its own time.
until_so() {
  what=$1; shift
  for _ in $(seq 50); do if "$@"; then return; fi; sleep 0.1; done
  ls -la "${config:-.}" >&2; at get-text --match recent:0 >&2 || true; cat "$home/log" >&2; fail "$what"
}
app=$(command -v "${1:-kitty}")
config="$XDG_CONFIG_HOME/kitty"
mkdir -p "$config/themes"
ln -s "$here" "$config/kitty-themespace"
printf 'background #123456\nallow_remote_control yes\nupdate_check_interval 0\nmap ctrl+shift+p>t kitten kitty-themespace/themespace.py\n' >"$config/kitty.conf"
printf '## name: Mine\nbackground #654321\nforeground #abcdef\n' >"$config/themes/mine.conf"
at() { "$app" @ --to "unix:$home/socket" "$@"; }
says() { at get-text --match "$1" 2>/dev/null; }
# Its window is the only one with that name.
shows() { says title:ThemeSpace | grep -qF "$1"; }
hides() { ! shows "$1"; }
back() { [ "$(at get-colors 2>/dev/null | awk '$1 == "background" { print $2 }')" = "$1" ]; }
stop() { if [ -n "${pid:-}" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi; }
trap 'stop; sleep 0.3; rm -rf "$home" || true' EXIT
start() {
  stop; rm -f "$home/socket"
  "$app" --listen-on "unix:$home/socket" sleep 1000 >"$home/log" 2>&1 &
  pid=$!
  until_so "kitty didn't start: $(tail -n 3 "$home/log")" at ls >/dev/null 2>&1
}
menu() { at action kitten kitty-themespace/themespace.py; until_so "no list" shows "Enter puts on"; }
type_in() { at send-text --match title:ThemeSpace -- "$1"; }
key() { at send-key --match title:ThemeSpace "$1"; }
closed() { ! at ls | grep -q '"title": "ThemeSpace"'; }
find_theme() { type_in "$1"; until_so "not found: $1" shows "$2"; until_so "it doesn't find" shows "› $1"; }

step "nothing changes until a pick"
start; until_so "theirs isn't on" back "#123456"
menu
shows "Mine" && shows installed || fail "one that was installed isn't there"
hides "My own settings" || fail "there's nothing to go back from"
[ -z "${LOOK:-}" ] || at get-text --ansi --match title:ThemeSpace >"$LOOK"
key escape; until_so "still open" closed
[ "$(ls "$config" | wc -l)" = 3 ] || fail "listing changed something"

step "a pick puts it on"
menu; find_theme dracula Dracula; key enter
until_so "not put on" back "#282a36"

step "it stays when kitty starts again"
start; until_so "not kept" back "#282a36"

step "one for light mode leaves the dark one"
menu; shows "● Dracula" || fail "it isn't marked"
key tab; until_so "no mode" hides "light and dark"
hides installed || fail "one that kitty had is for a mode"
find_theme catppuccin Catppuccin; key enter; until_so "still open" closed
until_so "the light one isn't there" grep -q "themespace: catppuccin" "$config/light-theme.auto.conf"
grep -q "#eff1f5" "$config/light-theme.auto.conf" || fail "it isn't the light half"
grep -q "themespace: dracula" "$config/dark-theme.auto.conf" || fail "the dark one is gone"

step "one that kitty had, and the way back"
menu; find_theme mine Mine; key enter; until_so "not put on" back "#654321"
menu; find_theme "my own" "My own settings"; key enter
until_so "not back" back "#123456"
[ ! -e "$config/dark-theme.auto.conf" ] || fail "a file is left"

step "files of theirs come back"
echo "background #777777" | tee "$config/dark-theme.auto.conf" "$config/light-theme.auto.conf" >"$config/no-preference-theme.auto.conf"
menu; find_theme nord Nord; key enter; until_so "not put on" back "#2e3440"
menu; find_theme "my own" "My own settings"; key enter; until_so "not back" back "#777777"

step "with the hub, it's the hub's"
menu; find_theme nord Nord; key enter; until_so "not put on" back "#2e3440"
cat >"$hub" <<'END'
#!/bin/sh
[ "$3" = kitty ] || exit 1
[ "$4" = --json ] && echo '{"others":["Zed"],"light":null,"dark":null,"themes":[{"id":"x","name":"From the hub","light":null,"dark":{"background":"#010203","foreground":"#ffffff","surface":"#111111","hover":"#222222","muted":"#888888","accent":"#ff00ff","syntaxString":"#00ff00","syntaxKeyword":"#0000ff","syntaxNumber":"#ff0000"}}]}'
[ "$4" = x ] && echo "background #010203" | tee "$XDG_CONFIG_HOME/kitty/dark-theme.auto.conf" "$XDG_CONFIG_HOME/kitty/light-theme.auto.conf" >"$XDG_CONFIG_HOME/kitty/no-preference-theme.auto.conf"
exit 0
END
chmod +x "$hub"; echo "$hub" >"$XDG_DATA_HOME/themespace/program"
menu
shows "Also changes Zed" || fail "it doesn't say what else changes"
hides Comfy || fail "the plugin's own themes are there too"
find_theme "from the" "From the hub"; key enter
until_so "not asked" grep -qx "background #010203" "$config/dark-theme.auto.conf"
until_so "the old files are kept" [ ! -e "$XDG_STATE_HOME/themespace/kitty" ]

step "a hub without kitty, none, and one that fails"
printf '#!/bin/sh\nexit 3\n' >"$hub"; menu; key escape; until_so "still open" closed
rm "$hub"; menu; key escape; until_so "still open" closed
printf '#!/bin/sh\necho "It broke." >&2; exit 1\n' >"$hub"; chmod +x "$hub"
at action kitten kitty-themespace/themespace.py; until_so "it says nothing" sh -c "'$app' @ --to 'unix:$home/socket' get-text --match recent:0 | grep -q 'It broke.'"
echo "All passed, in $("$app" --version)."
