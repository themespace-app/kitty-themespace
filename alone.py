"""What the plugin does without the ThemeSpace hub: the themes it carries, and one or two of
them in the files kitty wears for light and dark mode."""
import os
import re
import shutil

from kitty.constants import config_dir

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
# Files of that kind someone had before.
THEIRS = os.path.join(STATE, "themespace", "kitty")
MARK = "# themespace: "
FILES = {"light": "light-theme.auto.conf", "dark": "dark-theme.auto.conf", "none": "no-preference-theme.auto.conf"}


def read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except OSError:
        return ""


def carried():
    names, *themes = read(os.path.join(HERE, "themes.tsv")).splitlines()
    return names.split("\t")[0].split(), [line.split("\t")[:4] for line in themes]


def colors(names, text, most=None):
    return {name: "#" + text[i * 6 : i * 6 + 6] for i, name in enumerate(names[:most])} if text else None


def kept():
    """What was picked here, for each mode. The hub's files don't say so, nor do someone's own."""
    found = {}
    for mode, name in FILES.items():
        first = read(os.path.join(config_dir, name)).split("\n", 1)[0]
        if first.startswith(MARK):
            found[mode] = first[len(MARK) :]
    return found


def every():
    """Every theme. The first nine colors are those the list shows."""
    names, themes = carried()
    pick = kept()
    return {
        "others": [],
        "light": pick.get("light"),
        "dark": pick.get("dark"),
        "themes": [{"id": id, "name": name, "light": colors(names, light, 9), "dark": colors(names, dark, 9)} for id, name, light, dark in themes],
    }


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
        found.append({"id": "own:" + file[:-5], "name": name.group(1).strip() if name else file[:-5], "own": True, "light": looks, "dark": looks})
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
    names, themes = carried()
    by_id = {one[0]: one for one in themes}
    old = kept()
    if theme["id"].startswith("own:"):
        text = read(os.path.join(config_dir, "themes", theme["id"][4:] + ".conf"))
        made = dict.fromkeys(FILES, (theme["id"], text))
    else:
        if mode == "both":
            mode = "dark" if not theme["light"] else "light" if not theme["dark"] else mode
        made = {}
        for half in ("light", "dark"):
            id = theme["id"] if mode in ("both", half) or old.get(half) not in by_id else old[half]
            _, name, light, dark = by_id[id]
            is_light = bool(light) and (half == "light" or not dark)
            places = {key: color[1:] for key, color in colors(names, light if is_light else dark).items()}
            places.update(name=name, mode="light" if is_light else "dark")
            made[half] = (id, re.sub(r"\{\{(\w+)\}\}", lambda place: places[place[1]], read(os.path.join(HERE, "theme.conf"))))
        made["none"] = made["dark"]
    for half, (id, text) in made.items():
        path = os.path.join(config_dir, FILES[half])
        if os.path.exists(path) and half not in old:
            os.makedirs(THEIRS, exist_ok=True)
            shutil.copy(path, THEIRS)
        with open(path + ".new", "w", encoding="utf-8") as file:
            file.write(f"{MARK}{id}\n{text}")
        os.replace(path + ".new", path)
