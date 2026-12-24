# Licenses

- **The source code of xp3-brute** is by [xmoezzz](https://github.com/xmoezzz/xp3-brute) and contributors, who declare it as MIT in `Cargo.toml`. This fork's changes are MIT too.
- **The built `xp3brute.exe`** contains [Unicorn](https://github.com/unicorn-engine/unicorn), which is GPL-2.0, so the exe as a whole is under the GNU General Public License version 2 (`COPYING`). It comes with no warranty.
- Every other component inside the exe is under MIT, BSD, Boost, Zlib, Unlicense or MPL-2.0 terms, or lets you choose one of them. `LICENSES.txt` in the release zip holds the license text of each.

The features `gpu` and `magic-sniff` are off by default because they add components whose licenses do not allow sharing the result together with Unicorn: Apache-2.0-only ones and a GPL-3.0 one. You may turn them on for a build you keep to yourself.

Thanks to [retrowin32](https://github.com/evmar/retrowin32) by Evan Martin and contributors: upstream's emulator took ideas from it. This fork contains none of its code.
