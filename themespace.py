"""ThemeSpace in kitty. Its key lists the themes. If the ThemeSpace hub has kitty, a pick is
for every app in its group. If not, it's for kitty, and nothing else is needed. The hub
installs this file alone. `alone.py` is what works without it."""
import importlib.util
import json
import os
import subprocess

from kittens.tui.handler import Handler, result_handler
from kittens.tui.loop import Loop
from kittens.tui.operations import styled
from kitty.constants import version

MODES = ("both", "light", "dark")
SWATCHES = ("background", "surface", "muted", "accent", "syntaxString", "syntaxKeyword", "syntaxNumber")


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


def paint(color, back=False):
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"\x1b[{48 if back else 38};2;{r};{g};{b}m"


class ThemeSpace(Handler):
    def __init__(self, every):
        self.every, self.mode, self.find, self.at, self.picked = every, 0, "", 0, None
        self.looks = self.half(every["themes"][0])

    def half(self, theme):
        mode = MODES[self.mode]
        # One that kitty had isn't for a mode.
        if theme.get("own") and mode != "both":
            return None
        return theme[mode] if mode != "both" else theme["dark"] or theme["light"]

    def initialize(self):
        self.cmd.set_cursor_visible(False)
        self.cmd.set_window_title("ThemeSpace")
        self.draw_screen()

    def finalize(self):
        self.cmd.set_cursor_visible(True)

    @Handler.atomic_update
    def draw_screen(self):
        every = self.every
        self.shown = [t for t in every["themes"] if (self.half(t) or t.get("forget")) and self.find.lower() in t["name"].lower()]
        self.at = max(0, min(self.at, len(self.shown) - 1))
        self.looks = c = (self.half(self.shown[self.at]) if self.shown else None) or self.looks
        base = paint(c["background"], True) + paint(c["foreground"])
        quiet, accent = paint(c["muted"]), paint(c["accent"])
        rows, cols = self.screen_size.rows, self.screen_size.cols
        lines = ["", f"  {accent}\x1b[1mThemeSpace\x1b[22m", f"  {accent}› {paint(c['foreground'])}{self.find}{accent}▏", ""]
        room = max(1, rows - 8)
        first = max(0, min(self.at - room // 2, len(self.shown) - room))
        for i, theme in enumerate(self.shown[first : first + room], first):
            on = theme["id"] in (every["light"], every["dark"])
            back = paint(c["hover"], True) if i == self.at else ""
            half = self.half(theme)
            swatches = "".join(paint(half[name]) + "██" for name in SWATCHES) if half else "  " * len(SWATCHES)
            note = f"  {quiet}installed" if theme.get("own") else ""
            lines.append(f"{back}  {swatches}  {accent}{'●' if on else ' '} {paint(c['foreground'])}{theme['name'][: max(0, cols - 33)]}{note}\x1b[K")
        if not self.shown:
            lines.append("  No theme by that name")
        lines += [""] * (rows - 3 - len(lines))
        others = ", ".join(every["others"])
        lines.append(f"  {quiet}Also changes {others}" if others else "")
        mode = MODES[self.mode]
        lines.append(f"  {quiet}Enter puts on · Tab: for {'light and dark' if mode == 'both' else mode} · Esc closes")
        self.write("\x1b[H")
        self.write("\r\n".join(f"{base}{line}{'' if line.endswith(chr(27) + '[K') else chr(27) + '[K'}" for line in lines) + base + "\x1b[J\x1b[0m")

    def on_text(self, text, in_bracketed_paste=False):
        self.find, self.at = self.find + text, 0
        self.draw_screen()

    def on_key(self, event):
        moves = {"UP": -1, "DOWN": 1, "PAGE_UP": -10, "PAGE_DOWN": 10}
        if event.matches("esc"):
            self.quit_loop(0)
        elif event.matches("enter") or event.matches("kp_enter"):
            self.picked = self.shown[self.at] if self.shown else None
            self.quit_loop(0)
        elif event.matches("tab"):
            self.mode = (self.mode + 1) % 3
            self.draw_screen()
        elif event.matches("backspace"):
            self.find, self.at = self.find[:-1], 0
            self.draw_screen()
        else:
            for key, by in moves.items():
                if event.matches(key.lower()):
                    self.at += by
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
        said = "kitty isn't in the hub any more."
    elif said is None and version < (0, 38):
        said = "It needs kitty 0.38 or newer."
    if worked or said is None:
        every = json.loads(said) if worked else alone.every()
        pick = alone.kept() if alone else {}
        if alone:
            # The hub doesn't know those someone installed.
            every["themes"] = alone.installed() + every["themes"]
            if (pick.get("dark") or "").startswith("own:"):
                every["light"], every["dark"] = pick["light"], pick["dark"]
        worn = (every["light"], every["dark"])
        every["themes"].sort(key=lambda theme: theme["id"] not in worn)
        if pick:
            every["themes"].append({"id": "own", "name": "My own settings", "forget": True, "light": None, "dark": None})
        handler = ThemeSpace(every)
        Loop().loop(handler)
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
            alone.wear(theme, mode)
            return True
        if worked:
            return True
    if not worked:
        print(styled("ThemeSpace: ", bold=True) + (said or "kitty isn't in the hub any more."))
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
