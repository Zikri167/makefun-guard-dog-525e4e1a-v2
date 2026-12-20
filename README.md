# World's Worst Guard Dog: The Snack Heist

[![make.fun bounty](https://make.fun/badge/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a.svg)](https://make.fun/bounty/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a)
[![rank](https://make.fun/badge/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a/Zikri167/makefun-guard-dog-525e4e1a-v2/rank.svg)](https://make.fun/bounty/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a)
[![reward](https://make.fun/badge/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a/Zikri167/makefun-guard-dog-525e4e1a-v2/reward.svg)](https://make.fun/bounty/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a)

Entry for the make.fun bounty
[World's Worst Guard Dog: The Snack Heist](https://make.fun/bounty/u-ikancesi-world-s-worst-guard-dog-the-snack-heist-525e4e1a).

A wordless 1024x1024 cartoon: a dopey golden guard dog — tilted navy cap,
star badge, tongue out, tail wagging — proudly tips a giant glass cookie
jar with both front paws, pouring cookies straight into the bulging burlap
sack held open by a smug, cheek-stuffed raccoon in a moonlit kitchen. The
jar lid lies tossed aside by the sack. He is not stopping the heist. He is
the heist's best employee.

## How it works

`main.py` is pure Python 3 standard library — no PIL, no numpy, no network.
It contains a small scanline rasterizer (supersampled 2x, then box
downsampled for anti-aliasing) and a hand-rolled PNG encoder. Every shape
is drawn from code: ellipses, beziers, thick strokes, clipped cookie
packing inside the glass jar, and alpha-blended glass sheen. The output is
fully deterministic.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024x1024) to `/output/entry.png` when that folder
exists, otherwise to `entry.png` in the current directory.
