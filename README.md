<a href="https://themespace.app"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/kitty-dark.svg"><img src="docs/readme/kitty-light.svg" width="100%" alt="ThemeSpace for kitty: pick themes inside kitty"></picture></a>

<p>
  <a href="LICENSE"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/license-dark.svg"><img src="docs/readme/license-light.svg" height="22" alt="license: MIT"></picture></a>
  <a href="https://themespace.app/explore"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/readme/themes-dark.svg"><img src="docs/readme/themes-light.svg" height="22" alt="themes: 661"></picture></a>
</p>

Press `Ctrl` `Shift` `P`, then `T`. Type a name or move to a theme, press Enter. It's on at once, in
every kitty window.

- **661 themes come with it**, and the ones in `~/.config/kitty/themes` are in the same list.
- **Tabs** for your favorites, your own, ThemeSpace's, what people share, and collections. Tab and
  `Shift` `Tab` go through them, and `Ctrl` `F` makes a theme a favorite.
- **More online.** Community has what people publish on [themespace.app](https://themespace.app/explore).
  `Ctrl` `O` imports a theme by its code or link, and `Ctrl` `X` takes it out of Mine. What you pick, star or
  import stays, also without internet.
- **The list looks like the theme you're on.** Leaving it changes nothing.
- **Different themes for light and dark**, with `Ctrl` `L`. kitty follows your computer.
- **"My own settings"**, last in All, goes back to what you had. Your `kitty.conf` never changes.

It works offline and needs nothing else installed. Only Community and importing contact ThemeSpace, and
they send what you typed.

## Install it

kitty 0.38 or newer:

```sh
git clone https://github.com/themespace-app/kitty-themespace ~/.config/kitty/kitty-themespace
```

And a key for it, in `~/.config/kitty/kitty.conf`:

```conf
map ctrl+shift+p>t kitten kitty-themespace/themespace.py
```

## With the ThemeSpace hub

If the [hub](https://github.com/themespace-app/hub) has kitty, a theme picked here is for every app
in kitty's group, and the list says which. The hub adds this itself, so you don't need to install it too.

## Working on it

`tests/run.sh` tries it in the real kitty, in a home of its own. The themes are written by
[core](https://github.com/themespace-app/core): `scripts/themes.sh` writes them again, from the
commit in `core.txt`. The hub ships `themespace.py` as it is here.

[MIT](LICENSE)
