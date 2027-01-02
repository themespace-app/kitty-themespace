#!/bin/sh
# Tries the plugin in the real kitty, in a home of its own: tests/run.sh [kitty]
# It needs a display, which can be one that nobody sees: xvfb-run -a tests/run.sh
# PART=alone or PART=hub tries only what it does without the hub, or with it.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
home=$(mktemp -d)
export HOME="$home" XDG_CONFIG_HOME="$home/.config" XDG_DATA_HOME="$home/.local/share" XDG_STATE_HOME="$home/.local/state" XDG_CACHE_HOME="$home/.cache"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME/themespace"
hub="$home/hub"
# Without this, it opens on the real screen, also in a hidden display.
unset WAYLAND_DISPLAY
# It can reach the pretend ThemeSpace of this test, and nothing else.
site=$(mktemp -d)
python3 "$here/tests/site.py" "$site" "$here/themes.tsv" >"$site/port" &
site_pid=$!
trap 'kill "$site_pid"; rm -rf "$home" "$site"' EXIT
while [ ! -s "$site/port" ]; do sleep 0.1; done
server="http://127.0.0.1:$(cat "$site/port")"
export THEMESPACE_SERVER="$server" http_proxy=http://127.0.0.1:1 https_proxy=http://127.0.0.1:1 no_proxy=127.0.0.1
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
trap 'stop; kill "$site_pid"; sleep 0.3; rm -rf "$home" "$site" || true' EXIT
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
# What a tab has is told from the other tabs by the line with the count, and from its themes.
row() { says title:ThemeSpace | grep -qE "$1"; }
no_row() { ! row "$1"; }
tab() { key tab; until_so "not in the next tab" row "$1"; }
asked() { cat "$site/asked" 2>/dev/null || true; }
# A picture of the list in kitty itself, if LOOK says where to.
look() { [ -z "${LOOK:-}" ] || { sleep 0.3; import -window root "$LOOK/kitty-$1.png"; }; }
find_theme() { type_in "$1"; until_so "not found: $1" shows "$2"; until_so "it doesn't find" shows "› $1"; }

if [ "${PART:-alone}" = alone ]; then
step "nothing changes until a pick"
start; until_so "theirs isn't on" back "#123456"
menu
row "  Mine  installed" || fail "one that was installed isn't there"
hides "My own settings" || fail "there's nothing to go back from"
for name in All Favorites Mine Official Community Collections; do shows " $name " || fail "no tab $name"; done
row "662 themes" || fail "it doesn't say how many there are"
key escape; until_so "still open" closed
[ "$(ls "$config" | wc -l)" = 3 ] || fail "listing changed something"

step "a pick puts it on"
menu; find_theme dracula Dracula; key enter
until_so "not put on" back "#282a36"

step "it stays when kitty starts again"
start; until_so "not kept" back "#282a36"

step "one for light mode leaves the dark one"
menu; shows "● Dracula" || fail "it isn't marked"
look all; key shift+tab; until_so "no collections" shows "30 collections"; look collections
key tab; until_so "not in the first tab again" shows "● Dracula"
key ctrl+l; until_so "no mode" hides "light and dark"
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

step "each tab"
menu; find_theme "drac" "1 of 662"
# A search stays in the next tab.
tab "› drac.* 0 of 0|No theme by that name"; key escape; until_so "the search is still there" shows "Press Ctrl+F on a theme"
tab "1 theme$"; row "  Mine  installed" || fail "one that was installed isn't in Mine"
tab "661 themes$"
[ -z "$(asked)" ] || fail "it asked ThemeSpace before someone opened Community"
tab "2 themes$|Looking on ThemeSpace"; until_so "nothing from online" row "2 themes$"
tab "30 collections$"
type_in everforest; until_so "no collection" row "Everforest  [0-9]+ themes"
key enter; until_so "it isn't open" shows "ThemeSpace › Everforest"
row "Everforest Dark|Everforest" && row " [0-9]+ themes$" || fail "nothing in the collection"
key escape; until_so "no way back" shows "30 collections"
key shift+tab; until_so "no way back to the tab before" row "2 themes$"
key escape; until_so "still open" closed

step "a favorite, also after a restart"
menu; find_theme gruvbox Gruvbox; key ctrl+f; until_so "no star" shows "★"
key escape; key escape; until_so "still open" closed
start; menu
says title:ThemeSpace | grep -m1 "██" | grep -q "★" || fail "it isn't near the top"
tab "1 theme$"; shows "Gruvbox" || fail "it isn't in Favorites"
key ctrl+f; until_so "it's still a favorite" shows "Press Ctrl+F on a theme"
key escape; until_so "still open" closed

step "one that kitty had can't be a favorite"
menu; find_theme mine "1 of"; key ctrl+f; until_so "it says nothing" shows "Only ThemeSpace's themes"
key escape; key escape; until_so "still open" closed

step "an import, by link, by code and by neither"
menu; key ctrl+o; until_so "nothing to type in" shows "Import ›"
type_in "https://themespace.app/themes/kqmx-htzr?x=1"; key enter
until_so "not imported" row "Fern"; row "2 themes$" || fail "it isn't in Mine"
key ctrl+o; type_in "K7M2-QX9A, nord!"; key enter; until_so "it says nothing" shows "That isn't a theme's code or link."
key escape; key ctrl+o; type_in "ZZZZZ"; key enter; until_so "it says nothing" shows "No theme you can open has the code ZZZZZ."
key escape; key ctrl+o; type_in "K7M2-QX9A"; key enter; until_so "not imported" row "Moss"; row "3 themes$" || fail "it isn't in Mine"
key ctrl+x; until_so "it's still there" no_row "Moss"
key escape; until_so "still open" closed

step "what people publish, with what tries to get out"
menu; key shift+tab; key shift+tab; until_so "nothing from online" row "2 themes$"; look community
row "Sly\"'\\$\(touch" || fail "one with a strange name isn't as it's written"
for bad in "A path" "A command" "Two words" "No hex" "Short" "Nothing in it"; do hides "$bad" || fail "it took $bad"; done
find_theme "moss & co" "1 theme"; row Moss || fail "no theme by that name"
asked | grep -qxF "/api/plugins/kitty/themes?q=moss+%26+co" || fail "it didn't ask for the words"
! asked | grep -q "q=mos$" || fail "it asks for each letter"
key ctrl+f; until_so "no star" shows "★"
key escape; until_so "the newest aren't back" row "2 themes$"
key down; key enter; until_so "not put on" back "#101112"
[ ! -e "$site/broken-out" ] || fail "a name was run"

step "without internet, and after a restart"
export THEMESPACE_SERVER=http://127.0.0.1:1
start; until_so "not kept" back "#101112"
menu; row "● Sly" || fail "the one that's worn isn't there"
tab "1 theme$"; row "Moss  ★" || fail "the favorite is gone"
key tab; until_so "the import is gone" row Fern
key tab; key tab; until_so "it says nothing" shows "Couldn't reach ThemeSpace. Press Enter to try again."
key enter; until_so "it doesn't try again" shows "Couldn't reach ThemeSpace."
key shift+tab; key shift+tab; key shift+tab; until_so "no favorite" row "Moss  ★"
key enter; until_so "not put on" back "#0b1a12"
# The dark one is from online, and stays when the light one changes.
menu; find_theme catppuccin Catppuccin; key ctrl+l; until_so "no mode" hides "light and dark"; key enter; until_so "still open" closed
until_so "the light one isn't there" grep -q "themespace: catppuccin" "$config/light-theme.auto.conf"
grep -q "themespace: k7m2qx9a" "$config/dark-theme.auto.conf" && grep -q "#0b1a12" "$config/dark-theme.auto.conf" || fail "the dark one is gone"
menu; key ctrl+o; type_in kqmxhtzr; key enter; until_so "it says nothing" shows "Couldn't reach ThemeSpace."
key escape; key escape; until_so "still open" closed
export THEMESPACE_SERVER="$server"
fi

if [ "${PART:-hub}" = hub ]; then
start
step "with an older hub, it's the hub's"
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
hides Community && hides Favorites && hides Collections && hides Official || fail "there are tabs this hub doesn't have"
find_theme "from the" "From the hub"; key enter
until_so "not asked" grep -qx "background #010203" "$config/dark-theme.auto.conf"
until_so "the old files are kept" [ ! -e "$XDG_STATE_HOME/themespace/kitty" ]

step "with a hub that has the tabs"
cat >"$hub" <<'END'
#!/bin/sh
shift 3; echo "$*" >>"$HOME/told"
colors='{"background":"#010203","foreground":"#ffffff","surface":"#111111","hover":"#222222","muted":"#888888","accent":"#ff00ff","syntaxString":"#00ff00","syntaxKeyword":"#0000ff","syntaxNumber":"#ff0000"}'
fern='{"id":"kqmxhtzr","name":"Fern","official":false,"mine":true,"light":null,"dark":'$colors'}'
case "$1 $2" in
  "--json ") echo '{"others":["Zed"],"light":"x","dark":"x","favorites":["y"],"collections":[{"name":"Ours","themes":["y"]}],"themes":[{"id":"x","name":"From the hub","official":true,"mine":false,"light":null,"dark":'$colors'},{"id":"y","name":"Starred there","official":true,"mine":false,"light":null,"dark":'$colors'},{"id":"z","name":"Theirs","official":false,"mine":true,"light":null,"dark":'$colors'}]}' ;;
  "--online --json") echo '{"themes":[{"id":"k7m2qx9a","name":"Moss \u001b[2J","official":false,"mine":false,"light":null,"dark":'$colors'},{"id":"../x","name":"A path","light":null,"dark":'$colors'},{"id":"bad","name":"No hex","light":null,"dark":{"background":"red"}}]}' ;;
  "--import --json") echo '{"themes":['$fern']}' ;;
esac
END
menu; row "● From the hub" || fail "what's worn isn't first"
find_theme theirs Theirs; key ctrl+f; until_so "no star" shows "★"; key escape
grep -qx -- "--star -- z" "$home/told" || fail "the hub isn't told of a star"
until_so "the search is still there" row "4 themes$"
tab "2 themes$"; shows "Starred there" || fail "the hub's favorite isn't there"
tab "2 themes$"; row "Theirs  ★" && row "  Mine  installed" || fail "their own aren't there"
tab "2 themes$"; shows "From the hub" || fail "the official ones aren't there"
! grep -q -- --online "$home/told" || fail "it asked before someone opened Community"
tab "1 theme$|Looking"; until_so "nothing from online" row "1 theme$"; row "Moss" || fail "no theme from online"
find_theme "--star" "1 theme"; until_so "it isn't asked as words" grep -qx -- "--online --json -- --star" "$home/told"
key escape; tab "1 collection$"; key enter; until_so "it isn't open" shows "Starred there"
key ctrl+o; type_in "KQMX-HTZR"; key enter; until_so "not imported" row Fern
grep -qx -- "--import --json -- KQMX-HTZR" "$home/told" || fail "the hub isn't told of an import"
hides "Ctrl+X" || fail "the hub can't take one out of Mine"
key enter; until_so "not put on" grep -qx "kqmxhtzr --mode both" "$home/told"
until_so "still open" closed

step "the part the hub installs, without the rest"
mkdir "$config/alone-not"; cp "$here/themespace.py" "$config/alone-not/"
at action kitten alone-not/themespace.py; until_so "no list" shows "Enter puts on"
row "3 themes$" && hides installed || fail "it isn't only the hub's"
key escape; until_so "still open" closed

step "a hub without kitty, none, and one that fails"
printf '#!/bin/sh\nexit 3\n' >"$hub"; menu; key escape; until_so "still open" closed
rm "$hub"; menu; key escape; until_so "still open" closed
printf '#!/bin/sh\necho "It broke." >&2; exit 1\n' >"$hub"; chmod +x "$hub"
at action kitten kitty-themespace/themespace.py; until_so "it says nothing" sh -c "'$app' @ --to 'unix:$home/socket' get-text --match recent:0 | grep -q 'It broke.'"
fi
[ ! -e "$site/broken-out" ] || fail "something from online was run"
echo "All passed, in $("$app" --version)."
