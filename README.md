# Deny Everything: The Cat on the Keyboard

[![make.fun bounty](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)
[![rank](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7/iosai2035/cat-on-keyboard-20261217/rank.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)
[![reward](https://make.fun/badge/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7/iosai2035/cat-on-keyboard-20261217/reward.svg)](https://make.fun/bounty/u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7?utm_source=github&utm_medium=readme&utm_campaign=u-jackxyz72-deny-everything-the-cat-on-the-keyboard-ffa826e7)

One picture, drawn by a deterministic Python program (standard library
only, own rasterizer and PNG encoder): an orange tabby caught sitting
on a keyboard, one paw still planted on the keys, the other raised in
denial, huge innocent eyes glancing away from the monitor glowing with
the gibberish it just typed. A keycap has popped off and is still
flying. It was definitely not the cat.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1200x1200) next to the script, and also to
`/output/entry.png` when that directory is writable. The same picture
is produced on every run; there is no randomness and no network use.

## Test

```sh
python3 test_entry.py
```

Runs the program and checks the PNG signature, dimensions, and that
the image carries a rich, non-trivial palette.
