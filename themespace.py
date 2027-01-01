"""ThemeSpace in kitty. Its key lists the themes. If the ThemeSpace hub has kitty, a pick is
for every app in its group. If not, it's for kitty, and nothing else is needed. The hub
installs this file alone. `alone.py` is what works without it."""
import importlib.util
import json
import os
import re
import subprocess
import threading
import unicodedata

from kittens.tui.handler import Handler, result_handler
from kittens.tui.loop import Loop
from kittens.tui.operations import styled
from kitty.constants import version
from kitty.fast_data_types import truncate_point_for_length, wcswidth

MODES = ("both", "light", "dark")
SWATCHES = ("background", "surface", "muted", "accent", "syntaxString", "syntaxKeyword", "syntaxNumber")
COMMUNITY, COLLECTIONS = "Community", "Collections"
GONE = "kitty isn't in the hub any more."
EMPTY = {
    "Favorites": "Press Ctrl+F on a theme, and it's here next time.",
    "Mine": "Themes you import or install are here. Press Ctrl+O to import one.",
    COMMUNITY: "Nobody has shared one yet.",
}


def beside():
    """`alone.py`, if it's here. kitty runs this file without saying where it is."""
    path = os.path.join(os.path.dirname(beside.__code__.co_filename), "alone.py")
    if not os.path.exists(path):
        return None
    spec = importlib.util.spec_from_file_location("themespace_alone", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(*args):
    """What the hub says, and whether it worked. Nothing if there's none, or it doesn't have kitty."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    try:
        with open(os.path.join(data, "themespace", "program"), encoding="utf-8") as file:
            program = file.read().strip()
        out = subprocess.run([program, "pick", "--app", "kitty", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except OSError:
        return None, False
    if out.returncode == 3:
        return None, False
    return (out.stdout, True) if out.returncode == 0 else (out.stderr.strip(), False)


def plain(text):
    """Text that's safe to show: nothing in it moves the cursor or turns the text around."""
    return "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") else c for c in str(text))


def sound(every):
    """What the hub said, without anything that isn't plainly a theme, as anyone can publish one."""
    themes = []
    for theme in every["themes"]:
        halves = [theme[mode] for mode in ("light", "dark") if theme.get(mode)]
        is_sound = halves and all(re.fullmatch("#[0-9a-fA-F]{6}", str(half.get(name))) for half in halves for name in (*SWATCHES, "foreground", "hover"))
        if is_sound and re.fullmatch("[A-Za-z0-9][A-Za-z0-9-]{0,63}", str(theme["id"])):
            themes.append({**theme, "name": plain(theme["name"])[:60], "light": theme.get("light"), "dark": theme.get("dark")})
    return {**every, "themes": themes}


class Hub:
    """What the hub does for the list. `alone.py` has the same, for without it. Each gives an
    answer, and what went wrong."""

    @staticmethod
    def ask(*args):
        said, worked = run(*args)
        if not worked:
            return None, said or GONE
        try:
            return sound(json.loads(said))["themes"], None
        except ValueError:
            return None, "The ThemeSpace hub is too old for this."

    # Words someone typed come after `--`, so none of them is read as an option.
    def search(self, words):
        return self.ask("--online", "--json", "--", words)

    def bring(self, text):
        return self.ask("--import", "--json", "--", text)

    def star(self, theme):
        said, worked = run("--star", "--", theme["id"])
        return None, None if worked else said or GONE


def paint(color, back=False):
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"\x1b[{48 if back else 38};2;{r};{g};{b}m"


def cut(text, cells):
    return text[: truncate_point_for_length(text, max(0, cells))]


class ThemeSpace(Handler):
    def __init__(self, every, act):
        self.every, self.act = every, act
        self.mode, self.find, self.at, self.picked = 0, "", 0, None
        # The codes being typed for an import, what to say until the next key, and what's being done.
        self.typed, self.note, self.doing, self.saving = None, "", None, None
        # The collection that's open, and what people published by what was searched for.
        self.inside, self.online, self.asked, self.soon = None, {}, set(), None
        themes = every["themes"]
        self.by_id = {theme["id"]: theme for theme in themes}
        self.starred = set(every.get("favorites", ()))
        # A hub from before these has no such tabs.
        has = {
            "All": True,
            "Favorites": "favorites" in every,
            "Mine": any("mine" in theme or theme.get("own") for theme in themes),
            "Official": any("official" in theme for theme in themes),
            COMMUNITY: "favorites" in every,
            COLLECTIONS: bool(every.get("collections")),
        }
        self.tabs = [name for name, is_there in has.items() if is_there]
        self.tab = "All"
        self.arrange()
        self.looks = next(filter(None, map(self.half, themes)), None)

    def half(self, theme):
        mode = MODES[self.mode]
        # One that kitty had isn't for a mode.
        if theme.get("own") and mode != "both" or "inside" in theme:
            return None
        return theme[mode] if mode != "both" else theme["dark"] or theme["light"]

    def is_mine(self, theme):
        return bool(theme.get("mine") or theme.get("own"))

    def arrange(self):
        """What's worn is first, then favorites, and then their own. Only when a tab opens, so
        themes stay put while someone stars a few."""
        worn = (self.every["light"], self.every["dark"])
        self.every["themes"].sort(key=lambda theme: 4 if theme.get("forget") else 0 if theme["id"] in worn else 1 if theme["id"] in self.starred else 2 if self.is_mine(theme) else 3)

    def initialize(self):
        self.cmd.set_cursor_visible(False)
        self.cmd.set_window_title("ThemeSpace")
        self.draw_screen()

    def finalize(self):
        self.cmd.set_cursor_visible(True)

    def words(self):
        return self.find.strip()

    def here(self):
        """Everything the open tab has."""
        if self.inside:
            return [self.by_id[id] for id in self.inside["themes"] if id in self.by_id]
        if self.tab == COLLECTIONS:
            return [{"id": one["name"], "name": plain(one["name"]), "inside": one} for one in self.every["collections"]]
        if self.tab == COMMUNITY:
            return self.online.get(self.words(), {}).get("themes") or []
        fits = {
            "All": lambda theme: True,
            "Favorites": lambda theme: theme["id"] in self.starred,
            "Mine": self.is_mine,
            "Official": lambda theme: theme.get("official"),
        }
        return list(filter(fits[self.tab], self.every["themes"]))

    def nothing(self, here):
        """What to say when there's nothing to show."""
        if self.tab == COMMUNITY and self.words() not in self.online:
            return "Looking on ThemeSpace…"
        why = self.tab == COMMUNITY and self.online[self.words()]["why"]
        if why:
            return f"{why} Press Enter to try again."
        if here and not self.words() or here and self.tab == COMMUNITY:
            return f"None here are for {MODES[self.mode]} mode."
        if self.words():
            return "No theme by that name" if self.tab != COLLECTIONS or self.inside else "No collection by that name"
        return EMPTY.get(self.tab, "")

    def keys(self):
        """The keys that work here."""
        if self.typed is not None:
            return ["Enter imports", "Esc goes back"]
        mode = MODES[self.mode]
        is_list = self.tab == COLLECTIONS and not self.inside
        keys = ["Enter opens" if is_list else "Enter puts on"]
        if len(self.tabs) > 1:
            keys.append("Tab: next tab")
        if "favorites" in self.every:
            keys += ([] if is_list else ["Ctrl+F: favorite"]) + ["Ctrl+O: import"]
        if self.tab == "Mine" and hasattr(self.act, "remove"):
            keys.append("Ctrl+X: remove")
        if not is_list:
            keys.append(f"Ctrl+L: for {'light and dark' if mode == 'both' else mode}")
        return [*keys, "Esc clears" if self.find else "Esc goes back" if self.inside else "Esc closes"]

    def bar(self, cols):
        """The tabs, the open one filled. In a narrow window those before it make room."""
        c = self.looks
        tabs = self.tabs[:]
        while sum(len(tab) + 2 for tab in tabs[: tabs.index(self.tab) + 1]) > cols - 2 and tabs[0] != self.tab:
            tabs.pop(0)
        text, left = "  ", cols - 2
        for tab in tabs:
            left -= len(tab) + 2
            if left >= 0:
                is_open = tab == self.tab
                text += f"{paint(c['accent'], True)}{paint(c['background'])}\x1b[1m {tab} \x1b[22m{paint(c['background'], True)}" if is_open else f"{paint(c['muted'])} {tab} "
        return text if len(self.tabs) > 1 else ""

    @Handler.atomic_update
    def draw_screen(self):
        every = self.every
        here = self.here()
        words = "" if self.tab == COMMUNITY else self.words().lower()
        self.shown = [t for t in here if (self.half(t) or t.get("forget") or "inside" in t) and words in t["name"].lower()]
        self.at = max(0, min(self.at, len(self.shown) - 1))
        self.looks = c = (self.half(self.shown[self.at]) if self.shown else None) or self.looks
        base = paint(c["background"], True) + paint(c["foreground"])
        quiet, accent = paint(c["muted"]), paint(c["accent"])
        rows, cols = self.screen_size.rows, self.screen_size.cols
        foot = [""]
        for key in self.keys():
            line = f"{foot[-1]} · {key}" if foot[-1] else key
            foot = [*foot[:-1], line] if len(line) <= cols - 4 or not foot[-1] else [*foot, key]
        is_asking = self.typed is not None
        count, total = (len([t for t in themes if not t.get("forget")]) for themes in (self.shown, here))
        kind = "collection" if self.tab == COLLECTIONS and not self.inside else "theme"
        count = f"{count} of {total}" if count != total else f"{total} {kind}{'' if total == 1 else 's'}" if total else ""
        label, typed = ("Import › ", self.typed) if is_asking else ("› ", self.find)
        # Its end stays in sight while someone types.
        while wcswidth(typed) > max(8, cols - len(label) - len(count) - 7):
            typed = typed[1:]
        gap = " " * (cols - 5 - len(label) - wcswidth(typed) - len(count))
        where = f" › {plain(self.inside['name'])}" if self.inside else ""
        lines = [
            "",
            f"  {accent}\x1b[1m{cut('ThemeSpace' + where, cols - 4)}\x1b[22m",
            self.bar(cols),
            f"  {accent}{label}{paint(c['foreground'])}{typed}{accent}▏{gap}{quiet}{count}",
            "",
        ]
        room = max(1, rows - 8 - len(foot))
        first = max(0, min(self.at - room // 2, len(self.shown) - room))
        for i, theme in enumerate(self.shown[first : first + room], first):
            on = theme["id"] in (every["light"], every["dark"])
            back = paint(c["hover"], True) if i == self.at else ""
            half = self.half(theme)
            swatches = "".join(paint(half[name]) + "██" for name in SWATCHES) if half else "  " * len(SWATCHES)
            note = f"  {accent}★" if theme["id"] in self.starred else f"  {quiet}installed" if theme.get("own") else ""
            if "inside" in theme:
                swatches, size = "", len(theme["inside"]["themes"])
                note = f"  {quiet}{size} theme{'' if size == 1 else 's'}"
            lines.append(f"{back}  {swatches}  {accent}{'●' if on else ' '} {paint(c['foreground'])}{cut(theme['name'], cols - 33)}{note}\x1b[K")
        if not self.shown:
            lines.append(f"  {cut(plain(self.nothing(here)), cols - 4)}")
        lines += [""] * (rows - 2 - len(foot) - len(lines))
        others = ", ".join(every["others"])
        note = self.note or ("A theme's code or link, or several" if is_asking else f"Also changes {others}" if others else "")
        lines += [f"  {quiet}{cut(plain(line), cols - 4)}" for line in (note, *foot)]
        self.write("\x1b[H")
        self.write("\r\n".join(f"{base}{line}{'' if line.endswith(chr(27) + '[K') else chr(27) + '[K'}" for line in lines[:rows]) + base + "\x1b[J\x1b[0m")

    def later(self, work, given, then):
        """Does it off to the side, as it can take a while, and `then` gets what came of it."""

        def go():
            try:
                answer = work(given)
            except OSError as wrong:
                answer = None, str(wrong)
            self.asyncio_loop.call_soon_threadsafe(then, *answer)

        doing = threading.Thread(target=go, daemon=True)
        doing.start()
        return doing

    def look(self):
        """Asks what people publish, once for the same words."""
        words = self.words()
        if self.soon:
            self.soon.cancel()
        if self.tab != COMMUNITY or words in self.online or words in self.asked:
            return
        self.asked.add(words)

        def found(themes, why):
            # One that's in the list already is that one, and Official has ThemeSpace's own.
            themes = [self.by_id.setdefault(theme["id"], theme) for theme in themes or []]
            self.asked.remove(words)
            self.online[words] = {"why": why, "themes": [theme for theme in themes if not theme.get("official")]}
            self.draw_screen()

        self.later(self.act.search, words, found)

    def go(self, by):
        self.tab = self.tabs[(self.tabs.index(self.tab) + by) % len(self.tabs)]
        self.inside, self.at = None, 0
        self.arrange()
        self.look()

    def star(self):
        theme = self.shown[self.at] if self.shown else {"inside": None}
        if "inside" in theme or self.doing and self.doing.is_alive():
            return
        if theme.get("own"):
            self.note = "Only ThemeSpace's themes can be favorites"
            return

        def done(_, why):
            self.note = why or ""
            if not why:
                self.starred ^= {theme["id"]}
                self.add(theme)
            self.draw_screen()

        self.doing = self.saving = self.later(self.act.star, theme, done)

    def add(self, theme):
        """Puts one from online in the list, where it wasn't yet."""
        if theme not in self.every["themes"]:
            self.every["themes"].insert(0, theme)

    def bring(self):
        text = self.typed.strip()
        if not text or self.doing and self.doing.is_alive():
            return
        self.note = "Looking on ThemeSpace…"

        def done(themes, why):
            self.note = why or ""
            if themes:
                for theme in themes:
                    theme = self.by_id.setdefault(theme["id"], theme)
                    theme["mine"] = not theme.get("official")
                    self.add(theme)
                self.typed, self.find, self.inside, self.mode = None, "", None, 0
                # What comes with ThemeSpace isn't in Mine.
                self.tab = "Official" if theme.get("official") else "Mine"
                self.arrange()
                self.at = self.here().index(theme)
            self.draw_screen()

        self.doing = self.later(self.act.bring, text, done)

    def remove(self):
        theme = self.shown[self.at] if self.shown else None
        if not theme or self.tab != "Mine" or not hasattr(self.act, "remove"):
            return
        if theme.get("own"):
            self.note = "Only what you imported can be removed"
            return

        def done(_, why):
            self.note = why or ""
            if not why:
                theme["mine"] = False
                if theme["id"] not in (*self.starred, self.every["light"], self.every["dark"]):
                    self.every["themes"].remove(theme)
            self.draw_screen()

        self.doing = self.later(self.act.remove, theme, done)

    def on_text(self, text, in_bracketed_paste=False):
        text, self.note = plain(text), ""
        if self.typed is not None:
            self.typed += text
        else:
            self.find, self.at = self.find + text, 0
            self.look_soon()
        self.draw_screen()

    def look_soon(self):
        """Once someone stops typing, so it doesn't ask for each letter."""
        if self.soon:
            self.soon.cancel()
        self.soon = self.asyncio_loop.call_later(0.3, self.look)

    def back(self):
        """A step back: the import, the search, the collection, and then the list."""
        if self.typed is not None:
            self.typed = None
        elif self.find:
            self.find, self.at = "", 0
            self.look()
        elif self.inside:
            was, self.inside = self.inside, None
            self.at = self.every["collections"].index(was)
        else:
            self.quit_loop(0)

    def enter(self):
        theme = self.shown[self.at] if self.shown else None
        if self.typed is not None:
            self.bring()
        elif theme and "inside" in theme:
            self.inside, self.find, self.at = theme["inside"], "", 0
        elif theme:
            self.picked = theme
            self.quit_loop(0)
        elif self.tab != COMMUNITY:
            self.quit_loop(0)
        elif self.online.get(self.words(), {}).get("why"):
            del self.online[self.words()]
            self.look()

    def on_key(self, event):
        moves = {"up": -1, "down": 1, "page_up": -10, "page_down": 10}
        if event.type is event.type.RELEASE:
            return
        self.note = ""
        is_asking = self.typed is not None
        if event.matches("esc"):
            self.back()
        elif event.matches("enter") or event.matches("kp_enter"):
            self.enter()
        elif event.matches("backspace"):
            if is_asking:
                self.typed = self.typed[:-1]
            else:
                self.find, self.at = self.find[:-1], 0
                self.look_soon()
        elif is_asking:
            pass
        elif event.matches("tab"):
            self.go(1)
        elif event.matches("shift+tab"):
            self.go(-1)
        elif event.matches("ctrl+l"):
            self.mode = (self.mode + 1) % 3
        elif event.matches("ctrl+f") and "favorites" in self.every:
            self.star()
        elif event.matches("ctrl+o") and "favorites" in self.every:
            self.typed = ""
        elif event.matches("ctrl+x"):
            self.remove()
        else:
            self.at += next((by for key, by in moves.items() if event.matches(key)), 0)
        self.draw_screen()

    def on_resize(self, size):
        super().on_resize(size)
        self.draw_screen()

    def on_interrupt(self):
        self.quit_loop(0)

    on_eot = on_interrupt


def main(args):
    alone = beside()
    said, worked = run("--json")
    if said is None and alone is None:
        said = GONE
    elif said is None and version < (0, 38):
        said = "It needs kitty 0.38 or newer."
    if worked or said is None:
        every = sound(json.loads(said)) if worked else alone.every()
        act = Hub() if worked else alone
        pick = alone.kept() if alone else {}
        if alone:
            # The hub doesn't know those someone installed.
            every["themes"] = alone.installed() + every["themes"]
            if (pick.get("dark") or "").startswith("own:"):
                every["light"], every["dark"] = pick["light"], pick["dark"]
        if pick:
            every["themes"].append({"id": "own", "name": "My own settings", "forget": True, "light": None, "dark": None})
        handler = ThemeSpace(every, act)
        Loop().loop(handler)
        if handler.saving:
            # A star right before it closed is kept too.
            handler.saving.join(20)
        theme, mode = handler.picked, MODES[handler.mode]
        if not theme:
            return
        if theme.get("forget"):
            alone.forget()
            return True
        said, worked = (None, False) if theme.get("own") else run(theme["id"], "--mode", mode)
        if worked and alone:
            alone.leave()
        elif said is None and alone:
            try:
                alone.wear(theme, mode)
                return True
            except KeyError:
                # Only the hub had it, and it's gone.
                said = GONE
        if worked:
            return True
    if not worked:
        print(styled("ThemeSpace: ", bold=True) + (said or GONE))
        input("Press Enter to close.")


@result_handler()
def handle_result(args, answer, target_window_id, boss):
    """In kitty itself, which by itself only looks again at files it had when it started."""
    if not answer:
        return
    from kitty.colors import theme_colors
    from kitty.fast_data_types import glfw_get_system_color_theme

    for mode in ("dark", "light", "no_preference"):
        setattr(theme_colors, mode + "_mtime", -1)
    theme_colors.applied_theme = ""
    boss.load_config_file()
    theme_colors.refresh()
    theme_colors.apply_theme(glfw_get_system_color_theme())
