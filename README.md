# Who, Me? The Mug Fell by Itself

[![make.fun bounty](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)
[![rank](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d/yovmiar19/cat-mug-innocent-entry/rank.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)
[![reward](https://make.fun/badge/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d/yovmiar19/cat-mug-innocent-entry/reward.svg)](https://make.fun/bounty/u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d)

An entry for the make.fun bounty **The Cat Clearly Did Not Knock Over That Mug**.

`main.py` is a pure Python standard-library program — no Pillow, no external
imports. It procedurally renders one square 1024×1024 picture: a wide-eyed
orange tabby sitting primly beside a freshly toppled red coffee mug, coffee
spilled across the table, paw prints in the puddle, one coffee-stained paw
still raised, and a slightly crooked halo. The eyes look anywhere but at the
mug.

The renderer draws on a 2048×2048 supersampled canvas with hand-written
raster primitives (scanline polygons, span-filled and rotated ellipses,
stamped capsules and bézier curves), box-downsamples to 1024×1024 for clean
antialiased edges, and writes a PNG with `zlib`/`struct`.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` (falling back to `./output/entry.png`).

## License

MIT — see [LICENSE](LICENSE).
