"""What the plugin does without the ThemeSpace hub: the themes it carries, those people publish
online, and one or two of them in the files kitty wears for light and dark mode."""
import json
import os
import re
import shutil
import threading
import unicodedata
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from kitty.constants import config_dir

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "themespace")
# Files of that kind someone had before.
THEIRS = os.path.join(STATE, "kitty")
# Their favorites, what they imported, and the colors of those that aren't in `themes.tsv`.
LIBRARY = os.path.join(STATE, "kitty-library.json")
MARK = "# themespace: "
FILES = {"light": "light-theme.auto.conf", "dark": "dark-theme.auto.conf", "none": "no-preference-theme.auto.conf"}


def read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except OSError:
        return ""


def write(path, text):
    """All of it or nothing, as kitty may be reading it."""
    with open(path + ".new", "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(path + ".new", path)


def plain(name):
    """A name that's safe to show: nothing in it moves the cursor or turns the text around."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") else c for c in name)[:60]


def table(text):
    """The colors' names, the collections, and each theme in text like `themes.tsv`. Anyone can
    publish one, so only what's plainly a theme is taken."""
    first, *rows = text.split("\n")
    names, _, collections = first.partition("\t")
    names = names.split(" ")
    themes = []
    for row in rows:
        id, name, light, dark, *more = [*row.split("\t"), "", "", ""]
        halves = [half for half in (light, dark) if half]
        is_sound = halves and all(re.fullmatch("[0-9a-fA-F]{%d}" % (6 * len(names)), half) for half in halves)
        if is_sound and re.fullmatch("[A-Za-z0-9][A-Za-z0-9-]{0,63}", id):
            themes.append({"id": id, "name": plain(name), "light": colors(names, light), "dark": colors(names, dark), "in": more[1].split("|") if len(more) > 1 else []})
    return names, collections.split("|"), themes


def colors(names, text):
    return {name: "#" + text[i * 6 : i * 6 + 6] for i, name in enumerate(names)} if text else None


def carried():
    names, collections, themes = table(read(os.path.join(HERE, "themes.tsv")))
    for theme in themes:
        theme.update(official=True, mine=False)
    return names, collections, themes


def library():
    try:
        kept = json.loads(read(LIBRARY))
    except ValueError:
        kept = {}
    return {"favorites": [], "mine": [], "themes": {}, **kept}


def keep(kept_all, *themes):
    """Writes what they keep, with the colors of each that's from online, as long as it's starred,
    imported or worn."""
    for theme in themes:
        if not theme.get("official"):
            kept_all["themes"][theme["id"]] = {key: theme[key] for key in ("name", "light", "dark")}
    needed = {*kept_all["favorites"], *kept_all["mine"], *kept().values()}
    kept_all["themes"] = {id: theme for id, theme in kept_all["themes"].items() if id in needed}
    os.makedirs(STATE, exist_ok=True)
    write(LIBRARY, json.dumps(kept_all))


def kept():
    """What was picked here, for each mode. The hub's files don't say so, nor do someone's own."""
    found = {}
    for mode, name in FILES.items():
        first = read(os.path.join(config_dir, name)).split("\n", 1)[0]
        if first.startswith(MARK):
            found[mode] = first[len(MARK) :]
    return found


def every():
    """Every theme that's here, as the hub would say it."""
    _, collections, ours = carried()
    pick, own = kept(), library()
    online = [{"id": id, **theme, "official": False, "mine": id in own["mine"]} for id, theme in own["themes"].items()]
    return {
        "others": [],
        "light": pick.get("light"),
        "dark": pick.get("dark"),
        "favorites": own["favorites"],
        "collections": [{"name": name, "themes": [theme["id"] for theme in ours if name in theme["in"]]} for name in collections],
        "themes": online + ours,
    }


def star(theme):
    """Makes it a favorite, or not one any more."""
    own = library()
    if theme["id"] in own["favorites"]:
        own["favorites"].remove(theme["id"])
    else:
        own["favorites"].insert(0, theme["id"])
    keep(own, theme)
    return None, None


def remove(theme):
    """Takes it out of Mine."""
    own = library()
    own["mine"].remove(theme["id"])
    keep(own)
    return None, None


def search(words):
    """What people published with these words, or the newest, and what went wrong. It sends only
    the words."""
    server = os.environ.get("THEMESPACE_SERVER") or "https://themespace.app"
    asked = Request(f"{server}/api/plugins/kitty/themes?{urlencode({'q': words})}", headers={"User-Agent": "ThemeSpace"})
    said = []

    def ask():
        try:
            with urlopen(asked, timeout=15) as answer:
                said.append(answer.read(4_000_001))
        except (OSError, ValueError, HTTPException):
            pass

    # Its own time limit is for each part of the answer, not for all of it.
    asking = threading.Thread(target=ask, daemon=True)
    asking.start()
    asking.join(15)
    needed, _, ours = carried()
    names, _, themes = table(said[0].decode("utf-8", "replace")) if said and len(said[0]) <= 4_000_000 else ([], [], [])
    if not set(needed) <= set(names):
        return None, "Couldn't reach ThemeSpace."
    ours = {theme["id"]: theme for theme in ours}
    # One the plugin carries is that one, and other IDs are codes, which read the same either way.
    return [ours.get(theme["id"]) or {**theme, "id": theme["id"].lower(), "official": False, "mine": False} for theme in themes], None


def codes(text):
    """The codes in what someone pasted: codes, or links that end in one. Nothing if there's
    something else in it."""
    found = []
    for word in re.split(r"[\s,]+", text.strip(" \t\n,")):
        code = re.split("[?#]", word)[0].rstrip("/").split("/")[-1].replace("-", "").upper()
        if not re.fullmatch("[A-Z0-9]{5,8}", code):
            return None
        found.append(code)
    return found


def bring(text):
    """Puts the themes that codes or links name in Mine, and gives them, or what went wrong."""
    found = []
    for code in codes(text) or []:
        themes, why = search(code)
        if why:
            return None, why
        if not themes or not (themes[0]["official"] or themes[0]["id"].replace("-", "").upper() == code):
            return None, f"No theme you can open has the code {code}."
        found.append(themes[0])
    if not found:
        return None, "That isn't a theme's code or link."
    own = library()
    for theme in found:
        if not theme["official"] and theme["id"] not in own["mine"]:
            own["mine"].insert(0, theme["id"])
    keep(own, *found)
    return found, None


def installed():
    """Themes someone put in kitty's own folder for them."""
    folder = os.path.join(config_dir, "themes")
    found = []
    for file in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not file.endswith(".conf"):
            continue
        said = dict(re.findall(r"^(\w+)\s+(#[0-9a-fA-F]{6})\s*$", read(os.path.join(folder, file)), re.M))
        name = re.search(r"^## name:\s*(.+)$", read(os.path.join(folder, file)), re.M)
        back, front = said.get("background", "#000000"), said.get("foreground", "#dddddd")
        looks = {
            "background": back, "foreground": front, "surface": said.get("color0", back), "hover": said.get("selection_background", back),
            "muted": said.get("color8", front), "accent": said.get("color4", front), "syntaxString": said.get("color2", front),
            "syntaxKeyword": said.get("color5", front), "syntaxNumber": said.get("color3", front),
        }
        found.append({"id": "own:" + file[:-5], "name": plain(name.group(1).strip() if name else file[:-5]), "own": True, "light": looks, "dark": looks})
    return found


def forget():
    """Back to what someone had."""
    for name in FILES.values():
        path, theirs = os.path.join(config_dir, name), os.path.join(THEIRS, name)
        if os.path.exists(theirs):
            shutil.move(theirs, path)
        elif read(path).startswith(MARK):
            os.remove(path)


def leave():
    """The hub's is on now, and stays."""
    shutil.rmtree(THEIRS, ignore_errors=True)


def wear(theme, mode):
    """`mode` is `both`, or the one it's for. A theme with one half is only for that."""
    old = kept()
    if theme["id"].startswith("own:"):
        text = read(os.path.join(config_dir, "themes", theme["id"][4:] + ".conf"))
        made = dict.fromkeys(FILES, (theme["id"], text))
    else:
        by_id = {one["id"]: one for one in every()["themes"]}
        # The hub, if it was there a moment ago, doesn't say every color.
        theme = by_id.setdefault(theme["id"], theme)
        if mode == "both":
            mode = "dark" if not theme["light"] else "light" if not theme["dark"] else mode
        made = {}
        for half in ("light", "dark"):
            id = theme["id"] if mode in ("both", half) or old.get(half) not in by_id else old[half]
            one = by_id[id]
            is_light = bool(one["light"]) and (half == "light" or not one["dark"])
            places = one["light" if is_light else "dark"]
            made[half] = (id, re.sub(r"#\{\{(\w+)\}\}", lambda place: places[place[1]], read(os.path.join(HERE, "theme.conf"))))
        made["none"] = made["dark"]
    for half, (id, text) in made.items():
        path = os.path.join(config_dir, FILES[half])
        if os.path.exists(path) and half not in old:
            os.makedirs(THEIRS, exist_ok=True)
            shutil.copy(path, THEIRS)
        write(path, f"{MARK}{id}\n{text}")
    if not theme.get("own"):
        keep(library(), theme)
